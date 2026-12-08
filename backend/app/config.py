"""Environment-based configuration classes for the TRUSTVAULT Flask backend."""

import os
from pathlib import Path
from urllib.parse import quote_plus


def parse_cors_origins(raw_origins: str | None) -> list[str]:
    """Parse comma-separated CORS origins, rejecting empty or wildcard entries."""
    if not raw_origins:
        return ["http://localhost:5173", "http://127.0.0.1:5173"]
    origins = [
        origin.strip().rstrip("/")
        for origin in raw_origins.split(",")
        if origin.strip() and origin.strip() != "*"
    ]
    return origins or ["http://localhost:5173"]


def build_mysql_uri() -> str:
    """Build a SQLAlchemy PyMySQL connection URI from environment variables."""
    host = os.getenv("DB_HOST", "").strip()
    port = os.getenv("DB_PORT", "3306").strip() or "3306"
    name = os.getenv("DB_NAME", "").strip()
    user = os.getenv("DB_USER", "").strip()
    password = os.getenv("DB_PASSWORD", "")

    if not all([host, name, user]):
        return ""

    encoded_user = quote_plus(user)
    encoded_password = quote_plus(password)
    return (
        f"mysql+pymysql://{encoded_user}:{encoded_password}"
        f"@{host}:{port}/{name}?charset=utf8mb4"
    )


class BaseConfig:
    """Base configuration shared across all environments."""

    SECRET_KEY = os.getenv("SECRET_KEY", "")
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {
        "pool_pre_ping": True,
        "pool_recycle": 300,
    }
    JSON_SORT_KEYS = False
    CORS_ORIGINS = parse_cors_origins(os.getenv("CORS_ORIGINS"))

    # Cookie & Server-Side Session Defaults
    SESSION_COOKIE_NAME = os.getenv("SESSION_COOKIE_NAME", "tv_session")
    CSRF_COOKIE_NAME = os.getenv("CSRF_COOKIE_NAME", "tv_csrf")
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = os.getenv("SESSION_COOKIE_SAMESITE", "Lax")
    SESSION_COOKIE_SECURE = True
    SESSION_TTL_HOURS = int(os.getenv("SESSION_TTL_HOURS", "24"))
    MAX_CONTENT_LENGTH = int(os.getenv("MAX_UPLOAD_SIZE_BYTES", str(10 * 1024 * 1024)))
    DOCUMENT_STORAGE_DIR = os.getenv("DOCUMENT_STORAGE_DIR") or str(
        Path(__file__).resolve().parents[1] / "storage" / "documents"
    )
    PROFILE_PHOTO_STORAGE_DIR = os.getenv("PROFILE_PHOTO_STORAGE_DIR") or str(
        Path(__file__).resolve().parents[1] / "storage" / "profile_photos"
    )


class DevelopmentConfig(BaseConfig):
    """Local development configuration using environment-configured MySQL 8.0."""

    DEBUG = True
    TESTING = False
    SECRET_KEY = os.getenv("SECRET_KEY") or "dev-only-change-in-env"
    SESSION_COOKIE_SECURE = os.getenv("SESSION_COOKIE_SECURE", "false").lower() == "true"
    SQLALCHEMY_DATABASE_URI = build_mysql_uri() or (
        "mysql+pymysql://localhost:3306/trustvault_db?charset=utf8mb4"
    )


class ProductionConfig(BaseConfig):
    """Production configuration requiring explicit environment secrets & MySQL vars."""

    DEBUG = False
    TESTING = False
    SESSION_COOKIE_SECURE = True
    SQLALCHEMY_DATABASE_URI = build_mysql_uri()

    @classmethod
    def validate(cls) -> None:
        """Fail fast at startup if required production environment variables are absent."""
        missing = [
            var
            for var in ("SECRET_KEY", "DB_HOST", "DB_NAME", "DB_USER", "DB_PASSWORD")
            if not os.getenv(var)
        ]
        if missing:
            raise RuntimeError(
                f"Missing required production environment variables: {', '.join(missing)}"
            )


class TestingConfig(BaseConfig):
    """Isolated test configuration that never touches production data."""

    DEBUG = False
    TESTING = True
    SECRET_KEY = "isolated-test-secret-key"
    SESSION_COOKIE_SECURE = False
    SQLALCHEMY_DATABASE_URI = os.getenv("TEST_DATABASE_URI", "sqlite:///:memory:")
    SQLALCHEMY_ENGINE_OPTIONS = {}
    CORS_ORIGINS = ["http://localhost:5173"]


CONFIG_MAP = {
    "development": DevelopmentConfig,
    "production": ProductionConfig,
    "testing": TestingConfig,
}
