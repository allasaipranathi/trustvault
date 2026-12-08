"""Secure document upload storage and metadata persistence service."""

import os
import re
import uuid
from pathlib import Path

from flask import current_app
from sqlalchemy.exc import SQLAlchemyError
from werkzeug.datastructures import FileStorage

from app.extensions import db
from app.models import Document, User
from app.models.user import utcnow
from app.security.file_validation import (
    ALLOWED_EXTENSION_MIMES,
    DEFAULT_MAX_FILE_SIZE_BYTES,
    validate_upload_file,
)
from app.services.audit_service import AuditServiceError, record_audit_event
from app.services.storage_service import (
    StorageServiceError,
    StoredObjectStream,
    build_local_target_path,
    delete_private_object_quietly,
    open_private_object,
    put_private_object,
    resolve_existing_local_path,
    resolve_local_storage_root,
)

INLINE_VIEW_MIME_TYPES = frozenset({
    "application/pdf",
    "image/png",
    "image/jpeg",
    "text/plain",
    "text/csv",
})

SAFE_SERVED_MIME_TYPES = frozenset().union(*ALLOWED_EXTENSION_MIMES.values())
_STORAGE_KEY_RE = re.compile(r"^[A-Za-z0-9_-]+\.[A-Za-z0-9]+$")
_FILENAME_UNSAFE_RE = re.compile(r"[^A-Za-z0-9._ -]+")


class DocumentServiceError(Exception):
    """Domain error raised during document upload or metadata persistence."""

    def __init__(self, message: str, status_code: int = 400, code: str = "DOCUMENT_ERROR"):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.code = code


def resolve_storage_root() -> Path:
    """Resolve and ensure the private backend document storage directory exists."""
    try:
        return resolve_local_storage_root(current_app.config.get("DOCUMENT_STORAGE_DIR"))
    except StorageServiceError as err:
        raise DocumentServiceError(err.message, status_code=err.status_code, code=err.code) from err


def build_random_storage_target(extension: str) -> tuple[str, Path]:
    """Generate a non-guessable UUID storage filename strictly inside the private root."""
    storage_key = f"{uuid.uuid4().hex}{extension}"
    try:
        target_path = build_local_target_path(
            storage_key,
            current_app.config.get("DOCUMENT_STORAGE_DIR"),
        )
    except StorageServiceError as err:
        raise DocumentServiceError(err.message, status_code=err.status_code, code=err.code) from err
    return storage_key, target_path


def _read_bounded_stream(file_storage: FileStorage, max_size_bytes: int) -> bytes:
    """Read uploaded stream up to `max_size_bytes + 1` to fail fast on oversized payloads."""
    stream = file_storage.stream
    try:
        stream.seek(0)
    except (AttributeError, OSError):
        pass

    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = stream.read(65536)
        if not chunk:
            break
        total += len(chunk)
        chunks.append(chunk)
        if total > max_size_bytes:
            break
    return b"".join(chunks)


def _write_exclusive_file(target_path: Path, content: bytes) -> None:
    """Atomically write bytes to a brand-new file without allowing overwrites."""
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    if hasattr(os, "O_BINARY"):
        flags |= os.O_BINARY
    fd = os.open(str(target_path), flags, 0o600)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
    except Exception:
        _remove_file_quietly(target_path)
        raise


def _remove_file_quietly(target_path: Path | None) -> None:
    """Best-effort removal of a stored file if DB transaction fails."""
    if target_path is None:
        return
    try:
        if target_path.exists():
            target_path.unlink()
    except OSError:
        pass


def serialize_document_public(document: Document) -> dict:
    """Serialize safe document metadata without ever exposing storage paths or public URLs."""
    return {
        "id": document.id,
        "original_name": document.original_name,
        "mime_type": document.mime_type,
        "size_bytes": document.size_bytes,
        "checksum_sha256": document.checksum_sha256,
        "uploaded_at": document.uploaded_at.isoformat() if document.uploaded_at else None,
        "owner_name": document.owner.name if document.owner else None,
    }


def upload_user_document(
    owner: User,
    file_storage: FileStorage,
    declared_mime_type: str | None = None,
) -> Document:
    """Validate, store privately with a UUID filename, and persist document metadata."""
    if owner is None or owner.id is None:
        raise DocumentServiceError(
            "Authentication required to upload documents.",
            status_code=401,
            code="UNAUTHORIZED",
        )

    max_size_bytes = int(
        current_app.config.get("MAX_CONTENT_LENGTH") or DEFAULT_MAX_FILE_SIZE_BYTES
    )
    raw_bytes = _read_bounded_stream(file_storage, max_size_bytes)

    validated = validate_upload_file(
        raw_filename=file_storage.filename,
        content=raw_bytes,
        declared_mime_type=declared_mime_type,
        max_size_bytes=max_size_bytes,
    )

    storage_key = f"{uuid.uuid4().hex}{validated.extension}"
    local_dir = current_app.config.get("DOCUMENT_STORAGE_DIR")
    try:
        put_private_object(
            namespace="documents",
            storage_key=storage_key,
            content=raw_bytes,
            content_type=validated.detected_mime_type,
            local_dir=local_dir,
        )
    except StorageServiceError as err:
        raise DocumentServiceError(
            err.message,
            status_code=err.status_code,
            code=err.code,
        ) from err

    document = Document(
        owner_id=owner.id,
        original_name=validated.sanitized_filename,
        storage_path=storage_key,
        mime_type=validated.detected_mime_type,
        size_bytes=validated.size_bytes,
        checksum_sha256=validated.sha256_hex,
        uploaded_at=utcnow(),
    )

    try:
        db.session.add(document)
        db.session.flush()
        record_audit_event(
            action="upload",
            actor_id=owner.id,
            document_id=document.id,
            metadata={
                "outcome": "success",
                "document_name": document.original_name,
                "mime_type": document.mime_type,
                "size_bytes": document.size_bytes,
            },
            commit=False,
        )
        db.session.commit()
    except (SQLAlchemyError, AuditServiceError) as exc:
        db.session.rollback()
        delete_private_object_quietly(
            namespace="documents",
            storage_key=storage_key,
            local_dir=local_dir,
        )
        raise DocumentServiceError(
            "Unable to save document metadata. Upload was rolled back.",
            status_code=500,
            code="DOCUMENT_PERSISTENCE_FAILED",
        ) from exc
    except Exception:
        db.session.rollback()
        delete_private_object_quietly(
            namespace="documents",
            storage_key=storage_key,
            local_dir=local_dir,
        )
        raise

    return document


def list_owner_documents(owner: User) -> list[Document]:
    """Return non-deleted documents owned strictly by `owner`, newest first."""
    return (
        Document.query.filter(
            Document.owner_id == owner.id,
            Document.deleted_at.is_(None),
        )
        .order_by(Document.uploaded_at.desc(), Document.id.desc())
        .all()
    )


def sanitize_download_filename(original_name: str | None) -> str:
    """Produce a safe ASCII filename for Content-Disposition without traversal or quotes."""
    if not original_name or not isinstance(original_name, str):
        return "document"
    basename = os.path.basename(original_name.replace("\\", "/")).strip()
    cleaned = _FILENAME_UNSAFE_RE.sub("_", basename).strip(" .")
    return cleaned[:255] if cleaned else "document"


def is_inline_view_supported(mime_type: str | None) -> bool:
    """Return True only when the document's MIME type is safe and supported for inline view."""
    return bool(mime_type and mime_type.lower() in INLINE_VIEW_MIME_TYPES)


def get_safe_served_mime_type(mime_type: str | None) -> str:
    """Return a validated MIME type from the allowlist or a safe binary fallback."""
    if mime_type and mime_type.lower() in SAFE_SERVED_MIME_TYPES:
        return mime_type.lower()
    return "application/octet-stream"


def resolve_document_file_path(document: Document) -> Path:
    """Safely resolve a document's file path inside DOCUMENT_STORAGE_DIR, blocking escapes."""
    try:
        return resolve_existing_local_path(
            storage_key=document.storage_path,
            local_dir=current_app.config.get("DOCUMENT_STORAGE_DIR"),
            not_found_message="Document file is unavailable.",
            not_found_code="DOCUMENT_NOT_FOUND",
        )
    except StorageServiceError as err:
        raise DocumentServiceError(err.message, status_code=err.status_code, code=err.code) from err


def get_authorized_document_for_transfer(
    user: User | None,
    document_id: int,
    action: str,
) -> tuple[Document, StoredObjectStream]:
    """Fetch active document, enforce owner/admin/recipient authorization, and open stream."""
    from app.security.authorization import authorize_document_action

    if document_id is None or document_id <= 0:
        raise DocumentServiceError(
            "Document not found.",
            status_code=404,
            code="DOCUMENT_NOT_FOUND",
        )

    document = Document.query.filter(
        Document.id == document_id,
        Document.deleted_at.is_(None),
    ).first()
    if document is None:
        raise DocumentServiceError(
            "Document not found.",
            status_code=404,
            code="DOCUMENT_NOT_FOUND",
        )

    is_allowed = authorize_document_action(
        user,
        document,
        action,
        allow_admin=True,
        allow_recipient=True,
    )
    if not is_allowed:
        raise DocumentServiceError(
            "You do not have permission to access this document.",
            status_code=403,
            code="FORBIDDEN",
        )

    try:
        stored = open_private_object(
            namespace="documents",
            storage_key=document.storage_path,
            local_dir=current_app.config.get("DOCUMENT_STORAGE_DIR"),
            not_found_message="Document file is unavailable.",
            not_found_code="DOCUMENT_NOT_FOUND",
        )
    except StorageServiceError as err:
        raise DocumentServiceError(err.message, status_code=err.status_code, code=err.code) from err

    return document, stored


def soft_delete_document(owner: User | None, document_id: int) -> tuple[Document, bool]:
    """Soft-delete a document for its owner or an admin, preserving DB rows, shares, and files."""
    from app.security.authorization import authorize_document_action, is_admin

    if owner is None or owner.id is None:
        raise DocumentServiceError(
            "Authentication required.",
            status_code=401,
            code="AUTHENTICATION_REQUIRED",
        )

    if document_id is None or document_id <= 0:
        raise DocumentServiceError(
            "Document not found.",
            status_code=404,
            code="DOCUMENT_NOT_FOUND",
        )

    document = db.session.get(Document, document_id)
    if document is None:
        raise DocumentServiceError(
            "Document not found.",
            status_code=404,
            code="DOCUMENT_NOT_FOUND",
        )

    if document.owner_id != owner.id and not is_admin(owner):
        if document.deleted_at is not None:
            raise DocumentServiceError(
                "Document not found.",
                status_code=404,
                code="DOCUMENT_NOT_FOUND",
            )
        raise DocumentServiceError(
            "Only the document owner or an administrator can delete this document.",
            status_code=403,
            code="FORBIDDEN",
        )

    if document.deleted_at is not None:
        return document, True

    if not authorize_document_action(
        owner,
        document,
        "delete",
        allow_admin=True,
        allow_recipient=False,
    ):
        raise DocumentServiceError(
            "Only the document owner or an administrator can delete this document.",
            status_code=403,
            code="FORBIDDEN",
        )

    document.deleted_at = utcnow()
    try:
        record_audit_event(
            action="delete",
            actor_id=owner.id,
            document_id=document.id,
            metadata={
                "outcome": "success",
                "document_name": document.original_name,
            },
            commit=False,
        )
        db.session.commit()
    except (SQLAlchemyError, AuditServiceError) as err:
        db.session.rollback()
        current_app.logger.exception("Failed to soft-delete document %s", document.id)
        raise DocumentServiceError(
            "Failed to delete document.",
            status_code=500,
            code="DELETE_FAILED",
        ) from err

    return document, False


__all__ = [
    "DocumentServiceError",
    "INLINE_VIEW_MIME_TYPES",
    "SAFE_SERVED_MIME_TYPES",
    "build_random_storage_target",
    "get_authorized_document_for_transfer",
    "get_safe_served_mime_type",
    "is_inline_view_supported",
    "list_owner_documents",
    "resolve_document_file_path",
    "resolve_storage_root",
    "sanitize_download_filename",
    "serialize_document_public",
    "soft_delete_document",
    "upload_user_document",
]
