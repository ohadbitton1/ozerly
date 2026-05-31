from __future__ import annotations

from datetime import date
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

from app.models.db import Document, Obligation
from app.services import action_service
from app.services.citation_validator import ValidatedCitation
from app.services.grounded_generator import ActionDraftResult, TechnicalUnavailable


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


def _db_with(doc, obligation=None):
    db = MagicMock()
    db.execute = AsyncMock(
        side_effect=[
            _result_scalar_one_or_none(doc),
            _result_scalar_one_or_none(obligation),
        ]
    )
    return db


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


async def _patch_success_dependencies(monkeypatch, *, evidence=None, draft=None, citations=None):
    async def fake_retriever(**kwargs):
        assert kwargs["user_id"] == "user-A"
        assert kwargs["scoped_document_id"] == "doc-A"
        return _FakeRetriever()

    monkeypatch.setattr(action_service.retrieval_service, "build_hybrid_retriever", fake_retriever)
    monkeypatch.setattr(
        action_service.evidence_filter,
        "filter_nodes",
        lambda **kwargs: [_source_node()] if evidence is None else evidence,
    )

    async def fake_generate_action(**kwargs):
        return draft or ActionDraftResult(
            draft_text="Dear ...",
            supporting_chunk_ids=["c1"],
            refusal_reason=None,
            model_version="gpt-4o-mini",
        )

    monkeypatch.setattr(action_service.grounded_generator, "generate_action", fake_generate_action)
    monkeypatch.setattr(
        action_service.citation_validator,
        "validate",
        lambda **kwargs: citations
        if citations is not None
        else [
            ValidatedCitation(
                chunk_id="c1",
                document_id="doc-A",
                document_name="Lease.pdf",
                page_number=2,
            )
        ],
    )


async def test_calendar_action_short_circuits_llm(monkeypatch):
    doc = _doc()
    obligation = _obligation()
    db = _db_with(doc, obligation)

    async def fail_generate_action(**kwargs):
        raise AssertionError("calendar must not call LLM")

    monkeypatch.setattr(action_service.grounded_generator, "generate_action", fail_generate_action)

    response = await action_service.generate(
        user_id="user-A",
        db=db,
        document_id="doc-A",
        obligation_id=str(obligation.id),
        action_type="calendar",
    )

    assert response.response_state == "success"
    assert response.calendar_event is not None
    assert response.calendar_event.title == obligation.action_prompt
    assert response.calendar_event.begin_time_ms > 0
    assert "Source: ozerly://documents/" in response.calendar_event.description


async def test_email_action_with_evidence_returns_success(monkeypatch):
    doc = _doc()
    obligation = _obligation()
    db = _db_with(doc, obligation)
    await _patch_success_dependencies(monkeypatch)

    response = await action_service.generate(
        user_id="user-A",
        db=db,
        document_id="doc-A",
        obligation_id=str(obligation.id),
        action_type="email",
    )

    assert response.response_state == "success"
    assert response.draft_text == "Dear ..."
    assert len(response.citations) >= 1


async def test_email_action_with_no_evidence_returns_no_result(monkeypatch):
    doc = _doc()
    obligation = _obligation()
    db = _db_with(doc, obligation)
    await _patch_success_dependencies(monkeypatch, evidence=[])

    response = await action_service.generate(
        user_id="user-A",
        db=db,
        document_id="doc-A",
        obligation_id=str(obligation.id),
        action_type="email",
    )

    assert response.response_state == "no_result"
    assert response.refusal_reason == action_service.REFUSAL_COPY


async def test_action_with_llm_refusal_returns_no_result(monkeypatch):
    doc = _doc()
    obligation = _obligation()
    db = _db_with(doc, obligation)
    await _patch_success_dependencies(
        monkeypatch,
        draft=ActionDraftResult(
            draft_text="",
            supporting_chunk_ids=[],
            refusal_reason="missing recipient address",
            model_version="gpt-4o-mini",
        ),
    )

    response = await action_service.generate(
        user_id="user-A",
        db=db,
        document_id="doc-A",
        obligation_id=str(obligation.id),
        action_type="email",
    )

    assert response.response_state == "no_result"
    assert "missing recipient address" in (response.refusal_reason or "")


async def test_action_with_technical_unavailable_returns_503_copy(monkeypatch):
    doc = _doc()
    obligation = _obligation()
    db = _db_with(doc, obligation)
    await _patch_success_dependencies(monkeypatch)

    async def fail_generate_action(**kwargs):
        raise TechnicalUnavailable("provider down")

    monkeypatch.setattr(action_service.grounded_generator, "generate_action", fail_generate_action)

    response = await action_service.generate(
        user_id="user-A",
        db=db,
        document_id="doc-A",
        obligation_id=str(obligation.id),
        action_type="email",
    )

    assert response.response_state == "technical_unavailable"
    assert response.refusal_reason == action_service.UNAVAILABLE_COPY


async def test_action_filters_by_user_id():
    db = MagicMock()
    db.execute = AsyncMock(return_value=_result_scalar_one_or_none(None))

    response = await action_service.generate(
        user_id="user-A",
        db=db,
        document_id="doc-B",
        obligation_id=str(uuid4()),
        action_type="email",
    )

    assert response.response_state == "no_result"
    assert response.refusal_reason == "Document not found in your vault."
    compiled = db.execute.await_args.args[0].compile()
    assert "user_id" in str(compiled)
    assert "user-A" in compiled.params.values()
