"""
Classification pipeline — assigns one of 8 household document categories to a document.

Uses deterministic keyword/regex rules over the Phase 1 synthetic corpus.
No LLM call in Phase 2; deterministic rules are the MVP classifier.

Categories align with DOCUMENT_CATEGORIES in backend/app/models/db.py:
  contracts, bills, warranties, insurance, receipts, subscriptions, manuals, other

Threat mitigations:
  T-02-15: Category enum is validated before storing; unknown outputs are mapped to 'other'.
  T-02-13: Document text is never logged.
"""

import re
import logging
from typing import Set

logger = logging.getLogger(__name__)

# Canonical document categories — must match db.DOCUMENT_CATEGORIES exactly.
DOCUMENT_CATEGORIES: Set[str] = {
    "contracts",
    "bills",
    "warranties",
    "insurance",
    "receipts",
    "subscriptions",
    "manuals",
    "other",
}

# ---------------------------------------------------------------------------
# Keyword rule sets per category (order matters — first match wins).
# Each entry is a list of regex patterns. Any match is sufficient.
# ---------------------------------------------------------------------------

_RULES: list = [
    (
        "contracts",
        [
            r"\blease\s+agreement\b",
            r"\brental\s+agreement\b",
            r"\btenancy\s+agreement\b",
            r"\bcontract\s+(of|for|between)\b",
            r"\bagreement\s+(entered|made)\b",
            r"\blandlord\b.*\btenant\b",
            r"\bhereinafter\s+referred\b",
            r"\bterms\s+and\s+conditions\b.*\bagreement\b",
        ],
    ),
    (
        "insurance",
        [
            r"\binsurance\s+policy\b",
            r"\binsurance\s+no\.?\b",
            r"\bbasic\s+insurance\b",
            r"\bsupplementary\s+insurance\b",
            r"\bpolicy\s+number\b",
            r"\bpremium\s+amount\b",
            r"\bmonthly\s+premium\b",
            r"\bcoverage\s+(limit|period|amount)\b",
            r"\binsurer\b",
            r"\bunderwriter\b",
            r"\bdeductible\b",
            r"\bco-?payment\b",
            r"\bclaim\s+number\b",
            r"\bhelsana\b",
        ],
    ),
    (
        "warranties",
        [
            r"\bwarranty\b",
            r"\blimited\s+warranty\b",
            r"\bwarranty\s+period\b",
            r"\bwarranty\s+card\b",
            r"\bwarranty\s+expir(?:y|ation|es)\b",
            r"\bguarantee\b.*\byear\b",
            r"\bdefective\s+product\b",
            r"\bmanufacturer.s\s+warranty\b",
        ],
    ),
    (
        "receipts",
        [
            r"\breceipt\b",
            r"\breceipt\s*(?:no\.?|number|#)\b",
            r"\binvoice\s*(?:no\.?|number|#)\b.*\breceipt\b",
            r"\binvoice\s*/\s*receipt\b",
            r"\bpurchase\s+receipt\b",
            r"\btransaction\s+id\b",
            r"\bsubtotal\b",
            r"\btax\b.*\btotal\b",
            r"\bpaid\b.*\$[\d,]+",
            r"\bthank\s+you\s+for\s+(your\s+)?purchase\b",
            r"\bbalance\s+due\b",
            r"\bamount\s+paid\b",
        ],
    ),
    (
        "bills",
        [
            r"\butility\s+bill\b",
            r"\belectricity\s+bill\b",
            r"\bgas\s+bill\b",
            r"\bwater\s+bill\b",
            r"\bdue\s+date\b.*\bpayment\b",
            r"\bamount\s+due\b",
            r"\baccount\s+number\b.*\bbill\b",
            r"\binvoice\s+number\b.*\butility\b",
        ],
    ),
    (
        "subscriptions",
        [
            r"\bsubscription\b",
            r"\bmonthly\s+(billing|charge|plan)\b",
            r"\bauto.?renew\b",
            r"\bbilling\s+cycle\b",
            r"\bcancel\s+(at\s+any\s+time|anytime)\b",
            r"\bfree\s+trial\b",
            r"\brenews?\s+automatically\b",
        ],
    ),
    (
        "manuals",
        [
            r"\bowner.s\s+manual\b",
            r"\buser\s+manual\b",
            r"\binstallation\s+guide\b",
            r"\boperating\s+instructions\b",
            r"\bquick\s+start\s+guide\b",
            r"\bsafety\s+instructions\b",
            r"\btroubleshooting\b",
            r"\bmodel\s+number\b.*\bmanual\b",
        ],
    ),
]

# Compiled rule cache
_COMPILED_RULES: list = [
    (cat, [re.compile(pat, re.IGNORECASE | re.DOTALL) for pat in patterns])
    for cat, patterns in _RULES
]

# Warranties-vs-insurance disambiguation.
#
# `_RULES` is first-match-wins and evaluates insurance before warranties, so a
# product-warranty document that happens to contain a *generic* insurance keyword
# (e.g. "coverage period") was misclassified as insurance and never entered the
# warranty deadline path. We promote warranties over insurance ONLY when the
# document carries a warranty-SPECIFIC phrase AND no STRONG insurance-defining
# signal is present. A genuine insurance policy (which carries a policy number /
# premium / insurer / deductible / Helsana) therefore still classifies as
# insurance even if it mentions "warranty"; a bare "warranty" mention is not
# enough to promote (so receipts/contracts that merely note a warranty are
# unaffected). Content-driven — filename is only a weak secondary signal.
_PROMOTE_WARRANTY_PATTERNS = [
    re.compile(pat, re.IGNORECASE | re.DOTALL)
    for pat in (
        r"\blimited\s+warranty\b",
        r"\bwarranty\s+period\b",
        r"\bwarranty\s+card\b",
        r"\bwarranty\s+expir(?:y|ation|es)\b",
        r"\bmanufacturer.s\s+warranty\b",
        r"\bguarantee\b.*\byear\b",
        r"\bdefective\s+product\b",
    )
]
_STRONG_INSURANCE_PATTERNS = [
    re.compile(pat, re.IGNORECASE | re.DOTALL)
    for pat in (
        r"\binsurance\s+policy\b",
        r"\binsurance\s+no\.?\b",
        r"\bbasic\s+insurance\b",
        r"\bsupplementary\s+insurance\b",
        r"\bpolicy\s+number\b",
        r"\bpremium\s+amount\b",
        r"\bmonthly\s+premium\b",
        r"\binsurer\b",
        r"\bunderwriter\b",
        r"\bdeductible\b",
        r"\bco-?payment\b",
        r"\bclaim\s+number\b",
        r"\bhelsana\b",
    )
]


def classify_document(text: str, filename: str) -> str:
    """Classify a document into one of the 8 household categories.

    Args:
        text: Full OCR-extracted text of the document.
        filename: Original filename (used as a secondary signal).

    Returns:
        One of the strings in DOCUMENT_CATEGORIES.

    T-02-15: The returned value is always a member of DOCUMENT_CATEGORIES.
    T-02-13: Text content is never logged.
    """
    category = _apply_rules(text, filename)
    # Defensive: always validate output is in the allowed set
    if category not in DOCUMENT_CATEGORIES:
        logger.warning(
            "classify_document produced unknown category — mapping to 'other'",
            extra={"category": category},
        )
        return "other"
    return category


def _apply_rules(text: str, filename: str) -> str:
    """Apply keyword rules in priority order. Returns first match or 'other'."""
    # Combine text and filename for matching (filename provides signal when
    # text is short or low-quality OCR)
    corpus = f"{filename} {text}"

    # Warranty-specific content wins over generic insurance keywords, unless a
    # strong insurance-defining signal is also present (then it is genuinely an
    # insurance document). See _PROMOTE_WARRANTY_PATTERNS for rationale.
    if any(p.search(corpus) for p in _PROMOTE_WARRANTY_PATTERNS) and not any(
        p.search(corpus) for p in _STRONG_INSURANCE_PATTERNS
    ):
        return "warranties"

    for category, patterns in _COMPILED_RULES:
        for pattern in patterns:
            if pattern.search(corpus):
                return category

    return "other"
