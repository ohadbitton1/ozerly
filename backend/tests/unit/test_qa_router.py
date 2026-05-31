"""Router contract tests for Phase 3 Q&A and admin endpoints."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.core.auth import get_current_uid
from app.core.config import settings
from app.core.database import get_db_session
from app.main import app
from app.services.qa_service import QAResponse


# See note in test_admin_router.py — monkeypatched per-test so we never compare
# against whatever ADMIN_TOKEN happens to be in the developer's local .env.
TEST_ADMIN_TOKEN = "test-admin-token-secret-9876"
VALID_TOKEN = TEST_ADMIN_TOKEN
TEST_UID = "test-user-uid-001"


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


def test_qa_ask_missing_authorization_returns_401():
    """QA-01: POST /api/v1/qa/ask requires Firebase bearer auth."""
    with TestClient(app) as client:
        response = client.post("/api/v1/qa/ask", json={"query": "When does my lease expire?"})

    assert response.status_code == 401


def test_qa_ask_returns_response_envelope_with_valid_auth():
    """QA-01: valid ask returns QAResponse under data plus meta request fields."""
    response_model = QAResponse(
        answer_text="Your lease expires on May 31.",
        citations=[],
        confidence_level="high",
        warning_state="none",
        ocr_confidence_min=0.94,
        from_cache=False,
        follow_up_suggestions=[],
        session_id="session-001",
    )

    def override_uid():
        return TEST_UID

    async def override_db():
        yield _mock_db()

    app.dependency_overrides[get_current_uid] = override_uid
    app.dependency_overrides[get_db_session] = override_db
    try:
        with patch("app.api.v1.qa_router.qa_service.ask", new_callable=AsyncMock, return_value=response_model) as ask:
            with TestClient(app) as client:
                response = client.post(
                    "/api/v1/qa/ask",
                    json={"query": "When does my lease expire?", "document_category": "contracts"},
                )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    payload = response.json()
    assert payload["data"]["answer_text"] == "Your lease expires on May 31."
    assert "request_id" in payload["meta"]
    assert "timestamp" in payload["meta"]
    ask.assert_awaited_once()
    assert ask.await_args.kwargs["user_id"] == TEST_UID


def test_qa_ask_service_exception_returns_calm_503():
    """NFR-26: LLM or QA service unavailability returns calm HTTP 503 with technical_unavailable payload."""
    def override_uid():
        return TEST_UID

    async def override_db():
        yield _mock_db()

    app.dependency_overrides[get_current_uid] = override_uid
    app.dependency_overrides[get_db_session] = override_db
    try:
        with patch("app.api.v1.qa_router.qa_service.ask", new_callable=AsyncMock, side_effect=RuntimeError("openai down")):
            with TestClient(app) as client:
                response = client.post("/api/v1/qa/ask", json={"query": "What is covered?"})
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 503
    payload = response.json()["detail"]
    assert payload["data"]["response_state"] == "technical_unavailable"
    assert payload["data"]["answer_text"].startswith("Answers aren't available right now")
    assert payload["data"]["citations"] == []
    assert payload["data"]["confidence_level"] == "none"


def test_qa_ask_technical_unavailable_classified_separately():
    """A grounded_generator.TechnicalUnavailable should also surface as 503 with the classified payload."""
    from app.services.grounded_generator import TechnicalUnavailable

    def override_uid():
        return TEST_UID

    async def override_db():
        yield _mock_db()

    app.dependency_overrides[get_current_uid] = override_uid
    app.dependency_overrides[get_db_session] = override_db
    try:
        with patch(
            "app.api.v1.qa_router.qa_service.ask",
            new_callable=AsyncMock,
            side_effect=TechnicalUnavailable("openai timeout"),
        ):
            with TestClient(app) as client:
                response = client.post("/api/v1/qa/ask", json={"query": "What is covered?"})
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 503
    assert response.json()["detail"]["data"]["response_state"] == "technical_unavailable"


def test_admin_sessions_token_gate_is_registered():
    """OPS-01: admin sessions route is registered and protected by X-Admin-Token."""
    with TestClient(app) as client:
        missing = client.get("/api/v1/admin/sessions")
        wrong = client.get("/api/v1/admin/sessions", headers={"X-Admin-Token": "wrong"})

    assert missing.status_code in (403, 422)
    assert wrong.status_code == 403


def test_admin_sessions_valid_token_returns_envelope():
    """OPS-01: admin sessions route returns an envelope with a valid admin token."""
    with patch("app.api.v1.admin_router.audit_service.list_sessions", new_callable=AsyncMock, return_value=[]):
        with TestClient(app) as client:
            response = client.get("/api/v1/admin/sessions", headers={"X-Admin-Token": VALID_TOKEN})

    assert response.status_code == 200
    payload = response.json()
    assert payload["data"] == []
    assert "request_id" in payload["meta"]
