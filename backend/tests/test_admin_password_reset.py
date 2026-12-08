"""Tests for TrustVault `reset-admin-password` secure CLI command."""

import logging

from app.extensions import db
from app.models import AuditLog, User
from app.services import bootstrap_admin_user, register_user


def _csrf(client) -> str:
    resp = client.get("/api/auth/csrf")
    assert resp.status_code == 200
    return resp.get_json()["data"]["csrf_token"]


def test_reset_admin_password_success_preserves_identity_and_other_users(app, caplog, monkeypatch):
    """CLI resets existing admin password via hidden prompts without mutating roles/other data."""
    caplog.set_level(logging.DEBUG)
    old_pw = "InitialAdmin!2026"
    new_pw = "RotatedAdmin!2026"
    user_pw = "RegularPass!2026"

    with app.app_context():
        admin = bootstrap_admin_user("TrustVault Admin", "admin@trustvault.local", old_pw)
        normal = register_user("Normal User", "normal@trustvault.io", user_pw, user_pw)
        admin_id = admin.id
        admin_old_hash = admin.password_hash
        normal_id = normal.id
        normal_old_hash = normal.password_hash

    # Even if an env var is present, CLI must NOT use it for password reset
    monkeypatch.setenv("TRUSTVAULT_ADMIN_PASSWORD", "IgnoredEnvPassword!999")

    runner = app.test_cli_runner()
    # Passing --password on CLI must be rejected (no such option)
    rejected_flag = runner.invoke(
        args=["reset-admin-password", "--email", "admin@trustvault.local", "--password", new_pw]
    )
    assert rejected_flag.exit_code != 0

    res = runner.invoke(
        args=["reset-admin-password", "--email", "admin@trustvault.local"],
        input=f"{new_pw}\n{new_pw}\n",
    )
    assert res.exit_code == 0
    assert f"id={admin_id}" in res.output
    assert "admin@trustvault.local" in res.output
    assert new_pw not in res.output
    assert old_pw not in res.output
    assert new_pw not in caplog.text

    with app.app_context():
        refreshed_admin = db.session.get(User, admin_id)
        refreshed_normal = db.session.get(User, normal_id)
        assert User.query.filter_by(role="admin").count() == 1
        assert refreshed_admin.name == "TrustVault Admin"
        assert refreshed_admin.email == "admin@trustvault.local"
        assert refreshed_admin.role == "admin"
        assert refreshed_admin.password_hash != admin_old_hash
        assert refreshed_admin.password_hash != new_pw
        assert refreshed_admin.password_hash not in res.output
        assert refreshed_admin.verify_password(old_pw) is False
        assert refreshed_admin.verify_password(new_pw) is True
        assert refreshed_admin.verify_password("IgnoredEnvPassword!999") is False
        # Normal user completely unchanged
        assert refreshed_normal.role == "user"
        assert refreshed_normal.password_hash == normal_old_hash
        assert refreshed_normal.verify_password(user_pw) is True

    # Admin can log in using new password and old password fails
    client = app.test_client()
    fail_login = client.post(
        "/api/auth/login",
        json={"email": "admin@trustvault.local", "password": old_pw},
        headers={"X-CSRF-Token": _csrf(client)},
    )
    assert fail_login.status_code == 401

    ok_login = client.post(
        "/api/auth/login",
        json={"email": "admin@trustvault.local", "password": new_pw},
        headers={"X-CSRF-Token": _csrf(client)},
    )
    assert ok_login.status_code == 200
    assert ok_login.get_json()["data"]["user"]["role"] == "admin"


def test_reset_admin_password_rejects_mismatched_confirmation_and_weak_password(app):
    """Incorrect confirmation or policy-violating passwords leave existing hash intact."""
    old_pw = "InitialAdmin!2026"
    with app.app_context():
        admin = bootstrap_admin_user("TrustVault Admin", "admin@trustvault.local", old_pw)
        admin_id = admin.id
        original_hash = admin.password_hash

    runner = app.test_cli_runner()

    mismatch = runner.invoke(
        args=["reset-admin-password", "--email", "admin@trustvault.local"],
        input="NewStrongPass!1\nDifferentStrongPass!2\n",
    )
    assert mismatch.exit_code != 0
    assert "do not match" in mismatch.output.lower()

    short_pw = runner.invoke(
        args=["reset-admin-password", "--email", "admin@trustvault.local"],
        input="short\nshort\n",
    )
    assert short_pw.exit_code != 0
    assert "at least 8 characters" in short_pw.output.lower()

    with app.app_context():
        refreshed = db.session.get(User, admin_id)
        assert refreshed.password_hash == original_hash
        assert refreshed.verify_password(old_pw) is True


def test_reset_admin_password_missing_admin_or_non_admin_user_aborts_safely(app):
    """Nonexistent email or normal user email aborts safely without modifying any record."""
    user_pw = "RegularPass!2026"
    with app.app_context():
        normal = register_user("Normal User", "user@trustvault.io", user_pw, user_pw)
        normal_id = normal.id
        normal_hash = normal.password_hash
        audit_before = AuditLog.query.count()

    runner = app.test_cli_runner()

    missing = runner.invoke(
        args=["reset-admin-password", "--email", "nobody@trustvault.local"],
    )
    assert missing.exit_code != 0
    assert "no matching administrator" in missing.output.lower()

    non_admin = runner.invoke(
        args=["reset-admin-password", "--email", "user@trustvault.io"],
    )
    assert non_admin.exit_code != 0
    assert "no matching administrator" in non_admin.output.lower()

    with app.app_context():
        assert User.query.filter_by(role="admin").count() == 0
        refreshed_normal = db.session.get(User, normal_id)
        assert refreshed_normal.password_hash == normal_hash
        assert refreshed_normal.role == "user"
        assert AuditLog.query.count() == audit_before
