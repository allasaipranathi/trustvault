"""Tests for Phase 14 Addition: dedicated admin workflow, CLI creation, RBAC, and audit read-only enforcement."""

import io
import json

import pytest

from app.extensions import db
from app.models import AuditLog, User
from app.services import (
    AuditImmutabilityError,
    AuthServiceError,
    create_admin_user,
    record_audit_event,
)


def _csrf(client) -> str:
    resp = client.get("/api/auth/csrf")
    assert resp.status_code == 200
    return resp.get_json()["data"]["csrf_token"]


def _register_standard_user(client, name: str, email: str, password: str = "UserPass!123"):
    token = _csrf(client)
    resp = client.post(
        "/api/auth/register",
        json={
            "full_name": name,
            "email": email,
            "password": password,
            "confirm_password": password,
        },
        headers={"X-CSRF-Token": token},
    )
    assert resp.status_code == 201
    return resp.get_json()["data"]["user"]


def _login(client, email: str, password: str):
    token = _csrf(client)
    resp = client.post(
        "/api/auth/login",
        json={"email": email, "password": password},
        headers={"X-CSRF-Token": token},
    )
    assert resp.status_code == 200
    data = resp.get_json()["data"]
    return data["user"], data["csrf_token"]


def test_dedicated_admin_creation_cli_and_role_preservation(app, monkeypatch):
    """CLI `bootstrap-admin` creates an initial admin once without altering existing users."""
    user_client = app.test_client()
    existing_user = _register_standard_user(user_client, "Existing User", "existing@trustvault.io")

    monkeypatch.setenv("TRUSTVAULT_ADMIN_NAME", "Security Admin")
    monkeypatch.setenv("TRUSTVAULT_ADMIN_EMAIL", "secadmin@trustvault.io")
    monkeypatch.setenv("TRUSTVAULT_ADMIN_PASSWORD", "AdminVault!2026")

    runner = app.test_cli_runner()
    res = runner.invoke(args=["bootstrap-admin"])
    assert res.exit_code == 0
    assert "role=admin" in res.output
    assert "AdminVault!2026" not in res.output

    with app.app_context():
        admin = User.query.filter_by(email="secadmin@trustvault.io").first()
        std = db.session.get(User, existing_user["id"])
        assert admin is not None and admin.role == "admin"
        assert std is not None and std.role == "user"

    # Attempting to bootstrap a second admin (even with existing user email or new email) is refused
    monkeypatch.setenv("TRUSTVAULT_ADMIN_EMAIL", "existing@trustvault.io")
    dup_res = runner.invoke(args=["bootstrap-admin"])
    assert dup_res.exit_code != 0
    assert "already exists" in dup_res.output.lower()
    with app.app_context():
        assert db.session.get(User, existing_user["id"]).role == "user"

    monkeypatch.delenv("TRUSTVAULT_ADMIN_NAME", raising=False)
    monkeypatch.delenv("TRUSTVAULT_ADMIN_EMAIL", raising=False)
    monkeypatch.delenv("TRUSTVAULT_ADMIN_PASSWORD", raising=False)

    # Clear first admin not done -> test password validation via create_admin_user when authorized
    with app.app_context():
        with pytest.raises(AuthServiceError) as exc_info:
            create_admin_user(
                "Short Pass",
                "weakadmin@trustvault.io",
                "short",
                authorized_admin=admin,
            )
        assert exc_info.value.status_code == 400


def test_complete_admin_workflow_all_seven_audit_actions_and_readonly_rbac(app):
    """Admin logs in, inspects overview & all 7 audit event types, verifies hash chain, and enforces RBAC."""
    owner_client = app.test_client()
    rec_client = app.test_client()
    admin_client = app.test_client()
    anon_client = app.test_client()

    owner = _register_standard_user(owner_client, "Workflow Owner", "wf-owner@trustvault.io")
    rec = _register_standard_user(rec_client, "Workflow Recipient", "wf-rec@trustvault.io")

    with app.app_context():
        admin_user = create_admin_user(
            full_name="Dedicated Vault Admin",
            email="vault-admin@trustvault.io",
            password="AdminVault!2026",
        )
        admin_id = admin_user.id

    # Generate all 7 security-relevant lifecycle events: login, upload, share, view, download, revoke, delete
    _u_o, owner_csrf = _login(owner_client, owner["email"], "UserPass!123")
    _u_r, _rec_csrf = _login(rec_client, rec["email"], "UserPass!123")

    up_resp = owner_client.post(
        "/api/documents/upload",
        data={
            "file": (
                io.BytesIO(b"%PDF-1.7\n1 0 obj\n<< /Title (AdminAuditDoc) >>\nendobj\n"),
                "audit-coverage.pdf",
                "application/pdf",
            )
        },
        headers={"X-CSRF-Token": owner_csrf},
        content_type="multipart/form-data",
    )
    assert up_resp.status_code == 201
    doc = up_resp.get_json()["data"]["document"]
    doc_id = doc["id"]

    share_resp = owner_client.post(
        f"/api/documents/{doc_id}/share",
        json={"recipient_email": rec["email"], "permission": "download"},
        headers={"X-CSRF-Token": owner_csrf},
    )
    assert share_resp.status_code in (200, 201)
    share_id = share_resp.get_json()["data"]["share"]["id"]

    assert rec_client.get(f"/api/documents/{doc_id}/view").status_code == 200
    assert rec_client.get(f"/api/documents/{doc_id}/download").status_code == 200
    assert owner_client.delete(f"/api/shares/{share_id}", headers={"X-CSRF-Token": owner_csrf}).status_code == 200
    assert owner_client.delete(f"/api/documents/{doc_id}", headers={"X-CSRF-Token": owner_csrf}).status_code == 200

    # Inject a synthetic record carrying forbidden keys to assert serialization/audit strips secrets
    with app.app_context():
        record_audit_event(
            action="view",
            actor_id=owner["id"],
            document_id=doc_id,
            metadata={
                "outcome": "success",
                "storage_path": "should-never-appear-in-response.pdf",
                "password_hash": "pbkdf2:secret",
                "token": "raw-session-secret",
                "secret_key": "flask-secret",
            },
        )

    # Normal users & unauthenticated callers must be denied on backend admin APIs
    for endpoint in ("/api/admin/overview", "/api/admin/audit-logs", "/api/admin/audit-logs/verify"):
        assert anon_client.get(endpoint).status_code == 401
        assert owner_client.get(endpoint).status_code == 403
        assert rec_client.get(endpoint).status_code == 403

    # 1. Admin logs in successfully
    logged_admin, admin_csrf = _login(admin_client, "vault-admin@trustvault.io", "AdminVault!2026")
    assert logged_admin["id"] == admin_id
    assert logged_admin["role"] == "admin"

    # 2-3. Admin accesses Admin Dashboard overview/statistics
    ov_resp = admin_client.get("/api/admin/overview")
    assert ov_resp.status_code == 200
    ov = ov_resp.get_json()["data"]
    assert ov["total_users"] == 3
    assert ov["admin_users"] == 1
    assert ov["standard_users"] == 2
    assert ov["deleted_documents"] == 1
    assert ov["revoked_shares"] == 1
    assert ov["chain_verification"]["valid"] is True

    # 4-5 & 7. Admin opens Audit Logs and inspects all 7 required event types
    logs_resp = admin_client.get("/api/admin/audit-logs")
    assert logs_resp.status_code == 200
    logs_data = logs_resp.get_json()["data"]
    logs = logs_data["audit_logs"]
    observed_actions = {entry["action"] for entry in logs}
    required_actions = {"login", "upload", "share", "revoke", "view", "download", "delete"}
    assert required_actions.issubset(observed_actions)

    for action_name in required_actions:
        filtered_resp = admin_client.get(f"/api/admin/audit-logs?action={action_name}")
        assert filtered_resp.status_code == 200
        filtered_logs = filtered_resp.get_json()["data"]["audit_logs"]
        assert len(filtered_logs) >= 1
        assert all(item["action"] == action_name for item in filtered_logs)
        assert all(item["current_hash"] and item["previous_hash"] and item["timestamp"] for item in filtered_logs)

    # 6. Admin runs explicit hash-chain verification
    verify_resp = admin_client.get("/api/admin/audit-logs/verify")
    assert verify_resp.status_code == 200
    ver = verify_resp.get_json()["data"]["verification"]
    assert ver["valid"] is True
    assert ver["verified_entries"] == ver["total_entries"] >= 8
    assert ver["chain_state_last_hash"] == ver["expected_last_hash"]

    # Security: No passwords, tokens, secret keys, or private storage paths exposed
    serialized_blob = json.dumps({"overview": ov, "logs": logs})
    for forbidden_term in (
        "password_hash",
        "pbkdf2:secret",
        "raw-session-secret",
        "should-never-appear-in-response.pdf",
        "storage_path",
        "secret_key",
        "csrf_token_hash",
        "token_hash",
    ):
        assert forbidden_term not in serialized_blob

    # Security: Audit logs are strictly read-only via HTTP APIs & ORM
    for method_fn in (admin_client.post, admin_client.put, admin_client.patch, admin_client.delete):
        assert method_fn("/api/admin/audit-logs", headers={"X-CSRF-Token": admin_csrf}).status_code in (404, 405)
        assert method_fn("/api/admin/audit-logs/1", headers={"X-CSRF-Token": admin_csrf}).status_code in (404, 405)
        assert method_fn("/api/admin/audit-logs/verify", headers={"X-CSRF-Token": admin_csrf}).status_code in (404, 405)

    with app.app_context():
        entry = AuditLog.query.first()
        with pytest.raises(AuditImmutabilityError):
            entry.action = "tampered"
            db.session.commit()
        db.session.rollback()
        with pytest.raises(AuditImmutabilityError):
            db.session.delete(entry)
            db.session.commit()
        db.session.rollback()
