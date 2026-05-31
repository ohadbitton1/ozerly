"""
Chunking pipeline — splits document text into fixed-size chunks for embedding.

Each chunk carries metadata required for Qdrant payload and deletion cascade:
  document_id, user_id, chunk_id, page_number, ocr_confidence, text.

Threat mitigations:
  T-02-13: Chunk text is not logged; only document_id and chunk count are logged.
"""

import uuid
import logging
from dataclasses import dataclass, field
from typing import List, Optional

logger = logging.getLogger(__name__)

# Chunk configuration — tuned for text-embedding-3-small (8191 token limit).
# Target ~400 tokens per chunk; 1 token ≈ 4 chars for English prose.
_CHUNK_SIZE_CHARS = 1600
_CHUNK_OVERLAP_CHARS = 200


@dataclass
class ChunkPayload:
    """A single text chunk ready for embedding and Qdrant upsert."""
    document_id: str
    user_id: str
    chunk_id: str
    text: str
    page_number: Optional[int] = None
    ocr_confidence: Optional[float] = None


def chunk_document_text(
    document_id: str,
    user_id: str,
    text: str,
    page_confidence: List[dict],
) -> List[ChunkPayload]:
    """Split document text into overlapping chunks for embedding.

    Args:
        document_id: Document row ID.
        user_id: Owner user ID.
        text: Full OCR-extracted text to chunk.
        page_confidence: List of {"page_number": int, "confidence": float} dicts
                         from OCR extraction.

    Returns:
        List of ChunkPayload objects. Never empty for non-empty text.

    T-02-13: Only document_id and chunk count are logged, not the text content.
    """
    if not text or not text.strip():
        logger.warning(
            "chunk_document_text called with empty text",
            extra={"document_id": document_id},
        )
        return []

    # Derive default confidence from the first page (or 1.0 if unavailable)
    default_confidence: Optional[float] = None
    if page_confidence:
        default_confidence = page_confidence[0].get("confidence", 1.0)

    chunks: List[ChunkPayload] = []
    start = 0
    chunk_index = 0

    while start < len(text):
        end = start + _CHUNK_SIZE_CHARS
        chunk_text = text[start:end].strip()

        if chunk_text:
            chunk_id = str(uuid.uuid4())
            # Page number attribution: approximate from character position
            page_number = _estimate_page(start, len(text), page_confidence)
            # Use the confidence of the estimated page
            ocr_confidence = _page_confidence_for(page_number, page_confidence, default_confidence)

            chunks.append(
                ChunkPayload(
                    document_id=document_id,
                    user_id=user_id,
                    chunk_id=chunk_id,
                    text=chunk_text,
                    page_number=page_number,
                    ocr_confidence=ocr_confidence,
                )
            )
        chunk_index += 1
        # Overlap: next chunk starts _CHUNK_OVERLAP_CHARS before end of current
        step = max(1, _CHUNK_SIZE_CHARS - _CHUNK_OVERLAP_CHARS)
        start += step

    logger.debug(
        "chunk_document_text complete",
        extra={"document_id": document_id, "chunk_count": len(chunks)},
    )
    return chunks


def _estimate_page(
    char_position: int,
    total_chars: int,
    page_confidence: List[dict],
) -> Optional[int]:
    """Estimate which page a character position falls on."""
    if not page_confidence or total_chars == 0:
        return 1
    num_pages = len(page_confidence)
    chars_per_page = total_chars / num_pages
    page_index = int(char_position / chars_per_page)
    page_index = min(page_index, num_pages - 1)
    return page_confidence[page_index].get("page_number", page_index + 1)


def _page_confidence_for(
    page_number: Optional[int],
    page_confidence: List[dict],
    default: Optional[float],
) -> Optional[float]:
    """Look up the OCR confidence for a given page number."""
    if page_number is None:
        return default
    for pc in page_confidence:
        if pc.get("page_number") == page_number:
            return pc.get("confidence", default)
    return default
