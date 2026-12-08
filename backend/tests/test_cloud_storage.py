"""Tests for TiDB TLS configuration and private S3/Backblaze B2 object storage."""

import io
import ssl

import pytest
from botocore.exceptions import ClientError

from app import create_app
from app.config import ProductionConfig, build_mysql_engine_options
from app.extensions import db
from app.models import AuditLog, Document, User


class _FakeStreamingBody:
    """Minimal in-memory stand-in for botocore StreamingBody."""

    def __init__(self, data: bytes):
        self._stream = io.BytesIO(data)
        self.closed = False

    def read(self, amt: int | None = None) -> bytes:
        return self._stream.read(amt)

    def close(self) -> None:
        self.closed = True


class _FakeS3Client:
    """In-memory mock S3 client verifying private object operations without network calls."""

    def __init__(self):
        self.objects: dict[str, dict] = {}
        self.calls: list[tuple[str, dict]] = []

    def put_object(self, **kwargs):
        self.calls.append(("put_object", kwargs))
        bucket = kwargs["Bucket"]
        key = kwargs["Key"]
        self.objects[f"{bucket}/{key}"] = {
            "body": kwargs["Body"],
            "content_type": kwargs.get("ContentType"),
            "acl": kwargs.get("ACL"),
        }
        return {"ETag": '"mock-etag"'}

    def get_object(self, **kwargs):
        self.calls.append(("get_object", kwargs))
        bucket = kwargs["Bucket"]
        key = kwargs["Key"]
        stored = self.objects.get(f"{bucket}/{key}")
        if stored is None:
            raise ClientError(
                {"Error": {"Code": "NoSuchKey", "Message": "The specified key does not exist."}},
                "GetObject",
            )
        payload = stored["body"]
        return {
            "Body": _FakeStreamingBody(payload),
            "ContentLength": len(payload),
            "ContentType": stored.get("content_type") or "application/octet-stream",
        }

    def delete_object(self, **kwargs):
        self.calls.append(("delete_object", kwargs))
        bucket = kwargs["Bucket"]
        key = kwargs["Key"]
        self.objects.pop(f"{bucket}/{key}", None)
        return {}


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


def _s3_test_app(tmp_path, monkeypatch):
    fake_s3 = _FakeS3Client()
    app = create_app(
        "testing",
        config_overrides={
            "STORAGE_BACKEND": "s3",
            "S3_ENDPOINT_URL": "https://s3.us-west-004.backblazeb2.com",
            "S3_REGION": "us-west-004",
            "S3_BUCKET_NAME": "trustvault-private-test",
            "S3_ACCESS_KEY_ID": "test-key-id",
            "S3_SECRET_ACCESS_KEY": "test-secret-key",
            "S3_KEY_PREFIX": "vault-prod",
            "DOCUMENT_STORAGE_DIR": str(tmp_path / "unused_docs"),
            "PROFILE_PHOTO_STORAGE_DIR": str(tmp_path / "unused_photos"),
        },
    )
    with app.app_context():
        db.create_all()

    monkeypatch.setattr(
        "app.services.storage_service.get_s3_client_and_bucket",
        lambda: (fake_s3, "trustvault-private-test"),
    )
    return app, fake_s3


def test_tidb_tls_engine_options_and_production_s3_validation(monkeypatch):
    """TiDB hosts/ports enable TLS SSLContext; ProductionConfig enforces S3 env vars when enabled."""
    monkeypatch.setenv("DB_HOST", "gateway01.us-east-1.prod.aws.tidbcloud.com")
    monkeypatch.setenv("DB_PORT", "4000")
    monkeypatch.delenv("DB_SSL_CA", raising=False)
    monkeypatch.delenv("DB_SSL_MODE", raising=False)

    opts = build_mysql_engine_options()
    ssl_ctx = opts.get("connect_args", {}).get("ssl")
    assert isinstance(ssl_ctx, ssl.SSLContext)
    assert ssl_ctx.check_hostname is True
    assert ssl_ctx.verify_mode == ssl.CERT_REQUIRED

    monkeypatch.setenv("DB_SSL_MODE", "DISABLED")
    assert "connect_args" not in build_mysql_engine_options()

    monkeypatch.setenv("SECRET_KEY", "test-prod-secret")
    monkeypatch.setenv("DB_HOST", "db.example.com")
    monkeypatch.setenv("DB_NAME", "trustvault_db")
    monkeypatch.setenv("DB_USER", "tv_user")
    monkeypatch.setenv("DB_PASSWORD", "strong-pw")
    monkeypatch.setenv("STORAGE_BACKEND", "s3")
    for key in ("S3_ENDPOINT_URL", "S3_BUCKET_NAME", "S3_ACCESS_KEY_ID", "S3_SECRET_ACCESS_KEY"):
        monkeypatch.delenv(key, raising=False)

    with pytest.raises(RuntimeError, match="S3_BUCKET_NAME"):
        ProductionConfig.validate()

    monkeypatch.setenv("S3_ENDPOINT_URL", "https://s3.us-west-004.backblazeb2.com")
    monkeypatch.setenv("S3_BUCKET_NAME", "trustvault-private")
    monkeypatch.setenv("S3_ACCESS_KEY_ID", "key-id")
    monkeypatch.setenv("S3_SECRET_ACCESS_KEY", "secret-key")
    ProductionConfig.validate()


def test_s3_private_upload_transfer_g1_g5_and_rollback(tmp_path, monkeypatch):
    """S3 storage keeps objects private, enforces G1-G3/G5 before streaming, and rolls back on failure."""
    app, fake_s3 = _s3_test_app(tmp_path, monkeypatch)
    owner_client = app.test_client()
    rec_client = app.test_client()
    stranger_client = app.test_client()

    _oid, owner_csrf = _register_and_login(owner_client, "S3 Owner", "s3-owner@trustvault.io")
    _rid, _rec_csrf = _register_and_login(rec_client, "S3 Viewer", "s3-viewer@trustvault.io")
    _sid, _str_csrf = _register_and_login(stranger_client, "S3 Stranger", "s3-stranger@trustvault.io")

    pdf_bytes = b"%PDF-1.7\n1 0 obj\n<< /Title (PrivateB2Doc) >>\nendobj\n%%EOF"
    up_resp = owner_client.post(
        "/api/documents/upload",
        data={"file": (io.BytesIO(pdf_bytes), "b2-secret.pdf", "application/pdf")},
        headers={"X-CSRF-Token": owner_csrf},
        content_type="multipart/form-data",
    )
    assert up_resp.status_code == 201
    doc_data = up_resp.get_json()["data"]["document"]
    doc_id = doc_data["id"]
    assert "storage_path" not in doc_data
    assert "url" not in doc_data

    with app.app_context():
        db_doc = db.session.get(Document, doc_id)
        expected_key = f"vault-prod/documents/{db_doc.storage_path}"
        stored_entry = fake_s3.objects[f"trustvault-private-test/{expected_key}"]
        assert stored_entry["body"] == pdf_bytes
        assert stored_entry["acl"] is None

    # Share view-only with recipient
    share_resp = owner_client.post(
        f"/api/documents/{doc_id}/share",
        json={"recipient_email": "s3-viewer@trustvault.io", "permission": "view"},
        headers={"X-CSRF-Token": owner_csrf},
    )
    assert share_resp.status_code == 201
    share_id = share_resp.get_json()["data"]["share"]["id"]

    # G1 & G3: Stranger denied and view-only download denied BEFORE touching S3 get_object
    get_calls_before = sum(1 for name, _ in fake_s3.calls if name == "get_object")
    assert stranger_client.get(f"/api/documents/{doc_id}/view").status_code == 403
    assert rec_client.get(f"/api/documents/{doc_id}/download").status_code == 403
    assert sum(1 for name, _ in fake_s3.calls if name == "get_object") == get_calls_before

    # Authorized view streams private S3 bytes with strict headers
    view_resp = rec_client.get(f"/api/documents/{doc_id}/view")
    assert view_resp.status_code == 200
    assert view_resp.data == pdf_bytes
    assert view_resp.headers.get("X-Content-Type-Options") == "nosniff"
    assert "no-store" in view_resp.headers.get("Cache-Control", "")

    # G2: Revocation blocks subsequent S3 reads immediately without calling get_object
    assert owner_client.delete(f"/api/shares/{share_id}", headers={"X-CSRF-Token": owner_csrf}).status_code == 200
    get_calls_after_view = sum(1 for name, _ in fake_s3.calls if name == "get_object")
    assert rec_client.get(f"/api/documents/{doc_id}/view").status_code == 403
    assert sum(1 for name, _ in fake_s3.calls if name == "get_object") == get_calls_after_view

    # Missing S3 object returns safe 404 without writing a false view audit event
    with app.app_context():
        view_count_before = AuditLog.query.filter_by(action="view", document_id=doc_id).count()
        db_doc = db.session.get(Document, doc_id)
        fake_s3.objects.pop(f"trustvault-private-test/vault-prod/documents/{db_doc.storage_path}", None)

    assert owner_client.get(f"/api/documents/{doc_id}/view").status_code == 404
    with app.app_context():
        assert AuditLog.query.filter_by(action="view", document_id=doc_id).count() == view_count_before

    # Upload persistence rollback removes S3 object cleanly
    def fail_audit(**_kwargs):
        from app.services import AuditServiceError

        raise AuditServiceError("Simulated outage", code="AUDIT_WRITE_FAILED")

    monkeypatch.setattr("app.services.document_service.record_audit_event", fail_audit)
    s3_count_before = len(fake_s3.objects)
    fail_up = owner_client.post(
        "/api/documents/upload",
        data={"file": (io.BytesIO(pdf_bytes), "rollback.pdf", "application/pdf")},
        headers={"X-CSRF-Token": owner_csrf},
        content_type="multipart/form-data",
    )
    assert fail_up.status_code == 500
    assert len(fake_s3.objects) == s3_count_before


def test_s3_profile_photo_lifecycle(tmp_path, monkeypatch):
    """Profile photo upload, retrieval, replacement cleanup, and deletion work via S3 backend."""
    app, fake_s3 = _s3_test_app(tmp_path, monkeypatch)
    client = app.test_client()
    _uid, csrf = _register_and_login(client, "Avatar User", "s3-avatar@trustvault.io")

    png_bytes = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
    up1 = client.post(
        "/api/auth/profile/photo",
        data={"photo": (io.BytesIO(png_bytes), "avatar1.png")},
        content_type="multipart/form-data",
        headers={"X-CSRF-Token": csrf},
    )
    assert up1.status_code == 200
    assert len(fake_s3.objects) == 1

    fetched = client.get("/api/auth/profile/photo")
    assert fetched.status_code == 200
    assert fetched.data == png_bytes
    assert fetched.headers.get("X-Content-Type-Options") == "nosniff"
    assert "no-store" in fetched.headers.get("Cache-Control", "")

    # Replacing deletes old S3 object
    png_bytes_2 = b"\x89PNG\r\n\x1a\n" + b"\x01" * 64
    up2 = client.post(
        "/api/auth/profile/photo",
        data={"photo": (io.BytesIO(png_bytes_2), "avatar2.png")},
        content_type="multipart/form-data",
        headers={"X-CSRF-Token": csrf},
    )
    assert up2.status_code == 200
    assert len(fake_s3.objects) == 1

    # Deleting removes remaining S3 object
    rm = client.delete("/api/auth/profile/photo", headers={"X-CSRF-Token": csrf})
    assert rm.status_code == 200
    assert len(fake_s3.objects) == 0
    assert client.get("/api/auth/profile/photo").status_code == 404

    with app.app_context():
        user = User.query.filter_by(email="s3-avatar@trustvault.io").first()
        assert user.profile_photo_path is None
