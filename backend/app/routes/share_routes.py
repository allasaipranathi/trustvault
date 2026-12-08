"""Authenticated share listing and immediate revocation endpoints."""

from flask import Blueprint, g, request

from app.security import require_auth, require_csrf, require_role
from app.services import (
    ShareServiceError,
    list_shares_by_me,
    list_shares_with_me,
    revoke_share_grant,
    serialize_share_for_owner,
    serialize_shared_with_me,
)
from app.utils import error_response, success_response

shares_bp = Blueprint("shares", __name__, url_prefix="/api/shares")


@shares_bp.get("/shared-with-me")
@require_auth
@require_role("user", "admin")
def shared_with_me():
    """Return active and revoked shares for the authenticated recipient."""
    status_filter = request.args.get("status", "all")
    try:
        shares = list_shares_with_me(g.current_user, status=status_filter)
    except ShareServiceError as err:
        return error_response(
            message=err.message,
            status_code=err.status_code,
            code=err.code,
        )

    return success_response(
        "Shared documents retrieved.",
        data={"shares": [serialize_shared_with_me(item) for item in shares]},
    )


@shares_bp.get("/shared-by-me")
@require_auth
@require_role("user", "admin")
def shared_by_me():
    """Return shares belonging to documents owned by the authenticated user."""
    status_filter = request.args.get("status", "active")
    try:
        shares = list_shares_by_me(g.current_user, status=status_filter)
    except ShareServiceError as err:
        return error_response(
            message=err.message,
            status_code=err.status_code,
            code=err.code,
        )

    return success_response(
        "Outgoing shares retrieved.",
        data={"shares": [serialize_share_for_owner(item) for item in shares]},
    )


@shares_bp.delete("/<int:share_id>")
@require_auth
@require_role("user", "admin")
@require_csrf
def revoke_share(share_id: int):
    """Immediately revoke an owned document share without deleting share history."""
    try:
        share, already_revoked = revoke_share_grant(g.current_user, share_id)
    except ShareServiceError as err:
        return error_response(
            message=err.message,
            status_code=err.status_code,
            code=err.code,
        )

    message = (
        "Share access was already revoked."
        if already_revoked
        else "Share access revoked immediately."
    )
    return success_response(
        message,
        data={
            "share": serialize_share_for_owner(share),
            "already_revoked": already_revoked,
        },
    )
