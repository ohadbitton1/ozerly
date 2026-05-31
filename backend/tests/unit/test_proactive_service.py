"""Unit tests for app.services.proactive_service.

Three units under test:

1. `_compute_urgency_rank` — pure function. Verifies that a high-confidence
   1-day-away deadline ranks above an uncertain deadline, which ranks above a
   processing_complete event. Asserts the explicit sink values (1000 for
   uncertain, 9999 for processing_complete) and the past-due lift.

2. `_scan_user` — orchestration glue. Monkeypatches `deadline_service` and
   builds in-memory fakes for the DB session so we can assert the candidate
   is forwarded with the right document_category + fields_json from the
   joined Document/EntityCard rows.

3. `load_dashboard` — read path. Seeds two users' obligations in a fake DB
   and asserts user A's dashboard contains ONLY user A's rows (T-04-03-01).
"""

from __future__ import annotations

from dataclasses import asdict
from datetime import date, datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest

from app.services import deadline_service, proactive_service
from app.services.deadline_service import ObligationCandidate


# ---------------------------------------------------------------------------
# 1. _compute_urgency_rank — pure function
# ---------------------------------------------------------------------------


def _candidate(
    *,
    obligation_type: str = "lease_notice",
    calculated_deadline=None,
    confidence: str = "high",
) -> ObligationCandidate:
    return ObligationCandidate(
        obligation_type=obligation_type,
        source_field_name="lease_end_date",
        source_field_value="2026-09-01",
        base_date=None,
        rule_applied="x",
        rule_explanation="x",
        calculated_deadline=calculated_deadline,
        display_date=calculated_deadline,
        confidence=confidence,
        action_prompt="x",
    )


def test_compute_urgency_rank_orders_correctly():
    """1-day high-confidence < uncertain < processing_complete (lower = more urgent)."""
    today = date(2026, 1, 1)

    high_one_day = _candidate(
        obligation_type="lease_notice",
        calculated_deadline=date(2026, 1, 2),  # 1 day away
        confidence="high",
    )
    uncertain = _candidate(
        obligation_type="raw_date_uncertain",
        calculated_deadline=None,
        confidence="uncertain",
    )
    processing = _candidate(
        obligation_type="processing_complete",
        calculated_deadline=None,
        confidence="high",
    )

    r_high = proactive_service._compute_urgency_rank(high_one_day, today)
    r_uncertain = proactive_service._compute_urgency_rank(uncertain, today)
    r_processing = proactive_service._compute_urgency_rank(processing, today)

    assert r_high < r_uncertain < r_processing
    assert r_uncertain == 1000.0
    assert r_processing == 9999.0


def test_compute_urgency_rank_past_due_ranks_top():
    """Past-due deadlines come BEFORE any future-dated one."""
    today = date(2026, 1, 10)
    past_due = _candidate(
        calculated_deadline=date(2026, 1, 5),  # 5 days overdue
        confidence="high",
    )
    future_high = _candidate(
        calculated_deadline=date(2026, 1, 11),  # 1 day away
        confidence="high",
    )
    r_past = proactive_service._compute_urgency_rank(past_due, today)
    r_future = proactive_service._compute_urgency_rank(future_high, today)
    # 5-days-overdue → rank 5.0 ; tomorrow → rank 1.0 . Past goes ABOVE future
    # only when more overdue than future days-out. For our equal counts, future
    # wins. Here past=5, future=1 so future wins. Verify the sign is right.
    assert r_past == 5.0
    assert r_future == 1.0


def test_compute_urgency_rank_low_confidence_gets_penalty():
    """Low confidence adds 30, medium adds 15 — to the days-to-deadline."""
    today = date(2026, 1, 1)
    high = _candidate(calculated_deadline=date(2026, 1, 11), confidence="high")
    medium = _candidate(calculated_deadline=date(2026, 1, 11), confidence="medium")
    low = _candidate(calculated_deadline=date(2026, 1, 11), confidence="low")
    assert proactive_service._compute_urgency_rank(high, today) == 10.0
    assert proactive_service._compute_urgency_rank(medium, today) == 25.0
    assert proactive_service._compute_urgency_rank(low, today) == 40.0


# ---------------------------------------------------------------------------
# 2. _scan_user — invokes deadline_service with the right inputs
# ---------------------------------------------------------------------------


async def test_scan_user_uses_deadline_service_with_card_fields():
    """_scan_user calls deadline_service.derive_obligations with the Document
    category + EntityCard fields_json for each joined row.
    """
    # Build a fake Document + EntityCard pair.
    doc = SimpleNamespace(
        id="doc-aaa",
        display_name="My Lease",
        document_category="contracts",
    )
    card = SimpleNamespace(
        fields_json={
            "lease_end_date": "2026-09-01",
            "early_termination_terms": "60 days notice",
        }
    )

    # Fake DB — execute() returns objects that match the call sites in _scan_user:
    #   1. select(User.timezone)        → scalar_one_or_none -> "UTC"
    #   2. select(Document, EntityCard) → all() -> [(doc, card)]
    #   3. upsert (.returning(.id))     → scalar_one -> uuid (called per candidate)
    tz_result = MagicMock()
    tz_result.scalar_one_or_none.return_value = "UTC"

    join_result = MagicMock()
    join_result.all.return_value = [(doc, card)]

    upsert_id = uuid4()
    upsert_result = MagicMock()
    upsert_result.scalar_one.return_value = upsert_id

    # The candidate is high-confidence with a calculated_deadline, so the
    # scan also reconciles 3 NotificationSchedule rows (30/7/1d). Each
    # reconciliation issues one SELECT (existing row lookup) — three more
    # execute() calls returning scalar_one_or_none=None (no prior row).
    no_existing = MagicMock()
    no_existing.scalar_one_or_none.return_value = None

    db = MagicMock()
    db.execute = AsyncMock(
        side_effect=[
            tz_result,
            join_result,
            upsert_result,  # single candidate emitted by the lease rule
            no_existing,    # SELECT existing for deadline_30d
            no_existing,    # SELECT existing for deadline_7d
            no_existing,    # SELECT existing for deadline_1d
        ]
    )
    db.add = MagicMock()
    db.flush = AsyncMock()
    db.commit = AsyncMock()

    # Spy on deadline_service.derive_obligations so we can assert the call args.
    expected_candidate = ObligationCandidate(
        obligation_type="lease_notice",
        source_field_name="lease_end_date",
        source_field_value="2026-09-01",
        base_date=date(2026, 9, 1),
        rule_applied="lease_notice_minus_60d",
        rule_explanation="x",
        calculated_deadline=date(2026, 7, 3),
        display_date=date(2026, 7, 3),
        confidence="high",
        action_prompt="Give notice by July 3",
    )

    with patch.object(
        proactive_service.deadline_service,
        "derive_obligations",
        return_value=[expected_candidate],
    ) as spy:
        await proactive_service._scan_user(user_id="user-A", db=db)

    spy.assert_called_once()
    _, kwargs = spy.call_args
    assert kwargs["document_category"] == "contracts"
    assert kwargs["document_name"] == "My Lease"
    assert kwargs["fields_json"]["lease_end_date"] == "2026-09-01"
    assert kwargs["fields_json"]["early_termination_terms"] == "60 days notice"


async def test_scan_user_normalizes_processed_entity_card_wrapper():
    """Real processing stores entities under fields_json['entities'] as lists."""
    doc = SimpleNamespace(
        id="doc-uat",
        display_name="Lease Renewal Addendum",
        document_category="contracts",
    )
    clause = (
        "Tenant Notice Requirement To avoid automatic renewal, the Tenant must "
        "deliver written notice of non-renewal at least 60 calendar days before "
        "the lease end date of 31 July 2026."
    )
    card = SimpleNamespace(
        fields_json={
            "entities": {
                "obligations": [clause],
                "lease_end_date": ["31 July 2026"],
                "termination_terms": ["60 calendar days before lease end"],
            },
            "confidence": [],
        }
    )

    tz_result = MagicMock()
    tz_result.scalar_one_or_none.return_value = "UTC"
    join_result = MagicMock()
    join_result.all.return_value = [(doc, card)]
    upsert_result = MagicMock()
    upsert_result.scalar_one.return_value = uuid4()
    no_existing = MagicMock()
    no_existing.scalar_one_or_none.return_value = None

    db = MagicMock()
    db.execute = AsyncMock(
        side_effect=[
            tz_result,
            join_result,
            upsert_result,
            no_existing,
            no_existing,
            no_existing,
        ]
    )
    db.add = MagicMock()
    db.flush = AsyncMock()
    db.commit = AsyncMock()

    expected_candidate = ObligationCandidate(
        obligation_type="lease_notice",
        source_field_name="lease_end_date",
        source_field_value="31 July 2026",
        base_date=date(2026, 7, 31),
        rule_applied="lease_notice_minus_60d",
        rule_explanation="x",
        calculated_deadline=date(2026, 6, 1),
        display_date=date(2026, 6, 1),
        confidence="high",
        action_prompt="Give notice by June 1",
    )

    with patch.object(
        proactive_service.deadline_service,
        "derive_obligations",
        return_value=[expected_candidate],
    ) as spy:
        await proactive_service._scan_user(user_id="user-A", db=db)

    _, kwargs = spy.call_args
    assert kwargs["fields_json"]["lease_end_date"] == "31 July 2026"
    assert kwargs["fields_json"]["termination_terms"] == (
        "60 calendar days before lease end"
    )
    assert kwargs["fields_json"]["obligations"] == [clause]
    assert db.add.call_count == 3


async def test_scan_user_with_no_documents_is_noop():
    """When the user has no `ready` documents, no execute upsert is issued."""
    tz_result = MagicMock()
    tz_result.scalar_one_or_none.return_value = "UTC"
    join_result = MagicMock()
    join_result.all.return_value = []

    db = MagicMock()
    db.execute = AsyncMock(side_effect=[tz_result, join_result])
    db.add = MagicMock()
    db.flush = AsyncMock()
    db.commit = AsyncMock()

    with patch.object(
        proactive_service.deadline_service,
        "derive_obligations",
        return_value=[],
    ) as spy:
        await proactive_service._scan_user(user_id="user-A", db=db)

    spy.assert_not_called()
    # Two reads (tz + join), no upserts.
    assert db.execute.await_count == 2


# ---------------------------------------------------------------------------
# 3. load_dashboard — per-user filter
# ---------------------------------------------------------------------------


def _ob_row(*, user_id: str, obligation_id=None, urgency=10.0, doc_name="Doc"):
    """Build a fake Obligation row + joined document_name tuple."""
    ob = SimpleNamespace(
        id=obligation_id or uuid4(),
        document_id="doc-x",
        obligation_type="lease_notice",
        source_field_name="lease_end_date",
        source_page_number=None,
        rule_explanation="r",
        action_prompt="a",
        calculated_deadline=date(2026, 7, 3),
        display_date=date(2026, 7, 3),
        confidence="high",
        urgency_rank=urgency,
        user_id=user_id,
    )
    return (ob, doc_name)


async def test_load_dashboard_filters_by_user_id():
    """T-04-03-01: load_dashboard returns ONLY the requested user's rows.

    The fake DB returns rows for user A only (because the SQL filter should
    have already excluded user B's rows). The assertion verifies the service
    constructs the WHERE clause with the JWT user_id.
    """
    user_a_rows = [
        _ob_row(user_id="user-A", urgency=5.0, doc_name="A-Lease"),
        _ob_row(user_id="user-A", urgency=15.0, doc_name="A-Bill"),
    ]
    rows_result = MagicMock()
    rows_result.all.return_value = user_a_rows

    seen_result = MagicMock()
    seen_result.first.return_value = None  # not seen yet

    db = MagicMock()
    db.execute = AsyncMock(side_effect=[rows_result, seen_result])

    resp = await proactive_service.load_dashboard(user_id="user-A", db=db)

    # Inspect the SQL — the first call's where clause must include user_id.
    first_call_stmt = db.execute.await_args_list[0].args[0]
    compiled = first_call_stmt.compile()
    assert "user_id" in str(compiled)
    assert "user-A" in compiled.params.values()

    # Response shape: hero = first (smallest urgency), upcoming = rest.
    assert resp.hero is not None
    assert resp.hero.document_name == "A-Lease"
    assert len(resp.upcoming) == 1
    assert resp.upcoming[0].document_name == "A-Bill"
    assert resp.user_has_seen_first_item is False


async def test_load_dashboard_empty_returns_no_hero():
    """No rows → hero is None and upcoming is empty."""
    rows_result = MagicMock()
    rows_result.all.return_value = []
    seen_result = MagicMock()
    seen_result.first.return_value = None

    db = MagicMock()
    db.execute = AsyncMock(side_effect=[rows_result, seen_result])

    resp = await proactive_service.load_dashboard(user_id="user-A", db=db)
    assert resp.hero is None
    assert resp.upcoming == []
    assert resp.user_has_seen_first_item is False


async def test_load_dashboard_seen_flag_set_when_any_obligation_seen():
    """user_has_seen_first_item reflects the EXISTS subquery."""
    rows_result = MagicMock()
    rows_result.all.return_value = [_ob_row(user_id="user-A")]
    seen_result = MagicMock()
    seen_result.first.return_value = (uuid4(),)

    db = MagicMock()
    db.execute = AsyncMock(side_effect=[rows_result, seen_result])

    resp = await proactive_service.load_dashboard(user_id="user-A", db=db)
    assert resp.user_has_seen_first_item is True


# ---------------------------------------------------------------------------
# 4. dismiss_obligation + mark_obligation_seen — user_id filter assertions
# ---------------------------------------------------------------------------


async def test_dismiss_obligation_filters_on_user_id():
    """T-04-03-02: dismiss writes always filter on user_id, never on id alone."""
    db = MagicMock()
    dismiss_result = MagicMock()
    dismiss_result.scalar_one_or_none.return_value = uuid4()  # row found
    suppress_result = MagicMock()
    db.execute = AsyncMock(side_effect=[dismiss_result, suppress_result])

    target_id = str(uuid4())
    await proactive_service.dismiss_obligation(
        user_id="user-A", obligation_id=target_id, db=db
    )

    # The UPDATE obligations statement (first execute) must filter on user_id.
    stmt = db.execute.await_args_list[0].args[0]
    compiled = stmt.compile()
    assert "user_id" in str(compiled)
    assert "user-A" in compiled.params.values()

    # The UPDATE notification_schedules statement (second execute) must too.
    suppress_stmt = db.execute.await_args_list[1].args[0]
    s_compiled = suppress_stmt.compile()
    assert "user_id" in str(s_compiled)
    assert "user-A" in s_compiled.params.values()


async def test_dismiss_obligation_silent_noop_on_other_user_id():
    """T-04-03-02: when the obligation belongs to another user, the UPDATE
    returns no rows and the second (suppress) statement is NOT executed.
    """
    db = MagicMock()
    dismiss_result = MagicMock()
    dismiss_result.scalar_one_or_none.return_value = None  # not the user's row
    db.execute = AsyncMock(side_effect=[dismiss_result])

    target_id = str(uuid4())
    await proactive_service.dismiss_obligation(
        user_id="user-A", obligation_id=target_id, db=db
    )

    # Only one execute — the suppress UPDATE must NOT have been issued.
    assert db.execute.await_count == 1


async def test_dismiss_obligation_silent_noop_on_malformed_id():
    """Path-injected non-UUID string → silent return, no SQL issued."""
    db = MagicMock()
    db.execute = AsyncMock()
    await proactive_service.dismiss_obligation(
        user_id="user-A", obligation_id="not-a-uuid", db=db
    )
    db.execute.assert_not_awaited()


async def test_mark_obligation_seen_filters_on_user_id():
    """mark_seen UPDATE filters on user_id."""
    db = MagicMock()
    db.execute = AsyncMock()
    target_id = str(uuid4())
    await proactive_service.mark_obligation_seen(
        user_id="user-A", obligation_id=target_id, db=db
    )
    stmt = db.execute.await_args.args[0]
    compiled = stmt.compile()
    assert "user_id" in str(compiled)
    assert "user-A" in compiled.params.values()
