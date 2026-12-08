"""Session-bound and pre-auth CSRF validation for state-changing requests."""

import hmac
import secrets
from functools import wraps

from flask import Flask, current_app, g, request
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

from app.models import UserSession
from app.security.authentication import load_current_session
from app.services.auth_service import hash_session_token
from app.utils import error_response

STATE_CHANGING_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})


def _get_serializer() -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(
        current_app.config["SECRET_KEY"],
        salt="trustvault-csrf-v1",
    )


def issue_preauth_csrf_token() -> str:
    """Create a signed CSRF token for unauthenticated login/register requests."""
    nonce = secrets.token_urlsafe(24)
    return _get_serializer().dumps(nonce)


def verify_preauth_csrf_token(cookie_token: str | None, header_token: str | None) -> bool:
    """Validate pre-auth CSRF token against HttpOnly cookie and signature age."""
    if not cookie_token or not header_token:
        return False
    if not hmac.compare_digest(cookie_token, header_token):
        return False
    try:
        _get_serializer().loads(cookie_token, max_age=3600)
        return True
    except (BadSignature, SignatureExpired):
        return False


def verify_session_csrf_token(
    session_record: UserSession | None,
    header_token: str | None,
) -> bool:
    """Verify `header_token` matches the authenticated session's stored `csrf_token_hash`."""
    if session_record is None or not session_record.is_valid():
        return False
    stored_hash = session_record.csrf_token_hash
    if not header_token or not stored_hash:
        return False
    return hmac.compare_digest(hash_session_token(header_token), stored_hash)


def validate_csrf_request():
    """Validate CSRF token for the active HTTP request, returning an error response on failure."""
    if getattr(g, "_tv_csrf_verified", False):
        return None

    load_current_session()
    header_token = request.headers.get("X-CSRF-Token")

    if g.current_session is not None:
        if not verify_session_csrf_token(g.current_session, header_token):
            return error_response(
                message="Invalid or missing CSRF token.",
                status_code=403,
                code="CSRF_INVALID",
            )
        g._tv_csrf_verified = True
        return None

    csrf_cookie_name = current_app.config["CSRF_COOKIE_NAME"]
    cookie_token = request.cookies.get(csrf_cookie_name)
    if not verify_preauth_csrf_token(cookie_token, header_token):
        return error_response(
            message="Invalid or missing CSRF token. Refresh and try again.",
            status_code=403,
            code="CSRF_INVALID",
        )

    g._tv_csrf_verified = True
    return None


def require_csrf(view_func):
    """Validate X-CSRF-Token header against active session hash or signed pre-auth cookie."""

    @wraps(view_func)
    def wrapped(*args, **kwargs):
        csrf_error = validate_csrf_request()
        if csrf_error is not None:
            return csrf_error
        return view_func(*args, **kwargs)

    return wrapped


def register_csrf_protection(app: Flask) -> None:
    """Enforce CSRF validation automatically on matched state-changing API endpoints."""

    @app.before_request
    def _enforce_state_changing_csrf():
        if request.url_rule is None:
            return None
        if request.method not in request.url_rule.methods:
            return None
        if request.method not in STATE_CHANGING_METHODS:
            return None
        return validate_csrf_request()


__all__ = [
    "STATE_CHANGING_METHODS",
    "issue_preauth_csrf_token",
    "register_csrf_protection",
    "require_csrf",
    "validate_csrf_request",
    "verify_preauth_csrf_token",
    "verify_session_csrf_token",
]
