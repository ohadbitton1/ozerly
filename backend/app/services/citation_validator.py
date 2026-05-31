"""Citation validation gate for Phase 3 Grounded Q&A.

After grounded_generator returns a structured answer, we validate that every
citation we surface to the user maps to a retrieved evidence node AND that
the chunk text genuinely supports the answer text.

Citations are NEVER built from LLM answer text (T-03-20). They are built from
server-controlled retrieval metadata, gated by the LLM's claimed
supporting_chunk_ids.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass

logger = logging.getLogger(__name__)

_STOPWORDS = frozenset({
    "the", "a", "an", "is", "are", "was", "were", "be", "of", "in",
    "on", "at", "to", "for", "with", "and", "or", "it", "this", "that",
})
_MIN_TOKEN_RECALL = 0.20


@dataclass(frozen=True)
class ValidatedCitation:
    document_id: str
    document_name: str
    page_number: int
    chunk_id: str


def validate(
    *,
    supporting_chunk_ids: list[str],
    evidence_nodes: list,
    answer_text: str,
) -> list[ValidatedCitation]:
    """Return citations that are both claimed by the LLM AND textually support the answer."""
    if not supporting_chunk_ids or not evidence_nodes:
        return []
    if not (answer_text or "").strip():
        return []

    answer_tokens = _tokenize(answer_text)
    if not answer_tokens:
        return []

    by_id: dict[str, object] = {}
    for source_node in evidence_nodes:
        node = getattr(source_node, "node", None) or source_node
        node_id = str(getattr(node, "node_id", "") or "")
        if node_id:
            by_id[node_id] = source_node
            # Also map the parent ID for exploded list-lookup children
            if "#" in node_id:
                parent_id = node_id.split("#", 1)[0]
                by_id.setdefault(parent_id, source_node)

    seen_chunk_ids: set[str] = set()
    seen_pages: set[tuple[str, int]] = set()
    validated: list[ValidatedCitation] = []
    for chunk_id in supporting_chunk_ids:
        source_node = by_id.get(str(chunk_id))
        if source_node is None:
            continue
        node = getattr(source_node, "node", None) or source_node
        metadata = getattr(node, "metadata", {}) or {}
        text = _node_text(node)
        if not text:
            continue

        source_type = str(metadata.get("source_type") or "")
        if source_type != "structured_field":
            recall = _token_recall(answer_tokens, _tokenize(text))
            if recall < _MIN_TOKEN_RECALL:
                logger.debug(
                    "citation_validator dropped chunk %s (recall %.2f < %.2f)",
                    chunk_id, recall, _MIN_TOKEN_RECALL,
                )
                continue

        node_id = str(getattr(node, "node_id", "") or "")
        if node_id and node_id in seen_chunk_ids:
            continue
        document_id = str(metadata.get("document_id") or "")
        document_name = str(metadata.get("document_name") or "").strip() or "Unknown Document"
        page_number = int(metadata.get("page_number") or 1)

        # Chunk citations dedupe at the page level (a long chunk yields one
        # chip). Structured-field citations are inherently per-value so each
        # must survive — coverage scoring counts them.
        if source_type != "structured_field":
            page_key = (document_id, page_number)
            if page_key in seen_pages:
                continue
            seen_pages.add(page_key)

        if node_id:
            seen_chunk_ids.add(node_id)
        validated.append(
            ValidatedCitation(
                document_id=document_id,
                document_name=document_name,
                page_number=page_number,
                chunk_id=node_id,
            )
        )
    return validated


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


def _token_recall(answer_tokens: set[str], chunk_tokens: set[str]) -> float:
    if not answer_tokens or not chunk_tokens:
        return 0.0
    overlap = answer_tokens & chunk_tokens
    return len(overlap) / len(answer_tokens)
