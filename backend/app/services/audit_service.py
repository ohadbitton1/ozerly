"""Append-only audit log service for Q&A sessions and incidents.

Security: NEVER UPDATE or DELETE rows in qa_sessions or qa_incidents.
These are immutable audit records (OPS-01, OPS-04, D-12, D-14).
Log only IDs, never log query text or answer text.
"""

import logging

from sqlalchemy import event, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.models.db import NotificationAudit, QAIncident, QASession

logger = logging.getLogger(__name__)


async def insert_session(db: AsyncSession, session_data: dict) -> None:
    """Append-only insert to qa_sessions. NEVER UPDATE OR DELETE. (OPS-01, D-12)"""
    entry = QASession(**session_data)
    db.add(entry)
    await db.flush()  # make the row visible within this transaction
    # Do NOT commit here — caller or get_db_session manages commit
    logger.info(
        "qa_session inserted: session_id=%s user_id=%s from_cache=%s",
        str(session_data.get("session_id", ""))[:8],
        str(session_data.get("user_id", ""))[:8],
        session_data.get("from_cache", False),
    )


async def insert_incident(db: AsyncSession, incident_data: dict) -> None:
    """Append-only insert to qa_incidents. (OPS-04, D-14)"""
    entry = QAIncident(**incident_data)
    db.add(entry)
    await db.flush()  # make the row visible within this transaction
    # Do NOT commit here — caller or get_db_session manages commit
    logger.info(
        "qa_incident inserted: incident_id=%s session_id=%s severity=%s",
        str(incident_data.get("incident_id", ""))[:8],
        str(incident_data.get("session_id", ""))[:8],
        incident_data.get("severity", ""),
    )


async def insert_notification_audit(db: AsyncSession, audit_data: dict) -> None:
    """Append-only insert to notification_audit. NEVER UPDATE OR DELETE.

    audit_data keys: user_id, notification_schedule_id, event_type, outcome,
    fcm_message_id, error_class, document_id, deep_link.
    """
    entry = NotificationAudit(**audit_data)
    db.add(entry)
    await db.flush()
    logger.info(
        "notification_audit inserted: schedule_id=%s outcome=%s",
        str(audit_data.get("notification_schedule_id", ""))[:8],
        audit_data.get("outcome", ""),
    )


async def list_sessions(
    db: AsyncSession,
    limit: int = 50,
    offset: int = 0,
) -> list[QASession]:
    """Read-only list of qa_sessions for operator audit (OPS-01)."""
    result = await db.execute(
        select(QASession).order_by(QASession.created_at.desc()).offset(offset).limit(limit)
    )
    return result.scalars().all()


async def list_incidents(
    db: AsyncSession,
    limit: int = 50,
    offset: int = 0,
) -> list[QAIncident]:
    """Read-only list of qa_incidents for operator review (OPS-04)."""
    result = await db.execute(
        select(QAIncident).order_by(QAIncident.created_at.desc()).offset(offset).limit(limit)
    )
    return result.scalars().all()


_NA = NotificationAudit


@event.listens_for(_NA, "before_update", propagate=True)
def _block_notification_audit_update(mapper, connection, target):  # noqa: ANN001
    raise RuntimeError(
        "NotificationAudit is append-only - mapper-level UPDATE is forbidden"
    )


@event.listens_for(_NA, "before_delete", propagate=True)
def _block_notification_audit_delete(mapper, connection, target):  # noqa: ANN001
    raise RuntimeError(
        "NotificationAudit is append-only - mapper-level DELETE is forbidden"
    )
