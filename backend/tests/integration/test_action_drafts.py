from __future__ import annotations

from datetime import date
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import UUID, uuid4

from fastapi.testclient import TestClient

from app.core.auth import get_current_uid
from app.core.database import get_db_session
from app.main import app
from app.models.db import Document, Obligation
from app.services import action_service
from app.services.citation_validator import ValidatedCitation
from app.services.grounded_generator import ActionDraftResult


def _result_scalar_one_or_none(value):
    result = MagicMock()
    result.scalar_one_or_none.return_value = value
    return result


def _doc(*, user_id: str = "user-A", document_id: str = "doc-A") -> Document:
    return Document(
        id=document_id,
        user_id=user_id,
        display_name="Lease.pdf",
        original_filename="Lease.pdf",
        content_type="application/pdf",
        file_extension="pdf",
        processing_status="ready",
    )


def _obligation(*, user_id: str = "user-A", document_id: str = "doc-A") -> Obligation:
    return Obligation(
        id=uuid4(),
        user_id=user_id,
        document_id=document_id,
        obligation_type="lease_notice",
        source_field_name="lease_end_date",
        source_field_value="2026-09-01",
        source_page_number=2,
        base_date=date(2026, 9, 1),
        rule_applied="lease_end_minus_notice",
        rule_explanation="lease end date minus 60 days",
        calculated_deadline=date(2026, 7, 3),
        display_date=date(2026, 7, 3),
        confidence="high",
        action_prompt="Give notice by July 3",
        urgency_rank=1.0,
    )


def _source_node():
    node = SimpleNamespace(
        node_id="c1",
        text="Tenant may terminate the lease with 60 days notice.",
        metadata={
            "document_id": "doc-A",
            "document_name": "Lease.pdf",
            "page_number": 2,
            "source_type": "chunk",
        },
    )
    return SimpleNamespace(node=node, score=1.0)


class _FakeRetriever:
    async def aretrieve(self, query: str):
        assert query
        return [_source_node()]


def _db_with(doc, obligation=None):
    db = MagicMock()
    db.execute = AsyncMock(
        side_effect=[
            _result_scalar_one_or_none(doc),
            _result_scalar_one_or_none(obligation),
        ]
    )
    return db


async def _override_uid_a():
    return "user-A"


def _override_db(db):
    async def override():
        yield db

    return override


def _install_success_pipeline(monkeypatch):
    async def fake_retriever(**kwargs):
        assert kwargs["user_id"] == "user-A"
        assert kwargs["scoped_document_id"] == "doc-A"
        return _FakeRetriever()

    async def fake_generate_action(**kwargs):
        return ActionDraftResult(
            draft_text="Dear landlord,\n\nPlease accept my notice.",
            supporting_chunk_ids=["c1"],
            refusal_reason=None,
            model_version="gpt-4o-mini",
        )

    monkeypatch.setattr(action_service.retrieval_service, "build_hybrid_retriever", fake_retriever)
    monkeypatch.setattr(
        action_service.evidence_filter,
        "filter_nodes",
        lambda **kwargs: [_source_node()],
    )
    monkeypatch.setattr(action_service.grounded_generator, "generate_action", fake_generate_action)
    monkeypatch.setattr(
        action_service.citation_validator,
        "validate",
        lambda **kwargs: [
            ValidatedCitation(
                chunk_id="c1",
                document_id="doc-A",
                document_name="Lease.pdf",
                page_number=2,
            )
        ],
    )


def _post_with_overrides(path: str, body: dict, db):
    app.dependency_overrides[get_current_uid] = _override_uid_a
    app.dependency_overrides[get_db_session] = _override_db(db)
    try:
        with TestClient(app) as client:
            return client.post(path, json=body)
    finally:
        app.dependency_overrides.clear()


def test_draft_email_full_path(monkeypatch):
    doc = _doc()
    obligation = _obligation()
    db = _db_with(doc, obligation)
    _install_success_pipeline(monkeypatch)

    response = _post_with_overrides(
        "/api/v1/actions/draft",
        {
            "document_id": doc.id,
            "obligation_id": str(obligation.id),
            "action_type": "email",
        },
        db,
    )

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["response_state"] == "success"
    assert data["draft_text"]
    assert data["citations"]
    assert data["source_document_name"] == doc.display_name


def test_draft_calendar_full_path():
    doc = _doc()
    obligation = _obligation()
    db = _db_with(doc, obligation)

    response = _post_with_overrides(
        "/api/v1/actions/calendar",
        {"document_id": doc.id, "obligation_id": str(obligation.id)},
        db,
    )

    assert response.status_code == 200
    event = response.json()["data"]["calendar_event"]
    assert event["title"] == obligation.action_prompt
    assert isinstance(event["begin_time_ms"], int)
    assert event["begin_time_ms"] > 0


def test_draft_rejects_invalid_action_type():
    response = _post_with_overrides(
        "/api/v1/actions/draft",
        {"document_id": "doc-A", "action_type": "invoice"},
        _db_with(_doc()),
    )

    assert response.status_code == 422


def test_draft_isolation():
    db = MagicMock()
    db.execute = AsyncMock(return_value=_result_scalar_one_or_none(None))

    response = _post_with_overrides(
        "/api/v1/actions/draft",
        {
            "document_id": "doc-B",
            "obligation_id": str(uuid4()),
            "action_type": "email",
        },
        db,
    )

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["response_state"] == "no_result"
    assert data["refusal_reason"] == "Document not found in your vault."


def test_draft_response_envelope_shape(monkeypatch):
    doc = _doc()
    obligation = _obligation()
    db = _db_with(doc, obligation)
    _install_success_pipeline(monkeypatch)

    response = _post_with_overrides(
        "/api/v1/actions/draft",
        {
            "document_id": doc.id,
            "obligation_id": str(obligation.id),
            "action_type": "summary",
        },
        db,
    )

    assert response.status_code == 200
    payload = response.json()
    assert set(payload.keys()) == {"data", "meta"}
    UUID(payload["meta"]["request_id"])


# ---------------------------------------------------------------------------
# POST /api/v1/actions/save — explicit "Save draft" persistence (UAT Test 2).
# The server is the sole authority for linkage, supporting evidence, and
# provenance. The client supplies only its own edited content + references that
# are validated server-side.
# ---------------------------------------------------------------------------


def _db_for_save(doc, obligation=None):
    db = MagicMock()
    db.execute = AsyncMock(
        side_effect=[
            _result_scalar_one_or_none(doc),
            _result_scalar_one_or_none(obligation),
        ]
    )
    db.add = MagicMock()
    db.flush = AsyncMock()
    db.commit = AsyncMock()
    return db


def test_save_draft_persists_calendar_anchor():
    from app.models.db import ActionDraft

    doc = _doc()
    obligation = _obligation()
    db = _db_for_save(doc, obligation)

    response = _post_with_overrides(
        "/api/v1/actions/save",
        {
            "document_id": doc.id,
            "obligation_id": str(obligation.id),
            "action_type": "calendar",
            "generated_text": "Give notice by July 3.",
        },
        db,
    )

    assert response.status_code == 201
    db.add.assert_called_once()
    row = db.add.call_args.args[0]
    assert isinstance(row, ActionDraft)
    assert row.document_id == doc.id
    assert row.obligation_id == obligation.id
    assert row.action_type == "calendar"
    assert row.generated_text == "Give notice by July 3."
    # Supporting evidence is server-derived as the validated obligation anchor.
    assert row.supporting_chunk_ids == [f"obligation:{obligation.id}"]
    # Provenance is server-stamped and flags the user-saved (reviewed) content.
    assert row.model_version == "deterministic"
    assert row.prompt_version == "calendar_v1+user_saved"
    db.commit.assert_awaited()

    data = response.json()["data"]
    assert data["document_id"] == doc.id
    assert data["obligation_id"] == str(obligation.id)
    assert data["action_type"] == "calendar"
    assert data["draft_id"]


def test_save_draft_rejects_obligation_from_other_document():
    # Document resolves, but the obligation does not belong to it -> _load_obligation
    # returns None. The save must be rejected and nothing persisted (points 1 & 2).
    doc = _doc()
    db = _db_for_save(doc, obligation=None)

    response = _post_with_overrides(
        "/api/v1/actions/save",
        {
            "document_id": doc.id,
            "obligation_id": str(uuid4()),
            "action_type": "calendar",
            "generated_text": "Give notice by July 3.",
        },
        db,
    )

    assert response.status_code == 422
    db.add.assert_not_called()
    db.commit.assert_not_awaited()


def test_save_draft_rejects_unowned_document():
    db = MagicMock()
    db.execute = AsyncMock(return_value=_result_scalar_one_or_none(None))
    db.add = MagicMock()
    db.flush = AsyncMock()
    db.commit = AsyncMock()

    response = _post_with_overrides(
        "/api/v1/actions/save",
        {
            "document_id": "doc-B",
            "obligation_id": str(uuid4()),
            "action_type": "calendar",
            "generated_text": "Give notice by July 3.",
        },
        db,
    )

    assert response.status_code == 404
    db.add.assert_not_called()


def test_save_draft_requires_obligation_id():
    response = _post_with_overrides(
        "/api/v1/actions/save",
        {
            "document_id": "doc-A",
            "action_type": "calendar",
            "generated_text": "Give notice by July 3.",
        },
        _db_for_save(_doc(), _obligation()),
    )

    assert response.status_code == 422


def test_save_draft_rejects_empty_text():
    response = _post_with_overrides(
        "/api/v1/actions/save",
        {
            "document_id": "doc-A",
            "obligation_id": str(uuid4()),
            "action_type": "calendar",
            "generated_text": "",
        },
        _db_for_save(_doc(), _obligation()),
    )

    assert response.status_code == 422


def test_save_draft_evidence_and_provenance_are_server_derived():
    # Even when the client smuggles supporting_chunk_ids / model_version into the
    # body, the persisted row ignores them and uses the server-derived anchor +
    # provenance (points 3 & 4). Exercises the LLM-type provenance branch.
    from app.models.db import ActionDraft
    from app.services import grounded_generator

    doc = _doc()
    obligation = _obligation()
    db = _db_for_save(doc, obligation)

    response = _post_with_overrides(
        "/api/v1/actions/save",
        {
            "document_id": doc.id,
            "obligation_id": str(obligation.id),
            "action_type": "email",
            "generated_text": "Dear landlord, ...",
            "supporting_chunk_ids": ["forged:chunk", "another:document:chunk"],
            "model_version": "attacker-model",
            "prompt_version": "attacker-prompt",
        },
        db,
    )

    assert response.status_code == 201
    row = db.add.call_args.args[0]
    assert isinstance(row, ActionDraft)
    assert row.supporting_chunk_ids == [f"obligation:{obligation.id}"]
    assert row.model_version == grounded_generator.MODEL_VERSION
    assert row.prompt_version == "action_draft_v1+user_saved"


def test_save_draft_envelope_shape():
    doc = _doc()
    obligation = _obligation()
    db = _db_for_save(doc, obligation)

    response = _post_with_overrides(
        "/api/v1/actions/save",
        {
            "document_id": doc.id,
            "obligation_id": str(obligation.id),
            "action_type": "calendar",
            "generated_text": "Give notice by July 3.",
        },
        db,
    )

    assert response.status_code == 201
    payload = response.json()
    assert set(payload.keys()) == {"data", "meta"}
    UUID(payload["meta"]["request_id"])
    assert set(payload["data"].keys()) == {
        "draft_id",
        "action_type",
        "document_id",
        "obligation_id",
        "created_at",
    }
