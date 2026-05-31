"""Evidence validation gate for Phase 3 Grounded Q&A.

Filters retrieved nodes down to those that can actually support an answer:
- combined-score floor (intent-aware)
- lexical overlap between query and chunk text (jaccard)
- structured fields always pass (they're already keyed by field name)

For list_lookup queries we expand the EntityCard list values into per-value
nodes so the LLM sees every matching item. Without this, list completeness
silently degrades to whatever the top-k cosine returned.

Inputs and outputs are llama_index NodeWithScore-like objects with metadata,
matching the existing retrieval_service contract.
"""

from __future__ import annotations

import logging
import re
from types import SimpleNamespace
from typing import Iterable

from app.services.query_understanding import QueryAnalysis

logger = logging.getLogger(__name__)

# Conservative defaults — tuned alongside test_evidence_filter.
_LEXICAL_FLOOR_DEFAULT = 0.05
_LEXICAL_FLOOR_RELAXED = 0.02  # amount_lookup, date_lookup, owner-ambiguous
_SCORE_FLOOR_DEFAULT = 0.10
_SCORE_FLOOR_SCOPED = 0.0   # scoped retrieval is already restricted to one doc
_STOPWORDS = frozenset({
    "the", "a", "an", "is", "are", "was", "were", "be", "been", "being",
    "of", "in", "on", "at", "to", "for", "with", "by", "from", "as",
    "and", "or", "but", "if", "then", "than", "that", "this", "these",
    "those", "it", "its", "i", "me", "my", "mine", "you", "your", "yours",
    "we", "our", "us", "they", "them", "their", "what", "which", "who",
    "whom", "whose", "when", "where", "why", "how", "do", "does", "did",
    "have", "has", "had", "can", "could", "should", "would", "will",
    "shall", "may", "might", "must", "about", "into", "out", "any",
    "some", "all", "every",
})


def filter_nodes(
    *,
    query: str,
    raw_nodes: list,
    analysis: QueryAnalysis,
    scoped: bool,
) -> list:
    """Drop nodes that cannot support an answer.

    A chunk is kept if it (a) passes the combined-score floor and
    (b) shares enough vocabulary with the query, or is a structured field.

    For list_lookup queries the EntityCard list values that share the
    detected field family are exploded into one node per value so the LLM
    receives the complete list.
    """
    if not raw_nodes:
        return []

    query_tokens = _tokenize(query)
    if not query_tokens:
        return list(raw_nodes)

    score_floor = _SCORE_FLOOR_SCOPED if scoped else _SCORE_FLOOR_DEFAULT
    lexical_floor = (
        _LEXICAL_FLOOR_RELAXED
        if analysis.intent in {"amount_lookup", "date_lookup"} or analysis.owner_ambiguous
        else _LEXICAL_FLOOR_DEFAULT
    )

    kept: list = []
    seen_ids: set[str] = set()
    for source_node in raw_nodes:
        node = getattr(source_node, "node", None) or source_node
        node_id = str(getattr(node, "node_id", "") or "")
        if node_id and node_id in seen_ids:
            continue
        score = float(getattr(source_node, "score", 0.0) or 0.0)
        metadata = getattr(node, "metadata", {}) or {}
        source_type = str(metadata.get("source_type") or "")
        text = _node_text(node)

        if source_type == "structured_field":
            kept.append(source_node)
            seen_ids.add(node_id)
            continue

        if score < score_floor and not scoped:
            continue

        if not text:
            continue

        overlap = _jaccard(query_tokens, _tokenize(text))
        if overlap < lexical_floor:
            continue

        kept.append(source_node)
        seen_ids.add(node_id)

    if analysis.intent == "list_lookup":
        kept = _expand_structured_lists(kept, query_tokens)

    logger.debug(
        "evidence_filter retained %d/%d nodes (intent=%s, scoped=%s)",
        len(kept), len(raw_nodes), analysis.intent, scoped,
    )
    return kept


def _expand_structured_lists(nodes: list, query_tokens: set[str]) -> list:
    """Replace single multi-value structured nodes with one node per value.

    Some retrieval paths return EntityCard rows where text is
    "policy numbers: a; b; c" — for list_lookup we explode them so each
    value is independently citeable. We only explode nodes whose field
    family appears in the query (e.g. "insurance number" -> policy_numbers).
    """
    expanded: list = []
    for source_node in nodes:
        node = getattr(source_node, "node", None) or source_node
        metadata = getattr(node, "metadata", {}) or {}
        source_type = str(metadata.get("source_type") or "")
        if source_type != "structured_field":
            expanded.append(source_node)
            continue
        text = _node_text(node)
        if not text or ":" not in text:
            expanded.append(source_node)
            continue
        label, raw_values = text.split(":", 1)
        values = [v.strip() for v in re.split(r"[;\n]|, ", raw_values) if v.strip()]
        if len(values) <= 1:
            expanded.append(source_node)
            continue
        label_tokens = _tokenize(label)
        if label_tokens and not (label_tokens & query_tokens):
            expanded.append(source_node)
            continue
        for index, value in enumerate(values):
            base_node_id = str(getattr(node, "node_id", "") or f"struct-{index}")
            child = SimpleNamespace(
                node_id=f"{base_node_id}#{index}",
                text=f"{label.strip()}: {value}",
                metadata=dict(metadata),
            )
            expanded.append(
                SimpleNamespace(
                    score=float(getattr(source_node, "score", 1.0) or 1.0),
                    node=child,
                )
            )
    return expanded


def _node_text(node) -> str:
    text = getattr(node, "text", None)
    if text is None and hasattr(node, "get_content"):
        try:
            text = node.get_content()
        except Exception:
            text = None
    return text.strip() if isinstance(text, str) else ""


def _tokenize(text: str) -> set[str]:
    if not text:
        return set()
    words = re.findall(r"[a-zA-Z0-9][a-zA-Z0-9'\-]*", text.lower())
    return {word for word in words if word and word not in _STOPWORDS and len(word) > 1}


def _jaccard(a: set[str], b: Iterable[str]) -> float:
    if not a:
        return 0.0
    b_set = set(b)
    if not b_set:
        return 0.0
    intersection = a & b_set
    if not intersection:
        return 0.0
    union = a | b_set
    return len(intersection) / len(union) if union else 0.0
