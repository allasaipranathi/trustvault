"""Integration and security tests for Phase 11 immediate share revocation."""

import io

from app.extensions import db
from app.models import Share, User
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


def _upload_and_share(app, client, owner_email: str, recipient_email: str, permission: str = "download"):
    _owner_id, owner_csrf = _create_user_and_login(app, client, owner_email)
    doc_resp = client.post(
        "/api/documents/upload",
        data={
            "file": (
                io.BytesIO(b"%PDF-1.7\n1 0 obj\n<< /Title (RevokeTest) >>\nendobj\n"),
                "confidential-plan.pdf",
                "application/pdf",
            )
        },
        headers={"X-CSRF-Token": owner_csrf},
        content_type="multipart/form-data",
    )
    assert doc_resp.status_code == 201
    doc = doc_resp.get_json()["data"]["document"]

    _create_user_and_login(app, client, recipient_email)
    _, owner_csrf = _switch_login(app, client, owner_email)

    share_resp = client.post(
        f"/api/documents/{doc['id']}/share",
        json={"recipient_email": recipient_email, "permission": permission},
        headers={"X-CSRF-Token": owner_csrf},
    )
    assert share_resp.status_code == 201
    share = share_resp.get_json()["data"]["share"]
    return doc, share, owner_csrf


def test_owner_can_revoke_share_preserves_history_and_blocks_recipient_immediately(app, client):
    """Owner revokes active share -> DB retains revoked_at, active lists drop it, view/download return 403."""
    doc, share, owner_csrf = _upload_and_share(
        app, client, "owner11@trustvault.io", "recipient11@trustvault.io", permission="download"
    )
    doc_id = doc["id"]
    share_id = share["id"]

    # Confirm recipient can view and download before revocation
    _switch_login(app, client, "recipient11@trustvault.io")
    pre_view = client.get(f"/api/documents/{doc_id}/view")
    assert pre_view.status_code == 200
    pre_view.close()

    pre_dl = client.get(f"/api/documents/{doc_id}/download")
    assert pre_dl.status_code == 200
    pre_dl.close()

    # Owner revokes share
    _, owner_csrf = _switch_login(app, client, "owner11@trustvault.io")
    revoke_resp = client.delete(
        f"/api/shares/{share_id}",
        headers={"X-CSRF-Token": owner_csrf},
    )
    assert revoke_resp.status_code == 200
    rev_payload = revoke_resp.get_json()
    assert rev_payload["status"] == "success"
    assert rev_payload["data"]["already_revoked"] is False
    assert rev_payload["data"]["share"]["status"] == "revoked"
    assert rev_payload["data"]["share"]["revoked_at"] is not None

    # Historical row still exists in shares table with revoked_at populated
    with app.app_context():
        persisted = db.session.get(Share, share_id)
        assert persisted is not None
        assert persisted.revoked_at is not None

    # Active share listings exclude the revoked share, while status=all/revoked expose history
    assert client.get("/api/shares/shared-by-me").get_json()["data"]["shares"] == []
    assert client.get(f"/api/documents/{doc_id}/shares").get_json()["data"]["shares"] == []
    all_history = client.get("/api/shares/shared-by-me?status=all").get_json()["data"]["shares"]
    assert len(all_history) == 1
    assert all_history[0]["status"] == "revoked"
    revoked_only = client.get("/api/shares/shared-by-me?status=revoked").get_json()["data"]["shares"]
    assert len(revoked_only) == 1

    # Owner's own document access remains intact
    owner_view = client.get(f"/api/documents/{doc_id}/view")
    assert owner_view.status_code == 200
    owner_view.close()
    owner_dl = client.get(f"/api/documents/{doc_id}/download")
    assert owner_dl.status_code == 200
    owner_dl.close()

    # Recipient sees REVOKED status in Shared With Me and loses /view and /download access (even with old doc_id)
    _switch_login(app, client, "recipient11@trustvault.io")
    rec_list = client.get("/api/shares/shared-with-me").get_json()["data"]["shares"]
    assert len(rec_list) == 1
    assert rec_list[0]["status"] == "revoked"
    assert rec_list[0]["revoked_at"] is not None
    assert client.get("/api/shares/shared-with-me?status=active").get_json()["data"]["shares"] == []
    assert client.get(f"/api/documents/{doc_id}/view").status_code == 403
    assert client.get(f"/api/documents/{doc_id}/download").status_code == 403


def test_recipient_and_unrelated_users_cannot_revoke_share(app, client):
    """Recipients and unrelated ordinary users cannot revoke an active share (G4: owner or admin only)."""
    doc, share, _owner_csrf = _upload_and_share(
        app, client, "owner-sec@trustvault.io", "rec-sec@trustvault.io", permission="view"
    )
    share_id = share["id"]

    # Recipient cannot revoke their own access
    _, rec_csrf = _switch_login(app, client, "rec-sec@trustvault.io")
    rec_attempt = client.delete(
        f"/api/shares/{share_id}",
        headers={"X-CSRF-Token": rec_csrf},
    )
    assert rec_attempt.status_code == 403
    assert rec_attempt.get_json()["code"] == "FORBIDDEN"

    # Unrelated standard user cannot revoke
    _other_id, other_csrf = _create_user_and_login(app, client, "stranger11@trustvault.io", role="user")
    other_attempt = client.delete(
        f"/api/shares/{share_id}",
        headers={"X-CSRF-Token": other_csrf},
    )
    assert other_attempt.status_code == 403

    # Share remains active and recipient still has view access
    with app.app_context():
        persisted = db.session.get(Share, share_id)
        assert persisted is not None and persisted.revoked_at is None

    _switch_login(app, client, "rec-sec@trustvault.io")
    still_ok = client.get(f"/api/documents/{doc['id']}/view")
    assert still_ok.status_code == 200
    still_ok.close()


def test_repeated_revocation_is_idempotent_and_preserves_original_timestamp(app, client):
    """Revoking an already-revoked share returns 200 safely without altering revoked_at."""
    _doc, share, owner_csrf = _upload_and_share(
        app, client, "idem-owner@trustvault.io", "idem-rec@trustvault.io", permission="view"
    )
    share_id = share["id"]

    first = client.delete(
        f"/api/shares/{share_id}",
        headers={"X-CSRF-Token": owner_csrf},
    )
    assert first.status_code == 200
    assert first.get_json()["data"]["already_revoked"] is False
    first_revoked_at = first.get_json()["data"]["share"]["revoked_at"]

    second = client.delete(
        f"/api/shares/{share_id}",
        headers={"X-CSRF-Token": owner_csrf},
    )
    assert second.status_code == 200
    assert second.get_json()["data"]["already_revoked"] is True
    assert second.get_json()["data"]["share"]["revoked_at"] == first_revoked_at


def test_revoke_enforces_csrf_auth_and_safe_404(app, client):
    """Revoke endpoint enforces auth, CSRF protection, and returns 404 for unknown shares."""
    _doc, share, owner_csrf = _upload_and_share(
        app, client, "csrf11-owner@trustvault.io", "csrf11-rec@trustvault.io"
    )
    share_id = share["id"]

    # Missing CSRF -> 403
    assert client.delete(f"/api/shares/{share_id}").status_code == 403

    # Unknown share ID -> 404
    missing = client.delete(
        "/api/shares/999999",
        headers={"X-CSRF-Token": owner_csrf},
    )
    assert missing.status_code == 404
    assert missing.get_json()["code"] == "SHARE_NOT_FOUND"

    # Unauthenticated -> 401
    client.delete_cookie("tv_session")
    pre_csrf = client.get("/api/auth/csrf").get_json()["data"]["csrf_token"]
    assert (
        client.delete(
            f"/api/shares/{share_id}",
            headers={"X-CSRF-Token": pre_csrf},
        ).status_code
        == 401
    )


def test_revoking_one_recipient_preserves_other_active_recipients_and_owner_access(app, client):
    """When a document is shared with multiple recipients, revoking one keeps others active."""
    _owner_id, owner_csrf = _create_user_and_login(app, client, "multi-owner@trustvault.io")
    doc_resp = client.post(
        "/api/documents/upload",
        data={
            "file": (
                io.BytesIO(b"%PDF-1.7\n1 0 obj\n<< /Title (MultiShare) >>\nendobj\n"),
                "team-brief.pdf",
                "application/pdf",
            )
        },
        headers={"X-CSRF-Token": owner_csrf},
        content_type="multipart/form-data",
    )
    assert doc_resp.status_code == 201
    doc_id = doc_resp.get_json()["data"]["document"]["id"]

    _create_user_and_login(app, client, "alice-multi@trustvault.io")
    _create_user_and_login(app, client, "bob-multi@trustvault.io")
    _, owner_csrf = _switch_login(app, client, "multi-owner@trustvault.io")

    share_alice = client.post(
        f"/api/documents/{doc_id}/share",
        json={"recipient_email": "alice-multi@trustvault.io", "permission": "view"},
        headers={"X-CSRF-Token": owner_csrf},
    ).get_json()["data"]["share"]

    share_bob = client.post(
        f"/api/documents/{doc_id}/share",
        json={"recipient_email": "bob-multi@trustvault.io", "permission": "download"},
        headers={"X-CSRF-Token": owner_csrf},
    ).get_json()["data"]["share"]

    # Revoke only Alice's share_id
    rev_resp = client.delete(
        f"/api/shares/{share_alice['id']}",
        headers={"X-CSRF-Token": owner_csrf},
    )
    assert rev_resp.status_code == 200
    assert rev_resp.get_json()["data"]["share"]["id"] == share_alice["id"]

    # Document still lists Bob as active in /api/documents/<id>/shares
    active_doc_shares = client.get(f"/api/documents/{doc_id}/shares").get_json()["data"]["shares"]
    assert [item["id"] for item in active_doc_shares] == [share_bob["id"]]

    # Owner keeps view & download access
    owner_v = client.get(f"/api/documents/{doc_id}/view")
    assert owner_v.status_code == 200
    owner_v.close()

    # Alice immediately loses view access and sees REVOKED status in Shared With Me
    _switch_login(app, client, "alice-multi@trustvault.io")
    assert client.get(f"/api/documents/{doc_id}/view").status_code == 403
    alice_list = client.get("/api/shares/shared-with-me").get_json()["data"]["shares"]
    assert len(alice_list) == 1 and alice_list[0]["status"] == "revoked"
    assert client.get("/api/shares/shared-with-me?status=active").get_json()["data"]["shares"] == []

    # Bob retains both view and download access
    _switch_login(app, client, "bob-multi@trustvault.io")
    bob_v = client.get(f"/api/documents/{doc_id}/view")
    assert bob_v.status_code == 200
    bob_v.close()
    bob_d = client.get(f"/api/documents/{doc_id}/download")
    assert bob_d.status_code == 200
    bob_d.close()
    bob_list = client.get("/api/shares/shared-with-me").get_json()["data"]["shares"]
    assert [item["share_id"] for item in bob_list] == [share_bob["id"]]

    # History preserves both Alice (revoked) and Bob (active)
    with app.app_context():
        alice_row = db.session.get(Share, share_alice["id"])
        bob_row = db.session.get(Share, share_bob["id"])
        assert alice_row is not None and alice_row.revoked_at is not None
        assert bob_row is not None and bob_row.revoked_at is None

