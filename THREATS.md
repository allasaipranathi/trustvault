# TRUSTVAULT — Threat Model & Security Architecture (`THREATS.md`)

This document captures the security threat model for **TRUSTVAULT**, including protected assets, trust boundaries, concrete attack scenarios, implemented controls, residual risks, and explicit mapping to security guarantees **G1–G5**.

---

## 1. Security Objectives (G1–G5)

- **G1**: Prevent unauthorized users from viewing, downloading, or discovering private documents or audit records (including via IDOR or direct static URLs).
- **G2**: Enforce immediate share revocation so revoked recipients instantly lose view and download access while active recipients remain unaffected.
- **G3**: Strictly enforce `view`-only vs. `download` share permissions on backend APIs, never relying solely on frontend UI states.
- **G4**: Restrict document sharing, share inspection, revocation, and soft deletion to verified document owners or administrators, while logging accurate actor identities.
- **G5**: Maintain an append-only, tamper-evident SHA-256 hash-chained audit ledger (`audit_logs` + `audit_chain_state`) with strict owner scoping for normal users and global audit access restricted to admins.

---

## 2. Protected Assets

| Asset | Location / Representation | Confidentiality / Integrity Impact |
| :--- | :--- | :--- |
| **Uploaded Document Binaries** | UUID-named files in `DOCUMENT_STORAGE_DIR` (outside `static/`) | High confidentiality & integrity |
| **Document & Share Metadata** | MySQL `documents` and `shares` tables (`deleted_at`, `revoked_at`, `permission`) | High integrity & privacy |
| **User Credentials & Profiles** | MySQL `users` table (`password_hash` via Werkzeug salted hash, optional PII, private avatar path) | High confidentiality & role integrity |
| **Sessions & CSRF Tokens** | MySQL `user_sessions` (SHA-256 `token_hash`, `csrf_token_hash`) + `HttpOnly` cookie `tv_session` | Critical authentication boundary |
| **Audit Ledger & Chain Head** | MySQL `audit_logs` & `audit_chain_state` (`previous_hash`, `current_hash`, `GENESIS_AUDIT_HASH`) | Critical non-repudiation & integrity |
| **User Notifications** | MySQL `notifications` table (share alerts & system notices) | Medium confidentiality (redacted after revocation) |

---

## 3. Trust Boundaries

1. **Client Browser -> Reverse Proxy / Vite Proxy (`TB-1`)**: All inputs (headers, query params, JSON payloads, multipart uploads, filenames, `owner_id`/`role` parameters) are untrusted. Authentication cookies (`tv_session`, `HttpOnly`, `SameSite=Lax`, `Secure` in production) and `X-CSRF-Token` headers cross this boundary.
2. **HTTP Routes -> Authorization & Domain Services (`TB-2`)**: Routes never trust client-supplied `user_id`, `owner_id`, `role`, or `storage_path`. Authenticated identity is resolved exclusively from the server-side `UserSession` lookup, and every document/share/notification/audit operation checks authorization inside backend services.
3. **Application Services -> Private Filesystem Storage (`TB-3`)**: Only UUID-generated safe filenames inside resolved `DOCUMENT_STORAGE_DIR` and `PROFILE_PHOTO_STORAGE_DIR` are written or streamed, using canonical path-containment checks (`is_relative_to`) and symlink rejection.
4. **Application Services -> MySQL 8.0 Database (`TB-4`)**: Parameterized SQLAlchemy queries prevent SQL injection; `AuditLog` ORM `before_update` and `before_delete` event listeners enforce application-level immutability, while `AuditChainState` serializes concurrent chain appends.

---

## 4. Threats, Attack Scenarios & Mitigations

### T1. Insecure Direct Object Reference (IDOR) & Direct Static File Access
- **Attack Scenario**: An attacker guesses sequential `document_id`, `share_id`, `notification_id`, or `documentId` parameters on `/api/documents/<id>/view`, `/download`, `/shares`, `/audit-logs`, or attempts to fetch a file via `/static/...` or path traversal (`../`).
- **Mitigations**:
  - Private files are stored outside any static directory using random UUID filenames (`storage_path` is never returned in API JSON responses).
  - Canonical path validation (`resolve()` + `is_relative_to`) blocks path traversal and symlink escapes (`test_view_download.py`, `test_phase14_e2e.py`).
  - `authorize_document_action()` enforces owner, active share, or admin authorization on every document endpoint and owner/admin authorization on `/api/documents/<id>/audit-logs`.
  - Notifications enforce `recipient_user_id == authenticated_user.id`.

### T2. Privilege Escalation & Identity Spoofing
- **Attack Scenario**: A user supplies `"role": "admin"`, `"id"`, or `"owner_id"` during registration, profile update (`PUT /api/auth/profile`), document upload, or sharing, or attempts to access `/api/admin/*` endpoints.
- **Mitigations**:
  - Public registration hardcodes `role="user"` and rejects explicit role elevation attempts (`403` / validation error).
  - Admin accounts can only be provisioned via server-side CLI (`bootstrap-admin` one-time check, hidden prompt).
  - Profile updates reject `role`, `id`, `account_id`, `is_admin`, and keep `email` read-only.
  - `@require_role("admin")` enforces server-side RBAC on `/api/admin/*`.

### T3. Cross-Site Request Forgery (CSRF) & Session Hijacking
- **Attack Scenario**: A malicious third-party site triggers a state-changing request using the victim's cookies, steals tokens via XSS, or forges a session from leaked DB token hashes.
- **Mitigations**:
  - Session tokens and CSRF tokens are stored only as SHA-256 digests (`token_hash`, `csrf_token_hash`); raw session cookies (`tv_session`) are `HttpOnly` and `SameSite=Lax` (`Secure=True` in `ProductionConfig`).
  - All mutating requests require `X-CSRF-Token` verified against the authenticated session (or HMAC pre-auth CSRF token for login/register).
  - Sessions rotate on re-login and are invalidated server-side on logout (`revoked_at`).
  - Strict security headers applied to all responses: `Content-Security-Policy` (`default-src 'self'`, `object-src 'none'`, `frame-ancestors 'none'`), `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, and `Cache-Control: no-store` on `/api/*`.

### T4. Stale Access After Share Revocation or Document Deletion
- **Attack Scenario**: A previously authorized recipient retains a direct document URL or bookmarks `/api/documents/<id>/view` or `/download` (or reads document names from old notifications) after the owner revokes the share or soft-deletes the document.
- **Mitigations**:
  - Every `/view` and `/download` request queries the live `documents` and `shares` tables (`deleted_at IS NULL` and `revoked_at IS NULL`). Revocation or soft delete blocks access immediately (`403` on revoked share, `404` on soft-deleted document).
  - Notifications dynamically redact document names from notification payloads once the underlying share is revoked (`test_notifications.py::test_revoked_share_redacts_notification_and_blocks_document_access`).
  - Repeat revoke/delete operations are idempotent (`already_revoked: true` / `already_deleted: true`) without emitting duplicate audit entries.

### T5. View-Only Recipient Exfiltrating Download Stream
- **Attack Scenario**: A recipient granted only `permission="view"` manually calls `GET /api/documents/<id>/download` or bypasses hidden UI buttons.
- **Mitigations**:
  - `authorize_document_action()` explicitly distinguishes `"view"` (`{"view", "download"}` permissions allowed) from `"download"` (`{"download"}` permission required) on the backend API, returning HTTP `403` with zero payload bytes.

### T6. Malicious File Upload (MIME Spoofing, Polyglots, Executables, DoS)
- **Attack Scenario**: An attacker uploads `.exe`, `.html`, `.svg`, `.js`, `.php` renamed to `.pdf` or `.png`, uses Windows reserved filenames (`CON`, `NUL`), path traversal filenames (`../../evil.pdf`), or exceeds size caps.
- **Mitigations**:
  - Allowlist-only extension & MIME validation (`file_validation.py`: `.pdf`, `.txt`, `.csv`, `.png`, `.jpg`, `.jpeg`, `.docx`, `.xlsx`), dangerous extension denylist, and magic-byte/ZIP-structure inspection (`sniff_content_mime`).
  - Separate image signature/byte validation for profile photos.
  - Size cap enforced (`MAX_CONTENT_LENGTH`, default 10 MiB for uploads).
  - Transactional rollback cleans up disk files if DB persistence or audit recording fails.

### T7. Audit Log Tampering, Race Conditions & Secret Leakage
- **Attack Scenario**: A malicious insider edits or deletes audit rows to hide unauthorized downloads, concurrent requests fork the hash chain, unauthorized failures pollute success logs, or sensitive credentials leak into audit metadata.
- **Mitigations**:
  - Every `AuditLog` computes `current_hash = SHA256(previous_hash, timestamp, action, actor_id, document_id, canonical_metadata)` linked to `AuditChainState`.
  - Concurrency locking (`AuditChainState` row locking / SQLite RLock in test mode) prevents parallel chain forks (`test_concurrent_audit_appends_preserve_valid_linear_hash_chain`).
  - SQLAlchemy `before_update` and `before_delete` hooks raise `AuditImmutabilityError`; audit API routes accept `GET` only (`405` on mutations).
  - Secret sanitizer strips keys such as `password`, `token`, `csrf_token`, `secret_key`, `storage_path`, and raw content before hashing/storing.
  - Failed/unauthorized view/download attempts never emit success audit rows; upload/soft-delete roll back cleanly if audit logging fails.

---

## 5. G1–G5 Compliance Mapping

| Guarantee | Enforcing Modules | Automated Test Evidence |
| :--- | :--- | :--- |
| **G1** (Unauthorized Access Prevention) | `authentication.py`, `authorization.py`, `document_routes.py`, `document_service.py`, `file_validation.py` | `test_security.py`, `test_view_download.py`, `test_owner_audit_trail.py`, `test_phase14_e2e.py` |
| **G2** (Immediate Revocation) | `share_service.py`, `authorization.py`, `notification_service.py` | `test_revocation.py`, `test_notifications.py`, `test_phase14_e2e.py` |
| **G3** (View vs Download Permissions) | `authorization.py`, `document_routes.py` | `test_sharing.py`, `test_immediate_upload_share.py`, `test_shared_with_me_e2e.py`, `test_phase14_e2e.py` |
| **G4** (Owner/Admin Authorization) | `authorization.py`, `share_service.py`, `document_service.py`, `audit_service.py` | `test_g4_admin_authorization.py`, `test_revocation.py`, `test_soft_delete.py` |
| **G5** (Audit Integrity) | `audit_service.py`, `audit_log.py`, `audit_chain_state.py`, `admin_routes.py`, `document_routes.py` | `test_audit.py`, `test_owner_audit_trail.py`, `test_admin_workflow.py`, `test_phase14_e2e.py` |

---

## 6. Residual Risks & Operational Controls

1. **At-Rest File Encryption**: Files stored inside `DOCUMENT_STORAGE_DIR` and `PROFILE_PHOTO_STORAGE_DIR` rely on host OS file permissions and underlying volume/disk encryption rather than per-file envelope encryption in Python. Production deployments should use encrypted volumes (e.g., LUKS/EBS KMS encryption) and restricted service-account file permissions.
2. **Client-Side Screen Capture / Exfiltration of Viewed Documents**: Once an authorized `view`-only user renders a document in their browser, OS-level screenshots or memory inspection cannot be prevented by web applications; access control and audit logging provide deterrence and forensic traceability.
3. **Edge Rate Limiting**: Application tests verify auth/CSRF/session boundaries, while volumetric brute-force protection and DDoS throttling should be reinforced at the production reverse proxy / WAF (e.g., Nginx `limit_req` on `/api/auth/login` and `/api/auth/register`).
4. **Shared Local Filesystem Storage**: Multi-instance horizontal scaling of the Flask backend requires mounting `DOCUMENT_STORAGE_DIR` and `PROFILE_PHOTO_STORAGE_DIR` on shared private POSIX storage or migrating to private object storage with server-side streaming.
