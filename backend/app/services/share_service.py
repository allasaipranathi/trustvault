"""Document sharing and permission management services using the `shares` table."""

import re

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import joinedload

from app.extensions import db
from app.models import Document, Share, User
from app.models.user import utcnow
from app.security.authorization import authorize_document_action
from app.services.audit_service import AuditServiceError, record_audit_event
from app.services.notification_service import create_share_notification

ALLOWED_SHARE_PERMISSIONS = frozenset({"view", "download"})
_EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")


class ShareServiceError(Exception):
    """Domain error carrying HTTP status code and machine code for share workflows."""

    def __init__(self, message: str, status_code: int = 400, code: str = "SHARE_ERROR"):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.code = code


def serialize_share_for_owner(share: Share) -> dict:
    """Serialize safe share metadata for document owners (never exposes storage_path)."""
    return {
        "id": share.id,
        "document_id": share.document_id,
        "document_name": share.document.original_name if share.document else None,
        "mime_type": share.document.mime_type if share.document else None,
        "size_bytes": share.document.size_bytes if share.document else None,
        "recipient_name": share.recipient.name if share.recipient else None,
        "recipient_email": share.recipient.email if share.recipient else None,
        "permission": share.permission,
        "status": "revoked" if share.revoked_at is not None else "active",
        "created_at": share.created_at.isoformat() if share.created_at else None,
        "revoked_at": share.revoked_at.isoformat() if share.revoked_at else None,
    }


def serialize_shared_with_me(share: Share) -> dict:
    """Serialize incoming share metadata (active or revoked) for the recipient."""
    doc = share.document
    is_revoked = share.revoked_at is not None
    return {
        "share_id": share.id,
        "document_id": share.document_id,
        "original_name": doc.original_name if doc else None,
        "mime_type": doc.mime_type if doc else None,
        "size_bytes": doc.size_bytes if doc else None,
        "uploaded_at": doc.uploaded_at.isoformat() if doc and doc.uploaded_at else None,
        "owner_name": share.owner.name if share.owner else None,
        "owner_email": share.owner.email if share.owner else None,
        "permission": share.permission,
        "status": "revoked" if is_revoked else "active",
        "shared_at": share.created_at.isoformat() if share.created_at else None,
        "revoked_at": share.revoked_at.isoformat() if is_revoked else None,
    }


def _get_active_document_or_404(document_id: int) -> Document:
    """Fetch an active (non-deleted) document by ID or raise 404."""
    if document_id is None or document_id <= 0:
        raise ShareServiceError(
            "Document not found.",
            status_code=404,
            code="DOCUMENT_NOT_FOUND",
        )
    document = Document.query.filter(
        Document.id == document_id,
        Document.deleted_at.is_(None),
    ).first()
    if document is None:
        raise ShareServiceError(
            "Document not found.",
            status_code=404,
            code="DOCUMENT_NOT_FOUND",
        )
    return document


def share_document_with_recipient(
    owner: User | None,
    document_id: int,
    recipient_email: str | None,
    permission: str | None,
) -> Share:
    """Grant a registered recipient `view` or `download` access to an owned document."""
    if owner is None or owner.id is None:
        raise ShareServiceError(
            "Authentication required.",
            status_code=401,
            code="UNAUTHORIZED",
        )

    document = _get_active_document_or_404(document_id)

    # G4: Only the document owner or an authenticated admin can share.
    if not authorize_document_action(
        owner,
        document,
        "share",
        allow_admin=True,
        allow_recipient=False,
    ):
        raise ShareServiceError(
            "Only the document owner or an administrator can share this document.",
            status_code=403,
            code="FORBIDDEN",
        )

    cleaned_email = (recipient_email or "").strip().lower()
    if not cleaned_email or not _EMAIL_RE.match(cleaned_email):
        raise ShareServiceError(
            "Please enter a valid recipient email address.",
            status_code=400,
            code="INVALID_EMAIL",
        )

    normalized_permission = (
        permission.strip().lower() if isinstance(permission, str) else ""
    )
    if normalized_permission not in ALLOWED_SHARE_PERMISSIONS:
        raise ShareServiceError(
            "Invalid permission value. Allowed permissions are 'view' and 'download'.",
            status_code=400,
            code="INVALID_PERMISSION",
        )

    recipient = User.query.filter(func.lower(User.email) == cleaned_email).first()
    if recipient is None:
        raise ShareServiceError(
            "No registered TrustVault account found for this email address.",
            status_code=404,
            code="RECIPIENT_NOT_FOUND",
        )

    if recipient.id == document.owner_id:
        raise ShareServiceError(
            "You cannot share a document with its owner.",
            status_code=400,
            code="SELF_SHARE_NOT_ALLOWED",
        )

    existing_active = Share.query.filter_by(
        document_id=document.id,
        shared_with_user_id=recipient.id,
        revoked_at=None,
    ).first()
    if existing_active is not None:
        raise ShareServiceError(
            "This document is already actively shared with this recipient.",
            status_code=409,
            code="DUPLICATE_SHARE",
        )

    share = Share(
        document_id=document.id,
        owner_id=document.owner_id,
        shared_with_user_id=recipient.id,
        permission=normalized_permission,
        created_at=utcnow(),
    )

    try:
        db.session.add(share)
        db.session.flush()
        record_audit_event(
            action="share",
            actor_id=owner.id,
            document_id=document.id,
            metadata={
                "outcome": "success",
                "share_id": share.id,
                "document_name": document.original_name,
                "recipient_user_id": recipient.id,
                "recipient_email": recipient.email,
                "permission": share.permission,
            },
            commit=False,
        )
        create_share_notification(
            share=share,
            document=document,
            actor=owner,
            recipient=recipient,
            commit=False,
        )
        db.session.commit()
    except IntegrityError as exc:
        db.session.rollback()
        raise ShareServiceError(
            "This document is already actively shared with this recipient.",
            status_code=409,
            code="DUPLICATE_SHARE",
        ) from exc
    except (SQLAlchemyError, AuditServiceError) as exc:
        db.session.rollback()
        raise ShareServiceError(
            "Unable to save document share grant.",
            status_code=500,
            code="SHARE_PERSISTENCE_FAILED",
        ) from exc

    return share


def list_document_shares(user: User | None, document_id: int) -> list[Share]:
    """List active shares for a single document for the document owner or an admin."""
    if user is None or user.id is None:
        raise ShareServiceError("Authentication required.", status_code=401, code="UNAUTHORIZED")

    document = _get_active_document_or_404(document_id)
    if not authorize_document_action(
        user,
        document,
        "share",
        allow_admin=True,
        allow_recipient=False,
    ):
        raise ShareServiceError(
            "Only the document owner or an administrator can view sharing rules for this document.",
            status_code=403,
            code="FORBIDDEN",
        )

    return (
        Share.query.filter(
            Share.document_id == document.id,
            Share.revoked_at.is_(None),
        )
        .order_by(Share.created_at.desc(), Share.id.desc())
        .all()
    )


def list_shares_with_me(recipient: User, status: str = "all") -> list[Share]:
    """Return active and/or revoked shares on non-deleted documents for `recipient`."""
    normalized_status = (status or "all").strip().lower()
    if normalized_status not in {"active", "revoked", "all"}:
        raise ShareServiceError(
            "Invalid share status filter. Allowed values are 'active', 'revoked', or 'all'.",
            status_code=400,
            code="INVALID_STATUS_FILTER",
        )

    query = (
        Share.query.options(joinedload(Share.document), joinedload(Share.owner))
        .join(Document, Share.document_id == Document.id)
        .filter(
            Share.shared_with_user_id == recipient.id,
            Document.deleted_at.is_(None),
        )
    )
    if normalized_status == "active":
        query = query.filter(Share.revoked_at.is_(None))
    elif normalized_status == "revoked":
        query = query.filter(Share.revoked_at.is_not(None))

    return query.order_by(Share.created_at.desc(), Share.id.desc()).all()


def list_shares_by_me(owner: User, status: str = "active") -> list[Share]:
    """Return outgoing shares on active documents owned by `owner`, filtered by status."""
    normalized_status = (status or "active").strip().lower()
    if normalized_status not in {"active", "revoked", "all"}:
        raise ShareServiceError(
            "Invalid share status filter. Allowed values are 'active', 'revoked', or 'all'.",
            status_code=400,
            code="INVALID_STATUS_FILTER",
        )

    query = Share.query.join(Document, Share.document_id == Document.id).filter(
        Share.owner_id == owner.id,
        Document.owner_id == owner.id,
        Document.deleted_at.is_(None),
    )
    if normalized_status == "active":
        query = query.filter(Share.revoked_at.is_(None))
    elif normalized_status == "revoked":
        query = query.filter(Share.revoked_at.is_not(None))

    return query.order_by(Share.created_at.desc(), Share.id.desc()).all()


def revoke_share_grant(actor: User | None, share_id: int) -> tuple[Share, bool]:
    """Immediately revoke an owned share via `revoked_at` while preserving share history.

    Returns `(share, already_revoked)`. Idempotent when the share is already revoked.
    """
    if actor is None or actor.id is None:
        raise ShareServiceError(
            "Authentication required.",
            status_code=401,
            code="UNAUTHORIZED",
        )

    if share_id is None or share_id <= 0:
        raise ShareServiceError(
            "Share record not found.",
            status_code=404,
            code="SHARE_NOT_FOUND",
        )

    share = db.session.get(Share, share_id)
    if share is None or share.document is None:
        raise ShareServiceError(
            "Share record not found.",
            status_code=404,
            code="SHARE_NOT_FOUND",
        )

    # G4: Only the document owner or an authenticated admin can revoke a share.
    if not authorize_document_action(
        actor,
        share.document,
        "revoke",
        allow_admin=True,
        allow_recipient=False,
    ):
        raise ShareServiceError(
            "Only the document owner or an administrator can revoke this share.",
            status_code=403,
            code="FORBIDDEN",
        )

    if share.revoked_at is not None:
        return share, True

    share.revoked_at = utcnow()
    try:
        record_audit_event(
            action="revoke",
            actor_id=actor.id,
            document_id=share.document_id,
            metadata={
                "outcome": "success",
                "share_id": share.id,
                "document_name": share.document.original_name if share.document else None,
                "recipient_user_id": share.shared_with_user_id,
                "recipient_email": share.recipient.email if share.recipient else None,
                "permission": share.permission,
            },
            commit=False,
        )
        db.session.commit()
    except (SQLAlchemyError, AuditServiceError) as exc:
        db.session.rollback()
        raise ShareServiceError(
            "Unable to revoke share access.",
            status_code=500,
            code="SHARE_REVOKE_FAILED",
        ) from exc

    return share, False


__all__ = [
    "ALLOWED_SHARE_PERMISSIONS",
    "ShareServiceError",
    "list_document_shares",
    "list_shares_by_me",
    "list_shares_with_me",
    "revoke_share_grant",
    "serialize_share_for_owner",
    "serialize_shared_with_me",
    "share_document_with_recipient",
]
