"""Integration & security tests for persistent TrustVault notifications."""

import io

from app.extensions import db
from app.models import Notification, User
from app.services.notification_service import create_share_notification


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
    user_id = reg.get_json()["data"]["user"]["id"]

    login = client.post(
        "/api/auth/login",
        json={"email": email, "password": password},
        headers={"X-CSRF-Token": _csrf(client)},
    )
    assert login.status_code == 200
    return user_id, login.get_json()["data"]["csrf_token"]


def _login_existing(client, email: str, password: str = "StrongPass!123") -> str:
    login = client.post(
        "/api/auth/login",
        json={"email": email, "password": password},
        headers={"X-CSRF-Token": _csrf(client)},
    )
    assert login.status_code == 200
    return login.get_json()["data"]["csrf_token"]


def test_share_creates_recipient_notification_and_ignores_failed_shares(app, client):
    """Successful share creates one recipient notification; unauthorized/failed shares create none."""
    owner_client = app.test_client()
    recipient_client = app.test_client()
    intruder_client = app.test_client()

    _owner_id, owner_csrf = _register_and_login(owner_client, "Alice Owner", "alice@trustvault.io")
    recipient_id, _rec_csrf = _register_and_login(recipient_client, "Bob Recipient", "bob@trustvault.io")
    _int_id, int_csrf = _register_and_login(intruder_client, "Eve Intruder", "eve@trustvault.io")

    # Upload a real PDF
    up = owner_client.post(
        "/api/documents/upload",
        data={"file": (io.BytesIO(b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\n%%EOF"), "contract.pdf")},
        content_type="multipart/form-data",
        headers={"X-CSRF-Token": owner_csrf},
    )
    assert up.status_code == 201
    doc_id = up.get_json()["data"]["document"]["id"]

    # Unauthorized share attempt by intruder must NOT create any notification
    bad_share = intruder_client.post(
        f"/api/documents/{doc_id}/share",
        json={"recipient_email": "bob@trustvault.io", "permission": "view"},
        headers={"X-CSRF-Token": int_csrf},
    )
    assert bad_share.status_code == 403
    assert recipient_client.get("/api/notifications/unread-count").get_json()["data"]["unread_count"] == 0

    # Unknown recipient share attempt must NOT create any notification
    unknown_share = owner_client.post(
        f"/api/documents/{doc_id}/share",
        json={"recipient_email": "nobody@trustvault.io", "permission": "view"},
        headers={"X-CSRF-Token": owner_csrf},
    )
    assert unknown_share.status_code == 404

    # Successful share by owner creates exactly one notification for Bob
    ok_share = owner_client.post(
        f"/api/documents/{doc_id}/share",
        json={"recipient_email": "bob@trustvault.io", "permission": "download"},
        headers={"X-CSRF-Token": owner_csrf},
    )
    assert ok_share.status_code == 201
    share_id = ok_share.get_json()["data"]["share"]["id"]

    # Idempotent helper call must prevent duplicates for the same share
    with app.app_context():
        from app.models import Document, Share

        doc_obj = db.session.get(Document, doc_id)
        share_obj = db.session.get(Share, share_id)
        owner_obj = db.session.get(User, doc_obj.owner_id)
        rec_obj = db.session.get(User, recipient_id)
        dup_attempt = create_share_notification(
            share=share_obj,
            document=doc_obj,
            actor=owner_obj,
            recipient=rec_obj,
            commit=True,
        )
        assert dup_attempt is None
        assert Notification.query.filter_by(recipient_user_id=recipient_id).count() == 1

    unread_res = recipient_client.get("/api/notifications/unread-count")
    assert unread_res.status_code == 200
    assert unread_res.get_json()["data"]["unread_count"] == 1

    list_res = recipient_client.get("/api/notifications")
    assert list_res.status_code == 200
    items = list_res.get_json()["data"]["notifications"]
    assert len(items) == 1
    notif = items[0]
    assert notif["event_type"] == "share_granted"
    assert notif["sender_name"] == "Alice Owner"
    assert notif["document_name"] == "contract.pdf"
    assert notif["permission"] == "download"
    assert notif["is_revoked"] is False
    assert notif["is_read"] is False
    assert notif["target_url"] == f"/shared-with-me?documentId={doc_id}"


def test_notification_mark_read_csrf_and_cross_user_idor_protection(app, client):
    """Users can mark only their own notifications read; CSRF & cross-user IDOR blocked."""
    # Unauthenticated access rejected
    assert client.get("/api/notifications").status_code == 401
    assert client.get("/api/notifications/unread-count").status_code == 401

    owner_client = app.test_client()
    rec_client = app.test_client()
    other_client = app.test_client()

    _o, owner_csrf = _register_and_login(owner_client, "Owner One", "owner1@trustvault.io")
    _r, rec_csrf = _register_and_login(rec_client, "Recipient One", "rec1@trustvault.io")
    _x, other_csrf = _register_and_login(other_client, "Other User", "other@trustvault.io")

    up = owner_client.post(
        "/api/documents/upload",
        data={"file": (io.BytesIO(b"%PDF-1.4\n%%EOF"), "doc1.pdf")},
        content_type="multipart/form-data",
        headers={"X-CSRF-Token": owner_csrf},
    )
    doc_id = up.get_json()["data"]["document"]["id"]
    owner_client.post(
        f"/api/documents/{doc_id}/share",
        json={"recipient_email": "rec1@trustvault.io", "permission": "view"},
        headers={"X-CSRF-Token": owner_csrf},
    )

    notif_id = rec_client.get("/api/notifications").get_json()["data"]["notifications"][0]["id"]

    # Missing CSRF rejected
    assert rec_client.post(f"/api/notifications/{notif_id}/read").status_code == 403
    assert rec_client.post("/api/notifications/read-all").status_code == 403

    # Another user cannot read or mark Recipient's notification (safe 404, no leakage)
    assert other_client.get("/api/notifications").get_json()["data"]["notifications"] == []
    idor_mark = other_client.post(
        f"/api/notifications/{notif_id}/read",
        headers={"X-CSRF-Token": other_csrf},
    )
    assert idor_mark.status_code == 404

    # Recipient marks single notification as read
    mark_one = rec_client.post(
        f"/api/notifications/{notif_id}/read",
        headers={"X-CSRF-Token": rec_csrf},
    )
    assert mark_one.status_code == 200
    assert mark_one.get_json()["data"]["notification"]["is_read"] is True
    assert mark_one.get_json()["data"]["unread_count"] == 0

    # Mark all read is safe and idempotent
    mark_all = rec_client.post("/api/notifications/read-all", headers={"X-CSRF-Token": rec_csrf})
    assert mark_all.status_code == 200
    assert mark_all.get_json()["data"]["unread_count"] == 0


def test_revoked_share_redacts_notification_and_blocks_document_access(app, client):
    """After revocation, notification hides document_name/target_url and document APIs return 403."""
    owner_client = app.test_client()
    rec_client = app.test_client()

    _o, owner_csrf = _register_and_login(owner_client, "Owner Rev", "owner_rev@trustvault.io")
    _r, _rec_csrf = _register_and_login(rec_client, "Rec Rev", "rec_rev@trustvault.io")

    up = owner_client.post(
        "/api/documents/upload",
        data={"file": (io.BytesIO(b"%PDF-1.4\nSecret content\n%%EOF"), "secret_plan.pdf")},
        content_type="multipart/form-data",
        headers={"X-CSRF-Token": owner_csrf},
    )
    doc_id = up.get_json()["data"]["document"]["id"]
    share_res = owner_client.post(
        f"/api/documents/{doc_id}/share",
        json={"recipient_email": "rec_rev@trustvault.io", "permission": "view"},
        headers={"X-CSRF-Token": owner_csrf},
    )
    share_id = share_res.get_json()["data"]["share"]["id"]

    # Before revocation: authorized view works, download blocked (view-only)
    assert rec_client.get(f"/api/documents/{doc_id}/view").status_code == 200
    assert rec_client.get(f"/api/documents/{doc_id}/download").status_code == 403

    # Owner revokes share
    rev_res = owner_client.delete(
        f"/api/shares/{share_id}",
        headers={"X-CSRF-Token": owner_csrf},
    )
    assert rev_res.status_code == 200

    # Notification immediately reflects revocation and redacts private document name
    notif = rec_client.get("/api/notifications").get_json()["data"]["notifications"][0]
    assert notif["is_revoked"] is True
    assert notif["access_status"] == "revoked"
    assert notif["document_name"] is None
    assert notif["target_url"] is None
    assert "secret_plan.pdf" not in notif["message"]

    # Backend view/download remain strictly blocked even if recipient holds old doc_id
    assert rec_client.get(f"/api/documents/{doc_id}/view").status_code == 403
    assert rec_client.get(f"/api/documents/{doc_id}/download").status_code == 403


def test_admin_system_notifications_and_isolation_from_user_notifications(app):
    """Admins receive safe system notifications and cannot access other users' private notifications."""
    with app.app_context():
        admin = User(name="TrustVault Admin", email="admin@trustvault.local", role="admin")
        admin.set_password("AdminStrongPass!123")
        db.session.add(admin)
        db.session.commit()

    user_client = app.test_client()
    admin_client = app.test_client()

    # Registering standard user + uploading private doc triggers admin system notification only for user reg
    _uid, user_csrf = _register_and_login(user_client, "Normal User", "norm@trustvault.io")
    up = user_client.post(
        "/api/documents/upload",
        data={"file": (io.BytesIO(b"%PDF-1.4\n%%EOF"), "private_tax_return.pdf")},
        content_type="multipart/form-data",
        headers={"X-CSRF-Token": user_csrf},
    )
    assert up.status_code == 201

    # Invalid login triggers throttled security alert for admin
    bad_client = app.test_client()
    bad_login = bad_client.post(
        "/api/auth/login",
        json={"email": "norm@trustvault.io", "password": "WrongPassword!1"},
        headers={"X-CSRF-Token": _csrf(bad_client)},
    )
    assert bad_login.status_code == 401

    _login_existing(admin_client, "admin@trustvault.local", "AdminStrongPass!123")
    admin_notifs = admin_client.get("/api/notifications").get_json()["data"]["notifications"]
    event_types = {n["event_type"] for n in admin_notifs}
    assert "admin_user_registered" in event_types
    assert "admin_security_alert" in event_types

    # Private document filenames and user personal data are NOT exposed in admin notifications
    combined_text = " ".join(f"{n['title']} {n['message']}" for n in admin_notifs)
    assert "private_tax_return.pdf" not in combined_text
    assert "norm@trustvault.io" not in combined_text
