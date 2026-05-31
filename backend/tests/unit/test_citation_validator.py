"""Unit tests for citation_validator.validate (Phase 3 follow-up)."""

from types import SimpleNamespace

from app.services.citation_validator import validate


def _node(*, node_id, text, source_type="chunk", **metadata):
    return SimpleNamespace(
        score=1.0,
        node=SimpleNamespace(
            node_id=node_id,
            text=text,
            metadata={
                "source_type": source_type,
                "document_id": "doc-1",
                "document_name": "Doc",
                "page_number": 1,
                **metadata,
            },
        ),
    )


def test_returns_empty_when_no_supporting_ids():
    nodes = [_node(node_id="a", text="hello world")]
    assert validate(supporting_chunk_ids=[], evidence_nodes=nodes, answer_text="hello world") == []


def test_returns_empty_when_no_evidence():
    assert validate(supporting_chunk_ids=["a"], evidence_nodes=[], answer_text="hello") == []


def test_returns_empty_when_answer_is_blank():
    nodes = [_node(node_id="a", text="hello world")]
    assert validate(supporting_chunk_ids=["a"], evidence_nodes=nodes, answer_text="   ") == []


def test_passes_chunk_with_high_recall():
    nodes = [_node(node_id="a", text="The total monthly premium is CHF 863.55")]
    citations = validate(
        supporting_chunk_ids=["a"],
        evidence_nodes=nodes,
        answer_text="The total monthly premium is CHF 863.55",
    )
    assert len(citations) == 1
    assert citations[0].chunk_id == "a"


def test_drops_chunk_with_low_recall():
    nodes = [_node(node_id="a", text="Lease begins on January 1, 2024 in Zurich")]
    citations = validate(
        supporting_chunk_ids=["a"],
        evidence_nodes=nodes,
        answer_text="Your insurance number is 100 452 956",
    )
    assert citations == []


def test_structured_field_bypasses_recall_check():
    nodes = [_node(
        node_id="entity-1",
        text="policy numbers: 100 452 956",
        source_type="structured_field",
        field_name="policy_numbers",
    )]
    citations = validate(
        supporting_chunk_ids=["entity-1"],
        evidence_nodes=nodes,
        answer_text="The policy number is 100 452 956",
    )
    assert len(citations) == 1


def test_deduplicates_by_document_and_page():
    nodes = [
        _node(node_id="a", text="insurance number is 100 452 956", page_number=1),
        _node(node_id="b", text="insurance number is 100 452 957", page_number=1),
    ]
    citations = validate(
        supporting_chunk_ids=["a", "b"],
        evidence_nodes=nodes,
        answer_text="insurance number is 100 452 956 and 100 452 957",
    )
    assert len(citations) == 1


def test_unknown_chunk_ids_are_ignored():
    nodes = [_node(node_id="a", text="The total monthly premium is CHF 863.55")]
    citations = validate(
        supporting_chunk_ids=["a", "ghost"],
        evidence_nodes=nodes,
        answer_text="The total monthly premium is CHF 863.55",
    )
    assert len(citations) == 1
    assert citations[0].chunk_id == "a"


def test_exploded_child_id_falls_back_to_parent():
    nodes = [_node(node_id="entity-1#0", text="policy numbers: 100 452 956", source_type="structured_field")]
    citations = validate(
        supporting_chunk_ids=["entity-1"],
        evidence_nodes=nodes,
        answer_text="policy 100 452 956",
    )
    assert len(citations) == 1


def test_three_structured_field_chunks_on_same_page_all_survive():
    """Coverage scoring depends on all structured-field citations surviving.

    The legacy `(document_id, page_number)` dedup collapsed three distinct
    structured chunk_ids on page 1 into a single citation, tanking coverage
    from 1.0 to 0.33 and triggering a low-confidence warning for correct
    answers. Structured-field citations must dedupe by chunk_id only.
    """
    nodes = [
        _node(
            node_id="entity:c1:policy_numbers:0",
            text="policy numbers: Charles Muster - 100 452 956",
            source_type="structured_field",
            field_name="policy_numbers",
        ),
        _node(
            node_id="entity:c1:policy_numbers:1",
            text="policy numbers: Isabella Muster - 100 452 957",
            source_type="structured_field",
            field_name="policy_numbers",
        ),
        _node(
            node_id="entity:c1:policy_numbers:2",
            text="policy numbers: Melanie Muster - 100 452 958",
            source_type="structured_field",
            field_name="policy_numbers",
        ),
    ]
    citations = validate(
        supporting_chunk_ids=[
            "entity:c1:policy_numbers:0",
            "entity:c1:policy_numbers:1",
            "entity:c1:policy_numbers:2",
        ],
        evidence_nodes=nodes,
        answer_text=(
            "Charles Muster: 100 452 956. "
            "Isabella Muster: 100 452 957. "
            "Melanie Muster: 100 452 958."
        ),
    )
    assert len(citations) == 3
    assert {c.chunk_id for c in citations} == {
        "entity:c1:policy_numbers:0",
        "entity:c1:policy_numbers:1",
        "entity:c1:policy_numbers:2",
    }
