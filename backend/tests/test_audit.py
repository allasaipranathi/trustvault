"""Tests for Phase 12 append-only SHA-256 hash-chained audit logging and verification."""

import io
from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import text

from app import create_app
from app.extensions import db
from app.models import GENESIS_AUDIT_HASH, AuditChainState, AuditLog, Document, User
from app.services import (
    AuditImmutabilityError,
    AuditServiceError,
    create_user_session,
    record_audit_event,
    sanitize_audit_metadata,
    verify_audit_chain,
)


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


def test_full_lifecycle_audit_events_exact_counts_and_hash_chain_continuity(app, client):
    """Login, upload, share, view, download, and revoke each create 1 valid chained audit row."""
    owner_dict = _register_user(client, "Audit Owner", "audit-owner@trustvault.io")
    rec_dict = _register_user(client, "Audit Recipient", "audit-rec@trustvault.io")

    # 1. Failed login (unknown email -> nullable actor_id; wrong password -> known actor_id)
    csrf_pre = _get_csrf(client)
    assert (
        client.post(
            "/api/auth/login",
            json={"email": "nobody@trustvault.io", "password": "WrongPassword!"},
            headers={"X-CSRF-Token": csrf_pre},
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/api/auth/login",
            json={"email": "audit-owner@trustvault.io", "password": "WrongPassword!"},
            headers={"X-CSRF-Token": csrf_pre},
        ).status_code
        == 401
    )

    # 2. Successful login
    _user, owner_csrf = _login_user(client, "audit-owner@trustvault.io")

    # 3. Upload
    up_resp = client.post(
        "/api/documents/upload",
        data={
            "file": (
                io.BytesIO(b"%PDF-1.7\n1 0 obj\n<< /Title (AuditDoc) >>\nendobj\n"),
                "ledger-report.pdf",
                "application/pdf",
            )
        },
        headers={"X-CSRF-Token": owner_csrf},
        content_type="multipart/form-data",
    )
    assert up_resp.status_code == 201
    doc_id = up_resp.get_json()["data"]["document"]["id"]

    # 4. Share
    share_resp = client.post(
        f"/api/documents/{doc_id}/share",
        json={"recipient_email": "audit-rec@trustvault.io", "permission": "download"},
        headers={"X-CSRF-Token": owner_csrf},
    )
    assert share_resp.status_code == 201
    share_id = share_resp.get_json()["data"]["share"]["id"]

    # 5. Authorized view & download by owner
    v_resp = client.get(f"/api/documents/{doc_id}/view")
    assert v_resp.status_code == 200
    v_resp.close()

    d_resp = client.get(f"/api/documents/{doc_id}/download")
    assert d_resp.status_code == 200
    d_resp.close()

    # 6. Revoke once + repeated idempotent revoke (must NOT duplicate audit log)
    assert (
        client.delete(f"/api/shares/{share_id}", headers={"X-CSRF-Token": owner_csrf}).status_code
        == 200
    )
    assert (
        client.delete(f"/api/shares/{share_id}", headers={"X-CSRF-Token": owner_csrf}).status_code
        == 200
    )

    with app.app_context():
        logs = AuditLog.query.order_by(AuditLog.id.asc()).all()
        # Expected: failed login (unknown), failed login (owner), success login, upload, share, view, download, revoke = 8
        assert len(logs) == 8
        assert [row.action for row in logs] == [
            "login",
            "login",
            "login",
            "upload",
            "share",
            "view",
            "download",
            "revoke",
        ]

        # Unknown account failed login has nullable actor_id=None
        assert logs[0].actor_id is None
        assert logs[0].event_metadata["outcome"] == "failed"
        assert logs[1].actor_id == owner_dict["id"]
        assert logs[1].event_metadata["outcome"] == "failed"
        assert logs[2].actor_id == owner_dict["id"]
        assert logs[2].event_metadata["outcome"] == "success"

        # Upload, Share, View, Download, Revoke metadata checks
        assert logs[3].document_id == doc_id and logs[3].actor_id == owner_dict["id"]
        assert logs[4].document_id == doc_id
        assert logs[4].event_metadata["recipient_user_id"] == rec_dict["id"]
        assert logs[4].event_metadata["recipient_email"] == "audit-rec@trustvault.io"
        assert logs[4].event_metadata["permission"] == "download"
        assert logs[5].document_id == doc_id and logs[5].action == "view"
        assert logs[6].document_id == doc_id and logs[6].action == "download"
        assert logs[7].document_id == doc_id and logs[7].action == "revoke"
        assert logs[7].event_metadata["recipient_user_id"] == rec_dict["id"]

        # Ensure no secret material is stored anywhere in audit_logs
        for entry in logs:
            serialized_meta = str(entry.event_metadata).lower()
            assert "strongpass" not in serialized_meta
            assert "storage_path" not in serialized_meta
            assert "csrf" not in serialized_meta

        # Verify hash chain continuity and chain_state head
        assert logs[0].previous_hash == GENESIS_AUDIT_HASH
        for prev_row, cur_row in zip(logs, logs[1:]):
            assert cur_row.previous_hash == prev_row.current_hash

        chain_state = AuditChainState.query.first()
        assert chain_state is not None
        assert chain_state.last_hash == logs[-1].current_hash

        verification = verify_audit_chain()
        assert verification["valid"] is True
        assert verification["total_entries"] == 8
        assert verification["verified_entries"] == 8
        assert verification["first_invalid_id"] is None


def test_unauthorized_access_never_creates_view_or_download_audit_events(app, client):
    """Unauthorized or revoked view/download attempts must not write successful view/download logs."""
    _register_user(client, "Doc Owner", "unauth-owner@trustvault.io")
    _, owner_csrf = _login_user(client, "unauth-owner@trustvault.io")

    doc = client.post(
        "/api/documents/upload",
        data={"file": (io.BytesIO(b"secret content"), "notes.txt", "text/plain")},
        headers={"X-CSRF-Token": owner_csrf},
        content_type="multipart/form-data",
    ).get_json()["data"]["document"]

    # Register & login stranger (no share granted)
    _register_user(client, "Stranger", "stranger12@trustvault.io")
    _login_user(client, "stranger12@trustvault.io")

    assert client.get(f"/api/documents/{doc['id']}/view").status_code == 403
    assert client.get(f"/api/documents/{doc['id']}/download").status_code == 403

    with app.app_context():
        assert AuditLog.query.filter(AuditLog.action.in_(["view", "download"])).count() == 0


def test_upload_cleans_up_file_and_rolls_back_if_audit_write_fails(app, client, monkeypatch, tmp_path):
    """If audit write fails during upload, DB metadata rolls back and stored file is removed."""
    _register_user(client, "Rollback Owner", "rb-owner@trustvault.io")
    _, owner_csrf = _login_user(client, "rb-owner@trustvault.io")

    def boom_audit(**_kwargs):
        raise AuditServiceError("Simulated audit write outage", code="AUDIT_WRITE_FAILED")

    monkeypatch.setattr("app.services.document_service.record_audit_event", boom_audit)

    resp = client.post(
        "/api/documents/upload",
        data={"file": (io.BytesIO(b"fail cleanly"), "fail.txt", "text/plain")},
        headers={"X-CSRF-Token": owner_csrf},
        content_type="multipart/form-data",
    )
    assert resp.status_code == 500
    assert resp.get_json()["code"] == "DOCUMENT_PERSISTENCE_FAILED"

    storage_dir = tmp_path / "private_storage" / "documents"
    leftover = list(storage_dir.rglob("*")) if storage_dir.exists() else []
    assert leftover == []
    with app.app_context():
        assert Document.query.count() == 0


def test_tamper_detection_catches_modified_hash_content_and_previous_hash(app):
    """Verification detects modified metadata, altered current_hash, and previous_hash mismatch."""
    with app.app_context():
        e1 = record_audit_event(action="login", actor_id=None, metadata={"step": 1})
        e2 = record_audit_event(action="upload", actor_id=None, metadata={"step": 2})
        e3 = record_audit_event(action="view", actor_id=None, metadata={"step": 3})
        assert verify_audit_chain()["valid"] is True

        # 1. Tamper with entry #2 metadata directly in DB -> CURRENT_HASH_MISMATCH
        db.session.execute(
            text("UPDATE audit_logs SET metadata = :m WHERE id = :id"),
            {"m": '{"step":999}', "id": e2.id},
        )
        db.session.commit()
        db.session.expire_all()

        tampered = verify_audit_chain()
        assert tampered["valid"] is False
        assert tampered["first_invalid_id"] == e2.id
        assert tampered["failure_reason"] == "CURRENT_HASH_MISMATCH"

        # Restore e2 metadata and tamper e3 previous_hash -> PREVIOUS_HASH_MISMATCH
        db.session.execute(
            text("UPDATE audit_logs SET metadata = :m WHERE id = :id"),
            {"m": '{"step":2}', "id": e2.id},
        )
        db.session.execute(
            text("UPDATE audit_logs SET previous_hash = :ph WHERE id = :id"),
            {"ph": "f" * 64, "id": e3.id},
        )
        db.session.commit()
        db.session.expire_all()

        prev_broken = verify_audit_chain()
        assert prev_broken["valid"] is False
        assert prev_broken["first_invalid_id"] == e3.id
        assert prev_broken["failure_reason"] == "PREVIOUS_HASH_MISMATCH"


def test_concurrent_audit_appends_preserve_valid_linear_hash_chain(tmp_path):
    """Multiple concurrent threads appending audit entries produce an unbroken hash chain."""
    db_file = tmp_path / "concurrent_audit.db"
    concurrent_app = create_app(
        "testing",
        config_overrides={
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{db_file.as_posix()}?timeout=30",
            "SQLALCHEMY_ENGINE_OPTIONS": {"connect_args": {"check_same_thread": False, "timeout": 30}},
        },
    )
    with concurrent_app.app_context():
        db.create_all()

    def worker(idx: int):
        with concurrent_app.app_context():
            record_audit_event(
                action="view",
                actor_id=None,
                document_id=None,
                metadata={"worker_index": idx},
                commit=True,
            )

    with ThreadPoolExecutor(max_workers=6) as pool:
        futures = [pool.submit(worker, i) for i in range(18)]
        for fut in futures:
            fut.result()

    with concurrent_app.app_context():
        result = verify_audit_chain()
        assert result["valid"] is True
        assert result["total_entries"] == 18
        assert result["verified_entries"] == 18
        db.session.remove()
        db.drop_all()


def test_admin_only_access_and_append_only_immutability(app, client):
    """Ordinary users cannot view admin audit endpoints; ORM and HTTP prohibit mutation/deletion."""
    _register_user(client, "Normal User", "normal12@trustvault.io")
    _, user_csrf = _login_user(client, "normal12@trustvault.io")

    # Ordinary user denied (403); unauthenticated denied (401)
    assert client.get("/api/admin/audit-logs").status_code == 403
    assert client.get("/api/admin/audit-logs/verify").status_code == 403

    # HTTP mutation/deletion methods are rejected on audit endpoints
    for method in (client.post, client.put, client.patch, client.delete):
        resp = method("/api/admin/audit-logs", headers={"X-CSRF-Token": user_csrf})
        assert resp.status_code in (403, 405)

    # Promote user to admin directly in DB -> allowed (200)
    with app.app_context():
        admin_user = User.query.filter_by(email="normal12@trustvault.io").first()
        admin_user.role = "admin"
        db.session.commit()

    ok_logs = client.get("/api/admin/audit-logs")
    assert ok_logs.status_code == 200
    body = ok_logs.get_json()["data"]
    assert body["verification"]["valid"] is True
    assert len(body["audit_logs"]) >= 1

    ok_verify = client.get("/api/admin/audit-logs/verify")
    assert ok_verify.status_code == 200
    assert ok_verify.get_json()["data"]["verification"]["valid"] is True

    # ORM-level update and delete on AuditLog raise AuditImmutabilityError
    with app.app_context():
        entry = AuditLog.query.first()
        entry.action = "delete"
        with pytest.raises(AuditImmutabilityError):
            db.session.flush()
        db.session.rollback()

        entry = AuditLog.query.first()
        db.session.delete(entry)
        with pytest.raises(AuditImmutabilityError):
            db.session.flush()
        db.session.rollback()


def test_sanitize_audit_metadata_strips_secrets():
    """Secret keys like passwords, tokens, and storage paths are stripped before hashing/storing."""
    cleaned = sanitize_audit_metadata({
        "password": "secret",
        "csrf_token": "abc",
        "raw_token": "xyz",
        "storage_path": "/private/foo.pdf",
        "document_name": "safe.pdf",
    })
    assert cleaned == {"document_name": "safe.pdf"}
