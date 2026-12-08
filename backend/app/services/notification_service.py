"""Persistent notification creation, dynamic RBAC serialization, and read-tracking services."""

from typing import Any

from sqlalchemy.orm import joinedload

from app.extensions import db
from app.models import Document, Notification, Share, User
from app.models.user import utcnow


class NotificationServiceError(Exception):
    """Domain error raised for notification lookup or validation issues."""

    def __init__(self, message: str, status_code: int = 400, code: str = "NOTIFICATION_ERROR"):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.code = code


def _has_existing_dedupe(recipient_user_id: int, dedupe_key: str | None) -> bool:
    if not dedupe_key:
        return False
    for pending in db.session.new:
        if (
            isinstance(pending, Notification)
            and pending.recipient_user_id == recipient_user_id
            and pending.dedupe_key == dedupe_key
        ):
            return True
    return (
        Notification.query.filter_by(
            recipient_user_id=recipient_user_id,
            dedupe_key=dedupe_key,
        ).first()
        is not None
    )


def create_notification(
    *,
    recipient_user_id: int,
    event_type: str,
    title: str,
    message: str,
    actor_user_id: int | None = None,
    document_id: int | None = None,
    share_id: int | None = None,
    metadata: dict[str, Any] | None = None,
    dedupe_key: str | None = None,
    commit: bool = False,
) -> Notification | None:
    """Create a notification idempotently inside the caller's transaction."""
    if _has_existing_dedupe(recipient_user_id, dedupe_key):
        return None

    notif = Notification(
        recipient_user_id=recipient_user_id,
        actor_user_id=actor_user_id,
        document_id=document_id,
        share_id=share_id,
        event_type=event_type,
        title=title[:160],
        message=message[:500],
        metadata_json=metadata or {},
        dedupe_key=dedupe_key[:160] if dedupe_key else None,
        created_at=utcnow(),
    )
    db.session.add(notif)
    if commit:
        db.session.commit()
    return notif


def create_share_notification(
    *,
    share: Share,
    document: Document,
    actor: User,
    recipient: User,
    commit: bool = False,
) -> Notification | None:
    """Create a recipient share notification transactionally after successful share creation."""
    perm_label = (share.permission or "view").upper()
    return create_notification(
        recipient_user_id=recipient.id,
        actor_user_id=actor.id,
        document_id=document.id,
        share_id=share.id,
        event_type="share_granted",
        title="Document Shared With You",
        message=f"{actor.name} shared a document with {perm_label} access.",
        metadata={
            "sender_name": actor.name,
            "permission": share.permission,
        },
        dedupe_key=f"share_granted:share:{share.id}",
        commit=commit,
    )


def create_admin_system_notifications(
    *,
    event_type: str,
    title: str,
    message: str,
    dedupe_prefix: str,
    metadata: dict[str, Any] | None = None,
    commit: bool = False,
) -> list[Notification]:
    """Send safe system-event alerts to active administrator accounts without private file leaks."""
    admins = User.query.filter(User.role == "admin").all()
    created: list[Notification] = []
    for admin in admins:
        notif = create_notification(
            recipient_user_id=admin.id,
            actor_user_id=None,
            document_id=None,
            share_id=None,
            event_type=event_type,
            title=title,
            message=message,
            metadata=metadata or {},
            dedupe_key=f"{dedupe_prefix}:admin:{admin.id}",
            commit=False,
        )
        if notif is not None:
            created.append(notif)
    if commit and created:
        db.session.commit()
    return created


def serialize_notification_for_user(notification: Notification, user: User) -> dict[str, Any]:
    """Serialize a notification while enforcing live DB document/share authorization."""
    meta = dict(notification.metadata_json or {})
    sender_name = (
        notification.actor.name
        if notification.actor is not None
        else meta.get("sender_name") or "TrustVault User"
    )
    is_read = notification.read_at is not None

    document_name: str | None = None
    permission: str | None = meta.get("permission")
    access_status = "system"
    is_revoked = False
    target_url: str | None = None
    safe_message = notification.message

    if notification.event_type == "share_granted":
        from app.security.authorization import authorize_document_action

        doc = notification.document
        share = notification.share
        authorized = (
            doc is not None
            and doc.deleted_at is None
            and share is not None
            and share.revoked_at is None
            and share.shared_with_user_id == user.id
            and authorize_document_action(
                user,
                doc,
                "view",
                allow_admin=True,
                allow_recipient=True,
            )
        )
        if authorized:
            document_name = doc.original_name
            permission = share.permission
            access_status = "active"
            target_url = f"/shared-with-me?documentId={doc.id}"
            safe_message = f'{sender_name} shared "{doc.original_name}" ({permission.upper()} access).'
        else:
            is_revoked = True
            access_status = "revoked"
            document_name = None
            permission = None
            target_url = None
            safe_message = f"{sender_name} shared a document with you, but access has been revoked or removed."
    elif notification.event_type in {"admin_user_registered", "admin_security_alert"}:
        if user.role == "admin":
            target_url = "/admin" if notification.event_type == "admin_user_registered" else "/audit-logs"

    return {
        "id": notification.id,
        "event_type": notification.event_type,
        "title": notification.title,
        "message": safe_message,
        "sender_name": sender_name if notification.event_type == "share_granted" else "TrustVault System",
        "document_id": notification.document_id if access_status == "active" else None,
        "document_name": document_name,
        "permission": permission,
        "access_status": access_status,
        "is_revoked": is_revoked,
        "target_url": target_url,
        "is_read": is_read,
        "created_at": notification.created_at.isoformat() if notification.created_at else None,
        "read_at": notification.read_at.isoformat() if notification.read_at else None,
    }


def get_unread_notification_count(user: User) -> int:
    """Count unread notifications belonging strictly to `user`."""
    return int(
        Notification.query.filter(
            Notification.recipient_user_id == user.id,
            Notification.read_at.is_(None),
        ).count()
    )


def list_user_notifications(
    user: User,
    *,
    status: str = "all",
    limit: int = 25,
) -> list[Notification]:
    """List notifications strictly belonging to `user`, filtered by read status."""
    normalized_status = (status or "all").strip().lower()
    if normalized_status not in {"all", "unread", "read"}:
        raise NotificationServiceError(
            "Invalid status filter. Allowed values are 'all', 'unread', or 'read'.",
            status_code=400,
            code="INVALID_STATUS_FILTER",
        )

    bounded_limit = max(1, min(int(limit), 100))
    query = Notification.query.options(
        joinedload(Notification.actor),
        joinedload(Notification.document),
        joinedload(Notification.share),
    ).filter(Notification.recipient_user_id == user.id)

    if normalized_status == "unread":
        query = query.filter(Notification.read_at.is_(None))
    elif normalized_status == "read":
        query = query.filter(Notification.read_at.is_not(None))

    return (
        query.order_by(Notification.created_at.desc(), Notification.id.desc())
        .limit(bounded_limit)
        .all()
    )


def mark_notification_read(user: User, notification_id: int) -> Notification:
    """Mark a single notification belonging to `user` as read (idempotent)."""
    if notification_id is None or notification_id <= 0:
        raise NotificationServiceError(
            "Notification not found.",
            status_code=404,
            code="NOTIFICATION_NOT_FOUND",
        )

    notif = Notification.query.filter_by(
        id=notification_id,
        recipient_user_id=user.id,
    ).first()
    if notif is None:
        raise NotificationServiceError(
            "Notification not found.",
            status_code=404,
            code="NOTIFICATION_NOT_FOUND",
        )

    if notif.read_at is None:
        notif.read_at = utcnow()
        db.session.commit()
    return notif


def mark_all_notifications_read(user: User) -> int:
    """Mark all unread notifications belonging strictly to `user` as read."""
    now = utcnow()
    updated = (
        Notification.query.filter(
            Notification.recipient_user_id == user.id,
            Notification.read_at.is_(None),
        ).update({"read_at": now}, synchronize_session=False)
    )
    db.session.commit()
    return int(updated or 0)
