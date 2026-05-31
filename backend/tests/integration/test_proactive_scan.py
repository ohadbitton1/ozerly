"""Integration test for proactive_service.scan_all_users.

Covers the end-to-end scan orchestration: enumerate active users, fan out to
_scan_user for each, derive obligations via deadline_service, upsert to
obligations, reconcile 30/7/1d notification_schedules per high/medium
confidence obligation.

Strategy: real proactive_service + deadline_service code paths; the DB is a
MagicMock that returns canned rows from `execute()`. We assert that the
expected number of upsert/reconcile statements is issued and that the
reconciliation payload includes the correct event_type set.

Why mock and not run live Postgres: the existing backend test suite uses
mocked AsyncSession via dependency_overrides (see test_qa_audit_schema.py,
test_qa_isolation.py). Adopting that pattern keeps the suite hermetic and
fast (<1s) while still proving the orchestration glue is wired correctly.
For live SQL correctness we rely on the migration apply + manual smoke test
documented in 04-01-SUMMARY.md ("alembic upgrade head" + table presence).
"""

from __future__ import annotations

from datetime import date
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

from app.services import proactive_service
from app.services.deadline_service import ObligationCandidate


# ---------------------------------------------------------------------------
# Helpers — build canned execute() results for the scan stages
# ---------------------------------------------------------------------------


def _users_result(rows):
    """Stage 1 — SELECT (User.id, User.timezone) — `.all()` returns the rows."""
    result = MagicMock()
    # Rows look like (user_id, tz). Mimic SQLAlchemy Row tuple access.
    result.all.return_value = [(uid, tz) for uid, tz in rows]
    return result


def _join_result(rows):
    """Stage 2 — SELECT (Document, EntityCard) — `.all()` returns tuples."""
    result = MagicMock()
    result.all.return_value = rows
    return result


def _upsert_returning_result(new_id):
    """Stage 3 — pg_insert(...).returning(Obligation.id) — `.scalar_one()`."""
    result = MagicMock()
    result.scalar_one.return_value = new_id
    return result


def _no_existing_schedule_result():
    """Stage 5 — SELECT NotificationSchedule WHERE ... — `.scalar_one_or_none()`."""
    result = MagicMock()
    result.scalar_one_or_none.return_value = None
    return result


def _doc(*, doc_id: str, category: str = "contracts", name: str = "Doc"):
    return SimpleNamespace(
        id=doc_id, display_name=name, document_category=category
    )


def _card(fields):
    return SimpleNamespace(fields_json=fields)


# ---------------------------------------------------------------------------
# Scenario fixtures — three users, three documents each
# ---------------------------------------------------------------------------


_LEASE_FIELDS = {
    "lease_end_date": "2026-09-01",
    "early_termination_terms": "60 days notice",
}
_BILL_FIELDS = {"payment_due_date": "2026-08-15"}
_WARRANTY_FIELDS = {"warranty_end_date": "2026-12-31"}


def _three_docs_for(user: str):
    return [
        (_doc(doc_id=f"{user}-lease", category="contracts", name="Lease"), _card(_LEASE_FIELDS)),
        (_doc(doc_id=f"{user}-bill", category="bills", name="Bill"), _card(_BILL_FIELDS)),
        (_doc(doc_id=f"{user}-warranty", category="warranties", name="Warranty"), _card(_WARRANTY_FIELDS)),
    ]


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


async def test_scan_all_users_emits_one_obligation_per_eligible_document():
    """Three users × three documents each, each document emits exactly one
    obligation from deadline_service. The scan must upsert 9 rows and
    reconcile 27 (= 9 obligations × 3 reminder offsets) schedules.
    """
    users = [("user-A", "UTC"), ("user-B", "UTC"), ("user-C", "UTC")]

    # Stage 1 (users) is called ONCE for the whole scan.
    user_stage = _users_result(users)

    # Per-user side effects: 1 join + 3 upserts + 9 schedule lookups = 13 calls.
    per_user_calls: list = []
    for _ in users:
        per_user_calls.append(_join_result(_three_docs_for("u")))
        for _ in range(3):
            per_user_calls.append(_upsert_returning_result(uuid4()))
        for _ in range(9):  # 3 obligations × 3 offsets
            per_user_calls.append(_no_existing_schedule_result())

    db = MagicMock()
    db.execute = AsyncMock(side_effect=[user_stage] + per_user_calls)
    db.add = MagicMock()
    db.flush = AsyncMock()
    db.commit = AsyncMock()

    await proactive_service.scan_all_users(db=db)

    # Total execute calls: 1 (users) + 3 users × (1 join + 3 upserts + 9 lookups)
    # = 1 + 39 = 40.
    assert db.execute.await_count == 40

    # 3 commits — one per user inside _scan_user.
    assert db.commit.await_count == 3

    # 27 schedule INSERTs through db.add (3 users × 3 obligations × 3 offsets).
    assert db.add.call_count == 27

    # Each added row carries a deadline_{30,7,1}d event_type.
    event_types = {row.event_type for row in (c.args[0] for c in db.add.call_args_list)}
    assert event_types == {"deadline_30d", "deadline_7d", "deadline_1d"}


async def test_scan_all_users_skips_low_confidence_schedules():
    """Low/uncertain candidates upsert the obligation row but do NOT create
    pending notification_schedules — they appear on the dashboard only."""
    users = [("user-A", "UTC")]

    # Use a fields_json that produces a `low` confidence insurance_renewal_estimated
    # candidate (valid_from only, no renewal_windows).
    docs = [(_doc(doc_id="d-1", category="insurance", name="Policy"),
             _card({"valid_from": "2026-01-01"}))]

    user_stage = _users_result(users)
    per_user = [
        _join_result(docs),
        _upsert_returning_result(uuid4()),
    ]
    # NO _no_existing_schedule_result — low confidence skips reconciliation.

    db = MagicMock()
    db.execute = AsyncMock(side_effect=[user_stage] + per_user)
    db.add = MagicMock()
    db.flush = AsyncMock()
    db.commit = AsyncMock()

    await proactive_service.scan_all_users(db=db)

    # 1 user + 1 join + 1 upsert = 3 executes total. No schedule lookups.
    assert db.execute.await_count == 3
    # No schedule rows added.
    assert db.add.call_count == 0


async def test_scan_all_users_skips_uncertain_obligations_for_schedules():
    """raw_date_uncertain candidates are kept on the dashboard but never
    produce notification schedules (no deadline to fire on).
    """
    users = [("user-A", "UTC")]
    # Unparseable date -> D-06 raw_date_uncertain
    docs = [(_doc(doc_id="d-1", category="contracts", name="Lease"),
             _card({"lease_end_date": "not-a-date"}))]

    user_stage = _users_result(users)
    per_user = [
        _join_result(docs),
        _upsert_returning_result(uuid4()),
    ]
    db = MagicMock()
    db.execute = AsyncMock(side_effect=[user_stage] + per_user)
    db.add = MagicMock()
    db.flush = AsyncMock()
    db.commit = AsyncMock()

    await proactive_service.scan_all_users(db=db)

    assert db.execute.await_count == 3
    assert db.add.call_count == 0


async def test_scan_all_users_handles_per_user_failure_without_poisoning_batch():
    """If _scan_user raises for one user, the scan continues for the others."""
    users = [("user-A", "UTC"), ("user-B", "UTC")]

    user_stage = _users_result(users)

    # user-A: SELECT join raises mid-flight.
    # user-B: normal scan with one bill doc.
    bill_docs = [(_doc(doc_id="b-1", category="bills", name="Bill"),
                  _card(_BILL_FIELDS))]

    db = MagicMock()
    db.execute = AsyncMock(
        side_effect=[
            user_stage,
            # user-A
            RuntimeError("simulated DB blip"),
            # user-B (now we recover)
            _join_result(bill_docs),
            _upsert_returning_result(uuid4()),
            _no_existing_schedule_result(),
            _no_existing_schedule_result(),
            _no_existing_schedule_result(),
        ]
    )
    db.add = MagicMock()
    db.flush = AsyncMock()
    db.commit = AsyncMock()

    await proactive_service.scan_all_users(db=db)

    # user-B's bill -> 1 obligation -> 3 schedules
    assert db.add.call_count == 3
    # Only user-B's commit went through.
    assert db.commit.await_count == 1


async def test_scan_all_users_skips_users_with_no_documents():
    """A user with zero ready documents triggers no upserts and no schedules."""
    users = [("user-A", "UTC")]
    user_stage = _users_result(users)

    db = MagicMock()
    db.execute = AsyncMock(side_effect=[user_stage, _join_result([])])
    db.add = MagicMock()
    db.flush = AsyncMock()
    db.commit = AsyncMock()

    await proactive_service.scan_all_users(db=db)

    # 1 user-enum + 1 join only; no upserts; one commit at end of _scan_user.
    assert db.execute.await_count == 2
    assert db.add.call_count == 0
    assert db.commit.await_count == 1


async def test_scan_all_users_payload_snapshot_carries_deep_link_and_ids():
    """Reconciled schedules carry a deep_link of the form ozerly://proactive/obligation/{id}."""
    users = [("user-A", "UTC")]
    docs = [(_doc(doc_id="d-1", category="bills", name="Bill"),
             _card(_BILL_FIELDS))]

    obligation_id = uuid4()
    user_stage = _users_result(users)
    per_user = [
        _join_result(docs),
        _upsert_returning_result(obligation_id),
        _no_existing_schedule_result(),
        _no_existing_schedule_result(),
        _no_existing_schedule_result(),
    ]
    db = MagicMock()
    db.execute = AsyncMock(side_effect=[user_stage] + per_user)
    db.add = MagicMock()
    db.flush = AsyncMock()
    db.commit = AsyncMock()

    await proactive_service.scan_all_users(db=db)

    added_rows = [c.args[0] for c in db.add.call_args_list]
    assert len(added_rows) == 3
    for row in added_rows:
        snapshot = row.payload_snapshot
        assert snapshot["deep_link"] == f"ozerly://proactive/obligation/{obligation_id}"
        assert snapshot["obligation_id"] == str(obligation_id)
        assert snapshot["document_id"] == "d-1"
        assert snapshot["action_prompt"]
        # NEVER raw field values
        assert "payment_due_date" not in snapshot


async def test_scan_all_users_processed_wrapper_uat_lease_creates_schedules():
    """Processed EntityCard wrapper with UAT lease clause yields lease_notice."""
    users = [("user-A", "UTC")]
    obligation_id = uuid4()
    clause = (
        "Tenant Notice Requirement To avoid automatic renewal, the Tenant must "
        "deliver written notice of non-renewal at least 60 calendar days before "
        "the lease end date of 31 July 2026. Notice must be received by the "
        "Landlord before the required deadline."
    )
    docs = [
        (
            _doc(doc_id="uat-lease", category="contracts", name="Lease Addendum"),
            _card(
                {
                    "entities": {
                        "amounts": ["$1,450.00"],
                        "obligations": [clause],
                        "tenant": ["Test Tenant"],
                    },
                    "confidence": [],
                    "no_fields_reason": None,
                }
            ),
        )
    ]

    db = MagicMock()
    db.execute = AsyncMock(
        side_effect=[
            _users_result(users),
            _join_result(docs),
            _upsert_returning_result(obligation_id),
            _no_existing_schedule_result(),
            _no_existing_schedule_result(),
            _no_existing_schedule_result(),
        ]
    )
    db.add = MagicMock()
    db.flush = AsyncMock()
    db.commit = AsyncMock()

    await proactive_service.scan_all_users(db=db)

    assert db.add.call_count == 3
    added_rows = [c.args[0] for c in db.add.call_args_list]
    assert {row.event_type for row in added_rows} == {
        "deadline_30d",
        "deadline_7d",
        "deadline_1d",
    }
    assert all(row.obligation_id == obligation_id for row in added_rows)
    assert all(row.document_id == "uat-lease" for row in added_rows)
    assert all(
        row.payload_snapshot["action_prompt"] == "Give notice by June 1"
        for row in added_rows
    )


# ---------------------------------------------------------------------------
# One-time backfill (scripts/backfill_proactive_obligations.py)
#
# The backfill repairs documents that became `ready` BEFORE the inline trigger
# in process_document existed. It is a server-side data repair only; it reuses
# the existing scan entry points and adds no derivation logic. Idempotency
# (no duplicate rows on re-run) is a property of the SQL upsert / reconcile
# constraints exercised by the migration smoke test (see module docstring),
# not re-asserted here against the mocked session.
# ---------------------------------------------------------------------------


def _session_factory_yielding(db):
    """Patch target for AsyncSessionLocal — an `async with` that yields `db`."""
    cm = MagicMock()
    cm.__aenter__ = AsyncMock(return_value=db)
    cm.__aexit__ = AsyncMock(return_value=False)
    factory = MagicMock(return_value=cm)
    return factory


def _tz_result(tz: str):
    """_scan_user single-user path: SELECT User.timezone -> scalar_one_or_none()."""
    result = MagicMock()
    result.scalar_one_or_none.return_value = tz
    return result


async def test_scan_processed_wrapper_warranty_prose_creates_warranty_expiry():
    """A warranties doc whose expiry survives only in obligation prose still yields
    a warranty_expiry obligation + its 30/7/1d schedules (the UAT blender case)."""
    users = [("user-A", "UTC")]
    obligation_id = uuid4()
    clause = (
        "Any warranty claim or service request must be submitted before the "
        "warranty expiration date of 18 June 2026."
    )
    docs = [
        (
            _doc(doc_id="uat-warranty", category="warranties", name="Blender Warranty"),
            _card(
                {
                    "entities": {"amounts": ["$89.90"], "obligations": [clause]},
                    "confidence": [],
                    "no_fields_reason": None,
                }
            ),
        )
    ]

    db = MagicMock()
    db.execute = AsyncMock(
        side_effect=[
            _users_result(users),
            _join_result(docs),
            _upsert_returning_result(obligation_id),
            _no_existing_schedule_result(),
            _no_existing_schedule_result(),
            _no_existing_schedule_result(),
        ]
    )
    db.add = MagicMock()
    db.flush = AsyncMock()
    db.commit = AsyncMock()

    await proactive_service.scan_all_users(db=db)

    assert db.add.call_count == 3
    added_rows = [c.args[0] for c in db.add.call_args_list]
    assert {row.event_type for row in added_rows} == {
        "deadline_30d", "deadline_7d", "deadline_1d",
    }
    assert all(row.obligation_id == obligation_id for row in added_rows)
    assert all(row.document_id == "uat-warranty" for row in added_rows)
    assert all(
        row.payload_snapshot["action_prompt"] == "Warranty ends June 18"
        for row in added_rows
    )


async def test_backfill_single_user_creates_lease_notice_and_schedules():
    """Backfilling a single user with a `ready` contracts lease (and 0 existing
    obligations) derives the lease_notice obligation + its 30/7/1d schedules
    through the real _scan_user path, with NO explicit operator scan call."""
    from scripts import backfill_proactive_obligations as backfill_mod

    obligation_id = uuid4()
    docs = [
        (_doc(doc_id="uat-lease", category="contracts", name="Lease"),
         _card(_LEASE_FIELDS)),
    ]

    db = MagicMock()
    db.execute = AsyncMock(
        side_effect=[
            _tz_result("UTC"),            # User.timezone lookup (tz_name=None path)
            _join_result(docs),           # (Document, EntityCard) rows
            _upsert_returning_result(obligation_id),
            _no_existing_schedule_result(),
            _no_existing_schedule_result(),
            _no_existing_schedule_result(),
        ]
    )
    db.add = MagicMock()
    db.flush = AsyncMock()
    db.commit = AsyncMock()

    with patch.object(backfill_mod, "AsyncSessionLocal", _session_factory_yielding(db)):
        await backfill_mod.backfill(user_id="user-A")

    # One obligation -> three reminder schedules created for the pre-existing doc.
    assert db.add.call_count == 3
    added_rows = [c.args[0] for c in db.add.call_args_list]
    assert {row.event_type for row in added_rows} == {
        "deadline_30d", "deadline_7d", "deadline_1d",
    }
    assert all(row.obligation_id == obligation_id for row in added_rows)
    assert all(row.document_id == "uat-lease" for row in added_rows)


async def test_backfill_all_users_delegates_to_scan_all_users():
    """With no user_id, the backfill delegates to scan_all_users (the same entry
    point as the daily worker), opening its own session."""
    from scripts import backfill_proactive_obligations as backfill_mod

    db = MagicMock()

    with (
        patch.object(backfill_mod, "AsyncSessionLocal", _session_factory_yielding(db)),
        patch.object(
            backfill_mod.proactive_service, "scan_all_users", new_callable=AsyncMock
        ) as scan_all,
        patch.object(
            backfill_mod.proactive_service, "_scan_user", new_callable=AsyncMock
        ) as scan_user,
    ):
        await backfill_mod.backfill()

    scan_all.assert_awaited_once()
    assert scan_all.await_args.kwargs["db"] is db
    scan_user.assert_not_awaited()


async def test_backfill_single_user_delegates_to_scan_user_only():
    """With a user_id, the backfill targets that user via _scan_user and does
    NOT run the all-users scan."""
    from scripts import backfill_proactive_obligations as backfill_mod

    db = MagicMock()

    with (
        patch.object(backfill_mod, "AsyncSessionLocal", _session_factory_yielding(db)),
        patch.object(
            backfill_mod.proactive_service, "scan_all_users", new_callable=AsyncMock
        ) as scan_all,
        patch.object(
            backfill_mod.proactive_service, "_scan_user", new_callable=AsyncMock
        ) as scan_user,
    ):
        await backfill_mod.backfill(user_id="user-A")

    scan_user.assert_awaited_once()
    assert scan_user.await_args.kwargs["user_id"] == "user-A"
    assert scan_user.await_args.kwargs["db"] is db
    scan_all.assert_not_awaited()
