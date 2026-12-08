"""Integration tests for TRUSTVAULT Register, Login, Sessions, CSRF, and RBAC."""

from app.config import ProductionConfig
from app.extensions import db
from app.models import User, UserSession
from app.services import hash_session_token


def _fetch_csrf_token(client) -> str:
    resp = client.get("/api/auth/csrf")
    assert resp.status_code == 200
    return resp.get_json()["data"]["csrf_token"]


def _register_sample_user(
    client,
    full_name="Elena Vance",
    email="elena@trustvault.io",
    password="StrongPass!123",
):
    csrf = _fetch_csrf_token(client)
    return client.post(
        "/api/auth/register",
        json={
            "full_name": full_name,
            "email": email,
            "password": password,
            "confirm_password": password,
        },
        headers={"X-CSRF-Token": csrf},
    )


def test_register_requires_csrf_token(client):
    """POST /api/auth/register rejects requests missing a valid CSRF token."""
    resp = client.post(
        "/api/auth/register",
        json={
            "full_name": "Test User",
            "email": "test@example.com",
            "password": "StrongPass!123",
            "confirm_password": "StrongPass!123",
        },
    )
    assert resp.status_code == 403
    assert resp.get_json()["code"] == "CSRF_INVALID"


def test_register_hashes_password_and_forces_normal_user_role(app, client):
    """Registration hashes passwords securely and creates role='user'."""
    resp = _register_sample_user(client)
    assert resp.status_code == 201
    user_payload = resp.get_json()["data"]["user"]
    assert user_payload["email"] == "elena@trustvault.io"
    assert user_payload["role"] == "user"
    assert "password_hash" not in user_payload

    with app.app_context():
        stored = User.query.filter_by(email="elena@trustvault.io").first()
        assert stored is not None
        assert stored.password_hash != "StrongPass!123"
        assert stored.verify_password("StrongPass!123") is True
        assert stored.role == "user"


def test_register_blocks_admin_role_escalation(client):
    """Public registration cannot assign role='admin'."""
    csrf = _fetch_csrf_token(client)
    resp = client.post(
        "/api/auth/register",
        json={
            "full_name": "Attacker",
            "email": "attacker@example.com",
            "password": "StrongPass!123",
            "confirm_password": "StrongPass!123",
            "role": "admin",
        },
        headers={"X-CSRF-Token": csrf},
    )
    assert resp.status_code == 403
    assert resp.get_json()["code"] == "ROLE_FORBIDDEN"


def test_register_rejects_duplicate_email_and_password_mismatch(client):
    """Duplicate emails return 409 and mismatched passwords return 400."""
    first = _register_sample_user(client, email="dup@trustvault.io")
    assert first.status_code == 201

    duplicate = _register_sample_user(client, email="DUP@trustvault.io")
    assert duplicate.status_code == 409
    assert duplicate.get_json()["code"] == "EMAIL_EXISTS"

    csrf = _fetch_csrf_token(client)
    mismatch = client.post(
        "/api/auth/register",
        json={
            "full_name": "Mismatch User",
            "email": "mismatch@trustvault.io",
            "password": "StrongPass!123",
            "confirm_password": "DifferentPass!123",
        },
        headers={"X-CSRF-Token": csrf},
    )
    assert mismatch.status_code == 400
    assert mismatch.get_json()["errors"]["confirm_password"] == "Passwords do not match."


def test_login_creates_hashed_httponly_session_and_rotates_on_relogin(app, client):
    """Login sets HttpOnly cookie, hashes token in DB, and rotates prior session."""
    _register_sample_user(client)
    csrf = _fetch_csrf_token(client)

    login_resp = client.post(
        "/api/auth/login",
        json={"email": "elena@trustvault.io", "password": "StrongPass!123"},
        headers={"X-CSRF-Token": csrf},
    )
    assert login_resp.status_code == 200
    set_cookie_header = login_resp.headers.get("Set-Cookie", "")
    assert "tv_session=" in set_cookie_header
    assert "HttpOnly" in set_cookie_header

    first_cookie = client.get_cookie("tv_session")
    assert first_cookie is not None
    first_raw_token = first_cookie.value
    first_csrf = login_resp.get_json()["data"]["csrf_token"]

    with app.app_context():
        first_session = UserSession.query.filter_by(
            token_hash=hash_session_token(first_raw_token)
        ).first()
        assert first_session is not None
        assert first_session.token_hash != first_raw_token
        assert first_session.revoked_at is None

    # Re-login while holding active session should rotate session & revoke old one
    second_login = client.post(
        "/api/auth/login",
        json={"email": "elena@trustvault.io", "password": "StrongPass!123"},
        headers={"X-CSRF-Token": first_csrf},
    )
    assert second_login.status_code == 200
    second_raw_token = client.get_cookie("tv_session").value
    assert second_raw_token != first_raw_token

    with app.app_context():
        old_row = UserSession.query.filter_by(
            token_hash=hash_session_token(first_raw_token)
        ).first()
        new_row = UserSession.query.filter_by(
            token_hash=hash_session_token(second_raw_token)
        ).first()
        assert old_row.revoked_at is not None
        assert new_row is not None and new_row.revoked_at is None


def test_login_invalid_credentials_rejected(client):
    """Invalid passwords return 401 without creating a session."""
    _register_sample_user(client)
    csrf = _fetch_csrf_token(client)

    resp = client.post(
        "/api/auth/login",
        json={"email": "elena@trustvault.io", "password": "WrongPassword!1"},
        headers={"X-CSRF-Token": csrf},
    )
    assert resp.status_code == 401
    assert resp.get_json()["code"] == "INVALID_CREDENTIALS"
    assert client.get_cookie("tv_session") is None


def test_protected_endpoints_require_auth_and_admin_enforces_rbac(app, client):
    """Unauthenticated gets 401; normal user gets 403 on admin endpoint."""
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/admin/overview").status_code == 401

    _register_sample_user(client, email="normal@trustvault.io")
    csrf = _fetch_csrf_token(client)
    login_resp = client.post(
        "/api/auth/login",
        json={"email": "normal@trustvault.io", "password": "StrongPass!123"},
        headers={"X-CSRF-Token": csrf},
    )
    assert login_resp.status_code == 200
    session_csrf = login_resp.get_json()["data"]["csrf_token"]

    me_resp = client.get("/api/auth/me")
    assert me_resp.status_code == 200
    assert me_resp.get_json()["data"]["user"]["email"] == "normal@trustvault.io"

    # Normal user forbidden on admin endpoint
    admin_resp = client.get("/api/admin/overview")
    assert admin_resp.status_code == 403
    assert admin_resp.get_json()["code"] == "FORBIDDEN"

    # Profile update succeeds with valid CSRF token
    upd_resp = client.put(
        "/api/auth/profile",
        json={"name": "Elena Updated"},
        headers={"X-CSRF-Token": session_csrf},
    )
    assert upd_resp.status_code == 200
    assert upd_resp.get_json()["data"]["user"]["name"] == "Elena Updated"

    # Promote user in DB only to test admin endpoint authorization
    with app.app_context():
        user = User.query.filter_by(email="normal@trustvault.io").first()
        user.role = "admin"
        db.session.commit()

    admin_ok = client.get("/api/admin/overview")
    assert admin_ok.status_code == 200
    assert admin_ok.get_json()["data"]["total_users"] == 1


def test_logout_revokes_server_session_and_blocks_subsequent_access(app, client):
    """Logout requires CSRF, revokes DB session, and invalidates /api/auth/me."""
    _register_sample_user(client)
    csrf = _fetch_csrf_token(client)
    login_resp = client.post(
        "/api/auth/login",
        json={"email": "elena@trustvault.io", "password": "StrongPass!123"},
        headers={"X-CSRF-Token": csrf},
    )
    session_csrf = login_resp.get_json()["data"]["csrf_token"]
    raw_token = client.get_cookie("tv_session").value

    # Missing CSRF on logout is blocked
    bad_logout = client.post("/api/auth/logout")
    assert bad_logout.status_code == 403

    # Valid logout revokes session
    logout_resp = client.post(
        "/api/auth/logout",
        headers={"X-CSRF-Token": session_csrf},
    )
    assert logout_resp.status_code == 200

    with app.app_context():
        revoked = UserSession.query.filter_by(
            token_hash=hash_session_token(raw_token)
        ).first()
        assert revoked is not None and revoked.revoked_at is not None

    # Subsequent protected request returns 401
    assert client.get("/api/auth/me").status_code == 401


def test_production_cookie_security_is_strict():
    """Production configuration mandates Secure HttpOnly cookies."""
    assert ProductionConfig.SESSION_COOKIE_HTTPONLY is True
    assert ProductionConfig.SESSION_COOKIE_SECURE is True
