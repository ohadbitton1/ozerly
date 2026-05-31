from datetime import datetime
from uuid import uuid4

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from fastapi.responses import JSONResponse, Response
from sqlalchemy import func, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.auth import get_current_uid
from app.core.database import get_db_session
from app.core.storage import generate_download_signed_url
from app.models.requests import (
    DocumentUploadCreateRequest,
    DocumentUploadCompleteRequest,
    DocumentReplaceRequest,
)
from app.models.responses import (
    DocumentResponse,
    DocumentDetailResponse,
    DocumentPageTextResponse,
    ExtractedFieldResponse,
    DocumentStatusResponse,
    DocumentUploadSessionResponse,
)
from app.models.db import Chunk, EntityCard
from app.services import documents_service
from app.services.deletion_service import delete_document
from app.services.export_service import create_vault_export_zip

router = APIRouter(prefix="/api/v1/documents", tags=["documents"])


def _meta() -> dict:
    return {"request_id": str(uuid4()), "timestamp": datetime.utcnow().isoformat()}


def _doc_to_response(doc) -> DocumentResponse:
    return DocumentResponse(
        document_id=doc.id,
        user_id=doc.user_id,
        display_name=doc.display_name,
        original_filename=doc.original_filename,
        content_type=doc.content_type,
        file_extension=doc.file_extension,
        document_category=doc.document_category,
        processing_status=doc.processing_status,
        status_detail=doc.status_detail,
        created_at=doc.created_at,
        updated_at=doc.updated_at,
    )


def _doc_to_detail(
    doc,
    extracted_fields: list[ExtractedFieldResponse] | None = None,
    no_fields_reason: str | None = None,
    chunk_count: int = 0,
    pages: list[DocumentPageTextResponse] | None = None,
) -> DocumentDetailResponse:
    original_download_url = None
    if doc.gcs_path:
        original_download_url = generate_download_signed_url(doc.gcs_path)
    return DocumentDetailResponse(
        document_id=doc.id,
        user_id=doc.user_id,
        display_name=doc.display_name,
        original_filename=doc.original_filename,
        content_type=doc.content_type,
        file_extension=doc.file_extension,
        document_category=doc.document_category,
        processing_status=doc.processing_status,
        status_detail=doc.status_detail,
        gcs_path=doc.gcs_path,
        thumbnail_gcs_path=doc.thumbnail_gcs_path,
        original_download_url=original_download_url,
        field_confidence_summary=doc.field_confidence_summary,
        extracted_fields=extracted_fields or [],
        no_fields_reason=no_fields_reason,
        chunk_count=chunk_count,
        text_available=chunk_count > 0,
        pages=pages or [],
        replaced_by_document_id=doc.replaced_by_document_id,
        created_at=doc.created_at,
        updated_at=doc.updated_at,
    )


def _entity_card_to_extracted_fields(entity_card: EntityCard | None) -> list[ExtractedFieldResponse]:
    fields_json = entity_card.fields_json if entity_card is not None else None
    if not isinstance(fields_json, dict):
        return []

    entities = fields_json.get("entities") or {}
    confidence_rows = fields_json.get("confidence") or []
    if not isinstance(entities, dict):
        return []

    confidence_by_field = {
        str(row.get("field_name")): float(row.get("confidence") or 0.0)
        for row in confidence_rows
        if isinstance(row, dict) and row.get("field_name")
    }

    extracted: list[ExtractedFieldResponse] = []
    for field_name, values in entities.items():
        confidence = confidence_by_field.get(str(field_name), 0.0)
        if isinstance(values, list):
            field_values = values
        else:
            field_values = [values]
        for value in field_values:
            value_text = str(value).strip()
            if not value_text:
                continue
            extracted.append(
                ExtractedFieldResponse(
                    field_name=str(field_name),
                    field_value=value_text,
                    confidence_score=confidence,
                )
            )
    return extracted


def _entity_card_no_fields_reason(entity_card: EntityCard | None) -> str | None:
    fields_json = entity_card.fields_json if entity_card is not None else None
    if not isinstance(fields_json, dict):
        return None
    reason = fields_json.get("no_fields_reason")
    return str(reason) if reason else None


@router.post("/upload-session", status_code=status.HTTP_201_CREATED)
async def create_upload_session(
    body: DocumentUploadCreateRequest,
    uid: str = Depends(get_current_uid),
    db: AsyncSession = Depends(get_db_session),
):
    """POST /api/v1/documents/uploads — create a signed upload session.

    T-02-01: user_id never accepted from body; uid comes from Depends(get_current_uid).
    T-02-02: content_type validated against allowlist in documents_service.
    T-02-08: max_upload_bytes is a config gate; GCS enforces actual byte limit.
    """
    result = await documents_service.create_upload_session(
        db=db,
        uid=uid,
        display_name=body.display_name,
        content_type=body.content_type,
        original_filename=body.original_filename or body.display_name,
        document_category=body.hint_category,
    )
    session = DocumentUploadSessionResponse(**result)
    return {"data": session.model_dump(), "meta": _meta()}


@router.post("/{document_id}/upload-complete")
async def complete_upload(
    document_id: str,
    body: DocumentUploadCompleteRequest,
    background_tasks: BackgroundTasks,
    uid: str = Depends(get_current_uid),
    db: AsyncSession = Depends(get_db_session),
):
    """POST /api/v1/documents/{document_id}/upload-complete — transition to queued."""
    doc = await documents_service.complete_upload(
        db=db,
        uid=uid,
        document_id=document_id,
        gcs_path=body.gcs_path,
        background_tasks=background_tasks,
    )
    return {"data": _doc_to_response(doc).model_dump(), "meta": _meta()}


@router.get("")
async def list_documents(
    document_category: str | None = None,
    processing_status: str | None = None,
    query: str | None = None,
    page: int = 1,
    page_size: int = 20,
    uid: str = Depends(get_current_uid),
    db: AsyncSession = Depends(get_db_session),
):
    """GET /api/v1/documents — list vault documents scoped by authenticated UID."""
    result = await documents_service.list_documents(
        db=db,
        uid=uid,
        document_category=document_category,
        processing_status=processing_status,
        query=query,
        page=page,
        page_size=page_size,
    )
    docs = [_doc_to_response(d).model_dump() for d in result["data"]]
    return {"data": docs, "meta": {**result["meta"], **_meta()}}


@router.get("/{document_id}")
async def get_document(
    document_id: str,
    uid: str = Depends(get_current_uid),
    db: AsyncSession = Depends(get_db_session),
):
    """GET /api/v1/documents/{document_id} — full document detail."""
    doc = await documents_service.get_document(db=db, uid=uid, document_id=document_id)
    entity_result = await db.execute(
        select(EntityCard)
        .where(EntityCard.document_id == document_id, EntityCard.user_id == uid)
        .order_by(EntityCard.card_version.desc())
    )
    entity_card = entity_result.scalars().first()
    extracted_fields = _entity_card_to_extracted_fields(entity_card)
    chunk_count_result = await db.execute(
        select(func.count()).select_from(Chunk).where(
            Chunk.document_id == document_id,
            Chunk.user_id == uid,
            Chunk.text.is_not(None),
            Chunk.text != "",
        )
    )
    chunk_count = int(chunk_count_result.scalar_one() or 0)
    pages = await _load_document_pages(db, document_id=document_id, user_id=uid)
    return {
        "data": _doc_to_detail(
            doc,
            extracted_fields,
            _entity_card_no_fields_reason(entity_card),
            chunk_count,
            pages,
        ).model_dump(),
        "meta": _meta(),
    }


async def _load_document_pages(
    db: AsyncSession,
    *,
    document_id: str,
    user_id: str,
) -> list[DocumentPageTextResponse]:
    """Return ordered per-page OCR text for the Original tab fallback (Issue A).

    Concatenates multiple chunks on the same page with newlines so the Android
    Original tab can render the cited page even when no signed download URL
    is available.
    """
    chunk_text_result = await db.execute(
        select(Chunk.page_number, Chunk.text)
        .where(
            Chunk.document_id == document_id,
            Chunk.user_id == user_id,
            Chunk.text.is_not(None),
            Chunk.text != "",
        )
        .order_by(Chunk.page_number.asc(), Chunk.id.asc())
    )
    by_page: dict[int, list[str]] = {}
    for page_number, text in chunk_text_result.all():
        page_int = int(page_number or 1)
        by_page.setdefault(page_int, []).append(str(text))
    return [
        DocumentPageTextResponse(
            page_number=page,
            text="\n".join(parts),
        )
        for page, parts in sorted(by_page.items())
    ]


@router.get("/{document_id}/status")
async def get_document_status(
    document_id: str,
    uid: str = Depends(get_current_uid),
    db: AsyncSession = Depends(get_db_session),
):
    """GET /api/v1/documents/{document_id}/status — lightweight processing status poll."""
    doc = await documents_service.get_document_status(db=db, uid=uid, document_id=document_id)
    status_resp = DocumentStatusResponse(
        document_id=doc.id,
        processing_status=doc.processing_status,
        status_detail=doc.status_detail,
        updated_at=doc.updated_at,
    )
    return {"data": status_resp.model_dump(), "meta": _meta()}


@router.post("/{document_id}/replace")
async def replace_document(
    document_id: str,
    body: DocumentReplaceRequest,
    uid: str = Depends(get_current_uid),
    db: AsyncSession = Depends(get_db_session),
):
    """POST /api/v1/documents/{document_id}/replace — initiate replacement upload.

    PROC-05: preserves visible document_id. Old source remains visible until
    upload-complete succeeds or replacement processing sets needs_replacement.
    """
    result = await documents_service.replace_document(
        db=db,
        uid=uid,
        document_id=document_id,
        content_type=body.content_type,
        original_filename=body.original_filename,
        display_name=body.display_name,
    )
    session = DocumentUploadSessionResponse(**result)
    return {"data": session.model_dump(), "meta": _meta()}


@router.delete("/{document_id}")
async def delete_document_endpoint(
    document_id: str,
    uid: str = Depends(get_current_uid),
    db: AsyncSession = Depends(get_db_session),
):
    """DELETE /api/v1/documents/{document_id} — permanently delete a vault document.

    T-02-17: Ownership is verified before deletion; uses only the canonical
    deletion_service.delete_document — never raw ORM deletion.
    T-02-19: deletion_service writes DeletionAuditLog; audit_id is returned.
    """
    try:
        doc = await documents_service.get_document(db=db, uid=uid, document_id=document_id)
    except HTTPException as exc:
        if exc.status_code == status.HTTP_404_NOT_FOUND:
            return {"data": {"document_id": document_id}, "meta": _meta()}
        raise

    audit = await delete_document(
        db_session=db,
        user_id=uid,
        document_id=document_id,
        file_extension=doc.file_extension,
        deleted_by="user_request",
    )
    return {
        "data": {"audit_id": str(audit.id), "document_id": document_id},
        "meta": _meta(),
    }


@router.get("/export")
async def export_vault(
    uid: str = Depends(get_current_uid),
    db: AsyncSession = Depends(get_db_session),
):
    """GET /api/v1/documents/export — download full vault as a ZIP archive.

    T-02-20: Only the authenticated user's documents are included.
    T-02-18: Archive paths are sanitized in export_service.
    """
    zip_bytes = await create_vault_export_zip(db=db, user_id=uid)
    return Response(
        content=zip_bytes,
        media_type="application/zip",
        headers={"Content-Disposition": 'attachment; filename="ozerly-vault-export.zip"'},
    )


@router.get("/{document_id}/export")
async def export_document(
    document_id: str,
    uid: str = Depends(get_current_uid),
    db: AsyncSession = Depends(get_db_session),
):
    """GET /api/v1/documents/{document_id}/export — download a single document as ZIP.

    T-02-20: Ownership verified via user_id scope in export_service.
    T-02-18: Archive paths are sanitized in export_service.
    """
    # Verify ownership before export (T-02-20)
    await documents_service.get_document(db=db, uid=uid, document_id=document_id)

    zip_bytes = await create_vault_export_zip(
        db=db, user_id=uid, document_id=document_id
    )
    return Response(
        content=zip_bytes,
        media_type="application/zip",
        headers={"Content-Disposition": 'attachment; filename="ozerly-vault-export.zip"'},
    )
