"""Authenticated document upload, listing, viewing, and downloading endpoints."""

from flask import Blueprint, g, make_response, request, send_file

from app.security import (
    FileValidationError,
    get_document_actor_role,
    require_auth,
    require_csrf,
    require_role,
)
from app.services import (
    AuditServiceError,
    DocumentServiceError,
    ShareServiceError,
    get_authorized_document_for_transfer,
    get_safe_served_mime_type,
    is_inline_view_supported,
    list_audit_logs_for_document,
    list_audit_logs_for_owner_documents,
    list_document_shares,
    list_owner_documents,
    record_audit_event,
    sanitize_download_filename,
    serialize_audit_log_owner,
    serialize_document_public,
    serialize_share_for_owner,
    share_document_with_recipient,
    soft_delete_document,
    upload_user_document,
)
from app.utils import error_response, success_response

documents_bp = Blueprint("documents", __name__, url_prefix="/api/documents")


def _apply_transfer_security_headers(response):
    """Apply strict no-store and nosniff headers on streamed file responses."""
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    response.headers["Pragma"] = "no-cache"
    response.headers["Expires"] = "0"
    return response


@documents_bp.post("/upload")
@require_auth
@require_role("user", "admin")
@require_csrf
def upload_document():
    """Validate and privately store an uploaded document for the authenticated user."""
    uploaded_file = request.files.get("file")
    if uploaded_file is None or not uploaded_file.filename:
        return error_response(
            message="Please select a file to upload.",
            status_code=400,
            code="MISSING_FILE",
        )

    try:
        document = upload_user_document(
            owner=g.current_user,
            file_storage=uploaded_file,
            declared_mime_type=uploaded_file.mimetype,
        )
    except FileValidationError as err:
        return error_response(
            message=err.message,
            status_code=err.status_code,
            code=err.code,
        )
    except DocumentServiceError as err:
        return error_response(
            message=err.message,
            status_code=err.status_code,
            code=err.code,
        )

    return success_response(
        "Document uploaded securely.",
        data={"document": serialize_document_public(document)},
        status_code=201,
    )


@documents_bp.get("")
@require_auth
@require_role("user", "admin")
def list_documents():
    """List safe metadata for documents owned by the authenticated user."""
    documents = list_owner_documents(g.current_user)
    return success_response(
        "Documents retrieved.",
        data={
            "documents": [serialize_document_public(doc) for doc in documents],
        },
    )


def _authorize_and_audit_transfer(document_id: int, action: str):
    """Verify access first, then atomically record the audit event before streaming."""
    document, file_path = get_authorized_document_for_transfer(
        g.current_user,
        document_id,
        action,
    )
    actor_role = get_document_actor_role(g.current_user, document)
    record_audit_event(
        action=action,
        actor_id=g.current_user.id,
        document_id=document.id,
        metadata={
            "outcome": "success",
            "document_name": document.original_name,
            "actor_role": actor_role,
        },
        commit=True,
    )
    return document, file_path


@documents_bp.get("/<int:document_id>/view")
@require_auth
@require_role("user", "admin")
def view_document(document_id: int):
    """Stream an authorized document securely with safe inline/attachment headers."""
    try:
        document, file_path = _authorize_and_audit_transfer(document_id, "view")
    except DocumentServiceError as err:
        return error_response(
            message=err.message,
            status_code=err.status_code,
            code=err.code,
        )
    except AuditServiceError as err:
        return error_response(
            message="Unable to record audit event for document view.",
            status_code=500,
            code=err.code,
        )

    safe_mime = get_safe_served_mime_type(document.mime_type)
    safe_name = sanitize_download_filename(document.original_name)
    inline_supported = is_inline_view_supported(safe_mime)

    response = make_response(
        send_file(
            file_path,
            mimetype=safe_mime,
            as_attachment=not inline_supported,
            download_name=safe_name,
            conditional=False,
            max_age=0,
        )
    )
    disposition_type = "inline" if inline_supported else "attachment"
    response.headers["Content-Disposition"] = f'{disposition_type}; filename="{safe_name}"'
    return _apply_transfer_security_headers(response)


@documents_bp.get("/<int:document_id>/download")
@require_auth
@require_role("user", "admin")
def download_document(document_id: int):
    """Stream an authorized document securely as a file download attachment."""
    try:
        document, file_path = _authorize_and_audit_transfer(document_id, "download")
    except DocumentServiceError as err:
        return error_response(
            message=err.message,
            status_code=err.status_code,
            code=err.code,
        )
    except AuditServiceError as err:
        return error_response(
            message="Unable to record audit event for document download.",
            status_code=500,
            code=err.code,
        )

    safe_mime = get_safe_served_mime_type(document.mime_type)
    safe_name = sanitize_download_filename(document.original_name)

    response = make_response(
        send_file(
            file_path,
            mimetype=safe_mime,
            as_attachment=True,
            download_name=safe_name,
            conditional=False,
            max_age=0,
        )
    )
    response.headers["Content-Disposition"] = f'attachment; filename="{safe_name}"'
    return _apply_transfer_security_headers(response)


@documents_bp.post("/<int:document_id>/share")
@require_auth
@require_role("user", "admin")
@require_csrf
def share_document(document_id: int):
    """Share an owned document with a registered recipient using 'view' or 'download'."""
    payload = request.get_json(silent=True) or {}
    recipient_email = payload.get("recipient_email") or payload.get("email") or ""
    permission = payload.get("permission")

    try:
        share = share_document_with_recipient(
            owner=g.current_user,
            document_id=document_id,
            recipient_email=recipient_email,
            permission=permission,
        )
    except ShareServiceError as err:
        return error_response(
            message=err.message,
            status_code=err.status_code,
            code=err.code,
        )

    return success_response(
        "Document shared successfully.",
        data={"share": serialize_share_for_owner(share)},
        status_code=201,
    )


@documents_bp.get("/<int:document_id>/shares")
@require_auth
@require_role("user", "admin")
def get_document_shares(document_id: int):
    """List active sharing rules for an owned document."""
    try:
        shares = list_document_shares(g.current_user, document_id)
    except ShareServiceError as err:
        return error_response(
            message=err.message,
            status_code=err.status_code,
            code=err.code,
        )

    return success_response(
        "Document shares retrieved.",
        data={"shares": [serialize_share_for_owner(item) for item in shares]},
    )


@documents_bp.delete("/<int:document_id>")
@require_auth
@require_role("user", "admin")
@require_csrf
def delete_document(document_id: int):
    """Soft-delete an owned document while retaining metadata, shares, and audit history."""
    try:
        document, already_deleted = soft_delete_document(g.current_user, document_id)
    except DocumentServiceError as err:
        return error_response(
            message=err.message,
            status_code=err.status_code,
            code=err.code,
        )

    return success_response(
        "Document was already deleted." if already_deleted else "Document deleted successfully.",
        data={
            "document": serialize_document_public(document),
            "already_deleted": already_deleted,
        },
        status_code=200,
    )


@documents_bp.get("/audit-logs")
@require_auth
@require_role("user", "admin")
def get_owner_documents_audit_logs():
    """Return read-only audit events strictly for documents owned by `g.current_user`."""
    action_filter = request.args.get("action")
    raw_doc_id = request.args.get("document_id")
    parsed_doc_id = None
    if raw_doc_id is not None and raw_doc_id.strip():
        try:
            parsed_doc_id = int(raw_doc_id)
        except ValueError:
            return error_response(
                message="Invalid document ID filter.",
                status_code=400,
                code="INVALID_DOCUMENT_ID",
            )

    raw_limit = request.args.get("limit", "200")
    try:
        limit = int(raw_limit)
    except ValueError:
        limit = 200

    try:
        entries = list_audit_logs_for_owner_documents(
            g.current_user,
            document_id=parsed_doc_id,
            action=action_filter,
            limit=limit,
        )
    except AuditServiceError as err:
        return error_response(
            message=err.message,
            status_code=err.status_code,
            code=err.code,
        )

    return success_response(
        "Owned document audit logs retrieved.",
        data={
            "audit_logs": [serialize_audit_log_owner(entry) for entry in entries],
        },
    )


@documents_bp.get("/<int:document_id>/audit-logs")
@require_auth
@require_role("user", "admin")
def get_single_document_audit_logs(document_id: int):
    """Return read-only audit events for one active document to its owner or an admin."""
    action_filter = request.args.get("action")
    raw_limit = request.args.get("limit", "200")
    try:
        limit = int(raw_limit)
    except ValueError:
        limit = 200

    try:
        document, entries = list_audit_logs_for_document(
            g.current_user,
            document_id,
            action=action_filter,
            limit=limit,
        )
    except AuditServiceError as err:
        return error_response(
            message=err.message,
            status_code=err.status_code,
            code=err.code,
        )

    return success_response(
        "Document audit logs retrieved.",
        data={
            "document": serialize_document_public(document),
            "audit_logs": [serialize_audit_log_owner(entry) for entry in entries],
        },
    )
