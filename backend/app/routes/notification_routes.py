"""Authenticated notification endpoints scoped strictly to the logged-in user."""

from flask import Blueprint, g, request

from app.middleware import require_auth, require_csrf
from app.services.notification_service import (
    NotificationServiceError,
    get_unread_notification_count,
    list_user_notifications,
    mark_all_notifications_read,
    mark_notification_read,
    serialize_notification_for_user,
)
from app.utils import error_response, success_response

notifications_bp = Blueprint("notifications", __name__, url_prefix="/api/notifications")


@notifications_bp.get("")
@require_auth
def get_notifications():
    """Return paginated notifications and unread count strictly for `g.current_user`."""
    status_filter = request.args.get("status", "all")
    unread_only = str(request.args.get("unread_only", "")).strip().lower() == "true"
    if unread_only:
        status_filter = "unread"

    raw_limit = request.args.get("limit", "25")
    try:
        limit = int(raw_limit)
    except ValueError:
        limit = 25

    try:
        items = list_user_notifications(
            g.current_user,
            status=status_filter,
            limit=limit,
        )
    except NotificationServiceError as err:
        return error_response(
            message=err.message,
            status_code=err.status_code,
            code=err.code,
        )

    unread_count = get_unread_notification_count(g.current_user)
    return success_response(
        "Notifications retrieved.",
        data={
            "notifications": [
                serialize_notification_for_user(item, g.current_user)
                for item in items
            ],
            "unread_count": unread_count,
        },
    )


@notifications_bp.get("/unread-count")
@require_auth
def get_unread_count():
    """Return unread notification count strictly for `g.current_user`."""
    unread_count = get_unread_notification_count(g.current_user)
    return success_response(
        "Unread notification count retrieved.",
        data={"unread_count": unread_count},
    )


@notifications_bp.post("/<int:notification_id>/read")
@require_auth
@require_csrf
def read_single_notification(notification_id: int):
    """Mark one notification belonging to `g.current_user` as read."""
    try:
        notif = mark_notification_read(g.current_user, notification_id)
    except NotificationServiceError as err:
        return error_response(
            message=err.message,
            status_code=err.status_code,
            code=err.code,
        )

    unread_count = get_unread_notification_count(g.current_user)
    return success_response(
        "Notification marked as read.",
        data={
            "notification": serialize_notification_for_user(notif, g.current_user),
            "unread_count": unread_count,
        },
    )


@notifications_bp.post("/read-all")
@require_auth
@require_csrf
def read_all_notifications():
    """Mark all unread notifications belonging to `g.current_user` as read."""
    marked_count = mark_all_notifications_read(g.current_user)
    return success_response(
        "All notifications marked as read.",
        data={
            "marked_count": marked_count,
            "unread_count": 0,
        },
    )
