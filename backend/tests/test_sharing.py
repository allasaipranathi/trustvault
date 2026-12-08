"""Integration and security tests for Phase 10 document sharing and permissions."""

import io
from datetime import datetime, timezone

from app.extensions import db
from app.models import Document, Share, User
from app.security import authorize_document_action
from app.services import create_user_session


def _create_user_and_login(app, client, email: str, role: str = "user"):
    normalized_email = email.strip().lower()
    with app.app_context():
        user = User(name=normalized_email.split("@")[0].title(), email=normalized_email, role=role)
        user.set_password("StrongPass!123")
        db.session.add(user)
        db.session.flush()
        user_id = user.id
        raw_token, raw_csrf, _ = create_user_session(user)

    client.set_cookie("tv_session", raw_token)
    return user_id, raw_csrf


def _switch_login(app, client, email: str):
    normalized_email = email.strip().lower()
    with app.app_context():
        user = User.query.filter_by(email=normalized_email).first()
        assert user is not None
        raw_token, raw_csrf, _ = create_user_session(user)
        user_id = user.id

    client.set_cookie("tv_session", raw_token)
    return user_id, raw_csrf


def _upload_sample_doc(client, csrf_token: str, filename: str = "shared-doc.pdf") -> dict:
    resp = client.post(
        "/api/documents/upload",
        data={
            "file": (
                io.BytesIO(b"%PDF-1.7\n1 0 obj\n<< /Title (Shared) >>\nendobj\n"),
                filename,
                "application/pdf",
            )
        },
        headers={"X-CSRF-Token": csrf_token},
        content_type="multipart/form-data",
    )
    assert resp.status_code == 201
    return resp.get_json()["data"]["document"]


def test_owner_can_share_and_ignores_client_owner_id(app, client):
    """Owner shares an uploaded document with a registered user safely without exposing paths."""
    owner_id, owner_csrf = _create_user_and_login(app, client, "owner10@trustvault.io")
    doc = _upload_sample_doc(client, owner_csrf)

    recipient_id, _ = _create_user_and_login(app, client, "collab10@trustvault.io")
    _, owner_csrf = _switch_login(app, client, "owner10@trustvault.io")

    resp = client.post(
        f"/api/documents/{doc['id']}/share",
        json={
            "recipient_email": "COLLAB10@trustvault.io",
            "permission": "view",
            "owner_id": recipient_id,  # must be ignored
        },
        headers={"X-CSRF-Token": owner_csrf},
    )
    assert resp.status_code == 201
    payload = resp.get_json()
    assert payload["status"] == "success"
    share_data = payload["data"]["share"]
    assert share_data["document_id"] == doc["id"]
    assert share_data["recipient_email"] == "collab10@trustvault.io"
    assert share_data["permission"] == "view"
    assert share_data["status"] == "active"
    assert "storage_path" not in share_data

    with app.app_context():
        stored_share = db.session.get(Share, share_data["id"])
        assert stored_share is not None
        assert stored_share.owner_id == owner_id
        assert stored_share.shared_with_user_id == recipient_id


def test_share_rejects_unknown_recipient_self_share_invalid_permission_and_deleted_doc(app, client):
    """Invalid recipient emails, self-shares, invalid permissions, and deleted docs are rejected."""
    _owner_id, owner_csrf = _create_user_and_login(app, client, "valowner@trustvault.io")
    doc = _upload_sample_doc(client, owner_csrf)

    # Unknown recipient email -> 404
    unknown = client.post(
        f"/api/documents/{doc['id']}/share",
        json={"recipient_email": "nobody@trustvault.io", "permission": "view"},
        headers={"X-CSRF-Token": owner_csrf},
    )
    assert unknown.status_code == 404
    assert unknown.get_json()["code"] == "RECIPIENT_NOT_FOUND"

    # Self-sharing -> 400
    self_share = client.post(
        f"/api/documents/{doc['id']}/share",
        json={"recipient_email": "valowner@trustvault.io", "permission": "view"},
        headers={"X-CSRF-Token": owner_csrf},
    )
    assert self_share.status_code == 400
    assert self_share.get_json()["code"] == "SELF_SHARE_NOT_ALLOWED"

    # Invalid permissions -> 400
    _rec_id, _ = _create_user_and_login(app, client, "validrec@trustvault.io")
    _, owner_csrf = _switch_login(app, client, "valowner@trustvault.io")
    for bad_perm in ("edit", "admin", "read", "", None):
        bad_resp = client.post(
            f"/api/documents/{doc['id']}/share",
            json={"recipient_email": "validrec@trustvault.io", "permission": bad_perm},
            headers={"X-CSRF-Token": owner_csrf},
        )
        assert bad_resp.status_code == 400
        assert bad_resp.get_json()["code"] == "INVALID_PERMISSION"

    # Soft-deleted document -> 404
    with app.app_context():
        stored_doc = db.session.get(Document, doc["id"])
        stored_doc.deleted_at = datetime.now(timezone.utc)
        db.session.commit()

    deleted_resp = client.post(
        f"/api/documents/{doc['id']}/share",
        json={"recipient_email": "validrec@trustvault.io", "permission": "view"},
        headers={"X-CSRF-Token": owner_csrf},
    )
    assert deleted_resp.status_code == 404
    assert deleted_resp.get_json()["code"] == "DOCUMENT_NOT_FOUND"


def test_duplicate_active_share_rejected_with_409(app, client):
    """Creating a second active share for the same document and recipient fails with 409."""
    _owner_id, owner_csrf = _create_user_and_login(app, client, "dupowner@trustvault.io")
    doc = _upload_sample_doc(client, owner_csrf)
    _create_user_and_login(app, client, "duprec@trustvault.io")
    _, owner_csrf = _switch_login(app, client, "dupowner@trustvault.io")

    first = client.post(
        f"/api/documents/{doc['id']}/share",
        json={"recipient_email": "duprec@trustvault.io", "permission": "view"},
        headers={"X-CSRF-Token": owner_csrf},
    )
    assert first.status_code == 201

    duplicate = client.post(
        f"/api/documents/{doc['id']}/share",
        json={"recipient_email": "duprec@trustvault.io", "permission": "download"},
        headers={"X-CSRF-Token": owner_csrf},
    )
    assert duplicate.status_code == 409
    assert duplicate.get_json()["code"] == "DUPLICATE_SHARE"


def test_recipient_permissions_enforced_for_view_download_and_share(app, client):
    """View-only recipients can view not download; download recipients can do both; neither can share/revoke."""
    _owner_id, owner_csrf = _create_user_and_login(app, client, "permowner@trustvault.io")
    doc = _upload_sample_doc(client, owner_csrf, "policy.pdf")

    _create_user_and_login(app, client, "viewer10@trustvault.io")
    _create_user_and_login(app, client, "downloader10@trustvault.io")
    _create_user_and_login(app, client, "outsider10@trustvault.io")
    _, owner_csrf = _switch_login(app, client, "permowner@trustvault.io")

    assert (
        client.post(
            f"/api/documents/{doc['id']}/share",
            json={"recipient_email": "viewer10@trustvault.io", "permission": "view"},
            headers={"X-CSRF-Token": owner_csrf},
        ).status_code
        == 201
    )
    assert (
        client.post(
            f"/api/documents/{doc['id']}/share",
            json={"recipient_email": "downloader10@trustvault.io", "permission": "download"},
            headers={"X-CSRF-Token": owner_csrf},
        ).status_code
        == 201
    )

    # 1. Viewer: /view -> 200, /download -> 403, /share -> 403, /shares -> 403
    viewer_id, viewer_csrf = _switch_login(app, client, "viewer10@trustvault.io")
    view_ok = client.get(f"/api/documents/{doc['id']}/view")
    assert view_ok.status_code == 200
    assert view_ok.data.startswith(b"%PDF-1.7")
    view_ok.close()

    assert client.get(f"/api/documents/{doc['id']}/download").status_code == 403
    assert (
        client.post(
            f"/api/documents/{doc['id']}/share",
            json={"recipient_email": "outsider10@trustvault.io", "permission": "view"},
            headers={"X-CSRF-Token": viewer_csrf},
        ).status_code
        == 403
    )
    assert client.get(f"/api/documents/{doc['id']}/shares").status_code == 403

    with app.app_context():
        viewer_user = db.session.get(User, viewer_id)
        doc_obj = db.session.get(Document, doc["id"])
        assert authorize_document_action(viewer_user, doc_obj, "revoke") is False
        assert authorize_document_action(viewer_user, doc_obj, "delete") is False

    # 2. Downloader: /view -> 200, /download -> 200, /share -> 403
    _dl_id, dl_csrf = _switch_login(app, client, "downloader10@trustvault.io")
    v_ok = client.get(f"/api/documents/{doc['id']}/view")
    assert v_ok.status_code == 200
    v_ok.close()

    d_ok = client.get(f"/api/documents/{doc['id']}/download")
    assert d_ok.status_code == 200
    assert d_ok.headers.get("Content-Disposition", "").startswith("attachment;")
    d_ok.close()

    assert (
        client.post(
            f"/api/documents/{doc['id']}/share",
            json={"recipient_email": "outsider10@trustvault.io", "permission": "view"},
            headers={"X-CSRF-Token": dl_csrf},
        ).status_code
        == 403
    )

    # 3. Unshared outsider: /view -> 403, /download -> 403, /share -> 403
    _out_id, out_csrf = _switch_login(app, client, "outsider10@trustvault.io")
    assert client.get(f"/api/documents/{doc['id']}/view").status_code == 403
    assert client.get(f"/api/documents/{doc['id']}/download").status_code == 403
    assert (
        client.post(
            f"/api/documents/{doc['id']}/share",
            json={"recipient_email": "viewer10@trustvault.io", "permission": "view"},
            headers={"X-CSRF-Token": out_csrf},
        ).status_code
        == 403
    )


def test_shared_with_me_shared_by_me_and_revoked_share_exclusion(app, client):
    """Shared lists isolate active shares per owner/recipient and exclude revoked shares."""
    _owner1_id, owner1_csrf = _create_user_and_login(app, client, "ownerA@trustvault.io")
    doc1 = _upload_sample_doc(client, owner1_csrf, "alpha.pdf")

    _owner2_id, owner2_csrf = _create_user_and_login(app, client, "ownerB@trustvault.io")
    doc2 = _upload_sample_doc(client, owner2_csrf, "beta.pdf")

    _rec_id, _ = _create_user_and_login(app, client, "recA@trustvault.io")

    # Owner A shares alpha.pdf with recA
    _, owner1_csrf = _switch_login(app, client, "ownerA@trustvault.io")
    share1_resp = client.post(
        f"/api/documents/{doc1['id']}/share",
        json={"recipient_email": "recA@trustvault.io", "permission": "view"},
        headers={"X-CSRF-Token": owner1_csrf},
    )
    assert share1_resp.status_code == 201
    share1_id = share1_resp.get_json()["data"]["share"]["id"]

    # Owner B shares beta.pdf with ownerA
    _, owner2_csrf = _switch_login(app, client, "ownerB@trustvault.io")
    assert (
        client.post(
            f"/api/documents/{doc2['id']}/share",
            json={"recipient_email": "ownerA@trustvault.io", "permission": "download"},
            headers={"X-CSRF-Token": owner2_csrf},
        ).status_code
        == 201
    )

    # Check Owner A's /shared-by-me and /documents/<id>/shares
    _switch_login(app, client, "ownerA@trustvault.io")
    by_me = client.get("/api/shares/shared-by-me").get_json()["data"]["shares"]
    assert len(by_me) == 1
    assert by_me[0]["document_name"] == "alpha.pdf"
    assert by_me[0]["recipient_email"] == "recA@trustvault.io".lower()
    assert "storage_path" not in by_me[0]

    doc_shares = client.get(f"/api/documents/{doc1['id']}/shares").get_json()["data"]["shares"]
    assert len(doc_shares) == 1
    assert doc_shares[0]["id"] == share1_id

    # Check recA's /shared-with-me (sees only alpha.pdf, not beta.pdf)
    _switch_login(app, client, "recA@trustvault.io")
    with_me = client.get("/api/shares/shared-with-me").get_json()["data"]["shares"]
    assert len(with_me) == 1
    assert with_me[0]["original_name"] == "alpha.pdf"
    assert with_me[0]["permission"] == "view"
    assert "storage_path" not in with_me[0]

    # Mark share1 as revoked in DB -> must vanish from active lists & block /view
    with app.app_context():
        s = db.session.get(Share, share1_id)
        s.revoked_at = datetime.now(timezone.utc)
        db.session.commit()

    with_me_after = client.get("/api/shares/shared-with-me").get_json()["data"]["shares"]
    assert len(with_me_after) == 1
    assert with_me_after[0]["status"] == "revoked"
    assert with_me_after[0]["revoked_at"] is not None
    assert client.get("/api/shares/shared-with-me?status=active").get_json()["data"]["shares"] == []
    assert client.get(f"/api/documents/{doc1['id']}/view").status_code == 403

    _switch_login(app, client, "ownerA@trustvault.io")
    assert client.get("/api/shares/shared-by-me").get_json()["data"]["shares"] == []
    assert client.get(f"/api/documents/{doc1['id']}/shares").get_json()["data"]["shares"] == []


def test_share_endpoint_enforces_auth_and_csrf(app, client):
    """Share POST endpoint rejects unauthenticated callers and missing/invalid CSRF tokens."""
    _owner_id, owner_csrf = _create_user_and_login(app, client, "csrfowner@trustvault.io")
    doc = _upload_sample_doc(client, owner_csrf)
    _create_user_and_login(app, client, "csrfrec@trustvault.io")
    _switch_login(app, client, "csrfowner@trustvault.io")

    # Missing CSRF -> 403
    no_csrf = client.post(
        f"/api/documents/{doc['id']}/share",
        json={"recipient_email": "csrfrec@trustvault.io", "permission": "view"},
    )
    assert no_csrf.status_code == 403
    assert no_csrf.get_json()["code"] == "CSRF_INVALID"

    # Invalid CSRF -> 403
    bad_csrf = client.post(
        f"/api/documents/{doc['id']}/share",
        json={"recipient_email": "csrfrec@trustvault.io", "permission": "view"},
        headers={"X-CSRF-Token": "tampered-token"},
    )
    assert bad_csrf.status_code == 403
    assert bad_csrf.get_json()["code"] == "CSRF_INVALID"

    # Unauthenticated -> 401
    client.delete_cookie("tv_session")
    pre_csrf = client.get("/api/auth/csrf").get_json()["data"]["csrf_token"]
    unauth = client.post(
        f"/api/documents/{doc['id']}/share",
        json={"recipient_email": "csrfrec@trustvault.io", "permission": "view"},
        headers={"X-CSRF-Token": pre_csrf},
    )
    assert unauth.status_code == 401
    assert unauth.get_json()["code"] == "UNAUTHORIZED"
