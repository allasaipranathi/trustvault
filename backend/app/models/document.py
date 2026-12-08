"""Document ORM model for private encrypted/stored vault file metadata."""

from app.extensions import db
from app.models.user import utcnow


class Document(db.Model):
    """Stored document metadata persisted in MySQL `documents` table."""

    __tablename__ = "documents"
    __table_args__ = {
        "mysql_engine": "InnoDB",
        "mysql_charset": "utf8mb4",
        "mysql_collate": "utf8mb4_unicode_ci",
    }

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    owner_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    original_name = db.Column(db.String(255), nullable=False)
    # Private storage key only; never store public URLs
    storage_path = db.Column(db.String(500), unique=True, nullable=False)
    mime_type = db.Column(db.String(150), nullable=False)
    size_bytes = db.Column(db.BigInteger, nullable=False)
    checksum_sha256 = db.Column(db.String(64), nullable=True, index=True)
    uploaded_at = db.Column(
        db.TIMESTAMP,
        nullable=False,
        default=utcnow,
        server_default=db.text("CURRENT_TIMESTAMP"),
    )
    deleted_at = db.Column(db.DateTime(timezone=True), nullable=True, index=True)

    owner = db.relationship("User", back_populates="documents")
    shares = db.relationship("Share", back_populates="document", lazy="dynamic")
    audit_logs = db.relationship("AuditLog", back_populates="document", lazy="dynamic")
