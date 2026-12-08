"""Two-account HTTP end-to-end tests for Shared With Me via real register/login flows."""

import io
from datetime import datetime, timezone

from app.extensions import db
from app.models import Document, Share, User


def _get_csrf(client) -> str:
    resp = client.get("/api/auth/csrf")
    assert resp.status_code == 200
    return resp.get_json()["data"]["csrf_token"]


def _register_and_login(client, full_name: str, email: str, password: str = "StrongPass!123"):
    csrf = _get_csrf(client)
    reg = client.post(
        "/api/auth/register",
        json={
            "full_name": full_name,
            "email": email,
            "password": password,
            "confirm_password": password,
        },
        headers={"X-CSRF-Token": csrf},
    )
    assert reg.status_code == 201

    csrf = _get_csrf(client)
    login = client.post(
        "/api/auth/login",
        json={"email": email, "password": password},
        headers={"X-CSRF-Token": csrf},
    )
    assert login.status_code == 200
    payload = login.get_json()["data"]
    return payload["user"], payload["csrf_token"]


def _login(client, email: str, password: str = "StrongPass!123"):
    csrf = _get_csrf(client)
    login = client.post(
        "/api/auth/login",
        json={"email": email, "password": password},
        headers={"X-CSRF-Token": csrf},
    )
    assert login.status_code == 200
    payload = login.get_json()["data"]
    return payload["user"], payload["csrf_token"]


def _logout(client, csrf_token: str):
    resp = client.post("/api/auth/logout", headers={"X-CSRF-Token": csrf_token})
    assert resp.status_code == 200


def test_two_account_share_appears_in_recipient_shared_with_me_and_enforces_permissions(app, client):
    """Account A shares view + download docs -> Account B logs in -> sees both -> revoke removes."""
    # Register Account B first, then log out so Account A is cleanly logged in
    user_b, csrf_b = _register_and_login(client, "Recipient Beta", "beta@trustvault.io")
    _logout(client, csrf_b)

    # Account A registers & logs in
    user_a, csrf_a = _register_and_login(client, "Owner Alpha", "alpha@trustvault.io")

    # Account A uploads two documents
    up_view = client.post(
        "/api/documents/upload",
        data={
            "file": (
                io.BytesIO(b"%PDF-1.7\n1 0 obj\n<< /Title (ViewDoc) >>\nendobj\n"),
                "alpha-view-only.pdf",
                "application/pdf",
            )
        },
        headers={"X-CSRF-Token": csrf_a},
        content_type="multipart/form-data",
    )
    assert up_view.status_code == 201
    doc_view = up_view.get_json()["data"]["document"]

    up_dl = client.post(
        "/api/documents/upload",
        data={
            "file": (
                io.BytesIO(b"Quarterly revenue summary"),
                "alpha-download.txt",
                "text/plain",
            )
        },
        headers={"X-CSRF-Token": csrf_a},
        content_type="multipart/form-data",
    )
    assert up_dl.status_code == 201
    doc_dl = up_dl.get_json()["data"]["document"]

    # Account A shares doc_view with 'view' and doc_dl with 'download' to Account B
    share1_resp = client.post(
        f"/api/documents/{doc_view['id']}/share",
        json={"recipient_email": "BETA@trustvault.io", "permission": "view"},
        headers={"X-CSRF-Token": csrf_a},
    )
    assert share1_resp.status_code == 201
    share1_id = share1_resp.get_json()["data"]["share"]["id"]

    share2_resp = client.post(
        f"/api/documents/{doc_dl['id']}/share",
        json={"recipient_email": "beta@trustvault.io", "permission": "download"},
        headers={"X-CSRF-Token": csrf_a},
    )
    assert share2_resp.status_code == 201
    share2_id = share2_resp.get_json()["data"]["share"]["id"]

    # Verify exact DB state in shares table
    with app.app_context():
        s1 = db.session.get(Share, share1_id)
        s2 = db.session.get(Share, share2_id)
        assert s1 is not None and s1.owner_id == user_a["id"] and s1.shared_with_user_id == user_b["id"]
        assert s1.permission == "view" and s1.revoked_at is None
        assert s2 is not None and s2.owner_id == user_a["id"] and s2.shared_with_user_id == user_b["id"]
        assert s2.permission == "download" and s2.revoked_at is None

    # Account A logs out; Account B logs in
    _logout(client, csrf_a)
    _user_b_again, csrf_b = _login(client, "beta@trustvault.io")

    # Account B requests Shared With Me (even attempting user_id override must return only B's shares)
    swm_resp = client.get(
        f"/api/shares/shared-with-me?user_id={user_a['id']}&email=alpha@trustvault.io",
        headers={"X-User-Id": str(user_a["id"])},
    )
    assert swm_resp.status_code == 200
    items = swm_resp.get_json()["data"]["shares"]
    assert len(items) == 2

    by_doc = {item["document_id"]: item for item in items}
    assert set(by_doc.keys()) == {doc_view["id"], doc_dl["id"]}

    # Verify exact field contract consumed by SharedWithMePage.jsx
    view_item = by_doc[doc_view["id"]]
    assert view_item["share_id"] == share1_id
    assert view_item["original_name"] == "alpha-view-only.pdf"
    assert view_item["owner_name"] == "Owner Alpha"
    assert view_item["owner_email"] == "alpha@trustvault.io"
    assert view_item["permission"] == "view"
    assert view_item["shared_at"] is not None
    assert "storage_path" not in view_item

    dl_item = by_doc[doc_dl["id"]]
    assert dl_item["share_id"] == share2_id
    assert dl_item["original_name"] == "alpha-download.txt"
    assert dl_item["owner_name"] == "Owner Alpha"
    assert dl_item["permission"] == "download"

    # Account B can view view-only doc (200) but cannot download (403)
    v1 = client.get(f"/api/documents/{doc_view['id']}/view")
    assert v1.status_code == 200
    v1.close()
    assert client.get(f"/api/documents/{doc_view['id']}/download").status_code == 403

    # Account B can view AND download download-permitted doc (200)
    v2 = client.get(f"/api/documents/{doc_dl['id']}/view")
    assert v2.status_code == 200
    v2.close()
    d2 = client.get(f"/api/documents/{doc_dl['id']}/download")
    assert d2.status_code == 200
    assert d2.data == b"Quarterly revenue summary"
    d2.close()

    # Account A logs back in and revokes share1; soft-deletes doc_dl -> both vanish from Shared With Me
    _logout(client, csrf_b)
    _user_a_again, csrf_a = _login(client, "alpha@trustvault.io")
    assert (
        client.delete(f"/api/shares/{share1_id}", headers={"X-CSRF-Token": csrf_a}).status_code
        == 200
    )

    _logout(client, csrf_a)
    _user_b3, _csrf_b3 = _login(client, "beta@trustvault.io")
    all_after = client.get("/api/shares/shared-with-me").get_json()["data"]["shares"]
    by_doc_after = {row["document_id"]: row for row in all_after}
    assert by_doc_after[doc_view["id"]]["status"] == "revoked"
    assert by_doc_after[doc_view["id"]]["revoked_at"] is not None
    assert by_doc_after[doc_dl["id"]]["status"] == "active"
    assert by_doc_after[doc_dl["id"]]["revoked_at"] is None
    revoked_view_resp = client.get(f"/api/documents/{doc_view['id']}/view")
    assert revoked_view_resp.status_code == 403
    assert revoked_view_resp.get_json()["code"] == "FORBIDDEN"
    assert b"%PDF" not in revoked_view_resp.data

    revoked_dl_resp = client.get(f"/api/documents/{doc_view['id']}/download")
    assert revoked_dl_resp.status_code == 403
    assert revoked_dl_resp.get_json()["code"] == "FORBIDDEN"
    assert b"%PDF" not in revoked_dl_resp.data
    assert "attachment" not in revoked_dl_resp.headers.get("Content-Disposition", "")

    # Active share still works normally
    dl_still_ok = client.get(f"/api/documents/{doc_dl['id']}/download")
    assert dl_still_ok.status_code == 200
    dl_still_ok.close()

    # If doc_dl is soft-deleted, it must disappear from Shared With Me
    with app.app_context():
        deleted_doc = db.session.get(Document, doc_dl["id"])
        deleted_doc.deleted_at = datetime.now(timezone.utc)
        db.session.commit()

    after_delete = client.get("/api/shares/shared-with-me").get_json()["data"]["shares"]
    assert [row["document_id"] for row in after_delete] == [doc_view["id"]]
