"""Test fixture for the three-holder insurance regression scenario.

Mirrors the OCR text and EntityCard contents of insurance-policy-example.pdf —
Charles/Isabella/Melanie Muster with policy numbers 100 452 956 / 957 / 958,
total monthly premium CHF 863.55, monthly payment frequency, valid as of
01.01.2024. Page 2 carries the annual deductible (CHF 2500); page 4 carries
the VVG discount (CHF 7.50). These additional pages exist so source-page
specificity tests can verify citation page numbers other than 1.

The PDF binary itself lives under backend/evals/corpus/insurance/ and is not
required for unit tests.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Iterable

INSURANCE_DOC_ID = "doc-insurance-001"
INSURANCE_USER_ID = "test-user-uid-001"
INSURANCE_DOC_NAME = "insurance-policy-example.pdf"

# Canonical OCR text — emulates a tabular insurance policy page with three
# holders, total premium, payment frequency, and validity. Newlines and
# whitespace mirror the production OCR output the entity extractor sees.
INSURANCE_OCR_TEXT = """Helsana Versicherungen AG
Valid as of 01.01.2024

Insurance No.
Charles Muster       100 452 956
Isabella Muster      100 452 957
Melanie Muster       100 452 958

Basic insurance
Supplementary insurance — Charles Muster

Total monthly premium in CHF payable by you 863.55
Payment frequency: monthly
"""

INSURANCE_OCR_TEXT_PAGE_2 = """Annual deductible per holder
Annual deductible CHF 2500
Co-payment 10% of remaining costs
"""

INSURANCE_OCR_TEXT_PAGE_4 = """Discounts and credits

Your total discount VVG is CHF 7.50
"""

# Page metadata for nodes/fixtures
_PAGE_TEXT_BY_NUMBER: dict[int, str] = {
    1: INSURANCE_OCR_TEXT,
    2: INSURANCE_OCR_TEXT_PAGE_2,
    4: INSURANCE_OCR_TEXT_PAGE_4,
}

# Default page per structured field — citation page must come from here, not
# always page 1. This is the heart of the source-page specificity regression.
_FIELD_PAGE_NUMBER: dict[str, int] = {
    "policy_numbers": 1,
    "parties": 1,
    "total_monthly_premium": 1,
    "payment_frequency": 1,
    "valid_from": 1,
    "provider": 1,
    "annual_deductible": 2,
    "vvg_discount": 4,
}


def insurance_chunks(
    *,
    document_id: str = INSURANCE_DOC_ID,
    user_id: str = INSURANCE_USER_ID,
) -> list[SimpleNamespace]:
    """Return the OCR text split into chunks (one per indexed page)."""
    chunks: list[SimpleNamespace] = []
    for page_number, text in _PAGE_TEXT_BY_NUMBER.items():
        chunks.append(
            SimpleNamespace(
                node_id=f"chunk-insurance-{page_number}",
                text=text,
                metadata={
                    "document_id": document_id,
                    "user_id": user_id,
                    "document_name": INSURANCE_DOC_NAME,
                    "document_category": "insurance",
                    "page_number": page_number,
                    "ocr_confidence": 0.97,
                    "source_type": "chunk",
                },
            )
        )
    return chunks


def insurance_entity_card(
    *,
    document_id: str = INSURANCE_DOC_ID,
    user_id: str = INSURANCE_USER_ID,
) -> SimpleNamespace:
    """Return the EntityCard contents that processing_service would persist."""
    return SimpleNamespace(
        id="entity-card-insurance-001",
        document_id=document_id,
        user_id=user_id,
        card_version=1,
        fields_json={
            "entities": {
                "policy_numbers": [
                    "Charles Muster - 100 452 956",
                    "Isabella Muster - 100 452 957",
                    "Melanie Muster - 100 452 958",
                ],
                "parties": ["Charles Muster", "Isabella Muster", "Melanie Muster"],
                "total_monthly_premium": ["CHF 863.55"],
                "payment_frequency": ["monthly"],
                "valid_from": ["01.01.2024"],
                "provider": ["Helsana"],
                "annual_deductible": ["CHF 2500"],
                "vvg_discount": ["CHF 7.50"],
            },
            "confidence": [
                {"field_name": "policy_numbers", "confidence": 0.99},
                {"field_name": "total_monthly_premium", "confidence": 0.99},
                {"field_name": "payment_frequency", "confidence": 0.99},
                {"field_name": "annual_deductible", "confidence": 0.99},
                {"field_name": "vvg_discount", "confidence": 0.99},
            ],
        },
    )


def insurance_source_nodes(
    *,
    document_id: str = INSURANCE_DOC_ID,
    user_id: str = INSURANCE_USER_ID,
    include_chunk: bool = True,
    include_entities: Iterable[str] = ("policy_numbers", "total_monthly_premium", "payment_frequency"),
) -> list[SimpleNamespace]:
    """Return retrieval-shape source_nodes (.node, .score) for the seeded fixture."""
    nodes: list[SimpleNamespace] = []
    card = insurance_entity_card(document_id=document_id, user_id=user_id)
    entities = card.fields_json["entities"]
    for field_name in include_entities:
        page_number = _FIELD_PAGE_NUMBER.get(field_name, 1)
        for index, value in enumerate(entities.get(field_name, [])):
            label = field_name.replace("_", " ")
            text = f"{label}: {value}"
            nodes.append(
                SimpleNamespace(
                    score=1.0,
                    node=SimpleNamespace(
                        node_id=f"entity:{card.id}:{field_name}:{index}",
                        text=text,
                        metadata={
                            "document_id": document_id,
                            "document_name": INSURANCE_DOC_NAME,
                            "document_category": "insurance",
                            "page_number": page_number,
                            "ocr_confidence": 0.99,
                            "source_type": "structured_field",
                            "field_name": field_name,
                        },
                    ),
                )
            )
    if include_chunk:
        nodes.append(
            SimpleNamespace(
                score=0.82,
                node=SimpleNamespace(
                    node_id="chunk-insurance-1",
                    text=INSURANCE_OCR_TEXT,
                    metadata={
                        "document_id": document_id,
                        "document_name": INSURANCE_DOC_NAME,
                        "document_category": "insurance",
                        "page_number": 1,
                        "ocr_confidence": 0.97,
                        "source_type": "chunk",
                    },
                ),
            )
        )
    return nodes
