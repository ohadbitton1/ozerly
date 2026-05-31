"""Phase 4 deadline calculation engine — PURE rule library.

This module is **pure** — no DB, no LLM, no I/O, no network, no clock.
Determinism is required by D-05 (every calculated deadline must be traceable
to extracted fields). Uncertainty is required by D-06 (never invent a deadline
when the source field is ambiguous — surface `raw_date_uncertain` instead).

Inputs: `EntityCard.fields_json` dict + `Document.document_category` +
        `document_id` + `document_name`.

Outputs: `list[ObligationCandidate]` — frozen dataclasses ready to be upserted
         into the `obligations` table by `proactive_service`.

Rule library mirrors RESEARCH.md §"Deadline Calculation Engine" verbatim:

  contracts  → lease_notice (high) | lease_expiry (medium) | raw_date_uncertain
  insurance  → insurance_renewal (high) | insurance_renewal_estimated (low)
               | raw_date_uncertain
  warranties → warranty_expiry (high) | warranty_expiry_computed (medium)
               | raw_date_uncertain
  bills      → payment_due (high)
  subs       → cancellation_window (high) | (fallthrough)

Action-prompt formatting uses a cross-OS portable day-of-month helper
(`_format_day_of_month`) — no platform-specific format codes (I-09).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Optional

# ---------------------------------------------------------------------------
# Public types
# ---------------------------------------------------------------------------

# Confidence values per D-04/D-06. Plain `str` to mirror the rest of the
# project (citation_validator.py also keeps simple types).
Confidence = str  # "high" | "medium" | "low" | "uncertain"


@dataclass(frozen=True)
class ObligationCandidate:
    """A single derived obligation, ready for upsert into the `obligations` table.

    All fields mirror the `obligations` table columns from Plan 04-01 so the
    proactive_service scan can map dataclass → row 1:1.
    """

    obligation_type: str
    source_field_name: str
    source_field_value: str
    base_date: Optional[date]
    rule_applied: str
    rule_explanation: str
    calculated_deadline: Optional[date]
    display_date: Optional[date]
    confidence: Confidence
    action_prompt: str


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

# Defense against extracted-text injection (Threat T-04-02-04). A real-world
# notice period virtually never exceeds 12 months.
_NOTICE_PERIOD_MAX_DAYS = 365


# ---------------------------------------------------------------------------
# Internal helpers — date parsing
# ---------------------------------------------------------------------------

_DATE_FORMATS = (
    "%Y-%m-%d",  # ISO
    "%m/%d/%Y",  # US
    "%d/%m/%Y",  # EU
    "%Y/%m/%d",  # ISO with slashes
    "%B %d, %Y",  # July 31, 2026
    "%B %d %Y",  # July 31 2026
    "%b %d, %Y",  # Jul 31, 2026
    "%b %d %Y",  # Jul 31 2026
    "%d %B %Y",  # 31 July 2026
    "%d %b %Y",  # 31 Jul 2026
)

_MONTH_NAMES_RE = (
    r"January|February|March|April|May|June|July|August|September|October|"
    r"November|December|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Oct|Nov|Dec"
)
_DATE_CANDIDATE_RE = re.compile(
    rf"\b(?:"
    rf"\d{{4}}-\d{{2}}-\d{{2}}|"
    rf"\d{{1,2}}[/\-]\d{{1,2}}[/\-]\d{{2,4}}|"
    rf"(?:{_MONTH_NAMES_RE})\s+\d{{1,2}},?\s+\d{{4}}|"
    rf"\d{{1,2}}\s+(?:{_MONTH_NAMES_RE})\s+\d{{4}}"
    rf")\b",
    re.IGNORECASE,
)


def _parse_date(raw: object) -> Optional[date]:
    """Parse a string into a `date` using a small, deterministic format set.

    Returns None on any unparseable / non-string / empty input (D-06 path).
    """
    if not isinstance(raw, str):
        return None
    text = raw.strip()
    if not text:
        return None
    from datetime import datetime as _datetime

    for fmt in _DATE_FORMATS:
        try:
            return _datetime.strptime(text, fmt).date()
        except ValueError:
            continue

    for match in _DATE_CANDIDATE_RE.finditer(text):
        candidate = match.group(0)
        for fmt in _DATE_FORMATS:
            try:
                return _datetime.strptime(candidate, fmt).date()
            except ValueError:
                continue
    return None


# ---------------------------------------------------------------------------
# Internal helpers — notice-period regex
# ---------------------------------------------------------------------------

# Numeric-digit form: "60 days notice", "60-day notice", "90 days written notice"
_NOTICE_DIGIT_RE = re.compile(
    r"(\d+)\s*[- ]?\s*day(?:s)?\s+(?:written\s+)?notice",
    re.IGNORECASE,
)

# Parenthesised form: "thirty (30) days written notice" — capture the digit form
# inside the parentheses (we ignore the spelled-out word and trust the digits).
_NOTICE_PAREN_RE = re.compile(
    r"\(\s*(\d+)\s*\)\s*day(?:s)?\s+(?:written\s+)?notice",
    re.IGNORECASE,
)

# Month form: "3 month notice", "6 months notice" — multiplied by 30.
_NOTICE_MONTH_RE = re.compile(
    r"(\d+)\s*month(?:s)?\s+(?:written\s+)?notice",
    re.IGNORECASE,
)

# Explicit deadline window form: "60 calendar days before lease end".
_NOTICE_BEFORE_RE = re.compile(
    r"(\d+)\s*[- ]?\s*(?:calendar\s+)?day(?:s)?\s+before\b",
    re.IGNORECASE,
)

# "cancel 30 days before" (subscription cancellation window)
_CANCEL_NOTICE_RE = re.compile(
    r"cancel\D{0,30}?(\d+)\s*[- ]?\s*day(?:s)?",
    re.IGNORECASE,
)


def _extract_notice_days(text: object) -> Optional[int]:
    """Extract a notice-period count in days from a free-text terms field.

    Returns the MAX value when multiple notice periods appear in the same text
    (more conservative — protects the user from late-notice scenarios).

    Caps the returned value at `_NOTICE_PERIOD_MAX_DAYS` (Threat T-04-02-04).
    Returns None when no notice period is detected.
    """
    if not isinstance(text, str) or not text.strip():
        return None

    candidates: list[int] = []
    for match in _NOTICE_DIGIT_RE.finditer(text):
        candidates.append(int(match.group(1)))
    for match in _NOTICE_PAREN_RE.finditer(text):
        candidates.append(int(match.group(1)))
    for match in _NOTICE_MONTH_RE.finditer(text):
        candidates.append(int(match.group(1)) * 30)
    if "notice" in text.lower():
        for match in _NOTICE_BEFORE_RE.finditer(text):
            candidates.append(int(match.group(1)))

    if not candidates:
        return None

    # Cap each individual candidate at the max — never propagate absurd values.
    capped = [min(v, _NOTICE_PERIOD_MAX_DAYS) for v in candidates]
    return max(capped)


def _extract_cancel_window_days(text: object) -> Optional[int]:
    """Extract a 'cancel N days before' window from a subscription terms field."""
    if not isinstance(text, str) or not text.strip():
        return None
    match = _CANCEL_NOTICE_RE.search(text)
    if not match:
        return None
    days = int(match.group(1))
    return min(days, _NOTICE_PERIOD_MAX_DAYS)


# ---------------------------------------------------------------------------
# Internal helpers — date formatting (cross-OS portable; I-09)
# ---------------------------------------------------------------------------


def _format_day_of_month(d: date) -> str:
    """Return the day of month WITHOUT a leading zero, portably.

    `datetime.strftime("%d")` always pads to two digits. The POSIX and Windows
    "strip leading zero" format flags exist but differ by platform — we avoid
    them entirely (I-09) by formatting via `str(d.day)`, which is identical on
    every OS.
    """
    return str(d.day)


def _format_action_prompt(template: str, the_date: Optional[date]) -> str:
    """Substitute `{date}` in a prompt template with 'Month D' (no leading zero).

    Example:
        _format_action_prompt("Give notice by {date}", date(2026, 7, 3))
        → "Give notice by July 3"

    When `the_date` is None, the literal `{date}` is dropped (extra surrounding
    whitespace is collapsed).
    """
    if the_date is None:
        return template.replace(" {date}", "").replace("{date}", "").strip()
    formatted = f"{the_date.strftime('%B')} {_format_day_of_month(the_date)}"
    return template.replace("{date}", formatted)


# ---------------------------------------------------------------------------
# Internal helpers — uncertainty path (D-06)
# ---------------------------------------------------------------------------


def _build_uncertain(
    *,
    field_name: str,
    field_value: str,
    document_name: str,
    field_label: Optional[str] = None,
) -> ObligationCandidate:
    """Construct a `raw_date_uncertain` candidate per D-06.

    Never carries a `calculated_deadline` — always None. Carries the raw
    extracted value so the UI can show the user what we found.
    """
    label = field_label or field_name.replace("_", " ")
    return ObligationCandidate(
        obligation_type="raw_date_uncertain",
        source_field_name=field_name,
        source_field_value=str(field_value),
        base_date=None,
        rule_applied="raw_extracted_date_uncertain",
        rule_explanation=(
            "I found this date in your document but could not confirm the "
            "deadline rule. Check the source before acting."
        ),
        calculated_deadline=None,
        display_date=None,
        confidence="uncertain",
        action_prompt=f"Check {label} on {document_name}",
    )


def _text_values(raw: object) -> list[str]:
    if isinstance(raw, str):
        text = raw.strip()
        return [text] if text else []
    if isinstance(raw, list):
        return [str(item).strip() for item in raw if str(item).strip()]
    return []


def _is_explicit_lease_notice_clause(text: str) -> bool:
    lower = text.lower()
    if "notice" not in lower:
        return False
    if "lease end" not in lower:
        return False
    if not any(token in lower for token in ("non-renewal", "nonrenewal", "renewal")):
        return False
    return True


def _lease_notice_from_obligation_text(
    *, fields_json: dict, lease_end: Optional[date]
) -> tuple[Optional[date], Optional[int], Optional[str]]:
    """Extract an explicit lease notice rule from grounded obligation sentences.

    This is a narrow fallback for processed cards that surfaced a clear
    obligation sentence but did not populate typed lease fields.
    """
    for text in _text_values(fields_json.get("obligations")):
        if not _is_explicit_lease_notice_clause(text):
            continue
        notice_days = _extract_notice_days(text)
        if notice_days is None:
            continue
        resolved_lease_end = lease_end or _parse_date(text)
        if resolved_lease_end is None:
            continue
        return resolved_lease_end, notice_days, text
    return None, None, None


# ---------------------------------------------------------------------------
# Rule modules — one per document_category
# ---------------------------------------------------------------------------


def _derive_contracts(
    *, fields_json: dict, document_name: str
) -> list[ObligationCandidate]:
    out: list[ObligationCandidate] = []
    raw_lease_end = fields_json.get("lease_end_date")
    terms = fields_json.get("early_termination_terms") or fields_json.get(
        "termination_terms"
    )

    if raw_lease_end is None:
        lease_end, notice_days, source_text = _lease_notice_from_obligation_text(
            fields_json=fields_json, lease_end=None
        )
        if lease_end is None or notice_days is None or source_text is None:
            return out  # no lease_end_date or explicit fallback → nothing to derive
        deadline = lease_end - timedelta(days=notice_days)
        out.append(
            ObligationCandidate(
                obligation_type="lease_notice",
                source_field_name="obligations",
                source_field_value=source_text,
                base_date=lease_end,
                rule_applied=f"lease_notice_minus_{notice_days}d",
                rule_explanation=(
                    f"Calculated from lease end date minus {notice_days} days "
                    f"(explicit non-renewal notice clause)."
                ),
                calculated_deadline=deadline,
                display_date=deadline,
                confidence="high",
                action_prompt=_format_action_prompt(
                    "Give notice by {date}", deadline
                ),
            )
        )
        return out

    lease_end = _parse_date(raw_lease_end)
    if lease_end is None:
        # D-06 path — date present but unparseable.
        out.append(
            _build_uncertain(
                field_name="lease_end_date",
                field_value=str(raw_lease_end),
                document_name=document_name,
                field_label="lease end date",
            )
        )
        return out

    notice_days = _extract_notice_days(terms)
    fallback_source_text: Optional[str] = None
    if notice_days is None:
        _, notice_days, fallback_source_text = _lease_notice_from_obligation_text(
            fields_json=fields_json, lease_end=lease_end
        )
    if notice_days is not None:
        deadline = lease_end - timedelta(days=notice_days)
        explanation_source = (
            "explicit non-renewal notice clause"
            if fallback_source_text
            else "notice period found in early termination terms"
        )
        out.append(
            ObligationCandidate(
                obligation_type="lease_notice",
                source_field_name=(
                    "obligations" if fallback_source_text else "lease_end_date"
                ),
                source_field_value=(
                    fallback_source_text if fallback_source_text else str(raw_lease_end)
                ),
                base_date=lease_end,
                rule_applied=f"lease_notice_minus_{notice_days}d",
                rule_explanation=(
                    f"Calculated from lease end date minus {notice_days} days "
                    f"({explanation_source})."
                ),
                calculated_deadline=deadline,
                display_date=deadline,
                confidence="high",
                action_prompt=_format_action_prompt(
                    "Give notice by {date}", deadline
                ),
            )
        )
    else:
        # No parseable notice period → informational lease_expiry.
        out.append(
            ObligationCandidate(
                obligation_type="lease_expiry",
                source_field_name="lease_end_date",
                source_field_value=str(raw_lease_end),
                base_date=lease_end,
                rule_applied="lease_expiry",
                rule_explanation=(
                    "Lease end date from your contract. No notice period was "
                    "detected in the termination terms."
                ),
                calculated_deadline=lease_end,
                display_date=lease_end,
                confidence="medium",
                action_prompt=_format_action_prompt("Lease ends {date}", lease_end),
            )
        )
    return out


def _derive_insurance(
    *, fields_json: dict, document_name: str
) -> list[ObligationCandidate]:
    out: list[ObligationCandidate] = []
    renewal_windows = fields_json.get("renewal_windows") or []
    raw_valid_from = fields_json.get("valid_from")

    # 1) Best signal — explicit renewal_window date that parses.
    raw_renewal: Optional[str] = None
    if isinstance(renewal_windows, list) and renewal_windows:
        first = renewal_windows[0]
        if isinstance(first, str):
            raw_renewal = first

    if raw_renewal is not None:
        renewal_date = _parse_date(raw_renewal)
        if renewal_date is not None:
            out.append(
                ObligationCandidate(
                    obligation_type="insurance_renewal",
                    source_field_name="renewal_windows",
                    source_field_value=raw_renewal,
                    base_date=renewal_date,
                    rule_applied="insurance_renewal",
                    rule_explanation=(
                        "Renewal date taken directly from the policy renewal window."
                    ),
                    calculated_deadline=renewal_date,
                    display_date=renewal_date,
                    confidence="high",
                    action_prompt=_format_action_prompt(
                        "Insurance renews {date}", renewal_date
                    ),
                )
            )
            return out
        # Renewal window present but unparseable → D-06.
        out.append(
            _build_uncertain(
                field_name="renewal_windows",
                field_value=raw_renewal,
                document_name=document_name,
                field_label="renewal date",
            )
        )
        return out

    # 2) Fallback — valid_from + 365 days (estimated, low confidence).
    if raw_valid_from is not None:
        valid_from = _parse_date(raw_valid_from)
        if valid_from is not None:
            estimated = valid_from + timedelta(days=365)
            out.append(
                ObligationCandidate(
                    obligation_type="insurance_renewal",
                    source_field_name="valid_from",
                    source_field_value=str(raw_valid_from),
                    base_date=valid_from,
                    rule_applied="insurance_renewal_estimated",
                    rule_explanation=(
                        "Estimated renewal date — calculated as policy start date "
                        "plus 365 days. Verify against your policy."
                    ),
                    calculated_deadline=estimated,
                    display_date=estimated,
                    confidence="low",
                    action_prompt=_format_action_prompt(
                        "Insurance renews {date}", estimated
                    ),
                )
            )
    return out


_WARRANTY_TERM_MONTH_RE = re.compile(
    r"(\d+)\s*month(?:s)?", re.IGNORECASE
)
_WARRANTY_TERM_YEAR_RE = re.compile(r"(\d+)\s*year(?:s)?", re.IGNORECASE)


def _parse_warranty_term_months(raw: object) -> Optional[int]:
    """Parse '24 months' / '2 years' → integer month count."""
    if not isinstance(raw, str):
        return None
    m = _WARRANTY_TERM_MONTH_RE.search(raw)
    if m:
        return int(m.group(1))
    y = _WARRANTY_TERM_YEAR_RE.search(raw)
    if y:
        return int(y.group(1)) * 12
    return None


def _add_months(start: date, months: int) -> date:
    """Add `months` calendar months to `start` (deterministic, no dateutil dep).

    If the resulting day-of-month does not exist in the target month
    (e.g. Jan 31 + 1 month → Feb 28/29), the day is clamped to the last day
    of the target month.
    """
    import calendar as _calendar

    total = start.month - 1 + months
    new_year = start.year + total // 12
    new_month = total % 12 + 1
    last_day = _calendar.monthrange(new_year, new_month)[1]
    new_day = min(start.day, last_day)
    return date(new_year, new_month, new_day)


# Explicit warranty end/expiration context in grounded obligation prose, e.g.
# "... before the warranty expiration date of 18 June 2026." Requires the word
# "warranty" and an expiry cue within the same sentence segment (no period/newline
# between) so unrelated dates are not picked up.
_WARRANTY_EXPIRY_CONTEXT_RE = re.compile(
    r"warranty[^.\n]*?\b(?:expir\w*|ends?|valid\s+until|valid\s+through|"
    r"good\s+through|coverage\s+ends?)\b",
    re.IGNORECASE,
)


def _warranty_expiry_from_text(
    fields_json: dict,
) -> tuple[Optional[date], Optional[str]]:
    """Recover an explicit warranty expiration date from grounded obligation text.

    Narrow fallback for warranty documents that state the expiry in prose (e.g.
    "... must be submitted before the warranty expiration date of 18 June 2026.")
    rather than in a typed `warranty_end_date` field. Mirrors the lease fallback
    `_lease_notice_from_obligation_text`. Returns (date, source_text) or (None, None).
    """
    for text in _text_values(fields_json.get("obligations")):
        if not _WARRANTY_EXPIRY_CONTEXT_RE.search(text):
            continue
        parsed = _parse_date(text)
        if parsed is not None:
            return parsed, text
    return None, None


def _derive_warranties(
    *, fields_json: dict, document_name: str
) -> list[ObligationCandidate]:
    out: list[ObligationCandidate] = []
    raw_end = fields_json.get("warranty_end_date")
    raw_start = fields_json.get("warranty_start_date")
    raw_term = fields_json.get("warranty_term")

    # 1) Direct end date.
    if raw_end is not None:
        end_date = _parse_date(raw_end)
        if end_date is not None:
            out.append(
                ObligationCandidate(
                    obligation_type="warranty_expiry",
                    source_field_name="warranty_end_date",
                    source_field_value=str(raw_end),
                    base_date=end_date,
                    rule_applied="warranty_expiry",
                    rule_explanation=(
                        "Warranty end date taken directly from the document."
                    ),
                    calculated_deadline=end_date,
                    display_date=end_date,
                    confidence="high",
                    action_prompt=_format_action_prompt(
                        "Warranty ends {date}", end_date
                    ),
                )
            )
            return out

    # 2) Computed: warranty_start + warranty_term (months).
    if raw_start is not None and raw_term is not None:
        start = _parse_date(raw_start)
        months = _parse_warranty_term_months(raw_term)
        if start is not None and months is not None:
            # Calendar-correct month math (deterministic, clamps overflow days).
            computed = _add_months(start, months)
            out.append(
                ObligationCandidate(
                    obligation_type="warranty_expiry",
                    source_field_name="warranty_start_date",
                    source_field_value=str(raw_start),
                    base_date=start,
                    rule_applied="warranty_expiry_computed",
                    rule_explanation=(
                        f"Calculated from warranty start date plus {months} months."
                    ),
                    calculated_deadline=computed,
                    display_date=computed,
                    confidence="medium",
                    action_prompt=_format_action_prompt(
                        "Warranty ends {date}", computed
                    ),
                )
            )
            return out

    # 2.5) Free-text fallback: an explicit warranty expiration date stated in the
    #      grounded obligation prose (no typed warranty_end_date and no computable
    #      start+term). Mirrors the lease obligation-text fallback so prose-style
    #      warranty documents still surface a deterministic deadline.
    expiry_date, source_text = _warranty_expiry_from_text(fields_json)
    if expiry_date is not None and source_text is not None:
        out.append(
            ObligationCandidate(
                obligation_type="warranty_expiry",
                source_field_name="obligations",
                source_field_value=source_text,
                base_date=expiry_date,
                rule_applied="warranty_expiry_from_text",
                rule_explanation=(
                    "Warranty expiration date found in the document text."
                ),
                calculated_deadline=expiry_date,
                display_date=expiry_date,
                confidence="high",
                action_prompt=_format_action_prompt("Warranty ends {date}", expiry_date),
            )
        )
        return out

    # 3) D-06 fallthroughs.
    if raw_start is not None and _parse_date(raw_start) is not None:
        # We have a start date but no end date and no parseable term → uncertain.
        out.append(
            _build_uncertain(
                field_name="warranty_start_date",
                field_value=str(raw_start),
                document_name=document_name,
                field_label="warranty end date",
            )
        )
    return out


def _derive_bills(
    *, fields_json: dict, document_name: str
) -> list[ObligationCandidate]:
    out: list[ObligationCandidate] = []
    raw_due = fields_json.get("payment_due_date")
    if raw_due is None:
        return out

    due = _parse_date(raw_due)
    if due is None:
        out.append(
            _build_uncertain(
                field_name="payment_due_date",
                field_value=str(raw_due),
                document_name=document_name,
                field_label="payment due date",
            )
        )
        return out

    out.append(
        ObligationCandidate(
            obligation_type="payment_due",
            source_field_name="payment_due_date",
            source_field_value=str(raw_due),
            base_date=due,
            rule_applied="payment_due",
            rule_explanation="Payment due date taken directly from the document.",
            calculated_deadline=due,
            display_date=due,
            confidence="high",
            action_prompt=_format_action_prompt("Payment due {date}", due),
        )
    )
    return out


def _derive_subscriptions(
    *, fields_json: dict, document_name: str
) -> list[ObligationCandidate]:
    out: list[ObligationCandidate] = []
    renewal_windows = fields_json.get("renewal_windows") or []
    terms = fields_json.get("early_termination_terms") or fields_json.get(
        "termination_terms"
    )

    if not (isinstance(renewal_windows, list) and renewal_windows):
        return out
    first = renewal_windows[0]
    if not isinstance(first, str):
        return out

    renewal_date = _parse_date(first)
    if renewal_date is None:
        out.append(
            _build_uncertain(
                field_name="renewal_windows",
                field_value=first,
                document_name=document_name,
                field_label="renewal date",
            )
        )
        return out

    cancel_days = _extract_cancel_window_days(terms)
    if cancel_days is not None:
        deadline = renewal_date - timedelta(days=cancel_days)
        out.append(
            ObligationCandidate(
                obligation_type="cancellation_window",
                source_field_name="renewal_windows",
                source_field_value=first,
                base_date=renewal_date,
                rule_applied=f"subscription_cancellation_window_minus_{cancel_days}d",
                rule_explanation=(
                    f"Calculated from renewal date minus {cancel_days} days "
                    f"(cancellation window found in terms)."
                ),
                calculated_deadline=deadline,
                display_date=deadline,
                confidence="high",
                action_prompt=_format_action_prompt("Cancel by {date}", deadline),
            )
        )
    # If there's no parseable cancellation window we intentionally emit nothing —
    # subscriptions without a cancellation window are not actionable on their own.
    return out


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------

# Explicit dispatch table — keeps iteration order deterministic.
_DISPATCH = (
    ("contracts", _derive_contracts),
    ("insurance", _derive_insurance),
    ("warranties", _derive_warranties),
    ("bills", _derive_bills),
    ("subscriptions", _derive_subscriptions),
)


def derive_obligations(
    *,
    document_id: str,  # noqa: ARG001 — accepted for API symmetry with proactive_service caller
    document_category: str,
    document_name: str,
    fields_json: dict,
) -> list[ObligationCandidate]:
    """Return all obligation candidates derived from a document's extracted fields.

    Pure function: no DB, no LLM, no I/O, no clock. Same inputs → same outputs
    on every call (D-05 audit determinism).
    """
    if not isinstance(fields_json, dict):
        return []
    category = (document_category or "").strip().lower()
    out: list[ObligationCandidate] = []
    for cat, fn in _DISPATCH:
        if cat == category:
            out.extend(fn(fields_json=fields_json, document_name=document_name))
            break
    return out
