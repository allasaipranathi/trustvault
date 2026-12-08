"""Pytest fixtures providing an isolated Flask application, test DB, and client."""

import pytest

from app import create_app
from app.extensions import db


@pytest.fixture()
def app(tmp_path):
    """Create an isolated TRUSTVAULT Flask app instance using TestingConfig."""
    application = create_app(
        "testing",
        config_overrides={
            "DOCUMENT_STORAGE_DIR": str(tmp_path / "private_storage" / "documents"),
            "PROFILE_PHOTO_STORAGE_DIR": str(tmp_path / "private_storage" / "profile_photos"),
        },
    )
    with application.app_context():
        db.create_all()
    yield application
    with application.app_context():
        db.session.remove()
        db.drop_all()


@pytest.fixture()
def client(app):
    """Provide a Flask test client bound to the isolated test app."""
    return app.test_client()
