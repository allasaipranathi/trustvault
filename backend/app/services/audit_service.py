"""Append-only, SHA-256 hash-chained audit logging and verification service."""

import hashlib
import json
import threading
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import event
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session, joinedload

from app.extensions import db
from app.models import (
    ALLOWED_AUDIT_ACTIONS,
    GENESIS_AUDIT_HASH,
    AuditChainState,
    AuditLog,
    Document,
    User,
)
from app.models.session import ensure_utc
from app.models.user import utcnow

_FORBIDDEN_METADATA_KEYS = frozenset({
    "password",
    "password_hash",
    "token",
    "raw_token",
    "token_hash",
    "csrf_token",
    "csrf_token_hash",
    "secret",
    "secret_key",
    "storage_path",
    "file_bytes",
    "content",
})

_SQLITE_AUDIT_LOCK = threading.RLock()


class AuditServiceError(Exception):
    """Domain error raised for audit logging or verification failures."""

    def __init__(self, message: str, status_code: int = 500, code: str = "AUDIT_ERROR"):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.code = code


class AuditImmutabilityError(RuntimeError):
    """Raised if code attempts to update or delete an existing AuditLog row via ORM."""


@event.listens_for(AuditLog, "before_update")
def _prevent_audit_log_update(_mapper, _connection, _target):
    raise AuditImmutabilityError("AuditLog entries are append-only and cannot be updated.")


@event.listens_for(AuditLog, "before_delete")
def _prevent_audit_log_delete(_mapper, _connection, _target):
    raise AuditImmutabilityError("AuditLog entries are append-only and cannot be deleted.")


def normalize_audit_timestamp(dt: datetime | None) -> datetime:
    """Normalize timestamp to UTC whole seconds to match MySQL TIMESTAMP precision."""
    base = ensure_utc(dt) if dt is not None else utcnow()
    return base.astimezone(timezone.utc).replace(microsecond=0)


def _sanitize_metadata_value(value: Any) -> Any:
    """Convert metadata values to deterministic JSON primitives."""
    if value is None or isinstance(value, (bool, int, str)):
        return value
    if isinstance(value, float):
        return str(value)
    if isinstance(value, datetime):
        return normalize_audit_timestamp(value).strftime("%Y-%m-%dT%H:%M:%SZ")
    if isinstance(value, dict):
        return sanitize_audit_metadata(value)
    if isinstance(value, (list, tuple)):
        return [_sanitize_metadata_value(item) for item in value]
    return str(value)


def sanitize_audit_metadata(metadata: dict[str, Any] | None) -> dict[str, Any]:
    """Strip any secret-bearing keys and canonicalize metadata for safe JSON persistence."""
    if not metadata or not isinstance(metadata, dict):
        return {}
    cleaned: dict[str, Any] = {}
    for key in sorted(metadata.keys()):
        lowered = str(key).strip().lower()
        if lowered in _FORBIDDEN_METADATA_KEYS or "password" in lowered or "token" in lowered or "secret" in lowered:
            continue
        cleaned[str(key)] = _sanitize_metadata_value(metadata[key])
    return cleaned


def compute_audit_event_hash(
    *,
    previous_hash: str,
    action: str,
    actor_id: int | None,
    document_id: int | None,
    metadata: dict[str, Any] | None,
    timestamp: datetime,
) -> str:
    """Compute deterministic SHA-256 hash over previous_hash and canonical event payload."""
    normalized_ts = normalize_audit_timestamp(timestamp).strftime("%Y-%m-%dT%H:%M:%SZ")
    canonical_payload = {
        "previous_hash": previous_hash,
        "action": action,
        "actor_id": actor_id,
        "document_id": document_id,
        "metadata": sanitize_audit_metadata(metadata),
        "timestamp": normalized_ts,
    }
    serialized = json.dumps(
        canonical_payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def _lock_or_initialize_chain_state(session: Session) -> AuditChainState:
    """Acquire row lock (`SELECT ... FOR UPDATE`) on the singleton `audit_chain_state` row."""
    state = (
        session.query(AuditChainState)
        .order_by(AuditChainState.id.asc())
        .with_for_update()
        .first()
    )
    if state is not None:
        return state

    # Initialize singleton anchor row safely if table is empty (e.g., fresh test DB)
    state = AuditChainState(id=1, last_hash=GENESIS_AUDIT_HASH, updated_at=normalize_audit_timestamp(None))
    try:
        with session.begin_nested():
            session.add(state)
            session.flush()
    except IntegrityError:
        pass

    locked = (
        session.query(AuditChainState)
        .order_by(AuditChainState.id.asc())
        .with_for_update()
        .first()
    )
    if locked is None:
        raise AuditServiceError("Unable to initialize audit_chain_state.", code="AUDIT_STATE_ERROR")
    return locked


def record_audit_event(
    *,
    action: str,
    actor_id: int | None = None,
    document_id: int | None = None,
    metadata: dict[str, Any] | None = None,
    commit: bool = True,
) -> AuditLog:
    """Append a single tamper-evident audit entry linked to `audit_chain_state`.

    When `commit=False`, participates in the caller's active database transaction so the
    business mutation and audit record commit or roll back atomically.
    """
    normalized_action = (action or "").strip().lower()
    if normalized_action not in ALLOWED_AUDIT_ACTIONS:
        raise AuditServiceError(
            f"Unsupported audit action: {action}",
            status_code=400,
            code="INVALID_AUDIT_ACTION",
        )

    event_ts = normalize_audit_timestamp(None)
    safe_metadata = sanitize_audit_metadata(metadata)
    is_sqlite = db.engine.dialect.name == "sqlite"

    def _append_within_session() -> AuditLog:
        chain_state = _lock_or_initialize_chain_state(db.session)
        previous_hash = chain_state.last_hash or GENESIS_AUDIT_HASH
        current_hash = compute_audit_event_hash(
            previous_hash=previous_hash,
            action=normalized_action,
            actor_id=actor_id,
            document_id=document_id,
            metadata=safe_metadata,
            timestamp=event_ts,
        )

        entry = AuditLog(
            actor_id=actor_id,
            action=normalized_action,
            document_id=document_id,
            event_metadata=safe_metadata,
            timestamp=event_ts,
            previous_hash=previous_hash,
            current_hash=current_hash,
        )
        db.session.add(entry)
        chain_state.last_hash = current_hash
        chain_state.updated_at = event_ts

        if commit:
            db.session.commit()
        else:
            db.session.flush()
        return entry

    try:
        if is_sqlite and commit:
            with _SQLITE_AUDIT_LOCK:
                return _append_within_session()
        return _append_within_session()
    except AuditServiceError:
        if commit:
            db.session.rollback()
        raise
    except SQLAlchemyError as exc:
        if commit:
            db.session.rollback()
        raise AuditServiceError(
            "Unable to persist audit log entry.",
            status_code=500,
            code="AUDIT_WRITE_FAILED",
        ) from exc


def verify_audit_chain() -> dict[str, Any]:
    """Verify full hash-chain integrity across `audit_logs` and `audit_chain_state`."""
    entries = (
        AuditLog.query.order_by(AuditLog.id.asc()).all()
    )
    chain_state = AuditChainState.query.order_by(AuditChainState.id.asc()).first()
    state_last_hash = chain_state.last_hash if chain_state else None

    expected_prev_hash = GENESIS_AUDIT_HASH
    verified_count = 0

    for entry in entries:
        if entry.previous_hash != expected_prev_hash:
            return {
                "valid": False,
                "total_entries": len(entries),
                "verified_entries": verified_count,
                "first_invalid_id": entry.id,
                "failure_reason": "PREVIOUS_HASH_MISMATCH",
                "expected_last_hash": expected_prev_hash,
                "chain_state_last_hash": state_last_hash,
            }

        recomputed_hash = compute_audit_event_hash(
            previous_hash=entry.previous_hash,
            action=entry.action,
            actor_id=entry.actor_id,
            document_id=entry.document_id,
            metadata=entry.event_metadata if isinstance(entry.event_metadata, dict) else {},
            timestamp=entry.timestamp,
        )
        if entry.current_hash != recomputed_hash:
            return {
                "valid": False,
                "total_entries": len(entries),
                "verified_entries": verified_count,
                "first_invalid_id": entry.id,
                "failure_reason": "CURRENT_HASH_MISMATCH",
                "expected_last_hash": expected_prev_hash,
                "chain_state_last_hash": state_last_hash,
            }

        expected_prev_hash = entry.current_hash
        verified_count += 1

    if state_last_hash is not None and state_last_hash != expected_prev_hash:
        return {
            "valid": False,
            "total_entries": len(entries),
            "verified_entries": verified_count,
            "first_invalid_id": entries[-1].id if entries else None,
            "failure_reason": "CHAIN_STATE_MISMATCH",
            "expected_last_hash": expected_prev_hash,
            "chain_state_last_hash": state_last_hash,
        }

    return {
        "valid": True,
        "total_entries": len(entries),
        "verified_entries": verified_count,
        "first_invalid_id": None,
        "failure_reason": None,
        "expected_last_hash": expected_prev_hash,
        "chain_state_last_hash": state_last_hash,
    }


def serialize_audit_log_admin(entry: AuditLog) -> dict[str, Any]:
    """Serialize an audit log record cleanly for admin inspection without exposing secrets."""
    meta = sanitize_audit_metadata(
        entry.event_metadata if isinstance(entry.event_metadata, dict) else {}
    )
    document_name = (
        entry.document.original_name
        if entry.document is not None
        else meta.get("document_name")
    )
    actor_email = (
        entry.actor.email
        if entry.actor is not None
        else meta.get("attempted_email")
    )
    actor_name = entry.actor.name if entry.actor is not None else None

    return {
        "id": entry.id,
        "actor_id": entry.actor_id,
        "actor_name": actor_name,
        "actor_email": actor_email,
        "action": entry.action,
        "document_id": entry.document_id,
        "document_name": document_name,
        "recipient_user_id": meta.get("recipient_user_id"),
        "recipient_email": meta.get("recipient_email"),
        "metadata": meta,
        "timestamp": normalize_audit_timestamp(entry.timestamp).isoformat()
        if entry.timestamp
        else None,
        "previous_hash": entry.previous_hash,
        "current_hash": entry.current_hash,
    }


def list_audit_logs_for_admin(
    *,
    action: str | None = None,
    limit: int = 200,
) -> list[AuditLog]:
    """Query audit logs newest-first for admin inspection."""
    query = AuditLog.query.options(
        joinedload(AuditLog.actor),
        joinedload(AuditLog.document),
    )
    if action:
        cleaned_action = action.strip().lower()
        if cleaned_action not in ALLOWED_AUDIT_ACTIONS:
            raise AuditServiceError(
                f"Invalid action filter '{action}'.",
                status_code=400,
                code="INVALID_AUDIT_FILTER",
            )
        query = query.filter(AuditLog.action == cleaned_action)

    bounded_limit = max(1, min(limit, 500))
    return query.order_by(AuditLog.id.desc()).limit(bounded_limit).all()


def serialize_audit_log_owner(entry: AuditLog) -> dict[str, Any]:
    """Serialize an owned document audit event safely without leaking global admin fields."""
    meta = sanitize_audit_metadata(
        entry.event_metadata if isinstance(entry.event_metadata, dict) else {}
    )
    document_name = (
        entry.document.original_name
        if entry.document is not None
        else meta.get("document_name")
    )
    actor_email = entry.actor.email if entry.actor is not None else None
    actor_name = entry.actor.name if entry.actor is not None else None

    return {
        "id": entry.id,
        "actor_id": entry.actor_id,
        "actor_name": actor_name,
        "actor_email": actor_email,
        "action": entry.action,
        "document_id": entry.document_id,
        "document_name": document_name,
        "recipient_email": meta.get("recipient_email"),
        "metadata": meta,
        "timestamp": normalize_audit_timestamp(entry.timestamp).isoformat()
        if entry.timestamp
        else None,
        "previous_hash": entry.previous_hash,
        "current_hash": entry.current_hash,
    }


def _validate_audit_action_filter(action: str | None) -> str | None:
    if not action:
        return None
    cleaned_action = action.strip().lower()
    if cleaned_action not in ALLOWED_AUDIT_ACTIONS:
        raise AuditServiceError(
            f"Invalid action filter '{action}'.",
            status_code=400,
            code="INVALID_AUDIT_FILTER",
        )
    return cleaned_action


def list_audit_logs_for_document(
    actor: User | None,
    document_id: int,
    *,
    action: str | None = None,
    limit: int = 200,
) -> tuple[Document, list[AuditLog]]:
    """Return read-only audit logs for one active document strictly for its owner or an admin."""
    if actor is None or actor.id is None:
        raise AuditServiceError(
            "Authentication required.",
            status_code=401,
            code="UNAUTHORIZED",
        )

    if document_id is None or document_id <= 0:
        raise AuditServiceError(
            "Document not found.",
            status_code=404,
            code="DOCUMENT_NOT_FOUND",
        )

    document = Document.query.filter(
        Document.id == document_id,
        Document.deleted_at.is_(None),
    ).first()
    if document is None:
        raise AuditServiceError(
            "Document not found.",
            status_code=404,
            code="DOCUMENT_NOT_FOUND",
        )

    from app.security.authorization import authorize_document_action

    if not authorize_document_action(
        actor,
        document,
        "audit",
        allow_admin=True,
        allow_recipient=False,
    ):
        raise AuditServiceError(
            "Only the document owner or an administrator can read audit logs for this document.",
            status_code=403,
            code="FORBIDDEN",
        )

    cleaned_action = _validate_audit_action_filter(action)
    query = AuditLog.query.options(
        joinedload(AuditLog.actor),
        joinedload(AuditLog.document),
    ).filter(AuditLog.document_id == document.id)

    if cleaned_action:
        query = query.filter(AuditLog.action == cleaned_action)

    bounded_limit = max(1, min(limit, 500))
    return document, query.order_by(AuditLog.id.desc()).limit(bounded_limit).all()


def list_audit_logs_for_owner_documents(
    owner: User | None,
    *,
    document_id: int | None = None,
    action: str | None = None,
    limit: int = 200,
) -> list[AuditLog]:
    """Return read-only audit logs strictly for active documents owned by `owner`."""
    if owner is None or owner.id is None:
        raise AuditServiceError(
            "Authentication required.",
            status_code=401,
            code="UNAUTHORIZED",
        )

    if document_id is not None:
        _, entries = list_audit_logs_for_document(
            owner,
            document_id,
            action=action,
            limit=limit,
        )
        return entries

    cleaned_action = _validate_audit_action_filter(action)
    query = (
        AuditLog.query.options(
            joinedload(AuditLog.actor),
            joinedload(AuditLog.document),
        )
        .join(Document, AuditLog.document_id == Document.id)
        .filter(
            Document.owner_id == owner.id,
            Document.deleted_at.is_(None),
        )
    )
    if cleaned_action:
        query = query.filter(AuditLog.action == cleaned_action)

    bounded_limit = max(1, min(limit, 500))
    return query.order_by(AuditLog.id.desc()).limit(bounded_limit).all()


__all__ = [
    "AuditImmutabilityError",
    "AuditServiceError",
    "compute_audit_event_hash",
    "list_audit_logs_for_admin",
    "list_audit_logs_for_document",
    "list_audit_logs_for_owner_documents",
    "normalize_audit_timestamp",
    "record_audit_event",
    "sanitize_audit_metadata",
    "serialize_audit_log_admin",
    "serialize_audit_log_owner",
    "verify_audit_chain",
]
