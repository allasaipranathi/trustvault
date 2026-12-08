"""Admin-only API routes for platform overview and tamper-evident audit inspection."""

from flask import Blueprint, request
from sqlalchemy import func

from app.extensions import db
from app.middleware import require_role
from app.models import AuditLog, Document, Share, User, UserSession
from app.services.audit_service import (
    AuditServiceError,
    list_audit_logs_for_admin,
    serialize_audit_log_admin,
    verify_audit_chain,
)
from app.utils import error_response, success_response

admin_bp = Blueprint("admin", __name__, url_prefix="/api/admin")


@admin_bp.get("/overview")
@require_role("admin")
def admin_overview():
    """Return user, session, document, share, and audit metrics strictly for admins."""
    total_users = User.query.count()
    admin_users = User.query.filter(User.role == "admin").count()
    standard_users = User.query.filter(User.role == "user").count()
    active_sessions = UserSession.query.filter(
        UserSession.revoked_at.is_(None)
    ).count()
    total_documents = Document.query.filter(Document.deleted_at.is_(None)).count()
    deleted_documents = Document.query.filter(Document.deleted_at.isnot(None)).count()
    active_shares = Share.query.filter(Share.revoked_at.is_(None)).count()
    revoked_shares = Share.query.filter(Share.revoked_at.isnot(None)).count()
    total_audit_logs = AuditLog.query.count()
    verification = verify_audit_chain()

    doc_counts = dict(
        db.session.query(Document.owner_id, func.count(Document.id))
        .filter(Document.deleted_at.is_(None))
        .group_by(Document.owner_id)
        .all()
    )
    session_counts = dict(
        db.session.query(UserSession.user_id, func.count(UserSession.id))
        .filter(UserSession.revoked_at.is_(None))
        .group_by(UserSession.user_id)
        .all()
    )
    users = User.query.order_by(User.created_at.desc(), User.id.desc()).limit(50).all()
    user_directory = [
        {
            "id": item.id,
            "name": item.name,
            "email": item.email,
            "role": item.role,
            "created_at": item.created_at.isoformat() if item.created_at else None,
            "documents_count": int(doc_counts.get(item.id, 0)),
            "active_sessions": int(session_counts.get(item.id, 0)),
        }
        for item in users
    ]

    return success_response(
        "Admin overview retrieved.",
        data={
            "total_users": total_users,
            "admin_users": admin_users,
            "standard_users": standard_users,
            "active_sessions": active_sessions,
            "total_documents": total_documents,
            "deleted_documents": deleted_documents,
            "active_shares": active_shares,
            "revoked_shares": revoked_shares,
            "total_audit_logs": total_audit_logs,
            "chain_verification": verification,
            "user_directory": user_directory,
        },
    )


@admin_bp.get("/audit-logs")
@require_role("admin")
def get_admin_audit_logs():
    """Return append-only audit log entries and hash-chain verification status."""
    action_filter = request.args.get("action")
    raw_limit = request.args.get("limit", "200")
    try:
        limit = int(raw_limit)
    except ValueError:
        limit = 200

    try:
        entries = list_audit_logs_for_admin(action=action_filter, limit=limit)
    except AuditServiceError as err:
        return error_response(
            message=err.message,
            status_code=err.status_code,
            code=err.code,
        )

    verification = verify_audit_chain()
    return success_response(
        "Audit logs retrieved.",
        data={
            "audit_logs": [serialize_audit_log_admin(entry) for entry in entries],
            "verification": verification,
        },
    )


@admin_bp.get("/audit-logs/verify")
@require_role("admin")
def verify_admin_audit_logs():
    """Verify full audit hash-chain continuity and detect any tampered entry."""
    verification = verify_audit_chain()
    return success_response(
        "Audit chain verification completed.",
        data={"verification": verification},
    )
