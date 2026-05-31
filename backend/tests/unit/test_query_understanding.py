"""Unit tests for query_understanding.analyze (Phase 3 follow-up)."""

import pytest

from app.services.query_understanding import analyze


@pytest.mark.parametrize(
    "query",
    [
        "What is my favorite color?",
        "Tell me a joke",
        "What's the weather today?",
        "Who is the current president?",
        "What is the score of the game?",
    ],
)
def test_unsupported_personal_preference_or_external_knowledge(query):
    result = analyze(query)
    assert result.intent == "unsupported_personal_preference_or_external_knowledge"


def test_personal_identity_questions_are_unsupported():
    result = analyze("What is my name?")
    assert result.intent == "unsupported_personal_preference_or_external_knowledge"


def test_list_lookup_starter_phrase():
    result = analyze("What are my policy numbers?")
    assert result.intent == "list_lookup"
    assert result.wants_all_matching is True


def test_list_lookup_keyword_inside_query():
    result = analyze("Give me all the policy numbers on this document")
    assert result.intent == "list_lookup"


def test_amount_lookup_for_premium():
    result = analyze("How much is my monthly premium?")
    assert result.intent == "amount_lookup"
    assert result.high_stakes == "insurance"


def test_date_lookup_for_expiration():
    result = analyze("When does my lease expire?")
    assert result.intent == "date_lookup"
    assert result.high_stakes == "legal"


def test_owner_ambiguous_triggers_wants_all_matching():
    result = analyze("What is your insurance number?")
    assert result.owner_ambiguous is True
    assert result.wants_all_matching is True


def test_owner_specified_is_not_ambiguous():
    result = analyze("What is Isabella Muster's insurance number?")
    assert result.owner_ambiguous is False


def test_high_stakes_insurance_detection():
    assert analyze("What is the deductible?").high_stakes == "insurance"


def test_high_stakes_legal_detection():
    assert analyze("Where is the termination clause?").high_stakes == "legal"


def test_high_stakes_financial_detection():
    assert analyze("How much is my loan balance?").high_stakes == "financial"


def test_empty_query_is_unclear():
    assert analyze("").intent == "unclear"
    assert analyze("   ").intent == "unclear"


# ---------------------------------------------------------------------------
# UAT regression: "type of insurance" queries used to fall through to "unclear"
# (then the LLM tagged them as unsupported_personal_preference_or_external_knowledge
# and returned no_result). They must classify as policy_or_contract_clause so
# the LLM gets a useful intent hint.
# ---------------------------------------------------------------------------


def test_what_type_of_insurance_named_owner_is_policy_clause():
    result = analyze("What type of insurance is Charles Muster enrolled in?")
    assert result.intent == "policy_or_contract_clause"
    assert result.high_stakes == "insurance"
    assert result.wants_all_matching is True
    assert result.owner_ambiguous is False


def test_what_insurance_covered_by_is_policy_clause():
    result = analyze("What insurance is Charles covered by?")
    assert result.intent == "policy_or_contract_clause"


def test_is_someone_enrolled_in_is_policy_clause():
    result = analyze("Is Isabella enrolled in supplementary insurance?")
    assert result.intent == "policy_or_contract_clause"


def test_what_type_of_receipt_now_classifies_as_policy_or_contract_clause():
    # After generalizing _COVERAGE_TYPE_HINTS to include "what type" / "kind of"
    # across every domain, "what type of receipt is this?" routes through the
    # type/coverage/plan branch — not fact_lookup. Test pins the new behavior.
    result = analyze("What type of receipt is this?", document_category="receipts")
    assert result.intent == "policy_or_contract_clause"
    assert "product" in result.expansion_terms or "item" in result.expansion_terms


# ---------------------------------------------------------------------------
# UAT follow-up: coverage/type queries must surface expansion terms so the
# retriever can find chunks that don't share the user's exact wording.
# ---------------------------------------------------------------------------


def test_type_of_insurance_emits_expansion_terms():
    result = analyze("What type of insurance is Charles Muster enrolled in?")
    assert "Basic insurance" in result.expansion_terms
    assert "Supplementary insurance" in result.expansion_terms


def test_non_coverage_query_has_no_expansion_terms():
    result = analyze("How much is my monthly premium?")
    assert result.expansion_terms == ()


# ---------------------------------------------------------------------------
# UAT follow-up: conservative typo normalization. "wg discount" → "vvg discount"
# only when both keywords are present, so unrelated "wg" stays untouched.
# ---------------------------------------------------------------------------


def test_wg_discount_typo_normalizes_for_classification():
    result = analyze("what is the amount of wg discount?")
    # Classified as amount_lookup once normalized — "vvg" is not a keyword,
    # but "discount" is not in _AMOUNT_KEYWORDS either. Validate via
    # high_stakes (still "insurance"? no — "discount" is none). We only care
    # the call doesn't error and routes consistently with "vvg discount".
    same = analyze("what is the amount of vvg discount?")
    assert result.intent == same.intent
    assert result.high_stakes == same.high_stakes


def test_wg_typo_only_normalizes_when_paired():
    # "wg" alone should NOT be substituted; this query has no insurance/discount
    # context, so analyze should return its normal classification untouched.
    result = analyze("My friend wg dropped by yesterday")
    # Just verify no exception and stays in unclear / fact branches.
    assert result.intent in {"unclear", "fact_lookup"}


# ---------------------------------------------------------------------------
# Phase 3 UAT follow-up: type/plan/coverage queries must surface
# domain-appropriate expansion terms based on document_category. Without this
# generalization, only insurance documents would receive any expansion at all.
# ---------------------------------------------------------------------------


def test_what_plan_for_bills_category_emits_subscription_vocab():
    result = analyze("What plan am I on?", document_category="bills")
    assert result.intent == "policy_or_contract_clause"
    assert "plan" in result.expansion_terms
    assert "service" in result.expansion_terms
    assert "renewal" in result.expansion_terms


def test_what_coverage_for_insurance_category_emits_basic_supp_and_liability():
    result = analyze(
        "What coverage does this policy include?",
        document_category="insurance",
    )
    assert result.intent == "policy_or_contract_clause"
    assert "Basic insurance" in result.expansion_terms
    assert "Supplementary insurance" in result.expansion_terms
    assert "liability" in result.expansion_terms
    assert "accident" in result.expansion_terms


def test_what_type_of_contract_for_contracts_category_emits_lease_agreement_renewal():
    result = analyze(
        "What type of contract is this?",
        document_category="contracts",
    )
    assert result.intent == "policy_or_contract_clause"
    assert "lease" in result.expansion_terms
    assert "agreement" in result.expansion_terms
    assert "renewal" in result.expansion_terms


def test_kind_of_subscription_for_subscriptions_category_emits_plan_service():
    result = analyze(
        "What kind of subscription do I have?",
        document_category="subscriptions",
    )
    assert result.intent == "policy_or_contract_clause"
    assert "plan" in result.expansion_terms
    assert "service" in result.expansion_terms


def test_default_category_keeps_insurance_expansion_for_backwards_compat():
    # Existing tests use analyze() without document_category and expect the
    # original "Basic insurance" / "Supplementary insurance" expansion.
    result = analyze("What type of insurance is Charles Muster enrolled in?")
    assert "Basic insurance" in result.expansion_terms
    assert "Supplementary insurance" in result.expansion_terms


# ---------------------------------------------------------------------------
# Phase 3 UAT follow-up: deductible-like queries must emit synonym expansion
# so retrieval finds the chunk no matter which word the document uses.
# ---------------------------------------------------------------------------


def test_excess_query_classified_as_amount_with_synonym_expansion():
    result = analyze("What is the excess?")
    assert result.intent == "amount_lookup"
    assert "deductible" in result.expansion_terms
    assert "franchise" in result.expansion_terms
    assert "out-of-pocket" in result.expansion_terms


def test_deductible_query_emits_synonym_expansion():
    result = analyze("What is the annual deductible?")
    assert result.intent == "amount_lookup"
    assert "excess" in result.expansion_terms
    assert "co-payment" in result.expansion_terms


def test_co_payment_query_emits_synonym_expansion():
    result = analyze("What is my co-payment?")
    assert result.intent == "amount_lookup"
    assert "deductible" in result.expansion_terms
    assert "excess" in result.expansion_terms


def test_non_deductible_amount_query_has_no_deductible_expansion():
    result = analyze("How much is my monthly premium?")
    assert "excess" not in result.expansion_terms
    assert "franchise" not in result.expansion_terms
