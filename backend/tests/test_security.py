"""Comprehensive security tests for authentication, RBAC, CSRF, file validation, and headers."""

import io
import zipfile
from datetime import datetime, timedelta, timezone

import pytest

from app.extensions import db
from app.models import Document, Share, User, UserSession
from app.security import (
    FileValidationError,
    authorize_document_action,
    get_document_actor_role,
    validate_filename,
    validate_upload_file,
)
from app.services import create_user_session, hash_session_token


def _make_user(email: str, role: str = "user") -> User:
    user = User(name=email.split("@")[0].title(), email=email, role=role)
    user.set_password("StrongPass!123")
    db.session.add(user)
    db.session.flush()
    return user


def _make_doc(owner: User, suffix: str = "1", deleted_at=None) -> Document:
    doc = Document(
        owner_id=owner.id,
        original_name=f"doc-{suffix}.pdf",
        storage_path=f"vault/u{owner.id}/doc-{suffix}.enc",
        mime_type="application/pdf",
        size_bytes=512,
        checksum_sha256="a" * 64,
        deleted_at=deleted_at,
    )
    db.session.add(doc)
    db.session.flush()
    return doc


def _make_ooxml_bytes(root_folder: str) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", "<Types></Types>")
        zf.writestr(f"{root_folder}/document.xml", "<xml/>")
    return buf.getvalue()


def test_unauthenticated_and_spoofed_identity_requests_rejected(app, client):
    """Protected routes reject unauthenticated callers and ignore client-supplied user IDs."""
    with app.app_context():
        user = _make_user("victim@trustvault.io", role="admin")
        user_id = user.id
        db.session.commit()

    resp = client.get(
        f"/api/auth/me?user_id={user_id}",
        headers={
            "X-User-Id": str(user_id),
            "X-Forwarded-User": "victim@trustvault.io",
        },
    )
    assert resp.status_code == 401
    assert resp.get_json()["code"] == "UNAUTHORIZED"

    admin_resp = client.get(
        "/api/admin/overview",
        headers={"X-User-Id": str(user_id)},
    )
    assert admin_resp.status_code == 401


def test_expired_and_revoked_sessions_are_rejected(app, client):
    """Expired and revoked server-side sessions are both rejected with 401."""
    with app.app_context():
        user = _make_user("sessioncheck@trustvault.io")
        now = datetime.now(timezone.utc)

        expired_raw = "expired-opaque-session-token"
        db.session.add(
            UserSession(
                user_id=user.id,
                token_hash=hash_session_token(expired_raw),
                csrf_token_hash=hash_session_token("expired-csrf"),
                created_at=now - timedelta(hours=48),
                expires_at=now - timedelta(minutes=1),
                last_seen_at=now - timedelta(hours=2),
            )
        )

        revoked_raw = "revoked-opaque-session-token"
        db.session.add(
            UserSession(
                user_id=user.id,
                token_hash=hash_session_token(revoked_raw),
                csrf_token_hash=hash_session_token("revoked-csrf"),
                created_at=now,
                expires_at=now + timedelta(hours=24),
                last_seen_at=now,
                revoked_at=now,
            )
        )
        db.session.commit()

    client.set_cookie("tv_session", expired_raw)
    assert client.get("/api/auth/me").status_code == 401

    client.set_cookie("tv_session", revoked_raw)
    assert client.get("/api/auth/me").status_code == 401


def test_session_token_stored_hashed_only_and_cannot_forge_via_hash(app, client):
    """Raw tokens are never stored in DB and supplying the stored hash as a cookie fails."""
    with app.app_context():
        user = _make_user("hashtest@trustvault.io")
        raw_token, _raw_csrf, record = create_user_session(user)
        stored_hash = record.token_hash
        assert stored_hash != raw_token
        assert len(stored_hash) == 64

    # Presenting the DB token_hash instead of raw_token fails lookup (hash != raw)
    client.set_cookie("tv_session", stored_hash)
    assert client.get("/api/auth/me").status_code == 401

    # Presenting the real raw_token succeeds
    client.set_cookie("tv_session", raw_token)
    me_resp = client.get("/api/auth/me")
    assert me_resp.status_code == 200


def test_authorization_rbac_owner_recipient_admin_and_deny_by_default(app, client):
    """Deny-by-default authorization enforces owner, active recipient, and admin rules."""
    with app.app_context():
        owner = _make_user("owner@trustvault.io", role="user")
        viewer = _make_user("viewer@trustvault.io", role="user")
        downloader = _make_user("downloader@trustvault.io", role="user")
        stranger = _make_user("stranger@trustvault.io", role="user")
        admin = _make_user("admin@trustvault.io", role="admin")

        doc = _make_doc(owner, suffix="active")
        deleted_doc = _make_doc(owner, suffix="deleted", deleted_at=datetime.now(timezone.utc))

        db.session.add(
            Share(
                document_id=doc.id,
                owner_id=owner.id,
                shared_with_user_id=viewer.id,
                permission="view",
            )
        )
        db.session.add(
            Share(
                document_id=doc.id,
                owner_id=owner.id,
                shared_with_user_id=downloader.id,
                permission="download",
            )
        )
        # Revoked share for stranger must still deny access
        db.session.add(
            Share(
                document_id=doc.id,
                owner_id=owner.id,
                shared_with_user_id=stranger.id,
                permission="download",
                revoked_at=datetime.now(timezone.utc),
            )
        )
        db.session.commit()

        # Deny by default on None, unknown actions, and deleted documents
        assert authorize_document_action(None, doc, "view") is False
        assert authorize_document_action(owner, None, "view") is False
        assert authorize_document_action(owner, doc, "unknown_action") is False
        assert authorize_document_action(owner, deleted_doc, "view") is False

        # Owner permissions
        for action in ("view", "download", "share", "revoke", "delete"):
            assert authorize_document_action(owner, doc, action) is True
        assert get_document_actor_role(owner, doc) == "owner"

        # View-only recipient
        assert authorize_document_action(viewer, doc, "view") is True
        assert authorize_document_action(viewer, doc, "download") is False
        assert authorize_document_action(viewer, doc, "share") is False
        assert authorize_document_action(viewer, doc, "delete") is False
        assert get_document_actor_role(viewer, doc) == "recipient"

        # Download recipient
        assert authorize_document_action(downloader, doc, "view") is True
        assert authorize_document_action(downloader, doc, "download") is True
        assert authorize_document_action(downloader, doc, "share") is False
        assert authorize_document_action(downloader, doc, "revoke") is False

        # Revoked share denied
        assert authorize_document_action(stranger, doc, "view") is False
        assert get_document_actor_role(stranger, doc) is None

        # Admin denied by default on private doc unless explicitly allowed
        assert authorize_document_action(admin, doc, "view") is False
        assert authorize_document_action(admin, doc, "view", allow_admin=True) is True
        assert get_document_actor_role(admin, doc) == "admin"

        raw_viewer_token, _, _ = create_user_session(viewer)

    # HTTP RBAC check: non-admin denied 403 on /api/admin/overview
    client.set_cookie("tv_session", raw_viewer_token)
    forbidden_resp = client.get("/api/admin/overview")
    assert forbidden_resp.status_code == 403
    assert forbidden_resp.get_json()["code"] == "FORBIDDEN"


def test_csrf_tokens_bound_to_authenticated_sessions(app, client):
    """State-changing requests reject missing, bogus, or another session's CSRF token."""
    with app.app_context():
        user1 = _make_user("csrf1@trustvault.io")
        user2 = _make_user("csrf2@trustvault.io")
        tok1, csrf1, _ = create_user_session(user1)
        _tok2, csrf2, _ = create_user_session(user2)

    client.set_cookie("tv_session", tok1)

    # Missing CSRF token -> 403
    missing = client.put("/api/auth/profile", json={"full_name": "Updated"})
    assert missing.status_code == 403
    assert missing.get_json()["code"] == "CSRF_INVALID"

    # Cross-session CSRF token -> 403
    cross_session = client.put(
        "/api/auth/profile",
        json={"full_name": "Updated"},
        headers={"X-CSRF-Token": csrf2},
    )
    assert cross_session.status_code == 403
    assert cross_session.get_json()["code"] == "CSRF_INVALID"

    # Correct session-bound CSRF token -> 200
    valid = client.put(
        "/api/auth/profile",
        json={"full_name": "Updated Name"},
        headers={"X-CSRF-Token": csrf1},
    )
    assert valid.status_code == 200


def test_file_validation_rejects_invalid_types_oversized_and_spoofed_mimes():
    """File validator rejects dangerous extensions, spoofed MIME/magic bytes, empty, and oversized files."""
    # Valid PDF
    valid_pdf = validate_upload_file("Quarterly Report.pdf", b"%PDF-1.7\n...", "application/pdf")
    assert valid_pdf.extension == ".pdf"
    assert valid_pdf.detected_mime_type == "application/pdf"

    # Valid PNG
    valid_png = validate_upload_file("diagram.png", b"\x89PNG\r\n\x1a\n...", "image/png")
    assert valid_png.detected_mime_type == "image/png"

    # Valid DOCX
    docx_bytes = _make_ooxml_bytes("word")
    valid_docx = validate_upload_file(
        "contract.docx",
        docx_bytes,
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )
    assert valid_docx.extension == ".docx"

    # Disallowed extensions and double extensions
    for bad_name in ("malware.exe", "xss.svg", "page.html", "script.js", "report.pdf.exe", "avatar.php.png"):
        with pytest.raises(FileValidationError):
            validate_upload_file(bad_name, b"%PDF-1.7\n...", "application/pdf")

    # Spoofed MIME / mismatched magic bytes (PE executable claiming to be PDF)
    with pytest.raises(FileValidationError, match="signature|does not match"):
        validate_upload_file("fake.pdf", b"MZ\x90\x00executable-payload", "application/pdf")

    # Real PNG renamed to .pdf with application/pdf header -> rejected
    with pytest.raises(FileValidationError):
        validate_upload_file("disguised.pdf", b"\x89PNG\r\n\x1a\n...", "application/pdf")

    # Empty file rejected
    with pytest.raises(FileValidationError, match="Empty"):
        validate_upload_file("empty.txt", b"", "text/plain")

    # Oversized file rejected with 413
    with pytest.raises(FileValidationError) as exc_info:
        validate_upload_file("huge.pdf", b"%PDF-" + (b"x" * 2048), "application/pdf", max_size_bytes=1024)
    assert exc_info.value.status_code == 413


def test_file_validation_rejects_path_traversal_and_suspicious_filenames():
    """Path traversal sequences, directory separators, NUL bytes, and reserved names are rejected."""
    suspicious_names = [
        "../secret.pdf",
        "..\\secret.pdf",
        "../../etc/passwd.txt",
        "/etc/passwd.txt",
        "folder/report.pdf",
        "folder\\report.pdf",
        "C:report.pdf",
        ".hidden.pdf",
        "trailingdot.pdf.",
        "CON.pdf",
        "evil\x00.pdf",
    ]
    for bad_name in suspicious_names:
        with pytest.raises(FileValidationError):
            validate_filename(bad_name)


def test_security_headers_and_csp_applied_to_responses(client):
    """Security headers and React-compatible CSP are set on API responses."""
    resp = client.get("/api/health")
    assert resp.status_code == 200
    assert resp.headers.get("X-Content-Type-Options") == "nosniff"
    assert resp.headers.get("X-Frame-Options") == "DENY"
    assert resp.headers.get("Referrer-Policy") == "strict-origin-when-cross-origin"
    assert resp.headers.get("Cross-Origin-Resource-Policy") == "same-site"
    assert "no-store" in (resp.headers.get("Cache-Control") or "")

    csp = resp.headers.get("Content-Security-Policy") or ""
    assert "default-src 'self'" in csp
    assert "frame-ancestors 'none'" in csp
    assert "object-src 'none'" in csp
    assert "https://fonts.googleapis.com" in csp
    assert "https://fonts.gstatic.com" in csp
    assert "http://localhost:5173" in csp
