"""Document sharing permissions ORM model with active-share uniqueness."""

from app.extensions import db
from app.models.user import utcnow


class Share(db.Model):
    """Granular document share grant persisted in MySQL `shares` table."""

    __tablename__ = "shares"
    __table_args__ = (
        db.UniqueConstraint(
            "document_id",
            "shared_with_user_id",
            "active_flag",
            name="uq_shares_active_document_recipient",
        ),
        {
            "mysql_engine": "InnoDB",
            "mysql_charset": "utf8mb4",
            "mysql_collate": "utf8mb4_unicode_ci",
        },
    )

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    document_id = db.Column(
        db.Integer,
        db.ForeignKey("documents.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    owner_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    shared_with_user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    permission = db.Column(
        db.Enum("view", "download", name="share_permission"),
        nullable=False,
    )
    created_at = db.Column(
        db.TIMESTAMP,
        nullable=False,
        default=utcnow,
        server_default=db.text("CURRENT_TIMESTAMP"),
    )
    revoked_at = db.Column(db.DateTime(timezone=True), nullable=True, index=True)
    # Generated column: 1 while active (revoked_at IS NULL), NULL once revoked.
    # Enforces uniqueness on active shares while keeping revoked rows for audit history.
    active_flag = db.Column(
        db.SmallInteger,
        db.Computed("CASE WHEN revoked_at IS NULL THEN 1 ELSE NULL END", persisted=False),
        nullable=True,
    )

    document = db.relationship("Document", back_populates="shares")
    owner = db.relationship(
        "User",
        foreign_keys=[owner_id],
        back_populates="owned_shares",
    )
    recipient = db.relationship(
        "User",
        foreign_keys=[shared_with_user_id],
        back_populates="received_shares",
    )
