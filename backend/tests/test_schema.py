"""Schema and ORM constraint tests for the six TRUSTVAULT database tables."""

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models import (
    ALLOWED_AUDIT_ACTIONS,
    GENESIS_AUDIT_HASH,
    AuditChainState,
    AuditLog,
    Document,
    Share,
    User,
    UserSession,
)


def _create_user(email: str, name: str = "Test User") -> User:
    user = User(name=name, email=email, password_hash="hashed-password", role="user")
    db.session.add(user)
    db.session.flush()
    return user


def _create_document(owner: User, suffix: str = "1") -> Document:
    document = Document(
        owner_id=owner.id,
        original_name=f"secret-{suffix}.pdf",
        storage_path=f"vault/u{owner.id}/doc-{suffix}.enc",
        mime_type="application/pdf",
        size_bytes=1024,
        checksum_sha256="a" * 64,
    )
    db.session.add(document)
    db.session.flush()
    return document


def test_all_six_tables_created(app):
    """All six required TRUSTVAULT tables exist in metadata and in the test DB."""
    expected_tables = {
        "users",
        "sessions",
        "documents",
        "shares",
        "audit_logs",
        "audit_chain_state",
    }
    assert expected_tables.issubset(set(db.metadata.tables.keys()))

    with app.app_context():
        inspector = inspect(db.engine)
        assert expected_tables.issubset(set(inspector.get_table_names()))


def test_share_unique_active_and_re_share_after_revoke(app):
    """Duplicate active shares fail, while revoked shares allow a new active share."""
    with app.app_context():
        owner = _create_user("owner@example.com", "Owner")
        recipient = _create_user("recipient@example.com", "Recipient")
        document = _create_document(owner)

        first_share = Share(
            document_id=document.id,
            owner_id=owner.id,
            shared_with_user_id=recipient.id,
            permission="view",
        )
        db.session.add(first_share)
        db.session.commit()

        duplicate_active = Share(
            document_id=document.id,
            owner_id=owner.id,
            shared_with_user_id=recipient.id,
            permission="download",
        )
        db.session.add(duplicate_active)
        with pytest.raises(IntegrityError):
            db.session.commit()
        db.session.rollback()

        persisted_first = db.session.get(Share, first_share.id)
        persisted_first.revoked_at = datetime.now(timezone.utc)
        db.session.commit()

        second_share = Share(
            document_id=document.id,
            owner_id=owner.id,
            shared_with_user_id=recipient.id,
            permission="download",
        )
        db.session.add(second_share)
        db.session.commit()

        all_shares = Share.query.filter_by(
            document_id=document.id,
            shared_with_user_id=recipient.id,
        ).all()
        assert len(all_shares) == 2
        assert sum(1 for item in all_shares if item.revoked_at is None) == 1
        assert sum(1 for item in all_shares if item.revoked_at is not None) == 1


def test_audit_log_allowed_actions_nullable_fks_and_invalid_action(app):
    """AuditLog accepts all 7 canonical actions, nullable FKs, and rejects invalid actions."""
    with app.app_context():
        prev_hash = GENESIS_AUDIT_HASH
        for idx, action in enumerate(ALLOWED_AUDIT_ACTIONS, start=1):
            entry = AuditLog(
                actor_id=None,
                action=action,
                document_id=None,
                event_metadata={"index": idx, "action": action},
                previous_hash=prev_hash,
                current_hash=f"{idx:064x}",
            )
            db.session.add(entry)
            prev_hash = entry.current_hash
        db.session.commit()

        assert AuditLog.query.count() == 7

        invalid_entry = AuditLog(
            actor_id=None,
            action="invalid_action",
            document_id=None,
            event_metadata={"reason": "test"},
            previous_hash=prev_hash,
            current_hash="f" * 64,
        )
        db.session.add(invalid_entry)
        with pytest.raises(IntegrityError):
            db.session.commit()
        db.session.rollback()


def test_audit_chain_state_stores_genesis_hash(app):
    """AuditChainState persists the initial 64-char genesis hash."""
    with app.app_context():
        state = AuditChainState(last_hash=GENESIS_AUDIT_HASH)
        db.session.add(state)
        db.session.commit()

        persisted = db.session.get(AuditChainState, state.id)
        assert persisted is not None
        assert persisted.last_hash == "0" * 64
        assert len(persisted.last_hash) == 64


def test_database_connectivity_and_health_route(app, client):
    """Database engine executes queries and /api/health/db reports connected."""
    with app.app_context():
        assert db.session.execute(text("SELECT 1")).scalar() == 1

    resp = client.get("/api/health/db")
    assert resp.status_code == 200
    payload = resp.get_json()
    assert payload["status"] == "success"
    assert payload["data"]["database"] == "connected"


def test_all_orm_model_relationships(app):
    """All six ORM models navigate bidirectional relationships cleanly."""
    with app.app_context():
        owner = _create_user("alice@example.com", "Alice")
        recipient = _create_user("bob@example.com", "Bob")
        now = datetime.now(timezone.utc)

        session = UserSession(
            user_id=owner.id,
            token_hash="tok-" + ("a" * 60),
            csrf_token_hash="csrf-" + ("b" * 59),
            created_at=now,
            expires_at=now + timedelta(hours=24),
            last_seen_at=now,
        )
        db.session.add(session)

        document = _create_document(owner, suffix="rel")
        share = Share(
            document_id=document.id,
            owner_id=owner.id,
            shared_with_user_id=recipient.id,
            permission="view",
        )
        db.session.add(share)

        audit = AuditLog(
            actor_id=owner.id,
            action="share",
            document_id=document.id,
            event_metadata={"shared_with": recipient.id, "permission": "view"},
            previous_hash=GENESIS_AUDIT_HASH,
            current_hash="1" * 64,
        )
        db.session.add(audit)
        db.session.commit()

        assert session.is_valid() is True
        assert session.user.id == owner.id
        assert owner.sessions.count() == 1
        assert owner.documents.count() == 1
        assert document.owner.id == owner.id
        assert document.shares.count() == 1
        assert share.document.id == document.id
        assert share.owner.id == owner.id
        assert share.recipient.id == recipient.id
        assert owner.owned_shares.count() == 1
        assert recipient.received_shares.count() == 1
        assert owner.audit_logs.count() == 1
        assert document.audit_logs.count() == 1
        assert audit.actor.id == owner.id
        assert audit.document.id == document.id
        assert audit.event_metadata["permission"] == "view"
