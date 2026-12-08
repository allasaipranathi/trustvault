"""Compatibility re-exports delegating to `app.security` modules."""

from app.security.authentication import (
    get_authenticated_user,
    load_current_session,
    require_auth,
)
from app.security.authorization import require_role

__all__ = [
    "get_authenticated_user",
    "load_current_session",
    "require_auth",
    "require_role",
]
