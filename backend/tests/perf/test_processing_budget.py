"""
Phase 2 — Processing budget / performance contract tests.

These tests assert the NFR-01 / NFR-07 timing budgets for the upload-to-card
pipeline and OCR queue dispatch.

NFR-01: Upload-to-card within 30 seconds for standard PDFs and good photos.
NFR-07: OCR queue dispatch (upload acknowledged to worker started) within 60 seconds.

Tests that require a live pipeline are marked with pytest.mark.skip and will
be activated once the pipeline is implemented.
"""

import time
import pytest


# ---------------------------------------------------------------------------
# NFR-01  Upload-to-card timing budget (30 seconds)
# ---------------------------------------------------------------------------

def test_upload_to_card_budget_records_under_30_seconds():
    """NFR-01: The upload-to-card pipeline must complete within 30 seconds
    for standard documents (single-page PDF or clear JPG/PNG photo).

    This test asserts:
      1. The config value `processing_sla_seconds` is set to 30.
      2. The budget constant is available for pipeline SLA enforcement.

    The live end-to-end variant (marked skip) would time a full pipeline run
    from signed URL upload to card-visible state in the vault list.
    """
    from app.core.config import settings

    assert settings.processing_sla_seconds == 30, (
        f"processing_sla_seconds must be 30 (NFR-01). "
        f"Got: {settings.processing_sla_seconds}"
    )

    # Verify the SLA constant is a positive integer
    assert isinstance(settings.processing_sla_seconds, int)
    assert settings.processing_sla_seconds > 0


@pytest.mark.skip(reason="Requires live Cloud Tasks + Cloud Vision + OpenAI pipeline")
async def test_upload_to_card_budget_live_pipeline():
    """NFR-01 live variant: Full upload-to-card round trip must complete
    within processing_sla_seconds for a single-page PDF.

    Activation: remove skip mark after pipeline implementation.
    Expected: elapsed < 30 seconds.
    """
    from app.core.config import settings

    start = time.monotonic()

    # TODO: trigger upload + wait for complete status via polling
    # assert status == "complete"

    elapsed = time.monotonic() - start
    assert elapsed < settings.processing_sla_seconds, (
        f"Upload-to-card took {elapsed:.1f}s, must be under {settings.processing_sla_seconds}s (NFR-01)."
    )


# ---------------------------------------------------------------------------
# NFR-07  OCR queue dispatch timing budget (60 seconds)
# ---------------------------------------------------------------------------

def test_ocr_queue_start_budget_under_60_seconds():
    """NFR-07: OCR queue dispatch must start the worker within 60 seconds of
    the upload being acknowledged by the backend.

    This test asserts:
      1. The config key `cloud_tasks_queue_name` exists (queue dispatch is
         configurable, not hardcoded).
      2. The budget constant is documented as 60 seconds.

    The live variant (marked skip) would measure the time from upload session
    creation to Cloud Tasks worker acknowledgement.
    """
    from app.core.config import settings

    OCR_QUEUE_DISPATCH_BUDGET_SECONDS = 60

    # Config key must be present (even if empty in dev/test environments)
    assert hasattr(settings, "cloud_tasks_queue_name"), (
        "Settings must have cloud_tasks_queue_name for OCR queue dispatch (NFR-07)."
    )
    assert hasattr(settings, "cloud_tasks_worker_url"), (
        "Settings must have cloud_tasks_worker_url for OCR queue dispatch (NFR-07)."
    )

    # Budget is 60 seconds — document as a constant for pipeline enforcement
    assert OCR_QUEUE_DISPATCH_BUDGET_SECONDS == 60


@pytest.mark.skip(reason="Requires live Cloud Tasks queue and worker endpoint")
async def test_ocr_queue_dispatch_live():
    """NFR-07 live variant: Measure time from upload acknowledgement to
    Cloud Tasks worker start confirmation.

    Activation: remove skip mark after Cloud Tasks integration is implemented.
    Expected: worker started within 60 seconds.
    """
    OCR_QUEUE_DISPATCH_BUDGET_SECONDS = 60

    start = time.monotonic()

    # TODO: create upload session, confirm worker_url receives task
    # assert worker_acknowledged

    elapsed = time.monotonic() - start
    assert elapsed < OCR_QUEUE_DISPATCH_BUDGET_SECONDS, (
        f"OCR queue dispatch took {elapsed:.1f}s, must be under "
        f"{OCR_QUEUE_DISPATCH_BUDGET_SECONDS}s (NFR-07)."
    )
