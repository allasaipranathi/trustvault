"""Deny-by-default role-based and resource-level authorization checks."""

from functools import wraps

from flask import g

from app.models import Document, Share, User
from app.utils import error_response

ALLOWED_DOCUMENT_ACTIONS = frozenset({"view", "download", "share", "revoke", "delete", "audit"})
OWNER_ALLOWED_ACTIONS = frozenset({"view", "download", "share", "revoke", "delete", "audit"})
RECIPIENT_PERMISSION_ACTIONS = {
    "view": frozenset({"view"}),
    "download": frozenset({"view", "download"}),
}


def is_admin(user: User | None) -> bool:
    """Return True only when `user` is present and holds the `admin` role."""
    return bool(user is not None and user.role == "admin")


def is_document_owner(user: User | None, document: Document | None) -> bool:
    """Return True when `user` owns the active (non-deleted) `document`."""
    if user is None or document is None or document.deleted_at is not None:
        return False
    return document.owner_id == user.id


def get_active_share(user: User | None, document: Document | None) -> Share | None:
    """Return the active (non-revoked) Share grant for `user` on `document`, or None."""
    if user is None or document is None or document.deleted_at is not None:
        return None
    return Share.query.filter_by(
        document_id=document.id,
        shared_with_user_id=user.id,
        revoked_at=None,
    ).first()


def get_document_actor_role(user: User | None, document: Document | None) -> str | None:
    """Resolve `user`'s effective role for `document` (`owner`, `admin`, `recipient`, or None)."""
    if user is None or document is None or document.deleted_at is not None:
        return None
    if document.owner_id == user.id:
        return "owner"
    if get_active_share(user, document) is not None:
        return "recipient"
    if is_admin(user):
        return "admin"
    return None


def authorize_document_action(
    user: User | None,
    document: Document | None,
    action: str,
    *,
    allow_admin: bool = False,
    allow_recipient: bool = True,
) -> bool:
    """Evaluate deny-by-default document access for owner, recipient, and optional admin.

    - Unauthenticated users, missing/soft-deleted documents, and unknown actions are denied.
    - Owners may perform `view`, `download`, `share`, `revoke`, and `delete`.
    - Recipients with active (`revoked_at IS NULL`) shares may perform only actions
      permitted by `share.permission` when `allow_recipient=True` (Phase 10+).
    - Admins are granted access only when `allow_admin=True` is explicitly specified.
    """
    if user is None or document is None or document.deleted_at is not None:
        return False
    if action not in ALLOWED_DOCUMENT_ACTIONS:
        return False

    if is_document_owner(user, document):
        return action in OWNER_ALLOWED_ACTIONS

    if allow_recipient:
        active_share = get_active_share(user, document)
        if active_share is not None:
            allowed_actions = RECIPIENT_PERMISSION_ACTIONS.get(active_share.permission, frozenset())
            if action in allowed_actions:
                return True

    if allow_admin and is_admin(user):
        return True

    return False


def require_role(*allowed_roles: str):
    """Deny-by-default RBAC decorator requiring authentication and an allowed role."""

    def decorator(view_func):
        @wraps(view_func)
        def wrapped(*args, **kwargs):
            from app.security.authentication import load_current_session

            load_current_session()
            if g.current_user is None or g.current_session is None:
                return error_response(
                    message="Authentication required. Please sign in.",
                    status_code=401,
                    code="UNAUTHORIZED",
                )
            if not allowed_roles or g.current_user.role not in allowed_roles:
                return error_response(
                    message="You do not have permission to access this resource.",
                    status_code=403,
                    code="FORBIDDEN",
                )
            return view_func(*args, **kwargs)

        return wrapped

    return decorator


__all__ = [
    "ALLOWED_DOCUMENT_ACTIONS",
    "OWNER_ALLOWED_ACTIONS",
    "RECIPIENT_PERMISSION_ACTIONS",
    "authorize_document_action",
    "get_active_share",
    "get_document_actor_role",
    "is_admin",
    "is_document_owner",
    "require_role",
]
