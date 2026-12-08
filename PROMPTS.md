# TRUSTVAULT — AI-Assisted Development & Verification Log (`PROMPTS.md`)

This document records the chronological engineering, security review, UI refinement, and verification phases carried out during the development and final validation of **TRUSTVAULT**. Every item reflects actual work performed and verified outputs observed in the repository.

---

## Development & Verification Phases

1. **Core Backend Foundation, Schema & Migrations (`0001_initial_auth` -> `6feebdc49950`)**
   - Built Flask application factory (`backend/app/__init__.py`), MySQL 8.0 / SQLAlchemy models (`User`, `UserSession`, `Document`, `Share`, `AuditLog`, `AuditChainState`), Alembic migrations, server-side hashed `HttpOnly` session cookies (`tv_session`), HMAC/session-bound `X-CSRF-Token` validation, CSP/security headers, private UUID document storage outside web static roots, and allowlist + magic-byte upload validation.

2. **G1–G5 Access Control, Revocation & Hash-Chained Audit Ledger**
   - Implemented deny-by-default authorization (`authorize_document_action`), immediate share revocation (`DELETE /api/shares/<id>`), strict separation of `view` vs. `download` streams, owner/admin authorization for share/revoke/soft-delete, and append-only SHA-256 hash-chained audit logging (`audit_service.py`) with ORM immutability hooks (`AuditImmutabilityError`) and concurrent append locking.
   - Covered by automated unit, integration, concurrency, and two-account E2E tests (`test_auth.py`, `test_security.py`, `test_upload.py`, `test_view_download.py`, `test_sharing.py`, `test_revocation.py`, `test_soft_delete.py`, `test_g4_admin_authorization.py`, `test_audit.py`, `test_phase14_e2e.py`).

3. **Dedicated Admin Provisioning & Password Reset Security**
   - Enforced that public registration never creates `admin` accounts and added CLI-only provisioning (`bootstrap-admin` / `create-admin`) and password rotation (`reset-admin-password`) in `backend/app/cli.py` using hidden interactive prompts (`test_admin_provisioning.py`, `test_admin_password_reset.py`, `test_admin_workflow.py`).

4. **Vault Mix Card Layout Adjustment**
   - Updated `VaultMixDonut.jsx` and `Pages.css` to center the storage donut chart (keeping total size and file count centered inside the ring) and stack format/permission details cleanly in full-width rows underneath across desktop and mobile viewports without altering the card's dark theme or API bindings.

5. **Simplified Registration & Editable Profile Workflow (`8b3c1d4a7e92`)**
   - Kept registration minimal (`Full Name`, `Email Address`, `Password`, `Confirm Password`).
   - Added Alembic migration `8b3c1d4a7e92_add_user_profile_fields.py` and authenticated self-only profile editing (`PUT /api/auth/profile`) for optional personal fields (`phone_number`, `date_of_birth`, `gender`), read-only email, strict role/ID immutability, and private profile photo upload/streaming/deletion (`test_profile.py`).

6. **Real-Time Backend-Connected Notification System (`c4e9a2b1d803`)**
   - Added Alembic migration `c4e9a2b1d803_add_notifications_table.py`, `Notification` model, `notification_service.py`, `notification_routes.py`, `NotificationBell.jsx`, and `NotificationsPage.jsx`.
   - Enforced recipient-only authorization, CSRF protection on mark-read endpoints, dynamic redaction of document details after share revocation, and isolation of admin system alerts (`test_notifications.py`).

7. **Phase 16 Dashboard UI & Multi-Viewport Browser Verification**
   - Verified sidebar navigation, role-based visibility, live backend data binding (confirming `mockVaultData.js` is not imported in production pages), and responsive layouts across Desktop (`1440×900`), Tablet (`768×1024`), and Mobile (`390×844`) in Chrome DevTools (`DevToolsActivePort`) against an isolated verification backend so live MySQL records remained untouched.

8. **Owner Audit Trail Requirement Fix & Three-Account E2E Verification**
   - Identified and fixed a requirement gap ("An owner or admin can read the audit log for their documents"): implemented owner-scoped read-only audit endpoints (`GET /api/documents/audit-logs`, `GET /api/documents/<id>/audit-logs`), added `AuditTrailPage.jsx` (`/audit-trail`) to the sidebar and `My Documents` action menu, enforced IDOR rejection (`403`) for recipients and unrelated users, and preserved admin access + append-only immutability (`test_owner_audit_trail.py`).
   - Executed end-to-end Chrome DevTools verification across Document Owner, Non-Owner (`403` IDOR verification), and Admin accounts at `1440×900`, `768×1024`, and `390×844`.

9. **Responsive UI Polish for Owner Audit Trail**
   - Fixed three minor responsive observations found during browser verification:
     - Improved tablet/mobile Audit Trail Table readability (`AuditTrailPage.jsx`, `Pages.css`) inside `.tv-table-wrap--audit-trail` so actor names do not break mid-word and SHA-256 hashes + copy buttons stay inline and unclipped.
     - Prevented `768px` top-navbar breadcrumb truncation (`TopNavbar.css`) so `TrustVault / Security & Governance / Audit Trail` remains fully visible.
     - Stacked timeline actor and timestamp metadata cleanly on mobile (`<= 639px`) without a dangling `•` bullet (`AuditTrailPage.jsx`, `Pages.css`).
   - Re-verified with `vite build` (exit `0`) and Chrome DevTools screenshots across `1440×900`, `768×1024`, and `390×844` (`0` console errors/warnings).

10. **Phase 2 Final Verification & Phase 3 GitHub Private Repo Preparation**
    - Ran the complete backend test suite (`94 passed, 0 failed, 0 skipped` in `56.87s`), confirmed clean `vite build`, verified live MySQL Alembic head `c4e9a2b1d803 (head)` and live `verify_audit_chain()` (`valid=True`, `18/18` entries), added root `.gitignore`, audited `160` committable files for secrets/sensitive artifacts, and authored `README.md`, `THREATS.md`, and `PROMPTS.md`.
