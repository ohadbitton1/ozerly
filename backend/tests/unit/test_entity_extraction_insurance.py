"""Unit tests pinning the three-holder insurance regression.

Asserts that the entity extraction pipeline now captures every policy
holder/number pair from a tabular layout, not just the first two.
"""

from app.pipeline.entity_extraction_pipeline import extract_entities
from tests.fixtures.insurance_three_holders import INSURANCE_OCR_TEXT


def test_tabular_three_holders_all_captured():
    entities = extract_entities(INSURANCE_OCR_TEXT, category="insurance")
    policy_numbers = entities.get("policy_numbers") or []
    joined = " | ".join(policy_numbers)
    assert "Charles Muster - 100 452 956" in joined
    assert "Isabella Muster - 100 452 957" in joined
    assert "Melanie Muster - 100 452 958" in joined


def test_parties_populated_from_tabular_layout():
    entities = extract_entities(INSURANCE_OCR_TEXT, category="insurance")
    parties = entities.get("parties") or []
    assert "Charles Muster" in parties
    assert "Isabella Muster" in parties
    assert "Melanie Muster" in parties


def test_total_monthly_premium_and_payment_frequency_captured():
    entities = extract_entities(INSURANCE_OCR_TEXT, category="insurance")
    premiums = entities.get("total_monthly_premium") or []
    # UAT regression: the CHF token must be preserved in the captured value so
    # downstream evidence/answer text reads "CHF 863.55", not "863.55".
    assert "CHF 863.55" in premiums
    assert "monthly" in (entities.get("payment_frequency") or [])


def test_total_monthly_premium_preserves_chf_prefix():
    entities = extract_entities(INSURANCE_OCR_TEXT, category="insurance")
    premiums = entities.get("total_monthly_premium") or []
    assert premiums, "total_monthly_premium should be extracted"
    for value in premiums:
        assert value.startswith("CHF "), (
            f"expected currency prefix on premium value, got: {value!r}"
        )


def test_valid_from_captured():
    entities = extract_entities(INSURANCE_OCR_TEXT, category="insurance")
    valid_from = entities.get("valid_from") or []
    assert any("01.01.2024" in v for v in valid_from)


# ---------------------------------------------------------------------------
# Phase 3 UAT follow-up: deductible/co_payment extraction must generalize
# across currencies and across the deductible/excess/franchise alias family.
# No Helsana/Charles/Switzerland-specific assumptions baked in.
# ---------------------------------------------------------------------------


def test_deductible_extracted_in_eur():
    text = "The policy has an excess of EUR 500."
    entities = extract_entities(text, category="insurance")
    deductibles = entities.get("deductible") or []
    assert any("EUR 500" in v for v in deductibles), deductibles


def test_deductible_extracted_in_dollars_with_thousands_separator():
    text = "Annual deductible: $2,500 per calendar year."
    entities = extract_entities(text, category="insurance")
    deductibles = entities.get("deductible") or []
    assert any("$2,500" in v or "$2500" in v for v in deductibles), deductibles


def test_deductible_extracted_via_franchise_alias_gbp():
    text = "Franchise is GBP 1000 per claim."
    entities = extract_entities(text, category="insurance")
    deductibles = entities.get("deductible") or []
    assert any("GBP 1000" in v for v in deductibles), deductibles


def test_deductible_extracted_via_out_of_pocket_alias_ils():
    text = "Out-of-pocket maximum: ILS 3000 per year."
    entities = extract_entities(text, category="insurance")
    deductibles = entities.get("deductible") or []
    assert any("ILS 3000" in v for v in deductibles), deductibles


def test_deductible_chf_still_captured_after_generalization():
    """Existing UAT scenario: 'Annual deductible CHF 2500' must keep working."""
    text = "Annual deductible per holder\nAnnual deductible CHF 2500\nCo-payment 10%"
    entities = extract_entities(text, category="insurance")
    deductibles = entities.get("deductible") or []
    assert any("CHF 2500" in v for v in deductibles), deductibles


def test_co_payment_extracted_with_usd_max():
    text = "Your co-payment is 10% up to a maximum of USD 700 per year."
    entities = extract_entities(text, category="insurance")
    co_payments = entities.get("co_payment") or []
    assert co_payments, "co_payment should be extracted"
    joined = " | ".join(co_payments)
    assert "10%" in joined
    assert "USD 700" in joined


def test_amount_normalization_swaps_suffix_currency_to_prefix():
    """A document that writes "500 EUR" should normalize to "EUR 500" so
    downstream evidence and UI render consistently.
    """
    text = "Excess: 500 EUR per occurrence."
    entities = extract_entities(text, category="insurance")
    deductibles = entities.get("deductible") or []
    assert any("EUR 500" in v for v in deductibles), deductibles
