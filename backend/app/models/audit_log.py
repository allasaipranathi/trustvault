"""Tamper-evident hash-chained audit log ORM model."""

from app.extensions import db
from app.models.user import utcnow

ALLOWED_AUDIT_ACTIONS = (
    "login",
    "upload",
    "share",
    "revoke",
    "view",
    "download",
    "delete",
)


class AuditLog(db.Model):
    """Immutable audit log entry persisted in MySQL `audit_logs` table."""

    __tablename__ = "audit_logs"
    __table_args__ = (
        db.CheckConstraint(
            "action IN ('login', 'upload', 'share', 'revoke', 'view', 'download', 'delete')",
            name="ck_audit_logs_allowed_action",
        ),
        {
            "mysql_engine": "InnoDB",
            "mysql_charset": "utf8mb4",
            "mysql_collate": "utf8mb4_unicode_ci",
        },
    )

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    # Nullable for unknown-account failed logins; SET NULL preserves audit history
    actor_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    action = db.Column(db.String(50), nullable=False, index=True)
    # SET NULL preserves audit history even if referenced document is removed
    document_id = db.Column(
        db.Integer,
        db.ForeignKey("documents.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    # Mapped to SQL column `metadata` because `metadata` is reserved on db.Model
    event_metadata = db.Column("metadata", db.JSON, nullable=True)
    timestamp = db.Column(
        db.TIMESTAMP,
        nullable=False,
        default=utcnow,
        server_default=db.text("CURRENT_TIMESTAMP"),
        index=True,
    )
    previous_hash = db.Column(db.String(64), nullable=True)
    current_hash = db.Column(db.String(64), unique=True, nullable=False)

    actor = db.relationship("User", back_populates="audit_logs")
    document = db.relationship("Document", back_populates="audit_logs")
