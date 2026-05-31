from unittest.mock import AsyncMock, patch

import pytest

from app.pipeline.chunking_pipeline import ChunkPayload


def _chunk(chunk_id: str = "550e8400-e29b-41d4-a716-446655440000") -> ChunkPayload:
    return ChunkPayload(
        document_id="doc-001",
        user_id="user-001",
        chunk_id=chunk_id,
        text="Lease term is 12 months.",
        page_number=1,
        ocr_confidence=0.9,
    )


@pytest.mark.asyncio
async def test_upsert_embeddings_ensures_collection_and_uses_chunk_id():
    from app.core import qdrant
    from app.pipeline.embedding_pipeline import upsert_document_embeddings

    captured = {}

    async def fake_upsert(*, collection_name, points):
        captured["collection_name"] = collection_name
        captured["points"] = points

    with (
        patch("app.pipeline.embedding_pipeline.ensure_user_collection", new_callable=AsyncMock) as ensure_collection,
        patch("app.pipeline.embedding_pipeline.delete_vectors_for_document", new_callable=AsyncMock, return_value=0) as delete_vectors,
        patch.object(qdrant._qdrant_client, "upsert", side_effect=fake_upsert) as upsert,
    ):
        result = await upsert_document_embeddings(
            user_id="user-001",
            document_id="doc-001",
            chunks=[_chunk()],
            _stub_vectors=[[0.1] * 1536],
        )

    assert result == 1
    ensure_collection.assert_awaited_once_with("user-001")
    delete_vectors.assert_awaited_once_with("user-001", "doc-001")
    assert captured["collection_name"] == "user_user001"
    assert captured["points"][0].id == "550e8400-e29b-41d4-a716-446655440000"
    assert captured["points"][0].payload["document_id"] == "doc-001"
    assert captured["points"][0].payload["chunk_id"] == "550e8400-e29b-41d4-a716-446655440000"
    assert captured["points"][0].payload["text"] == "Lease term is 12 months."
    assert captured["points"][0].payload["_node_content"]
    assert captured["points"][0].payload["_node_type"] == "TextNode"
    assert upsert.called


@pytest.mark.asyncio
async def test_upsert_embeddings_skips_blank_chunk_text():
    from app.core import qdrant
    from app.pipeline.embedding_pipeline import upsert_document_embeddings

    blank = _chunk()
    blank.text = "   "

    with (
        patch("app.pipeline.embedding_pipeline.ensure_user_collection", new_callable=AsyncMock) as ensure_collection,
        patch("app.pipeline.embedding_pipeline.delete_vectors_for_document", new_callable=AsyncMock) as delete_vectors,
        patch.object(qdrant._qdrant_client, "upsert", new_callable=AsyncMock) as upsert,
    ):
        result = await upsert_document_embeddings(
            user_id="user-001",
            document_id="doc-001",
            chunks=[blank],
            _stub_vectors=[],
        )

    assert result == 0
    ensure_collection.assert_not_awaited()
    delete_vectors.assert_not_awaited()
    upsert.assert_not_awaited()


@pytest.mark.asyncio
async def test_generate_embeddings_requires_openai_api_key(monkeypatch):
    from app.core.config import settings
    from app.pipeline.embedding_pipeline import EmbeddingProviderError, _generate_embeddings

    monkeypatch.setattr(settings, "openai_api_key", "")

    with pytest.raises(EmbeddingProviderError) as exc_info:
        await _generate_embeddings(["text is not logged"])

    assert exc_info.value.diagnostic.reason_code == "openai_api_key_missing"


@pytest.mark.asyncio
async def test_create_user_collection_skips_existing_collection():
    from app.core import qdrant

    with (
        patch.object(qdrant._qdrant_client, "collection_exists", new_callable=AsyncMock, return_value=True),
        patch.object(qdrant._qdrant_client, "create_collection", new_callable=AsyncMock) as create_collection,
        patch.object(qdrant._qdrant_client, "create_payload_index", new_callable=AsyncMock) as create_index,
    ):
        await qdrant.create_user_collection("user-001")

    create_collection.assert_not_called()
    create_index.assert_not_called()
