"""User ORM model matching the TRUSTVAULT MySQL `users` table schema."""

from datetime import datetime, timezone

from werkzeug.security import check_password_hash, generate_password_hash

from app.extensions import db


def utcnow() -> datetime:
    """Return timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc)


class User(db.Model):
    """Registered TRUSTVAULT user persisted in MySQL `users` table."""

    __tablename__ = "users"
    __table_args__ = {
        "mysql_engine": "InnoDB",
        "mysql_charset": "utf8mb4",
        "mysql_collate": "utf8mb4_unicode_ci",
    }

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(150), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(
        db.Enum("user", "admin", name="user_role"),
        nullable=False,
        default="user",
        server_default="user",
    )
    phone_number = db.Column(db.String(30), nullable=True)
    date_of_birth = db.Column(db.Date, nullable=True)
    gender = db.Column(db.String(32), nullable=True)
    profile_photo_path = db.Column(db.String(255), nullable=True)
    created_at = db.Column(
        db.TIMESTAMP,
        nullable=True,
        default=utcnow,
        server_default=db.text("CURRENT_TIMESTAMP"),
    )

    sessions = db.relationship(
        "UserSession",
        back_populates="user",
        cascade="all, delete-orphan",
        lazy="dynamic",
    )
    documents = db.relationship(
        "Document",
        back_populates="owner",
        lazy="dynamic",
    )
    owned_shares = db.relationship(
        "Share",
        foreign_keys="Share.owner_id",
        back_populates="owner",
        lazy="dynamic",
    )
    received_shares = db.relationship(
        "Share",
        foreign_keys="Share.shared_with_user_id",
        back_populates="recipient",
        lazy="dynamic",
    )
    audit_logs = db.relationship(
        "AuditLog",
        back_populates="actor",
        lazy="dynamic",
    )

    def set_password(self, raw_password: str) -> None:
        """Hash and store password using Werkzeug's strong salted hash."""
        self.password_hash = generate_password_hash(raw_password)

    def verify_password(self, raw_password: str) -> bool:
        """Verify candidate password against the stored password hash."""
        return check_password_hash(self.password_hash, raw_password)

    @property
    def initials(self) -> str:
        """Compute up to two uppercase initials from the user's name."""
        parts = [part for part in self.name.strip().split() if part]
        if not parts:
            return "TV"
        return "".join(part[0].upper() for part in parts[:2])

    def to_dict(self) -> dict:
        """Return safe public user fields; never include password_hash or internal paths."""
        return {
            "id": self.id,
            "name": self.name,
            "full_name": self.name,
            "email": self.email,
            "role": self.role,
            "phone_number": self.phone_number,
            "date_of_birth": self.date_of_birth.isoformat() if self.date_of_birth else None,
            "gender": self.gender,
            "has_profile_photo": bool(self.profile_photo_path),
            "initials": self.initials,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
