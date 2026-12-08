"""Authentication, session verification, and profile endpoints."""

from flask import Blueprint, current_app, g, request

from app.extensions import db
from app.models import User
from app.models.user import utcnow
from app.middleware import (
    issue_preauth_csrf_token,
    load_current_session,
    require_auth,
    require_csrf,
)
from app.services import (
    AuditServiceError,
    AuthServiceError,
    authenticate_user,
    build_private_file_response,
    create_user_session,
    delete_user_profile_photo,
    ensure_session_csrf_token,
    get_user_profile_photo_stream,
    record_audit_event,
    register_user,
    revoke_session,
    update_user_profile,
    upload_user_profile_photo,
)
from app.services.notification_service import create_admin_system_notifications
from app.utils import error_response, success_response

auth_bp = Blueprint("auth", __name__, url_prefix="/api/auth")


@auth_bp.get("/csrf")
def get_csrf_token():
    """Issue or return a CSRF token bound to the current or pre-auth session."""
    load_current_session()
    if g.current_session is not None:
        return success_response(
            "CSRF token active",
            data={"csrf_token": ensure_session_csrf_token(g.current_session)},
        )

    token = issue_preauth_csrf_token()
    response, status = success_response(
        "CSRF token issued",
        data={"csrf_token": token},
    )
    response.set_cookie(
        current_app.config["CSRF_COOKIE_NAME"],
        token,
        httponly=True,
        secure=current_app.config["SESSION_COOKIE_SECURE"],
        samesite=current_app.config["SESSION_COOKIE_SAMESITE"],
        max_age=3600,
        path="/",
    )
    return response, status


@auth_bp.post("/register")
@require_csrf
def register():
    """Register a new standard TRUSTVAULT user in MySQL."""
    payload = request.get_json(silent=True) or {}
    try:
        user = register_user(
            full_name=payload.get("name") or payload.get("full_name", ""),
            email=payload.get("email", ""),
            password=payload.get("password", ""),
            confirm_password=payload.get("confirm_password", ""),
            requested_role=payload.get("role"),
        )
        return success_response(
            "Account created successfully. Please sign in.",
            data={"user": user.to_dict()},
            status_code=201,
        )
    except AuthServiceError as err:
        return error_response(
            message=err.message,
            status_code=err.status_code,
            code=err.code,
            errors=err.errors,
        )


@auth_bp.post("/login")
@require_csrf
def login():
    """Verify credentials, rotate session, and issue HttpOnly session cookie."""
    payload = request.get_json(silent=True) or {}
    raw_email = payload.get("email", "")
    cleaned_email = str(raw_email or "").strip().lower()
    try:
        user = authenticate_user(
            email=raw_email,
            password=payload.get("password", ""),
        )
    except AuthServiceError as err:
        if err.code == "INVALID_CREDENTIALS":
            existing_user = User.query.filter_by(email=cleaned_email).first() if cleaned_email else None
            try:
                record_audit_event(
                    action="login",
                    actor_id=existing_user.id if existing_user else None,
                    metadata={
                        "outcome": "failed",
                        "attempted_email": cleaned_email,
                        "reason": "invalid_credentials",
                    },
                    commit=False,
                )
                create_admin_system_notifications(
                    event_type="admin_security_alert",
                    title="Blocked Sign-In Attempt",
                    message="An invalid sign-in attempt was blocked by TrustVault authentication.",
                    dedupe_prefix=f"admin_failed_login:{existing_user.id if existing_user else 'anon'}:{utcnow().strftime('%Y%m%d%H%M')}",
                    commit=False,
                )
                db.session.commit()
            except AuditServiceError:
                db.session.rollback()
        return error_response(
            message=err.message,
            status_code=err.status_code,
            code=err.code,
            errors=err.errors,
        )

    session_cookie_name = current_app.config["SESSION_COOKIE_NAME"]
    previous_raw_token = request.cookies.get(session_cookie_name)
    ttl_hours = current_app.config["SESSION_TTL_HOURS"]

    try:
        raw_token, raw_csrf, _session_record = create_user_session(
            user=user,
            ttl_hours=ttl_hours,
            previous_raw_token=previous_raw_token,
            record_audit=True,
        )
    except AuditServiceError as err:
        db.session.rollback()
        return error_response(
            message="Unable to complete sign in.",
            status_code=500,
            code=err.code,
        )

    response, status = success_response(
        "Signed in successfully.",
        data={
            "user": user.to_dict(),
            "csrf_token": raw_csrf,
        },
    )
    response.set_cookie(
        session_cookie_name,
        raw_token,
        httponly=True,
        secure=current_app.config["SESSION_COOKIE_SECURE"],
        samesite=current_app.config["SESSION_COOKIE_SAMESITE"],
        max_age=ttl_hours * 3600,
        path="/",
    )
    response.delete_cookie(current_app.config["CSRF_COOKIE_NAME"], path="/")
    return response, status


@auth_bp.get("/me")
@require_auth
def get_current_user():
    """Verify active server-side session and return current user profile."""
    return success_response(
        "Authenticated session verified.",
        data={
            "user": g.current_user.to_dict(),
            "csrf_token": ensure_session_csrf_token(g.current_session),
        },
    )


@auth_bp.put("/profile")
@require_auth
@require_csrf
def update_profile():
    """Update authenticated user's own personal profile information."""
    payload = request.get_json(silent=True) or {}
    try:
        updated_user = update_user_profile(g.current_user, payload)
    except AuthServiceError as err:
        return error_response(
            message=err.message,
            status_code=err.status_code,
            code=err.code,
            errors=err.errors,
        )

    return success_response(
        "Profile updated successfully.",
        data={"user": updated_user.to_dict()},
    )


@auth_bp.post("/profile/photo")
@require_auth
@require_csrf
def upload_profile_photo():
    """Upload a validated PNG/JPG avatar securely for the authenticated user."""
    uploaded_file = request.files.get("photo") or request.files.get("file")
    if uploaded_file is None or not uploaded_file.filename:
        return error_response(
            message="Please choose a PNG or JPG image file.",
            status_code=400,
            code="MISSING_FILE",
        )

    try:
        updated_user = upload_user_profile_photo(
            g.current_user,
            uploaded_file,
            declared_mime_type=uploaded_file.mimetype,
        )
    except AuthServiceError as err:
        return error_response(
            message=err.message,
            status_code=err.status_code,
            code=err.code,
            errors=err.errors,
        )

    return success_response(
        "Profile photo updated successfully.",
        data={"user": updated_user.to_dict()},
    )


@auth_bp.get("/profile/photo")
@require_auth
def get_profile_photo():
    """Serve the authenticated user's private profile photo with strict security headers."""
    try:
        photo_result = get_user_profile_photo_stream(g.current_user)
    except AuthServiceError as err:
        return error_response(
            message=err.message,
            status_code=err.status_code,
            code=err.code,
        )

    if photo_result is None:
        return error_response(
            message="Profile photo not found.",
            status_code=404,
            code="PHOTO_NOT_FOUND",
        )

    stored, mime = photo_result
    response = build_private_file_response(
        stored=stored,
        mimetype=mime,
        as_attachment=False,
    )
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    response.headers["Pragma"] = "no-cache"
    return response


@auth_bp.delete("/profile/photo")
@require_auth
@require_csrf
def remove_profile_photo():
    """Delete the authenticated user's profile photo."""
    try:
        updated_user = delete_user_profile_photo(g.current_user)
    except AuthServiceError as err:
        return error_response(
            message=err.message,
            status_code=err.status_code,
            code=err.code,
        )

    return success_response(
        "Profile photo removed.",
        data={"user": updated_user.to_dict()},
    )


@auth_bp.post("/logout")
@require_csrf
def logout():
    """Revoke server-side session and clear session cookie."""
    session_cookie_name = current_app.config["SESSION_COOKIE_NAME"]
    raw_token = request.cookies.get(session_cookie_name)
    revoke_session(raw_token)

    response, status = success_response("Signed out successfully.")
    response.delete_cookie(
        session_cookie_name,
        path="/",
        httponly=True,
        secure=current_app.config["SESSION_COOKIE_SECURE"],
        samesite=current_app.config["SESSION_COOKIE_SAMESITE"],
    )
    return response, status
