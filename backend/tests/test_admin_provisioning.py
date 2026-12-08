"""Tests for TrustVault secure Admin Account Provisioning System."""

import io
import logging

import pytest

from app.extensions import db
from app.models import Document, User
from app.services import (
    AuthServiceError,
    bootstrap_admin_user,
    create_admin_user,
)


def _csrf(client) -> str:
    resp = client.get("/api/auth/csrf")
    assert resp.status_code == 200
    return resp.get_json()["data"]["csrf_token"]


def _register_public(client, name: str, email: str, password: str = "UserPass!123", **extra):
    payload = {
        "full_name": name,
        "email": email,
        "password": password,
        "confirm_password": password,
        **extra,
    }
    return client.post(
        "/api/auth/register",
        json=payload,
        headers={"X-CSRF-Token": _csrf(client)},
    )


def _login(client, email: str, password: str):
    resp = client.post(
        "/api/auth/login",
        json={"email": email, "password": password},
        headers={"X-CSRF-Token": _csrf(client)},
    )
    return resp


def test_public_registration_cannot_create_admin_and_always_assigns_user(app):
    """Public /api/auth/register rejects role='admin' and assigns role='user' only."""
    client = app.test_client()

    # Explicit role='admin' attempt -> 403 ROLE_FORBIDDEN
    escalate = _register_public(
        client,
        "Attacker Admin",
        "attacker-admin@trustvault.io",
        role="admin",
    )
    assert escalate.status_code == 403
    assert escalate.get_json()["code"] == "ROLE_FORBIDDEN"

    # Normal registration -> always role='user'
    normal = _register_public(client, "Regular User", "regular-prov@trustvault.io")
    assert normal.status_code == 201
    assert normal.get_json()["data"]["user"]["role"] == "user"

    with app.app_context():
        assert User.query.filter_by(email="attacker-admin@trustvault.io").first() is None
        u = User.query.filter_by(email="regular-prov@trustvault.io").first()
        assert u is not None and u.role == "user"


def test_normal_user_cannot_access_admin_apis(app):
    """Standard users receive 403 Forbidden from all backend admin APIs."""
    client = app.test_client()
    assert _register_public(client, "Normal User", "normal-only@trustvault.io").status_code == 201
    login_resp = _login(client, "normal-only@trustvault.io", "UserPass!123")
    assert login_resp.status_code == 200
    assert login_resp.get_json()["data"]["user"]["role"] == "user"

    assert client.get("/api/admin/overview").status_code == 403
    assert client.get("/api/admin/audit-logs").status_code == 403
    assert client.get("/api/admin/audit-logs/verify").status_code == 403


def test_one_time_bootstrap_interactive_hidden_prompt_and_admin_login(app, caplog):
    """Hidden interactive bootstrap provisions admin, hashes password, and enables admin portal APIs."""
    caplog.set_level(logging.DEBUG)

    # Pre-existing normal user & document must remain completely unchanged
    std_client = app.test_client()
    assert _register_public(std_client, "Existing Custodian", "custodian@trustvault.io").status_code == 201
    std_login = _login(std_client, "custodian@trustvault.io", "UserPass!123")
    assert std_login.status_code == 200
    std_csrf = std_login.get_json()["data"]["csrf_token"]
    up_resp = std_client.post(
        "/api/documents/upload",
        data={
            "file": (
                io.BytesIO(b"%PDF-1.7\n1 0 obj\n<< /Title (CustodianDoc) >>\nendobj\n"),
                "custodian.pdf",
                "application/pdf",
            )
        },
        headers={"X-CSRF-Token": std_csrf},
        content_type="multipart/form-data",
    )
    assert up_resp.status_code == 201
    existing_doc_id = up_resp.get_json()["data"]["document"]["id"]

    secret_pw = "UniqueBootstrapSecret!99"
    runner = app.test_cli_runner()
    res = runner.invoke(
        args=["bootstrap-admin"],
        input=f"Initial Admin\ninitial-admin@trustvault.io\n{secret_pw}\n{secret_pw}\n",
    )
    assert res.exit_code == 0
    assert "role=admin" in res.output
    assert secret_pw not in res.output
    assert secret_pw not in caplog.text

    with app.app_context():
        admin = User.query.filter_by(email="initial-admin@trustvault.io").first()
        custodian = User.query.filter_by(email="custodian@trustvault.io").first()
        doc = db.session.get(Document, existing_doc_id)
        assert admin is not None and admin.role == "admin"
        assert admin.password_hash != secret_pw
        assert admin.verify_password(secret_pw) is True
        # Existing user & document intact
        assert custodian is not None and custodian.role == "user"
        assert custodian.verify_password("UserPass!123") is True
        assert doc is not None and doc.owner_id == custodian.id and doc.deleted_at is None

    # Admin logs in via standard /api/auth/login endpoint and accesses Dashboard & Audit Logs APIs
    admin_client = app.test_client()
    admin_login = _login(admin_client, "initial-admin@trustvault.io", secret_pw)
    assert admin_login.status_code == 200
    assert admin_login.get_json()["data"]["user"]["role"] == "admin"
    assert secret_pw not in admin_login.get_data(as_text=True)

    ov_resp = admin_client.get("/api/admin/overview")
    assert ov_resp.status_code == 200
    ov_data = ov_resp.get_json()["data"]
    assert ov_data["total_users"] == 2
    assert ov_data["admin_users"] == 1
    assert ov_data["standard_users"] == 1
    assert ov_data["total_documents"] == 1

    audit_resp = admin_client.get("/api/admin/audit-logs")
    assert audit_resp.status_code == 200
    assert audit_resp.get_json()["data"]["verification"]["valid"] is True


def test_duplicate_bootstrap_admin_is_rejected_without_altering_existing_users(app, monkeypatch):
    """Once an admin exists, repeated bootstrap CLI or service calls must be rejected."""
    std_client = app.test_client()
    assert _register_public(std_client, "Normal User", "keep-user@trustvault.io").status_code == 201

    monkeypatch.setenv("TRUSTVAULT_ADMIN_NAME", "First Admin")
    monkeypatch.setenv("TRUSTVAULT_ADMIN_EMAIL", "first-admin@trustvault.io")
    monkeypatch.setenv("TRUSTVAULT_ADMIN_PASSWORD", "FirstAdminPass!2026")

    runner = app.test_cli_runner()
    first = runner.invoke(args=["bootstrap-admin"])
    assert first.exit_code == 0

    # Second bootstrap attempt with env vars must be rejected
    monkeypatch.setenv("TRUSTVAULT_ADMIN_NAME", "Second Admin")
    monkeypatch.setenv("TRUSTVAULT_ADMIN_EMAIL", "second-admin@trustvault.io")
    monkeypatch.setenv("TRUSTVAULT_ADMIN_PASSWORD", "SecondAdminPass!2026")
    second = runner.invoke(args=["bootstrap-admin"])
    assert second.exit_code != 0
    assert "already exists" in second.output.lower()

    # Service-level one-time bootstrap & unauthenticated create_admin_user also refused
    with app.app_context():
        with pytest.raises(AuthServiceError) as exc1:
            bootstrap_admin_user("Second", "second-admin@trustvault.io", "SecondAdminPass!2026")
        assert exc1.value.code == "ADMIN_ALREADY_EXISTS"

        with pytest.raises(AuthServiceError) as exc2:
            create_admin_user("Second", "second-admin@trustvault.io", "SecondAdminPass!2026")
        assert exc2.value.code == "ADMIN_ALREADY_EXISTS"

        # Verify normal user was NOT promoted and second admin was NOT created
        assert User.query.filter_by(role="admin").count() == 1
        assert User.query.filter_by(email="second-admin@trustvault.io").first() is None
        assert User.query.filter_by(email="keep-user@trustvault.io").first().role == "user"

        # Explicit admin-authorized management CAN add another dedicated admin
        first_admin = User.query.filter_by(email="first-admin@trustvault.io").first()
        secondary = create_admin_user(
            "Secondary Admin",
            "secondary-admin@trustvault.io",
            "SecondaryPass!2026",
            authorized_admin=first_admin,
        )
        assert secondary.role == "admin"
