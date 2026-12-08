"""TRUSTVAULT Flask application factory."""

import os
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask
from werkzeug.middleware.proxy_fix import ProxyFix

from app.cli import register_cli_commands
from app.config import (
    CONFIG_MAP,
    ProductionConfig,
    build_mysql_engine_options,
    build_mysql_uri,
    parse_cors_origins,
)
from app.extensions import cors, db, migrate
from app.routes import register_blueprints
from app.security import register_csrf_protection, register_security_headers
from app.utils import register_error_handlers


def create_app(config_name: str | None = None, config_overrides: dict | None = None) -> Flask:
    """Create and configure a Flask application instance."""
    resolved_env = (config_name or os.getenv("FLASK_ENV") or "development").lower()
    if resolved_env != "testing":
        env_path = Path(__file__).resolve().parents[1] / ".env"
        load_dotenv(dotenv_path=env_path)
        resolved_env = (config_name or os.getenv("FLASK_ENV") or "development").lower()

    if resolved_env not in CONFIG_MAP:
        raise ValueError(f"Unsupported configuration environment: {resolved_env}")

    flask_app = Flask(__name__)
    config_cls = CONFIG_MAP[resolved_env]
    flask_app.config.from_object(config_cls)

    # Refresh dynamic environment settings when .env was just loaded
    if resolved_env != "testing":
        dynamic_uri = build_mysql_uri()
        if dynamic_uri:
            flask_app.config["SQLALCHEMY_DATABASE_URI"] = dynamic_uri
        flask_app.config["SQLALCHEMY_ENGINE_OPTIONS"] = build_mysql_engine_options()
        if os.getenv("SECRET_KEY"):
            flask_app.config["SECRET_KEY"] = os.getenv("SECRET_KEY")
        flask_app.config["CORS_ORIGINS"] = parse_cors_origins(os.getenv("CORS_ORIGINS"))
        flask_app.config["STORAGE_BACKEND"] = (
            os.getenv("STORAGE_BACKEND") or flask_app.config.get("STORAGE_BACKEND") or "local"
        ).strip().lower()
        for s3_var in (
            "S3_ENDPOINT_URL",
            "S3_REGION",
            "S3_BUCKET_NAME",
            "S3_ACCESS_KEY_ID",
            "S3_SECRET_ACCESS_KEY",
            "S3_KEY_PREFIX",
        ):
            if os.getenv(s3_var):
                value = os.getenv(s3_var, "").strip()
                if s3_var == "S3_KEY_PREFIX":
                    value = value.strip("/")
                flask_app.config[s3_var] = value

        if resolved_env == "development":
            flask_app.config["SESSION_COOKIE_SECURE"] = (
                os.getenv("SESSION_COOKIE_SECURE", "false").lower() == "true"
            )
        flask_app.config["SESSION_COOKIE_SAMESITE"] = os.getenv(
            "SESSION_COOKIE_SAMESITE",
            flask_app.config["SESSION_COOKIE_SAMESITE"],
        )

    if config_overrides:
        flask_app.config.update(config_overrides)

    if resolved_env == "production" and not config_overrides:
        ProductionConfig.validate()

    if resolved_env != "testing":
        flask_app.wsgi_app = ProxyFix(flask_app.wsgi_app, x_for=1, x_proto=1, x_host=1)

    # Initialize extensions
    db.init_app(flask_app)
    migrate.init_app(flask_app, db)
    cors.init_app(
        flask_app,
        resources={
            r"/api/*": {
                "origins": flask_app.config["CORS_ORIGINS"],
                "methods": ["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
                "allow_headers": ["Content-Type", "Authorization", "X-CSRF-Token"],
                "expose_headers": ["X-CSRF-Token"],
                "supports_credentials": True,
            }
        },
    )

    # Import models so Flask-Migrate discovers future metadata cleanly
    from app import models as _models  # noqa: F401

    register_blueprints(flask_app)
    register_csrf_protection(flask_app)
    register_security_headers(flask_app)
    register_error_handlers(flask_app)
    register_cli_commands(flask_app)

    return flask_app
