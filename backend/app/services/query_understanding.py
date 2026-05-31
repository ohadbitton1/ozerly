"""Pure-function query understanding for Phase 3 Grounded Q&A.

Returns a QueryAnalysis classifying the user query into intent + high-stakes
category + completeness hints. No LLM call is made here — this gate runs before
retrieval to short-circuit obviously unsupported queries (e.g. "favorite color").

Used by qa_service.ask in stage 1 of the pipeline.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

QueryIntent = Literal[
    "fact_lookup",
    "list_lookup",
    "amount_lookup",
    "date_lookup",
    "policy_or_contract_clause",
    "unsupported_personal_preference_or_external_knowledge",
    "unclear",
]

HighStakesCategory = Literal["insurance", "legal", "financial", "none"]


@dataclass(frozen=True)
class QueryAnalysis:
    intent: QueryIntent
    high_stakes: HighStakesCategory
    wants_all_matching: bool
    owner_ambiguous: bool
    expansion_terms: tuple[str, ...] = ()


_UNSUPPORTED_PHRASES = (
    "favorite color", "favourite color", "favorite food", "favourite food",
    "favorite song", "favourite song", "favorite movie", "favourite movie",
    "favorite team", "favourite team", "favorite book", "favourite book",
    "favorite hobby", "favourite hobby",
    "weather", "forecast",
    "current president", "current prime minister",
    "stock price", "exchange rate",
    "score of the game", "who won", "who is winning",
    "what time is it", "what day is it",
    "tell me a joke", "tell a joke",
    "what is the meaning of life",
)

_PERSONAL_IDENTITY_PHRASES = (
    "what is my name", "what's my name", "whats my name",
    "what is my age", "what's my age",
    "where do i live", "what is my address",
    "what is my phone number", "what's my phone number",
    "what is my email",
)

_LIST_STARTERS = (
    "what are", "list", "show me all", "show all", "tell me all",
    "give me all", "all of", "every", "which all",
)
_LIST_KEYWORDS = ("all the", " all ", "list of", "every one", "each of")

_AMOUNT_KEYWORDS = (
    "how much", "premium", "deductible", "total", "amount", "price",
    "cost", "fee", "rent", "balance", "due", "payment", "co-payment",
    "copayment", "copay", "excess", "franchise", "out-of-pocket",
    "out of pocket", "self-payment", "self payment", "participation",
    "chf", "usd", "eur", "gbp", "ils", "nis", "$", "€", "£", "₪",
)

_DATE_KEYWORDS = (
    "when", "what date", "what day", "expires", "expiration",
    "expiry", "due", "renewal", "renew", "valid until", "valid from",
    "start date", "end date",
)

_INSURANCE_KEYWORDS = (
    "insurance", "policy", "coverage", "premium", "deductible",
    "co-payment", "copayment", "policy holder", "policyholder",
    "claim", "insurer",
)

_LEGAL_KEYWORDS = (
    "lease", "contract", "clause", "agreement", "tenancy", "tenant",
    "landlord", "lessor", "lessee", "termination", "renewal terms",
    "obligation", "liability",
)

_FINANCIAL_KEYWORDS = (
    "loan", "mortgage", "debt", "interest rate", "apr", "credit",
    "invoice", "bill", "tax", "refund", "owe", "balance due",
)

_POLICY_CLAUSE_KEYWORDS = (
    "clause", "section", "paragraph", "terms and conditions",
    "what does it say about", "what is stated about",
)

_AMBIGUOUS_OWNER_HINTS = (
    "your insurance", "your policy", "your premium", "your deductible",
    "the insurance number", "the policy number",
    "my insurance number", "my policy number",
    "our insurance", "our policy",
)

_COVERAGE_TYPE_HINTS = (
    # Insurance phrasings (kept for backwards compat with existing tests)
    "type of insurance", "insurance type",
    "kind of insurance", "what insurance",
    "type of coverage", "kind of coverage",
    "enrolled in", "covered by", "covered for",
    # Generic type/plan/coverage/category phrasings that work across domains
    "what type", "what kind", "kind of",
    "what plan", "what coverage", "what category",
    "what package", "what service", "what product",
    "what subscription", "what contract", "what agreement",
)

# Per-category expansion vocabularies for type/plan/coverage queries.
# These are appended to the retrieval query only — the LLM still sees the
# original user question. They give the BM25/semantic retrievers the words a
# document is likely to use when the user phrases the question abstractly
# (e.g., "what type" against an insurance policy that literally lists
# "Basic insurance" / "Supplementary insurance").
_EXPANSION_TERMS_BY_CATEGORY: dict[str, tuple[str, ...]] = {
    "insurance": (
        "Basic insurance", "Supplementary insurance",
        "insurance pursuant", "policy basic", "policy supplementary",
        "coverage", "deductible", "co-payment", "excess",
        "hospital", "liability", "accident",
    ),
    "contracts": (
        "lease", "rental", "agreement", "renewal", "termination",
        "parties", "obligations", "notice period",
    ),
    "receipts": (
        "product", "item", "merchant", "purchase", "warranty", "amount",
    ),
    "bills": (
        "plan", "service", "renewal", "billing frequency",
        "cancellation", "provider", "amount",
    ),
    "subscriptions": (
        "plan", "service", "renewal", "billing frequency",
        "cancellation", "provider",
    ),
    "warranties": (
        "warranty", "product", "term", "coverage", "manufacturer",
    ),
    "manuals": (
        "product", "model", "manufacturer",
    ),
    # Default keeps the original insurance vocabulary so unscoped queries
    # against an insurance-shaped corpus continue to work and the existing
    # regression tests stay green.
    "default": (
        "Basic insurance", "Supplementary insurance",
        "insurance pursuant", "policy basic", "policy supplementary",
        "coverage", "plan", "policy", "agreement",
    ),
}

# Hints that point at deductible-like financial obligations across every
# domain. When matched, we expand the retrieval query with the full synonym
# set so the retriever finds the chunk regardless of which term the document
# actually uses ("excess", "franchise", "out-of-pocket", etc.).
_DEDUCTIBLE_LIKE_HINTS = (
    "deductible", "excess", "franchise",
    "co-payment", "co payment", "copay", "copayment",
    "out-of-pocket", "out of pocket",
    "self-payment", "self payment",
    "participation",
)

_DEDUCTIBLE_LIKE_EXPANSION_TERMS: tuple[str, ...] = (
    "deductible", "annual deductible", "excess", "franchise",
    "co-payment", "copayment", "out-of-pocket", "self-payment",
    "participation", "maximum co-payment",
)

# Conservative typo normalization. Only fires when both keywords are present,
# so "wg discount" / "wg insurance" maps onto VVG without touching unrelated
# uses of "wg".
_TYPO_NORMALIZATIONS: tuple[tuple[str, str], ...] = (
    ("wg discount", "vvg discount"),
    ("wg insurance", "vvg insurance"),
)

_NAMED_OWNER_REGEX = re.compile(r"\b[A-Z][a-z]+(?:\s+[A-Z][a-z]+)+(?:'s)?\b")


def analyze(query: str, document_category: str = "default") -> QueryAnalysis:
    """Classify a user query without calling an LLM.

    Args:
        query: The raw user query string.
        document_category: The category of the document being queried (e.g.
            "insurance", "contracts", "receipts"). Drives the per-category
            expansion vocabulary so type/plan/coverage queries can surface
            chunks regardless of how the document phrases the same concept.
            Defaults to "default" which keeps the original behavior.

    Returns:
        QueryAnalysis with intent, high_stakes category, and completeness hints.
    """
    normalized = (query or "").strip().lower()
    normalized = _normalize_typos(normalized)
    if not normalized:
        return QueryAnalysis(
            intent="unclear",
            high_stakes="none",
            wants_all_matching=False,
            owner_ambiguous=False,
        )

    high_stakes = _detect_high_stakes(normalized)

    if _is_unsupported(normalized):
        return QueryAnalysis(
            intent="unsupported_personal_preference_or_external_knowledge",
            high_stakes=high_stakes,
            wants_all_matching=False,
            owner_ambiguous=False,
        )

    has_named_owner = bool(_NAMED_OWNER_REGEX.search(query or ""))
    owner_ambiguous = (
        any(hint in normalized for hint in _AMBIGUOUS_OWNER_HINTS)
        and not has_named_owner
    )

    if _is_list_query(normalized):
        intent: QueryIntent = "list_lookup"
        wants_all_matching = True
    elif _matches_any(normalized, _COVERAGE_TYPE_HINTS):
        intent = "policy_or_contract_clause"
        wants_all_matching = True
    elif _matches_any(normalized, _POLICY_CLAUSE_KEYWORDS):
        intent = "policy_or_contract_clause"
        wants_all_matching = False
    elif _matches_any(normalized, _AMOUNT_KEYWORDS):
        intent = "amount_lookup"
        wants_all_matching = False
    elif _matches_any(normalized, _DATE_KEYWORDS):
        intent = "date_lookup"
        wants_all_matching = False
    elif normalized.startswith((
        "what is", "what's", "whats", "who is", "who's",
        "what type", "what kind",
    )):
        intent = "fact_lookup"
        wants_all_matching = False
    else:
        intent = "unclear"
        wants_all_matching = False

    if owner_ambiguous:
        wants_all_matching = True

    expansion_terms: tuple[str, ...] = ()
    category_key = (document_category or "default").lower()
    if _matches_any(normalized, _COVERAGE_TYPE_HINTS):
        expansion_terms = _EXPANSION_TERMS_BY_CATEGORY.get(
            category_key, _EXPANSION_TERMS_BY_CATEGORY["default"]
        )
    if _matches_any(normalized, _DEDUCTIBLE_LIKE_HINTS):
        # Merge synonyms in; tuple uniquification preserves order so the
        # retrieval query stays deterministic.
        seen: set[str] = set()
        merged: list[str] = []
        for term in (*expansion_terms, *_DEDUCTIBLE_LIKE_EXPANSION_TERMS):
            key = term.lower()
            if key in seen:
                continue
            seen.add(key)
            merged.append(term)
        expansion_terms = tuple(merged)

    return QueryAnalysis(
        intent=intent,
        high_stakes=high_stakes,
        wants_all_matching=wants_all_matching,
        owner_ambiguous=owner_ambiguous,
        expansion_terms=expansion_terms,
    )


def normalize_typos(normalized: str) -> str:
    """Apply conservative insurance-abbreviation typo fixes.

    Only substitutes when both halves of the pair are present in the query,
    so unrelated uses of "wg" are left untouched. Public so qa_service can
    apply the same normalization to the retrieval query.
    """
    if not normalized:
        return normalized
    result = normalized
    for typo, replacement in _TYPO_NORMALIZATIONS:
        if typo in result:
            result = result.replace(typo, replacement)
    return result


def _normalize_typos(normalized: str) -> str:
    """Backwards-compat alias; analyze() still calls the private name."""
    return normalize_typos(normalized)


def _is_unsupported(normalized: str) -> bool:
    if any(phrase in normalized for phrase in _UNSUPPORTED_PHRASES):
        return True
    if any(phrase in normalized for phrase in _PERSONAL_IDENTITY_PHRASES):
        return True
    return False


def _is_list_query(normalized: str) -> bool:
    if any(normalized.startswith(starter) for starter in _LIST_STARTERS):
        return True
    if any(keyword in normalized for keyword in _LIST_KEYWORDS):
        return True
    return False


def _detect_high_stakes(normalized: str) -> HighStakesCategory:
    if _matches_any(normalized, _INSURANCE_KEYWORDS):
        return "insurance"
    if _matches_any(normalized, _LEGAL_KEYWORDS):
        return "legal"
    if _matches_any(normalized, _FINANCIAL_KEYWORDS):
        return "financial"
    return "none"


def _matches_any(text: str, terms: tuple[str, ...]) -> bool:
    return any(term in text for term in terms)
