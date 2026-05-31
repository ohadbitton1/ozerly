"""Unit tests for retrieval_service.py - hybrid BM25 + semantic retrieval.

Requirements: QA-02, NFR-16
Threat: Cross-user BM25 retrieval (T-03-01) - BM25 nodes MUST be filtered by user_id.
"""

from unittest.mock import AsyncMock, MagicMock, patch
from types import SimpleNamespace

import pytest

from app.core.qdrant import _qdrant_client
from app.services.retrieval_service import (
    EmptyRetriever,
    FilteringRetriever,
    SafeQdrantVectorStore,
    SafeRetriever,
    build_hybrid_retriever,
)


def _query_result(rows):
    result = MagicMock()
    result.scalars.return_value.all.return_value = rows
    return result


def _chunk(
    *,
    chunk_id="chunk-1",
    user_id="user-A",
    document_id="doc-1",
    text="Lease term is 12 months.",
    page_number=1,
    ocr_confidence=0.9,
):
    chunk = MagicMock()
    chunk.id = chunk_id
    chunk.user_id = user_id
    chunk.document_id = document_id
    chunk.text = text
    chunk.page_number = page_number
    chunk.ocr_confidence = ocr_confidence
    return chunk


def _document(*, document_id="doc-1", display_name="Lease Agreement"):
    document = MagicMock()
    document.id = document_id
    document.display_name = display_name
    document.document_category = "contracts"
    return document


def _entity_card(*, document_id="doc-1", fields_json=None):
    entity = MagicMock()
    entity.id = "entity-1"
    entity.document_id = document_id
    entity.fields_json = fields_json or {
        "entities": {"policy_numbers": ["Charles Muster - 100 452 956"]},
        "confidence": [{"field_name": "policy_numbers", "confidence": 1.0}],
    }
    return entity


async def test_build_hybrid_retriever_returns_fusion_retriever():
    """QA-02: build_hybrid_retriever returns a fusion-backed retriever.

    Phase 3 UAT follow-up: the fusion retriever is now wrapped by
    StructuredFieldAugmentingRetriever so structured-field nodes always reach
    the LLM regardless of top-k. Test asserts the wrapper holds the fusion
    retriever and the fusion params are unchanged.
    """
    from app.services.retrieval_service import StructuredFieldAugmentingRetriever

    mock_db = MagicMock()
    mock_db.execute = AsyncMock(
        side_effect=[
            _query_result([_chunk()]),
            _query_result([]),
            _query_result([_document()]),
        ]
    )
    expected_fusion = MagicMock(name="fusion_retriever")

    with (
        patch.object(_qdrant_client, "collection_exists", new_callable=AsyncMock, return_value=True),
        patch("app.services.retrieval_service.SafeQdrantVectorStore"),
        patch("app.services.retrieval_service.VectorStoreIndex") as mock_index,
        patch("app.services.retrieval_service.BM25Retriever") as mock_bm25,
        patch("app.services.retrieval_service.QueryFusionRetriever", return_value=expected_fusion) as mock_fusion,
    ):
        mock_index.from_vector_store.return_value.as_retriever.return_value = MagicMock(
            name="semantic_retriever"
        )
        mock_bm25.from_defaults.return_value = MagicMock(name="bm25_retriever")

        retriever = await build_hybrid_retriever("user-A", mock_db)

    assert isinstance(retriever, StructuredFieldAugmentingRetriever)
    assert retriever._inner is expected_fusion
    mock_fusion.assert_called_once()
    _, kwargs = mock_fusion.call_args
    assert kwargs["mode"] == "reciprocal_rerank"
    assert kwargs["num_queries"] == 1
    assert kwargs["use_async"] is True


async def test_bm25_nodes_filtered_by_user_id():
    """NFR-16, T-03-01: BM25 corpus only contains chunks belonging to user_id.
    Asserts SQL query uses Chunk.user_id == user_id filter.
    """
    mock_db = MagicMock()
    mock_db.execute = AsyncMock(
        side_effect=[
            _query_result([_chunk(user_id="user-A")]),
            _query_result([]),
            _query_result([]),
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
        await build_hybrid_retriever("user-A", mock_db)

    first_stmt = mock_db.execute.call_args_list[0].args[0]
    compiled = first_stmt.compile()
    assert "user_id" in str(compiled)
    assert "user-A" in compiled.params.values()


async def test_scoped_document_filters_bm25_nodes():
    """QA-01, D-03: scoped_document_id restricts BM25 corpus to one document."""
    mock_db = MagicMock()
    mock_db.execute = AsyncMock(
        side_effect=[
            _query_result([_chunk(document_id="doc-1")]),
            _query_result([]),
            _query_result([]),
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
        await build_hybrid_retriever("user-A", mock_db, scoped_document_id="doc-1")

    first_stmt = mock_db.execute.call_args_list[0].args[0]
    compiled = first_stmt.compile()
    assert "document_id" in str(compiled)
    assert "doc-1" in compiled.params.values()


async def test_qdrant_uses_async_client():
    """T-03-03 pitfall: QdrantVectorStore must receive AsyncQdrantClient, not sync."""
    mock_db = MagicMock()
    mock_db.execute = AsyncMock(
        side_effect=[
            _query_result([]),
            _query_result([]),
            _query_result([]),
        ]
    )

    with (
        patch.object(_qdrant_client, "collection_exists", new_callable=AsyncMock, return_value=True),
        patch("app.services.retrieval_service.SafeQdrantVectorStore") as mock_vector_store,
        patch("app.services.retrieval_service.VectorStoreIndex") as mock_index,
        patch("app.services.retrieval_service.BM25Retriever") as mock_bm25,
        patch("app.services.retrieval_service.QueryFusionRetriever", return_value=MagicMock()),
    ):
        mock_index.from_vector_store.return_value.as_retriever.return_value = MagicMock()
        mock_bm25.from_defaults.return_value = MagicMock()
        await build_hybrid_retriever("user-A", mock_db)

    _, kwargs = mock_vector_store.call_args
    assert kwargs["aclient"] is _qdrant_client


async def test_document_name_joined_from_db_not_qdrant_payload():
    """Pitfall 5: document_name resolved via Document table join, not Qdrant payload."""
    chunk = _chunk(document_id="doc-1")
    del chunk.document_name
    mock_db = MagicMock()
    mock_db.execute = AsyncMock(
        side_effect=[
            _query_result([chunk]),
            _query_result([]),
            _query_result([_document(document_id="doc-1", display_name="Lease Agreement")]),
        ]
    )
    captured_nodes = []

    def fake_text_node(*, text, node_id, metadata):
        node = MagicMock()
        node.text = text
        node.node_id = node_id
        node.metadata = metadata
        captured_nodes.append(node)
        return node

    with (
        patch.object(_qdrant_client, "collection_exists", new_callable=AsyncMock, return_value=True),
        patch("app.services.retrieval_service.TextNode", side_effect=fake_text_node),
        patch("app.services.retrieval_service.SafeQdrantVectorStore"),
        patch("app.services.retrieval_service.VectorStoreIndex") as mock_index,
        patch("app.services.retrieval_service.BM25Retriever") as mock_bm25,
        patch("app.services.retrieval_service.QueryFusionRetriever", return_value=MagicMock()),
    ):
        mock_index.from_vector_store.return_value.as_retriever.return_value = MagicMock()
        mock_bm25.from_defaults.return_value = MagicMock()
        await build_hybrid_retriever("user-A", mock_db)

    assert captured_nodes[0].metadata["document_name"] == "Lease Agreement"


async def test_empty_chunks_returns_retriever_without_crashing():
    """QA-02: empty BM25 corpus is allowed and still returns a fused retriever."""
    mock_db = MagicMock()
    mock_db.execute = AsyncMock(
        side_effect=[
            _query_result([]),
            _query_result([]),
            _query_result([]),
        ]
    )
    expected_retriever = MagicMock(name="fusion_retriever")

    with (
        patch.object(_qdrant_client, "collection_exists", new_callable=AsyncMock, return_value=True),
        patch("app.services.retrieval_service.SafeQdrantVectorStore"),
        patch("app.services.retrieval_service.VectorStoreIndex") as mock_index,
        patch("app.services.retrieval_service.BM25Retriever") as mock_bm25,
        patch("app.services.retrieval_service.QueryFusionRetriever", return_value=expected_retriever),
    ):
        mock_index.from_vector_store.return_value.as_retriever.return_value = expected_retriever
        mock_bm25.from_defaults.return_value = MagicMock()
        retriever = await build_hybrid_retriever("user-A", mock_db)

    assert isinstance(retriever, FilteringRetriever)
    mock_bm25.from_defaults.assert_not_called()


async def test_missing_qdrant_collection_returns_empty_retriever():
    """QA: empty vault without a Qdrant collection should not crash LlamaIndex."""
    mock_db = MagicMock()
    mock_db.execute = AsyncMock(return_value=_query_result([]))

    with (
        patch.object(_qdrant_client, "collection_exists", new_callable=AsyncMock, return_value=False) as collection_exists,
        patch("app.services.retrieval_service.SafeQdrantVectorStore") as mock_vector_store,
        patch("app.services.retrieval_service.VectorStoreIndex") as mock_index,
    ):
        retriever = await build_hybrid_retriever("user-A", mock_db)

    assert isinstance(retriever, EmptyRetriever)
    assert await retriever.aretrieve("anything") == []
    collection_exists.assert_awaited_once()
    mock_vector_store.assert_not_called()
    mock_index.from_vector_store.assert_not_called()


async def test_missing_qdrant_collection_uses_bm25_when_chunks_exist():
    """A local/Postgres corpus should still answer when Qdrant has no collection."""
    mock_db = MagicMock()
    mock_db.execute = AsyncMock(
        side_effect=[
            _query_result([_chunk(text="Policy number 100 452 956.")]),
            _query_result([]),
            _query_result([_document(document_id="doc-1", display_name="Insurance Policy")]),
        ]
    )
    expected_retriever = MagicMock(name="bm25_retriever")

    with (
        patch.object(_qdrant_client, "collection_exists", new_callable=AsyncMock, return_value=False),
        patch("app.services.retrieval_service.SafeQdrantVectorStore") as mock_vector_store,
        patch("app.services.retrieval_service.VectorStoreIndex") as mock_index,
        patch("app.services.retrieval_service.BM25Retriever") as mock_bm25,
    ):
        mock_bm25.from_defaults.return_value = expected_retriever
        retriever = await build_hybrid_retriever("user-A", mock_db, scoped_document_id="doc-1")

    assert isinstance(retriever, SafeRetriever)
    mock_bm25.from_defaults.assert_called_once()
    mock_vector_store.assert_not_called()
    mock_index.from_vector_store.assert_not_called()


async def test_structured_fields_are_added_to_bm25_nodes():
    mock_db = MagicMock()
    mock_db.execute = AsyncMock(
        side_effect=[
            _query_result([]),
            _query_result([_entity_card()]),
            _query_result([_document(document_id="doc-1", display_name="Insurance Policy")]),
        ]
    )
    captured_nodes = []

    def fake_text_node(*, text, node_id, metadata):
        node = MagicMock()
        node.text = text
        node.node_id = node_id
        node.metadata = metadata
        captured_nodes.append(node)
        return node

    with (
        patch.object(_qdrant_client, "collection_exists", new_callable=AsyncMock, return_value=False),
        patch("app.services.retrieval_service.TextNode", side_effect=fake_text_node),
        patch("app.services.retrieval_service.BM25Retriever") as mock_bm25,
    ):
        mock_bm25.from_defaults.return_value = MagicMock()
        await build_hybrid_retriever("user-A", mock_db, scoped_document_id="doc-1")

    assert captured_nodes[0].text == "policy numbers: Charles Muster - 100 452 956"
    assert captured_nodes[0].metadata["source_type"] == "structured_field"
    assert captured_nodes[0].metadata["field_name"] == "policy_numbers"


@pytest.mark.asyncio
async def test_safe_retriever_returns_empty_when_provider_crashes():
    provider = MagicMock()
    provider.aretrieve = AsyncMock(side_effect=ValueError("bad vector payload"))

    retriever = SafeRetriever(provider, source="qdrant")

    assert await retriever.aretrieve("lease") == []


# ---------------------------------------------------------------------------
# Page-aware structured-field nodes (Phase 3 UAT follow-up).
# The single load-bearing change for the "annual deductible cites page 1
# instead of page 2" regression. _entity_cards_to_nodes now consults the
# chunk list to discover where each value actually lives.
# ---------------------------------------------------------------------------


def _page_card(document_id: str, entities: dict, card_id: str = "card-page-1") -> SimpleNamespace:
    return SimpleNamespace(
        id=card_id,
        document_id=document_id,
        fields_json={"entities": entities, "confidence": []},
    )


def _page_chunk(document_id: str, page_number: int, text: str) -> SimpleNamespace:
    return SimpleNamespace(
        document_id=document_id,
        page_number=page_number,
        text=text,
    )


def test_entity_node_inherits_page_from_chunk_that_contains_value():
    """Structured field for a deductible on page 2 must cite page 2."""
    from app.services.retrieval_service import _entity_cards_to_nodes

    doc_id = "doc-page-1"
    chunks = [
        _page_chunk(doc_id, 1, "Helsana Versicherungen AG\nTotal monthly premium 863.55"),
        _page_chunk(doc_id, 2, "Annual deductible CHF 2500\nCo-payment 10%"),
        _page_chunk(doc_id, 4, "Your total discount VVG is CHF 7.50"),
    ]
    card = _page_card(doc_id, {
        "deductible": ["CHF 2500"],
        "vvg_discount": ["CHF 7.50"],
        "total_monthly_premium": ["CHF 863.55"],
    })
    nodes = _entity_cards_to_nodes(
        [card], {doc_id: "policy.pdf"}, {doc_id: "insurance"}, chunks=chunks,
    )
    by_field = {n.metadata["field_name"]: n for n in nodes}
    assert by_field["deductible"].metadata["page_number"] == 2
    assert by_field["vvg_discount"].metadata["page_number"] == 4
    # 863.55 lives on page 1 — entity value "CHF 863.55" matches via the
    # digit-only fallback when the chunk doesn't carry the CHF token.
    assert by_field["total_monthly_premium"].metadata["page_number"] == 1


def test_entity_node_falls_back_to_page_1_when_value_not_in_chunks():
    """Values absent from every chunk (normalized policy numbers, generic
    provider strings) default to page 1, preserving legacy behavior.
    """
    from app.services.retrieval_service import _entity_cards_to_nodes

    doc_id = "doc-page-2"
    chunks = [_page_chunk(doc_id, 1, "Insurance policy summary")]
    card = _page_card(doc_id, {"provider": ["Globex Insurance"]})
    nodes = _entity_cards_to_nodes(
        [card], {doc_id: "globex.pdf"}, {doc_id: "insurance"}, chunks=chunks,
    )
    assert len(nodes) == 1
    assert nodes[0].metadata["page_number"] == 1


def test_entity_node_lowest_page_wins_when_value_appears_multiple_times():
    """When a value appears on multiple pages, the earliest page wins."""
    from app.services.retrieval_service import _entity_cards_to_nodes

    doc_id = "doc-page-3"
    chunks = [
        _page_chunk(doc_id, 3, "Reminder — total monthly premium 863.55"),
        _page_chunk(doc_id, 1, "Premium summary: total monthly premium 863.55"),
    ]
    card = _page_card(doc_id, {"total_monthly_premium": ["CHF 863.55"]})
    nodes = _entity_cards_to_nodes(
        [card], {doc_id: "policy.pdf"}, {doc_id: "insurance"}, chunks=chunks,
    )
    assert nodes[0].metadata["page_number"] == 1


def test_entity_node_handles_ocr_punctuation_variants():
    """OCR may render "CHF 2500.-" while the entity stores "CHF 2500" —
    the normalize-then-substring match must bridge both.
    """
    from app.services.retrieval_service import _entity_cards_to_nodes

    doc_id = "doc-page-4"
    chunks = [
        _page_chunk(doc_id, 1, "Premium block"),
        _page_chunk(doc_id, 2, "Annual deductible CHF 2500.- per calendar year"),
    ]
    card = _page_card(doc_id, {"deductible": ["CHF 2500"]})
    nodes = _entity_cards_to_nodes(
        [card], {doc_id: "policy.pdf"}, {doc_id: "insurance"}, chunks=chunks,
    )
    assert len(nodes) == 1
    assert nodes[0].metadata["page_number"] == 2


def test_entity_node_chunks_kwarg_is_optional():
    """Backwards compat: callers that don't pass chunks get page 1."""
    from app.services.retrieval_service import _entity_cards_to_nodes

    doc_id = "doc-page-5"
    card = _page_card(doc_id, {"deductible": ["CHF 2500"]})
    nodes = _entity_cards_to_nodes(
        [card], {doc_id: "policy.pdf"}, {doc_id: "insurance"},
    )
    assert len(nodes) == 1
    assert nodes[0].metadata["page_number"] == 1


def test_safe_qdrant_vector_store_skips_point_with_missing_text():
    store = SafeQdrantVectorStore(
        collection_name="test_collection",
        aclient=MagicMock(),
    )

    bad_point = SimpleNamespace(
        id="point-1",
        payload={"document_id": "doc-1", "chunk_id": "chunk-1", "text": None},
        vector=[0.1] * 1536,
        score=0.9,
    )

    result = store.parse_to_query_result([bad_point])

    assert result.nodes == []
    assert result.ids == []
