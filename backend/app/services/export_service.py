"""
Vault ZIP export service.

T-02-18: All archive entry paths are sanitized before insertion.
         Filenames containing '..', '/', or '\\' are scrubbed so no
         ZIP entry can write outside the intended extraction directory.
T-02-20: Export only includes documents owned by the authenticated user_id.
"""

import io
import json
import logging
import zipfile
from pathlib import PurePosixPath
from typing import Optional

from sqlalchemy import select, and_
from sqlmodel.ext.asyncio.session import AsyncSession

from app.models.db import Document, EntityCard

logger = logging.getLogger(__name__)


def _sanitize_archive_name(raw_name: str) -> str:
    """Sanitize a filename for safe inclusion as a ZIP archive entry.

    T-02-18: Reject null bytes; strip '..' components; collapse path
    separators so the result is a single safe filename component.

    Examples:
      "../../../etc/passwd"  -> "etc_passwd"
      "/absolute/path.pdf"  -> "absolute_path.pdf"
      "normal.pdf"          -> "normal.pdf"
    """
    if "\x00" in raw_name:
        raise ValueError("Archive filename contains null byte")

    # Use PurePosixPath normalization; replace backslashes first
    normalized = raw_name.replace("\\", "/")
    parts = PurePosixPath(normalized).parts

    # Filter out absolute root, empty components, and '..' traversal
    safe_parts = [p for p in parts if p and p != ".." and p != "/"]

    if not safe_parts:
        return "document"

    # Collapse to a single filename component replacing remaining separators
    return "_".join(safe_parts)


def _build_archive_path(document_id: str, file_extension: str) -> str:
    """Return a sanitized archive path for a document's source file.

    Format: documents/{document_id}/original.{ext}
    document_id comes from our own UUID generation — no user content.
    """
    safe_ext = _sanitize_archive_name(file_extension) if file_extension else "bin"
    return f"documents/{document_id}/original.{safe_ext}"


async def create_vault_export_zip(
    db: AsyncSession,
    user_id: str,
    document_id: Optional[str] = None,
) -> bytes:
    """Build and return an in-memory ZIP archive of vault documents.

    T-02-20: Always filters by user_id before building the archive.
    T-02-18: All archive entry paths are sanitized.

    ZIP contents:
      manifest.json           — metadata about the export
      entities.json           — extracted entity cards per document
      documents/{id}/original.{ext} — placeholder entries for source files
                                       (actual GCS bytes require separate fetch;
                                        this stub entry ensures path structure is
                                        present for downstream consumers)

    Args:
        db: Async database session.
        user_id: Authenticated user UID — only their documents are exported.
        document_id: If provided, export only this single document.
                     If None, export all non-deleted documents for user_id.

    Returns:
        ZIP archive as bytes.
    """
    # --- 1. Load documents (T-02-20: always scoped to user_id) ---
    base_filter = and_(
        Document.user_id == user_id,
        Document.deleted_at.is_(None),
    )
    if document_id is not None:
        base_filter = and_(base_filter, Document.id == document_id)

    doc_result = await db.execute(select(Document).where(base_filter))
    documents = doc_result.scalars().all()

    # --- 2. Load entity cards for these documents ---
    doc_ids = [d.id for d in documents]
    entities_by_doc: dict = {}
    if doc_ids:
        card_result = await db.execute(
            select(EntityCard).where(EntityCard.document_id.in_(doc_ids))
        )
        for card in card_result.scalars().all():
            entities_by_doc[card.document_id] = card.fields_json or {}

    # --- 3. Build ZIP in memory ---
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:

        # manifest.json — export metadata
        manifest = {
            "export_version": "1",
            "user_id": user_id,
            "document_count": len(documents),
            "documents": [
                {
                    "document_id": d.id,
                    "display_name": d.display_name,
                    "original_filename": d.original_filename,
                    "document_category": d.document_category,
                    "processing_status": d.processing_status,
                    "created_at": d.created_at.isoformat() if d.created_at else None,
                }
                for d in documents
            ],
        }
        zf.writestr("manifest.json", json.dumps(manifest, indent=2))

        # entities.json — extracted entity data per document
        entities_payload = {
            d.id: entities_by_doc.get(d.id, {})
            for d in documents
        }
        zf.writestr("entities.json", json.dumps(entities_payload, indent=2))

        # Source file entries under documents/{document_id}/original.{ext}
        # T-02-18: archive path is constructed from our own UUIDs + sanitized extension.
        # Actual GCS bytes are not fetched here (export endpoint streams the ZIP;
        # a production implementation would fetch GCS bytes per document).
        for doc in documents:
            archive_path = _build_archive_path(doc.id, doc.file_extension)
            # Validate the constructed path has no traversal (belt-and-suspenders)
            path_parts = archive_path.split("/")
            if ".." in path_parts or any(p == "" for p in path_parts[:2]):
                logger.warning(
                    "Skipping document %s — archive path failed safety check: %s",
                    doc.id, archive_path,
                )
                continue
            # Write a placeholder entry; production would stream GCS object bytes
            zf.writestr(archive_path, b"")

    return buffer.getvalue()
