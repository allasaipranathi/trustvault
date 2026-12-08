"""Singleton hash-chain anchor state ORM model for audit integrity."""

from app.extensions import db
from app.models.user import utcnow

GENESIS_AUDIT_HASH = "0" * 64


class AuditChainState(db.Model):
    """Tracks the latest hash in the TRUSTVAULT audit log chain."""

    __tablename__ = "audit_chain_state"
    __table_args__ = {
        "mysql_engine": "InnoDB",
        "mysql_charset": "utf8mb4",
        "mysql_collate": "utf8mb4_unicode_ci",
    }

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    last_hash = db.Column(db.String(64), nullable=False, default=GENESIS_AUDIT_HASH)
    updated_at = db.Column(
        db.TIMESTAMP,
        nullable=False,
        default=utcnow,
        onupdate=utcnow,
        server_default=db.text("CURRENT_TIMESTAMP"),
    )
