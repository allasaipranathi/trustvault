"""Health and database connectivity check endpoints."""

from flask import Blueprint, current_app
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.extensions import db
from app.utils import error_response, success_response

health_bp = Blueprint("health", __name__, url_prefix="/api")


@health_bp.get("/health")
def health_check():
    """Verify the TRUSTVAULT Flask application process is responsive."""
    return success_response("TrustVault backend is running")


@health_bp.get("/health/db")
def database_health_check():
    """Verify SQLAlchemy database connectivity without exposing credentials or internals."""
    try:
        db.session.execute(text("SELECT 1"))
        return success_response(
            "Database connection is healthy",
            data={
                "database": "connected",
                "dialect": db.engine.dialect.name,
            },
        )
    except SQLAlchemyError as exc:
        current_app.logger.error("Database health check failed: %s", exc.__class__.__name__)
        return error_response(
            message="Database connection unavailable",
            status_code=503,
            code="DATABASE_UNAVAILABLE",
        )
