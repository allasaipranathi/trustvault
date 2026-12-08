"""Tests for owner and admin document audit-log access, IDOR denial, and immutability."""

import io

import pytest

from app.extensions import db
from app.models import AuditLog, User
from app.services import AuditImmutabilityError, verify_audit_chain


def _csrf(client) -> str:
    resp = client.get("/api/auth/csrf")
    assert resp.status_code == 200
    return resp.get_json()["data"]["csrf_token"]


def _register_and_login(client, name: str, email: str, password: str = "StrongPass!123") -> tuple[int, str]:
    reg = client.post(
        "/api/auth/register",
        json={
            "full_name": name,
            "email": email,
            "password": password,
            "confirm_password": password,
        },
        headers={"X-CSRF-Token": _csrf(client)},
    )
    assert reg.status_code == 201
    uid = reg.get_json()["data"]["user"]["id"]

    login = client.post(
        "/api/auth/login",
        json={"email": email, "password": password},
        headers={"X-CSRF-Token": _csrf(client)},
    )
    assert login.status_code == 200
    return uid, login.get_json()["data"]["csrf_token"]


def _upload_pdf(client, csrf: str, filename: str) -> int:
    resp = client.post(
        "/api/documents/upload",
        data={"file": (io.BytesIO(b"%PDF-1.4\n%%EOF"), filename)},
        content_type="multipart/form-data",
        headers={"X-CSRF-Token": csrf},
    )
    assert resp.status_code == 201
    return resp.get_json()["data"]["document"]["id"]


def test_owner_can_read_owned_document_audit_logs_and_sees_no_others(app):
    """Owner reads audit trail for their own documents without seeing other users' logs or duplicating rows."""
    owner_a_client = app.test_client()
    owner_b_client = app.test_client()
    rec_client = app.test_client()

    _aid, csrf_a = _register_and_login(owner_a_client, "Alice Owner", "alice_audit@trustvault.io")
    _bid, csrf_b = _register_and_login(owner_b_client, "Bob Other", "bob_audit@trustvault.io")
    _rid, _csrf_r = _register_and_login(rec_client, "Carl Recipient", "carl_audit@trustvault.io")

    doc_a = _upload_pdf(owner_a_client, csrf_a, "alice-report.pdf")
    doc_b = _upload_pdf(owner_b_client, csrf_b, "bob-private.pdf")

    # Alice shares with Carl; Carl views & downloads; Alice revokes
    share_res = owner_a_client.post(
        f"/api/documents/{doc_a}/share",
        json={"recipient_email": "carl_audit@trustvault.io", "permission": "download"},
        headers={"X-CSRF-Token": csrf_a},
    )
    assert share_res.status_code == 201
    share_id = share_res.get_json()["data"]["share"]["id"]

    assert rec_client.get(f"/api/documents/{doc_a}/view").status_code == 200
    assert rec_client.get(f"/api/documents/{doc_a}/download").status_code == 200
    assert owner_a_client.delete(f"/api/shares/{share_id}", headers={"X-CSRF-Token": csrf_a}).status_code == 200

    with app.app_context():
        count_before = AuditLog.query.count()

    # Alice reads her combined audit trail and single-document audit trail
    trail_res = owner_a_client.get("/api/documents/audit-logs")
    assert trail_res.status_code == 200
    logs = trail_res.get_json()["data"]["audit_logs"]
    actions = [item["action"] for item in logs]
    assert set(actions) == {"upload", "share", "view", "download", "revoke"}
    assert all(item["document_id"] == doc_a for item in logs)
    assert all(item["document_name"] == "alice-report.pdf" for item in logs)
    assert all(item["actor_email"] and item["timestamp"] and item["current_hash"] for item in logs)

    # Confirm Bob's document is never exposed in Alice's trail
    assert not any(item["document_id"] == doc_b for item in logs)

    single_res = owner_a_client.get(f"/api/documents/{doc_a}/audit-logs")
    assert single_res.status_code == 200
    single_data = single_res.get_json()["data"]
    assert single_data["document"]["id"] == doc_a
    assert len(single_data["audit_logs"]) == len(logs)

    # Reading audit logs must NOT create duplicate audit rows
    with app.app_context():
        assert AuditLog.query.count() == count_before
        assert verify_audit_chain()["valid"] is True


def test_non_owner_recipient_and_idor_attempts_are_denied(app):
    """Unauthenticated users, recipients, and other users are denied document audit logs; spoofed params ignored."""
    unauth_client = app.test_client()
    assert unauth_client.get("/api/documents/audit-logs").status_code == 401
    assert unauth_client.get("/api/documents/1/audit-logs").status_code == 401

    owner_client = app.test_client()
    rec_client = app.test_client()
    outsider_client = app.test_client()

    owner_id, owner_csrf = _register_and_login(owner_client, "Doc Owner", "docowner@trustvault.io")
    _rid, _rec_csrf = _register_and_login(rec_client, "Doc Viewer", "docviewer@trustvault.io")
    _oid, _out_csrf = _register_and_login(outsider_client, "Outsider", "outsider_aud@trustvault.io")

    doc_id = _upload_pdf(owner_client, owner_csrf, "locked-audit.pdf")
    share_res = owner_client.post(
        f"/api/documents/{doc_id}/share",
        json={"recipient_email": "docviewer@trustvault.io", "permission": "download"},
        headers={"X-CSRF-Token": owner_csrf},
    )
    assert share_res.status_code == 201

    # Shared recipient does NOT get owner audit access
    assert rec_client.get(f"/api/documents/{doc_id}/audit-logs").status_code == 403
    assert rec_client.get(f"/api/documents/audit-logs?document_id={doc_id}").status_code == 403

    # Unrelated user IDOR attempt via direct ID or spoofed query params denied / ignored
    assert outsider_client.get(f"/api/documents/{doc_id}/audit-logs").status_code == 403
    assert outsider_client.get(f"/api/documents/audit-logs?document_id={doc_id}").status_code == 403
    spoofed = outsider_client.get(f"/api/documents/audit-logs?owner_id={owner_id}&role=admin")
    assert spoofed.status_code == 200
    assert spoofed.get_json()["data"]["audit_logs"] == []

    # Ordinary user still blocked from global admin audit endpoints
    assert owner_client.get("/api/admin/audit-logs").status_code == 403
    assert owner_client.get("/api/admin/audit-logs/verify").status_code == 403

    # Nonexistent and soft-deleted documents return safe 404
    assert owner_client.get("/api/documents/999999/audit-logs").status_code == 404
    assert owner_client.delete(f"/api/documents/{doc_id}", headers={"X-CSRF-Token": owner_csrf}).status_code == 200
    assert owner_client.get(f"/api/documents/{doc_id}/audit-logs").status_code == 404


def test_admin_access_and_audit_log_immutability_preserved(app):
    """Admins can read both per-document and global audit logs; edit/delete are blocked at HTTP and ORM levels."""
    with app.app_context():
        admin = User(name="Audit Admin", email="auditadmin@trustvault.local", role="admin")
        admin.set_password("AdminStrong!123")
        db.session.add(admin)
        db.session.commit()

    owner_client = app.test_client()
    admin_client = app.test_client()

    _oid, owner_csrf = _register_and_login(owner_client, "Normal Owner", "normown@trustvault.io")
    doc_id = _upload_pdf(owner_client, owner_csrf, "norm-owned.pdf")

    login_admin = admin_client.post(
        "/api/auth/login",
        json={"email": "auditadmin@trustvault.local", "password": "AdminStrong!123"},
        headers={"X-CSRF-Token": _csrf(admin_client)},
    )
    assert login_admin.status_code == 200
    admin_csrf = login_admin.get_json()["data"]["csrf_token"]

    # Admin can read per-document audit log AND global admin audit ledger + chain verify
    per_doc = admin_client.get(f"/api/documents/{doc_id}/audit-logs")
    assert per_doc.status_code == 200
    assert len(per_doc.get_json()["data"]["audit_logs"]) >= 1

    admin_all = admin_client.get("/api/admin/audit-logs")
    assert admin_all.status_code == 200
    assert admin_all.get_json()["data"]["verification"]["valid"] is True

    # Audit endpoints strictly read-only (POST/PUT/PATCH/DELETE rejected with 405)
    for method in ("post", "put", "patch", "delete"):
        resp1 = getattr(owner_client, method)(
            "/api/documents/audit-logs",
            headers={"X-CSRF-Token": owner_csrf},
        )
        resp2 = getattr(admin_client, method)(
            f"/api/documents/{doc_id}/audit-logs",
            headers={"X-CSRF-Token": admin_csrf},
        )
        assert resp1.status_code == 405
        assert resp2.status_code == 405

    # ORM-level append-only immutability triggers AuditImmutabilityError
    with app.app_context():
        entry = AuditLog.query.filter_by(document_id=doc_id).first()
        assert entry is not None
        entry.action = "delete"
        with pytest.raises(AuditImmutabilityError):
            db.session.flush()
        db.session.rollback()

        entry = AuditLog.query.filter_by(document_id=doc_id).first()
        db.session.delete(entry)
        with pytest.raises(AuditImmutabilityError):
            db.session.flush()
        db.session.rollback()

        assert verify_audit_chain()["valid"] is True
