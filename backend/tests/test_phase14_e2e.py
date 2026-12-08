"""Phase 14: Complete integration, end-to-end workflow, and security regression tests."""

import io
from datetime import timedelta
from pathlib import Path

from app.extensions import db
from app.models import AuditChainState, AuditLog, Document, Share, User, UserSession
from app.models.user import utcnow
from app.services import hash_session_token, verify_audit_chain


def _csrf(client) -> str:
    resp = client.get("/api/auth/csrf")
    assert resp.status_code == 200
    return resp.get_json()["data"]["csrf_token"]


def _register(client, name: str, email: str, password: str = "StrongPass!123"):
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


def _login(client, email: str, password: str = "StrongPass!123"):
    token = _csrf(client)
    resp = client.post(
        "/api/auth/login",
        json={"email": email, "password": password},
        headers={"X-CSRF-Token": token},
    )
    assert resp.status_code == 200
    data = resp.get_json()["data"]
    return data["user"], data["csrf_token"]


def _upload_pdf(client, csrf_token: str, filename: str, content: bytes = b"%PDF-1.7\n1 0 obj\n<< /Title (Phase14) >>\nendobj\n"):
    resp = client.post(
        "/api/documents/upload",
        data={"file": (io.BytesIO(content), filename, "application/pdf")},
        headers={"X-CSRF-Token": csrf_token},
        content_type="multipart/form-data",
    )
    assert resp.status_code == 201
    return resp.get_json()["data"]["document"]


def test_phase14_auth_full_e2e_workflow(app, client):
    """Section 1: Full authentication lifecycle, validation, rotation, logout, expiry, and CSRF."""
    token = _csrf(client)

    # Validation checks on registration
    bad_reg = client.post(
        "/api/auth/register",
        json={
            "full_name": "A",
            "email": "not-an-email",
            "password": "short",
            "confirm_password": "mismatch",
        },
        headers={"X-CSRF-Token": token},
    )
    assert bad_reg.status_code == 400
    assert "errors" in bad_reg.get_json()

    # Valid registration forces user role
    user = _register(client, "Phase14 Auth User", "p14-auth@trustvault.io")
    assert user["role"] == "user"

    # Reject invalid credentials without creating a session
    bad_login = client.post(
        "/api/auth/login",
        json={"email": "p14-auth@trustvault.io", "password": "WrongPassword!99"},
        headers={"X-CSRF-Token": _csrf(client)},
    )
    assert bad_login.status_code == 401

    # First valid login creates server session
    _u1, csrf1 = _login(client, "p14-auth@trustvault.io")
    first_cookie = client.get_cookie("tv_session").value

    with app.app_context():
        s1 = UserSession.query.filter_by(token_hash=hash_session_token(first_cookie)).first()
        assert s1 is not None
        assert s1.revoked_at is None

    # Unsafe request without CSRF rejected with 403
    assert client.post("/api/auth/logout").status_code == 403

    # Second login rotates prior session token
    _u2, csrf2 = _login(client, "p14-auth@trustvault.io")
    second_cookie = client.get_cookie("tv_session").value
    assert second_cookie != first_cookie

    with app.app_context():
        old_sess = UserSession.query.filter_by(token_hash=hash_session_token(first_cookie)).first()
        new_sess = UserSession.query.filter_by(token_hash=hash_session_token(second_cookie)).first()
        assert old_sess.revoked_at is not None
        assert new_sess is not None and new_sess.revoked_at is None

    # Old rotated session cookie cannot access protected API
    stale_client = app.test_client()
    stale_client.set_cookie("tv_session", first_cookie)
    assert stale_client.get("/api/documents").status_code == 401

    # Logout revokes current session
    logout_resp = client.post("/api/auth/logout", headers={"X-CSRF-Token": csrf2})
    assert logout_resp.status_code == 200
    assert client.get("/api/documents").status_code == 401

    # Expired session cannot access protected APIs
    _u3, _csrf3 = _login(client, "p14-auth@trustvault.io")
    third_cookie = client.get_cookie("tv_session").value
    with app.app_context():
        s3 = UserSession.query.filter_by(token_hash=hash_session_token(third_cookie)).first()
        s3.expires_at = utcnow() - timedelta(minutes=5)
        db.session.commit()
    assert client.get("/api/documents").status_code == 401


def test_phase14_complete_two_account_document_lifecycle_and_multi_recipient(app):
    """Sections 2 & 4: Full 18-step 2-account + multi-recipient lifecycle and audit integrity."""
    client_a = app.test_client()
    client_b = app.test_client()
    client_c = app.test_client()
    client_admin = app.test_client()

    owner = _register(client_a, "Account A Owner", "p14-owner@trustvault.io")
    rec_b = _register(client_b, "Account B Recipient", "p14-recb@trustvault.io")
    rec_c = _register(client_c, "Account C Recipient", "p14-recc@trustvault.io")
    admin = _register(client_admin, "Platform Admin", "p14-admin@trustvault.io")

    with app.app_context():
        admin_obj = db.session.get(User, admin["id"])
        admin_obj.role = "admin"
        db.session.commit()

    # 1-3: Account A logs in, uploads PDF, sees it in My Documents
    _ua, csrf_a = _login(client_a, owner["email"])
    doc1 = _upload_pdf(client_a, csrf_a, "confidential-brief.pdf", b"%PDF-1.7\n1 0 obj\n<< /Title (DocOne) >>\nendobj\n")
    doc1_id = doc1["id"]

    my_docs = client_a.get("/api/documents").get_json()["data"]["documents"]
    assert [d["id"] for d in my_docs] == [doc1_id]
    assert "storage_path" not in my_docs[0]

    # 4: Account A shares doc1 with B (view) and C (download)
    sh_b_resp = client_a.post(
        f"/api/documents/{doc1_id}/share",
        json={"recipient_email": rec_b["email"], "permission": "view"},
        headers={"X-CSRF-Token": csrf_a},
    )
    assert sh_b_resp.status_code in (200, 201)
    share_b_id = sh_b_resp.get_json()["data"]["share"]["id"]

    sh_c_resp = client_a.post(
        f"/api/documents/{doc1_id}/share",
        json={"recipient_email": rec_c["email"], "permission": "download"},
        headers={"X-CSRF-Token": csrf_a},
    )
    assert sh_c_resp.status_code in (200, 201)

    # 5-7: Account B logs in, checks Shared With Me, views doc1, blocked from downloading
    _ub, csrf_b = _login(client_b, rec_b["email"])
    swm_b = client_b.get("/api/shares/shared-with-me").get_json()["data"]["shares"]
    assert len(swm_b) == 1
    assert swm_b[0]["document_id"] == doc1_id
    assert swm_b[0]["permission"] == "view"
    assert swm_b[0]["status"] == "active"

    view_b = client_b.get(f"/api/documents/{doc1_id}/view")
    assert view_b.status_code == 200
    assert b"%PDF-1.7" in view_b.data
    assert "no-store" in view_b.headers.get("Cache-Control", "")
    assert view_b.headers.get("X-Content-Type-Options") == "nosniff"

    dl_b_blocked = client_b.get(f"/api/documents/{doc1_id}/download")
    assert dl_b_blocked.status_code == 403
    assert b"%PDF-1.7" not in dl_b_blocked.data

    # 8: Account A revokes B; Account C retains active view & download access
    rev_b = client_a.delete(f"/api/shares/{share_b_id}", headers={"X-CSRF-Token": csrf_a})
    assert rev_b.status_code == 200
    assert rev_b.get_json()["data"]["already_revoked"] is False

    # Idempotent repeat revoke creates no duplicate revoke audit row
    rev_b_again = client_a.delete(f"/api/shares/{share_b_id}", headers={"X-CSRF-Token": csrf_a})
    assert rev_b_again.status_code == 200
    assert rev_b_again.get_json()["data"]["already_revoked"] is True

    _uc, _csrf_c = _login(client_c, rec_c["email"])
    assert client_c.get(f"/api/documents/{doc1_id}/view").status_code == 200
    c_dl = client_c.get(f"/api/documents/{doc1_id}/download")
    assert c_dl.status_code == 200
    assert b"%PDF-1.7" in c_dl.data

    # 9-12: Account B sees REVOKED status, and clicking View/Download yields 403 with zero bytes
    swm_b_after_revoke = client_b.get("/api/shares/shared-with-me").get_json()["data"]["shares"]
    assert len(swm_b_after_revoke) == 1
    assert swm_b_after_revoke[0]["status"] == "revoked"
    assert swm_b_after_revoke[0]["revoked_at"] is not None

    view_b_revoked = client_b.get(f"/api/documents/{doc1_id}/view")
    dl_b_revoked = client_b.get(f"/api/documents/{doc1_id}/download")
    assert view_b_revoked.status_code == 403
    assert dl_b_revoked.status_code == 403
    assert b"%PDF-1.7" not in view_b_revoked.data
    assert b"%PDF-1.7" not in dl_b_revoked.data

    # 13-14: Account A uploads doc2, shares with B (download), B views and downloads
    doc2 = _upload_pdf(client_a, csrf_a, "downloadable-report.pdf", b"%PDF-1.7\n1 0 obj\n<< /Title (DocTwo) >>\nendobj\n")
    doc2_id = doc2["id"]
    sh2_resp = client_a.post(
        f"/api/documents/{doc2_id}/share",
        json={"recipient_email": rec_b["email"], "permission": "download"},
        headers={"X-CSRF-Token": csrf_a},
    )
    assert sh2_resp.status_code in (200, 201)
    share2_id = sh2_resp.get_json()["data"]["share"]["id"]

    assert client_b.get(f"/api/documents/{doc2_id}/view").status_code == 200
    dl_b_ok = client_b.get(f"/api/documents/{doc2_id}/download")
    assert dl_b_ok.status_code == 200
    assert b"DocTwo" in dl_b_ok.data

    # Non-owner B cannot soft-delete doc2
    assert client_b.delete(f"/api/documents/{doc2_id}", headers={"X-CSRF-Token": csrf_b}).status_code == 403

    # 15-18: Account A soft-deletes doc2; disappears everywhere, access denied, history preserved
    del2 = client_a.delete(f"/api/documents/{doc2_id}", headers={"X-CSRF-Token": csrf_a})
    assert del2.status_code == 200
    assert del2.get_json()["data"]["already_deleted"] is False
    del2_again = client_a.delete(f"/api/documents/{doc2_id}", headers={"X-CSRF-Token": csrf_a})
    assert del2_again.status_code == 200
    assert del2_again.get_json()["data"]["already_deleted"] is True

    assert all(d["id"] != doc2_id for d in client_a.get("/api/documents").get_json()["data"]["documents"])
    assert all(s["document_id"] != doc2_id for s in client_a.get("/api/shares/shared-by-me?status=all").get_json()["data"]["shares"])
    assert all(s["document_id"] != doc2_id for s in client_b.get("/api/shares/shared-with-me").get_json()["data"]["shares"])

    assert client_a.get(f"/api/documents/{doc2_id}/view").status_code == 404
    assert client_b.get(f"/api/documents/{doc2_id}/view").status_code == 404
    assert client_b.get(f"/api/documents/{doc2_id}/download").status_code == 404
    assert (
        client_a.post(
            f"/api/documents/{doc2_id}/share",
            json={"recipient_email": rec_c["email"], "permission": "view"},
            headers={"X-CSRF-Token": csrf_a},
        ).status_code
        == 404
    )

    # Ordinary users cannot access admin audit or overview endpoints
    assert client_a.get("/api/admin/audit-logs").status_code == 403
    assert client_a.get("/api/admin/overview").status_code == 403
    assert client_b.get("/api/admin/audit-logs/verify").status_code == 403

    # Admin verifies audit ledger, hash chain, and live overview payload
    _uad, _csrf_ad = _login(client_admin, admin["email"])
    ov_resp = client_admin.get("/api/admin/overview")
    assert ov_resp.status_code == 200
    ov = ov_resp.get_json()["data"]
    assert ov["total_users"] == 4
    assert ov["total_documents"] == 1
    assert ov["deleted_documents"] == 1
    assert ov["revoked_shares"] == 1
    assert ov["chain_verification"]["valid"] is True
    assert len(ov["user_directory"]) == 4
    assert all("password_hash" not in row for row in ov["user_directory"])

    with app.app_context():
        db_doc2 = db.session.get(Document, doc2_id)
        db_share2 = db.session.get(Share, share2_id)
        assert db_doc2 is not None and db_doc2.deleted_at is not None
        assert db_share2 is not None
        assert (Path(app.config["DOCUMENT_STORAGE_DIR"]) / db_doc2.storage_path).is_file()

        # Verify exact action counts and zero unauthorized success view/download logs
        assert AuditLog.query.filter_by(action="upload").count() == 2
        assert AuditLog.query.filter_by(action="share").count() == 3
        assert AuditLog.query.filter_by(action="revoke").count() == 1
        assert AuditLog.query.filter_by(action="delete").count() == 1
        assert AuditLog.query.filter_by(action="view", actor_id=rec_b["id"]).count() == 2
        assert AuditLog.query.filter_by(action="download", actor_id=rec_b["id"]).count() == 1

        chain = verify_audit_chain()
        assert chain["valid"] is True
        assert chain["total_entries"] == chain["verified_entries"]
        chain_state = AuditChainState.query.order_by(AuditChainState.id.desc()).first()
        last_log = AuditLog.query.order_by(AuditLog.id.desc()).first()
        assert chain_state.last_hash == last_log.current_hash


def test_phase14_security_headers_private_storage_and_idor_regression(app):
    """Section 3: Security headers, private storage outside static dir, and IDOR/spoofing guards."""
    client_a = app.test_client()
    client_b = app.test_client()

    owner = _register(client_a, "Sec Owner", "p14-sec-a@trustvault.io")
    stranger = _register(client_b, "Sec Stranger", "p14-sec-b@trustvault.io")

    _ua, csrf_a = _login(client_a, owner["email"])
    _ub, csrf_b = _login(client_b, stranger["email"])

    # Path traversal filename must be rejected cleanly with 400
    traversal_resp = client_a.post(
        "/api/documents/upload",
        data={"file": (io.BytesIO(b"%PDF-1.7\n%PrivateFile\n"), "../evil.pdf", "application/pdf")},
        headers={"X-CSRF-Token": csrf_a},
        content_type="multipart/form-data",
    )
    assert traversal_resp.status_code == 400

    # Spoofed owner_id during valid upload still binds to authenticated session user A
    up_resp = client_a.post(
        "/api/documents/upload",
        data={
            "owner_id": str(stranger["id"]),
            "file": (io.BytesIO(b"%PDF-1.7\n%PrivateFile\n"), "private-doc.pdf", "application/pdf"),
        },
        headers={"X-CSRF-Token": csrf_a},
        content_type="multipart/form-data",
    )
    assert up_resp.status_code == 201
    doc_id = up_resp.get_json()["data"]["document"]["id"]

    # Security headers present on JSON and transfer responses
    assert up_resp.headers.get("X-Content-Type-Options") == "nosniff"
    assert up_resp.headers.get("X-Frame-Options") == "DENY"
    assert "default-src" in up_resp.headers.get("Content-Security-Policy", "")

    with app.app_context():
        db_doc = db.session.get(Document, doc_id)
        assert db_doc.owner_id == owner["id"]
        storage_dir = Path(app.config["DOCUMENT_STORAGE_DIR"]).resolve()
        stored_file = (storage_dir / db_doc.storage_path).resolve()
        assert stored_file.is_file()
        assert stored_file.is_relative_to(storage_dir)
        if app.static_folder:
            assert not stored_file.is_relative_to(Path(app.static_folder).resolve())

    # Stranger cannot IDOR view, download, share, list shares, or delete doc_id
    assert client_b.get(f"/api/documents/{doc_id}/view").status_code == 403
    assert client_b.get(f"/api/documents/{doc_id}/download").status_code == 403
    assert client_b.get(f"/api/documents/{doc_id}/shares").status_code == 403
    assert (
        client_b.post(
            f"/api/documents/{doc_id}/share",
            json={"recipient_email": stranger["email"], "permission": "download", "owner_id": owner["id"]},
            headers={"X-CSRF-Token": csrf_b},
        ).status_code
        == 403
    )
    assert client_b.delete(f"/api/documents/{doc_id}", headers={"X-CSRF-Token": csrf_b}).status_code == 403
