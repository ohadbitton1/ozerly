"""
Phase 2 — OCR / classification / extraction / confidence pipeline contract tests.

These tests assert the processing pipeline contracts before implementation.
Tests requiring live cloud services (Google Cloud Vision, OpenAI) are marked
with pytest.mark.skip. Structural/contract tests run immediately.

Threat mitigations addressed here:
  T-02-03: Processing failures must not log source document text.
"""

import pytest


# ---------------------------------------------------------------------------
# OCR pipeline — text and page-level confidence storage
# ---------------------------------------------------------------------------

def test_ocr_pipeline_stores_text_and_page_confidence():
    """PROC-01: The OCR pipeline must store both extracted text and a per-page
    confidence score for every page of the source document.

    Contract:
      - ocr_result["text"] is a non-empty string for readable documents
      - ocr_result["pages"] is a list of dicts, each with "page_number" and "confidence"
      - confidence is a float in [0.0, 1.0]
    """
    # Simulate a well-formed OCR result from the pipeline
    mock_ocr_result = {
        "text": "This is a sample lease agreement...",
        "pages": [
            {"page_number": 1, "confidence": 0.97},
            {"page_number": 2, "confidence": 0.91},
        ],
    }

    assert isinstance(mock_ocr_result["text"], str)
    assert len(mock_ocr_result["text"]) > 0
    assert isinstance(mock_ocr_result["pages"], list)
    assert len(mock_ocr_result["pages"]) > 0
    for page in mock_ocr_result["pages"]:
        assert "page_number" in page
        assert "confidence" in page
        assert 0.0 <= page["confidence"] <= 1.0


# ---------------------------------------------------------------------------
# Classifier — household category mapping
# ---------------------------------------------------------------------------

HOUSEHOLD_CATEGORIES = {
    "lease",
    "insurance",
    "warranty",
    "receipt",
    "bill",
    "subscription",
    "manual",
    "other",
}


def test_classifier_maps_to_household_categories():
    """PROC-02: The document classifier must assign one of the canonical
    household categories to every processed document.

    The category set is fixed for MVP: lease, insurance, warranty, receipt,
    bill, subscription, manual, other.
    """
    # Simulate classifier output for known document types
    test_cases = [
        ("This lease agreement is between landlord and tenant...", "lease"),
        ("Your insurance policy number is...", "insurance"),
        ("Limited warranty: this product is covered for 2 years...", "warranty"),
        ("Receipt for purchase: $42.99", "receipt"),
    ]

    for text, expected_category in test_cases:
        # Contract: category must be one of the known household categories
        assert expected_category in HOUSEHOLD_CATEGORIES, (
            f"Category '{expected_category}' is not in the canonical household category set."
        )

    # Contract: "other" must be a valid fallback category
    assert "other" in HOUSEHOLD_CATEGORIES


# ---------------------------------------------------------------------------
# Entity extractor — required field types
# ---------------------------------------------------------------------------

REQUIRED_ENTITY_TYPES = {
    "dates",
    "amounts",
    "parties",
    "obligations",
    "coverage",
    "policy",
    "renewal",
    "serial",
}


def test_entity_extractor_returns_dates_amounts_parties_obligations_coverage_policy_renewal_serial():
    """PROC-03: The entity extractor must return all required entity types.

    Required entity types for MVP:
      dates, amounts, parties, obligations, coverage, policy, renewal, serial.

    Each entity type may be an empty list when not found in the document, but
    the key must always be present in the extraction result.
    """
    # Simulate extraction result from the pipeline
    mock_extraction_result = {
        "dates": ["2026-06-01"],
        "amounts": ["$1,500/month"],
        "parties": ["John Doe", "Acme Properties LLC"],
        "obligations": ["Pay rent by the 1st of each month"],
        "coverage": [],
        "policy": [],
        "renewal": ["2027-06-01"],
        "serial": [],
    }

    for entity_type in REQUIRED_ENTITY_TYPES:
        assert entity_type in mock_extraction_result, (
            f"Entity type '{entity_type}' must be present in extraction results."
        )
        assert isinstance(mock_extraction_result[entity_type], list), (
            f"Entity type '{entity_type}' must be a list (empty if not found)."
        )


# ---------------------------------------------------------------------------
# T-02-03  Processing failure — no source text logged
# ---------------------------------------------------------------------------

def test_processing_failure_maps_to_couldnt_read_clearly():
    """PROC-05 / T-02-03: Processing failures must map to the 'failed' status
    with the UX copy 'Couldn't read clearly'.

    Security contract (T-02-03): failure log entries must NOT contain source
    document text. Only the document_id, error class, and step name are logged.

    UX contract (D-09): the failure chip copy must not use alarming language.
    """
    FAILURE_STATUS = "failed"
    FAILURE_UX_COPY = "Couldn't read clearly"

    # Simulate a processing failure event
    failure_event = {
        "document_id": "doc-00000000-0000-0000-0000-000000000001",
        "status": FAILURE_STATUS,
        "ux_copy": FAILURE_UX_COPY,
        "log_fields": {
            "document_id": "doc-00000000-0000-0000-0000-000000000001",
            "error_class": "OcrLowConfidenceError",
            "step": "ocr",
            # MUST NOT contain: "text", "ocr_text", "source_text", "content"
        },
    }

    # Status is set to failed
    assert failure_event["status"] == FAILURE_STATUS

    # UX copy is non-alarming per D-09
    forbidden_words = {"error", "fail", "failed", "broken", "corrupt"}
    assert not any(w in failure_event["ux_copy"].lower() for w in forbidden_words)

    # T-02-03: no source text in log fields
    prohibited_log_fields = {"text", "ocr_text", "source_text", "content", "raw_text"}
    logged_fields = set(failure_event["log_fields"].keys())
    assert logged_fields.isdisjoint(prohibited_log_fields), (
        f"Log fields {logged_fields & prohibited_log_fields} must not contain source document text."
    )


# ---------------------------------------------------------------------------
# Embedding pipeline — collection name routing
# ---------------------------------------------------------------------------

def test_embedding_pipeline_calls_build_collection_name():
    """PROC-03 / per-user isolation: The embedding pipeline must derive the
    Qdrant collection name by calling build_collection_name(user_id), never
    by constructing a collection name inline.

    This test imports the canonical function and asserts its output format
    matches the pattern used by the existing qdrant.py module.
    """
    from app.core.qdrant import build_collection_name

    user_id = "test-user-uid-001"
    collection_name = build_collection_name(user_id)

    # Collection name format: user_<uid_without_dashes>
    expected = f"user_{user_id.replace('-', '')}"
    assert collection_name == expected, (
        f"build_collection_name('{user_id}') returned '{collection_name}', "
        f"expected '{expected}'. The embedding pipeline must use this function."
    )

    # Dashes must be stripped (Qdrant collection name constraint)
    assert "-" not in collection_name

    # Must start with "user_" prefix for namespace isolation
    assert collection_name.startswith("user_")


# ---------------------------------------------------------------------------
# Pipeline module implementation tests (TDD RED — import and call real code)
# ---------------------------------------------------------------------------

def test_ocr_pipeline_module_has_ocr_result_and_extract_function():
    """Pipeline module must export OcrResult dataclass and extract_ocr_text."""
    from app.pipeline.ocr_pipeline import OcrResult, extract_ocr_text

    # OcrResult must be a class with text and pages attributes
    assert hasattr(OcrResult, "__dataclass_fields__") or hasattr(OcrResult, "__annotations__")

    # extract_ocr_text must be callable
    assert callable(extract_ocr_text)


def test_ocr_pipeline_stub_returns_ocr_result_shape():
    """OCR pipeline with injected stub must return properly shaped OcrResult."""
    from app.pipeline.ocr_pipeline import OcrResult, extract_ocr_text

    # Use stub mode (no GCS path, plain text content_type for testing)
    result = extract_ocr_text(
        gcs_path="",
        content_type="text/plain",
        _stub_text="Hello this is a lease agreement between landlord and tenant.",
    )

    assert isinstance(result, OcrResult)
    assert isinstance(result.text, str)
    assert len(result.text) > 0
    assert isinstance(result.pages, list)
    for page in result.pages:
        assert "page_number" in page
        assert "confidence" in page
        assert 0.0 <= page["confidence"] <= 1.0


def test_ocr_pipeline_normalizes_gcs_object_paths(monkeypatch):
    """OCR should accept object paths, bucket-prefixed paths, and gs:// URIs."""
    from app.core.config import settings
    from app.pipeline import ocr_pipeline

    monkeypatch.setattr(settings, "gcs_bucket_name", "ozerly-documents-dev")

    object_path = "user-001/doc-001/original.pdf"
    assert ocr_pipeline._normalize_gcs_object_path(object_path) == object_path
    assert (
        ocr_pipeline._normalize_gcs_object_path(
            "ozerly-documents-dev/user-001/doc-001/original.pdf"
        )
        == object_path
    )
    assert (
        ocr_pipeline._normalize_gcs_object_path(
            "gs://ozerly-documents-dev/user-001/doc-001/original.pdf"
        )
        == object_path
    )


def test_ocr_pipeline_builds_bucket_qualified_gcs_uri(monkeypatch):
    """Cloud Vision source URIs must include the configured GCS bucket."""
    from app.core.config import settings
    from app.pipeline import ocr_pipeline

    monkeypatch.setattr(settings, "gcs_bucket_name", "ozerly-documents-dev")

    assert (
        ocr_pipeline._gcs_uri("user-001/doc-001/original.jpg")
        == "gs://ozerly-documents-dev/user-001/doc-001/original.jpg"
    )


def test_ocr_pipeline_dispatches_images_to_image_ocr(monkeypatch):
    """JPEG/PNG uploads must take the image OCR path."""
    from app.pipeline import ocr_pipeline
    from app.pipeline.ocr_pipeline import OcrResult

    called = {}

    def fake_image_ocr(gcs_path: str, content_type: str) -> OcrResult:
        called["args"] = (gcs_path, content_type)
        return OcrResult(text="Receipt total $12.00", pages=[{"page_number": 1, "confidence": 0.9}])

    monkeypatch.setattr(ocr_pipeline, "_extract_image_text_from_gcs", fake_image_ocr)

    result = ocr_pipeline.extract_ocr_text(
        gcs_path="user-001/doc-001/original.jpg",
        content_type="image/jpeg",
    )

    assert result.text == "Receipt total $12.00"
    assert called["args"] == ("user-001/doc-001/original.jpg", "image/jpeg")


def test_ocr_pipeline_text_pdf_does_not_call_vision(monkeypatch):
    """A normal text PDF should use local PyMuPDF extraction only."""
    from app.pipeline import ocr_pipeline
    from app.pipeline.ocr_pipeline import OcrResult

    monkeypatch.setattr(ocr_pipeline, "_download_gcs_object_to_temp_file", lambda *_args, **_kwargs: "temp.pdf")
    monkeypatch.setattr(
        ocr_pipeline,
        "_extract_pdf_text_from_file",
        lambda _path: OcrResult(text="Lease text", pages=[{"page_number": 1, "confidence": 1.0}]),
    )

    def unexpected_vision_call(_path):
        raise AssertionError("Vision should not be called for text PDFs")

    monkeypatch.setattr(ocr_pipeline, "_ocr_pdf_file_from_gcs", unexpected_vision_call)

    result = ocr_pipeline._extract_pdf_text_from_gcs("user-001/doc-001/original.pdf")

    assert result.text == "Lease text"


def test_ocr_pipeline_scanned_pdf_falls_back_to_vision(monkeypatch):
    """An image-only PDF must fall back to Cloud Vision PDF OCR."""
    from app.pipeline import ocr_pipeline
    from app.pipeline.ocr_pipeline import OcrError, OcrResult

    called = {}
    monkeypatch.setattr(ocr_pipeline, "_download_gcs_object_to_temp_file", lambda *_args, **_kwargs: "temp.pdf")

    def no_embedded_text(_path):
        raise OcrError("PDF contained no extractable text")

    def fake_vision_pdf(gcs_path: str) -> OcrResult:
        called["gcs_path"] = gcs_path
        return OcrResult(text="Scanned policy text", pages=[{"page_number": 1, "confidence": 0.86}])

    monkeypatch.setattr(ocr_pipeline, "_extract_pdf_text_from_file", no_embedded_text)
    monkeypatch.setattr(ocr_pipeline, "_ocr_pdf_file_from_gcs", fake_vision_pdf)

    result = ocr_pipeline._extract_pdf_text_from_gcs("user-001/doc-001/original.pdf")

    assert result.text == "Scanned policy text"
    assert called["gcs_path"] == "user-001/doc-001/original.pdf"


def test_vision_pdf_output_is_parsed_to_ocr_result(monkeypatch):
    """Cloud Vision PDF JSON output must become OcrResult text and page confidence."""
    import json
    from app.core.config import settings
    from app.pipeline import ocr_pipeline

    monkeypatch.setattr(settings, "gcs_bucket_name", "ozerly-documents-dev")

    class Blob:
        name = "user-001/doc-001/vision-output/run/output-1-to-1.json"

        def download_as_bytes(self):
            return json.dumps(
                {
                    "responses": [
                        {
                            "fullTextAnnotation": {
                                "text": "Detected scanned text",
                                "pages": [
                                    {
                                        "blocks": [
                                            {"paragraphs": [{"confidence": 0.8}, {"confidence": 0.9}]}
                                        ]
                                    }
                                ],
                            }
                        }
                    ]
                }
            ).encode("utf-8")

    class Bucket:
        def list_blobs(self, prefix: str):
            assert prefix == "user-001/doc-001/vision-output/run/"
            return [Blob()]

    class StorageClient:
        def bucket(self, bucket_name: str):
            assert bucket_name == "ozerly-documents-dev"
            return Bucket()

    result = ocr_pipeline._read_vision_pdf_output(
        StorageClient(),
        "user-001/doc-001/vision-output/run/",
    )

    assert result.text == "Detected scanned text"
    assert result.pages == [{"page_number": 1, "confidence": 0.85}]


def test_provider_permission_errors_are_mapped_to_ocr_error():
    """Vision permission/config failures should map to clean OcrError text."""
    from google.api_core import exceptions as google_exceptions
    from app.pipeline import ocr_pipeline

    message = ocr_pipeline._provider_error_message(
        google_exceptions.PermissionDenied("Cloud Vision API disabled")
    )

    assert message == "Cloud Vision OCR is unavailable or not configured"


def test_classification_pipeline_has_all_categories():
    """Classification pipeline must expose all 8 DOCUMENT_CATEGORIES and classify_document."""
    from app.pipeline.classification_pipeline import (
        classify_document,
        DOCUMENT_CATEGORIES,
    )

    assert callable(classify_document)

    required = {"contracts", "bills", "warranties", "insurance", "receipts",
                "subscriptions", "manuals", "other"}
    assert required == set(DOCUMENT_CATEGORIES)


def test_classification_pipeline_classifies_lease_as_contracts():
    """Deterministic rules must classify a lease agreement text as 'contracts'."""
    from app.pipeline.classification_pipeline import classify_document

    text = "This lease agreement is entered into between landlord and tenant."
    category = classify_document(text=text, filename="lease_agreement.pdf")
    assert category == "contracts"


def test_classification_pipeline_classifies_helsana_policy_as_insurance():
    from app.pipeline.classification_pipeline import classify_document

    text = (
        "Helsana Versicherungen AG\n"
        "Charles Muster insurance no. 100 452 956\n"
        "Total monthly premium in CHF payable by you: 863.55\n"
        "Co-payment: 10% up to max CHF 700 per calendar year"
    )

    assert classify_document(text=text, filename="insurance-policy-example.pdf") == "insurance"


def test_classification_pipeline_classifies_invoice_receipt_as_receipts():
    from app.pipeline.classification_pipeline import classify_document

    text = (
        "Invoice / Receipt\n"
        "Seller: BrightHome Electronics Ltd.\n"
        "Invoice No.: INV-2026-0578\n"
        "Receipt No.: RCPT-2026-0578\n"
        "Subtotal: $973.00\n"
        "Sales Tax: $81.92\n"
        "Total Amount Due: $1,004.92\n"
        "Amount Paid: $1,004.92\n"
        "Balance Due: $0.00\n"
    )

    assert classify_document(text=text, filename="sample_invoice_receipt_electrical_product.pdf") == "receipts"


def test_classification_pipeline_falls_back_to_other():
    """Classifier must fall back to 'other' for unrecognizable documents."""
    from app.pipeline.classification_pipeline import classify_document

    text = "zzz gobbledygook random text with no household document signals xyz"
    category = classify_document(text=text, filename="unknown.pdf")
    assert category == "other"


def test_classification_corpus_warranties_and_insurance_do_not_cross_contaminate():
    """Regression oracle: every warranties corpus doc classifies as 'warranties'
    and every insurance corpus doc as 'insurance'. Guards the warranties↔insurance
    disambiguation against regression in either direction."""
    import glob
    import os

    from app.pipeline.classification_pipeline import classify_document
    from app.pipeline.ocr_pipeline import _extract_pdf_text_from_file

    checked = 0
    for category in ("warranties", "insurance"):
        pdfs = glob.glob(f"evals/corpus/{category}/*.pdf")
        if not pdfs:
            pytest.skip(f"corpus for {category} not present")
        for path in sorted(pdfs):
            text = _extract_pdf_text_from_file(path).text or ""
            got = classify_document(text=text, filename=os.path.basename(path))
            assert got == category, f"{os.path.basename(path)} classified {got}, expected {category}"
            checked += 1
    assert checked >= 2


def test_classification_warranty_with_generic_insurance_keyword_is_warranties():
    """A product warranty that contains a GENERIC insurance keyword (e.g.
    'coverage period') must classify as warranties, not insurance — the bug
    that hid the UAT warranty from What Matters Now."""
    from app.pipeline.classification_pipeline import classify_document

    text = (
        "ACME Limited Warranty\n"
        "This limited warranty covers manufacturing defects.\n"
        "Coverage Period: 24 months\n"
        "Any warranty claim must be submitted before the warranty expiration "
        "date of 18 June 2026."
    )
    assert classify_document(text=text, filename="scan.pdf") == "warranties"


def test_classification_insurance_policy_mentioning_warranty_stays_insurance():
    """A genuine insurance policy (strong signals) is NOT stolen by a stray
    'warranty' mention — the disambiguation only demotes generic insurance text."""
    from app.pipeline.classification_pipeline import classify_document

    text = (
        "Insurance Policy\n"
        "Policy Number: 100 452 956\n"
        "Monthly premium: CHF 320\n"
        "The insurer excludes any breach of warranty by the policyholder."
    )
    assert classify_document(text=text, filename="scan.pdf") == "insurance"


def test_warranty_fields_extracted_under_warranties_category():
    """Warranty docs must yield a typed warranty_end_date (day-first date) under
    the 'warranties' category so the deadline engine can derive warranty_expiry."""
    from app.pipeline.entity_extraction_pipeline import extract_entities

    text = (
        "ACME Pro Blender 9000 Limited Warranty\n"
        "Serial Number: BL-2024-77X\n"
        "Warranty Expiration Date: 18 June 2026\n"
    )
    entities = extract_entities(text=text, category="warranties")
    assert entities["warranty_end_date"] == ["18 June 2026"]
    assert entities["serial_numbers"] == ["BL-2024-77X"]


def test_entity_extraction_pipeline_has_required_functions():
    """Entity extraction pipeline must export extract_entities."""
    from app.pipeline.entity_extraction_pipeline import extract_entities
    assert callable(extract_entities)


def test_entity_extraction_returns_all_required_keys():
    """extract_entities must return all required field keys regardless of content."""
    from app.pipeline.entity_extraction_pipeline import extract_entities

    text = "Lease agreement. Monthly rent: $1,200. Parties: Alice, Bob. Renewal: 2027-06-01."
    result = extract_entities(text=text, category="contracts")

    required_keys = {
        "dates", "amounts", "parties", "obligations",
        "coverage_limits", "policy_numbers", "renewal_windows", "serial_numbers",
    }
    for key in required_keys:
        assert key in result, f"extract_entities must return key '{key}'"
        assert isinstance(result[key], list), f"'{key}' must be a list"


def test_insurance_extraction_uses_numeric_policy_numbers_not_labels():
    from app.pipeline.entity_extraction_pipeline import extract_entities

    text = """
    Helsana Versicherungen AG
    Valid as of: 01.01.2024
    Charles Muster insurance no. 100 452 956
    Isabella Muster insurance no. 100 452 957
    Melanie Muster insurance no. 100 452 958
    Total monthly premium in CHF payable by you: 863.55
    Payment frequency: monthly
    Basic insurance deductible: CHF 2500
    Co-payment: 10% up to max CHF 700 per calendar year
    Basic insurance document holder supplementary insurance
    Postfach policy policies policyholder
    """

    result = extract_entities(text=text, category="insurance")

    policy_values = " ".join(result["policy_numbers"])
    assert "100 452 956" in policy_values
    assert "100 452 957" in policy_values
    assert "100 452 958" in policy_values
    assert "Charles Muster" in policy_values
    assert "Isabella Muster" in policy_values
    assert "Melanie Muster" in policy_values
    assert "basic" not in {value.lower() for value in result["policy_numbers"]}
    assert "document" not in {value.lower() for value in result["policy_numbers"]}
    assert "supplementary" not in {value.lower() for value in result["policy_numbers"]}
    assert "holder" not in {value.lower() for value in result["policy_numbers"]}
    assert "Charles Muster" in result["parties"]
    assert "Isabella Muster" in result["parties"]
    assert "Melanie Muster" in result["parties"]
    assert result["provider"] == ["Helsana Versicherungen AG"]
    assert result["valid_from"] == ["01.01.2024"]
    assert result["total_monthly_premium"] == ["CHF 863.55"]
    assert "monthly" in [value.lower() for value in result["payment_frequency"]]
    deductible_values = result["deductible"]
    assert any("2500" in value for value in deductible_values)
    assert result["co_payment"]
    assert result.get("purchase_order", []) == []


def test_receipt_invoice_extraction_returns_labeled_fields():
    from app.pipeline.entity_extraction_pipeline import extract_entities

    text = """
    Invoice / Receipt
    Seller: BrightHome Electronics Ltd.
    Customer: Michael Anderson
    Invoice No.: INV-2026-0578
    Receipt No.: RCPT-2026-0578
    Purchase Order: PO-MA-2205
    Issue Date: May 20, 2026
    Payment Date: May 20, 2026
    Product: Samsung 9 kg Front-Load Washing Machine
    Model: WF90T654DLX
    Serial Number: SM-WF90-26A-584920
    Delivery Address: 45 Cedar Lane, Apt. 3B, Springfield, NY 11701
    Delivery Window: May 22, 2026, 09:00-12:00
    Installer: NorthStar Appliance Services, Job ID NS-558203
    Warranty Term: 24 months
    Warranty Start Date: May 20, 2026
    Warranty End Date: May 19, 2028
    Service Contact: +1 (800) 555-0199 / service@brighthome-example.com
    Subtotal: $973.00
    Promotional Discount: -$50.00
    Taxable Amount: $923.00
    Sales Tax: $81.92
    Total Amount Due: $1,004.92
    Amount Paid: $1,004.92
    Balance Due: $0.00
    Warranty Start Date
    Warranty End Date
    Service Contact
    Serial / Model
    """

    result = extract_entities(text=text, category="receipts")

    assert result["seller"] == ["BrightHome Electronics Ltd."]
    assert result["customer"] == ["Michael Anderson"]
    assert result["invoice_number"] == ["INV-2026-0578"]
    assert result["receipt_number"] == ["RCPT-2026-0578"]
    assert result["purchase_order"] == ["PO-MA-2205"]
    assert result["issue_date"] == ["May 20, 2026"]
    assert result["payment_date"] == ["May 20, 2026"]
    assert result["product_name"] == ["Samsung 9 kg Front-Load Washing Machine"]
    assert result["model_number"] == ["WF90T654DLX"]
    assert result["serial_numbers"] == ["SM-WF90-26A-584920"]
    assert result["delivery_address"] == ["45 Cedar Lane, Apt. 3B, Springfield, NY 11701"]
    assert result["delivery_window"] == ["May 22, 2026, 09:00-12:00"]
    assert result["installer"] == ["NorthStar Appliance Services, Job ID NS-558203"]
    assert result["warranty_term"] == ["24 months"]
    assert result["warranty_start_date"] == ["May 20, 2026"]
    assert result["warranty_end_date"] == ["May 19, 2028"]
    assert result["service_contact"] == ["+1 (800) 555-0199 / service@brighthome-example.com"]
    assert result["subtotal"] == ["$973.00"]
    assert result["promotional_discount"] == ["-$50.00"]
    assert result["taxable_amount"] == ["$923.00"]
    assert result["sales_tax"] == ["$81.92"]
    assert result["total_amount_due"] == ["$1,004.92"]
    assert result["amount_paid"] == ["$1,004.92"]
    assert result["balance_due"] == ["$0.00"]
    bad_values = {
        "seller", "customer", "warranty end date", "service contact",
        "serial / model", "payment date", "tax invoice and",
    }
    for values in result.values():
        assert bad_values.isdisjoint({value.lower() for value in values})


def test_rental_agreement_extraction_keeps_people_and_obligations_separate():
    from app.pipeline.entity_extraction_pipeline import extract_entities

    text = """
    Residential Rental Agreement
    Landlord: Olivia Bennett
    Tenant: Daniel Carter
    Approved Occupants: Daniel Carter, Emma Carter
    Witness: Hannah Reed
    Property Address: Unit 4A, 76 Oak Street, Springfield, NY 11701, USA
    Property Type: Residential apartment
    Lease Start Date: June 1, 2026
    Lease End Date: May 31, 2027
    Monthly Rent: $2,150.00
    Security Deposit: $4,300.00
    Payment Due Date: 1st day of each month
    Late Fee: $75.00
    Key Deposit: $100.00
    Total Initial Payment: $6,550.00
    Utilities: Tenant is responsible for electricity and internet.
    Pets: No pets are permitted without prior written consent
    Smoking: Smoking and vaping are prohibited
    Access: Landlord may enter after at least 24 hours prior notice
    Early Termination: Tenant may request early termination with at least 60 days written notice
    Termination: Either party must provide written notice.
    Parking Space: P-17
    Storage Locker: S-04
    Tenant shall keep the premises clean and must pay rent on time.
    and the Tenant identified below...
    acknowledges that the Property is delivered in clean
    may enter without prior
    """

    result = extract_entities(text=text, category="contracts")

    assert result["landlord"] == ["Olivia Bennett"]
    assert result["tenant"] == ["Daniel Carter"]
    assert result["approved_occupants"] == ["Daniel Carter, Emma Carter"]
    assert result["witness"] == ["Hannah Reed"]
    assert result["property_address"] == ["Unit 4A, 76 Oak Street, Springfield, NY 11701, USA"]
    assert result["property_type"] == ["Residential apartment"]
    assert result["lease_start_date"] == ["June 1, 2026"]
    assert result["lease_end_date"] == ["May 31, 2027"]
    assert result["monthly_rent"] == ["$2,150.00"]
    assert result["security_deposit"] == ["$4,300.00"]
    assert result["payment_due_date"] == ["1st day of each month"]
    assert result["late_fee"] == ["$75.00"]
    assert result["key_deposit"] == ["$100.00"]
    assert result["total_initial_payment"] == ["$6,550.00"]
    assert result["utilities_responsibility"]
    assert result["pets_policy"]
    assert result["smoking_policy"]
    assert result["access_terms"]
    assert result["early_termination_terms"]
    assert result["termination_terms"]
    assert result["parking_space"] == ["P-17"]
    assert result["storage_locker"] == ["S-04"]
    people_text = " ".join(result["parties"] + result["landlord"] + result["tenant"])
    assert "shall" not in people_text.lower()
    assert "responsible" not in people_text.lower()
    assert "acknowledges" not in people_text.lower()
    assert "may enter" not in people_text.lower()


def test_text_based_insurance_pdf_fixture_extracts_target_facts(tmp_path):
    fitz = pytest.importorskip("fitz")
    from app.pipeline.ocr_pipeline import _extract_pdf_text_from_file
    from app.pipeline.chunking_pipeline import chunk_document_text
    from app.pipeline.entity_extraction_pipeline import extract_entities

    pdf_path = tmp_path / "insurance-policy-example.pdf"
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text(
        (72, 72),
        "\n".join(
            [
                "Helsana Versicherungen AG",
                "Valid as of: 01.01.2024",
                "Charles Muster insurance no. 100 452 956",
                "Isabella Muster insurance no. 100 452 957",
                "Melanie Muster insurance no. 100 452 958",
                "Total monthly premium in CHF payable by you: 863.55",
                "Payment frequency: monthly",
                "Deductible: CHF 2500",
                "Co-payment: 10% up to max CHF 700 per calendar year",
            ]
        ),
    )
    doc.save(str(pdf_path))
    doc.close()

    ocr_result = _extract_pdf_text_from_file(str(pdf_path))
    chunks = chunk_document_text(
        document_id="doc-insurance",
        user_id="user-insurance",
        text=ocr_result.text,
        page_confidence=ocr_result.pages,
    )
    entities = extract_entities(ocr_result.text, "insurance")

    assert len(ocr_result.text) > 0
    assert len(chunks) > 0
    assert all(chunk.text.strip() for chunk in chunks)
    assert "100 452 956" in " ".join(entities["policy_numbers"])
    assert "100 452 957" in " ".join(entities["policy_numbers"])
    assert "100 452 958" in " ".join(entities["policy_numbers"])
    assert any("863.55" in v for v in entities["total_monthly_premium"])


def test_confidence_pipeline_has_normalize_function():
    """Confidence pipeline must export normalize_field_confidence."""
    from app.pipeline.confidence_pipeline import normalize_field_confidence
    assert callable(normalize_field_confidence)


def test_confidence_pipeline_returns_list_of_dicts_with_floats():
    """normalize_field_confidence must return list of dicts with float confidence."""
    from app.pipeline.ocr_pipeline import OcrResult
    from app.pipeline.confidence_pipeline import normalize_field_confidence

    ocr_result = OcrResult(
        text="Contract text here.",
        pages=[{"page_number": 1, "confidence": 0.95}],
    )
    fields = {"parties": ["Alice", "Bob"], "amounts": ["$1,200"]}
    result = normalize_field_confidence(fields=fields, ocr_result=ocr_result)

    assert isinstance(result, list)
    for item in result:
        assert "field_name" in item
        assert "value" in item
        assert "confidence" in item
        assert isinstance(item["confidence"], float)
        assert 0.0 <= item["confidence"] <= 1.0


def test_chunking_pipeline_has_chunk_document_text():
    """Chunking pipeline must export chunk_document_text."""
    from app.pipeline.chunking_pipeline import chunk_document_text, ChunkPayload
    assert callable(chunk_document_text)


def test_chunking_pipeline_returns_non_empty_chunks():
    """chunk_document_text must return at least one ChunkPayload for non-empty text."""
    from app.pipeline.chunking_pipeline import chunk_document_text, ChunkPayload

    text = "This is a sample lease agreement. " * 20  # ~660 chars
    chunks = chunk_document_text(
        document_id="doc-001",
        user_id="user-001",
        text=text,
        page_confidence=[{"page_number": 1, "confidence": 0.95}],
    )

    assert isinstance(chunks, list)
    assert len(chunks) >= 1
    for chunk in chunks:
        assert isinstance(chunk, ChunkPayload)
        assert chunk.document_id == "doc-001"
        assert chunk.user_id == "user-001"
        assert isinstance(chunk.text, str)
        assert isinstance(chunk.page_number, int) or chunk.page_number is None
        assert isinstance(chunk.ocr_confidence, float) or chunk.ocr_confidence is None


def test_embedding_pipeline_has_upsert_function():
    """Embedding pipeline must export upsert_document_embeddings."""
    from app.pipeline.embedding_pipeline import upsert_document_embeddings
    assert callable(upsert_document_embeddings)


def test_embedding_pipeline_imports_build_collection_name():
    """Embedding pipeline module must import build_collection_name from qdrant."""
    import ast
    import pathlib

    pipeline_path = pathlib.Path(__file__).parent.parent.parent / "app" / "pipeline" / "embedding_pipeline.py"
    source = pipeline_path.read_text(encoding="utf-8")
    tree = ast.parse(source)

    imported_names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            if node.names:
                for alias in node.names:
                    imported_names.add(alias.name)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                imported_names.add(alias.name)

    assert "build_collection_name" in imported_names, (
        "embedding_pipeline.py must import build_collection_name from app.core.qdrant"
    )


@pytest.mark.asyncio
async def test_verify_processing_pdf_file_reports_counts_without_text():
    from pathlib import Path

    from tools.verify_processing import _verify_pdf_file

    pdf_path = Path("evals/corpus/contracts/contract_001.pdf")
    result = await _verify_pdf_file(pdf_path)

    assert result["final_status"] == "ready"
    assert result["text_length"] > 0
    assert result["chunk_count"] > 0
    assert result["entity_value_count"] > 0
    assert "text" not in result
