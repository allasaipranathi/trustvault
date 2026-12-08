"""Authentication, registration, and server-side session management services."""

import hashlib
import hmac
import os
import re
import secrets
import uuid
from datetime import date, timedelta
from pathlib import Path

from flask import current_app
from sqlalchemy.exc import IntegrityError
from werkzeug.datastructures import FileStorage

from app.extensions import db
from app.models import User, UserSession
from app.models.user import utcnow
from app.services.audit_service import record_audit_event
from app.services.storage_service import (
    StorageServiceError,
    StoredObjectStream,
    delete_private_object_quietly,
    open_private_object,
    put_private_object,
    resolve_existing_local_path,
)
from app.services.notification_service import create_admin_system_notifications

EMAIL_REGEX = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
PHONE_REGEX = re.compile(r"^[+0-9()\-\s]{7,20}$")
ALLOWED_GENDERS = frozenset({"female", "male", "non-binary", "prefer_not_to_say"})
PROFILE_PHOTO_MAX_BYTES = 2 * 1024 * 1024  # 2 MiB
PROFILE_PHOTO_EXTENSIONS = frozenset({".png", ".jpg", ".jpeg"})
_PHOTO_STORAGE_KEY_RE = re.compile(r"^[A-Za-z0-9_-]+\.(png|jpg|jpeg)$")


class AuthServiceError(Exception):
    """Domain exception carrying HTTP status code, machine code, and field errors."""

    def __init__(
        self,
        message: str,
        status_code: int = 400,
        code: str = "AUTH_ERROR",
        errors: dict[str, str] | None = None,
    ):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.code = code
        self.errors = errors


def hash_session_token(raw_token: str) -> str:
    """Hash an opaque session or CSRF token with SHA-256 before database storage."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def derive_session_csrf_token(token_hash: str) -> str:
    """Derive a per-session CSRF token from SECRET_KEY and the hashed session token."""
    secret = current_app.config["SECRET_KEY"].encode("utf-8")
    return hmac.new(secret, f"csrf:{token_hash}".encode("utf-8"), hashlib.sha256).hexdigest()


def _validate_password_fields(password: str, confirm_password: str) -> dict[str, str]:
    """Validate a new password and confirmation against TRUSTVAULT's password policy."""
    errors: dict[str, str] = {}
    if not password:
        errors["password"] = "Password is required."
    elif len(password) < 8:
        errors["password"] = "Password must be at least 8 characters."
    elif len(password) > 128:
        errors["password"] = "Password must be 128 characters or fewer."

    if not confirm_password:
        errors["confirm_password"] = "Please confirm your password."
    elif password != confirm_password:
        errors["confirm_password"] = "Passwords do not match."
    return errors


def _create_user_account(
    *,
    full_name: str,
    email: str,
    password: str,
    confirm_password: str,
    role: str,
) -> User:
    """Validate inputs, reject duplicate emails, hash password, and create a new User."""
    errors: dict[str, str] = {}
    cleaned_name = (full_name or "").strip()
    cleaned_email = (email or "").strip().lower()

    if not cleaned_name:
        errors["full_name"] = "Full name is required."
    elif len(cleaned_name) < 2 or len(cleaned_name) > 100:
        errors["full_name"] = "Full name must be between 2 and 100 characters."

    if not cleaned_email:
        errors["email"] = "Email address is required."
    elif len(cleaned_email) > 150 or not EMAIL_REGEX.match(cleaned_email):
        errors["email"] = "Please enter a valid email address (max 150 characters)."

    errors.update(_validate_password_fields(password, confirm_password))

    if errors:
        raise AuthServiceError(
            "Please fix the highlighted validation errors.",
            status_code=400,
            code="VALIDATION_ERROR",
            errors=errors,
        )

    existing = User.query.filter_by(email=cleaned_email).first()
    if existing:
        raise AuthServiceError(
            "An account with this email address already exists.",
            status_code=409,
            code="EMAIL_EXISTS",
            errors={"email": "This email address is already registered."},
        )

    user = User(
        name=cleaned_name,
        email=cleaned_email,
        role=role,
    )
    user.set_password(password)

    try:
        db.session.add(user)
        db.session.flush()
        if role == "user":
            create_admin_system_notifications(
                event_type="admin_user_registered",
                title="New User Account Registered",
                message="A new standard TrustVault account was registered.",
                dedupe_prefix=f"admin_user_reg:{user.id}",
                commit=False,
            )
        db.session.commit()
    except IntegrityError as exc:
        db.session.rollback()
        raise AuthServiceError(
            "An account with this email address already exists.",
            status_code=409,
            code="EMAIL_EXISTS",
            errors={"email": "This email address is already registered."},
        ) from exc

    return user


def register_user(
    full_name: str,
    email: str,
    password: str,
    confirm_password: str,
    requested_role: str | None = None,
) -> User:
    """Validate input, enforce role='user', hash password, and persist to MySQL."""
    if requested_role is not None and str(requested_role).strip().lower() != "user":
        raise AuthServiceError(
            "Public registration cannot assign administrative roles.",
            status_code=403,
            code="ROLE_FORBIDDEN",
        )

    return _create_user_account(
        full_name=full_name,
        email=email,
        password=password,
        confirm_password=confirm_password,
        role="user",
    )


def bootstrap_admin_user(
    full_name: str,
    email: str,
    password: str,
    confirm_password: str | None = None,
) -> User:
    """Create the initial admin account once; refuses if any admin already exists."""
    existing_admin = User.query.filter_by(role="admin").first()
    if existing_admin is not None:
        raise AuthServiceError(
            "An administrator account already exists. One-time bootstrap is refused.",
            status_code=409,
            code="ADMIN_ALREADY_EXISTS",
        )

    return _create_user_account(
        full_name=full_name,
        email=email,
        password=password,
        confirm_password=password if confirm_password is None else confirm_password,
        role="admin",
    )


def reset_admin_password(
    *,
    email: str,
    new_password: str,
    confirm_password: str,
) -> User:
    """Reset the password of an existing admin account without modifying any other fields."""
    cleaned_email = (email or "").strip().lower()
    if not cleaned_email or len(cleaned_email) > 150 or not EMAIL_REGEX.match(cleaned_email):
        raise AuthServiceError(
            "Please enter a valid administrator email address.",
            status_code=400,
            code="VALIDATION_ERROR",
            errors={"email": "Please enter a valid email address."},
        )

    admin_user = User.query.filter_by(email=cleaned_email, role="admin").first()
    if admin_user is None:
        raise AuthServiceError(
            "No matching administrator account found for this email address.",
            status_code=404,
            code="ADMIN_NOT_FOUND",
        )

    errors = _validate_password_fields(new_password, confirm_password)
    if errors:
        first_error = next(iter(errors.values()))
        raise AuthServiceError(
            first_error,
            status_code=400,
            code="VALIDATION_ERROR",
            errors=errors,
        )

    admin_user.set_password(new_password)
    db.session.commit()
    return admin_user


def create_admin_user(
    full_name: str,
    email: str,
    password: str,
    confirm_password: str | None = None,
    *,
    authorized_admin: User | None = None,
) -> User:
    """Create an admin account via one-time bootstrap or explicit admin authorization."""
    existing_admin = User.query.filter_by(role="admin").first()
    if existing_admin is not None:
        if authorized_admin is None or authorized_admin.role != "admin":
            raise AuthServiceError(
                "An administrator account already exists. Creating additional admins requires explicit admin authorization.",
                status_code=403,
                code="ADMIN_ALREADY_EXISTS",
            )

    return _create_user_account(
        full_name=full_name,
        email=email,
        password=password,
        confirm_password=password if confirm_password is None else confirm_password,
        role="admin",
    )


def reset_admin_password(
    *,
    email: str,
    new_password: str,
    confirm_password: str,
) -> User:
    """Reset the password of an existing admin account without modifying any other fields."""
    cleaned_email = (email or "").strip().lower()
    if not cleaned_email or len(cleaned_email) > 150 or not EMAIL_REGEX.match(cleaned_email):
        raise AuthServiceError(
            "Please enter a valid administrator email address.",
            status_code=400,
            code="VALIDATION_ERROR",
            errors={"email": "Please enter a valid email address."},
        )

    admin_user = User.query.filter_by(email=cleaned_email, role="admin").first()
    if admin_user is None:
        raise AuthServiceError(
            "No matching administrator account found for this email address.",
            status_code=404,
            code="ADMIN_NOT_FOUND",
        )

    errors = _validate_password_fields(new_password, confirm_password)
    if errors:
        first_error = next(iter(errors.values()))
        raise AuthServiceError(
            first_error,
            status_code=400,
            code="VALIDATION_ERROR",
            errors=errors,
        )

    admin_user.set_password(new_password)
    db.session.commit()
    return admin_user


def authenticate_user(email: str, password: str) -> User:
    """Validate credentials against MySQL user records."""
    errors: dict[str, str] = {}
    cleaned_email = (email or "").strip().lower()

    if not cleaned_email:
        errors["email"] = "Email address is required."
    elif not EMAIL_REGEX.match(cleaned_email):
        errors["email"] = "Please enter a valid email address."

    if not password:
        errors["password"] = "Password is required."

    if errors:
        raise AuthServiceError(
            "Please enter both email address and password.",
            status_code=400,
            code="VALIDATION_ERROR",
            errors=errors,
        )

    user = User.query.filter_by(email=cleaned_email).first()
    if not user or not user.verify_password(password):
        raise AuthServiceError(
            "Invalid email address or password.",
            status_code=401,
            code="INVALID_CREDENTIALS",
        )

    return user


def create_user_session(
    user: User,
    ttl_hours: int = 24,
    previous_raw_token: str | None = None,
    *,
    record_audit: bool = False,
) -> tuple[str, str, UserSession]:
    """Rotate any prior session and persist a fresh hashed opaque session & CSRF hash."""
    now = utcnow()
    if previous_raw_token:
        prev_hash = hash_session_token(previous_raw_token)
        previous_session = UserSession.query.filter_by(
            token_hash=prev_hash,
            revoked_at=None,
        ).first()
        if previous_session:
            previous_session.revoked_at = now

    raw_token = secrets.token_urlsafe(32)
    token_hash = hash_session_token(raw_token)
    raw_csrf = derive_session_csrf_token(token_hash)

    session_record = UserSession(
        user_id=user.id,
        token_hash=token_hash,
        csrf_token_hash=hash_session_token(raw_csrf),
        created_at=now,
        expires_at=now + timedelta(hours=ttl_hours),
        last_seen_at=now,
    )

    db.session.add(session_record)
    if record_audit:
        record_audit_event(
            action="login",
            actor_id=user.id,
            metadata={"outcome": "success", "email": user.email},
            commit=False,
        )
    db.session.commit()
    return raw_token, raw_csrf, session_record


def get_valid_session(raw_token: str | None) -> UserSession | None:
    """Return active, non-expired UserSession matching the raw cookie token."""
    if not raw_token:
        return None
    token_hash = hash_session_token(raw_token)
    session_record = UserSession.query.filter_by(token_hash=token_hash).first()
    if not session_record or not session_record.is_valid():
        return None
    if not session_record.user:
        return None
    return session_record


def ensure_session_csrf_token(session_record: UserSession) -> str:
    """Return the session's derived CSRF token, syncing legacy rows if needed."""
    raw_csrf = derive_session_csrf_token(session_record.token_hash)
    expected_hash = hash_session_token(raw_csrf)
    if session_record.csrf_token_hash != expected_hash:
        session_record.csrf_token_hash = expected_hash
        db.session.commit()
    return raw_csrf


def revoke_session(raw_token: str | None) -> bool:
    """Revoke an existing server-side session in MySQL."""
    if not raw_token:
        return False
    token_hash = hash_session_token(raw_token)
    session_record = UserSession.query.filter_by(
        token_hash=token_hash,
        revoked_at=None,
    ).first()
    if not session_record:
        return False
    session_record.revoked_at = utcnow()
    db.session.commit()
    return True


def _resolve_profile_photo_root() -> Path:
    """Resolve and ensure the private profile photo storage directory exists."""
    configured = current_app.config.get("PROFILE_PHOTO_STORAGE_DIR")
    if not configured:
        raise AuthServiceError(
            "Profile photo storage directory is not configured.",
            status_code=500,
            code="STORAGE_CONFIG_ERROR",
        )
    storage_root = Path(configured).resolve()
    storage_root.mkdir(parents=True, exist_ok=True)
    return storage_root


def _remove_photo_quietly(target_path: Path | None) -> None:
    if target_path is None:
        return
    try:
        if target_path.exists():
            target_path.unlink()
    except OSError:
        pass


def resolve_user_profile_photo_path(storage_key: str | None) -> Path | None:
    """Resolve an existing stored profile photo safely inside local private storage."""
    if not storage_key or not _PHOTO_STORAGE_KEY_RE.match(storage_key):
        return None
    try:
        return resolve_existing_local_path(
            storage_key=storage_key,
            local_dir=current_app.config.get("PROFILE_PHOTO_STORAGE_DIR"),
            not_found_message="Profile photo not found.",
            not_found_code="PHOTO_NOT_FOUND",
        )
    except StorageServiceError:
        return None


def get_user_profile_photo_stream(user: User | None) -> tuple[StoredObjectStream, str] | None:
    """Open the authenticated user's profile photo stream from private storage."""
    if user is None or not user.profile_photo_path:
        return None
    storage_key = user.profile_photo_path
    if not _PHOTO_STORAGE_KEY_RE.match(storage_key):
        return None
    try:
        stored = open_private_object(
            namespace="profile_photos",
            storage_key=storage_key,
            local_dir=current_app.config.get("PROFILE_PHOTO_STORAGE_DIR"),
            not_found_message="Profile photo not found.",
            not_found_code="PHOTO_NOT_FOUND",
        )
    except StorageServiceError as err:
        if err.status_code == 404:
            return None
        raise AuthServiceError(err.message, status_code=err.status_code, code=err.code) from err

    mime = "image/png" if storage_key.lower().endswith(".png") else "image/jpeg"
    return stored, mime


def update_user_profile(user: User, payload: dict) -> User:
    """Validate and persist optional personal profile edits strictly for `user`."""
    if user is None or user.id is None:
        raise AuthServiceError(
            "Authentication required to update profile.",
            status_code=401,
            code="UNAUTHORIZED",
        )

    if "role" in payload and str(payload.get("role") or "").strip().lower() != user.role:
        raise AuthServiceError(
            "Account role cannot be modified.",
            status_code=403,
            code="ROLE_FORBIDDEN",
        )

    for id_key in ("id", "user_id"):
        if id_key in payload and payload.get(id_key) is not None:
            if str(payload.get(id_key)).strip() != str(user.id):
                raise AuthServiceError(
                    "You cannot modify another user's profile.",
                    status_code=403,
                    code="FORBIDDEN",
                )

    errors: dict[str, str] = {}

    if "email" in payload and payload.get("email") is not None:
        submitted_email = str(payload.get("email")).strip().lower()
        if submitted_email != (user.email or "").lower():
            errors["email"] = "Email address cannot be modified without verification."

    raw_name = payload.get("name") if "name" in payload else payload.get("full_name")
    cleaned_name = str(raw_name or "").strip()
    if not cleaned_name or len(cleaned_name) < 2 or len(cleaned_name) > 100:
        errors["full_name"] = "Full name must be between 2 and 100 characters."

    cleaned_phone = user.phone_number
    if "phone_number" in payload:
        raw_phone = str(payload.get("phone_number") or "").strip()
        if not raw_phone:
            cleaned_phone = None
        else:
            digits = re.sub(r"\D", "", raw_phone)
            if not PHONE_REGEX.match(raw_phone) or len(digits) < 7 or len(digits) > 15:
                errors["phone_number"] = "Please enter a valid phone number (7 to 15 digits)."
            else:
                cleaned_phone = raw_phone

    parsed_dob = user.date_of_birth
    if "date_of_birth" in payload:
        raw_dob = str(payload.get("date_of_birth") or "").strip()
        if not raw_dob:
            parsed_dob = None
        else:
            try:
                candidate_dob = date.fromisoformat(raw_dob)
            except ValueError:
                errors["date_of_birth"] = "Date of birth must be in YYYY-MM-DD format."
            else:
                if candidate_dob > date.today():
                    errors["date_of_birth"] = "Date of birth cannot be in the future."
                elif candidate_dob < date(1900, 1, 1):
                    errors["date_of_birth"] = "Please enter a valid date of birth after 1900."
                else:
                    parsed_dob = candidate_dob

    cleaned_gender = user.gender
    if "gender" in payload:
        raw_gender = str(payload.get("gender") or "").strip().lower()
        if not raw_gender:
            cleaned_gender = None
        elif raw_gender not in ALLOWED_GENDERS:
            errors["gender"] = "Please select a valid gender option."
        else:
            cleaned_gender = raw_gender

    if errors:
        raise AuthServiceError(
            "Please fix the highlighted validation errors.",
            status_code=400,
            code="VALIDATION_ERROR",
            errors=errors,
        )

    user.name = cleaned_name
    user.phone_number = cleaned_phone
    user.date_of_birth = parsed_dob
    user.gender = cleaned_gender
    db.session.commit()
    return user


def upload_user_profile_photo(
    user: User,
    file_storage: FileStorage,
    declared_mime_type: str | None = None,
) -> User:
    """Validate PNG/JPG magic bytes, store privately under UUID key, and link to user."""
    if user is None or user.id is None:
        raise AuthServiceError(
            "Authentication required to update profile photo.",
            status_code=401,
            code="UNAUTHORIZED",
        )

    stream = file_storage.stream
    try:
        stream.seek(0)
    except (AttributeError, OSError):
        pass

    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = stream.read(65536)
        if not chunk:
            break
        total += len(chunk)
        chunks.append(chunk)
        if total > PROFILE_PHOTO_MAX_BYTES:
            break
    raw_bytes = b"".join(chunks)

    from app.security.file_validation import FileValidationError, validate_upload_file

    try:
        validated = validate_upload_file(
            raw_filename=file_storage.filename,
            content=raw_bytes,
            declared_mime_type=declared_mime_type,
            max_size_bytes=PROFILE_PHOTO_MAX_BYTES,
        )
    except FileValidationError as exc:
        raise AuthServiceError(
            exc.message,
            status_code=exc.status_code,
            code=exc.code,
        ) from exc

    if validated.extension not in PROFILE_PHOTO_EXTENSIONS:
        raise AuthServiceError(
            "Profile photo must be a PNG or JPG image.",
            status_code=400,
            code="INVALID_FILE_TYPE",
        )

    new_key = f"{uuid.uuid4().hex}{validated.extension}"
    local_dir = current_app.config.get("PROFILE_PHOTO_STORAGE_DIR")
    try:
        put_private_object(
            namespace="profile_photos",
            storage_key=new_key,
            content=raw_bytes,
            content_type=validated.detected_mime_type,
            local_dir=local_dir,
        )
    except StorageServiceError as err:
        raise AuthServiceError(
            err.message,
            status_code=err.status_code,
            code=err.code,
        ) from err

    previous_key = user.profile_photo_path
    user.profile_photo_path = new_key
    try:
        db.session.commit()
    except Exception as exc:
        db.session.rollback()
        delete_private_object_quietly(
            namespace="profile_photos",
            storage_key=new_key,
            local_dir=local_dir,
        )
        raise AuthServiceError(
            "Unable to save profile photo.",
            status_code=500,
            code="PROFILE_PHOTO_ERROR",
        ) from exc

    if previous_key and previous_key != new_key:
        delete_private_object_quietly(
            namespace="profile_photos",
            storage_key=previous_key,
            local_dir=local_dir,
        )
    return user


def delete_user_profile_photo(user: User) -> User:
    """Remove the authenticated user's stored profile photo cleanly."""
    if user is None or user.id is None:
        raise AuthServiceError(
            "Authentication required.",
            status_code=401,
            code="UNAUTHORIZED",
        )

    previous_key = user.profile_photo_path
    user.profile_photo_path = None
    db.session.commit()
    if previous_key:
        delete_private_object_quietly(
            namespace="profile_photos",
            storage_key=previous_key,
            local_dir=current_app.config.get("PROFILE_PHOTO_STORAGE_DIR"),
        )
    return user
