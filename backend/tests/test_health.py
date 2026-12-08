"""Tests for TRUSTVAULT backend startup, health endpoints, error handling, and MySQL config."""

import pytest
from sqlalchemy.exc import OperationalError

from app import create_app
from app.config import ProductionConfig, build_mysql_uri, parse_cors_origins
from app.extensions import db


def test_app_startup_isolated_testing_config(app):
    """Verify Flask app factory initializes cleanly in isolated testing mode."""
    assert app is not None
    assert app.config["TESTING"] is True
    assert app.config["SQLALCHEMY_DATABASE_URI"] == "sqlite:///:memory:"
    assert "health" in app.blueprints


def test_invalid_config_name_raises_value_error():
    """Verify unknown configuration names fail explicitly."""
    with pytest.raises(ValueError, match="Unsupported configuration environment"):
        create_app("invalid_env")


def test_health_endpoint_returns_expected_json(client):
    """Verify GET /api/health returns exact success contract."""
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.get_json() == {
        "status": "success",
        "message": "TrustVault backend is running",
    }


def test_database_health_endpoint_success(client):
    """Verify GET /api/health/db confirms SQLAlchemy connectivity on test DB."""
    response = client.get("/api/health/db")
    assert response.status_code == 200
    payload = response.get_json()
    assert payload["status"] == "success"
    assert payload["message"] == "Database connection is healthy"
    assert payload["data"]["database"] == "connected"


def test_database_health_endpoint_hides_internal_errors(client, monkeypatch):
    """Verify DB failures return safe 503 JSON without leaking credentials or traces."""

    def raise_db_error(*_args, **_kwargs):
        raise OperationalError(
            "SELECT 1",
            {},
            Exception("Access denied for user 'secret_user'@'10.0.0.5'"),
        )

    monkeypatch.setattr(db.session, "execute", raise_db_error)

    response = client.get("/api/health/db")
    assert response.status_code == 503
    payload = response.get_json()
    assert payload["status"] == "error"
    assert payload["code"] == "DATABASE_UNAVAILABLE"
    assert "secret_user" not in response.get_data(as_text=True)
    assert "10.0.0.5" not in response.get_data(as_text=True)


def test_invalid_endpoint_returns_json_404(client):
    """Verify unknown API endpoints return structured JSON 404 errors."""
    response = client.get("/api/nonexistent-endpoint")
    assert response.status_code == 404
    assert response.get_json() == {
        "status": "error",
        "message": "Requested endpoint was not found",
        "code": "NOT_FOUND",
    }


def test_disallowed_method_returns_json_405(client):
    """Verify unsupported HTTP methods return structured JSON 405 errors."""
    response = client.post("/api/health")
    assert response.status_code == 405
    payload = response.get_json()
    assert payload["status"] == "error"
    assert payload["code"] == "METHOD_NOT_ALLOWED"


def test_mysql_uri_built_from_environment_variables(monkeypatch):
    """Verify MySQL 8.0 PyMySQL URI is constructed strictly from env vars."""
    monkeypatch.setenv("DB_HOST", "db.internal.local")
    monkeypatch.setenv("DB_PORT", "3307")
    monkeypatch.setenv("DB_NAME", "trustvault_test")
    monkeypatch.setenv("DB_USER", "tv_user")
    monkeypatch.setenv("DB_PASSWORD", "p@ss:w/ord#123")

    uri = build_mysql_uri()
    assert uri == (
        "mysql+pymysql://tv_user:p%40ss%3Aw%2Ford%23123"
        "@db.internal.local:3307/trustvault_test?charset=utf8mb4"
    )


def test_production_config_requires_env_secrets(monkeypatch):
    """Verify ProductionConfig validation fails if required env vars are missing."""
    for key in ("SECRET_KEY", "DB_HOST", "DB_NAME", "DB_USER", "DB_PASSWORD"):
        monkeypatch.delenv(key, raising=False)

    with pytest.raises(RuntimeError, match="Missing required production environment variables"):
        ProductionConfig.validate()


def test_cors_allows_configured_origin_and_rejects_wildcard(client):
    """Verify CORS allows configured frontend origins and strips wildcards."""
    allowed_resp = client.get(
        "/api/health",
        headers={"Origin": "http://localhost:5173"},
    )
    assert allowed_resp.headers.get("Access-Control-Allow-Origin") == "http://localhost:5173"

    disallowed_resp = client.get(
        "/api/health",
        headers={"Origin": "https://untrusted.example.com"},
    )
    assert disallowed_resp.headers.get("Access-Control-Allow-Origin") is None

    parsed = parse_cors_origins("*, https://app.trustvault.io/ , http://localhost:5173")
    assert parsed == ["https://app.trustvault.io", "http://localhost:5173"]
