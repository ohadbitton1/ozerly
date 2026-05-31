"""
Embedding pipeline — generates OpenAI embeddings and upserts them to Qdrant.

Per-user isolation: collection name ALWAYS comes from build_collection_name(user_id).
Payload includes document_id, chunk_id, page_number, ocr_confidence for deletion cascade.

Threat mitigations:
  T-02-12: Qdrant collection name derived only from build_collection_name(user_id).
           Payload always includes document_id so deletion can filter by it.
  T-02-13: Chunk text is not logged; only document_id and chunk count are logged.
"""

import logging
from typing import List, Optional

from app.core.provider_diagnostics import (
    ProviderDiagnostic,
    diagnostic_extra,
    openai_config_diagnostic,
    qdrant_config_diagnostic,
)
from app.core.qdrant import (
    build_collection_name,
    delete_vectors_for_document,
    ensure_user_collection,
)
from app.pipeline.chunking_pipeline import ChunkPayload

logger = logging.getLogger(__name__)

# OpenAI embedding model — must match VECTOR_SIZE in qdrant.py (1536 dims)
_EMBEDDING_MODEL = "text-embedding-3-small"


class EmbeddingProviderError(RuntimeError):
    """Raised when an embedding provider fails with a sanitized diagnostic."""

    def __init__(self, diagnostic: ProviderDiagnostic):
        self.diagnostic = diagnostic
        super().__init__(diagnostic.reason_code)


async def upsert_document_embeddings(
    user_id: str,
    document_id: str,
    chunks: List[ChunkPayload],
    *,
    _stub_vectors: Optional[List[List[float]]] = None,
) -> int:
    """Generate embeddings for chunks and upsert into the user's Qdrant collection.

    Args:
        user_id: Owner user ID — used to derive collection name via build_collection_name.
        document_id: Document row ID — stored in payload for deletion cascade.
        chunks: ChunkPayload list from chunk_document_text.
        _stub_vectors: If provided, skip OpenAI call and use these vectors directly.
                       Must be same length as chunks. Used for unit tests.

    Returns:
        Number of vectors upserted.

    T-02-12: collection_name is ALWAYS from build_collection_name(user_id).
    T-02-13: Chunk text is not sent to logs.
    """
    valid_chunks = [chunk for chunk in chunks if chunk.text and chunk.text.strip()]
    if not valid_chunks:
        return 0

    qdrant_diagnostic = qdrant_config_diagnostic()
    if qdrant_diagnostic is not None:
        raise EmbeddingProviderError(qdrant_diagnostic)

    # Derive collection name from canonical function — never inline
    collection_name = build_collection_name(user_id)

    # Generate embeddings
    if _stub_vectors is not None:
        vectors = _stub_vectors
    else:
        vectors = await _generate_embeddings([chunk.text.strip() for chunk in valid_chunks])

    if len(vectors) != len(valid_chunks):
        raise ValueError(
            f"Vector count mismatch: got {len(vectors)} vectors for {len(valid_chunks)} chunks"
        )

    # Build Qdrant points
    from llama_index.core.schema import TextNode
    from llama_index.core.vector_stores.utils import node_to_metadata_dict
    from qdrant_client.models import PointStruct  # type: ignore

    points = []
    for chunk, vector in zip(valid_chunks, vectors):
        text = chunk.text.strip()
        # T-02-12: payload always includes document_id for filter-based deletion
        metadata = {
            "document_id": chunk.document_id,
            "chunk_id": chunk.chunk_id,
            "user_id": chunk.user_id,
            "page_number": chunk.page_number,
            "ocr_confidence": chunk.ocr_confidence,
            "embedding_model": _EMBEDDING_MODEL,
        }
        node = TextNode(
            id_=chunk.chunk_id,
            text=text,
            metadata=metadata,
        )
        payload = node_to_metadata_dict(node, remove_text=False)
        payload.update(metadata)
        # LlamaIndex's Qdrant adapter defaults text_key="text"; keep this
        # explicit so legacy fallback parsing can also rebuild TextNode safely.
        payload["text"] = text
        points.append(
            PointStruct(
                id=chunk.chunk_id,
                vector=vector,
                payload=payload,
            )
        )

    # Upsert to user-scoped collection
    from app.core.qdrant import _qdrant_client  # reuse module-level client

    try:
        await ensure_user_collection(user_id)
        await delete_vectors_for_document(user_id, document_id)
        await _qdrant_client.upsert(
            collection_name=collection_name,
            points=points,
        )
    except EmbeddingProviderError:
        raise
    except Exception as exc:
        diagnostic = ProviderDiagnostic(
            provider="qdrant",
            reason_code="qdrant_upsert_failed",
            detail="Qdrant embedding upsert failed.",
        )
        logger.error(
            "upsert_document_embeddings provider failure",
            extra={
                "document_id": document_id,
                "error_class": type(exc).__name__,
                **diagnostic_extra(diagnostic),
            },
        )
        raise EmbeddingProviderError(diagnostic) from exc

    logger.debug(
        "upsert_document_embeddings complete",
        extra={"document_id": document_id, "chunk_count": len(points)},
    )
    return len(points)


async def _generate_embeddings(texts: List[str]) -> List[List[float]]:
    """Call OpenAI to generate embeddings for a batch of texts.

    T-02-13: texts are passed to OpenAI but not logged locally.
    """
    diagnostic = openai_config_diagnostic()
    if diagnostic is not None:
        raise EmbeddingProviderError(diagnostic)

    try:
        import openai  # type: ignore
    except ImportError as exc:
        raise EmbeddingProviderError(
            ProviderDiagnostic(
                provider="openai",
                reason_code="openai_package_missing",
                detail="openai package is not installed.",
            )
        ) from exc

    from app.core.config import settings

    try:
        client = openai.AsyncOpenAI(api_key=settings.openai_api_key)
        response = await client.embeddings.create(
            input=texts,
            model=_EMBEDDING_MODEL,
        )
        return [item.embedding for item in response.data]
    except Exception as exc:
        diagnostic = ProviderDiagnostic(
            provider="openai",
            reason_code="openai_embedding_failed",
            detail="OpenAI embedding request failed.",
        )
        logger.error(
            "OpenAI embedding provider failure",
            extra={"error_class": type(exc).__name__, **diagnostic_extra(diagnostic)},
        )
        raise EmbeddingProviderError(diagnostic) from exc
