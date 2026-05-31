"""Phase 4 proactive scan orchestrator + dashboard read service.

Two responsibilities:

1. **Scan orchestration** (`scan_all_users`) — Cloud Scheduler entry point.
   Walks every active user with a non-empty vault, joins each user's `ready`
   documents with their EntityCard, calls the pure `deadline_service.derive_obligations`,
   upserts the resulting candidates into `obligations` (natural key
   `(document_id, obligation_type)`), and reconciles the 30/7/1 notification
   schedule cadence. Idempotent — re-running produces no duplicate rows.

2. **Dashboard read** (`load_dashboard`) — Phase 4 `/api/v1/proactive/dashboard`
   endpoint. Returns the hero (most urgent) obligation plus the upcoming list,
   sorted by `urgency_rank` ASC, scoped to a single JWT-verified user.

Security boundaries:
- All SQL queries hard-filter on `user_id` coming from the router's
  `get_current_uid` JWT dependency. Never from request body/path/query.
- Logs use `user_id[:8]` only — never full UIDs, never field values, never
  notification payload bodies (T-04-03-07).
- `dismiss_obligation` and `mark_obligation_seen` both filter on `user_id`
  so a path-param-injected `obligation_id` cannot mutate another user's row
  (T-04-03-02 silent no-op).
- The scan upsert UPDATE clause explicitly EXCLUDES `is_dismissed` and
  `last_seen_in_app_at` so a re-derivation never resets user state (T-04-03-04).
- Past-deadline notification rows are inserted with `dispatch_status='suppressed'`
  and `suppressed_reason='deadline_in_past_at_creation'` rather than `pending`
  (T-04-03-05).
"""

from __future__ import annotations

import asyncio
import logging
from datetime import date, datetime, time, timedelta, timezone
from typing import Optional
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.db import Document, EntityCard, NotificationSchedule, Obligation, User
from app.services import deadline_service

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Public response models — consumed by proactive_router /dashboard
# ---------------------------------------------------------------------------


class ObligationCard(BaseModel):
    """DTO matching the Android cached dashboard Room schema (Plan 04-06)."""

    obligation_id: str
    document_id: str
    document_name: str
    obligation_type: str
    action_prompt: str
    rule_explanation: str
    calculated_deadline: Optional[str] = None  # ISO date or None
    display_date: str
    confidence: str
    source_field_name: str
    source_page_number: Optional[int] = None


class DashboardResponse(BaseModel):
    """Envelope payload for GET /api/v1/proactive/dashboard."""

    hero: Optional[ObligationCard] = None
    upcoming: list[ObligationCard] = Field(default_factory=list)
    user_has_seen_first_item: bool = False


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

# 30/7/1-day reminder cadence per D-07. The scan emits an `event_type` per
# offset using the literal naming convention below; the dispatcher (Plan 04-04)
# matches on these exact strings.
#   - deadline_30d  (30 days before the calculated_deadline)
#   - deadline_7d   (7 days before)
#   - deadline_1d   (1 day before)
_REMINDER_OFFSETS_DAYS = (30, 7, 1)

# 08:00 in the user's local TZ per RESEARCH §"Time-zone handling".
_REMINDER_HOUR_LOCAL = 8

# Concurrency cap for per-user scan fan-out per RESEARCH §"Per-user scan strategy".
_SCAN_BATCH_SIZE = 25

# Confidence values for which the dispatcher should fire scheduled reminders.
# Low/uncertain candidates still appear on the dashboard but do not push.
_SCHEDULABLE_CONFIDENCES = {"high", "medium"}

_SCALAR_DERIVATION_FIELDS = {
    "lease_end_date",
    "early_termination_terms",
    "termination_terms",
    "valid_from",
    "warranty_end_date",
    "warranty_start_date",
    "warranty_term",
    "payment_due_date",
}


# ---------------------------------------------------------------------------
# Urgency ranking
# ---------------------------------------------------------------------------


def _compute_urgency_rank(candidate, today: date) -> float:
    """Compute the dashboard sort key. Lower = more urgent.

    Formula (per RESEARCH §"Ordering / urgency_rank"):
      - past-due (deadline before `today`)  → 0..N  (top of feed; absolute value
        of days overdue is the rank, so today=0, yesterday=1, etc.)
      - 0..N days in the future             → days_to_deadline + confidence_penalty
      - uncertain candidates with no deadline → 1000.0 (informational sink, above
        processing_complete)
      - processing_complete events           → 9999.0 (very bottom)
    """
    if candidate.obligation_type == "processing_complete":
        return 9999.0
    if candidate.calculated_deadline is None and candidate.confidence == "uncertain":
        return 1000.0
    if candidate.calculated_deadline is None:
        # Defensive — a non-uncertain candidate without a deadline should not exist,
        # but if it does, sink it below uncertain items.
        return 2000.0

    days_to_deadline = (candidate.calculated_deadline - today).days
    if days_to_deadline < 0:
        # Past-due — top of the feed. `max(0.0, -days)` keeps the rank non-negative.
        return float(max(0, -days_to_deadline))

    confidence_penalty = 0.0
    if candidate.confidence == "low":
        confidence_penalty = 30.0
    elif candidate.confidence == "medium":
        confidence_penalty = 15.0
    return float(days_to_deadline) + confidence_penalty


# ---------------------------------------------------------------------------
# Time-zone helpers
# ---------------------------------------------------------------------------


def _resolve_user_tz(tz_name: Optional[str]) -> ZoneInfo:
    """Resolve an IANA name into a `ZoneInfo`, falling back to UTC."""
    if not tz_name:
        return ZoneInfo("UTC")
    try:
        return ZoneInfo(tz_name)
    except (ZoneInfoNotFoundError, Exception):  # noqa: BLE001 — defensive
        return ZoneInfo("UTC")


def _scheduled_for_utc(deadline: date, offset_days: int, user_tz: ZoneInfo) -> datetime:
    """Compute the UTC timestamp for `08:00 local` on `(deadline - offset_days)`."""
    local_date = deadline - timedelta(days=offset_days)
    local_dt = datetime.combine(local_date, time(hour=_REMINDER_HOUR_LOCAL))
    aware_local = local_dt.replace(tzinfo=user_tz)
    return aware_local.astimezone(timezone.utc)


def _fields_for_derivation(fields_json: object) -> dict:
    """Return the entity payload shape consumed by deadline_service.

    Processing writes EntityCard.fields_json as {"entities": ..., "confidence": ...};
    older tests and seeded data use the flat shape directly. Deadline rules
    consume field values, so support both shapes and normalize one/many scalar
    entity values without changing list-based contracts such as renewal_windows.
    """
    if not isinstance(fields_json, dict):
        return {}
    entities = fields_json.get("entities")
    source = entities if isinstance(entities, dict) else fields_json

    normalized: dict = {}
    for key, value in source.items():
        if key not in _SCALAR_DERIVATION_FIELDS:
            normalized[key] = value
            continue
        if isinstance(value, list):
            parts = [str(item).strip() for item in value if str(item).strip()]
            if parts:
                normalized[key] = " ".join(parts)
            continue
        normalized[key] = value
    return normalized


# ---------------------------------------------------------------------------
# Scan orchestration
# ---------------------------------------------------------------------------


async def scan_all_users(*, db: AsyncSession) -> None:
    """Re-derive obligations + reconcile notification schedules for every user.

    Idempotent — running twice in a row produces no new rows. Notification
    schedule rows are reconciled by `(obligation_id, event_type)`. Re-derived
    obligation rows preserve user-set `is_dismissed` and `last_seen_in_app_at`.
    """
    # Stage 1: enumerate active users (those who have at least one document — a
    # quick `vault_version > 0` filter avoids scanning empty accounts).
    user_rows = await db.execute(
        select(User.id, User.timezone).where(
            User.deleted_at.is_(None)
        )
    )
    users: list[tuple[str, Optional[str]]] = [
        (row[0], row[1]) for row in user_rows.all()
    ]
    logger.info(
        "proactive scan: starting",
        extra={"step": "scan_start", "user_count": len(users)},
    )

    # Stages 2-5: per-user scan, batched via asyncio.gather to bound memory.
    for i in range(0, len(users), _SCAN_BATCH_SIZE):
        batch = users[i : i + _SCAN_BATCH_SIZE]
        # NOTE: AsyncSession is NOT safe for concurrent use across tasks. We
        # therefore process the batch SEQUENTIALLY here even though the batching
        # structure is preserved for future per-connection fan-out. The batching
        # still bounds the unit of work per "tick" so a single user with a huge
        # vault cannot starve subsequent users.
        for user_id, tz_name in batch:
            try:
                await _scan_user(user_id=user_id, tz_name=tz_name, db=db)
            except Exception:  # noqa: BLE001 — one user must not poison the batch
                logger.exception(
                    "proactive scan: per-user failure",
                    extra={"step": "user_scan_failed", "user_id": user_id[:8]},
                )

    logger.info("proactive scan: complete", extra={"step": "scan_complete"})


async def _scan_user(
    *,
    user_id: str,
    tz_name: Optional[str] = None,
    db: AsyncSession,
) -> None:
    """Re-derive obligations + reconcile schedules for a single user.

    Public entry-point shape (`user_id`, `db`) is preserved so the per-user
    worker endpoint can call this with no user-row lookup. The `tz_name`
    parameter is optional — when omitted (single-user worker path), we look it
    up from the `users` row inside this function.
    """
    if tz_name is None:
        row = await db.execute(select(User.timezone).where(User.id == user_id))
        result = row.scalar_one_or_none()
        tz_name = result if isinstance(result, str) else None
    user_tz = _resolve_user_tz(tz_name)

    # Stage 2: load all (Document, EntityCard) pairs for this user.
    stmt = (
        select(Document, EntityCard)
        .join(EntityCard, EntityCard.document_id == Document.id, isouter=True)
        .where(
            Document.user_id == user_id,
            Document.deleted_at.is_(None),
            Document.processing_status == "ready",
        )
    )
    rows = (await db.execute(stmt)).all()

    today = date.today()
    upserted_obligation_ids: list[tuple[UUID, deadline_service.ObligationCandidate, str]] = []

    # Stage 3-4: derive + upsert obligations.
    for doc, card in rows:
        fields_json = _fields_for_derivation(
            (card.fields_json if card is not None else None) or {}
        )
        candidates = deadline_service.derive_obligations(
            document_id=doc.id,
            document_category=doc.document_category or "",
            document_name=doc.display_name or "",
            fields_json=fields_json,
        )
        for candidate in candidates:
            urgency_rank = _compute_urgency_rank(candidate, today)
            display_date = (
                candidate.display_date
                or candidate.calculated_deadline
                or candidate.base_date
                or today
            )

            # Upsert with PostgreSQL ON CONFLICT (document_id, obligation_type).
            # The UPDATE clause explicitly EXCLUDES is_dismissed and
            # last_seen_in_app_at so user state survives re-derivation
            # (Threat T-04-03-04).
            insert_stmt = pg_insert(Obligation).values(
                user_id=user_id,
                document_id=doc.id,
                obligation_type=candidate.obligation_type,
                source_field_name=candidate.source_field_name,
                source_field_value=candidate.source_field_value,
                base_date=candidate.base_date,
                rule_applied=candidate.rule_applied,
                rule_explanation=candidate.rule_explanation,
                calculated_deadline=candidate.calculated_deadline,
                display_date=display_date,
                confidence=candidate.confidence,
                action_prompt=candidate.action_prompt,
                urgency_rank=urgency_rank,
            )
            upsert_stmt = insert_stmt.on_conflict_do_update(
                constraint="uq_obligations_doc_type",
                set_={
                    "source_field_name": insert_stmt.excluded.source_field_name,
                    "source_field_value": insert_stmt.excluded.source_field_value,
                    "base_date": insert_stmt.excluded.base_date,
                    "rule_applied": insert_stmt.excluded.rule_applied,
                    "rule_explanation": insert_stmt.excluded.rule_explanation,
                    "calculated_deadline": insert_stmt.excluded.calculated_deadline,
                    "display_date": insert_stmt.excluded.display_date,
                    "confidence": insert_stmt.excluded.confidence,
                    "action_prompt": insert_stmt.excluded.action_prompt,
                    "urgency_rank": insert_stmt.excluded.urgency_rank,
                    "updated_at": datetime.utcnow(),
                    # NOTE: is_dismissed and last_seen_in_app_at are
                    # intentionally OMITTED — user state must persist.
                    # deleted_at is also omitted so a re-scan never un-deletes
                    # a soft-deleted row.
                },
            ).returning(Obligation.id)
            result = await db.execute(upsert_stmt)
            obligation_id = result.scalar_one()
            upserted_obligation_ids.append((obligation_id, candidate, doc.id))

    await db.flush()

    # Stage 5: reconcile notification_schedules for each scheduled obligation.
    now_utc = datetime.now(timezone.utc)
    for obligation_id, candidate, document_id in upserted_obligation_ids:
        if candidate.calculated_deadline is None:
            continue
        if candidate.confidence not in _SCHEDULABLE_CONFIDENCES:
            continue
        for offset_days in _REMINDER_OFFSETS_DAYS:
            event_type = f"deadline_{offset_days}d"
            scheduled_for = _scheduled_for_utc(
                candidate.calculated_deadline, offset_days, user_tz
            )

            # Build the immutable payload snapshot — IDs and the action prompt
            # already-extracted by deadline_service. Never raw field values.
            payload_snapshot = {
                "event_type": event_type,
                "obligation_id": str(obligation_id),
                "document_id": document_id,
                "action_prompt": candidate.action_prompt,
                "deep_link": f"ozerly://proactive/obligation/{obligation_id}",
            }

            await _reconcile_schedule(
                db=db,
                user_id=user_id,
                obligation_id=obligation_id,
                document_id=document_id,
                event_type=event_type,
                scheduled_for=scheduled_for,
                now_utc=now_utc,
                payload_snapshot=payload_snapshot,
            )

    await db.flush()
    await db.commit()
    logger.info(
        "proactive scan: user complete",
        extra={
            "step": "user_scan_complete",
            "user_id": user_id[:8],
            "obligation_count": len(upserted_obligation_ids),
        },
    )


async def _reconcile_schedule(
    *,
    db: AsyncSession,
    user_id: str,
    obligation_id: UUID,
    document_id: str,
    event_type: str,
    scheduled_for: datetime,
    now_utc: datetime,
    payload_snapshot: dict,
) -> None:
    """Upsert one NotificationSchedule row keyed by (obligation_id, event_type).

    Rules:
      - If `scheduled_for <= now_utc`: insert with `dispatch_status='suppressed'`
        and `suppressed_reason='deadline_in_past_at_creation'` (T-04-03-05).
        Never `pending`.
      - If a row with the same (obligation_id, event_type) already exists:
          * If dispatched_at is set → leave it alone (already sent).
          * Else if pending with a different scheduled_for (deadline moved) →
            UPDATE scheduled_for + payload_snapshot.
          * Else → no-op.
      - Else insert pending row.

    Note: the notification_schedules table does NOT have a (obligation_id, event_type)
    UNIQUE constraint in the current migration. We therefore use SELECT-then-modify
    rather than ON CONFLICT — still idempotent because the lookup-key is logical.
    """
    existing_stmt = select(NotificationSchedule).where(
        NotificationSchedule.obligation_id == obligation_id,
        NotificationSchedule.event_type == event_type,
    )
    existing = (await db.execute(existing_stmt)).scalar_one_or_none()

    is_past = scheduled_for <= now_utc

    if existing is None:
        new_row = NotificationSchedule(
            user_id=user_id,
            obligation_id=obligation_id,
            document_id=document_id,
            event_type=event_type,
            scheduled_for=scheduled_for,
            dispatch_status="suppressed" if is_past else "pending",
            suppressed_reason="deadline_in_past_at_creation" if is_past else None,
            payload_snapshot=payload_snapshot,
        )
        db.add(new_row)
        return

    # Already dispatched — never overwrite.
    if existing.dispatched_at is not None:
        return

    # Suppressed past row stays suppressed; pending row with same scheduled_for
    # is a no-op; otherwise reconcile the new scheduled_for (deadline moved).
    if existing.dispatch_status == "pending" and existing.scheduled_for != scheduled_for:
        existing.scheduled_for = scheduled_for
        existing.payload_snapshot = payload_snapshot
        existing.updated_at = datetime.utcnow()
        if is_past:
            existing.dispatch_status = "suppressed"
            existing.suppressed_reason = "deadline_in_past_at_creation"
        db.add(existing)


# ---------------------------------------------------------------------------
# Dashboard read
# ---------------------------------------------------------------------------


async def load_dashboard(*, user_id: str, db: AsyncSession) -> DashboardResponse:
    """Return the user's `What Matters Now` payload.

    Hard-filters on `user_id` — never reads it from the request body (T-04-03-01).
    Joins to `documents` for the `document_name` field. Sorted by
    `urgency_rank ASC LIMIT 50`. Hero = first row, upcoming = rest.
    """
    stmt = (
        select(Obligation, Document.display_name)
        .join(Document, Document.id == Obligation.document_id, isouter=True)
        .where(
            Obligation.user_id == user_id,
            Obligation.deleted_at.is_(None),
            Obligation.is_dismissed.is_(False),
        )
        .order_by(Obligation.urgency_rank.asc())
        .limit(50)
    )
    rows = (await db.execute(stmt)).all()
    cards = [_row_to_card(ob, doc_name) for ob, doc_name in rows]

    # Separate "seen" query — small EXISTS lookup so we never UPDATE during a read.
    seen_stmt = (
        select(Obligation.id)
        .where(
            Obligation.user_id == user_id,
            Obligation.last_seen_in_app_at.is_not(None),
        )
        .limit(1)
    )
    seen_row = (await db.execute(seen_stmt)).first()

    hero = cards[0] if cards else None
    upcoming = cards[1:] if len(cards) > 1 else []
    return DashboardResponse(
        hero=hero,
        upcoming=upcoming,
        user_has_seen_first_item=seen_row is not None,
    )


def _row_to_card(ob: Obligation, document_name: Optional[str]) -> ObligationCard:
    return ObligationCard(
        obligation_id=str(ob.id),
        document_id=ob.document_id,
        document_name=document_name or "",
        obligation_type=ob.obligation_type,
        action_prompt=ob.action_prompt,
        rule_explanation=ob.rule_explanation,
        calculated_deadline=(
            ob.calculated_deadline.isoformat()
            if ob.calculated_deadline is not None
            else None
        ),
        display_date=ob.display_date.isoformat(),
        confidence=ob.confidence,
        source_field_name=ob.source_field_name,
        source_page_number=ob.source_page_number,
    )


# ---------------------------------------------------------------------------
# Write paths — dismiss + mark-seen
# ---------------------------------------------------------------------------


async def mark_obligation_seen(
    *, user_id: str, obligation_id: str, db: AsyncSession
) -> None:
    """UPDATE last_seen_in_app_at = now() — filtered on user_id (T-04-03-02)."""
    obligation_uuid = _coerce_obligation_id(obligation_id)
    if obligation_uuid is None:
        return  # silent no-op on malformed ID — matches user_id mismatch semantics
    stmt = (
        update(Obligation)
        .where(
            Obligation.id == obligation_uuid,
            Obligation.user_id == user_id,
        )
        .values(last_seen_in_app_at=datetime.utcnow(), updated_at=datetime.utcnow())
    )
    await db.execute(stmt)


async def dismiss_obligation(
    *, user_id: str, obligation_id: str, db: AsyncSession
) -> None:
    """Soft-dismiss the obligation + suppress its pending notification schedules.

    Filters on user_id so a path-injected obligation_id belonging to another
    user is silently no-op (T-04-03-02).
    """
    obligation_uuid = _coerce_obligation_id(obligation_id)
    if obligation_uuid is None:
        return

    dismiss_stmt = (
        update(Obligation)
        .where(
            Obligation.id == obligation_uuid,
            Obligation.user_id == user_id,
        )
        .values(is_dismissed=True, updated_at=datetime.utcnow())
        .returning(Obligation.id)
    )
    result = await db.execute(dismiss_stmt)
    if result.scalar_one_or_none() is None:
        return  # silent no-op — not the user's obligation, or already gone

    suppress_stmt = (
        update(NotificationSchedule)
        .where(
            NotificationSchedule.obligation_id == obligation_uuid,
            NotificationSchedule.user_id == user_id,
            NotificationSchedule.dispatch_status == "pending",
        )
        .values(
            dispatch_status="suppressed",
            suppressed_reason="dismissed_by_user",
            updated_at=datetime.utcnow(),
        )
    )
    await db.execute(suppress_stmt)


def _coerce_obligation_id(raw: str) -> Optional[UUID]:
    """Return a UUID if `raw` is a parseable UUID string, else None.

    Failures are silent so router callers behave the same for malformed IDs
    as they do for other-user IDs (no information disclosure).
    """
    if not isinstance(raw, str) or not raw.strip():
        return None
    try:
        return UUID(raw.strip())
    except (ValueError, TypeError):
        return None
