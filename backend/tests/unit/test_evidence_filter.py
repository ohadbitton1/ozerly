"""Unit tests for evidence_filter.filter_nodes (Phase 3 follow-up)."""

from types import SimpleNamespace

from app.services.evidence_filter import filter_nodes
from app.services.query_understanding import QueryAnalysis


def _node(*, node_id, text, score=0.5, source_type="chunk", **metadata):
    return SimpleNamespace(
        score=score,
        node=SimpleNamespace(
            node_id=node_id,
            text=text,
            metadata={
                "source_type": source_type,
                "document_id": "doc-1",
                "page_number": 1,
                "ocr_confidence": 0.9,
                **metadata,
            },
        ),
    )


def _analysis(intent="fact_lookup", wants_all_matching=False, owner_ambiguous=False, high_stakes="none"):
    return QueryAnalysis(
        intent=intent,
        high_stakes=high_stakes,
        wants_all_matching=wants_all_matching,
        owner_ambiguous=owner_ambiguous,
    )


def test_drops_node_with_no_lexical_overlap():
    nodes = [_node(node_id="a", text="The cat sat on the mat", score=0.7)]
    kept = filter_nodes(
        query="What is my insurance number?",
        raw_nodes=nodes,
        analysis=_analysis(),
        scoped=False,
    )
    assert kept == []


def test_keeps_node_with_strong_lexical_overlap():
    nodes = [_node(node_id="a", text="Your insurance number is 100 452 956", score=0.7)]
    kept = filter_nodes(
        query="What is my insurance number?",
        raw_nodes=nodes,
        analysis=_analysis(),
        scoped=False,
    )
    assert len(kept) == 1


def test_structured_field_always_passes():
    nodes = [_node(
        node_id="entity-1",
        text="policy numbers: Charles - 100 452 956",
        score=1.0,
        source_type="structured_field",
        field_name="policy_numbers",
    )]
    kept = filter_nodes(
        query="totally unrelated query about apples",
        raw_nodes=nodes,
        analysis=_analysis(),
        scoped=False,
    )
    assert len(kept) == 1


def test_low_combined_score_drops_unscoped():
    nodes = [
        _node(node_id="low", text="insurance number is 100 452 956", score=0.01),
        _node(node_id="ok", text="insurance number is 100 452 957", score=0.5),
    ]
    kept = filter_nodes(
        query="What is the insurance number?",
        raw_nodes=nodes,
        analysis=_analysis(),
        scoped=False,
    )
    assert {getattr(n.node, "node_id") for n in kept} == {"ok"}


def test_scoped_retrieval_keeps_low_score_nodes():
    nodes = [_node(node_id="low", text="insurance number is 100 452 956", score=0.01)]
    kept = filter_nodes(
        query="What is the insurance number?",
        raw_nodes=nodes,
        analysis=_analysis(),
        scoped=True,
    )
    assert len(kept) == 1


def test_list_lookup_expands_multi_value_structured_field():
    nodes = [_node(
        node_id="entity-policies",
        text=(
            "policy numbers: Charles Muster - 100 452 956; "
            "Isabella Muster - 100 452 957; "
            "Melanie Muster - 100 452 958"
        ),
        source_type="structured_field",
        field_name="policy_numbers",
    )]
    kept = filter_nodes(
        query="What are all the policy numbers?",
        raw_nodes=nodes,
        analysis=_analysis(intent="list_lookup", wants_all_matching=True),
        scoped=True,
    )
    assert len(kept) == 3
    texts = [n.node.text for n in kept]
    assert any("Charles" in t for t in texts)
    assert any("Isabella" in t for t in texts)
    assert any("Melanie" in t for t in texts)


def test_empty_input_returns_empty():
    assert filter_nodes(
        query="anything",
        raw_nodes=[],
        analysis=_analysis(),
        scoped=False,
    ) == []
