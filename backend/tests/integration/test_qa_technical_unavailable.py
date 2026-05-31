"""Integration test for technical_unavailable response state (Phase 3 follow-up)."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.core.auth import get_current_uid
from app.core.database import get_db_session
from app.main import app
from app.services import qa_service
from app.services.grounded_generator import TechnicalUnavailable


TEST_UID = "test-user-uid-001"


def _mock_db():
    db = MagicMock()
    db.execute = AsyncMock()
    db.add = MagicMock()
    db.flush = AsyncMock()
    db.commit = AsyncMock()
    return db


def test_openai_failure_returns_technical_unavailable_payload():
    def override_uid():
        return TEST_UID

    async def override_db():
        yield _mock_db()

    app.dependency_overrides[get_current_uid] = override_uid
    app.dependency_overrides[get_db_session] = override_db
    try:
        with patch.object(qa_service, "ask", new_callable=AsyncMock, side_effect=TechnicalUnavailable("openai 503")):
            with TestClient(app) as client:
                response = client.post(
                    "/api/v1/qa/ask",
                    json={"query": "When does my lease expire?"},
                )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 503
    payload = response.json()["detail"]
    assert payload["data"]["response_state"] == "technical_unavailable"
    assert payload["data"]["citations"] == []
    assert payload["data"]["confidence_level"] == "none"
    assert payload["data"]["answer_text"].startswith("Answers aren't available right now")


async def test_qa_service_raises_technical_unavailable_when_generator_fails():
    """When grounded_generator raises TechnicalUnavailable, qa_service.ask re-raises it."""
    db = MagicMock()
    user_result = MagicMock()
    user_result.scalar_one_or_none.return_value = SimpleNamespace(vault_version=1)
    db.execute = AsyncMock(return_value=user_result)
    db.add = MagicMock()
    db.flush = AsyncMock()
    db.commit = AsyncMock()

    node = SimpleNamespace(
        score=0.7,
        node=SimpleNamespace(
            node_id="chunk-1",
            text="Your lease begins on January first.",
            metadata={
                "document_id": "doc-1",
                "document_name": "Lease",
                "page_number": 1,
                "ocr_confidence": 0.9,
                "source_type": "chunk",
            },
        ),
    )
    retriever = MagicMock()
    retriever.aretrieve = AsyncMock(return_value=[node])

    with patch.object(qa_service, "cache_get", new_callable=AsyncMock, return_value=None), \
         patch.object(
             qa_service.retrieval_service,
             "build_hybrid_retriever",
             new_callable=AsyncMock,
             return_value=retriever,
         ), \
         patch.object(
             qa_service.grounded_generator,
             "generate",
             new_callable=AsyncMock,
             side_effect=TechnicalUnavailable("openai down"),
         ), \
         patch.object(qa_service.audit_service, "insert_incident", new_callable=AsyncMock) as incidents:
        with pytest.raises(TechnicalUnavailable):
            await qa_service.ask("user-1", "When does my lease begin?", db)

    incidents.assert_awaited()
    assert incidents.await_args.args[1]["category"] == "technical_unavailable"
