"""Integration tests for per-user retrieval isolation.

Requirements: NFR-16
Threat: Cross-user BM25 retrieval (T-03-01), cross-user vector retrieval (T-03-02)
"""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.core.qdrant import _qdrant_client, build_collection_name
from app.services.retrieval_service import build_hybrid_retriever


def _query_result(rows):
    result = MagicMock()
    result.scalars.return_value.all.return_value = rows
    return result


def _chunk(*, chunk_id, user_id, document_id, text):
    chunk = MagicMock()
    chunk.id = chunk_id
    chunk.user_id = user_id
    chunk.document_id = document_id
    chunk.text = text
    chunk.page_number = 1
    chunk.ocr_confidence = 0.9
    return chunk


def _document(*, document_id, display_name="Policy"):
    document = MagicMock()
    document.id = document_id
    document.display_name = display_name
    document.document_category = "insurance"
    return document


async def test_user_a_chunks_not_visible_to_user_b_bm25():
    """NFR-16, T-03-01: BM25 retriever for user_B only sees user_B's chunks."""
    user_b_chunk = _chunk(
        chunk_id="chunk-B",
        user_id="user-B",
        document_id="doc-B",
        text="User B policy deductible is 500.",
    )
    mock_db = MagicMock()
    mock_db.execute = AsyncMock(
        side_effect=[
            _query_result([user_b_chunk]),
            _query_result([]),
            _query_result([_document(document_id="doc-B")]),
        ]
    )

    with (
        patch.object(_qdrant_client, "collection_exists", new_callable=AsyncMock, return_value=True),
        patch("app.services.retrieval_service.SafeQdrantVectorStore"),
        patch("app.services.retrieval_service.VectorStoreIndex") as mock_index,
        patch("app.services.retrieval_service.BM25Retriever") as mock_bm25,
        patch("app.services.retrieval_service.QueryFusionRetriever", return_value=MagicMock()),
    ):
        mock_index.from_vector_store.return_value.as_retriever.return_value = MagicMock()
        mock_bm25.from_defaults.return_value = MagicMock()
        await build_hybrid_retriever("user-B", mock_db)

    first_stmt = mock_db.execute.call_args_list[0].args[0]
    compiled = first_stmt.compile()
    assert "user_id" in str(compiled)
    assert "user-B" in compiled.params.values()
    _, kwargs = mock_bm25.from_defaults.call_args
    nodes = kwargs["nodes"]
    assert len(nodes) == 1
    assert nodes[0].text == "User B policy deductible is 500."


async def test_qdrant_collection_scoped_to_user():
    """NFR-16, T-03-02: QdrantVectorStore uses build_collection_name(user_id) - never shared."""
    mock_db_a = MagicMock()
    mock_db_a.execute = AsyncMock(side_effect=[_query_result([]), _query_result([])])
    mock_db_b = MagicMock()
    mock_db_b.execute = AsyncMock(side_effect=[_query_result([]), _query_result([])])
    collection_names = []

    def capture_vector_store(*, aclient, collection_name):
        del aclient
        collection_names.append(collection_name)
        return MagicMock()

    with (
        patch.object(_qdrant_client, "collection_exists", new_callable=AsyncMock, return_value=True),
        patch("app.services.retrieval_service.SafeQdrantVectorStore", side_effect=capture_vector_store),
        patch("app.services.retrieval_service.VectorStoreIndex") as mock_index,
        patch("app.services.retrieval_service.BM25Retriever") as mock_bm25,
        patch("app.services.retrieval_service.QueryFusionRetriever", return_value=MagicMock()),
    ):
        mock_index.from_vector_store.return_value.as_retriever.return_value = MagicMock()
        mock_bm25.from_defaults.return_value = MagicMock()
        await build_hybrid_retriever("user-A", mock_db_a)
        await build_hybrid_retriever("user-B", mock_db_b)

    assert collection_names == [
        build_collection_name("user-A"),
        build_collection_name("user-B"),
    ]
    assert collection_names[0] != collection_names[1]
