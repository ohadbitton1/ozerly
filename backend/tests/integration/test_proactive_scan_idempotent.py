"""Idempotency coverage for Phase 4 proactive scan reconciliation."""

from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

from app.services import proactive_service


def _no_existing_schedule_result():
    result = MagicMock()
    result.scalar_one_or_none.return_value = None
    return result


def _existing_schedule_result(row):
    result = MagicMock()
    result.scalar_one_or_none.return_value = row
    return result


async def test_reconcile_schedule_creates_one_pending_row_for_new_key():
    """First scan creates a schedule row keyed by (obligation_id, event_type)."""
    db = MagicMock()
    db.execute = AsyncMock(return_value=_no_existing_schedule_result())
    db.add = MagicMock()

    obligation_id = uuid4()
    scheduled_for = datetime(2026, 8, 1, 8, tzinfo=timezone.utc)

    await proactive_service._reconcile_schedule(
        db=db,
        user_id="user-A",
        obligation_id=obligation_id,
        document_id="doc-1",
        event_type="deadline_30d",
        scheduled_for=scheduled_for,
        now_utc=datetime(2026, 1, 1, tzinfo=timezone.utc),
        payload_snapshot={"obligation_id": str(obligation_id)},
    )

    db.add.assert_called_once()
    row = db.add.call_args.args[0]
    assert row.obligation_id == obligation_id
    assert row.event_type == "deadline_30d"
    assert row.dispatch_status == "pending"


async def test_reconcile_schedule_second_scan_is_noop_for_same_pending_row():
    """Second scan with the same schedule does not add a duplicate row."""
    scheduled_for = datetime(2026, 8, 1, 8, tzinfo=timezone.utc)
    existing = SimpleNamespace(
        dispatched_at=None,
        dispatch_status="pending",
        scheduled_for=scheduled_for,
        payload_snapshot={"existing": True},
        updated_at=None,
    )
    db = MagicMock()
    db.execute = AsyncMock(return_value=_existing_schedule_result(existing))
    db.add = MagicMock()

    await proactive_service._reconcile_schedule(
        db=db,
        user_id="user-A",
        obligation_id=uuid4(),
        document_id="doc-1",
        event_type="deadline_30d",
        scheduled_for=scheduled_for,
        now_utc=datetime(2026, 1, 1, tzinfo=timezone.utc),
        payload_snapshot={"replacement": True},
    )

    db.add.assert_not_called()
    assert existing.payload_snapshot == {"existing": True}


async def test_reconcile_schedule_updates_pending_row_when_deadline_moves():
    """A moved deadline updates pending rows but preserves already-dispatched rows."""
    old_time = datetime(2026, 8, 1, 8, tzinfo=timezone.utc)
    new_time = datetime(2026, 8, 5, 8, tzinfo=timezone.utc)
    existing = SimpleNamespace(
        dispatched_at=None,
        dispatch_status="pending",
        scheduled_for=old_time,
        payload_snapshot={"old": True},
        updated_at=None,
    )
    db = MagicMock()
    db.execute = AsyncMock(return_value=_existing_schedule_result(existing))
    db.add = MagicMock()

    await proactive_service._reconcile_schedule(
        db=db,
        user_id="user-A",
        obligation_id=uuid4(),
        document_id="doc-1",
        event_type="deadline_7d",
        scheduled_for=new_time,
        now_utc=datetime(2026, 1, 1, tzinfo=timezone.utc),
        payload_snapshot={"new": True},
    )

    db.add.assert_called_once_with(existing)
    assert existing.scheduled_for == new_time
    assert existing.payload_snapshot == {"new": True}


async def test_reconcile_schedule_suppresses_past_deadline_at_creation():
    """Past schedules are recorded as suppressed, never pending."""
    db = MagicMock()
    db.execute = AsyncMock(return_value=_no_existing_schedule_result())
    db.add = MagicMock()

    await proactive_service._reconcile_schedule(
        db=db,
        user_id="user-A",
        obligation_id=uuid4(),
        document_id="doc-1",
        event_type="deadline_1d",
        scheduled_for=datetime(2026, 1, 1, 8, tzinfo=timezone.utc),
        now_utc=datetime(2026, 1, 2, tzinfo=timezone.utc),
        payload_snapshot={},
    )

    row = db.add.call_args.args[0]
    assert row.dispatch_status == "suppressed"
    assert row.suppressed_reason == "deadline_in_past_at_creation"
