"""Security and integration tests for POST /api/documents/upload and GET /api/documents."""

import io
from pathlib import Path

from sqlalchemy.exc import SQLAlchemyError

from app.extensions import db
from app.models import Document, User
from app.services import create_user_session


def _create_authenticated_client(app, client, email="uploader@trustvault.io", role="user"):
    """Persist a user + session and attach its HttpOnly cookie to the Flask test client."""
    with app.app_context():
        user = User(name=email.split("@")[0].title(), email=email, role=role)
        user.set_password("StrongPass!123")
        db.session.add(user)
        db.session.flush()
        user_id = user.id
        raw_token, raw_csrf, _session = create_user_session(user)

    client.set_cookie("tv_session", raw_token)
    return user_id, raw_csrf


def test_authenticated_upload_stores_privately_with_uuid_and_lists_metadata(app, client):
    """Authenticated upload validates, stores with UUID outside public folders, and lists safely."""
    owner_id, csrf_token = _create_authenticated_client(app, client)
    pdf_bytes = b"%PDF-1.7\n1 0 obj\n<< /Type /Catalog >>\nendobj\n"

    resp = client.post(
        "/api/documents/upload",
        data={"file": (io.BytesIO(pdf_bytes), "Financial_Q4.pdf", "application/pdf")},
        headers={"X-CSRF-Token": csrf_token},
        content_type="multipart/form-data",
    )
    assert resp.status_code == 201
    payload = resp.get_json()
    assert payload["status"] == "success"
    doc_data = payload["data"]["document"]
    assert doc_data["original_name"] == "Financial_Q4.pdf"
    assert doc_data["mime_type"] == "application/pdf"
    assert doc_data["size_bytes"] == len(pdf_bytes)
    assert len(doc_data["checksum_sha256"]) == 64

    # Never expose internal storage path or public URLs to clients
    assert "storage_path" not in doc_data
    assert "url" not in doc_data
    assert "download_url" not in doc_data

    with app.app_context():
        stored_doc = db.session.get(Document, doc_data["id"])
        assert stored_doc is not None
        assert stored_doc.owner_id == owner_id
        assert stored_doc.storage_path != "Financial_Q4.pdf"
        assert stored_doc.storage_path.endswith(".pdf")
        assert len(Path(stored_doc.storage_path).stem) == 32

        storage_root = Path(app.config["DOCUMENT_STORAGE_DIR"]).resolve()
        stored_file = (storage_root / stored_doc.storage_path).resolve()
        assert stored_file.is_relative_to(storage_root)
        assert stored_file.exists()
        assert stored_file.read_bytes() == pdf_bytes
        assert "frontend" not in str(storage_root).lower()
        assert "static" not in str(storage_root).lower()
        assert "public" not in str(storage_root).lower()

    # Document list reflects newly uploaded document without leaking storage_path
    list_resp = client.get("/api/documents")
    assert list_resp.status_code == 200
    docs = list_resp.get_json()["data"]["documents"]
    assert len(docs) == 1
    assert docs[0]["id"] == doc_data["id"]
    assert "storage_path" not in docs[0]


def test_unauthenticated_upload_rejected(client):
    """Unauthenticated upload attempts are rejected with 401 before saving anything."""
    csrf_resp = client.get("/api/auth/csrf")
    csrf_token = csrf_resp.get_json()["data"]["csrf_token"]

    resp = client.post(
        "/api/documents/upload",
        data={"file": (io.BytesIO(b"%PDF-1.7\n"), "test.pdf", "application/pdf")},
        headers={"X-CSRF-Token": csrf_token},
        content_type="multipart/form-data",
    )
    assert resp.status_code == 401
    assert resp.get_json()["code"] == "UNAUTHORIZED"


def test_upload_rejects_missing_and_invalid_csrf_token(app, client):
    """Missing or forged CSRF tokens are rejected with 403 CSRF_INVALID."""
    _owner_id, _csrf_token = _create_authenticated_client(app, client)

    missing_csrf = client.post(
        "/api/documents/upload",
        data={"file": (io.BytesIO(b"%PDF-1.7\n"), "test.pdf", "application/pdf")},
        content_type="multipart/form-data",
    )
    assert missing_csrf.status_code == 403
    assert missing_csrf.get_json()["code"] == "CSRF_INVALID"

    invalid_csrf = client.post(
        "/api/documents/upload",
        data={"file": (io.BytesIO(b"%PDF-1.7\n"), "test.pdf", "application/pdf")},
        headers={"X-CSRF-Token": "forged-csrf-token"},
        content_type="multipart/form-data",
    )
    assert invalid_csrf.status_code == 403
    assert invalid_csrf.get_json()["code"] == "CSRF_INVALID"


def test_upload_rejects_invalid_extension_and_invalid_content(app, client):
    """Dangerous extensions and spoofed MIME/magic-byte payloads are rejected."""
    _owner_id, csrf_token = _create_authenticated_client(app, client)

    bad_ext = client.post(
        "/api/documents/upload",
        data={"file": (io.BytesIO(b"MZexecutable"), "payload.exe", "application/octet-stream")},
        headers={"X-CSRF-Token": csrf_token},
        content_type="multipart/form-data",
    )
    assert bad_ext.status_code == 400
    assert bad_ext.get_json()["code"] == "INVALID_FILE_TYPE"

    spoofed_pdf = client.post(
        "/api/documents/upload",
        data={"file": (io.BytesIO(b"MZ\x90\x00not-a-pdf"), "disguised.pdf", "application/pdf")},
        headers={"X-CSRF-Token": csrf_token},
        content_type="multipart/form-data",
    )
    assert spoofed_pdf.status_code == 400
    assert spoofed_pdf.get_json()["code"] == "MIME_SIGNATURE_MISMATCH"

    with app.app_context():
        assert Document.query.count() == 0


def test_upload_rejects_oversized_file(app, client):
    """Files exceeding the 10 MiB limit (or configured limit) fail with 413."""
    _owner_id, csrf_token = _create_authenticated_client(app, client)
    oversized_bytes = b"%PDF-" + (b"0" * (10 * 1024 * 1024 + 64))

    resp = client.post(
        "/api/documents/upload",
        data={"file": (io.BytesIO(oversized_bytes), "huge.pdf", "application/pdf")},
        headers={"X-CSRF-Token": csrf_token},
        content_type="multipart/form-data",
    )
    assert resp.status_code == 413
    assert resp.get_json()["code"] == "FILE_TOO_LARGE"


def test_upload_rejects_path_traversal_filename(app, client):
    """Filenames containing directory traversal sequences are rejected and never written."""
    _owner_id, csrf_token = _create_authenticated_client(app, client)

    resp = client.post(
        "/api/documents/upload",
        data={"file": (io.BytesIO(b"%PDF-1.7\n"), "../../etc/passwd.pdf", "application/pdf")},
        headers={"X-CSRF-Token": csrf_token},
        content_type="multipart/form-data",
    )
    assert resp.status_code == 400
    assert resp.get_json()["code"] == "PATH_TRAVERSAL_REJECTED"

    storage_root = Path(app.config["DOCUMENT_STORAGE_DIR"])
    assert not storage_root.exists() or list(storage_root.iterdir()) == []


def test_upload_ignores_client_supplied_owner_id(app, client):
    """Client-supplied owner_id form fields or headers cannot assign ownership to another user."""
    actual_owner_id, csrf_token = _create_authenticated_client(
        app, client, email="real-owner@trustvault.io"
    )
    with app.app_context():
        other_user = User(name="Other User", email="other@trustvault.io", role="user")
        other_user.set_password("StrongPass!123")
        db.session.add(other_user)
        db.session.commit()
        other_user_id = other_user.id

    resp = client.post(
        "/api/documents/upload",
        data={
            "owner_id": str(other_user_id),
            "user_id": str(other_user_id),
            "file": (io.BytesIO(b"hello trustvault"), "notes.txt", "text/plain"),
        },
        headers={
            "X-CSRF-Token": csrf_token,
            "X-User-Id": str(other_user_id),
        },
        content_type="multipart/form-data",
    )
    assert resp.status_code == 201
    doc_id = resp.get_json()["data"]["document"]["id"]

    with app.app_context():
        stored = db.session.get(Document, doc_id)
        assert stored is not None
        assert stored.owner_id == actual_owner_id
        assert stored.owner_id != other_user_id


def test_upload_cleans_up_stored_file_on_database_failure(app, client, monkeypatch):
    """If database persistence fails after writing to disk, the stored file is deleted."""
    _owner_id, csrf_token = _create_authenticated_client(app, client)

    original_commit = db.session.commit

    def fail_on_document_commit():
        pending = list(db.session.new) + list(db.session.identity_map.values())
        if any(isinstance(obj, Document) for obj in pending):
            raise SQLAlchemyError("Simulated database failure")
        return original_commit()

    monkeypatch.setattr(db.session, "commit", fail_on_document_commit)

    resp = client.post(
        "/api/documents/upload",
        data={"file": (io.BytesIO(b"%PDF-1.7\nbody"), "rollback.pdf", "application/pdf")},
        headers={"X-CSRF-Token": csrf_token},
        content_type="multipart/form-data",
    )
    assert resp.status_code == 500
    assert resp.get_json()["code"] == "DOCUMENT_PERSISTENCE_FAILED"

    storage_root = Path(app.config["DOCUMENT_STORAGE_DIR"])
    leftover_files = list(storage_root.rglob("*")) if storage_root.exists() else []
    assert leftover_files == []

    with app.app_context():
        assert Document.query.count() == 0
