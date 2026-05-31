"""POST /api/v1/users idempotency + KMS-optional provisioning.

The client calls this on every sign-up, sign-in, and cold start, so it must be
safe to repeat and must not hard-depend on Cloud KMS in environments where the
KMS API is disabled (local UAT).
"""
from __future__ import annotations

from datetime import datetime
from unittest.mock import AsyncMock, MagicMock

from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError

from app.api.v1 import users_router
from app.core.auth import get_current_uid
from app.core.config import settings
from app.core.database import get_db_session
from app.main import app
from app.models.db import User

UID = "user-sync-001"


def _override_uid():
    async def _u():
        return UID

    return _u


def _override_db(db):
    async def _gen():
        yield db

    return _gen


def _existing_user() -> User:
    return User(id=UID, email="a@b.com", kms_key_name=None, created_at=datetime.utcnow())


def _post(db):
    app.dependency_overrides[get_current_uid] = _override_uid()
    app.dependency_overrides[get_db_session] = _override_db(db)
    try:
        with TestClient(app) as client:
            return client.post("/api/v1/users", json={"email": "a@b.com"})
    finally:
        app.dependency_overrides.clear()


def test_new_user_kms_disabled_returns_201_and_skips_kms(monkeypatch):
    monkeypatch.setattr(settings, "kms_enabled", False)
    create_key = MagicMock()
    monkeypatch.setattr(users_router, "create_user_key", create_key)
    monkeypatch.setattr(users_router, "create_user_collection", AsyncMock())

    db = MagicMock()
    db.get = AsyncMock(return_value=None)
    db.add = MagicMock()
    db.commit = AsyncMock()
    db.refresh = AsyncMock()

    resp = _post(db)

    assert resp.status_code == 201
    create_key.assert_not_called()
    db.add.assert_called_once()
    assert db.add.call_args.args[0].kms_key_name is None
    assert resp.json()["data"]["id"] == UID


def test_existing_user_returns_200_without_reprovisioning(monkeypatch):
    create_key = MagicMock()
    collection = AsyncMock()
    monkeypatch.setattr(users_router, "create_user_key", create_key)
    monkeypatch.setattr(users_router, "create_user_collection", collection)

    db = MagicMock()
    db.get = AsyncMock(return_value=_existing_user())
    db.add = MagicMock()
    db.commit = AsyncMock()

    resp = _post(db)

    assert resp.status_code == 200
    create_key.assert_not_called()
    collection.assert_not_called()
    db.add.assert_not_called()
    db.commit.assert_not_called()
    assert resp.json()["data"]["id"] == UID


def test_new_user_kms_enabled_provisions_key(monkeypatch):
    monkeypatch.setattr(settings, "kms_enabled", True)
    create_key = MagicMock(
        return_value="projects/p/locations/l/keyRings/ozerly-users/cryptoKeys/user-x"
    )
    monkeypatch.setattr(users_router, "create_user_key", create_key)
    monkeypatch.setattr(users_router, "create_user_collection", AsyncMock())

    db = MagicMock()
    db.get = AsyncMock(return_value=None)
    db.add = MagicMock()
    db.commit = AsyncMock()
    db.refresh = AsyncMock()

    resp = _post(db)

    assert resp.status_code == 201
    create_key.assert_called_once_with(UID)
    assert db.add.call_args.args[0].kms_key_name.endswith("user-x")


def test_concurrent_insert_race_returns_existing_200(monkeypatch):
    monkeypatch.setattr(settings, "kms_enabled", False)
    monkeypatch.setattr(users_router, "create_user_key", MagicMock())
    monkeypatch.setattr(users_router, "create_user_collection", AsyncMock())

    db = MagicMock()
    # First lookup misses (we attempt insert); after IntegrityError the row exists.
    db.get = AsyncMock(side_effect=[None, _existing_user()])
    db.add = MagicMock()
    db.commit = AsyncMock(side_effect=IntegrityError("INSERT", {}, Exception("dup")))
    db.refresh = AsyncMock()
    db.rollback = AsyncMock()

    resp = _post(db)

    assert resp.status_code == 200
    db.rollback.assert_awaited_once()
    assert resp.json()["data"]["id"] == UID
