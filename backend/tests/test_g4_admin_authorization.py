"""Tests for G4 compliance: Only a document's owner or an admin can share, revoke, or delete it."""

import io
from pathlib import Path

from app.extensions import db
from app.models import AuditChainState, AuditLog, Document, Share, User
from app.services import create_admin_user, verify_audit_chain


def _csrf(client) -> str:
    resp = client.get("/api/auth/csrf")
    assert resp.status_code == 200
    return resp.get_json()["data"]["csrf_token"]


def _register_user(client, name: str, email: str, password: str = "StrongPass!123"):
    resp = client.post(
        "/api/auth/register",
        json={
            "full_name": name,
            "email": email,
            "password": password,
            "confirm_password": password,
        },
        headers={"X-CSRF-Token": _csrf(client)},
    )
    assert resp.status_code == 201
    return resp.get_json()["data"]["user"]


def _login(client, email: str, password: str = "StrongPass!123"):
    resp = client.post(
        "/api/auth/login",
        json={"email": email, "password": password},
        headers={"X-CSRF-Token": _csrf(client)},
    )
    assert resp.status_code == 200
    data = resp.get_json()["data"]
    return data["user"], data["csrf_token"]


def _upload_pdf(client, csrf_token: str, filename: str = "g4-target.pdf"):
    resp = client.post(
        "/api/documents/upload",
        data={
            "file": (
                io.BytesIO(b"%PDF-1.7\n1 0 obj\n<< /Title (G4Document) >>\nendobj\n"),
                filename,
                "application/pdf",
            )
        },
        headers={"X-CSRF-Token": csrf_token},
        content_type="multipart/form-data",
    )
    assert resp.status_code == 201
    return resp.get_json()["data"]["document"]


def test_g4_admin_can_share_revoke_and_delete_while_non_owners_and_recipients_are_denied(app):
    """G4: Owner or admin can share, revoke, and soft-delete; recipients and outsiders receive 403."""
    owner_client = app.test_client()
    rec_client = app.test_client()
    outsider_client = app.test_client()
    admin_client = app.test_client()

    owner = _register_user(owner_client, "G4 Owner", "g4-owner@trustvault.io")
    rec = _register_user(rec_client, "G4 Recipient", "g4-rec@trustvault.io")
    outsider = _register_user(outsider_client, "G4 Outsider", "g4-outsider@trustvault.io")

    with app.app_context():
        admin_user = create_admin_user(
            full_name="G4 Admin",
            email="g4-admin@trustvault.io",
            password="AdminVault!2026",
        )
        admin_id = admin_user.id

    _uo, owner_csrf = _login(owner_client, owner["email"])
    _ur, rec_csrf = _login(rec_client, rec["email"])
    _ux, outsider_csrf = _login(outsider_client, outsider["email"])
    _ua, admin_csrf = _login(admin_client, "g4-admin@trustvault.io", "AdminVault!2026")

    # Owner uploads a document
    doc = _upload_pdf(owner_client, owner_csrf, "g4-policy.pdf")
    doc_id = doc["id"]

    # 1. Admin shares another user's document with recipient (download permission)
    admin_share_resp = admin_client.post(
        f"/api/documents/{doc_id}/share",
        json={"recipient_email": rec["email"], "permission": "download"},
        headers={"X-CSRF-Token": admin_csrf},
    )
    assert admin_share_resp.status_code == 201
    share = admin_share_resp.get_json()["data"]["share"]
    share_id = share["id"]

    # Verify share belongs to real owner and recipient now has view + download access
    with app.app_context():
        db_share = db.session.get(Share, share_id)
        assert db_share is not None
        assert db_share.owner_id == owner["id"]
        assert db_share.shared_with_user_id == rec["id"]

    assert rec_client.get(f"/api/documents/{doc_id}/view").status_code == 200
    assert rec_client.get(f"/api/documents/{doc_id}/download").status_code == 200

    # Admin and owner can both inspect shares on the document
    assert admin_client.get(f"/api/documents/{doc_id}/shares").status_code == 200
    assert owner_client.get(f"/api/documents/{doc_id}/shares").status_code == 200

    # 4. Ordinary non-owner outsider cannot share, list shares, revoke, or delete
    assert (
        outsider_client.post(
            f"/api/documents/{doc_id}/share",
            json={"recipient_email": outsider["email"], "permission": "view"},
            headers={"X-CSRF-Token": outsider_csrf},
        ).status_code
        == 403
    )
    assert outsider_client.get(f"/api/documents/{doc_id}/shares").status_code == 403
    assert outsider_client.delete(f"/api/shares/{share_id}", headers={"X-CSRF-Token": outsider_csrf}).status_code == 403
    assert outsider_client.delete(f"/api/documents/{doc_id}", headers={"X-CSRF-Token": outsider_csrf}).status_code == 403

    # 5. Recipient (even with download permission) gains zero owner/admin privileges
    assert (
        rec_client.post(
            f"/api/documents/{doc_id}/share",
            json={"recipient_email": outsider["email"], "permission": "view"},
            headers={"X-CSRF-Token": rec_csrf},
        ).status_code
        == 403
    )
    assert rec_client.get(f"/api/documents/{doc_id}/shares").status_code == 403
    assert rec_client.delete(f"/api/shares/{share_id}", headers={"X-CSRF-Token": rec_csrf}).status_code == 403
    assert rec_client.delete(f"/api/documents/{doc_id}", headers={"X-CSRF-Token": rec_csrf}).status_code == 403

    # 2. Admin revokes the share -> recipient immediately loses access; idempotent repeat writes no duplicate audit
    admin_rev_resp = admin_client.delete(
        f"/api/shares/{share_id}",
        headers={"X-CSRF-Token": admin_csrf},
    )
    assert admin_rev_resp.status_code == 200
    assert admin_rev_resp.get_json()["data"]["already_revoked"] is False

    admin_rev_repeat = admin_client.delete(
        f"/api/shares/{share_id}",
        headers={"X-CSRF-Token": admin_csrf},
    )
    assert admin_rev_repeat.status_code == 200
    assert admin_rev_repeat.get_json()["data"]["already_revoked"] is True

    assert rec_client.get(f"/api/documents/{doc_id}/view").status_code == 403
    assert rec_client.get(f"/api/documents/{doc_id}/download").status_code == 403

    # 3. Admin soft-deletes another user's document; idempotent repeat writes no duplicate delete audit
    admin_del_resp = admin_client.delete(
        f"/api/documents/{doc_id}",
        headers={"X-CSRF-Token": admin_csrf},
    )
    assert admin_del_resp.status_code == 200
    assert admin_del_resp.get_json()["data"]["already_deleted"] is False

    admin_del_repeat = admin_client.delete(
        f"/api/documents/{doc_id}",
        headers={"X-CSRF-Token": admin_csrf},
    )
    assert admin_del_repeat.status_code == 200
    assert admin_del_repeat.get_json()["data"]["already_deleted"] is True

    # Deleted document disappears from listings and access endpoints while row/file/history remain
    assert all(d["id"] != doc_id for d in owner_client.get("/api/documents").get_json()["data"]["documents"])
    assert owner_client.get(f"/api/documents/{doc_id}/view").status_code == 404
    assert admin_client.get(f"/api/documents/{doc_id}/download").status_code == 404

    # 6 & 7. Each successful admin action created exactly 1 audit event & hash chain remains valid
    with app.app_context():
        db_doc = db.session.get(Document, doc_id)
        assert db_doc is not None and db_doc.deleted_at is not None
        assert (Path(app.config["DOCUMENT_STORAGE_DIR"]) / db_doc.storage_path).is_file()

        admin_shares = AuditLog.query.filter_by(action="share", actor_id=admin_id, document_id=doc_id).all()
        admin_revokes = AuditLog.query.filter_by(action="revoke", actor_id=admin_id, document_id=doc_id).all()
        admin_deletes = AuditLog.query.filter_by(action="delete", actor_id=admin_id, document_id=doc_id).all()
        assert len(admin_shares) == 1
        assert len(admin_revokes) == 1
        assert len(admin_deletes) == 1

        # Existing owner role remains 'user', outsider remains 'user', admin remains 'admin'
        assert db.session.get(User, owner["id"]).role == "user"
        assert db.session.get(User, rec["id"]).role == "user"
        assert db.session.get(User, outsider["id"]).role == "user"
        assert db.session.get(User, admin_id).role == "admin"

        verification = verify_audit_chain()
        assert verification["valid"] is True
        assert verification["verified_entries"] == verification["total_entries"]

        chain_state = AuditChainState.query.order_by(AuditChainState.id.desc()).first()
        latest_log = AuditLog.query.order_by(AuditLog.id.desc()).first()
        assert chain_state.last_hash == latest_log.current_hash
