"""End-to-end tests for the immediate upload-then-share and revocation workflow."""

import io

from app.extensions import db
from app.models import Share, User
from app.services import create_user_session


def _create_user_and_login(app, client, email: str, role: str = "user"):
    normalized = email.strip().lower()
    with app.app_context():
        user = User(name=normalized.split("@")[0].title(), email=normalized, role=role)
        user.set_password("StrongPass!123")
        db.session.add(user)
        db.session.flush()
        user_id = user.id
        raw_token, raw_csrf, _ = create_user_session(user)

    client.set_cookie("tv_session", raw_token)
    return user_id, raw_csrf


def _switch_user(app, client, email: str):
    normalized = email.strip().lower()
    with app.app_context():
        user = User.query.filter_by(email=normalized).first()
        assert user is not None
        raw_token, raw_csrf, _ = create_user_session(user)
    client.set_cookie("tv_session", raw_token)
    return raw_csrf


def test_immediate_upload_then_view_only_and_download_share_and_revoke_flow(app, client):
    """Verify upload -> private default -> immediate share (view/download) -> rejection checks -> revoke."""
    _owner_id, owner_csrf = _create_user_and_login(app, client, "owner-flow@trustvault.io")
    _rec_id, _ = _create_user_and_login(app, client, "recipient-flow@trustvault.io")
    owner_csrf = _switch_user(app, client, "owner-flow@trustvault.io")

    # 1. Upload first document; confirm private by default (zero automatic shares)
    up1 = client.post(
        "/api/documents/upload",
        data={
            "file": (
                io.BytesIO(b"%PDF-1.7\n1 0 obj\n<< /Title (Doc1) >>\nendobj\n"),
                "view-only-report.pdf",
                "application/pdf",
            )
        },
        headers={"X-CSRF-Token": owner_csrf},
        content_type="multipart/form-data",
    )
    assert up1.status_code == 201
    doc1 = up1.get_json()["data"]["document"]
    assert "storage_path" not in doc1
    assert "url" not in doc1
    with app.app_context():
        assert Share.query.filter_by(document_id=doc1["id"]).count() == 0

    # 2. Share doc1 immediately with View Only ("view")
    share_view = client.post(
        f"/api/documents/{doc1['id']}/share",
        json={"recipient_email": "recipient-flow@trustvault.io", "permission": "view"},
        headers={"X-CSRF-Token": owner_csrf},
    )
    assert share_view.status_code == 201
    share_view_id = share_view.get_json()["data"]["share"]["id"]

    # 3. Verify duplicate active sharing is rejected cleanly (409)
    dup_share = client.post(
        f"/api/documents/{doc1['id']}/share",
        json={"recipient_email": "recipient-flow@trustvault.io", "permission": "download"},
        headers={"X-CSRF-Token": owner_csrf},
    )
    assert dup_share.status_code == 409
    assert dup_share.get_json()["code"] == "DUPLICATE_SHARE"

    # 4. Verify unregistered email and self-sharing are rejected
    unregistered = client.post(
        f"/api/documents/{doc1['id']}/share",
        json={"recipient_email": "missing-user@trustvault.io", "permission": "view"},
        headers={"X-CSRF-Token": owner_csrf},
    )
    assert unregistered.status_code == 404
    assert unregistered.get_json()["code"] == "RECIPIENT_NOT_FOUND"

    self_share = client.post(
        f"/api/documents/{doc1['id']}/share",
        json={"recipient_email": "owner-flow@trustvault.io", "permission": "view"},
        headers={"X-CSRF-Token": owner_csrf},
    )
    assert self_share.status_code == 400
    assert self_share.get_json()["code"] == "SELF_SHARE_NOT_ALLOWED"

    # 5. Upload second document and share with Download ("download")
    up2 = client.post(
        "/api/documents/upload",
        data={
            "file": (
                io.BytesIO(b"Quarterly metrics,revenue\nQ4,10000\n"),
                "metrics.csv",
                "text/csv",
            )
        },
        headers={"X-CSRF-Token": owner_csrf},
        content_type="multipart/form-data",
    )
    assert up2.status_code == 201
    doc2 = up2.get_json()["data"]["document"]

    share_dl = client.post(
        f"/api/documents/{doc2['id']}/share",
        json={"recipient_email": "recipient-flow@trustvault.io", "permission": "download"},
        headers={"X-CSRF-Token": owner_csrf},
    )
    assert share_dl.status_code == 201

    # 6. Recipient verifies View Only on doc1 (view=200, download=403) & Download on doc2 (both=200)
    _switch_user(app, client, "recipient-flow@trustvault.io")
    v1 = client.get(f"/api/documents/{doc1['id']}/view")
    assert v1.status_code == 200
    v1.close()

    d1 = client.get(f"/api/documents/{doc1['id']}/download")
    assert d1.status_code == 403
    assert d1.get_json()["code"] == "FORBIDDEN"

    v2 = client.get(f"/api/documents/{doc2['id']}/view")
    assert v2.status_code == 200
    v2.close()

    d2 = client.get(f"/api/documents/{doc2['id']}/download")
    assert d2.status_code == 200
    assert d2.headers.get("Content-Disposition", "").startswith("attachment;")
    d2.close()

    # Shared With Me lists both doc1 (view) and doc2 (download)
    with_me = client.get("/api/shares/shared-with-me").get_json()["data"]["shares"]
    assert {item["document_id"]: item["permission"] for item in with_me} == {
        doc1["id"]: "view",
        doc2["id"]: "download",
    }

    # 7. Owner revokes doc1 share -> recipient immediately loses view access; owner keeps access
    owner_csrf = _switch_user(app, client, "owner-flow@trustvault.io")
    rev = client.delete(
        f"/api/shares/{share_view_id}",
        headers={"X-CSRF-Token": owner_csrf},
    )
    assert rev.status_code == 200

    owner_v1 = client.get(f"/api/documents/{doc1['id']}/view")
    assert owner_v1.status_code == 200
    owner_v1.close()

    _switch_user(app, client, "recipient-flow@trustvault.io")
    assert client.get(f"/api/documents/{doc1['id']}/view").status_code == 403
    assert client.get(f"/api/documents/{doc1['id']}/download").status_code == 403
    with_me_after = client.get("/api/shares/shared-with-me").get_json()["data"]["shares"]
    assert {item["document_id"]: item["status"] for item in with_me_after} == {
        doc1["id"]: "revoked",
        doc2["id"]: "active",
    }
    active_after = client.get("/api/shares/shared-with-me?status=active").get_json()["data"]["shares"]
    assert [item["document_id"] for item in active_after] == [doc2["id"]]
