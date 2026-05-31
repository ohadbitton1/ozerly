from qdrant_client import AsyncQdrantClient
from qdrant_client.models import (
    Distance,
    VectorParams,
    Filter,
    FieldCondition,
    MatchValue,
    FilterSelector,
    PayloadSchemaType,
)
from app.core.config import settings

_qdrant_client = AsyncQdrantClient(
    url=settings.qdrant_url,
    api_key=settings.qdrant_api_key or None,
)

VECTOR_SIZE = 1536  # OpenAI text-embedding-3-small


def build_collection_name(user_id: str) -> str:
    """
    CANONICAL source of truth for collection names.
    ALL code must call this function — never construct inline.
    """
    return f"user_{user_id.replace('-', '')}"


async def create_user_collection(user_id: str) -> None:
    collection_name = build_collection_name(user_id)
    collection_exists = await _qdrant_client.collection_exists(collection_name=collection_name)
    if collection_exists is True:
        return

    await _qdrant_client.create_collection(
        collection_name=collection_name,
        vectors_config=VectorParams(size=VECTOR_SIZE, distance=Distance.COSINE),
    )
    # Pitfall 4 fix: payload index required for filter-based delete to work
    await _qdrant_client.create_payload_index(
        collection_name=collection_name,
        field_name="document_id",
        field_schema=PayloadSchemaType.KEYWORD,
    )


async def ensure_user_collection(user_id: str) -> None:
    """Ensure the per-user Qdrant collection exists before embedding upsert."""
    await create_user_collection(user_id)


async def count_vectors_for_document(user_id: str, document_id: str) -> int:
    collection_name = build_collection_name(user_id)
    if not await _qdrant_client.collection_exists(collection_name=collection_name):
        return 0

    result = await _qdrant_client.count(
        collection_name=collection_name,
        count_filter=Filter(
            must=[FieldCondition(key="document_id", match=MatchValue(value=document_id))]
        ),
        exact=True,
    )
    return result.count


async def delete_vectors_for_document(user_id: str, document_id: str) -> int:
    count = await count_vectors_for_document(user_id, document_id)
    if count == 0:
        return 0

    collection_name = build_collection_name(user_id)
    await _qdrant_client.delete(
        collection_name=collection_name,
        points_selector=FilterSelector(
            filter=Filter(
                must=[FieldCondition(key="document_id", match=MatchValue(value=document_id))]
            )
        ),
    )
    return count


async def delete_user_collection(user_id: str) -> None:
    collection_name = build_collection_name(user_id)
    if not await _qdrant_client.collection_exists(collection_name=collection_name):
        return

    await _qdrant_client.delete_collection(collection_name=collection_name)
