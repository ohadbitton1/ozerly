import logging
import uuid
from datetime import datetime
from typing import Optional

from fastapi import BackgroundTasks, HTTPException, status
from sqlalchemy import select, and_, or_, exists, cast
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.config import settings
from app.core.storage import generate_upload_signed_url, get_gcs_path
from app.core.tasks import enqueue_document_processing
from app.models.db import Document, User, Chunk, EntityCard, SUPPORTED_CONTENT_TYPES_LIST, DOCUMENT_CATEGORIES

logger = logging.getLogger(__name__)

SUPPORTED_CONTENT_TYPES = {"application/pdf", "image/jpeg", "image/png"}

EXTENSION_MAP = {
    "application/pdf": "pdf",
    "image/jpeg": "jpg",
    "image/png": "png",
}

CATEGORY_ALIASES = {
    "contract": "contracts",
    "contracts": "contracts",
    "lease": "contracts",
    "leases": "contracts",
    "rental": "contracts",
    "rental agreement": "contracts",
    "bill": "bills",
    "bills": "bills",
    "warranty": "warranties",
    "warranties": "warranties",
    "insurance": "insurance",
    "receipt": "receipts",
    "receipts": "receipts",
    "invoice": "receipts",
    "invoices": "receipts",
    "subscription": "subscriptions",
    "subscriptions": "subscriptions",
    "manual": "manuals",
    "manuals": "manuals",
    "other": "other",
}


def _new_document_id() -> str:
    return str(uuid.uuid4())


async def create_upload_session(
    db: AsyncSession,
    uid: str,
    display_name: str,
    content_type: str,
    original_filename: str,
    document_category: Optional[str] = None,
) -> dict:
    """Create a pending-upload document row and return a short-lived signed URL.

    T-02-02: content_type must be in SUPPORTED_CONTENT_TYPES.
    T-02-01: uid comes exclusively from get_current_uid — never from request body.
    T-02-08: max upload size enforced via settings.max_upload_bytes (config gate only;
             GCS enforces actual bytes at upload time).
    """
    if content_type not in SUPPORTED_CONTENT_TYPES:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=(
                f"Content type '{content_type}' is not supported. "
                f"Accepted types: {sorted(SUPPORTED_CONTENT_TYPES)}"
            ),
        )

    file_extension = EXTENSION_MAP.get(content_type, "bin")
    document_id = _new_document_id()

    doc = Document(
        id=document_id,
        user_id=uid,
        display_name=display_name,
        original_filename=original_filename,
        content_type=content_type,
        file_extension=file_extension,
        document_category=normalize_document_category(document_category),
        processing_status="pending_upload",
    )
    db.add(doc)
    await db.commit()
    await db.refresh(doc)

    upload_url = generate_upload_signed_url(uid, document_id, content_type)
    return {
        "document_id": document_id,
        "signed_url": upload_url,
        "expires_in_seconds": settings.signed_url_ttl_minutes * 60,
        "processing_status": "pending_upload",
    }


async def complete_upload(
    db: AsyncSession,
    uid: str,
    document_id: str,
    gcs_path: str,
    background_tasks: Optional[BackgroundTasks] = None,
) -> Document:
    """Mark upload complete: transition to queued, store gcs_path, bump vault_version."""
    doc = await _require_owned_document(db, uid, document_id)

    expected_gcs_path = get_gcs_path(uid, document_id, f"original.{doc.file_extension}")
    if gcs_path and gcs_path != expected_gcs_path:
        logger.info(
            "Ignoring client supplied upload-complete GCS path in favor of canonical path",
            extra={"document_id": document_id, "step": "upload_complete"},
        )

    doc.gcs_path = expected_gcs_path
    doc.processing_status = "queued"
    doc.status_detail = None
    doc.updated_at = datetime.utcnow()
    db.add(doc)

    user = await db.get(User, uid)
    if user:
        user.vault_version = (user.vault_version or 0) + 1
        db.add(user)

    await db.commit()
    await db.refresh(doc)

    dispatch_id = enqueue_document_processing(uid, document_id, background_tasks=background_tasks)
    logger.info(
        "upload-complete queued processing",
        extra={
            "document_id": document_id,
            "processing_status": doc.processing_status,
            "dispatch_id": dispatch_id,
            "step": "upload_complete_dispatch",
        },
    )
    return doc


async def list_documents(
    db: AsyncSession,
    uid: str,
    document_category: Optional[str] = None,
    processing_status: Optional[str] = None,
    query: Optional[str] = None,
    page: int = 1,
    page_size: int = 20,
) -> dict:
    """List vault documents scoped by authenticated UID.

    T-02-06: filter by uid first, then by optional category/status/query.
    """
    stmt = (
        select(Document)
        .where(
            and_(
                Document.user_id == uid,
                Document.deleted_at.is_(None),
            )
        )
        .order_by(Document.updated_at.desc())
    )

    normalized_category = normalize_document_category(document_category)
    if normalized_category:
        stmt = stmt.where(Document.document_category == normalized_category)
    if processing_status:
        stmt = stmt.where(Document.processing_status == processing_status)
    if query:
        q = f"%{query}%"
        # T-02-16: search is always scoped to uid (already in base stmt).
        # Match against display_name, original_filename, document_category,
        # EntityCard.fields_json text (cast to text), and Chunk.text.
        chunk_match = exists().where(
            and_(Chunk.document_id == Document.id, Chunk.text.ilike(q))
        )
        entity_match = exists().where(
            and_(
                EntityCard.document_id == Document.id,
                cast(EntityCard.fields_json, JSONB).cast(str).ilike(q),
            )
        )
        stmt = stmt.where(
            or_(
                Document.display_name.ilike(q),
                Document.original_filename.ilike(q),
                Document.document_category.ilike(q),
                chunk_match,
                entity_match,
            )
        )

    total_stmt = stmt
    offset = (page - 1) * page_size
    stmt = stmt.offset(offset).limit(page_size)

    result = await db.execute(stmt)
    docs = result.scalars().all()

    count_result = await db.execute(select(Document.id).where(
        and_(Document.user_id == uid, Document.deleted_at.is_(None))
    ))
    total = len(count_result.scalars().all())

    return {
        "data": docs,
        "meta": {"total": total, "page": page, "page_size": page_size},
    }


async def get_document(db: AsyncSession, uid: str, document_id: str) -> Document:
    """Fetch a single document scoped by UID."""
    return await _require_owned_document(db, uid, document_id)


async def get_document_status(db: AsyncSession, uid: str, document_id: str) -> Document:
    """Lightweight status fetch scoped by UID."""
    return await _require_owned_document(db, uid, document_id)


async def replace_document(
    db: AsyncSession,
    uid: str,
    document_id: str,
    content_type: str,
    original_filename: str,
    display_name: Optional[str] = None,
) -> dict:
    """Initiate replacement upload preserving the visible document_id (PROC-05)."""
    if content_type not in SUPPORTED_CONTENT_TYPES:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=f"Content type '{content_type}' is not supported.",
        )

    doc = await _require_owned_document(db, uid, document_id)

    doc.processing_status = "pending_upload"
    doc.original_filename = original_filename
    if display_name:
        doc.display_name = display_name
    doc.content_type = content_type
    doc.file_extension = EXTENSION_MAP.get(content_type, "bin")
    doc.status_detail = None
    # Clear any prior replacement linkage when initiating a new replacement.
    # replaced_by_document_id is set on the *old* document row when a multi-doc
    # replacement strategy is used; for in-place replacement the same document_id
    # is reused and the field is cleared so the UI shows current state only.
    doc.replaced_by_document_id = None
    doc.updated_at = datetime.utcnow()
    db.add(doc)
    await db.commit()
    await db.refresh(doc)

    # Processing is re-enqueued via the normal upload-complete path:
    # client calls POST /{document_id}/upload-complete → complete_upload() →
    # enqueue_document_processing(uid, document_id).  No direct enqueue here.
    upload_url = generate_upload_signed_url(uid, document_id, content_type)
    return {
        "document_id": document_id,
        "signed_url": upload_url,
        "expires_in_seconds": settings.signed_url_ttl_minutes * 60,
        "processing_status": "pending_upload",
    }


async def _require_owned_document(db: AsyncSession, uid: str, document_id: str) -> Document:
    """Load a document and assert UID ownership. Raises 404 otherwise.

    T-02-06: never reveals cross-user documents via 403 — returns 404 to avoid enumeration.
    """
    doc = await db.get(Document, document_id)
    if doc is None or doc.user_id != uid or doc.deleted_at is not None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found",
        )
    return doc


def normalize_document_category(category: Optional[str]) -> Optional[str]:
    if not category:
        return None
    normalized = category.strip().lower().replace("_", " ")
    if not normalized or normalized == "all":
        return None
    return CATEGORY_ALIASES.get(normalized, normalized if normalized in DOCUMENT_CATEGORIES else "other")
