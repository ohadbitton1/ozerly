"""Hybrid BM25 and semantic retriever factory for grounded Q&A."""

import logging

import Stemmer
from sqlalchemy import select
from sqlmodel.ext.asyncio.session import AsyncSession

from llama_index.core import VectorStoreIndex
from llama_index.core.schema import TextNode
from llama_index.retrievers.bm25 import BM25Retriever
from llama_index.core.retrievers import QueryFusionRetriever
from llama_index.core.vector_stores.types import VectorStoreQueryResult
from llama_index.vector_stores.qdrant import QdrantVectorStore

from app.core.qdrant import _qdrant_client, build_collection_name
from app.models.db import Chunk, Document, EntityCard

logger = logging.getLogger(__name__)


class EmptyRetriever:
    """Retriever used when a user's vector collection has not been created yet."""

    async def aretrieve(self, query: str) -> list:
        del query
        return []


class FilteringRetriever:
    """Post-filter retriever results by server-controlled metadata."""

    def __init__(self, retriever, *, document_id: str | None = None):
        self._retriever = retriever
        self._document_id = document_id

    async def aretrieve(self, query: str) -> list:
        nodes = await self._retriever.aretrieve(query)
        if not self._document_id:
            return nodes
        filtered = []
        for source_node in nodes:
            node = getattr(source_node, "node", source_node)
            metadata = getattr(node, "metadata", {}) or {}
            if str(metadata.get("document_id") or "") == self._document_id:
                filtered.append(source_node)
        return filtered


class StructuredFieldAugmentingRetriever:
    """Always include every structured-field node for the scoped (or full) corpus.

    The fusion retriever's `similarity_top_k` can drop legitimate structured
    list values (e.g., one of three policy_number entity nodes) because they
    rank close together. For list/owner-ambiguous queries we need the LLM to
    see every value. This wrapper merges the ranked output with the canonical
    structured-node set so completeness no longer depends on top-k.
    """

    _DEFAULT_STRUCTURED_SCORE = 0.5  # > _SCORE_FLOOR_DEFAULT in evidence_filter

    def __init__(
        self,
        inner,
        *,
        structured_nodes: list,
        scoped_document_id: str | None,
    ):
        self._inner = inner
        self._scoped_document_id = scoped_document_id
        self._eligible_structured = [
            node for node in structured_nodes
            if (
                scoped_document_id is None
                or str((node.metadata or {}).get("document_id") or "") == scoped_document_id
            )
        ]

    async def aretrieve(self, query: str) -> list:
        ranked = await self._inner.aretrieve(query)
        seen: set[str] = set()
        for source_node in ranked:
            inner_node = getattr(source_node, "node", source_node)
            node_id = str(getattr(inner_node, "node_id", "") or "")
            if node_id:
                seen.add(node_id)

        from llama_index.core.schema import NodeWithScore

        merged = list(ranked)
        for node in self._eligible_structured:
            node_id = str(getattr(node, "node_id", "") or "")
            if node_id and node_id in seen:
                continue
            merged.append(
                NodeWithScore(node=node, score=self._DEFAULT_STRUCTURED_SCORE)
            )
            if node_id:
                seen.add(node_id)
        return merged


class SafeRetriever:
    """Retriever wrapper that degrades to no semantic results on provider errors."""

    def __init__(self, retriever, *, source: str):
        self._retriever = retriever
        self._source = source

    async def aretrieve(self, query: str) -> list:
        try:
            nodes = await self._retriever.aretrieve(query)
        except Exception as exc:
            logger.warning(
                "retrieval provider skipped",
                extra={
                    "source": self._source,
                    "error_class": type(exc).__name__,
                    "reason_code": "retrieval_provider_failed",
                },
            )
            return []

        retained = []
        for source_node in nodes:
            inner = getattr(source_node, "node", source_node)
            if not _node_has_text(inner):
                continue
            # Stamp the retrieval source + score onto metadata so downstream
            # services (audit, evidence_filter) can read it uniformly.
            metadata = getattr(inner, "metadata", None)
            if isinstance(metadata, dict):
                metadata.setdefault("retrieval_source", self._source)
                score = getattr(source_node, "score", None)
                if score is not None:
                    metadata.setdefault("combined_score", float(score))
            retained.append(source_node)
        return retained


class SafeQdrantVectorStore(QdrantVectorStore):
    """Qdrant adapter that skips malformed legacy points instead of crashing QA."""

    def parse_to_query_result(self, response: list) -> VectorStoreQueryResult:
        nodes = []
        similarities = []
        ids = []

        for point in response:
            try:
                result = super().parse_to_query_result([point])
            except Exception as exc:
                payload = getattr(point, "payload", {}) or {}
                logger.warning(
                    "qdrant point skipped",
                    extra={
                        "point_id": str(getattr(point, "id", "")),
                        "document_id": str(payload.get("document_id") or ""),
                        "chunk_id": str(payload.get("chunk_id") or ""),
                        "error_class": type(exc).__name__,
                        "reason_code": "qdrant_payload_missing_text",
                    },
                )
                continue

            for node in result.nodes or []:
                if _node_has_text(node):
                    nodes.append(node)
            similarities.extend(result.similarities or [])
            ids.extend(result.ids or [])

        if len(similarities) > len(nodes):
            similarities = similarities[: len(nodes)]
        if len(ids) > len(nodes):
            ids = ids[: len(nodes)]

        return VectorStoreQueryResult(
            nodes=nodes,
            similarities=similarities,
            ids=ids,
        )


def _node_has_text(node) -> bool:
    text = getattr(node, "text", None)
    if text is None and hasattr(node, "get_content"):
        try:
            text = node.get_content()
        except Exception:
            text = None
    return isinstance(text, str) and bool(text.strip())


async def build_hybrid_retriever(
    user_id: str,
    db: AsyncSession,
    scoped_document_id: str | None = None,
):
    """Build a user-isolated BM25 plus Qdrant semantic retriever.

    The BM25 corpus is loaded from PostgreSQL with an explicit user filter.
    The semantic retriever reads from the user's canonical Qdrant collection.
    """
    stmt = select(Chunk).where(Chunk.user_id == user_id)
    if scoped_document_id:
        stmt = stmt.where(Chunk.document_id == scoped_document_id)

    result = await db.execute(stmt)
    chunks = result.scalars().all()

    entity_stmt = select(EntityCard).where(EntityCard.user_id == user_id)
    if scoped_document_id:
        entity_stmt = entity_stmt.where(EntityCard.document_id == scoped_document_id)
    entity_result = await db.execute(entity_stmt)
    entity_cards = entity_result.scalars().all()

    document_ids = {chunk.document_id for chunk in chunks}
    document_ids.update(card.document_id for card in entity_cards)
    doc_map: dict[str, str] = {}
    category_map: dict[str, str] = {}
    if document_ids:
        doc_stmt = select(Document).where(Document.id.in_(document_ids))
        doc_result = await db.execute(doc_stmt)
        documents = doc_result.scalars().all()
        doc_map = {
            str(document.id): document.display_name
            for document in documents
        }
        category_map = {
            str(document.id): document.document_category or "default"
            for document in documents
        }

    chunk_nodes = [
        TextNode(
            text=chunk.text or "",
            node_id=str(chunk.id),
            metadata={
                "document_id": str(chunk.document_id),
                "page_number": chunk.page_number or 1,
                "ocr_confidence": chunk.ocr_confidence or 0.0,
                "document_name": doc_map.get(
                    str(chunk.document_id), "Unknown Document"
                ),
                "document_category": category_map.get(str(chunk.document_id), "default"),
                "source_type": "chunk",
            },
        )
        for chunk in chunks
        if chunk.text
    ]
    structured_nodes = _entity_cards_to_nodes(
        entity_cards, doc_map, category_map, chunks=chunks,
    )
    nodes = chunk_nodes + structured_nodes

    collection_name = build_collection_name(user_id)
    collection_exists = await _qdrant_client.collection_exists(collection_name=collection_name)

    semantic_retriever = None
    if collection_exists:
        vector_store = SafeQdrantVectorStore(
            aclient=_qdrant_client,
            collection_name=collection_name,
        )
        index = VectorStoreIndex.from_vector_store(vector_store)
        semantic_retriever = FilteringRetriever(
            SafeRetriever(
                index.as_retriever(similarity_top_k=10),
                source="qdrant",
            ),
            document_id=scoped_document_id,
        )

    if not nodes:
        # No chunks ingested yet; BM25Retriever raises ValueError on an empty corpus.
        return semantic_retriever or EmptyRetriever()

    stemmer = Stemmer.Stemmer("english")
    bm25_retriever = BM25Retriever.from_defaults(
        nodes=nodes,
        similarity_top_k=10,
        stemmer=stemmer,
        language="english",
    )

    retrievers = [SafeRetriever(bm25_retriever, source="postgres_bm25")]
    if semantic_retriever is not None:
        retrievers.insert(0, semantic_retriever)

    if len(retrievers) == 1:
        return retrievers[0]

    fusion = QueryFusionRetriever(
        retrievers,
        similarity_top_k=5,
        num_queries=1,
        mode="reciprocal_rerank",
        use_async=True,
    )
    return StructuredFieldAugmentingRetriever(
        fusion,
        structured_nodes=structured_nodes,
        scoped_document_id=scoped_document_id,
    )


def _entity_cards_to_nodes(
    entity_cards: list[EntityCard],
    doc_map: dict[str, str],
    category_map: dict[str, str],
    *,
    chunks: list | None = None,
) -> list[TextNode]:
    """Convert EntityCards into structured_field TextNodes.

    Each entity value is stamped with the page_number of the chunk it appears
    in (lowest-numbered match wins). Falls back to page 1 only when no chunk
    contains the value verbatim — e.g., normalized policy numbers or values
    that came from OCR with stripped punctuation. This makes citation pages
    track the source of the value, not the document.
    """
    nodes: list[TextNode] = []
    page_lookup_by_doc = _build_page_lookup(chunks or [])
    for card in entity_cards:
        fields_json = card.fields_json if isinstance(card.fields_json, dict) else {}
        entities = fields_json.get("entities") if isinstance(fields_json, dict) else {}
        confidence_rows = fields_json.get("confidence") if isinstance(fields_json, dict) else []
        if not isinstance(entities, dict):
            continue

        confidence_by_field = {
            str(row.get("field_name")): float(row.get("confidence") or 1.0)
            for row in confidence_rows or []
            if isinstance(row, dict) and row.get("field_name")
        }
        document_id = str(card.document_id)
        page_lookup = page_lookup_by_doc.get(document_id) or []
        for field_name, raw_values in entities.items():
            values = raw_values if isinstance(raw_values, list) else [raw_values]
            for index, raw_value in enumerate(values):
                value = str(raw_value or "").strip()
                if not value:
                    continue
                label = str(field_name).replace("_", " ")
                page_number = _locate_page_for_value(value, page_lookup)
                nodes.append(
                    TextNode(
                        text=f"{label}: {value}",
                        node_id=f"entity:{card.id}:{field_name}:{index}",
                        metadata={
                            "document_id": document_id,
                            "page_number": page_number,
                            "ocr_confidence": confidence_by_field.get(str(field_name), 1.0),
                            "document_name": doc_map.get(document_id, "Unknown Document"),
                            "document_category": category_map.get(document_id, "default"),
                            "source_type": "structured_field",
                            "field_name": str(field_name),
                        },
                    )
                )
    return nodes


def _build_page_lookup(chunks: list) -> dict[str, list[tuple[int, str]]]:
    """Group chunks by document_id → ascending list of (page_number, normalized_text).

    Lower page numbers come first so the first substring match wins the
    earliest page where the value appears.
    """
    by_doc: dict[str, list[tuple[int, str]]] = {}
    for chunk in chunks:
        document_id = str(getattr(chunk, "document_id", "") or "")
        text = getattr(chunk, "text", "") or ""
        if not document_id or not text:
            continue
        page_number = int(getattr(chunk, "page_number", 1) or 1)
        by_doc.setdefault(document_id, []).append(
            (page_number, _normalize_for_match(text))
        )
    for document_id, pages in by_doc.items():
        pages.sort(key=lambda item: item[0])
    return by_doc


def _locate_page_for_value(value: str, page_lookup: list[tuple[int, str]]) -> int:
    """Find the lowest-numbered page whose chunk text contains the value.

    Compares a normalized form (lowercase, whitespace-collapsed, currency
    punctuation stripped) so OCR variants like "CHF 2500.-" still match an
    entity value of "CHF 2500". Returns 1 when no match exists — preserves
    legacy behavior for non-positional fields (e.g., generic provider).
    """
    if not value or not page_lookup:
        return 1
    needle = _normalize_for_match(value)
    if not needle:
        return 1
    digit_only_needle = _digits_only(value)
    for page_number, haystack in page_lookup:
        if needle in haystack:
            return page_number
        if digit_only_needle and len(digit_only_needle) >= 3:
            if digit_only_needle in _digits_only(haystack):
                return page_number
    return 1


def _normalize_for_match(text: str) -> str:
    """Lowercase, collapse whitespace, strip currency punctuation for matching."""
    import re as _re
    lowered = (text or "").lower()
    stripped = lowered.replace("'", "").replace("’", "").replace("`", "")
    stripped = stripped.replace(".-", "").replace(",-", "")
    return _re.sub(r"\s+", " ", stripped).strip()


def _digits_only(text: str) -> str:
    return "".join(ch for ch in (text or "") if ch.isdigit())
