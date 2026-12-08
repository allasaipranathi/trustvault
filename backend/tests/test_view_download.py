"""Security and integration tests for GET /api/documents/<id>/view and /download."""

import io
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from app.extensions import db
from app.models import Document, User
from app.services import create_user_session


def _auth_client(app, client, email: str, role: str = "user"):
    with app.app_context():
        user = User(name=email.split("@")[0].title(), email=email, role=role)
        user.set_password("StrongPass!123")
        db.session.add(user)
        db.session.flush()
        user_id = user.id
        raw_token, raw_csrf, _ = create_user_session(user)

    client.set_cookie("tv_session", raw_token)
    return user_id, raw_csrf


def _upload_doc(client, csrf_token: str, filename: str, data: bytes, mime: str) -> dict:
    resp = client.post(
        "/api/documents/upload",
        data={"file": (io.BytesIO(data), filename, mime)},
        headers={"X-CSRF-Token": csrf_token},
        content_type="multipart/form-data",
    )
    assert resp.status_code == 201
    return resp.get_json()["data"]["document"]


def _make_docx_bytes() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", "<Types></Types>")
        zf.writestr("word/document.xml", "<xml/>")
    return buf.getvalue()


def test_owner_can_view_and_download_uploaded_document(app, client):
    """Owner streams uploaded PDF inline on /view and as attachment on /download."""
    _owner_id, csrf = _auth_client(app, client, "owner-view@trustvault.io")
    pdf_bytes = b"%PDF-1.7\n1 0 obj\n<< /Title (Secret) >>\nendobj\n"
    doc = _upload_doc(client, csrf, "Quarterly Report.pdf", pdf_bytes, "application/pdf")
    doc_id = doc["id"]

    assert "storage_path" not in doc
    assert "url" not in doc

    view_resp = client.get(f"/api/documents/{doc_id}/view")
    assert view_resp.status_code == 200
    assert view_resp.data == pdf_bytes
    assert view_resp.headers.get("Content-Type", "").startswith("application/pdf")
    assert view_resp.headers.get("Content-Disposition", "").startswith("inline;")
    assert view_resp.headers.get("X-Content-Type-Options") == "nosniff"
    assert "no-store" in view_resp.headers.get("Cache-Control", "")
    assert "storage_path" not in view_resp.headers
    view_resp.close()

    dl_resp = client.get(f"/api/documents/{doc_id}/download")
    assert dl_resp.status_code == 200
    assert dl_resp.data == pdf_bytes
    assert dl_resp.headers.get("Content-Type", "").startswith("application/pdf")
    disp = dl_resp.headers.get("Content-Disposition", "")
    assert disp.startswith("attachment;")
    assert 'filename="Quarterly Report.pdf"' in disp
    assert dl_resp.headers.get("X-Content-Type-Options") == "nosniff"
    assert "no-store" in dl_resp.headers.get("Cache-Control", "")
    dl_resp.close()


def test_view_uses_attachment_fallback_for_non_inline_formats(app, client):
    """DOCX files are not marked Content-Disposition: inline even on /view."""
    _owner_id, csrf = _auth_client(app, client, "docx-owner@trustvault.io")
    docx_bytes = _make_docx_bytes()
    doc = _upload_doc(
        client,
        csrf,
        "contract.docx",
        docx_bytes,
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )

    view_resp = client.get(f"/api/documents/{doc['id']}/view")
    assert view_resp.status_code == 200
    assert view_resp.data == docx_bytes
    assert view_resp.headers.get("Content-Disposition", "").startswith("attachment;")
    assert view_resp.headers.get("X-Content-Type-Options") == "nosniff"
    view_resp.close()


def test_unauthenticated_user_cannot_view_or_download(app, client):
    """Unauthenticated callers receive 401 on both /view and /download."""
    _owner_id, csrf = _auth_client(app, client, "unauth-check@trustvault.io")
    doc = _upload_doc(client, csrf, "note.txt", b"private text", "text/plain")

    client.delete_cookie("tv_session")
    assert client.get(f"/api/documents/{doc['id']}/view").status_code == 401
    assert client.get(f"/api/documents/{doc['id']}/download").status_code == 401


def test_another_user_cannot_access_unshared_document_idor_blocked(app, client):
    """IDOR blocked: another authenticated user gets 403 on unshared documents."""
    _owner_id, csrf = _auth_client(app, client, "real-owner@trustvault.io")
    doc = _upload_doc(client, csrf, "secret.txt", b"confidential", "text/plain")

    _other_id, _ = _auth_client(app, client, "intruder@trustvault.io", role="user")

    view_resp = client.get(f"/api/documents/{doc['id']}/view")
    assert view_resp.status_code == 403
    assert view_resp.get_json()["code"] == "FORBIDDEN"

    dl_resp = client.get(f"/api/documents/{doc['id']}/download")
    assert dl_resp.status_code == 403
    assert dl_resp.get_json()["code"] == "FORBIDDEN"


def test_explicitly_authorized_admin_can_view_and_download(app, client):
    """Authenticated admin user can inspect documents safely without exposing storage_path."""
    _owner_id, csrf = _auth_client(app, client, "doc-owner@trustvault.io")
    doc = _upload_doc(client, csrf, "audit-item.txt", b"audit body", "text/plain")

    _admin_id, _ = _auth_client(app, client, "secadmin@trustvault.io", role="admin")
    view_resp = client.get(f"/api/documents/{doc['id']}/view")
    assert view_resp.status_code == 200
    assert view_resp.data == b"audit body"
    view_resp.close()

    dl_resp = client.get(f"/api/documents/{doc['id']}/download")
    assert dl_resp.status_code == 200
    assert dl_resp.data == b"audit body"
    dl_resp.close()


def test_unknown_and_deleted_document_ids_return_safe_404(app, client):
    """Missing, non-existent, and soft-deleted documents return safe JSON 404 errors."""
    _owner_id, csrf = _auth_client(app, client, "missing-doc@trustvault.io")
    doc = _upload_doc(client, csrf, "deleted.txt", b"gone", "text/plain")

    with app.app_context():
        stored = db.session.get(Document, doc["id"])
        stored.deleted_at = datetime.now(timezone.utc)
        db.session.commit()

    for bad_url in (
        "/api/documents/999999/view",
        "/api/documents/999999/download",
        f"/api/documents/{doc['id']}/view",
        f"/api/documents/{doc['id']}/download",
    ):
        resp = client.get(bad_url)
        assert resp.status_code == 404
        body = resp.get_json()
        assert body["code"] == "DOCUMENT_NOT_FOUND"
        assert "storage" not in resp.get_data(as_text=True).lower()


def test_path_traversal_and_symlink_escapes_are_rejected(app, client, tmp_path, monkeypatch):
    """Storage path traversal and symlink escapes outside DOCUMENT_STORAGE_DIR are denied."""
    owner_id, _csrf = _auth_client(app, client, "escape-test@trustvault.io")

    # 1. URL traversal cannot bypass integer routing
    assert client.get("/api/documents/../../etc/passwd/view").status_code == 404

    # 2. Tampered storage_path attempting directory traversal is rejected with 403
    outside_secret = tmp_path / "outside_secret.txt"
    outside_secret.write_text("TOP SECRET OUTSIDE FILE", encoding="utf-8")

    with app.app_context():
        traversal_doc = Document(
            owner_id=owner_id,
            original_name="leak.txt",
            storage_path="../outside_secret.txt",
            mime_type="text/plain",
            size_bytes=23,
            checksum_sha256="b" * 64,
        )
        db.session.add(traversal_doc)
        db.session.flush()
        traversal_id = traversal_doc.id

        symlink_doc = Document(
            owner_id=owner_id,
            original_name="symlink.txt",
            storage_path="symlink_target.txt",
            mime_type="text/plain",
            size_bytes=23,
            checksum_sha256="c" * 64,
        )
        db.session.add(symlink_doc)
        db.session.commit()
        symlink_id = symlink_doc.id

    trav_resp = client.get(f"/api/documents/{traversal_id}/view")
    assert trav_resp.status_code == 403
    assert trav_resp.get_json()["code"] == "INVALID_STORAGE_PATH"
    assert "TOP SECRET" not in trav_resp.get_data(as_text=True)

    # 3. Symlink escape detection (OS symlink when allowed, plus deterministic Path.is_symlink guard)
    storage_root = Path(app.config["DOCUMENT_STORAGE_DIR"])
    storage_root.mkdir(parents=True, exist_ok=True)
    symlink_path = storage_root / "symlink_target.txt"

    symlink_created = False
    try:
        symlink_path.symlink_to(outside_secret)
        symlink_created = True
    except OSError:
        symlink_path.write_text("placeholder", encoding="utf-8")

    if not symlink_created:
        orig_is_symlink = Path.is_symlink

        def fake_is_symlink(self):
            if self.name == "symlink_target.txt":
                return True
            return orig_is_symlink(self)

        monkeypatch.setattr(Path, "is_symlink", fake_is_symlink)

    sym_resp = client.get(f"/api/documents/{symlink_id}/download")
    assert sym_resp.status_code == 403
    assert sym_resp.get_json()["code"] == "INVALID_STORAGE_PATH"
    assert "TOP SECRET" not in sym_resp.get_data(as_text=True)
