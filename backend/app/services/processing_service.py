"""
Processing orchestration service — end-to-end OCR/classify/extract/confidence/chunk/embed.

Status transitions for a document:
  queued -> reading_text -> extracting_info -> ready
  queued -> reading_text -> needs_replacement  (on OCR failure)

Threat mitigations:
  T-02-13: OCR text, entity values, and source snippets are NEVER logged.
           Only document_id and step name appear in log entries.
  T-02-14: Processing failure maps to durable needs_replacement state.
           The document row is never deleted on failure.
  T-02-15: Category string and entity schema are validated before DB writes.
"""

import json
import logging
from datetime import datetime
from typing import Optional

from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.config import settings
from app.core.storage import get_gcs_path
from app.models.db import Document, EntityCard, Chunk, DOCUMENT_CATEGORIES
from app.pipeline.ocr_pipeline import OcrResult, OcrError, extract_ocr_text
from app.pipeline.classification_pipeline import classify_document
from app.pipeline.entity_extraction_pipeline import extract_entities
from app.pipeline.confidence_pipeline import normalize_field_confidence
from app.pipeline.chunking_pipeline import chunk_document_text
from app.pipeline.embedding_pipeline import upsert_document_embeddings
from app.core.provider_diagnostics import diagnostic_extra

logger = logging.getLogger(__name__)


async def process_document(
    db: AsyncSession,
    user_id: str,
    document_id: str,
) -> None:
    """Orchestrate full document processing: OCR -> classify -> extract -> confidence -> chunk -> embed.

    On success: sets processing_status="ready" and writes EntityCard + Chunk rows.
    On OCR failure: sets processing_status="needs_replacement", status_detail="Couldn't read clearly".
    The document row is NEVER deleted on failure (T-02-14).

    Args:
        db: Async database session.
        user_id: Owner user ID — used for ownership verification and collection routing.
        document_id: Document row ID to process.
    """
    # Load and verify ownership
    doc = await db.get(Document, document_id)
    if doc is None or doc.user_id != user_id or doc.deleted_at is not None:
        logger.error(
            "process_document: document not found or wrong owner",
            extra={"document_id": document_id, "step": "load"},
        )
        return

    logger.info(
        "process_document started",
        extra={
            "document_id": document_id,
            "content_type": doc.content_type,
            "step": "process_start",
        },
    )

    # --- Step 1: reading_text ---
    await _set_status(db, doc, "reading_text")

    ocr_result: Optional[OcrResult] = None
    try:
        logger.info(
            "text extraction started",
            extra={
                "document_id": document_id,
                "content_type": doc.content_type,
                "step": "text_extract_start",
            },
        )
        ocr_result = extract_ocr_text(
            gcs_path=doc.gcs_path or "",
            content_type=doc.content_type or "application/pdf",
        )
        logger.info(
            "text extraction completed",
            extra={
                "document_id": document_id,
                "text_length": len(ocr_result.text or ""),
                "page_count": len(ocr_result.pages or []),
                "step": "text_extract_complete",
            },
        )
    except OcrError as exc:
        # T-02-14: map failure to needs_replacement — do not delete the document
        diagnostic = getattr(exc, "diagnostic", None)
        logger.error(
            "process_document: OCR failed",
            extra={
                "document_id": document_id,
                "error_class": type(exc).__name__,
                "step": "ocr",
                **diagnostic_extra(diagnostic),
                # T-02-13: no text/content fields logged
            },
        )
        await _set_status(
            db, doc, "needs_replacement",
            detail="Couldn't read clearly",
        )
        return
    except Exception as exc:
        logger.error(
            "process_document: unexpected OCR error",
            extra={
                "document_id": document_id,
                "error_class": type(exc).__name__,
                "step": "ocr",
            },
        )
        await _set_status(
            db, doc, "needs_replacement",
            detail="Couldn't read clearly",
        )
        return

    # Treat blank/empty text as an unreadable document
    if not ocr_result.text or not ocr_result.text.strip():
        logger.warning(
            "process_document: OCR returned empty text",
            extra={"document_id": document_id, "step": "ocr_empty"},
        )
        await _set_status(
            db, doc, "needs_replacement",
            detail="Couldn't read clearly",
        )
        return

    # Persist OCR output to GCS
    await _store_ocr_output(user_id, document_id, ocr_result)

    # --- Step 2: extracting_info ---
    await _set_status(db, doc, "extracting_info")

    try:
        # Classification — T-02-15: validate output against allowed category set
        raw_category = classify_document(text=ocr_result.text, filename=doc.original_filename or "")
        category = raw_category if raw_category in DOCUMENT_CATEGORIES else "other"
        doc.document_category = category
        db.add(doc)
        await db.commit()

        # Entity extraction
        logger.info(
            "entity extraction started",
            extra={"document_id": document_id, "category": category, "step": "entity_extract_start"},
        )
        raw_entities = extract_entities(text=ocr_result.text, category=category)
        entity_counts = _entity_counts(raw_entities)
        entity_value_count = sum(entity_counts.values())
        logger.info(
            "entity extraction completed",
            extra={
                "document_id": document_id,
                "entity_value_count": entity_value_count,
                "entity_counts": entity_counts,
                "step": "entity_extract_complete",
            },
        )

        # Confidence normalization
        confidence_fields = normalize_field_confidence(
            fields=raw_entities, ocr_result=ocr_result
        )

        # Build field_confidence_summary for the Document row (field_name -> confidence float)
        confidence_summary = {item["field_name"]: item["confidence"] for item in confidence_fields}
        doc.field_confidence_summary = confidence_summary
        if entity_value_count == 0:
            doc.status_detail = "no_supported_field_patterns_found"
        else:
            doc.status_detail = None
        db.add(doc)
        await db.commit()

        # Write EntityCard row
        entity_card = EntityCard(
            document_id=document_id,
            user_id=user_id,
            fields_json={
                "entities": raw_entities,
                "confidence": confidence_fields,
                "no_fields_reason": "no_supported_field_patterns_found" if entity_value_count == 0 else None,
            },
            card_version=1,
        )
        db.add(entity_card)
        await db.commit()

        # Chunking
        logger.info(
            "chunking started",
            extra={"document_id": document_id, "text_length": len(ocr_result.text or ""), "step": "chunk_start"},
        )
        chunks = chunk_document_text(
            document_id=document_id,
            user_id=user_id,
            text=ocr_result.text,
            page_confidence=ocr_result.pages,
        )
        chunks = [chunk for chunk in chunks if chunk.text and chunk.text.strip()]
        logger.info(
            "chunking completed",
            extra={"document_id": document_id, "chunk_count": len(chunks), "step": "chunk_complete"},
        )

        # Write Chunk rows
        for chunk_payload in chunks:
            chunk_row = Chunk(
                document_id=document_id,
                user_id=user_id,
                text=chunk_payload.text,
                page_number=chunk_payload.page_number,
                ocr_confidence=chunk_payload.ocr_confidence,
                embedding_model="text-embedding-3-small",
                qdrant_point_id=chunk_payload.chunk_id,
            )
            db.add(chunk_row)
        await db.commit()

        # Embedding upsert — T-02-12: collection name from build_collection_name(user_id)
        if chunks:
            logger.info(
                "embedding upsert started",
                extra={"document_id": document_id, "chunk_count": len(chunks), "step": "embed_start"},
            )
            await upsert_document_embeddings(
                user_id=user_id,
                document_id=document_id,
                chunks=chunks,
            )
            logger.info(
                "embedding upsert completed",
                extra={"document_id": document_id, "vector_count": len(chunks), "step": "embed_complete"},
            )
    except Exception as exc:
        diagnostic = getattr(exc, "diagnostic", None)
        logger.error(
            "process_document: extraction/chunk/embed failed",
            extra={
                "document_id": document_id,
                "error_class": type(exc).__name__,
                "step": "process_failed",
                **diagnostic_extra(diagnostic),
            },
            exc_info=True,
        )
        await _set_status(
            db,
            doc,
            "needs_replacement",
            detail="Couldn't finish processing. Try again.",
        )
        return

    # --- Step 3: ready ---
    await _set_status(db, doc, "ready", detail=doc.status_detail)
    # Phase 4 hook: derive proactive obligations + reconcile notification schedules
    # for this user as soon as the document is ready, so proactive intelligence
    # surfaces without an operator scan or the daily Cloud Scheduler. Reuses the
    # same per-user entry point as the worker endpoint and is idempotent (upsert by
    # (document_id, obligation_type)). MUST run AFTER the ready commit above:
    # _scan_user filters on processing_status == "ready".
    #
    # Best-effort applies ONLY to not breaking document processing: a derivation
    # error must not fail the upload, lose the document, or break OCR/search — the
    # document stays "ready" and usable. It does NOT make proactive intelligence
    # optional; for a deterministic-deadline document this is the primary path and
    # the failure is logged distinctly so it cannot pass silently.
    try:
        from app.services import proactive_service  # lazy import — circular dep

        await proactive_service._scan_user(db=db, user_id=user_id)
    except Exception:
        logger.exception(
            "phase4 obligation derivation failed",
            extra={"document_id": document_id, "step": "ready_obligation_derivation"},
        )
        # Do not fail upstream processing — the document remains "ready" and usable.
    # Phase 4 hook: enqueue processing-complete notification immediately.
    try:
        from app.services import notification_service  # lazy import - circular dep

        await notification_service.send_immediate(
            db=db,
            user_id=user_id,
            document_id=document_id,
            event_type="document_processed",
        )
    except Exception:
        logger.exception(
            "phase4 notification send_immediate failed",
            extra={"document_id": document_id, "step": "ready_post_hook"},
        )
        # Do not fail upstream processing - Phase 4 notification is best-effort.
    logger.info(
        "process_document: complete",
        extra={"document_id": document_id, "step": "ready"},
    )


async def _set_status(
    db: AsyncSession,
    doc: Document,
    status: str,
    detail: Optional[str] = None,
) -> None:
    """Update document processing_status and commit."""
    doc.processing_status = status
    doc.status_detail = detail
    doc.updated_at = datetime.utcnow()
    db.add(doc)
    await db.commit()
    logger.info(
        "document status updated",
        extra={
            "document_id": doc.id,
            "processing_status": status,
            "status_detail": detail,
            "step": "status_update",
        },
    )


def _entity_counts(raw_entities: dict) -> dict[str, int]:
    counts: dict[str, int] = {}
    for field_name, value in (raw_entities or {}).items():
        if isinstance(value, list):
            counts[str(field_name)] = len([item for item in value if str(item).strip()])
        else:
            counts[str(field_name)] = 1 if str(value or "").strip() else 0
    return counts


async def _store_ocr_output(
    user_id: str,
    document_id: str,
    ocr_result: OcrResult,
) -> None:
    """Store OCR output JSON at {user_id}/{document_id}/ocr_output.json in GCS.

    T-02-13: This is an internal storage write; the content is not logged.
    """
    try:
        from google.cloud import storage as gcs_storage

        from app.core.config import settings

        payload = json.dumps(
            {
                "pages": ocr_result.pages,
                # T-02-13: text is stored to GCS (per-user bucket) but never logged
                "text_length": len(ocr_result.text),
            }
        ).encode("utf-8")

        client = gcs_storage.Client()
        bucket = client.bucket(settings.gcs_bucket_name)
        blob_name = f"{user_id}/{document_id}/ocr_output.json"
        blob = bucket.blob(blob_name)
        blob.upload_from_string(payload, content_type="application/json")
    except Exception as exc:
        # Non-fatal: OCR output storage failure does not block processing.
        logger.error(
            "process_document: failed to store OCR output",
            extra={
                "document_id": document_id,
                "error_class": type(exc).__name__,
                "step": "store_ocr",
            },
        )
