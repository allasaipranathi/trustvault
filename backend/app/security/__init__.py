"""Core TRUSTVAULT backend security modules."""

from app.security.authentication import (
    authenticate_session_token,
    get_authenticated_user,
    load_current_session,
    require_auth,
)
from app.security.authorization import (
    ALLOWED_DOCUMENT_ACTIONS,
    authorize_document_action,
    get_active_share,
    get_document_actor_role,
    is_admin,
    is_document_owner,
    require_role,
)
from app.security.csrf import (
    issue_preauth_csrf_token,
    register_csrf_protection,
    require_csrf,
    validate_csrf_request,
    verify_preauth_csrf_token,
    verify_session_csrf_token,
)
from app.security.file_validation import (
    ALLOWED_EXTENSION_MIMES,
    DEFAULT_MAX_FILE_SIZE_BYTES,
    FileValidationError,
    ValidatedFile,
    sniff_content_mime,
    validate_filename,
    validate_upload_file,
)
from app.security.security_headers import (
    build_content_security_policy,
    register_security_headers,
)

__all__ = [
    "ALLOWED_DOCUMENT_ACTIONS",
    "ALLOWED_EXTENSION_MIMES",
    "DEFAULT_MAX_FILE_SIZE_BYTES",
    "FileValidationError",
    "ValidatedFile",
    "authenticate_session_token",
    "authorize_document_action",
    "build_content_security_policy",
    "get_active_share",
    "get_authenticated_user",
    "get_document_actor_role",
    "is_admin",
    "is_document_owner",
    "issue_preauth_csrf_token",
    "load_current_session",
    "register_csrf_protection",
    "register_security_headers",
    "require_auth",
    "require_csrf",
    "require_role",
    "sniff_content_mime",
    "validate_csrf_request",
    "validate_filename",
    "validate_upload_file",
    "verify_preauth_csrf_token",
    "verify_session_csrf_token",
]
