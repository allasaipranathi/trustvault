# TRUSTVAULT — Secure Document Sharing & Tamper-Evident Audit Platform

TRUSTVAULT is a security-first full-stack web application for encrypted-vault style private document storage, permission-scoped sharing, immediate share revocation, real-time backend notifications, and tamper-evident SHA-256 hash-chained audit logging.

---

## Architecture Overview

```text
+-----------------------------------+        HTTPS / Same-Origin (/api proxy)        +------------------------------------------+
| React 18 + Vite 6 SPA (frontend/) | <--------------------------------------------> | Flask 3.x REST API (backend/)            |
| - HttpOnly cookie session auth    |                                                | - Session + HMAC/session-bound CSRF      |
| - Role-aware Sidebar & Pages      |                                                | - Deny-by-default RBAC & Share guards    |
| - Owner Audit Trail & Admin Logs  |                                                | - Allowlist + magic-byte file validator  |
+-----------------------------------+                                                +--------------------+---------------------+
                                                                                                          |
                                                                               +--------------------------+--------------------------+
                                                                               |                                                     |
                                                                               v                                                     v
                                                             +----------------------------------+                  +----------------------------------+
                                                             | MySQL 8.0 (InnoDB, utf8mb4)      |                  | Private Disk Storage             |
                                                             | - users, user_sessions           |                  | - backend/storage/documents/     |
                                                             | - documents, shares              |                  | - backend/storage/profile_photos/|
                                                             | - audit_logs, audit_chain_state  |                  | (Outside static web root; UUIDs) |
                                                             | - notifications                  |                  +----------------------------------+
                                                             +----------------------------------+
```

### Key Security Guarantees (G1–G5)
- **G1 – Unauthorized Access Prevention**: Server-side authentication via SHA-256 hashed `HttpOnly` session tokens (`tv_session`), strict per-document ownership/share checks, IDOR denial (`403` / `404`), and private disk storage outside any static route.
- **G2 – Immediate Revocation**: Revoking a share (`DELETE /api/shares/<id>`) immediately sets `revoked_at` and invalidates recipient access on `/view` and `/download` while preserving active grants for unrelated recipients.
- **G3 – View vs. Download Enforcement**: Backend enforces `view` vs. `download` share permissions on file-streaming endpoints (`GET /api/documents/<id>/view` and `GET /api/documents/<id>/download`), returning HTTP `403` with zero bytes when a `view`-only recipient requests download.
- **G4 – Owner / Admin Authorization**: Only the verified document owner or an administrator (`role="admin"`) can share, inspect shares, revoke shares, or soft-delete documents. Audit entries record the real acting user's `actor_id`.
- **G5 – Append-Only Audit Integrity**: Every security-relevant action (`login`, `upload`, `view`, `download`, `share`, `revoke`, `delete`) appends an immutable, SHA-256 hash-chained record linked via `AuditChainState`. Owners can inspect read-only logs strictly for documents they own (`/api/documents/audit-logs`, `/api/documents/<id>/audit-logs`), while global ledger inspection and chain verification (`/api/admin/audit-logs`, `/api/admin/audit-logs/verify`) remain admin-only.

---

## Tech Stack

- **Backend (`backend/`)**: Python 3.13, Flask 3, Flask-SQLAlchemy, Flask-Migrate (Alembic), PyMySQL, Flask-CORS, Werkzeug security hashing, `python-dotenv`, Pytest.
- **Database**: MySQL 8.0 (`InnoDB`, `utf8mb4_unicode_ci`) with Alembic migrations (`SQLite` isolated in-memory/temp DB used exclusively for automated pytest runs).
- **Frontend (`frontend/`)**: React 18, React Router 7, Axios, Lucide icons, Vite 6.

---

## Project Structure

```text
Snovaysys/
├── .gitignore                   # Root ignore rules (.env, .venv, node_modules, dist, storage, DBs)
├── README.md                    # Setup, architecture, APIs, admin provisioning, deployment
├── THREATS.md                   # Threat model, trust boundaries, mitigations & G1–G5 mapping
├── PROMPTS.md                   # AI-assisted engineering & verification log
├── backend/
│   ├── .env.example             # Backend environment template (placeholders only)
│   ├── .gitignore               # Backend-level ignore rules
│   ├── pytest.ini               # Pytest discovery configuration
│   ├── requirements.txt         # Python dependencies
│   ├── run.py                   # Flask CLI / WSGI entrypoint
│   ├── app/
│   │   ├── __init__.py          # App factory, CORS, CSRF, security headers, blueprints
│   │   ├── cli.py               # Admin provisioning CLI commands
│   │   ├── config.py            # Development / Production / Testing configurations
│   │   ├── models/              # User, UserSession, Document, Share, AuditLog, AuditChainState, Notification
│   │   ├── routes/              # auth, documents, shares, admin, notifications, health APIs
│   │   ├── security/            # Authentication, RBAC/share guards, CSRF, upload validation, CSP headers
│   │   ├── services/            # Auth, Document, Share, Audit, Notification, Admin domain services
│   │   └── utils/               # Standardized JSON responses & error handlers
│   ├── migrations/              # Alembic migration environment and 4 versioned revisions
│   └── tests/                   # 94 automated unit, integration, security & E2E tests
└── frontend/
    ├── .env.example             # Frontend environment template
    ├── package.json             # Vite scripts & dependencies
    ├── vite.config.js           # Vite dev server & /api proxy configuration
    └── src/
        ├── App.jsx              # Route definitions & ProtectedRoute/PublicOnlyRoute guards
        ├── components/          # Layout (Sidebar, TopNavbar, NotificationBell), Auth, UI, Vault widgets
        ├── context/             # AuthContext, LayoutContext
        ├── pages/               # Dashboard, Documents, SharedWithMe, SharedByMe, AuditTrail, AuditLogs, Admin, Profile
        ├── services/            # Axios client & backend-connected API modules
        └── styles/              # Design tokens, reset, global styles
```

---

## Local Setup Instructions

### Prerequisites
- Python 3.11+ (tested on Python 3.13.5)
- Node.js 18+ and npm
- MySQL 8.0 server

### 1. Backend Setup
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `backend/.env` with your local MySQL credentials and a strong random `SECRET_KEY`. Never commit `.env`.

Create the MySQL database (example):
```sql
CREATE DATABASE trustvault_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
```

Run Alembic database migrations:
```powershell
.\.venv\Scripts\flask.exe --app run:app db upgrade
```

Current Alembic head revision: `c4e9a2b1d803` (includes initial auth, core TrustVault schema, optional user profile fields, and persistent notifications).

Start the Flask API server:
```powershell
.\.venv\Scripts\python.exe run.py
```
Default backend URL: `http://127.0.0.1:5000`.

### 2. Frontend Setup
```powershell
cd frontend
npm install
Copy-Item .env.example .env.local   # Optional; defaults to /api Vite proxy
npm run dev
```
Default frontend URL: `http://127.0.0.1:5173` (or `http://localhost:5173`). Vite proxies `/api/*` requests to `http://127.0.0.1:5000` so `HttpOnly` session cookies remain same-origin during local development.

---

## Environment Variables

### Backend (`backend/.env`, templated in `backend/.env.example`)

| Variable | Purpose | Production Requirement |
| :--- | :--- | :--- |
| `FLASK_ENV` | `development`, `production`, or `testing` | Set `production` |
| `SECRET_KEY` | Cryptographic secret for pre-auth CSRF & signing | Required, long random string |
| `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD` | MySQL 8.0 connection parameters | All required (`ProductionConfig.validate()`) |
| `CORS_ORIGINS` | Comma-separated allowed origins (wildcard `*` rejected) | Exact deployed frontend origin(s) |
| `SESSION_COOKIE_SECURE` | Require HTTPS for cookies (`true` / `false`) | Forced `True` in `ProductionConfig` |
| `SESSION_COOKIE_SAMESITE` | Cookie SameSite policy (default `Lax`) | `Lax` or `Strict` |
| `SESSION_TTL_HOURS` | Server session lifetime in hours (default `24`) | Adjust per policy |
| `MAX_UPLOAD_SIZE_BYTES` | Max request size (default `10485760` = 10 MiB) | Match reverse proxy limit |
| `DOCUMENT_STORAGE_DIR` | Private upload storage path (defaults to `backend/storage/documents`) | Persistent private disk outside web root |
| `PROFILE_PHOTO_STORAGE_DIR` | Private profile photo path (defaults to `backend/storage/profile_photos`) | Persistent private disk outside web root |

### Frontend (`frontend/.env.example`)

| Variable | Purpose |
| :--- | :--- |
| `VITE_API_BASE_URL` | API base path (`/api` for Vite proxy or full HTTPS API URL in production) |
| `VITE_APP_NAME` | Application title (`TRUSTVAULT`) |
| `VITE_APP_ENV` | Display environment identifier |
| `VITE_MAX_UPLOAD_SIZE_MB` | Client-side upload hint (backend still enforces true byte cap) |

---

## Secure Admin Provisioning

Public registration (`POST /api/auth/register`) always assigns `role="user"` and rejects client-supplied role tampering. Administrators are provisioned strictly via server-side CLI commands using hidden password prompts (never CLI `--password` flags):

```powershell
cd backend
.\.venv\Scripts\flask.exe --app run:app bootstrap-admin --name "Vault Admin" --email "admin@example.com"
```

- `bootstrap-admin` (and alias `create-admin`) is a **one-time bootstrap** command; if any `admin` user already exists, execution aborts safely without modifying existing accounts.
- To rotate an existing admin's password securely:
  ```powershell
  .\.venv\Scripts\flask.exe --app run:app reset-admin-password --email "admin@example.com"
  ```

---

## Core API Endpoints

- **Health**: `GET /api/health`, `GET /api/health/db`
- **Auth & Profile**: `GET /api/auth/csrf`, `POST /api/auth/register`, `POST /api/auth/login`, `POST /api/auth/logout`, `GET /api/auth/me`, `PUT /api/auth/profile`, `GET|POST|DELETE /api/auth/profile/photo`
- **Documents & Owner Audit Trail**: `POST /api/documents/upload`, `GET /api/documents`, `GET /api/documents/<id>/view`, `GET /api/documents/<id>/download`, `POST /api/documents/<id>/share`, `GET /api/documents/<id>/shares`, `DELETE /api/documents/<id>`, `GET /api/documents/audit-logs`, `GET /api/documents/<id>/audit-logs`
- **Shares**: `GET /api/shares/shared-with-me`, `GET /api/shares/shared-by-me`, `DELETE /api/shares/<share_id>`
- **Notifications**: `GET /api/notifications`, `GET /api/notifications/unread-count`, `POST /api/notifications/<id>/read`, `POST /api/notifications/read-all`
- **Admin (Admin Role Only)**: `GET /api/admin/overview`, `GET /api/admin/audit-logs`, `GET /api/admin/audit-logs/verify`

---

## Testing & Verification

Run the automated backend test suite (isolated `TestingConfig` SQLite DBs; never alters live MySQL):
```powershell
backend\.venv\Scripts\python.exe -m pytest backend\tests -v
```
- Latest result: **94 passed, 0 failed, 0 skipped**.

Build the frontend production bundle:
```powershell
cd frontend
npm run build
```
- Latest result: `vite build` succeeded cleanly with exit code `0`.

Verify Alembic head & live audit hash-chain continuity (read-only):
```powershell
cd backend
.\.venv\Scripts\flask.exe --app run:app db current
```

---

## Production Deployment Notes

1. Set `FLASK_ENV=production` and supply all required environment variables (`SECRET_KEY`, `DB_HOST`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `CORS_ORIGINS`) — startup fails fast via `ProductionConfig.validate()` if any are missing.
2. Serve behind an HTTPS reverse proxy (Nginx / Caddy / Cloud Load Balancer). `ProductionConfig` sets `SESSION_COOKIE_SECURE = True` and `HttpOnly` cookies, which require HTTPS.
3. Run a production WSGI server (e.g., Gunicorn or Waitress) rather than Flask's development server, and persist `DOCUMENT_STORAGE_DIR` and `PROFILE_PHOTO_STORAGE_DIR` on encrypted, backed-up storage outside web-accessible static directories.
4. Ensure `flask db upgrade` runs against the production MySQL 8.0 database before starting workers.
