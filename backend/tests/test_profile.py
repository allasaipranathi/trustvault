"""Tests for optional user profile editing, immutability guards, and private avatar upload."""

import io
from pathlib import Path

from app.models import User


PNG_HEADER_BYTES = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


def _get_csrf(client) -> str:
    resp = client.get("/api/auth/csrf")
    assert resp.status_code == 200
    return resp.get_json()["data"]["csrf_token"]


def _register_and_login(client, full_name: str, email: str, password: str = "StrongPass!123") -> str:
    csrf = _get_csrf(client)
    reg = client.post(
        "/api/auth/register",
        json={
            "full_name": full_name,
            "email": email,
            "password": password,
            "confirm_password": password,
        },
        headers={"X-CSRF-Token": csrf},
    )
    assert reg.status_code == 201

    csrf_login = _get_csrf(client)
    login = client.post(
        "/api/auth/login",
        json={"email": email, "password": password},
        headers={"X-CSRF-Token": csrf_login},
    )
    assert login.status_code == 200
    return login.get_json()["data"]["csrf_token"]


def test_profile_update_persists_optional_personal_info_and_allows_clearing(app, client):
    """Simple registration leaves optional fields null; Profile updates save and clear them."""
    csrf = _register_and_login(client, "Maya Lin", "maya@trustvault.io")

    me_initial = client.get("/api/auth/me")
    assert me_initial.status_code == 200
    initial_user = me_initial.get_json()["data"]["user"]
    assert initial_user["phone_number"] is None
    assert initial_user["date_of_birth"] is None
    assert initial_user["gender"] is None
    assert initial_user["has_profile_photo"] is False

    update_resp = client.put(
        "/api/auth/profile",
        json={
            "name": "Maya R. Lin",
            "phone_number": "+1 (555) 890-1234",
            "date_of_birth": "1996-05-14",
            "gender": "female",
        },
        headers={"X-CSRF-Token": csrf},
    )
    assert update_resp.status_code == 200
    updated_user = update_resp.get_json()["data"]["user"]
    assert updated_user["name"] == "Maya R. Lin"
    assert updated_user["phone_number"] == "+1 (555) 890-1234"
    assert updated_user["date_of_birth"] == "1996-05-14"
    assert updated_user["gender"] == "female"
    assert updated_user["role"] == "user"

    # Clearing optional fields resets them to null while preserving account state
    clear_resp = client.put(
        "/api/auth/profile",
        json={
            "name": "Maya Lin",
            "phone_number": None,
            "date_of_birth": "",
            "gender": "",
        },
        headers={"X-CSRF-Token": csrf},
    )
    assert clear_resp.status_code == 200
    cleared = clear_resp.get_json()["data"]["user"]
    assert cleared["phone_number"] is None
    assert cleared["date_of_birth"] is None
    assert cleared["gender"] is None


def test_profile_blocks_role_elevation_id_tampering_and_email_change(app, client):
    """Profile updates enforce CSRF, forbid role/ID changes, and keep email read-only."""
    csrf = _register_and_login(client, "Noah Reed", "noah@trustvault.io")

    # Missing CSRF rejected
    no_csrf = client.put("/api/auth/profile", json={"name": "Noah X"})
    assert no_csrf.status_code == 403
    assert no_csrf.get_json()["code"] == "CSRF_INVALID"

    # Role elevation blocked
    role_attempt = client.put(
        "/api/auth/profile",
        json={"name": "Noah Reed", "role": "admin"},
        headers={"X-CSRF-Token": csrf},
    )
    assert role_attempt.status_code == 403
    assert role_attempt.get_json()["code"] == "ROLE_FORBIDDEN"

    # Targeting another user ID blocked
    other_id_attempt = client.put(
        "/api/auth/profile",
        json={"name": "Noah Reed", "id": 9999},
        headers={"X-CSRF-Token": csrf},
    )
    assert other_id_attempt.status_code == 403
    assert other_id_attempt.get_json()["code"] == "FORBIDDEN"

    # Changing primary email rejected
    email_attempt = client.put(
        "/api/auth/profile",
        json={"name": "Noah Reed", "email": "hacked@trustvault.io"},
        headers={"X-CSRF-Token": csrf},
    )
    assert email_attempt.status_code == 400
    assert "email" in email_attempt.get_json()["errors"]

    # Invalid future date / bad phone / invalid gender rejected cleanly
    invalid_fields = client.put(
        "/api/auth/profile",
        json={
            "name": "Noah Reed",
            "phone_number": "abc",
            "date_of_birth": "2099-01-01",
            "gender": "invalid_option",
        },
        headers={"X-CSRF-Token": csrf},
    )
    assert invalid_fields.status_code == 400
    errs = invalid_fields.get_json()["errors"]
    assert "phone_number" in errs
    assert "date_of_birth" in errs
    assert "gender" in errs

    with app.app_context():
        stored = User.query.filter_by(email="noah@trustvault.io").first()
        assert stored is not None
        assert stored.role == "user"


def test_profile_photo_upload_view_delete_and_security_validation(app, client):
    """Profile photo upload validates PNG/JPG magic bytes, stores privately, and removes cleanly."""
    # Unauthenticated access rejected
    assert client.get("/api/auth/profile/photo").status_code == 401

    csrf = _register_and_login(client, "Zoe Kim", "zoe@trustvault.io")

    # Spoofed PNG extension containing non-image payload rejected
    spoof = client.post(
        "/api/auth/profile/photo",
        data={"photo": (io.BytesIO(b"not a real png"), "avatar.png")},
        content_type="multipart/form-data",
        headers={"X-CSRF-Token": csrf},
    )
    assert spoof.status_code == 400

    # Valid PNG stored privately outside static root
    upload = client.post(
        "/api/auth/profile/photo",
        data={"photo": (io.BytesIO(PNG_HEADER_BYTES), "avatar.png")},
        content_type="multipart/form-data",
        headers={"X-CSRF-Token": csrf},
    )
    assert upload.status_code == 200
    user_data = upload.get_json()["data"]["user"]
    assert user_data["has_profile_photo"] is True
    assert "profile_photo_path" not in user_data

    with app.app_context():
        stored = User.query.filter_by(email="zoe@trustvault.io").first()
        photo_dir = Path(app.config["PROFILE_PHOTO_STORAGE_DIR"])
        assert stored.profile_photo_path is not None
        saved_file = photo_dir / stored.profile_photo_path
        assert saved_file.is_file()

    # Authenticated fetch returns bytes with nosniff + no-store headers
    fetched = client.get("/api/auth/profile/photo")
    assert fetched.status_code == 200
    assert fetched.headers.get("X-Content-Type-Options") == "nosniff"
    assert "no-store" in fetched.headers.get("Cache-Control", "")
    assert fetched.data == PNG_HEADER_BYTES

    # Delete removes DB link and file on disk
    removed = client.delete(
        "/api/auth/profile/photo",
        headers={"X-CSRF-Token": csrf},
    )
    assert removed.status_code == 200
    assert removed.get_json()["data"]["user"]["has_profile_photo"] is False
    assert client.get("/api/auth/profile/photo").status_code == 404
