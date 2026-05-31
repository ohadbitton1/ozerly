from datetime import date, datetime, timedelta, timezone
from time import perf_counter
from uuid import uuid4
from unittest.mock import AsyncMock, MagicMock

from app.core.fcm import FcmDispatchResult
from app.models.db import Document, NotificationSchedule, Obligation
from app.services import notification_service


def _result_scalars_all(values):
    scalars = MagicMock()
    scalars.all.return_value = values
    result = MagicMock()
    result.scalars.return_value = scalars
    return result


def _result_scalar_one_or_none(value):
    result = MagicMock()
    result.scalar_one_or_none.return_value = value
    return result


def _schedule(*, obligation_id=None, action_prompt="Give notice", text_marker=None):
    oid = obligation_id or uuid4()
    return NotificationSchedule(
        id=uuid4(),
        user_id="user-001",
        obligation_id=oid,
        document_id="doc-001",
        event_type="deadline_7d",
        scheduled_for=datetime.now(timezone.utc) - timedelta(minutes=1),
        dispatch_status="pending",
        payload_snapshot={
            "event_type": "deadline_7d",
            "obligation_id": str(oid),
            "document_id": "doc-001",
            "document_name": "Lease.pdf",
            "action_prompt": action_prompt,
            "deep_link": f"ozerly://proactive/obligation/{oid}",
            "ignored_text": text_marker,
        },
    )


def _obligation(*, obligation_id, dismissed=False, deleted=False):
    return Obligation(
        id=obligation_id,
        user_id="user-001",
        document_id="doc-001",
        obligation_type="lease_notice",
        source_field_name="lease_end_date",
        source_field_value="2026-09-01",
        base_date=date(2026, 9, 1),
        rule_applied="lease_notice_minus_60d",
        rule_explanation="Give notice 60 days before lease end.",
        calculated_deadline=date(2026, 7, 3),
        display_date=date(2026, 7, 3),
        confidence="high",
        action_prompt="Give notice by July 3",
        urgency_rank=1.0,
        is_dismissed=dismissed,
        deleted_at=datetime.now(timezone.utc) if deleted else None,
    )


async def test_dispatch_due_sends_pending_within_one_second(monkeypatch):
    schedules = [_schedule(), _schedule()]
    side_effects = [_result_scalars_all(schedules)]
    for row in schedules:
        side_effects.extend([
            _result_scalar_one_or_none(_obligation(obligation_id=row.obligation_id)),
            _result_scalars_all(["token-001"]),
        ])

    db = MagicMock()
    db.execute = AsyncMock(side_effect=[MagicMock()] + side_effects)
    db.add = MagicMock()
    db.flush = AsyncMock()

    async def fake_send(**kwargs):
        return FcmDispatchResult(1, 0, ["m1"], [])

    monkeypatch.setattr(notification_service.fcm, "send_multicast_data", fake_send)

    start = perf_counter()
    await notification_service.dispatch_due(db=db)
    elapsed = perf_counter() - start

    assert elapsed < 1.0
    assert all(row.dispatch_status == "dispatched" for row in schedules)
    assert all(row.dispatched_at is not None for row in schedules)


async def test_dispatch_skips_dismissed_obligation(monkeypatch):
    schedule = _schedule()
    db = MagicMock()
    db.execute = AsyncMock(
        side_effect=[
            MagicMock(),
            _result_scalars_all([schedule]),
            _result_scalar_one_or_none(_obligation(obligation_id=schedule.obligation_id, dismissed=True)),
        ]
    )
    db.add = MagicMock()
    db.flush = AsyncMock()
    fake_send = AsyncMock()
    monkeypatch.setattr(notification_service.fcm, "send_multicast_data", fake_send)

    await notification_service.dispatch_due(db=db)

    fake_send.assert_not_awaited()
    assert schedule.dispatch_status == "suppressed"
    assert schedule.suppressed_reason == "obligation_resolved"


async def test_dispatch_payload_includes_deep_link(monkeypatch):
    schedule = _schedule()
    db = MagicMock()
    db.execute = AsyncMock(
        side_effect=[
            MagicMock(),
            _result_scalars_all([schedule]),
            _result_scalar_one_or_none(_obligation(obligation_id=schedule.obligation_id)),
            _result_scalars_all(["token-001"]),
        ]
    )
    db.add = MagicMock()
    db.flush = AsyncMock()
    captured = {}

    async def fake_send(**kwargs):
        captured.update(kwargs)
        return FcmDispatchResult(1, 0, ["m1"], [])

    monkeypatch.setattr(notification_service.fcm, "send_multicast_data", fake_send)

    await notification_service.dispatch_due(db=db)

    assert "deep_link" in captured["data"]
    assert captured["data"]["deep_link"].startswith("ozerly://proactive/obligation/")


async def test_dispatch_payload_never_contains_document_text(monkeypatch):
    chunk_text = "full private lease paragraph with rent amount"
    schedule = _schedule(text_marker=chunk_text)
    db = MagicMock()
    db.execute = AsyncMock(
        side_effect=[
            MagicMock(),
            _result_scalars_all([schedule]),
            _result_scalar_one_or_none(_obligation(obligation_id=schedule.obligation_id)),
            _result_scalars_all(["token-001"]),
        ]
    )
    db.add = MagicMock()
    db.flush = AsyncMock()
    captured = {}

    async def fake_send(**kwargs):
        captured.update(kwargs)
        return FcmDispatchResult(1, 0, ["m1"], [])

    monkeypatch.setattr(notification_service.fcm, "send_multicast_data", fake_send)

    await notification_service.dispatch_due(db=db)

    allowed = {"event_type", "obligation_id", "document_id", "document_name", "action_prompt", "deep_link"}
    assert set(captured["data"].keys()).issubset(allowed)
    assert all(chunk_text not in value for value in captured["data"].values())


async def test_dispatch_queries_tokens_by_schedule_user_id(monkeypatch):
    schedule = _schedule()
    db = MagicMock()
    db.execute = AsyncMock(
        side_effect=[
            MagicMock(),
            _result_scalars_all([schedule]),
            _result_scalar_one_or_none(_obligation(obligation_id=schedule.obligation_id)),
            _result_scalars_all(["token-user-001"]),
        ]
    )
    db.add = MagicMock()
    db.flush = AsyncMock()

    async def fake_send(**kwargs):
        return FcmDispatchResult(1, 0, ["m1"], [])

    monkeypatch.setattr(notification_service.fcm, "send_multicast_data", fake_send)

    await notification_service.dispatch_due(db=db)

    token_stmt = db.execute.await_args_list[3].args[0]
    compiled = token_stmt.compile()
    assert "user_id" in str(compiled)
    assert "user-001" in compiled.params.values()
