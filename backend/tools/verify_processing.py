r"""Verify document processing without printing document text.

Examples:
  python tools/verify_processing.py --pdf-file C:\path\sample.pdf
  python tools/verify_processing.py --user-id UID --document-id DOC_ID --rerun
"""

import argparse
import asyncio
import json
from pathlib import Path

from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.core.qdrant import count_vectors_for_document
from app.models.db import Chunk, Document, EntityCard
from app.pipeline.chunking_pipeline import chunk_document_text
from app.pipeline.entity_extraction_pipeline import extract_entities
from app.pipeline.ocr_pipeline import _extract_pdf_text_from_file
from app.services.processing_service import process_document


def _entity_counts(raw_entities: dict) -> dict[str, int]:
    counts: dict[str, int] = {}
    for field_name, value in (raw_entities or {}).items():
        if isinstance(value, list):
            counts[str(field_name)] = len([item for item in value if str(item).strip()])
        else:
            counts[str(field_name)] = 1 if str(value or "").strip() else 0
    return counts


async def _verify_pdf_file(path: Path) -> dict:
    result = _extract_pdf_text_from_file(str(path))
    chunks = chunk_document_text(
        document_id="local-pdf",
        user_id="local-user",
        text=result.text,
        page_confidence=result.pages,
    )
    chunks = [chunk for chunk in chunks if chunk.text and chunk.text.strip()]
    entities = extract_entities(result.text, "other")
    entity_counts = _entity_counts(entities)
    entity_value_count = sum(entity_counts.values())
    return {
        "mode": "pdf_file",
        "final_status": "ready" if result.text.strip() and chunks else "needs_replacement",
        "text_length": len(result.text or ""),
        "page_count": len(result.pages or []),
        "chunk_count": len(chunks),
        "entity_value_count": entity_value_count,
        "entity_counts": entity_counts,
        "no_fields_reason": "no_supported_field_patterns_found" if entity_value_count == 0 else None,
    }


async def _verify_document(user_id: str, document_id: str, rerun: bool) -> dict:
    async with AsyncSessionLocal() as db:
        if rerun:
            await process_document(db=db, user_id=user_id, document_id=document_id)

        doc = await db.get(Document, document_id)
        if doc is None or doc.user_id != user_id:
            return {
                "mode": "document",
                "document_id": document_id,
                "final_status": "missing",
            }

        chunks = (
            await db.execute(select(Chunk).where(Chunk.document_id == document_id))
        ).scalars().all()
        cards = (
            await db.execute(select(EntityCard).where(EntityCard.document_id == document_id))
        ).scalars().all()

        entity_counts: dict[str, int] = {}
        no_fields_reason = None
        for card in cards:
            fields_json = card.fields_json or {}
            no_fields_reason = no_fields_reason or fields_json.get("no_fields_reason")
            for field_name, value in (fields_json.get("entities") or {}).items():
                if isinstance(value, list):
                    entity_counts[str(field_name)] = entity_counts.get(str(field_name), 0) + len(
                        [item for item in value if str(item).strip()]
                    )
                elif str(value or "").strip():
                    entity_counts[str(field_name)] = entity_counts.get(str(field_name), 0) + 1

        text_length = sum(len((chunk.text or "").strip()) for chunk in chunks)
        vector_count = await count_vectors_for_document(user_id, document_id)
        return {
            "mode": "document",
            "document_id": document_id,
            "final_status": doc.processing_status,
            "status_detail": doc.status_detail,
            "content_type": doc.content_type,
            "text_length": text_length,
            "chunk_count": len([chunk for chunk in chunks if (chunk.text or "").strip()]),
            "entity_card_count": len(cards),
            "entity_value_count": sum(entity_counts.values()),
            "entity_counts": entity_counts,
            "vector_count": vector_count,
            "no_fields_reason": no_fields_reason,
        }


async def _main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--pdf-file")
    parser.add_argument("--user-id")
    parser.add_argument("--document-id")
    parser.add_argument("--rerun", action="store_true")
    args = parser.parse_args()

    if args.pdf_file:
        payload = await _verify_pdf_file(Path(args.pdf_file))
    elif args.user_id and args.document_id:
        payload = await _verify_document(args.user_id, args.document_id, args.rerun)
    else:
        parser.error("Provide --pdf-file or both --user-id and --document-id")

    print(json.dumps(payload, indent=2, sort_keys=True))


if __name__ == "__main__":
    asyncio.run(_main())
