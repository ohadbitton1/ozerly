"""Unit tests for admin_router.py - admin token auth, session/threshold/incident CRUD.

Requirements: OPS-01, OPS-03, OPS-04
Threat: Admin endpoint brute force (T-03-04)
"""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.core.database import get_db_session
from app.main import app

# Test-only admin token. The production validator rejects empty and the literal
# "changeme-admin-token" placeholder, so we monkeypatch settings.admin_token to
# this known value for the duration of each test. Keeps tests hermetic and
# independent of whatever ADMIN_TOKEN is configured in the local .env.
TEST_ADMIN_TOKEN = "test-admin-token-secret-9876"
VALID_TOKEN = TEST_ADMIN_TOKEN


@pytest.fixture(autouse=True)
def _override_admin_token(monkeypatch):
    monkeypatch.setattr(settings, "admin_token", TEST_ADMIN_TOKEN)


def _mock_db():
    db = MagicMock()
    db.execute = AsyncMock()
    db.add = MagicMock()
    db.flush = AsyncMock()
    db.commit = AsyncMock()
    return db


def _override_db(db):
    async def override():
        yield db

    return override


def test_admin_endpoint_rejects_missing_token():
    """T-03-04: GET /api/v1/admin/sessions without X-Admin-Token returns 403."""
    with TestClient(app) as client:
        response = client.get("/api/v1/admin/sessions")

    assert response.status_code == 403


def test_admin_endpoint_rejects_wrong_token():
    """T-03-04: GET /api/v1/admin/sessions with wrong X-Admin-Token returns 403."""
    with TestClient(app) as client:
        response = client.get("/api/v1/admin/sessions", headers={"X-Admin-Token": "wrong-token"})

    assert response.status_code == 403


def test_admin_sessions_list_returns_200_with_valid_token():
    """OPS-01: GET /api/v1/admin/sessions returns 200 with valid X-Admin-Token."""
    db = _mock_db()
    app.dependency_overrides[get_db_session] = _override_db(db)
    try:
        with patch("app.api.v1.admin_router.audit_service.list_sessions", new_callable=AsyncMock, return_value=[]):
            with TestClient(app) as client:
                response = client.get("/api/v1/admin/sessions", headers={"X-Admin-Token": VALID_TOKEN})
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.json()["data"] == []


def test_admin_patch_threshold_updates_category():
    """OPS-03: PATCH /api/v1/admin/thresholds updates low_threshold for a category."""
    result = MagicMock()
    result.scalar_one_or_none.return_value = None
    db = _mock_db()
    db.execute.return_value = result
    app.dependency_overrides[get_db_session] = _override_db(db)
    try:
        with TestClient(app) as client:
            response = client.patch(
                "/api/v1/admin/thresholds",
                headers={"X-Admin-Token": VALID_TOKEN},
                json={"category": "insurance", "low_threshold": 0.35, "high_threshold": 0.70},
            )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.json()["data"]["category"] == "insurance"
    assert response.json()["data"]["low_threshold"] == 0.35
    db.add.assert_called_once()
    db.commit.assert_awaited_once()


def test_admin_post_incident_creates_record():
    """OPS-04: POST /api/v1/admin/incidents creates qa_incidents row."""
    db = _mock_db()
    app.dependency_overrides[get_db_session] = _override_db(db)
    try:
        with patch("app.api.v1.admin_router.audit_service.insert_incident", new_callable=AsyncMock) as insert_incident:
            with TestClient(app) as client:
                response = client.post(
                    "/api/v1/admin/incidents",
                    headers={"X-Admin-Token": VALID_TOKEN},
                    json={
                        "session_id": "sess-001",
                        "category": "faithfulness",
                        "description": "Answer not grounded",
                        "severity": "high",
                        "created_by": "operator@ozerly.app",
                    },
                )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 201
    payload = response.json()["data"]
    assert payload["category"] == "faithfulness"
    assert payload["severity"] == "high"
    insert_incident.assert_awaited_once()
