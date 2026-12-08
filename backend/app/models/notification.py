"""Persistent Notification ORM model for TRUSTVAULT share and admin system alerts."""

from app.extensions import db
from app.models.user import utcnow

ALLOWED_NOTIFICATION_TYPES = frozenset({
    "share_granted",
    "admin_user_registered",
    "admin_security_alert",
})


class Notification(db.Model):
    """Per-user persistent notification stored in MySQL `notifications` table."""

    __tablename__ = "notifications"
    __table_args__ = (
        db.UniqueConstraint(
            "recipient_user_id",
            "dedupe_key",
            name="uq_notifications_recipient_dedupe",
        ),
        db.Index(
            "ix_notifications_recipient_unread",
            "recipient_user_id",
            "read_at",
            "created_at",
        ),
        {
            "mysql_engine": "InnoDB",
            "mysql_charset": "utf8mb4",
            "mysql_collate": "utf8mb4_unicode_ci",
        },
    )

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    recipient_user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    actor_user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    document_id = db.Column(
        db.Integer,
        db.ForeignKey("documents.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    share_id = db.Column(
        db.Integer,
        db.ForeignKey("shares.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    event_type = db.Column(db.String(50), nullable=False, index=True)
    title = db.Column(db.String(160), nullable=False)
    message = db.Column(db.String(500), nullable=False)
    metadata_json = db.Column("metadata", db.JSON, nullable=True)
    dedupe_key = db.Column(db.String(160), nullable=True)
    created_at = db.Column(
        db.TIMESTAMP,
        nullable=False,
        default=utcnow,
        server_default=db.text("CURRENT_TIMESTAMP"),
        index=True,
    )
    read_at = db.Column(db.DateTime(timezone=True), nullable=True, index=True)

    recipient = db.relationship("User", foreign_keys=[recipient_user_id], lazy="joined")
    actor = db.relationship("User", foreign_keys=[actor_user_id], lazy="joined")
    document = db.relationship("Document", foreign_keys=[document_id], lazy="joined")
    share = db.relationship("Share", foreign_keys=[share_id], lazy="joined")
