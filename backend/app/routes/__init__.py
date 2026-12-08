"""Centralized Flask blueprint registration."""

from flask import Flask

from app.routes.admin_routes import admin_bp
from app.routes.auth_routes import auth_bp
from app.routes.document_routes import documents_bp
from app.routes.health_routes import health_bp
from app.routes.notification_routes import notifications_bp
from app.routes.share_routes import shares_bp


def register_blueprints(app: Flask) -> None:
    """Register all application API blueprints."""
    app.register_blueprint(health_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(documents_bp)
    app.register_blueprint(shares_bp)
    app.register_blueprint(notifications_bp)
