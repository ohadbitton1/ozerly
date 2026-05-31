"""Phase 4 notification dispatch service.

All push sends flow through this module so FCM outcomes, token revocation, and
append-only notification_audit writes stay consistent.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Optional
from uuid import uuid4

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import fcm
from app.models.db import Document, FcmDevice, NotificationSchedule, Obligation
from app.services import audit_service

logger = logging.getLogger(__name__)

PROCESSING_COMPLETE_TITLE_TEMPLATE = "{document_name} is ready in Ozerly"
PROCESSING_COMPLETE_BODY = "Tap to review the extracted card."
DEADLINE_NOTIFICATION_BODY = "From your document. Tap to review."

EVENT_PRIORITY = {
    "document_processed": "normal",
    "deadline_30d": "normal",
    "deadline_7d": "normal",
    "deadline_1d": "high",
}

_ALLOWED_PAYLOAD_KEYS = {
    "event_type",
    "obligation_id",
    "document_id",
    "document_name",
    "action_prompt",
    "deep_link",
}


async def send_immediate(
    *,
    db: AsyncSession,
    user_id: str,
    document_id: str,
    event_type: str,
) -> None:
    """Send an immediate processing-complete push for one document."""
    doc = await _load_user_document(db, user_id=user_id, document_id=document_id)
    if doc is None:
        logger.warning(
            "notification immediate skipped: document missing",
            extra={"user_id": user_id[:8], "document_id": document_id},
        )
        return

    schedule = NotificationSchedule(
        user_id=user_id,
        obligation_id=None,
        document_id=document_id,
        event_type=event_type,
        scheduled_for=datetime.now(timezone.utc),
        dispatch_status="pending",
        payload_snapshot={
            "event_type": event_type,
            "document_id": document_id,
            "document_name": doc.display_name or doc.original_filename or "Document",
            "deep_link": f"ozerly://documents/{document_id}",
        },
    )
    db.add(schedule)
    await db.flush()

    tokens = await _load_granted_tokens(db, user_id=user_id)
    if not tokens:
        schedule.dispatch_status = "suppressed"
        schedule.suppressed_reason = "no_active_device"
        await db.flush()
        await _insert_audit(
            db=db,
            user_id=user_id,
            schedule_id=schedule.id,
            event_type=event_type,
            outcome="suppressed",
            error_class="no_active_device",
            document_id=document_id,
            deep_link=schedule.payload_snapshot["deep_link"],
        )
        return

    payload = _payload_for_send(schedule.payload_snapshot)
    title = PROCESSING_COMPLETE_TITLE_TEMPLATE.format(
        document_name=payload.get("document_name") or "Document"
    )
    result = await fcm.send_multicast_data(
        tokens=tokens,
        data=payload,
        notification_title=title,
        notification_body=PROCESSING_COMPLETE_BODY,
        priority=EVENT_PRIORITY[event_type],
    )
    await _revoke_unregistered(db, user_id=user_id, tokens=tokens, indices=result.unregistered_token_indices)

    schedule.dispatched_at = datetime.now(timezone.utc)
    schedule.dispatch_status = "dispatched" if result.success_count > 0 else "failed"
    await db.flush()
    await _insert_audit(
        db=db,
        user_id=user_id,
        schedule_id=schedule.id,
        event_type=event_type,
        outcome="dispatched" if result.success_count > 0 else "dispatch_failed",
        fcm_message_id=_first_message_id(result.message_ids),
        error_class=None if result.success_count > 0 else "all_failed",
        document_id=document_id,
        deep_link=payload["deep_link"],
    )


async def dispatch_due(*, db: AsyncSession) -> None:
    """Dispatch pending notification_schedules that are due now."""
    now_utc = datetime.now(timezone.utc)
    await db.execute(
        update(NotificationSchedule)
        .where(
            NotificationSchedule.dispatch_status == "pending",
            NotificationSchedule.scheduled_for < now_utc - timedelta(days=7),
        )
        .values(
            dispatch_status="suppressed",
            suppressed_reason="deadline_in_past_at_creation",
            updated_at=datetime.utcnow(),
        )
    )
    await db.flush()

    due_result = await db.execute(
        select(NotificationSchedule)
        .where(
            NotificationSchedule.dispatch_status == "pending",
            NotificationSchedule.scheduled_for <= now_utc,
        )
        .order_by(NotificationSchedule.scheduled_for.asc())
        .limit(500)
    )
    rows = due_result.scalars().all()

    for row in rows:
        payload = _payload_for_send(row.payload_snapshot or {})
        deep_link = payload["deep_link"]
        obligation = await _load_obligation(db, row.obligation_id)
        if obligation is not None and (
            obligation.is_dismissed or obligation.deleted_at is not None
        ):
            await _suppress_schedule(
                db=db,
                row=row,
                reason="obligation_resolved",
                deep_link=deep_link,
            )
            continue

        tokens = await _load_granted_tokens(db, user_id=row.user_id)
        if not tokens:
            await _suppress_schedule(
                db=db,
                row=row,
                reason="permission_not_granted",
                deep_link=deep_link,
            )
            continue

        event_type = str(payload.get("event_type") or row.event_type)
        title = payload.get("action_prompt") or _deadline_title(payload)
        body = (
            PROCESSING_COMPLETE_BODY
            if event_type == "document_processed"
            else DEADLINE_NOTIFICATION_BODY
        )
        result = await fcm.send_multicast_data(
            tokens=tokens,
            data=payload,
            notification_title=title,
            notification_body=body,
            priority=EVENT_PRIORITY.get(event_type, "normal"),
        )
        await _revoke_unregistered(
            db,
            user_id=row.user_id,
            tokens=tokens,
            indices=result.unregistered_token_indices,
        )

        row.dispatched_at = datetime.now(timezone.utc)
        row.dispatch_status = "dispatched" if result.success_count > 0 else "failed"
        row.updated_at = datetime.utcnow()
        db.add(row)
        await db.flush()
        await _insert_audit(
            db=db,
            user_id=row.user_id,
            schedule_id=row.id,
            event_type=event_type,
            outcome="dispatched" if result.success_count > 0 else "dispatch_failed",
            fcm_message_id=_first_message_id(result.message_ids),
            error_class=None if result.success_count > 0 else "all_failed",
            document_id=row.document_id,
            deep_link=deep_link,
        )


async def _load_user_document(
    db: AsyncSession,
    *,
    user_id: str,
    document_id: str,
) -> Optional[Document]:
    result = await db.execute(
        select(Document).where(
            Document.id == document_id,
            Document.user_id == user_id,
            Document.deleted_at.is_(None),
        )
    )
    return result.scalar_one_or_none()


async def _load_granted_tokens(db: AsyncSession, *, user_id: str) -> list[str]:
    result = await db.execute(
        select(FcmDevice.fcm_token).where(
            FcmDevice.user_id == user_id,
            FcmDevice.revoked_at.is_(None),
            FcmDevice.notification_permission_granted.is_(True),
        )
    )
    return [str(token) for token in result.scalars().all()]


async def _load_obligation(db: AsyncSession, obligation_id) -> Optional[Obligation]:
    if obligation_id is None:
        return None
    result = await db.execute(select(Obligation).where(Obligation.id == obligation_id))
    return result.scalar_one_or_none()


async def _suppress_schedule(
    *,
    db: AsyncSession,
    row: NotificationSchedule,
    reason: str,
    deep_link: str,
) -> None:
    row.dispatch_status = "suppressed"
    row.suppressed_reason = reason
    row.updated_at = datetime.utcnow()
    db.add(row)
    await db.flush()
    await _insert_audit(
        db=db,
        user_id=row.user_id,
        schedule_id=row.id,
        event_type=row.event_type,
        outcome="suppressed",
        error_class=reason,
        document_id=row.document_id,
        deep_link=deep_link,
    )


async def _revoke_unregistered(
    db: AsyncSession,
    *,
    user_id: str,
    tokens: list[str],
    indices: list[int],
) -> None:
    if not indices:
        return
    revoked_at = datetime.now(timezone.utc)
    for idx in indices:
        if 0 <= idx < len(tokens):
            await db.execute(
                update(FcmDevice)
                .where(FcmDevice.user_id == user_id, FcmDevice.fcm_token == tokens[idx])
                .values(revoked_at=revoked_at)
            )
    await db.flush()


async def _insert_audit(
    *,
    db: AsyncSession,
    user_id: str,
    schedule_id,
    event_type: str,
    outcome: str,
    deep_link: str,
    fcm_message_id: Optional[str] = None,
    error_class: Optional[str] = None,
    document_id: Optional[str] = None,
) -> None:
    await audit_service.insert_notification_audit(
        db,
        {
            "user_id": user_id,
            "notification_schedule_id": schedule_id,
            "event_type": event_type,
            "outcome": outcome,
            "fcm_message_id": fcm_message_id,
            "error_class": error_class,
            "document_id": document_id,
            "deep_link": deep_link,
        },
    )


def _payload_for_send(payload_snapshot: dict) -> dict[str, str]:
    payload = {
        str(key): str(value)
        for key, value in (payload_snapshot or {}).items()
        if key in _ALLOWED_PAYLOAD_KEYS and value is not None
    }
    payload.setdefault("event_type", str(payload_snapshot.get("event_type") or ""))
    payload.setdefault("document_id", str(payload_snapshot.get("document_id") or ""))
    if "deep_link" not in payload:
        event_type = payload.get("event_type", "")
        if event_type == "document_processed":
            payload["deep_link"] = f"ozerly://documents/{payload.get('document_id', '')}"
        else:
            payload["deep_link"] = f"ozerly://proactive/obligation/{payload.get('obligation_id', '')}"
    return payload


def _deadline_title(payload: dict[str, str]) -> str:
    document_name = payload.get("document_name", "Document")
    return f"{document_name} reminder"


def _first_message_id(message_ids: list[Optional[str]]) -> Optional[str]:
    for message_id in message_ids:
        if message_id:
            return message_id
    return None


def _new_schedule_id():
    return uuid4()
