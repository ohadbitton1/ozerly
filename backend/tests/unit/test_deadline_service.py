"""Unit tests for `deadline_service` — the pure rule library for Phase 4 obligations.

These tests define the contract for `derive_obligations(...)` and
`ObligationCandidate` per RESEARCH.md §"Deadline Calculation Engine":

  - One parametrized case per rule from the RESEARCH.md rule library table.
  - Explicit D-06 uncertainty paths (unparseable date → `confidence='uncertain'`,
    `calculated_deadline is None`).
  - Determinism: 100 sequential runs over identical input return identical results.
  - Notice-period regex helper: detects "thirty (30) days written notice" and picks
    the MAX value when multiple notice phrases conflict.

Written RED first (Plan 04-02 Task T01) — the import below will fail until
Task T02 creates `app/services/deadline_service.py`.
"""

from __future__ import annotations

from datetime import date

import pytest

from app.services.deadline_service import ObligationCandidate, derive_obligations


# ----------------------------------------------------------------------------
# Parametrized rule library — Tests 1-11
# ----------------------------------------------------------------------------

# (test_id, document_category, document_name, fields_json,
#  expected_type, expected_deadline, expected_confidence,
#  expected_rule_applied_substring)
RULE_CASES: list[tuple] = [
    # Test 1 — lease_notice_minus_N (high)
    (
        "lease_notice_minus_60d",
        "contracts",
        "Lease Agreement",
        {
            "lease_end_date": "2026-09-01",
            "early_termination_terms": "Tenant must give 60 days notice prior to termination.",
        },
        "lease_notice",
        date(2026, 7, 3),
        "high",
        "lease_notice",
    ),
    # Test 2 — lease_expiry (no parseable notice period) — informational, medium
    (
        "lease_expiry_no_notice",
        "contracts",
        "Lease Agreement",
        {"lease_end_date": "2026-09-01"},
        "lease_expiry",
        date(2026, 9, 1),
        "medium",
        "lease_expiry",
    ),
    # Test 3 — D-06 uncertain lease_end_date (unparseable)
    (
        "lease_uncertain_raw_date",
        "contracts",
        "Lease Agreement",
        {"lease_end_date": "next month"},
        "raw_date_uncertain",
        None,
        "uncertain",
        "raw_extracted_date",
    ),
    # Test 4 — insurance_renewal high (renewal_windows parseable)
    (
        "insurance_renewal_high",
        "insurance",
        "Auto Policy",
        {
            "valid_from": "2026-01-01",
            "payment_frequency": "yearly",
            "renewal_windows": ["2027-01-01"],
        },
        "insurance_renewal",
        date(2027, 1, 1),
        "high",
        "insurance_renewal",
    ),
    # Test 5 — insurance_renewal_estimated low (valid_from only → +365d)
    (
        "insurance_renewal_estimated",
        "insurance",
        "Auto Policy",
        {"valid_from": "2026-01-01"},
        "insurance_renewal",
        date(2027, 1, 1),
        "low",
        "insurance_renewal_estimated",
    ),
    # Test 6 — D-06 insurance uncertain (renewal_windows present but unparseable)
    (
        "insurance_uncertain",
        "insurance",
        "Auto Policy",
        {"renewal_windows": ["sometime next year"]},
        "raw_date_uncertain",
        None,
        "uncertain",
        "raw_extracted_date",
    ),
    # Test 7 — warranty_expiry direct (warranty_end_date parses)
    (
        "warranty_expiry_direct",
        "warranties",
        "Fridge Warranty",
        {"warranty_end_date": "2027-06-15"},
        "warranty_expiry",
        date(2027, 6, 15),
        "high",
        "warranty_expiry",
    ),
    # Test 8 — warranty_expiry computed (warranty_start + 24 months → 2028-01-01)
    (
        "warranty_expiry_computed",
        "warranties",
        "Fridge Warranty",
        {"warranty_start_date": "2026-01-01", "warranty_term": "24 months"},
        "warranty_expiry",
        date(2028, 1, 1),
        "medium",
        "warranty_expiry_computed",
    ),
    # Test 9 — D-06 warranty uncertain (warranty_start_date only)
    (
        "warranty_uncertain",
        "warranties",
        "Fridge Warranty",
        {"warranty_start_date": "2026-01-01"},
        "raw_date_uncertain",
        None,
        "uncertain",
        "raw_extracted_date",
    ),
    # Test 10 — payment_due (bills, high)
    (
        "payment_due_high",
        "bills",
        "Electric Bill",
        {"payment_due_date": "2026-06-15"},
        "payment_due",
        date(2026, 6, 15),
        "high",
        "payment_due",
    ),
    # Test 11 — subscription cancellation_window (high)
    (
        "subscription_cancellation_window",
        "subscriptions",
        "Streaming Service",
        {
            "renewal_windows": ["2026-12-01"],
            "early_termination_terms": "You must cancel 30 days before the renewal date.",
        },
        "cancellation_window",
        date(2026, 11, 1),
        "high",
        "cancellation_window",
    ),
]


@pytest.mark.parametrize(
    "test_id,document_category,document_name,fields_json,expected_type,"
    "expected_deadline,expected_confidence,expected_rule_applied_substring",
    RULE_CASES,
    ids=[c[0] for c in RULE_CASES],
)
def test_rule_library(
    test_id: str,
    document_category: str,
    document_name: str,
    fields_json: dict,
    expected_type: str,
    expected_deadline: date | None,
    expected_confidence: str,
    expected_rule_applied_substring: str,
) -> None:
    """Each rule library entry produces the expected ObligationCandidate."""
    candidates = derive_obligations(
        document_id="doc-1",
        document_category=document_category,
        document_name=document_name,
        fields_json=fields_json,
    )

    matching = [c for c in candidates if c.obligation_type == expected_type]
    assert matching, (
        f"[{test_id}] No candidate with obligation_type={expected_type!r}. "
        f"Got: {[c.obligation_type for c in candidates]}"
    )
    candidate = matching[0]
    assert candidate.calculated_deadline == expected_deadline, (
        f"[{test_id}] expected calculated_deadline={expected_deadline!r}, got "
        f"{candidate.calculated_deadline!r}"
    )
    assert candidate.confidence == expected_confidence, (
        f"[{test_id}] expected confidence={expected_confidence!r}, got "
        f"{candidate.confidence!r}"
    )
    assert expected_rule_applied_substring in candidate.rule_applied, (
        f"[{test_id}] expected rule_applied to contain "
        f"{expected_rule_applied_substring!r}, got {candidate.rule_applied!r}"
    )


# ----------------------------------------------------------------------------
# Test 1 specific assertions on rule_explanation + action_prompt copy (D-04)
# ----------------------------------------------------------------------------


def test_lease_notice_explanation_and_action_prompt_copy() -> None:
    """D-04: explanation mentions 'lease end date minus 60 days' AND
    action_prompt reads 'Give notice by July 3' (NOT 'July 03')."""
    candidates = derive_obligations(
        document_id="doc-lease",
        document_category="contracts",
        document_name="Apartment Lease",
        fields_json={
            "lease_end_date": "2026-09-01",
            "early_termination_terms": "60 days written notice required.",
        },
    )
    lease_notice = next(c for c in candidates if c.obligation_type == "lease_notice")

    assert "lease end date minus 60 days" in lease_notice.rule_explanation.lower(), (
        f"explanation must cite the rule used (D-04). "
        f"Got: {lease_notice.rule_explanation!r}"
    )
    assert lease_notice.action_prompt == "Give notice by July 3", (
        f"action_prompt must be 'Give notice by July 3' (no leading zero). "
        f"Got: {lease_notice.action_prompt!r}"
    )


def test_lease_notice_from_explicit_uat_obligation_text() -> None:
    """Processed UAT card fallback: explicit non-renewal clause carries the rule."""
    clause = (
        "Tenant Notice Requirement To avoid automatic renewal, the Tenant must "
        "deliver written notice of non-renewal at least 60 calendar days before "
        "the lease end date of 31 July 2026."
    )
    candidates = derive_obligations(
        document_id="doc-uat-lease",
        document_category="contracts",
        document_name="Lease Renewal Addendum",
        fields_json={"obligations": [clause]},
    )

    lease_notice = next(c for c in candidates if c.obligation_type == "lease_notice")
    assert lease_notice.base_date == date(2026, 7, 31)
    assert lease_notice.calculated_deadline == date(2026, 6, 1)
    assert lease_notice.rule_applied == "lease_notice_minus_60d"
    assert lease_notice.confidence == "high"
    assert lease_notice.source_field_name == "obligations"


def test_warranty_expiry_from_obligation_text() -> None:
    """Prose fallback: an explicit warranty expiration date stated in obligation
    text (no typed warranty_end_date) still derives a warranty_expiry deadline.

    Mirrors the UAT blender document, whose date survived only inside obligations.
    """
    clause = (
        "Any warranty claim or service request must be submitted before the "
        "warranty expiration date of 18 June 2026."
    )
    candidates = derive_obligations(
        document_id="doc-warranty-prose",
        document_category="warranties",
        document_name="Blender Warranty",
        fields_json={"obligations": [clause]},
    )

    warranty = next(c for c in candidates if c.obligation_type == "warranty_expiry")
    assert warranty.base_date == date(2026, 6, 18)
    assert warranty.calculated_deadline == date(2026, 6, 18)
    assert warranty.rule_applied == "warranty_expiry_from_text"
    assert warranty.confidence == "high"
    assert warranty.source_field_name == "obligations"
    assert warranty.action_prompt == "Warranty ends June 18"


def test_warranty_expiry_typed_date_takes_priority_over_text() -> None:
    """A typed warranty_end_date remains the primary path (high confidence direct)."""
    candidates = derive_obligations(
        document_id="doc-warranty-typed",
        document_category="warranties",
        document_name="Blender Warranty",
        fields_json={
            "warranty_end_date": "18 June 2026",
            "obligations": ["Warranty expires 18 June 2026."],
        },
    )

    warranty = next(c for c in candidates if c.obligation_type == "warranty_expiry")
    assert warranty.calculated_deadline == date(2026, 6, 18)
    assert warranty.rule_applied == "warranty_expiry"
    assert warranty.source_field_name == "warranty_end_date"


def test_warranty_expiry_fallback_rejects_unrelated_dates() -> None:
    """No warranty-expiry cue → no obligation invented from a stray date."""
    candidates = derive_obligations(
        document_id="doc-warranty-none",
        document_category="warranties",
        document_name="Blender Warranty",
        fields_json={
            "obligations": [
                "Please register your product by 1 January 2026 for support."
            ]
        },
    )

    assert candidates == []


def test_lease_notice_fallback_rejects_vague_obligation_text() -> None:
    """Fallback must not infer a deadline from generic or incomplete prose."""
    candidates = derive_obligations(
        document_id="doc-vague",
        document_category="contracts",
        document_name="Lease",
        fields_json={
            "obligations": [
                "The Tenant must comply with all renewal and notice obligations."
            ]
        },
    )

    assert candidates == []


def test_lease_notice_typed_date_uses_explicit_obligation_notice_fallback() -> None:
    """Typed lease date remains primary; explicit obligation text can supply notice."""
    candidates = derive_obligations(
        document_id="doc-typed-date",
        document_category="contracts",
        document_name="Lease",
        fields_json={
            "lease_end_date": "31 July 2026",
            "obligations": [
                "To avoid automatic renewal, Tenant must deliver written notice "
                "of non-renewal at least 60 calendar days before the lease end date."
            ],
        },
    )

    lease_notice = next(c for c in candidates if c.obligation_type == "lease_notice")
    assert lease_notice.base_date == date(2026, 7, 31)
    assert lease_notice.calculated_deadline == date(2026, 6, 1)


def test_lease_expiry_action_prompt_copy() -> None:
    """lease_expiry action_prompt reads 'Lease ends September 1' (no leading zero)."""
    candidates = derive_obligations(
        document_id="doc-lease2",
        document_category="contracts",
        document_name="Apartment Lease",
        fields_json={"lease_end_date": "2026-09-01"},
    )
    lease_expiry = next(c for c in candidates if c.obligation_type == "lease_expiry")
    assert lease_expiry.action_prompt == "Lease ends September 1", (
        f"Got: {lease_expiry.action_prompt!r}"
    )


# ----------------------------------------------------------------------------
# D-06: traceability fields are populated on uncertain path
# ----------------------------------------------------------------------------


def test_d06_uncertain_preserves_traceability_fields() -> None:
    """D-05 + D-06: uncertain rows preserve source_field_name + source_field_value
    so the UI can show the raw extracted text."""
    candidates = derive_obligations(
        document_id="doc-uncertain",
        document_category="contracts",
        document_name="My Lease",
        fields_json={"lease_end_date": "next month"},
    )
    uncertain = next(c for c in candidates if c.obligation_type == "raw_date_uncertain")
    assert uncertain.calculated_deadline is None
    assert uncertain.confidence == "uncertain"
    assert uncertain.source_field_name == "lease_end_date"
    assert uncertain.source_field_value == "next month"
    # The calm-uncertainty rule explanation per D-06.
    assert "could not confirm the deadline rule" in uncertain.rule_explanation.lower()
    # Action prompt steers the user back to the source document.
    assert "My Lease" in uncertain.action_prompt


# ----------------------------------------------------------------------------
# Test 12 — Determinism (100 runs)
# ----------------------------------------------------------------------------


def test_determinism() -> None:
    """Same input 100 times must produce identical output (D-05 audit trace)."""
    fields = {
        "lease_end_date": "2026-09-01",
        "early_termination_terms": "60 days notice",
    }
    first = derive_obligations(
        document_id="doc-d",
        document_category="contracts",
        document_name="Lease",
        fields_json=fields,
    )
    for _ in range(99):
        again = derive_obligations(
            document_id="doc-d",
            document_category="contracts",
            document_name="Lease",
            fields_json=fields,
        )
        assert again == first


# ----------------------------------------------------------------------------
# Test 13 — Notice-period regex covers "thirty (30) days written notice"
# ----------------------------------------------------------------------------


def test_notice_period_thirty_days_written_notice() -> None:
    """Regex helper must detect 'thirty (30) days written notice' as 30 days."""
    candidates = derive_obligations(
        document_id="doc-30d",
        document_category="contracts",
        document_name="Lease",
        fields_json={
            "lease_end_date": "2026-09-01",
            "early_termination_terms": "Tenant shall give thirty (30) days written notice.",
        },
    )
    lease_notice = next(c for c in candidates if c.obligation_type == "lease_notice")
    # 2026-09-01 minus 30 days = 2026-08-02
    assert lease_notice.calculated_deadline == date(2026, 8, 2), (
        f"Got: {lease_notice.calculated_deadline!r}"
    )


# ----------------------------------------------------------------------------
# Test 14 — Multiple notice periods → pick MAX (conservative)
# ----------------------------------------------------------------------------


def test_notice_period_multiple_uses_max() -> None:
    """If both '30 days' and '60 days' appear, prefer 60 (more conservative)."""
    candidates = derive_obligations(
        document_id="doc-max",
        document_category="contracts",
        document_name="Lease",
        fields_json={
            "lease_end_date": "2026-09-01",
            "early_termination_terms": (
                "Tenant must give 30 days notice for early termination "
                "and 60 days notice for end-of-lease non-renewal."
            ),
        },
    )
    lease_notice = next(c for c in candidates if c.obligation_type == "lease_notice")
    # 2026-09-01 minus 60 days = 2026-07-03
    assert lease_notice.calculated_deadline == date(2026, 7, 3), (
        f"Got: {lease_notice.calculated_deadline!r}"
    )


# ----------------------------------------------------------------------------
# I-09 — Cross-OS portable day-of-month formatting helper
# ----------------------------------------------------------------------------


def test_format_day_of_month_strips_leading_zero() -> None:
    """`_format_day_of_month` returns the day-of-month with NO leading zero,
    and `_format_action_prompt` composes 'July 3' (NOT 'July 03') on every OS.

    This avoids the platform-specific `%-d` (POSIX) / `%#d` (Windows) split.
    """
    from app.services.deadline_service import _format_action_prompt, _format_day_of_month

    assert _format_day_of_month(date(2026, 7, 3)) == "3"
    assert _format_day_of_month(date(2026, 9, 1)) == "1"
    assert _format_day_of_month(date(2026, 12, 25)) == "25"

    assert (
        _format_action_prompt("Give notice by {date}", date(2026, 7, 3))
        == "Give notice by July 3"
    )
    assert (
        _format_action_prompt("Lease ends {date}", date(2026, 9, 1))
        == "Lease ends September 1"
    )


# ----------------------------------------------------------------------------
# Threat T-04-02-04: notice period cap at 365 days
# ----------------------------------------------------------------------------


def test_notice_period_capped_at_365_days() -> None:
    """Extremely large notice values (>365) are clamped — defense against
    extracted-text injection (Threat T-04-02-04)."""
    candidates = derive_obligations(
        document_id="doc-cap",
        document_category="contracts",
        document_name="Lease",
        fields_json={
            "lease_end_date": "2026-09-01",
            # Absurd value — must be clamped or rejected so calculation stays sane.
            "early_termination_terms": "999999 days notice required",
        },
    )
    # Either we emit lease_notice with a deadline that uses the cap (365),
    # OR we fall through to lease_expiry. EITHER outcome is acceptable, but we
    # must NOT compute a calculated_deadline derived from 999999 days.
    for c in candidates:
        if c.obligation_type == "lease_notice" and c.calculated_deadline is not None:
            delta = (date(2026, 9, 1) - c.calculated_deadline).days
            assert delta <= 365, (
                f"notice-period cap violated: delta={delta} days from lease_end_date"
            )
