"""Integration tests for qa_sessions append-only audit writes.

Requirements: OPS-01
Security: Audit log tamper resistance - no UPDATE/DELETE paths exist at app layer.
"""

from unittest.mock import AsyncMock, MagicMock

from sqlalchemy.sql import Select

from app.models.db import QAIncident, QASession
from app.services import audit_service


async def test_qa_session_inserted_after_each_answer():
    """OPS-01: audit_service.insert_session() appends a QASession row."""
    mock_db = MagicMock()
    mock_db.add = MagicMock()
    mock_db.flush = AsyncMock()
    mock_db.commit = AsyncMock()

    session_data = {
        "session_id": "sess-001",
        "user_id": "user-001",
        "query": "When does my lease expire?",
        "retrieved_passage_ids": ["chunk-1"],
        "answer_text": "Your lease expires on Dec 31.",
        "model_version": "gpt-4o-mini",
        "prompt_version": "v1",
        "confidence_flag": False,
        "warning_state": "none",
        "ocr_confidence_min": 0.9,
        "from_cache": False,
    }

    await audit_service.insert_session(mock_db, session_data)

    mock_db.add.assert_called_once()
    call_arg = mock_db.add.call_args[0][0]
    assert isinstance(call_arg, QASession)
    assert call_arg.session_id == "sess-001"
    assert call_arg.user_id == "user-001"
    mock_db.flush.assert_awaited_once()
    # audit_service.insert_session intentionally does NOT commit — the caller
    # (get_db_session dependency / router) owns the transaction boundary, so the
    # service layer can stay append-only without spanning transactions.
    mock_db.commit.assert_not_awaited()


async def test_qa_session_inserted_even_on_cache_hit():
    """OPS-01: cache-hit audit records preserve from_cache=True."""
    mock_db = MagicMock()
    mock_db.add = MagicMock()
    mock_db.flush = AsyncMock()
    mock_db.commit = AsyncMock()

    session_data = {
        "session_id": "sess-cache",
        "user_id": "user-001",
        "query": "What is my deductible?",
        "retrieved_passage_ids": [],
        "answer_text": "Your deductible is $500.",
        "model_version": "gpt-4o-mini",
        "prompt_version": "v1",
        "confidence_flag": False,
        "warning_state": "none",
        "ocr_confidence_min": 0.88,
        "from_cache": True,
    }

    await audit_service.insert_session(mock_db, session_data)

    entry = mock_db.add.call_args[0][0]
    assert isinstance(entry, QASession)
    assert entry.from_cache is True


async def test_qa_incident_inserted_with_append_only_pattern():
    """OPS-04: audit_service.insert_incident() appends a QAIncident row."""
    mock_db = MagicMock()
    mock_db.add = MagicMock()
    mock_db.flush = AsyncMock()
    mock_db.commit = AsyncMock()

    incident_data = {
        "session_id": "sess-001",
        "category": "faithfulness",
        "description": "Answer returned without sources",
        "severity": "high",
        "created_by": "system-auto",
    }

    await audit_service.insert_incident(mock_db, incident_data)

    mock_db.add.assert_called_once()
    call_arg = mock_db.add.call_args[0][0]
    assert isinstance(call_arg, QAIncident)
    assert call_arg.session_id == "sess-001"
    mock_db.flush.assert_awaited_once()
    # Same contract as insert_session — service flushes but the caller commits.
    mock_db.commit.assert_not_awaited()


async def test_no_update_or_delete_path_in_audit_service():
    """T-03-11: audit_service has no db.execute UPDATE or DELETE statements."""
    import inspect

    source = inspect.getsource(audit_service)

    assert ".execute(update(" not in source
    assert ".execute(delete(" not in source
    assert ".execute(_sa_update" not in source
    assert ".execute(_sa_delete" not in source


async def test_list_sessions_executes_select_on_qa_sessions():
    """OPS-01: list_sessions() reads qa_sessions with a SELECT."""
    mock_db = MagicMock()
    result = MagicMock()
    result.scalars.return_value.all.return_value = []
    mock_db.execute = AsyncMock(return_value=result)

    rows = await audit_service.list_sessions(mock_db, limit=25, offset=10)

    assert rows == []
    statement = mock_db.execute.call_args[0][0]
    assert isinstance(statement, Select)
    assert "qa_sessions" in str(statement)


async def test_list_incidents_executes_select_on_qa_incidents():
    """OPS-04: list_incidents() reads qa_incidents with a SELECT."""
    mock_db = MagicMock()
    result = MagicMock()
    result.scalars.return_value.all.return_value = []
    mock_db.execute = AsyncMock(return_value=result)

    rows = await audit_service.list_incidents(mock_db, limit=25, offset=10)

    assert rows == []
    statement = mock_db.execute.call_args[0][0]
    assert isinstance(statement, Select)
    assert "qa_incidents" in str(statement)
