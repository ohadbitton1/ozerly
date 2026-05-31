"""
Entity extraction pipeline — extracts structured field families from OCR text.

Uses deterministic regex rules for Phase 2 MVP. All 8 field families are always
returned (as empty lists when not found). This avoids downstream KeyError risks
and makes the extraction contract explicit.

Field families:
  dates, amounts, parties, obligations, coverage_limits, policy_numbers,
  renewal_windows, serial_numbers, provider, valid_from, total_monthly_premium,
  payment_frequency, deductible, co_payment

Threat mitigations:
  T-02-15: Entity schema is validated before storing; unknown keys are dropped.
  T-02-13: Extracted values are not logged; only field names and count are logged.
"""

import re
import logging
from typing import Dict, List

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Regex patterns for each field family
# ---------------------------------------------------------------------------

# ISO dates, US dates (MM/DD/YYYY, MM-DD-YYYY), written dates ("June 1, 2026")
_DATE_PATTERNS = [
    r"\b\d{4}-\d{2}-\d{2}\b",
    r"\b\d{1,2}[/\-]\d{1,2}[/\-]\d{2,4}\b",
    r"\b(?:January|February|March|April|May|June|July|August|September|October|November|December)"
    r"\s+\d{1,2},?\s+\d{4}\b",
    r"\b(?:Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+\d{1,2},?\s+\d{4}\b",
    # Day-first: "18 June 2026" / "18 Jun 2026"
    r"\b\d{1,2}\s+(?:January|February|March|April|May|June|July|August|September|October|November|December)"
    r"\s+\d{4}\b",
    r"\b\d{1,2}\s+(?:Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+\d{4}\b",
]

# Dollar amounts and percentage-based amounts
_AMOUNT_PATTERNS = [
    r"\$[\d,]+(?:\.\d{1,2})?(?:/month|/year|/mo|/yr)?",
    r"USD\s*[\d,]+(?:\.\d{1,2})?",
    r"\b[\d,]+(?:\.\d{1,2})?\s*(?:dollars?|USD)\b",
    r"\b\d+(?:\.\d{1,2})?\s*%\s*(?:per\s+annum|annual|interest)\b",
]

# Named party patterns: "between X and Y", "Lessor:", "Insured:", etc.
_PARTY_PATTERNS = [
    r"(?:Landlord|Lessor|Tenant|Lessee|Insured|Insurer|Policyholder|Buyer|Seller|"
    r"Owner|Contractor|Client|Party)[: \t]+([A-Z][a-zA-Z \t,\.]+?)(?:\n|,|and\b|\bhereinafter)",
    r"between[ \t]+([A-Z][a-zA-Z \t]+?)[ \t]+and[ \t]+([A-Z][a-zA-Z \t]+?)(?:[ \t]*,|[ \t]*\(|[ \t]*who)",
]

# Obligation sentences: "shall", "must", "is required to", "agrees to"
_OBLIGATION_PATTERNS = [
    r"[A-Z][^.!?]*(?:\bshall\b|\bmust\b|\bagrees?\s+to\b|\bis\s+required\s+to\b)[^.!?]*[.!?]",
]

# Coverage limit patterns
_COVERAGE_PATTERNS = [
    r"(?:coverage|limit)\s*(?:of|:)?\s*\$[\d,]+(?:\.\d{1,2})?",
    r"\$[\d,]+(?:\.\d{1,2})?\s*(?:coverage|limit|per\s+occurrence|aggregate)",
    r"(?:maximum|max)\s+(?:coverage|benefit)\s*(?:of|:)?\s*\$[\d,]+",
]

# Policy number patterns
_POLICY_PATTERNS = [
    r"(?:insurance|policy|claim|certificate)\s*(?:no\.?|number|#)\s*[: \t#]*([A-Z0-9][A-Z0-9\- ]{3,})",
]

# Renewal window patterns
_RENEWAL_PATTERNS = [
    r"(?:renew|renewal|auto.?renew)\s*(?:date|on|by)?\s*[:\s]*(\d{4}-\d{2}-\d{2}|\d{1,2}[/\-]\d{1,2}[/\-]\d{2,4})",
    r"(?:expires?|expiration|expiry)\s*(?:date)?\s*[:\s]*(\d{4}-\d{2}-\d{2}|\d{1,2}[/\-]\d{1,2}[/\-]\d{2,4})",
    r"(?:renewal|renews)\s+(?:automatically\s+)?(?:on|by)?\s*"
    r"([A-Z][a-z]+\s+\d{1,2},?\s+\d{4}|\d{4}-\d{2}-\d{2})",
]

# Serial / model number patterns
_SERIAL_PATTERNS = [
    r"(?:serial\s+(?:no\.?|number|#)|S/N)\s*[:\s#]*([A-Z0-9\-]{4,})",
    r"(?:model\s+(?:no\.?|number|#))\s*[:\s#]*([A-Z0-9\-]{4,})",
    r"(?:product\s+(?:id|identifier))\s*[:\s#]*([A-Z0-9\-]{4,})",
]

# Precompile all patterns
_COMPILED = {
    "dates": [re.compile(p, re.IGNORECASE) for p in _DATE_PATTERNS],
    "amounts": [re.compile(p, re.IGNORECASE) for p in _AMOUNT_PATTERNS],
    "parties": [re.compile(p, re.IGNORECASE | re.MULTILINE) for p in _PARTY_PATTERNS],
    "obligations": [re.compile(p, re.IGNORECASE) for p in _OBLIGATION_PATTERNS],
    "coverage_limits": [re.compile(p, re.IGNORECASE) for p in _COVERAGE_PATTERNS],
    "policy_numbers": [re.compile(p, re.IGNORECASE) for p in _POLICY_PATTERNS],
    "renewal_windows": [re.compile(p, re.IGNORECASE) for p in _RENEWAL_PATTERNS],
    "serial_numbers": [re.compile(p, re.IGNORECASE) for p in _SERIAL_PATTERNS],
    "provider": [re.compile(r"\b(Helsana(?:\s+Versicherungen\s+AG)?)\b", re.IGNORECASE)],
    "valid_from": [
        re.compile(
            r"(?:valid\s+as\s+of|effective\s+(?:from|date)|valid\s+from)\s*[:\s]*"
            r"(\d{1,2}[./-]\d{1,2}[./-]\d{2,4})",
            re.IGNORECASE,
        )
    ],
    "total_monthly_premium": [
        re.compile(
            r"(?:total\s+monthly\s+premium(?:\s+in\s+CHF)?(?:\s+payable\s+by\s+you)?|monthly\s+premium)"
            r"\s*[:\s]*((?:CHF\s+)?[\d'’`,]+(?:\.\d{1,2})?)",
            re.IGNORECASE,
        )
    ],
    "payment_frequency": [
        re.compile(r"(?:payment\s+frequency|payable)\s*[:\s]*(monthly|quarterly|annually|yearly)", re.IGNORECASE),
        re.compile(r"\b(monthly)\s+premium\b", re.IGNORECASE),
    ],
    # Multi-currency, multi-alias. The currency token (CHF/USD/EUR/GBP/ILS/NIS
    # or $/€/£/₪) may sit before or after the amount and is preserved by the
    # downstream normalizer so evidence reads "EUR 500" / "$2,500" / "CHF 2500"
    # exactly as the document does. A short bridge (of/is/=/maximum) is
    # tolerated between the alias and the amount so phrasings like "excess of
    # EUR 500" and "Out-of-pocket maximum: ILS 3000" both extract cleanly.
    "deductible": [
        # "<alias> [bridge] <amount>" form.
        re.compile(
            r"(?:annual\s+)?(?:deductible|excess|franchise|"
            r"out[-\s]?of[-\s]?pocket|self[-\s]?payment|participation|"
            r"maximum\s+co[-\s]?payment)"
            r"(?:\s+(?:of|is|equals?|=|max(?:imum)?|per\s+year|per\s+claim))?"
            r"\s*[:\s]*"
            r"((?:CHF|USD|EUR|GBP|ILS|NIS|[\$€£₪])\s*[\d'’`,]+(?:\.\d{1,2})?(?:\.-)?"
            r"|[\d'’`,]+(?:\.\d{1,2})?(?:\.-)?\s*(?:CHF|USD|EUR|GBP|ILS|NIS|[\$€£₪]))",
            re.IGNORECASE,
        ),
        # "<amount> <alias>" form (e.g., "CHF 2500 annual deductible").
        re.compile(
            r"((?:CHF|USD|EUR|GBP|ILS|NIS|[\$€£₪])\s*[\d'’`,]+(?:\.\d{1,2})?(?:\.-)?"
            r"|[\d'’`,]+(?:\.\d{1,2})?(?:\.-)?\s*(?:CHF|USD|EUR|GBP|ILS|NIS|[\$€£₪]))"
            r"\s+(?:annual\s+)?(?:deductible|excess|franchise|"
            r"out[-\s]?of[-\s]?pocket|self[-\s]?payment|participation)",
            re.IGNORECASE,
        ),
    ],
    "co_payment": [
        re.compile(
            r"(?:co-?payment|coinsurance|copay)\s*(?:is|of)?\s*[:\s]*"
            r"([0-9]+(?:\.\d+)?%"
            r"(?:[^.\n]{0,80}?(?:CHF|USD|EUR|GBP|ILS|NIS|[\$€£₪])\s*[\d'’`,]+)?)",
            re.IGNORECASE,
        ),
        re.compile(
            r"([0-9]+(?:\.\d+)?%\s+[^.\n]{0,80}?(?:max(?:imum)?\s*)?"
            r"(?:CHF|USD|EUR|GBP|ILS|NIS|[\$€£₪])\s*[\d'’`,]+)",
            re.IGNORECASE,
        ),
    ],
    "seller": [],
    "customer": [],
    "invoice_number": [
        re.compile(r"\b(?:invoice\s*(?:no\.?|number|#))\s*[:\s#]*([A-Z0-9][A-Z0-9\-]{3,})", re.IGNORECASE),
    ],
    "receipt_number": [
        re.compile(r"\b(?:receipt\s*(?:no\.?|number|#))\s*[:\s#]*([A-Z0-9][A-Z0-9\-]{3,})", re.IGNORECASE),
    ],
    "purchase_order": [
        re.compile(r"\b(?:purchase\s+order|po\s*(?:no\.?|number|#))\s*[:\s#]*([A-Z0-9][A-Z0-9\-]{3,})", re.IGNORECASE),
    ],
    "product_name": [],
    "model_number": [
        re.compile(r"\b(?:model\s*(?:no\.?|number|#)?)\s*[:\s#]*([A-Z0-9][A-Z0-9\-]{3,})", re.IGNORECASE),
    ],
    "warranty_term": [
        re.compile(r"\b(?:warranty\s+term|warranty\s+period)\s*[:\s]*(\d+\s+(?:months?|years?))", re.IGNORECASE),
    ],
    "delivery_address": [],
    "delivery_window": [],
    "installer": [],
    "service_contact": [],
    "issue_date": [],
    "payment_date": [],
    "warranty_start_date": [],
    "warranty_end_date": [],
    "subtotal": [
        re.compile(r"^\s*subtotal\s*[:\s]*(\$[\d,]+(?:\.\d{1,2})?)\s*$", re.IGNORECASE | re.MULTILINE),
    ],
    "promotional_discount": [
        re.compile(r"^\s*(?:promotional\s+discount|discount)\s*[:\s]*(-?\$[\d,]+(?:\.\d{1,2})?)\s*$", re.IGNORECASE | re.MULTILINE),
    ],
    "taxable_amount": [
        re.compile(r"^\s*taxable\s+amount\s*[:\s]*(\$[\d,]+(?:\.\d{1,2})?)\s*$", re.IGNORECASE | re.MULTILINE),
    ],
    "sales_tax": [
        re.compile(r"^\s*(?:sales\s+tax|tax)\s*[:\s]*(\$[\d,]+(?:\.\d{1,2})?)\s*$", re.IGNORECASE | re.MULTILINE),
    ],
    "total_amount_due": [
        re.compile(r"^\s*(?:total\s+amount\s+due|amount\s+due|total\s+due|grand\s+total|total)\s*[:\s]*(\$[\d,]+(?:\.\d{1,2})?)\s*$", re.IGNORECASE | re.MULTILINE),
    ],
    "amount_paid": [
        re.compile(r"^\s*(?:amount\s+paid|paid)\s*[:\s]*(\$[\d,]+(?:\.\d{1,2})?)\s*$", re.IGNORECASE | re.MULTILINE),
    ],
    "balance_due": [
        re.compile(r"^\s*balance\s+due\s*[:\s]*(\$[\d,]+(?:\.\d{1,2})?)\s*$", re.IGNORECASE | re.MULTILINE),
    ],
    "landlord": [],
    "tenant": [],
    "witness": [],
    "property_address": [],
    "property_type": [],
    "lease_start_date": [],
    "lease_end_date": [],
    "monthly_rent": [
        re.compile(r"^\s*(?:monthly\s+rent|rent)\s*[:\s]*(\$[\d,]+(?:\.\d{1,2})?)\s*$", re.IGNORECASE | re.MULTILINE),
    ],
    "security_deposit": [
        re.compile(r"^\s*security\s+deposit\s*[:\s]*(\$[\d,]+(?:\.\d{1,2})?)\s*$", re.IGNORECASE | re.MULTILINE),
    ],
    "payment_due_date": [],
    "late_fee": [
        re.compile(r"^\s*late\s+fee\s*[:\s]*(\$[\d,]+(?:\.\d{1,2})?)\s*$", re.IGNORECASE | re.MULTILINE),
    ],
    "key_deposit": [
        re.compile(r"^\s*key\s+deposit\s*[:\s]*(\$[\d,]+(?:\.\d{1,2})?)\s*$", re.IGNORECASE | re.MULTILINE),
    ],
    "total_initial_payment": [
        re.compile(r"^\s*total\s+initial\s+payment\s*[:\s]*(\$[\d,]+(?:\.\d{1,2})?)\s*$", re.IGNORECASE | re.MULTILINE),
    ],
    "approved_occupants": [],
    "utilities_responsibility": [],
    "pets_policy": [],
    "smoking_policy": [],
    "access_terms": [],
    "early_termination_terms": [],
    "termination_terms": [],
    "parking_space": [],
    "storage_locker": [],
}

# Required output keys — always present even if empty
_REQUIRED_KEYS = list(_COMPILED.keys())

_RECEIPT_FIELDS = {
    "seller", "customer", "invoice_number", "receipt_number", "purchase_order",
    "product_name", "model_number", "warranty_term", "delivery_address",
    "delivery_window", "installer", "service_contact", "issue_date", "payment_date",
    "warranty_start_date", "warranty_end_date", "subtotal", "promotional_discount",
    "taxable_amount", "sales_tax", "total_amount_due", "amount_paid", "balance_due",
    "serial_numbers",
}
_CONTRACT_FIELDS = {
    "landlord", "tenant", "witness", "property_address", "property_type",
    "lease_start_date", "lease_end_date", "monthly_rent", "security_deposit",
    "payment_due_date", "late_fee", "key_deposit", "total_initial_payment",
    "approved_occupants", "utilities_responsibility", "pets_policy",
    "smoking_policy", "access_terms", "early_termination_terms", "termination_terms",
    "parking_space", "storage_locker",
}
_INSURANCE_FIELDS = {
    "provider", "valid_from", "total_monthly_premium", "payment_frequency",
    "deductible", "co_payment", "policy_numbers", "parties", "coverage_limits",
    "renewal_windows",
}
_WARRANTY_FIELDS = {
    "warranty_start_date", "warranty_end_date", "warranty_term",
    "serial_numbers", "model_number", "product_name",
}
_GENERIC_FIELDS = {"dates", "amounts", "obligations", "coverage_limits", "renewal_windows"}

_LABEL_ALIASES = {
    "seller": ["seller", "merchant", "vendor"],
    "customer": ["customer", "buyer", "bill to", "sold to"],
    "issue_date": ["issue date", "invoice date", "date issued"],
    "payment_date": ["payment date", "paid on", "date paid"],
    "product_name": ["product", "item", "description", "product name"],
    "delivery_address": ["delivery address", "ship to"],
    "delivery_window": ["delivery window", "delivery date"],
    "installer": ["installer"],
    "service_contact": ["service contact", "support contact"],
    "warranty_start_date": ["warranty start date", "warranty start", "warranty from"],
    "warranty_end_date": [
        "warranty end date", "warranty end", "warranty until", "warranty to",
        "warranty expiration date", "warranty expiry date", "warranty expiration",
        "warranty expiry", "warranty expires",
    ],
    "warranty_term": ["warranty term", "warranty period", "warranty duration", "warranty length"],
    "landlord": ["landlord"],
    "tenant": ["tenant"],
    "witness": ["witness"],
    "property_address": ["property address", "premises", "rental property"],
    "property_type": ["property type"],
    "lease_start_date": ["lease start date", "lease start", "start date", "commencement date"],
    "lease_end_date": ["lease end date", "lease end", "end date", "expiration date"],
    "payment_due_date": ["payment due date", "rent due", "due date"],
    "approved_occupants": ["approved occupants"],
    "utilities_responsibility": ["utilities", "utilities responsibilities", "utility responsibilities"],
    "pets_policy": ["pets", "pet policy"],
    "smoking_policy": ["smoking", "smoking policy"],
    "access_terms": ["access", "entry access"],
    "early_termination_terms": ["early termination"],
    "termination_terms": ["termination"],
    "parking_space": ["parking space", "parking"],
    "storage_locker": ["storage locker", "storage"],
}
_KNOWN_LABELS = {
    label.lower()
    for labels in _LABEL_ALIASES.values()
    for label in labels
} | {
    "invoice no", "invoice number", "receipt no", "receipt number", "purchase order",
    "po", "model", "model number", "serial", "serial number", "serial / model",
    "subtotal", "promotional discount", "discount", "taxable amount", "sales tax",
    "total amount due", "amount paid", "balance due", "warranty term",
}


def extract_entities(text: str, category: str) -> Dict[str, List[str]]:
    """Extract structured entity fields from document text.

    Args:
        text: Full OCR-extracted text.
        category: Document category (used for category-specific extraction weighting).

    Returns:
        Dict with all 8 required keys. Each value is a list of extracted strings
        (may be empty if no matches found).

    T-02-15: All returned keys are from _REQUIRED_KEYS; unknown keys are never added.
    T-02-13: Extracted values are not logged.
    """
    normalized_category = (category or "").lower()
    result: Dict[str, List[str]] = {key: [] for key in _REQUIRED_KEYS}

    for field_name, patterns in _COMPILED.items():
        if not _field_allowed(field_name, normalized_category):
            continue
        matches: List[str] = []
        seen: set = set()
        for pattern in patterns:
            for m in pattern.finditer(text):
                # Prefer group(1) if available (captured value), else full match
                try:
                    value = m.group(1).strip()
                except IndexError:
                    value = m.group(0).strip()
                value = _normalize_value(field_name, value)
                # Preserve currency for amount fields when the surrounding
                # match text mentions a currency the capture group didn't pick
                # up. Multi-currency aware: CHF/USD/EUR/GBP/ILS/NIS as words,
                # plus $/€/£/₪ as glyphs.
                if field_name in {"total_monthly_premium", "deductible"}:
                    if not _value_has_currency(value):
                        currency = _detect_currency(m.group(0))
                        if currency:
                            value = f"{currency} {value}"
                if not _is_valid_value(field_name, value):
                    continue
                if value and value not in seen:
                    seen.add(value)
                    matches.append(value)
        result[field_name] = matches

    _extract_label_value_fields(text, normalized_category, result)
    if normalized_category == "insurance":
        _merge_insurance_pairs(text, result)
    _finalize_entities(result, normalized_category)

    logger.debug(
        "extract_entities complete",
        extra={
            "category": category,
            "field_counts": {k: len(v) for k, v in result.items()},
        },
    )
    return result


def _field_allowed(field_name: str, category: str) -> bool:
    if field_name in _GENERIC_FIELDS:
        return True
    if category == "receipts":
        return field_name in _RECEIPT_FIELDS
    if category == "contracts":
        return field_name in _CONTRACT_FIELDS or field_name in {"serial_numbers"}
    if category == "insurance":
        return field_name in _INSURANCE_FIELDS
    if category == "warranties":
        return field_name in _WARRANTY_FIELDS
    return field_name in _GENERIC_FIELDS


def _extract_label_value_fields(text: str, category: str, result: Dict[str, List[str]]) -> None:
    if category == "receipts":
        field_names = sorted(_RECEIPT_FIELDS - {"serial_numbers"}, key=len, reverse=True)
    elif category == "contracts":
        field_names = sorted(_CONTRACT_FIELDS, key=len, reverse=True)
    elif category == "warranties":
        field_names = sorted(_WARRANTY_FIELDS - {"serial_numbers"}, key=len, reverse=True)
    else:
        return

    lines = _non_empty_lines(text)
    for index, line in enumerate(lines):
        for field_name in field_names:
            labels = _LABEL_ALIASES.get(field_name, [])
            value = _value_for_labels(line, labels)
            if not value and _line_is_label(line, labels) and index + 1 < len(lines):
                next_line = lines[index + 1]
                if not _looks_like_label(next_line):
                    value = next_line
            if not value:
                continue
            value = _normalize_value(field_name, value)
            if _is_valid_value(field_name, value):
                _add_value(result, field_name, value)


def _non_empty_lines(text: str) -> list[str]:
    return [
        re.sub(r"\s+", " ", line).strip()
        for line in (text or "").splitlines()
        if line.strip()
    ]


def _value_for_labels(line: str, labels: list[str]) -> str:
    for label in sorted(labels, key=len, reverse=True):
        escaped = re.escape(label)
        patterns = [
            rf"^{escaped}\s*[:：]\s*(.+)$",
            rf"^{escaped}\s+[–-]\s+(.+)$",
            rf"^{escaped}\s{{2,}}(.+)$",
        ]
        for pattern in patterns:
            match = re.match(pattern, line, re.IGNORECASE)
            if match:
                return match.group(1).strip()

        strong_patterns = [
            rf"^{escaped}\s+((?:\$|-?\$|\d{{1,2}}[/.-]|\b[A-Z]{{2,}}[-A-Z0-9]*\d|[A-Z][a-z]+\s+\d{{1,2}},?\s+\d{{4}}).+)$",
        ]
        for pattern in strong_patterns:
            match = re.match(pattern, line, re.IGNORECASE)
            if match:
                return match.group(1).strip()
    return ""


def _line_is_label(line: str, labels: list[str]) -> bool:
    normalized = _normalize_label(line)
    return any(normalized == _normalize_label(label) for label in labels)


def _looks_like_label(value: str) -> bool:
    normalized = _normalize_label(value)
    if normalized in _KNOWN_LABELS:
        return True
    for label in _KNOWN_LABELS:
        prefix = f"{label} "
        if normalized.startswith(prefix) and normalized.removeprefix(prefix) in _KNOWN_LABELS:
            return True
    return False


def _normalize_label(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (value or "").lower()).strip()


def _add_value(result: Dict[str, List[str]], field_name: str, value: str) -> None:
    values = result.setdefault(field_name, [])
    if value and value not in values:
        values.append(value)


def _finalize_entities(result: Dict[str, List[str]], category: str) -> None:
    for field_name, values in list(result.items()):
        if not _field_allowed(field_name, category):
            result[field_name] = []
            continue
        cleaned: list[str] = []
        for value in values:
            normalized = _normalize_value(field_name, str(value))
            if _is_valid_value(field_name, normalized) and normalized not in cleaned:
                cleaned.append(normalized)
        result[field_name] = cleaned

    typed_dates = {
        "issue_date", "payment_date", "warranty_start_date", "warranty_end_date",
        "lease_start_date", "lease_end_date", "payment_due_date", "delivery_window",
        "valid_from",
    }
    typed_amounts = {
        "subtotal", "promotional_discount", "taxable_amount", "sales_tax",
        "total_amount_due", "amount_paid", "balance_due", "monthly_rent",
        "security_deposit", "late_fee", "key_deposit", "total_initial_payment",
        "total_monthly_premium", "deductible", "co_payment",
    }
    if any(result.get(field) for field in typed_dates):
        result["dates"] = []
    if any(result.get(field) for field in typed_amounts):
        result["amounts"] = []


def _merge_insurance_pairs(text: str, result: Dict[str, List[str]]) -> None:
    """Capture holder-to-insurance-number pairs without storing source snippets.

    Handles two layouts:
      (a) "Charles Muster ... insurance no. 100 452 956" — keyword adjacent
      (b) Tabular: "Insurance No." (or "Versicherungs-Nr.") column header
          followed by rows like "Charles Muster   100 452 956" — keyword
          appears once.
    """
    seen_numbers = set(result.get("policy_numbers") or [])
    seen_parties = set(result.get("parties") or [])

    pair_pattern = re.compile(
        r"\b([A-Z][a-zA-ZÀ-ÖØ-öø-ÿ'’-]+(?:\s+[A-Z][a-zA-ZÀ-ÖØ-öø-ÿ'’-]+){1,3})"
        r"[^\n]{0,100}?\binsurance\s*(?:no\.?|number|#)\s*[:\s#]*"
        r"(\d{3}\s+\d{3}\s+\d{3}|\d{6,12})\b",
        re.IGNORECASE,
    )
    for match in pair_pattern.finditer(text):
        _record_pair(
            name=_clean_name(match.group(1)),
            number=_normalize_policy_number(match.group(2)),
            result=result,
            seen_numbers=seen_numbers,
            seen_parties=seen_parties,
        )

    # Tabular fallback — when the document has a header line containing
    # "insurance no" / "versicherungs-nr" / "policy no", treat the following
    # block as rows of "<Name> <Number>" pairs.
    header_pattern = re.compile(
        r"^.*\b(insurance\s+(?:no\.?|number|#)|versicherungs[-\s]?nr\.?|policy\s+(?:no\.?|number|#))\b.*$",
        re.IGNORECASE | re.MULTILINE,
    )
    if header_pattern.search(text):
        row_pattern = re.compile(
            # Name must live on a single line — use horizontal whitespace only so
            # the regex never glues a header like "Insurance No." onto the next row.
            r"^[ \t]*([A-Z][A-Za-zÀ-ÖØ-öø-ÿ'’-]+(?:[ \t]+[A-Z][A-Za-zÀ-ÖØ-öø-ÿ'’-]+){1,3})"
            r"[^\n0-9]{0,40}?"
            r"(\d{3}\s+\d{3}\s+\d{3}|\d{6,12})\b",
            re.MULTILINE,
        )
        for match in row_pattern.finditer(text):
            name = _clean_name(match.group(1))
            number = _normalize_policy_number(match.group(2))
            if not number:
                continue
            # Skip lines that look like the header itself, totals, or amounts.
            row_text = match.group(0).lower()
            if any(skip in row_text for skip in (
                "total", "premium", "subtotal", "amount", "balance",
                "valid", "effective", "phone", "tel", "fax",
            )):
                continue
            _record_pair(
                name=name,
                number=number,
                result=result,
                seen_numbers=seen_numbers,
                seen_parties=seen_parties,
            )


def _record_pair(
    *,
    name: str,
    number: str,
    result: Dict[str, List[str]],
    seen_numbers: set,
    seen_parties: set,
) -> None:
    if name and name not in seen_parties:
        result.setdefault("parties", []).append(name)
        seen_parties.add(name)
    if not number:
        return
    paired_value = f"{name} - {number}" if name else number
    policy_numbers = result.setdefault("policy_numbers", [])
    if number in policy_numbers and paired_value not in policy_numbers:
        policy_numbers.remove(number)
        policy_numbers.append(paired_value)
        seen_numbers.add(paired_value)
        return
    if number not in seen_numbers and paired_value not in seen_numbers:
        policy_numbers.append(paired_value)
        seen_numbers.add(number)
        seen_numbers.add(paired_value)


_CURRENCY_WORDS = ("CHF", "USD", "EUR", "GBP", "ILS", "NIS")
_CURRENCY_GLYPHS = ("$", "€", "£", "₪")


def _value_has_currency(value: str) -> bool:
    if not value:
        return False
    upper = value.upper()
    if any(word in upper for word in _CURRENCY_WORDS):
        return True
    return any(glyph in value for glyph in _CURRENCY_GLYPHS)


def _detect_currency(text: str) -> str:
    if not text:
        return ""
    upper = text.upper()
    for word in _CURRENCY_WORDS:
        if word in upper:
            return word
    for glyph in _CURRENCY_GLYPHS:
        if glyph in text:
            return glyph
    return ""


def _normalize_value(field_name: str, value: str) -> str:
    value = re.sub(r"\s+", " ", value or "").strip(" :;,")
    if field_name == "policy_numbers":
        return _normalize_policy_number(value)
    if field_name in {"total_monthly_premium", "deductible"}:
        # Strip thousand-separators inside digits and the trailing CHF-style
        # ".-" filler, but PRESERVE any leading or trailing currency token
        # (CHF/USD/EUR/GBP/ILS/NIS/$/€/£/₪) so downstream evidence and the LLM
        # see the unit. UAT showed answers reading "863.55" without CHF.
        stripped = value.replace("'", "").replace("’", "").replace("`", "")
        stripped = re.sub(r"\.-(?=\b|$)", "", stripped)
        stripped = re.sub(r",-(?=\b|$)", "", stripped)
        normalized = re.sub(r"\s+", " ", stripped).strip()
        # If the document wrote "500 EUR", swap to "EUR 500" for consistency.
        suffix_match = re.match(
            r"^([\d,]+(?:\.\d{1,2})?)\s*(CHF|USD|EUR|GBP|ILS|NIS|[\$€£₪])$",
            normalized,
            re.IGNORECASE,
        )
        if suffix_match:
            amount, currency = suffix_match.group(1), suffix_match.group(2).upper()
            currency = currency if currency in "$€£₪" else currency.upper()
            return f"{currency} {amount}"
        return normalized
    if field_name == "provider" and value.lower() == "helsana":
        return "Helsana"
    if field_name in {"seller", "customer", "landlord", "tenant", "witness", "product_name"}:
        return _clean_name(value)
    return value


def _normalize_policy_number(value: str) -> str:
    value = re.sub(r"\s+", " ", value or "").strip(" :;,.")
    if re.fullmatch(r"\d{9,12}", value):
        groups = [value[i : i + 3] for i in range(0, len(value), 3)]
        return " ".join(groups)
    return value


def _is_valid_value(field_name: str, value: str) -> bool:
    if not value:
        return False
    if _looks_like_bad_value(value):
        return False
    if field_name == "policy_numbers":
        return bool(re.search(r"\d", value)) and bool(
            re.search(r"\b\d{3}\s+\d{3}\s+\d{3}\b|\b\d{6,12}\b|[A-Z0-9]*\d[A-Z0-9\-]{3,}", value)
        )
    if field_name == "purchase_order":
        return bool(re.fullmatch(r"PO-[A-Z0-9][A-Z0-9\-]{2,}", value, re.IGNORECASE))
    if field_name in {
        "total_monthly_premium", "deductible", "subtotal", "promotional_discount",
        "taxable_amount", "sales_tax", "total_amount_due", "amount_paid", "balance_due",
        "monthly_rent", "security_deposit", "late_fee", "key_deposit", "total_initial_payment",
    }:
        # Accept any of the supported currencies as a leading token (or a $
        # sign), or a leading/trailing currency for the deductible-family
        # which is the only field that runs through multi-currency patterns
        # today. The shape stays restrictive on purpose so OCR noise doesn't
        # leak in.
        return bool(re.fullmatch(
            r"(?:(?:CHF|USD|EUR|GBP|ILS|NIS)\s+)?-?[\$€£₪]?[\d,]+(?:\.\d{1,2})?",
            value,
            re.IGNORECASE,
        ))
    if field_name in {
        "issue_date", "payment_date", "warranty_start_date", "warranty_end_date",
        "lease_start_date", "lease_end_date",
    }:
        return _looks_like_date(value)
    if field_name in {"invoice_number", "receipt_number", "model_number", "serial_numbers"}:
        return bool(re.search(r"\d", value))
    if field_name == "co_payment":
        return "%" in value and bool(re.search(r"\d", value))
    if field_name in {"parties", "seller", "customer", "landlord", "tenant", "witness", "approved_occupants"}:
        if len(value) > 80:
            return False
        if re.search(r"\b(shall|must|agrees?|required|responsib\w*|utility|utilities|pets?|smoking|termination|access|acknowledges?|fails?|may\s+enter|promptly|paint)\b", value, re.IGNORECASE):
            return False
        return bool(re.fullmatch(r"[A-Z][A-Za-zÀ-ÖØ-öø-ÿ'’.-]+(?:[ ,]+[A-Z][A-Za-zÀ-ÖØ-öø-ÿ'’.-]+){0,5}", value))
    if field_name in {"property_address", "delivery_address"}:
        return len(value) >= 10 and not _looks_like_label(value)
    if field_name in {
        "product_name", "delivery_window", "installer", "service_contact", "property_type",
        "payment_due_date", "utilities_responsibility", "pets_policy", "smoking_policy",
        "access_terms", "early_termination_terms", "termination_terms", "parking_space",
        "storage_locker", "warranty_term",
    }:
        return len(value) >= 3 and not _looks_like_label(value)
    return True


def _clean_name(value: str) -> str:
    value = re.sub(r"\s+", " ", value or "").strip(" :;,")
    reject = {"insurance", "policy", "basic insurance", "supplementary insurance"}
    return "" if value.lower() in reject else value


def _looks_like_date(value: str) -> bool:
    months = (
        r"January|February|March|April|May|June|July|August|September|October|November|December|"
        r"Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Oct|Nov|Dec"
    )
    return bool(
        re.search(r"\b\d{4}-\d{2}-\d{2}\b", value)
        or re.search(r"\b\d{1,2}[./-]\d{1,2}[./-]\d{2,4}\b", value)
        # Month-first: "June 18, 2026"
        or re.search(rf"\b(?:{months})\s+\d{{1,2}},?\s+\d{{4}}\b", value, re.IGNORECASE)
        # Day-first: "18 June 2026"
        or re.search(rf"\b\d{{1,2}}\s+(?:{months})\s+\d{{4}}\b", value, re.IGNORECASE)
    )


def _looks_like_bad_value(value: str) -> bool:
    normalized = _normalize_label(value)
    if not normalized:
        return True
    if normalized in _KNOWN_LABELS:
        return True
    bad_fragments = {"stfach", "licy", "licies", "licyholder", "service", "signature", "representative signature"}
    if normalized in bad_fragments:
        return True
    if len(normalized) < 3 and not any(char.isdigit() for char in value):
        return True
    return False
