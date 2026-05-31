from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

from app.core.fcm import FcmDispatchResult
from app.models.db import Document, FcmDevice, NotificationAudit
from app.services import notification_service


def _result_scalar_one_or_none(value):
    result = MagicMock()
    result.scalar_one_or_none.return_value = value
    return result


def _result_scalars_all(values):
    scalars = MagicMock()
    scalars.all.return_value = values
    result = MagicMock()
    result.scalars.return_value = scalars
    return result


def _doc():
    return Document(
        id="doc-001",
        user_id="user-001",
        display_name="Lease.pdf",
        original_filename="Lease.pdf",
        content_type="application/pdf",
        file_extension="pdf",
        processing_status="ready",
    )


async def test_send_immediate_writes_audit_and_sends_payload(monkeypatch):
    db = MagicMock()
    db.add = MagicMock()
    db.flush = AsyncMock()
    db.execute = AsyncMock(
        side_effect=[
            _result_scalar_one_or_none(_doc()),
            _result_scalars_all(["token-001"]),
        ]
    )

    captured = {}

    async def fake_send(**kwargs):
        captured.update(kwargs)
        return FcmDispatchResult(1, 0, ["m1"], [])

    monkeypatch.setattr(notification_service.fcm, "send_multicast_data", fake_send)

    await notification_service.send_immediate(
        db=db,
        user_id="user-001",
        document_id="doc-001",
        event_type="document_processed",
    )

    assert captured["tokens"] == ["token-001"]
    assert captured["data"]["deep_link"].startswith("ozerly://documents/")
    assert captured["notification_title"] == "Lease.pdf is ready in Ozerly"
    audits = [call.args[0] for call in db.add.call_args_list if isinstance(call.args[0], NotificationAudit)]
    assert len(audits) == 1
    assert audits[0].outcome == "dispatched"
    assert audits[0].fcm_message_id == "m1"


async def test_send_immediate_marks_unregistered_token(monkeypatch):
    db = MagicMock()
    db.add = MagicMock()
    db.flush = AsyncMock()
    db.execute = AsyncMock(
        side_effect=[
            _result_scalar_one_or_none(_doc()),
            _result_scalars_all(["token-001"]),
            MagicMock(),
        ]
    )

    async def fake_send(**kwargs):
        return FcmDispatchResult(0, 1, [None], [0])

    monkeypatch.setattr(notification_service.fcm, "send_multicast_data", fake_send)

    await notification_service.send_immediate(
        db=db,
        user_id="user-001",
        document_id="doc-001",
        event_type="document_processed",
    )

    update_stmt = db.execute.await_args_list[2].args[0]
    compiled = update_stmt.compile()
    assert "fcm_devices" in str(compiled)
    assert "revoked_at" in str(compiled)
    assert "token-001" in compiled.params.values()


async def test_send_immediate_no_granted_devices_writes_suppressed_audit(monkeypatch):
    db = MagicMock()
    db.add = MagicMock()
    db.flush = AsyncMock()
    db.execute = AsyncMock(
        side_effect=[
            _result_scalar_one_or_none(_doc()),
            _result_scalars_all([]),
        ]
    )
    fake_send = AsyncMock()
    monkeypatch.setattr(notification_service.fcm, "send_multicast_data", fake_send)

    await notification_service.send_immediate(
        db=db,
        user_id="user-001",
        document_id="doc-001",
        event_type="document_processed",
    )

    fake_send.assert_not_awaited()
    audits = [call.args[0] for call in db.add.call_args_list if isinstance(call.args[0], NotificationAudit)]
    assert len(audits) == 1
    assert audits[0].outcome == "suppressed"
    assert audits[0].error_class == "no_active_device"


def test_token_values_are_not_logged_by_service_source():
    import inspect

    source = inspect.getsource(notification_service)
    assert "fcm_token" not in source or "logger.info" not in source[source.find("fcm_token") :]
