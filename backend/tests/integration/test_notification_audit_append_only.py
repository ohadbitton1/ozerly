from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import event

from app.models.db import NotificationAudit
from app.services import audit_service


def test_notification_audit_cannot_be_updated():
    """Application code must not issue ORM UPDATE/DELETE against NotificationAudit."""
    for path in Path("app").rglob("*.py"):
        source = path.read_text(encoding="utf-8")
        assert "update(NotificationAudit)" not in source, f"forbidden update in {path}"
        assert "delete(NotificationAudit)" not in source, f"forbidden delete in {path}"
        assert "_sa_delete(NotificationAudit)" not in source, f"forbidden delete in {path}"


def test_notification_audit_no_deleted_at_column():
    columns = {column.name for column in NotificationAudit.__table__.columns}
    assert "deleted_at" not in columns
    assert "updated_at" not in columns


def test_notification_audit_mapper_listener_blocks_update_and_delete():
    assert event.contains(
        NotificationAudit,
        "before_update",
        audit_service._block_notification_audit_update,
    )
    assert event.contains(
        NotificationAudit,
        "before_delete",
        audit_service._block_notification_audit_delete,
    )

    audit = NotificationAudit(
        id=uuid4(),
        user_id="user-001",
        notification_schedule_id=uuid4(),
        event_type="deadline_7d",
        outcome="dispatched",
        fcm_message_id="m1",
        error_class=None,
        document_id="doc-001",
        deep_link="ozerly://proactive/obligation/abc",
    )

    with pytest.raises(RuntimeError, match="NotificationAudit is append-only"):
        audit_service._block_notification_audit_update(None, None, audit)

    with pytest.raises(RuntimeError, match="NotificationAudit is append-only"):
        audit_service._block_notification_audit_delete(None, None, audit)
