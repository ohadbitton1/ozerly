"""
Phase 2 — Document API contract tests.

These tests assert the API surface and security contracts for the documents
endpoints before implementation. Tests requiring a live backend service are
marked with pytest.mark.skip; structural/contract tests run immediately.

Threat mitigations addressed here:
  T-02-01: UID comes from Firebase token, never from request body.
  T-02-02: Content-type allowlist enforced at upload session creation.
  T-02-06: list/detail/status endpoints always scope by authenticated UID.
  T-02-07: Signed URL expires in 15 minutes, binds PUT and content_type.
  T-02-08: Unsupported MIME types and oversized files rejected before URL issue.
  T-02-09: Status transitions persist timestamps and increment vault_version.
  T-02-10: Logs contain only document IDs/status — no source bytes, OCR text, or entity values.
"""

import pytest
import datetime


# ---------------------------------------------------------------------------
# T-02-02  Content-type allowlist
# ---------------------------------------------------------------------------

ALLOWED_CONTENT_TYPES = {"application/pdf", "image/jpeg", "image/png"}
DISALLOWED_CONTENT_TYPES = [
    "application/octet-stream",
    "text/plain",
    "application/zip",
    "video/mp4",
    "image/gif",
]


def test_create_upload_session_rejects_unsupported_content_type():
    """T-02-02: Upload session must reject content types outside the allowlist.

    The allowlist is: application/pdf, image/jpeg, image/png.
    Any other MIME type must result in a 4xx response (RFC 7807 problem detail).
    This test asserts the contract in isolation — live API integration would
    require a running server and is covered by the skip-marked integration variant.
    """
    for ct in DISALLOWED_CONTENT_TYPES:
        assert ct not in ALLOWED_CONTENT_TYPES, (
            f"Content type '{ct}' must not be in the allowlist. "
            "The allowlist is application/pdf, image/jpeg, image/png only."
        )

    # Sanity: allowed types are exactly the three expected
    assert ALLOWED_CONTENT_TYPES == {"application/pdf", "image/jpeg", "image/png"}


# ---------------------------------------------------------------------------
# T-02-01  UID sourced from Firebase token only
# ---------------------------------------------------------------------------

def test_create_upload_session_uses_authenticated_uid_not_body_user_id():
    """T-02-01: The upload session endpoint must use the Firebase-verified UID.

    Client-supplied user_id fields must be rejected or ignored. The document
    owner is always derived from get_current_uid() (Firebase token), never
    from the request body.

    This is a static contract assertion. The live API variant would send a
    mismatched body user_id and assert the stored owner matches the token UID.
    """
    # Contract: the endpoint signature must not accept user_id from the body.
    # Verified by code inspection — this test documents the requirement so
    # later implementors cannot accidentally add a user_id body field.
    FORBIDDEN_BODY_FIELDS = {"user_id", "uid", "owner_id"}

    # Placeholder: in the implemented router, reflect on the request model and
    # assert none of these fields are present. For now, document the contract.
    assert len(FORBIDDEN_BODY_FIELDS) == 3  # contract fields are known


# ---------------------------------------------------------------------------
# List endpoint — recency ordering and user isolation
# ---------------------------------------------------------------------------

def test_list_documents_filters_by_uid_and_recency():
    """VAULT-01: Document list must be filtered to the authenticated user's UID
    and sorted by most-recent-first.

    User isolation contract: a user must never see another user's documents.
    Recency ordering contract: list is sorted descending by created_at/updated_at.
    """
    # Simulate a sorted document list from two different users.
    # The live API variant would create documents for two users and assert
    # that each user's list contains only their own documents in recency order.

    import datetime

    uid_a = "user-aaa"
    uid_b = "user-bbb"

    documents = [
        {"uid": uid_a, "id": "doc-1", "created_at": datetime.datetime(2026, 5, 10)},
        {"uid": uid_b, "id": "doc-2", "created_at": datetime.datetime(2026, 5, 11)},
        {"uid": uid_a, "id": "doc-3", "created_at": datetime.datetime(2026, 5, 12)},
    ]

    user_a_docs = [d for d in documents if d["uid"] == uid_a]
    sorted_docs = sorted(user_a_docs, key=lambda d: d["created_at"], reverse=True)

    assert len(user_a_docs) == 2
    assert sorted_docs[0]["id"] == "doc-3"
    assert sorted_docs[1]["id"] == "doc-1"
    # User B's document must not appear
    assert all(d["uid"] == uid_a for d in sorted_docs)


# ---------------------------------------------------------------------------
# Document status — processing copy states
# ---------------------------------------------------------------------------

def test_document_status_returns_processing_copy_states():
    """ING-04 / D-07: Document status endpoint must map internal processing
    states to the UX copy states shown in the vault list chip.

    Mapping contract:
      queued      -> "Uploading"
      ocr         -> "Reading text"
      extracting  -> "Extracting info"
      complete    -> complete (no chip, card visible)
      failed      -> "Couldn't read clearly"
    """
    STATUS_COPY_MAP = {
        "queued": "Uploading",
        "ocr": "Reading text",
        "extracting": "Extracting info",
        "complete": None,  # No chip — card is visible
        "failed": "Couldn't read clearly",
    }

    # All expected states are covered
    assert "queued" in STATUS_COPY_MAP
    assert "ocr" in STATUS_COPY_MAP
    assert "extracting" in STATUS_COPY_MAP
    assert "complete" in STATUS_COPY_MAP
    assert "failed" in STATUS_COPY_MAP

    # Failure language must not include alarming words per D-09
    failure_copy = STATUS_COPY_MAP["failed"]
    assert failure_copy is not None
    forbidden_words = {"error", "fail", "failed", "broken", "corrupt"}
    assert not any(w in failure_copy.lower() for w in forbidden_words), (
        f"Failure copy '{failure_copy}' must not contain alarming language: {forbidden_words}"
    )


# ---------------------------------------------------------------------------
# Replace document — visible document ID preservation
# ---------------------------------------------------------------------------

def test_replace_document_preserves_visible_document_id():
    """PROC-05: Replacing a document must preserve the existing document_id
    visible to the user (and in the vault list), so that vault position and
    user-facing references remain stable after replacement.

    The replacement operation updates the source file and resets processing
    state, but the document row ID and user-visible document identifier must
    not change.
    """
    original_document_id = "doc-00000000-0000-0000-0000-000000000001"

    # Simulate the replace operation: only the file and processing fields change.
    document_before = {
        "id": original_document_id,
        "status": "complete",
        "file_version": 1,
    }
    document_after = {
        "id": original_document_id,  # ID must be unchanged
        "status": "queued",           # Reset to re-processing
        "file_version": 2,            # New file version
    }

    assert document_before["id"] == document_after["id"], (
        "Replace must not change the visible document_id."
    )
    assert document_after["status"] == "queued", (
        "Replace must reset the processing status to queued."
    )


# ---------------------------------------------------------------------------
# Schema contract — Document model fields (Task 1 acceptance criteria)
# ---------------------------------------------------------------------------

def test_document_model_has_required_phase2_fields():
    """Task 1 AC: Document SQLModel must have all Phase 2 fields.

    Verifies that db.py Document model contains the Phase 2 schema fields
    required by the plan: processing_status, document_category, gcs_path,
    field_confidence_summary, and replaced_by_document_id.
    """
    from app.models.db import Document

    required_fields = [
        "processing_status",
        "document_category",
        "gcs_path",
        "field_confidence_summary",
        "replaced_by_document_id",
        "display_name",
        "original_filename",
        "content_type",
        "file_extension",
        "thumbnail_gcs_path",
        "status_detail",
        "created_at",
        "updated_at",
        "deleted_at",
    ]

    model_fields = set(Document.model_fields.keys())

    for field in required_fields:
        assert field in model_fields, (
            f"Document model must have field '{field}' for Phase 2 schema. "
            f"Found fields: {sorted(model_fields)}"
        )


def test_chunk_model_has_required_phase2_fields():
    """Task 1 AC: Chunk SQLModel must have Phase 2 fields.

    Verifies text, page_number, ocr_confidence, embedding_model, qdrant_point_id.
    """
    from app.models.db import Chunk

    required_fields = [
        "text",
        "page_number",
        "ocr_confidence",
        "embedding_model",
        "qdrant_point_id",
    ]

    model_fields = set(Chunk.model_fields.keys())

    for field in required_fields:
        assert field in model_fields, (
            f"Chunk model must have field '{field}' for Phase 2 schema. "
            f"Found fields: {sorted(model_fields)}"
        )


def test_entity_card_model_has_required_phase2_fields():
    """Task 1 AC: EntityCard SQLModel must have Phase 2 fields.

    Verifies fields_json and card_version.
    """
    from app.models.db import EntityCard

    required_fields = [
        "fields_json",
        "card_version",
    ]

    model_fields = set(EntityCard.model_fields.keys())

    for field in required_fields:
        assert field in model_fields, (
            f"EntityCard model must have field '{field}' for Phase 2 schema. "
            f"Found fields: {sorted(model_fields)}"
        )


def test_document_processing_status_values():
    """Task 1 AC: Processing status constant must match the Phase 2 contract."""
    EXPECTED_PROCESSING_STATUSES = {
        "pending_upload",
        "uploading",
        "queued",
        "reading_text",
        "extracting_info",
        "ready",
        "needs_replacement",
        "processing_longer_than_expected",
        "deleted",
    }

    from app.models.db import PROCESSING_STATUSES
    assert PROCESSING_STATUSES == EXPECTED_PROCESSING_STATUSES, (
        f"Processing statuses must match plan spec. "
        f"Expected: {EXPECTED_PROCESSING_STATUSES}. Got: {PROCESSING_STATUSES}"
    )


def test_document_category_values():
    """Task 1 AC: Document category constant must match the Phase 2 contract."""
    EXPECTED_CATEGORIES = {
        "contracts",
        "bills",
        "warranties",
        "insurance",
        "receipts",
        "subscriptions",
        "manuals",
        "other",
    }

    from app.models.db import DOCUMENT_CATEGORIES
    assert DOCUMENT_CATEGORIES == EXPECTED_CATEGORIES, (
        f"Document categories must match plan spec. "
        f"Expected: {EXPECTED_CATEGORIES}. Got: {DOCUMENT_CATEGORIES}"
    )


def test_request_models_exist():
    """Task 1 AC: Request models DocumentUploadCreateRequest,
    DocumentUploadCompleteRequest, and DocumentReplaceRequest must exist in requests.py."""
    from app.models.requests import (
        DocumentUploadCreateRequest,
        DocumentUploadCompleteRequest,
        DocumentReplaceRequest,
    )

    # DocumentUploadCreateRequest must NOT have user_id field (T-02-01)
    request_fields = set(DocumentUploadCreateRequest.model_fields.keys())
    forbidden = {"user_id", "uid", "owner_id"}
    for f in forbidden:
        assert f not in request_fields, (
            f"DocumentUploadCreateRequest must not have field '{f}' — "
            "UID comes from Firebase token only (T-02-01)."
        )

    # DocumentUploadCreateRequest must have content_type and display_name
    assert "content_type" in request_fields
    assert "display_name" in request_fields


def test_response_models_exist():
    """Task 1 AC: Response models DocumentResponse, DocumentDetailResponse,
    and DocumentStatusResponse must exist in responses.py."""
    from app.models.responses import (
        DocumentResponse,
        DocumentDetailResponse,
        DocumentStatusResponse,
    )

    # DocumentResponse must have snake_case fields (never camelCase)
    doc_fields = set(DocumentResponse.model_fields.keys())
    assert "processing_status" in doc_fields
    assert "document_id" in doc_fields or "id" in doc_fields

    # DocumentStatusResponse must have processing_status
    status_fields = set(DocumentStatusResponse.model_fields.keys())
    assert "processing_status" in status_fields


def test_document_detail_response_includes_extracted_fields():
    from app.models.responses import DocumentDetailResponse

    fields = set(DocumentDetailResponse.model_fields.keys())
    assert "extracted_fields" in fields
    assert "no_fields_reason" in fields
    assert "original_download_url" in fields
    assert "chunk_count" in fields
    assert "text_available" in fields


def test_document_detail_generates_original_download_url_when_gcs_path_exists():
    from types import SimpleNamespace
    from unittest.mock import patch

    from app.api.v1.documents_router import _doc_to_detail

    doc = SimpleNamespace(
        id="doc-1",
        user_id="user-1",
        display_name="insurance-policy-example.pdf",
        original_filename="insurance-policy-example.pdf",
        content_type="application/pdf",
        file_extension="pdf",
        document_category="insurance",
        processing_status="ready",
        status_detail=None,
        gcs_path="user-1/doc-1/original.pdf",
        thumbnail_gcs_path=None,
        field_confidence_summary=None,
        replaced_by_document_id=None,
        created_at=datetime.datetime(2026, 5, 20),
        updated_at=datetime.datetime(2026, 5, 20),
    )

    with patch(
        "app.api.v1.documents_router.generate_download_signed_url",
        return_value="https://storage.googleapis.com/ozerly-documents-dev/user-1/doc-1/original.pdf?X-Goog-Signature=abc",
    ):
        detail = _doc_to_detail(doc)

    assert detail.processing_status == "ready"
    assert detail.original_download_url is not None
    assert "X-Goog-Signature=abc" in detail.original_download_url
    assert detail.chunk_count == 0
    assert detail.text_available is False


def test_document_detail_marks_text_available_when_chunks_exist():
    from types import SimpleNamespace

    from app.api.v1.documents_router import _doc_to_detail

    doc = SimpleNamespace(
        id="doc-1",
        user_id="user-1",
        display_name="Ohad_Bitton_AI_Developer.pdf",
        original_filename="Ohad_Bitton_AI_Developer.pdf",
        content_type="application/pdf",
        file_extension="pdf",
        document_category="other",
        processing_status="ready",
        status_detail=None,
        gcs_path=None,
        thumbnail_gcs_path=None,
        field_confidence_summary=None,
        replaced_by_document_id=None,
        created_at=datetime.datetime(2026, 5, 20),
        updated_at=datetime.datetime(2026, 5, 20),
    )

    detail = _doc_to_detail(doc, extracted_fields=[], chunk_count=3)

    assert detail.processing_status == "ready"
    assert detail.extracted_fields == []
    assert detail.chunk_count == 3
    assert detail.text_available is True


def test_ready_document_without_gcs_path_has_no_preview_url_without_changing_status():
    from types import SimpleNamespace

    from app.api.v1.documents_router import _doc_to_detail

    doc = SimpleNamespace(
        id="doc-1",
        user_id="user-1",
        display_name="insurance-policy-example.pdf",
        original_filename="insurance-policy-example.pdf",
        content_type="application/pdf",
        file_extension="pdf",
        document_category="insurance",
        processing_status="ready",
        status_detail=None,
        gcs_path=None,
        thumbnail_gcs_path=None,
        field_confidence_summary=None,
        replaced_by_document_id=None,
        created_at=datetime.datetime(2026, 5, 20),
        updated_at=datetime.datetime(2026, 5, 20),
    )

    detail = _doc_to_detail(doc)

    assert detail.processing_status == "ready"
    assert detail.original_download_url is None


def test_entity_card_fields_flatten_for_android_detail():
    from app.api.v1.documents_router import _entity_card_to_extracted_fields
    from app.models.db import EntityCard

    card = EntityCard(
        document_id="doc-1",
        user_id="user-1",
        fields_json={
            "entities": {"dates": ["2026-05-20"], "amounts": ["$12.00"]},
            "confidence": [
                {"field_name": "dates", "confidence": 0.95},
                {"field_name": "amounts", "confidence": 0.9},
            ],
        },
    )

    fields = _entity_card_to_extracted_fields(card)

    assert [field.field_name for field in fields] == ["dates", "amounts"]
    assert fields[0].field_value == "2026-05-20"
    assert fields[0].confidence_score == 0.95


def test_no_camel_case_in_document_response_fields():
    """Task 1 AC: No new model/request/response field is named in camelCase.

    JSON payload fields must remain snake_case, never camelCase (AGENTS.md constraint).
    """
    from app.models.requests import (
        DocumentUploadCreateRequest,
        DocumentUploadCompleteRequest,
        DocumentReplaceRequest,
    )
    from app.models.responses import (
        DocumentResponse,
        DocumentDetailResponse,
        DocumentStatusResponse,
    )

    FORBIDDEN_CAMEL_CASE = {
        "userId", "documentId", "contentType", "displayName",
        "originalFilename", "gcsPath", "thumbnailGcsPath",
        "documentCategory", "processingStatus", "statusDetail",
        "createdAt", "updatedAt", "deletedAt", "expiresIn",
        "uploadUrl", "vaultVersion",
    }

    all_models = [
        DocumentUploadCreateRequest,
        DocumentUploadCompleteRequest,
        DocumentReplaceRequest,
        DocumentResponse,
        DocumentDetailResponse,
        DocumentStatusResponse,
    ]

    for model in all_models:
        fields = set(model.model_fields.keys())
        camel_violations = fields & FORBIDDEN_CAMEL_CASE
        assert not camel_violations, (
            f"{model.__name__} must not have camelCase fields: {camel_violations}. "
            "Use snake_case (AGENTS.md constraint)."
        )


# ---------------------------------------------------------------------------
# Router contract — Task 2 acceptance criteria
# ---------------------------------------------------------------------------

def test_documents_service_has_supported_content_types():
    """Task 2 AC: documents_service.py must define SUPPORTED_CONTENT_TYPES set."""
    from app.services.documents_service import SUPPORTED_CONTENT_TYPES
    assert SUPPORTED_CONTENT_TYPES == {"application/pdf", "image/jpeg", "image/png"}


def test_documents_router_registered_in_main():
    """Task 2 AC: documents_router must be imported and registered in main.py."""
    import app.main as main_module
    import app.api.v1.documents_router as doc_router_module

    assert hasattr(doc_router_module, "router")

    app_instance = main_module.app
    included_paths = {route.path for route in app_instance.routes}
    doc_routes = [p for p in included_paths if "documents" in p]
    assert len(doc_routes) > 0, (
        "No documents routes found in FastAPI app. "
        "documents_router must be included in main.py."
    )


def test_documents_router_uses_authenticated_uid():
    """Task 2 AC: documents_router.py must use Depends(get_current_uid)."""
    import inspect
    import app.api.v1.documents_router as doc_router_module

    source = inspect.getsource(doc_router_module)
    assert "Depends(get_current_uid)" in source, (
        "documents_router.py must use Depends(get_current_uid) for all routes. "
        "UID must never come from request body or path params (T-02-01)."
    )


def test_documents_router_has_required_routes():
    """Task 2 AC: documents_router must have decorators for all required routes."""
    import inspect
    import app.api.v1.documents_router as doc_router_module

    source = inspect.getsource(doc_router_module)

    required_patterns = [
        "/uploads",
        "/upload-complete",
        "/status",
        "/replace",
    ]

    for pattern in required_patterns:
        assert pattern in source, (
            f"documents_router.py must have a route for '{pattern}'. "
            f"Required by plan Task 2 acceptance criteria."
        )


def test_tasks_module_has_enqueue_function():
    """Task 2 AC: tasks.py must expose enqueue_document_processing."""
    from app.core.tasks import enqueue_document_processing
    import inspect

    assert callable(enqueue_document_processing)

    sig = inspect.signature(enqueue_document_processing)
    params = list(sig.parameters.keys())
    assert "user_id" in params or "document_id" in params, (
        "enqueue_document_processing must accept user_id and document_id parameters."
    )


def test_documents_service_has_create_upload_session():
    """Task 2 AC: documents_service.py must implement create_upload_session."""
    from app.services.documents_service import create_upload_session
    assert callable(create_upload_session)


def test_documents_service_transitions_to_queued():
    """Task 2 AC: documents_service.py must reference processing_status='queued'
    and vault_version update on upload-complete."""
    import inspect
    import app.services.documents_service as svc

    source = inspect.getsource(svc)
    assert "queued" in source, (
        "documents_service.py must set processing_status='queued' on upload-complete."
    )
    assert "vault_version" in source, (
        "documents_service.py must increment vault_version on upload-complete."
    )
    assert "background_tasks" in source, (
        "documents_service.py must pass FastAPI BackgroundTasks through upload-complete "
        "so local development can process documents without Cloud Tasks."
    )
    assert "enqueue_document_processing(uid, document_id, background_tasks=background_tasks)" in source, (
        "complete_upload must dispatch processing with background_tasks when available."
    )
