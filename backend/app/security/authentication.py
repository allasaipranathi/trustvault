"""Session-based authentication helpers bound strictly to server-side MySQL sessions."""

from functools import wraps

from flask import current_app, g, request

from app.extensions import db
from app.models import User, UserSession
from app.models.user import utcnow
from app.services.auth_service import get_valid_session, hash_session_token
from app.utils import error_response


def authenticate_session_token(raw_token: str | None) -> UserSession | None:
    """Validate an opaque session token via SHA-256 lookup, expiry, and revocation checks."""
    return get_valid_session(raw_token)


def load_current_session() -> None:
    """Resolve current user exclusively from the HttpOnly session cookie.

    Client-supplied user identifiers (headers, query parameters, or JSON body fields)
    are never trusted or used to establish authentication identity.
    """
    if getattr(request, "_tv_session_loaded", False):
        return

    cookie_name = current_app.config["SESSION_COOKIE_NAME"]
    raw_token = request.cookies.get(cookie_name)
    session_record = authenticate_session_token(raw_token)

    if session_record is not None:
        session_record.last_seen_at = utcnow()
        db.session.commit()

    g.current_session = session_record
    g.current_user = session_record.user if session_record else None
    request._tv_session_loaded = True


def get_authenticated_user() -> User | None:
    """Return the authenticated User resolved from the active server-side session."""
    load_current_session()
    return getattr(g, "current_user", None)


def require_auth(view_func):
    """Require a valid, non-expired, non-revoked server-side session."""

    @wraps(view_func)
    def wrapped(*args, **kwargs):
        load_current_session()
        if g.current_user is None or g.current_session is None:
            return error_response(
                message="Authentication required. Please sign in.",
                status_code=401,
                code="UNAUTHORIZED",
            )
        return view_func(*args, **kwargs)

    return wrapped


__all__ = [
    "authenticate_session_token",
    "get_authenticated_user",
    "hash_session_token",
    "load_current_session",
    "require_auth",
]
