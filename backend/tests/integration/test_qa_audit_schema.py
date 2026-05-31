"""Audit-insert + startup schema sanity tests (Phase 3 UAT follow-up).

Two responsibilities:

1. `app.core.schema_check.assert_qa_sessions_schema` must raise a clear
   RuntimeError when `qa_sessions` is missing Phase 3 audit columns and must
   succeed once those columns exist. Exercised against an in-memory SQLite DB
   so we don't depend on a live Postgres.

2. `qa_service`'s audit pipeline must re-raise instead of swallowing when
   `settings.audit_strict_mode` is True. Tests that need this set the flag
   per-test via monkeypatch — the global conftest does NOT change it.
"""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app.core.schema_check import assert_qa_sessions_schema
from app.services import qa_service
from app.services.grounded_generator import LLMAnswer


async def _make_qa_sessions(engine, *, include_phase3: bool) -> None:
    """Create a minimal qa_sessions table for schema-check testing."""
    columns = [
        "id TEXT PRIMARY KEY",
        "session_id TEXT",
        "user_id TEXT",
        "query TEXT",
        "answer_text TEXT",
    ]
    if include_phase3:
        columns += [
            "scoped_document_id TEXT",
            "validated_passage_ids TEXT",
            "answerability TEXT",
            "response_state TEXT",
            "intent TEXT",
        ]
    ddl = f"CREATE TABLE qa_sessions ({', '.join(columns)})"
    async with engine.begin() as conn:
        await conn.execute(text(ddl))


async def test_schema_check_raises_when_table_missing():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    try:
        with pytest.raises(RuntimeError, match="qa_sessions table is missing"):
            await assert_qa_sessions_schema(engine)
    finally:
        await engine.dispose()


async def test_schema_check_raises_when_phase3_columns_missing():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    try:
        await _make_qa_sessions(engine, include_phase3=False)
        with pytest.raises(RuntimeError, match="alembic upgrade head"):
            await assert_qa_sessions_schema(engine)
    finally:
        await engine.dispose()


async def test_schema_check_passes_after_phase3_columns_present():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    try:
        await _make_qa_sessions(engine, include_phase3=True)
        # No exception
        await assert_qa_sessions_schema(engine)
    finally:
        await engine.dispose()


# ---------------------------------------------------------------------------
# Strict-mode opt-in: audit insert failures must re-raise when flag is on.
# ---------------------------------------------------------------------------


def _db_for_qa_pipeline() -> MagicMock:
    """Pipeline mock that returns one matching document for citation lookup."""
    user_result = MagicMock()
    user_result.scalar_one_or_none.return_value = SimpleNamespace(vault_version=1)
    docs_result = MagicMock()
    docs_result.scalars.return_value.all.return_value = [
        SimpleNamespace(id="doc-1", display_name="example.pdf")
    ]
    db = MagicMock()
    db.execute = AsyncMock(side_effect=[user_result, docs_result, docs_result, docs_result])
    db.add = MagicMock()
    db.flush = AsyncMock()
    db.commit = AsyncMock()
    return db


def _success_llm_answer() -> LLMAnswer:
    return LLMAnswer(
        intent="fact_lookup",
        answerability="answerable",
        answer_text="The premium is CHF 100.",
        supporting_chunk_ids=["chunk-1"],
        is_complete_list=True,
    )


def _evidence_node():
    return SimpleNamespace(
        score=0.9,
        node=SimpleNamespace(
            node_id="chunk-1",
            text="The monthly premium is CHF 100.",
            metadata={
                "document_id": "doc-1",
                "document_name": "example.pdf",
                "document_category": "insurance",
                "page_number": 1,
                "ocr_confidence": 1.0,
                "source_type": "chunk",
            },
        ),
    )


async def test_audit_insert_failure_is_swallowed_by_default(monkeypatch):
    """Default mode preserves response delivery even if audit write fails."""
    monkeypatch.setattr(qa_service.settings, "audit_strict_mode", False)
    retriever = MagicMock()
    retriever.aretrieve = AsyncMock(return_value=[_evidence_node()])

    with patch.object(qa_service, "cache_get", new_callable=AsyncMock, return_value=None), \
         patch.object(qa_service, "cache_set", new_callable=AsyncMock), \
         patch.object(qa_service, "_execute_cache_set", new_callable=AsyncMock), \
         patch.object(
             qa_service.retrieval_service, "build_hybrid_retriever",
             new_callable=AsyncMock, return_value=retriever,
         ), \
         patch.object(
             qa_service.grounded_generator, "generate",
             new_callable=AsyncMock, return_value=_success_llm_answer(),
         ), \
         patch.object(
             qa_service.audit_service, "insert_session",
             new_callable=AsyncMock, side_effect=RuntimeError("simulated column missing"),
         ), \
         patch.object(
             qa_service, "_generate_follow_up_suggestions",
             new_callable=AsyncMock, return_value=[],
         ):
        response = await qa_service.ask("user-1", "What is the premium?", _db_for_qa_pipeline())

    assert response.response_state == "success"


async def test_audit_insert_failure_raises_in_strict_mode(monkeypatch):
    """audit_strict_mode=True surfaces audit failures so schema drift is caught."""
    monkeypatch.setattr(qa_service.settings, "audit_strict_mode", True)
    retriever = MagicMock()
    retriever.aretrieve = AsyncMock(return_value=[_evidence_node()])

    with patch.object(qa_service, "cache_get", new_callable=AsyncMock, return_value=None), \
         patch.object(qa_service, "cache_set", new_callable=AsyncMock), \
         patch.object(qa_service, "_execute_cache_set", new_callable=AsyncMock), \
         patch.object(
             qa_service.retrieval_service, "build_hybrid_retriever",
             new_callable=AsyncMock, return_value=retriever,
         ), \
         patch.object(
             qa_service.grounded_generator, "generate",
             new_callable=AsyncMock, return_value=_success_llm_answer(),
         ), \
         patch.object(
             qa_service.audit_service, "insert_session",
             new_callable=AsyncMock, side_effect=RuntimeError("simulated column missing"),
         ), \
         patch.object(
             qa_service, "_generate_follow_up_suggestions",
             new_callable=AsyncMock, return_value=[],
         ):
        with pytest.raises(RuntimeError, match="simulated column missing"):
            await qa_service.ask("user-1", "What is the premium?", _db_for_qa_pipeline())
