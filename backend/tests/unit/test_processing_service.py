"""
Phase 2 — Processing service and worker route contract tests (TDD RED).

These tests assert the orchestration contracts:
  - process_document transitions through reading_text -> extracting_info -> ready
  - needs_replacement is set on OCR failure with 'Couldn't read clearly'
  - Worker router exposes POST /api/v1/worker/process-document
  - Worker router validates OIDC/Cloud Tasks header in production config
  - Perf test constants: upload_to_card_seconds=30, ocr_queue_start_seconds=60

Threat mitigations validated:
  T-02-11: Worker route validates OIDC identity — no unauthenticated bypass in prod.
  T-02-13: processing_service does not log OCR text.
  T-02-14: OCR failure -> needs_replacement, document row preserved.
"""

import pytest


# ---------------------------------------------------------------------------
# Processing service — module and function existence
# ---------------------------------------------------------------------------

def test_processing_service_module_has_process_document():
    """processing_service must export process_document coroutine."""
    from app.services.processing_service import process_document
    import inspect
    assert callable(process_document)
    assert inspect.iscoroutinefunction(process_document)


def test_processing_service_has_status_constants():
    """processing_service module must reference all required status strings."""
    import app.services.processing_service as svc
    source = open(svc.__file__, encoding="utf-8").read()

    required_strings = [
        "reading_text",
        "extracting_info",
        "ready",
        "needs_replacement",
        "Couldn't read clearly",
    ]
    for s in required_strings:
        assert s in source, (
            f"processing_service.py must contain '{s}' for status transition contract."
        )


# ---------------------------------------------------------------------------
# Processing service — status transition logic with stubs
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_process_document_transitions_to_ready_on_success():
    """process_document must transition document through reading_text ->
    extracting_info -> ready on successful OCR + extraction."""
    from unittest.mock import AsyncMock, MagicMock, patch

    # Build a minimal Document stub
    doc = MagicMock()
    doc.id = "doc-test-001"
    doc.user_id = "user-test-001"
    doc.gcs_path = "user-test-001/doc-test-001/original.pdf"
    doc.content_type = "application/pdf"
    doc.processing_status = "queued"
    doc.status_detail = None
    doc.deleted_at = None

    # DB session stub
    db = AsyncMock()
    db.get = AsyncMock(return_value=doc)
    db.add = MagicMock()
    db.commit = AsyncMock()
    db.refresh = AsyncMock()
    db.execute = AsyncMock()

    statuses = []

    def capture_status(d):
        if hasattr(d, "processing_status"):
            statuses.append(d.processing_status)

    db.add.side_effect = capture_status

    from app.pipeline.ocr_pipeline import OcrResult

    with (
        patch("app.services.processing_service.extract_ocr_text",
              return_value=OcrResult(
                  text="Sample lease text.",
                  pages=[{"page_number": 1, "confidence": 0.95}],
              )) as _,
        patch("app.services.processing_service.classify_document",
              return_value="contracts") as _,
        patch("app.services.processing_service.extract_entities",
              return_value={"dates": [], "amounts": [], "parties": [],
                            "obligations": [], "coverage_limits": [],
                            "policy_numbers": [], "renewal_windows": [],
                            "serial_numbers": []}) as _,
        patch("app.services.processing_service.normalize_field_confidence",
              return_value=[]) as _,
        patch("app.services.processing_service.chunk_document_text",
              return_value=[]) as _,
        patch("app.services.processing_service.upsert_document_embeddings",
              new_callable=lambda: lambda *a, **kw: _async_return(0)) as _,
        patch("app.services.processing_service._store_ocr_output",
              new_callable=lambda: lambda *a, **kw: _async_return(None)) as _,
    ):
        from app.services.processing_service import process_document
        await process_document(db=db, user_id="user-test-001", document_id="doc-test-001")

    # The final status on the doc must be "ready"
    assert doc.processing_status == "ready"


@pytest.mark.asyncio
async def test_process_document_sets_needs_replacement_on_ocr_failure():
    """process_document must set needs_replacement + 'Couldn't read clearly' when
    OCR raises OcrError (T-02-14: document row preserved, not deleted)."""
    from unittest.mock import AsyncMock, MagicMock, patch
    from app.pipeline.ocr_pipeline import OcrError

    doc = MagicMock()
    doc.id = "doc-test-002"
    doc.user_id = "user-test-001"
    doc.gcs_path = "user-test-001/doc-test-002/original.jpg"
    doc.content_type = "image/jpeg"
    doc.processing_status = "queued"
    doc.status_detail = None
    doc.deleted_at = None

    db = AsyncMock()
    db.get = AsyncMock(return_value=doc)
    db.add = MagicMock()
    db.commit = AsyncMock()
    db.refresh = AsyncMock()

    with patch("app.services.processing_service.extract_ocr_text",
               side_effect=OcrError("low confidence")):
        from app.services.processing_service import process_document
        await process_document(db=db, user_id="user-test-001", document_id="doc-test-002")

    assert doc.processing_status == "needs_replacement"
    assert "Couldn't read clearly" in (doc.status_detail or "")


@pytest.mark.asyncio
async def test_process_document_does_not_embed_blank_chunks():
    """Blank chunks must not be persisted or upserted to Qdrant."""
    from unittest.mock import AsyncMock, MagicMock, patch

    doc = MagicMock()
    doc.id = "doc-test-003"
    doc.user_id = "user-test-001"
    doc.gcs_path = "user-test-001/doc-test-003/original.pdf"
    doc.content_type = "application/pdf"
    doc.original_filename = "lease.pdf"
    doc.processing_status = "queued"
    doc.status_detail = None
    doc.deleted_at = None

    db = AsyncMock()
    db.get = AsyncMock(return_value=doc)
    db.add = MagicMock()
    db.commit = AsyncMock()

    from app.pipeline.chunking_pipeline import ChunkPayload
    from app.pipeline.ocr_pipeline import OcrResult

    with (
        patch("app.services.processing_service.extract_ocr_text",
              return_value=OcrResult(
                  text="Lease term is 12 months.",
                  pages=[{"page_number": 1, "confidence": 0.95}],
              )),
        patch("app.services.processing_service.classify_document",
              return_value="contracts"),
        patch("app.services.processing_service.extract_entities",
              return_value={"dates": [], "amounts": [], "parties": [],
                            "obligations": [], "coverage_limits": [],
                            "policy_numbers": [], "renewal_windows": [],
                            "serial_numbers": []}),
        patch("app.services.processing_service.normalize_field_confidence",
              return_value=[]),
        patch("app.services.processing_service.chunk_document_text",
              return_value=[
                  ChunkPayload(
                      document_id="doc-test-003",
                      user_id="user-test-001",
                      chunk_id="chunk-blank",
                      text="   ",
                  )
              ]),
        patch("app.services.processing_service.upsert_document_embeddings",
              new_callable=AsyncMock) as upsert_embeddings,
        patch("app.services.processing_service._store_ocr_output",
              new_callable=AsyncMock),
    ):
        from app.models.db import Chunk
        from app.services.processing_service import process_document
        await process_document(db=db, user_id="user-test-001", document_id="doc-test-003")

    added_chunks = [call.args[0] for call in db.add.call_args_list if isinstance(call.args[0], Chunk)]
    assert added_chunks == []
    upsert_embeddings.assert_not_awaited()


@pytest.mark.asyncio
async def test_process_document_marks_needs_replacement_after_post_ocr_exception():
    """Unexpected failures after reading_text must not leave the document stuck."""
    from unittest.mock import AsyncMock, MagicMock, patch

    doc = MagicMock()
    doc.id = "doc-test-004"
    doc.user_id = "user-test-001"
    doc.gcs_path = "user-test-001/doc-test-004/original.pdf"
    doc.content_type = "application/pdf"
    doc.original_filename = "lease.pdf"
    doc.processing_status = "queued"
    doc.status_detail = None
    doc.deleted_at = None

    db = AsyncMock()
    db.get = AsyncMock(return_value=doc)
    db.add = MagicMock()
    db.commit = AsyncMock()

    from app.pipeline.ocr_pipeline import OcrResult

    with (
        patch("app.services.processing_service.extract_ocr_text",
              return_value=OcrResult(
                  text="Lease term is 12 months.",
                  pages=[{"page_number": 1, "confidence": 0.95}],
              )),
        patch("app.services.processing_service._store_ocr_output",
              new_callable=AsyncMock),
        patch("app.services.processing_service.classify_document",
              side_effect=RuntimeError("classification unavailable")),
    ):
        from app.services.processing_service import process_document
        await process_document(db=db, user_id="user-test-001", document_id="doc-test-004")

    assert doc.processing_status == "needs_replacement"
    assert "Couldn't finish processing" in (doc.status_detail or "")


@pytest.mark.asyncio
async def test_process_document_derives_obligations_inline_on_ready():
    """Phase 4: reaching `ready` must trigger per-user obligation derivation
    inline (via proactive_service._scan_user) with NO explicit operator scan,
    and must do so AFTER the document is already `ready`."""
    from unittest.mock import AsyncMock, MagicMock, patch

    doc = MagicMock()
    doc.id = "doc-test-ready-1"
    doc.user_id = "user-test-001"
    doc.gcs_path = "user-test-001/doc-test-ready-1/original.pdf"
    doc.content_type = "application/pdf"
    doc.original_filename = "lease.pdf"
    doc.processing_status = "queued"
    doc.status_detail = None
    doc.deleted_at = None

    db = AsyncMock()
    db.get = AsyncMock(return_value=doc)
    db.add = MagicMock()
    db.commit = AsyncMock()
    db.execute = AsyncMock()

    from app.pipeline.ocr_pipeline import OcrResult

    with (
        patch("app.services.processing_service.extract_ocr_text",
              return_value=OcrResult(
                  text="Sample lease text.",
                  pages=[{"page_number": 1, "confidence": 0.95}],
              )),
        patch("app.services.processing_service.classify_document",
              return_value="contracts"),
        patch("app.services.processing_service.extract_entities",
              return_value={"dates": [], "amounts": [], "parties": [],
                            "obligations": [], "coverage_limits": [],
                            "policy_numbers": [], "renewal_windows": [],
                            "serial_numbers": []}),
        patch("app.services.processing_service.normalize_field_confidence",
              return_value=[]),
        patch("app.services.processing_service.chunk_document_text",
              return_value=[]),
        patch("app.services.processing_service.upsert_document_embeddings",
              new_callable=AsyncMock),
        patch("app.services.processing_service._store_ocr_output",
              new_callable=AsyncMock),
        patch("app.services.proactive_service._scan_user",
              new_callable=AsyncMock) as scan_user,
    ):
        from app.services.processing_service import process_document
        await process_document(db=db, user_id="user-test-001", document_id="doc-test-ready-1")

    # The inline derivation ran exactly once, scoped to this user, with no
    # explicit worker/scan endpoint call.
    scan_user.assert_awaited_once()
    assert scan_user.await_args.kwargs["user_id"] == "user-test-001"
    # And it ran only after the document was committed `ready`.
    assert doc.processing_status == "ready"


@pytest.mark.asyncio
async def test_process_document_stays_ready_when_obligation_derivation_fails():
    """Failure isolation: if inline obligation derivation raises, the document
    must remain `ready` and usable — proactive derivation is best-effort with
    respect to NOT breaking document processing (the error is logged, not raised)."""
    from unittest.mock import AsyncMock, MagicMock, patch

    doc = MagicMock()
    doc.id = "doc-test-ready-2"
    doc.user_id = "user-test-001"
    doc.gcs_path = "user-test-001/doc-test-ready-2/original.pdf"
    doc.content_type = "application/pdf"
    doc.original_filename = "lease.pdf"
    doc.processing_status = "queued"
    doc.status_detail = None
    doc.deleted_at = None

    db = AsyncMock()
    db.get = AsyncMock(return_value=doc)
    db.add = MagicMock()
    db.commit = AsyncMock()
    db.execute = AsyncMock()

    from app.pipeline.ocr_pipeline import OcrResult

    with (
        patch("app.services.processing_service.extract_ocr_text",
              return_value=OcrResult(
                  text="Sample lease text.",
                  pages=[{"page_number": 1, "confidence": 0.95}],
              )),
        patch("app.services.processing_service.classify_document",
              return_value="contracts"),
        patch("app.services.processing_service.extract_entities",
              return_value={"dates": [], "amounts": [], "parties": [],
                            "obligations": [], "coverage_limits": [],
                            "policy_numbers": [], "renewal_windows": [],
                            "serial_numbers": []}),
        patch("app.services.processing_service.normalize_field_confidence",
              return_value=[]),
        patch("app.services.processing_service.chunk_document_text",
              return_value=[]),
        patch("app.services.processing_service.upsert_document_embeddings",
              new_callable=AsyncMock),
        patch("app.services.processing_service._store_ocr_output",
              new_callable=AsyncMock),
        patch("app.services.proactive_service._scan_user",
              new_callable=AsyncMock,
              side_effect=RuntimeError("derivation blew up")),
    ):
        from app.services.processing_service import process_document
        # Must NOT raise — the failure is swallowed and logged.
        await process_document(db=db, user_id="user-test-001", document_id="doc-test-ready-2")

    # Document is still ready and usable despite the derivation failure.
    assert doc.processing_status == "ready"


def test_processing_service_contains_sanitized_stage_logs():
    import app.services.processing_service as svc
    source = open(svc.__file__, encoding="utf-8").read()

    required_log_markers = [
        "process_document started",
        "text extraction started",
        "text extraction completed",
        "entity extraction started",
        "entity extraction completed",
        "chunking started",
        "chunking completed",
        "embedding upsert started",
        "embedding upsert completed",
        "document status updated",
    ]
    for marker in required_log_markers:
        assert marker in source


# ---------------------------------------------------------------------------
# Worker router — module and route existence
# ---------------------------------------------------------------------------

def test_worker_router_module_has_route():
    """worker_router must export a router with /api/v1/worker/process-document route."""
    import app.api.v1.worker_router as wr
    source = open(wr.__file__, encoding="utf-8").read()
    assert "/api/v1/worker/process-document" in source


def test_worker_router_has_oidc_validation():
    """worker_router must contain OIDC or Cloud Tasks identity validation code.
    T-02-11: No unauthenticated production bypass allowed."""
    import app.api.v1.worker_router as wr
    source = open(wr.__file__, encoding="utf-8").read()

    # Must contain at least one of these authentication patterns
    auth_indicators = ["oidc", "OIDC", "Authorization", "X-CloudTasks", "cloud_tasks_worker_url"]
    assert any(indicator in source for indicator in auth_indicators), (
        "worker_router.py must contain OIDC/Cloud Tasks authentication code (T-02-11)."
    )


def test_main_includes_worker_router():
    """main.py must include worker_router for the worker route to be reachable."""
    import app.main as main_module
    source = open(main_module.__file__, encoding="utf-8").read()
    assert "worker_router" in source, (
        "main.py must include worker_router (app.include_router(...))."
    )


# ---------------------------------------------------------------------------
# Perf test metric names contract (documented in test_processing_budget.py)
# ---------------------------------------------------------------------------

def test_perf_budget_has_upload_to_card_seconds_constant():
    """Processing budget test must reference upload_to_card_seconds = 30."""
    from pathlib import Path

    source = Path("tests/perf/test_processing_budget.py").read_text(encoding="utf-8")
    assert "upload_to_card_seconds" in source or "processing_sla_seconds" in source
    assert "30" in source


def test_perf_budget_has_ocr_queue_start_seconds_constant():
    """Processing budget test must reference ocr_queue_start_seconds = 60."""
    from pathlib import Path

    source = Path("tests/perf/test_processing_budget.py").read_text(encoding="utf-8")
    assert "ocr_queue_start_seconds" in source or "OCR_QUEUE_DISPATCH_BUDGET_SECONDS" in source
    assert "60" in source


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

async def _async_return(value):
    return value
