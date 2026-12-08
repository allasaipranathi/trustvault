"""Tests for Phase 13 secure document soft delete and post-deletion enforcement."""

import io
from pathlib import Path

from app.extensions import db
from app.models import AuditChainState, AuditLog, Document, Share, User
from app.services import AuditServiceError, verify_audit_chain


def _get_csrf(client) -> str:
    resp = client.get("/api/auth/csrf")
    assert resp.status_code == 200
    return resp.get_json()["data"]["csrf_token"]


def _register_user(client, name: str, email: str, password: str = "StrongPass!123"):
    csrf = _get_csrf(client)
    resp = client.post(
        "/api/auth/register",
        json={
            "full_name": name,
            "email": email,
            "password": password,
            "confirm_password": password,
        },
        headers={"X-CSRF-Token": csrf},
    )
    assert resp.status_code == 201
    return resp.get_json()["data"]["user"]


def _login_user(client, email: str, password: str = "StrongPass!123"):
    csrf = _get_csrf(client)
    resp = client.post(
        "/api/auth/login",
        json={"email": email, "password": password},
        headers={"X-CSRF-Token": csrf},
    )
    assert resp.status_code == 200
    return resp.get_json()["data"]["user"], resp.get_json()["data"]["csrf_token"]


def _upload_pdf(client, csrf: str, filename: str = "soft-delete-test.pdf"):
    resp = client.post(
        "/api/documents/upload",
        data={
            "file": (
                io.BytesIO(b"%PDF-1.7\n1 0 obj\n<< /Title (SoftDeleteDoc) >>\nendobj\n"),
                filename,
                "application/pdf",
            )
        },
        headers={"X-CSRF-Token": csrf},
        content_type="multipart/form-data",
    )
    assert resp.status_code == 201
    return resp.get_json()["data"]["document"]


def _share_document(client, csrf: str, document_id: int, email: str, permission: str = "download"):
    resp = client.post(
        f"/api/documents/{document_id}/share",
        json={"recipient_email": email, "permission": permission},
        headers={"X-CSRF-Token": csrf},
    )
    assert resp.status_code in (200, 201)
    return resp.get_json()["data"]["share"]


def test_owner_soft_delete_preserves_row_file_shares_and_records_hash_chained_audit(app, client):
    """Owner soft delete sets deleted_at, preserves DB row & file, and writes 1 chained delete audit event."""
    owner = _register_user(client, "Doc Owner", "sd-owner@trustvault.io")
    _rec = _register_user(client, "Doc Recipient", "sd-rec@trustvault.io")
    _rec_revoked = _register_user(client, "Revoked Recipient", "sd-rec2@trustvault.io")

    _u, owner_csrf = _login_user(client, "sd-owner@trustvault.io")
    doc = _upload_pdf(client, owner_csrf, "quarterly-plan.pdf")
    doc_id = doc["id"]

    active_share = _share_document(client, owner_csrf, doc_id, "sd-rec@trustvault.io", "download")
    revoked_share = _share_document(client, owner_csrf, doc_id, "sd-rec2@trustvault.io", "view")

    # Revoke one share before deletion to verify revoked_at history stays intact too.
    rev_resp = client.delete(
        f"/api/shares/{revoked_share['id']}",
        headers={"X-CSRF-Token": owner_csrf},
    )
    assert rev_resp.status_code == 200

    with app.app_context():
        db_doc = db.session.get(Document, doc_id)
        stored_path = Path(app.config["DOCUMENT_STORAGE_DIR"]) / db_doc.storage_path
        assert stored_path.is_file()

    # Owner performs soft delete (supply spoofed owner_id to prove backend ignores it).
    del_resp = client.delete(
        f"/api/documents/{doc_id}",
        json={"owner_id": 999999},
        headers={"X-CSRF-Token": owner_csrf},
    )
    assert del_resp.status_code == 200
    payload = del_resp.get_json()["data"]
    assert payload["already_deleted"] is False
    assert payload["document"]["id"] == doc_id

    with app.app_context():
        db_doc = db.session.get(Document, doc_id)
        assert db_doc is not None
        assert db_doc.deleted_at is not None
        assert (Path(app.config["DOCUMENT_STORAGE_DIR"]) / db_doc.storage_path).is_file()

        # Both active and revoked Share rows remain preserved in DB.
        s1 = db.session.get(Share, active_share["id"])
        s2 = db.session.get(Share, revoked_share["id"])
        assert s1 is not None and s1.revoked_at is None
        assert s2 is not None and s2.revoked_at is not None

        # Exactly 1 delete audit entry recorded and hash chain verified.
        delete_logs = AuditLog.query.filter_by(action="delete", document_id=doc_id).all()
        assert len(delete_logs) == 1
        assert delete_logs[0].actor_id == owner["id"]
        assert delete_logs[0].document_id == doc_id

        verification = verify_audit_chain()
        assert verification["valid"] is True
        assert verification["total_entries"] == verification["verified_entries"]

        chain_state = AuditChainState.query.order_by(AuditChainState.id.desc()).first()
        latest_log = AuditLog.query.order_by(AuditLog.id.desc()).first()
        assert chain_state.last_hash == latest_log.current_hash

    # Owner cannot see deleted doc in GET /api/documents or GET /api/shares/shared-by-me.
    list_resp = client.get("/api/documents")
    assert list_resp.status_code == 200
    assert list_resp.get_json()["data"]["documents"] == []

    shared_by_me_resp = client.get("/api/shares/shared-by-me")
    assert shared_by_me_resp.status_code == 200
    assert shared_by_me_resp.get_json()["data"]["shares"] == []

    # Post-delete owner access attempts (view, download, share, list shares) fail cleanly with 404.
    assert client.get(f"/api/documents/{doc_id}/view").status_code == 404
    assert client.get(f"/api/documents/{doc_id}/download").status_code == 404
    assert client.get(f"/api/documents/{doc_id}/shares").status_code == 404
    assert (
        client.post(
            f"/api/documents/{doc_id}/share",
            json={"recipient_email": "sd-rec@trustvault.io", "permission": "view"},
            headers={"X-CSRF-Token": owner_csrf},
        ).status_code
        == 404
    )

    # Repeated delete is safe/idempotent and creates no duplicate delete audit log.
    first_deleted_at = None
    with app.app_context():
        first_deleted_at = db.session.get(Document, doc_id).deleted_at

    repeat_resp = client.delete(
        f"/api/documents/{doc_id}",
        headers={"X-CSRF-Token": owner_csrf},
    )
    assert repeat_resp.status_code == 200
    assert repeat_resp.get_json()["data"]["already_deleted"] is True

    with app.app_context():
        assert db.session.get(Document, doc_id).deleted_at == first_deleted_at
        assert AuditLog.query.filter_by(action="delete", document_id=doc_id).count() == 1
        assert verify_audit_chain()["valid"] is True


def test_recipient_and_admin_visibility_and_authorization_for_soft_delete(app, client):
    """Recipients, unrelated users, and non-owner admins cannot delete; deleted docs vanish from Shared With Me."""
    owner = _register_user(client, "Owner User", "authz-owner@trustvault.io")
    _rec = _register_user(client, "Recipient User", "authz-rec@trustvault.io")
    _stranger = _register_user(client, "Stranger User", "authz-stranger@trustvault.io")
    admin = _register_user(client, "Admin User", "authz-admin@trustvault.io")

    with app.app_context():
        admin_user = db.session.get(User, admin["id"])
        admin_user.role = "admin"
        db.session.commit()

    # Unauthenticated request -> 403 without pre-auth CSRF, 401 with pre-auth CSRF
    anon_client = app.test_client()
    assert anon_client.delete("/api/documents/1").status_code == 403
    pre_csrf = _get_csrf(anon_client)
    assert (
        anon_client.delete(
            "/api/documents/1",
            headers={"X-CSRF-Token": pre_csrf},
        ).status_code
        == 401
    )

    # Owner logs in, uploads, and shares with recipient.
    _u, owner_csrf = _login_user(client, "authz-owner@trustvault.io")
    doc = _upload_pdf(client, owner_csrf, "shared-secret.pdf")
    doc_id = doc["id"]
    _share_document(client, owner_csrf, doc_id, "authz-rec@trustvault.io", "download")

    # Missing / bad CSRF fails 403 and preserves active doc.
    assert client.delete(f"/api/documents/{doc_id}").status_code == 403
    assert (
        client.delete(
            f"/api/documents/{doc_id}",
            headers={"X-CSRF-Token": "wrong-token"},
        ).status_code
        == 403
    )

    # Recipient sees document before deletion, cannot delete it.
    _u, rec_csrf = _login_user(client, "authz-rec@trustvault.io")
    before_swm = client.get("/api/shares/shared-with-me").get_json()["data"]["shares"]
    assert len(before_swm) == 1
    assert before_swm[0]["document_id"] == doc_id

    rec_del = client.delete(
        f"/api/documents/{doc_id}",
        headers={"X-CSRF-Token": rec_csrf},
    )
    assert rec_del.status_code == 403

    # Stranger cannot delete (403) and unknown doc returns 404.
    _u, stranger_csrf = _login_user(client, "authz-stranger@trustvault.io")
    assert (
        client.delete(
            f"/api/documents/{doc_id}",
            headers={"X-CSRF-Token": stranger_csrf},
        ).status_code
        == 403
    )
    assert (
        client.delete(
            "/api/documents/999999",
            headers={"X-CSRF-Token": stranger_csrf},
        ).status_code
        == 404
    )

    # Owner soft-deletes the document.
    _u, owner_csrf = _login_user(client, "authz-owner@trustvault.io")
    assert (
        client.delete(
            f"/api/documents/{doc_id}",
            headers={"X-CSRF-Token": owner_csrf},
        ).status_code
        == 200
    )

    # Non-owner probing deleted document gets 404 without leaking ownership/existence.
    _u, stranger_csrf = _login_user(client, "authz-stranger@trustvault.io")
    assert (
        client.delete(
            f"/api/documents/{doc_id}",
            headers={"X-CSRF-Token": stranger_csrf},
        ).status_code
        == 404
    )

    # Recipient immediately loses visibility in Shared With Me and access via view/download.
    _u, _rec_csrf = _login_user(client, "authz-rec@trustvault.io")
    after_swm = client.get("/api/shares/shared-with-me").get_json()["data"]["shares"]
    assert after_swm == []
    assert client.get(f"/api/documents/{doc_id}/view").status_code == 404
    assert client.get(f"/api/documents/{doc_id}/download").status_code == 404

    # Admin audit endpoint still exposes the full preserved history including delete.
    _u, _admin_csrf = _login_user(client, "authz-admin@trustvault.io")
    audit_resp = client.get("/api/admin/audit-logs?action=delete")
    assert audit_resp.status_code == 200
    audit_data = audit_resp.get_json()["data"]
    assert audit_data["verification"]["valid"] is True
    logs = [entry for entry in audit_data["audit_logs"] if entry["document_id"] == doc_id]
    assert len(logs) == 1
    assert logs[0]["actor_id"] == owner["id"]
    assert logs[0]["document_id"] == doc_id


def test_soft_delete_rolls_back_deleted_at_when_audit_fails(app, client, monkeypatch):
    """If recording the delete audit event fails, deleted_at is rolled back atomically."""
    _owner = _register_user(client, "Rollback Owner", "sd-rollback@trustvault.io")
    _u, owner_csrf = _login_user(client, "sd-rollback@trustvault.io")
    doc = _upload_pdf(client, owner_csrf, "rollback-check.pdf")
    doc_id = doc["id"]

    from app.services import document_service

    def _boom(**_kwargs):
        raise AuditServiceError("Simulated audit write failure.")

    monkeypatch.setattr(document_service, "record_audit_event", _boom)

    del_resp = client.delete(
        f"/api/documents/{doc_id}",
        headers={"X-CSRF-Token": owner_csrf},
    )
    assert del_resp.status_code == 500
    assert del_resp.get_json()["code"] == "DELETE_FAILED"

    with app.app_context():
        db_doc = db.session.get(Document, doc_id)
        assert db_doc.deleted_at is None
        assert AuditLog.query.filter_by(action="delete", document_id=doc_id).count() == 0
