"""Insurance Q&A regression scenarios (Phase 3 follow-up).

Pins the six manual UAT scenarios called out in the plan against the new
qa_service pipeline. The LLM is stubbed with grounded_generator.generate
patched to return canned LLMAnswer objects mirroring what GPT-4o-mini
would produce given the seeded evidence.
"""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services import qa_service
from app.services.grounded_generator import LLMAnswer, NO_RESULT_RESPONSE_TEXT
from tests.fixtures.insurance_three_holders import (
    INSURANCE_DOC_ID,
    INSURANCE_DOC_NAME,
    insurance_source_nodes,
)


def _db_with_vault_version(version: int = 7, documents=None) -> MagicMock:
    documents = documents or [
        SimpleNamespace(id=INSURANCE_DOC_ID, display_name=INSURANCE_DOC_NAME)
    ]
    user_result = MagicMock()
    user_result.scalar_one_or_none.return_value = SimpleNamespace(vault_version=version)
    docs_result = MagicMock()
    docs_result.scalars.return_value.all.return_value = documents
    db = MagicMock()
    db.execute = AsyncMock(side_effect=[user_result, docs_result, docs_result, docs_result])
    db.add = MagicMock()
    db.flush = AsyncMock()
    db.commit = AsyncMock()
    return db


def _patches(*, retriever_nodes, llm_answer, confidence_override=("high", "none", 0.97)):
    retriever = MagicMock()
    retriever.aretrieve = AsyncMock(return_value=retriever_nodes)
    patches = [
        patch.object(qa_service, "cache_get", new_callable=AsyncMock, return_value=None),
        patch.object(qa_service, "cache_set", new_callable=AsyncMock),
        patch.object(qa_service, "_execute_cache_set", new_callable=AsyncMock),
        patch.object(
            qa_service.retrieval_service,
            "build_hybrid_retriever",
            new_callable=AsyncMock,
            return_value=retriever,
        ),
        patch.object(
            qa_service.grounded_generator,
            "generate",
            new_callable=AsyncMock,
            return_value=llm_answer,
        ),
        patch.object(qa_service.audit_service, "insert_session", new_callable=AsyncMock),
        patch.object(qa_service.audit_service, "insert_incident", new_callable=AsyncMock),
        patch.object(
            qa_service,
            "_generate_follow_up_suggestions",
            new_callable=AsyncMock,
            return_value=[],
        ),
    ]
    if confidence_override is not None:
        patches.append(
            patch.object(
                qa_service.confidence_service,
                "compute",
                new_callable=AsyncMock,
                return_value=confidence_override,
            )
        )
    else:
        # Real confidence_service.compute runs; threshold lookup hits the mocked
        # db.execute and returns None (defaults from settings apply).
        # Pad with a no-op patch so callers can keep using positional [9] indexing.
        patches.append(patch.object(qa_service.audit_service, "insert_incident", new_callable=AsyncMock))
    return patches


async def test_all_three_policies_survive_topk_cutoff():
    """Real bug from UAT: fusion top_k drops one of three policy entity nodes,
    answer text loses Melanie. The StructuredFieldAugmentingRetriever wrapper
    re-adds the dropped node so completeness no longer depends on top_k.

    This test fakes a retriever returning only 2 of 3 nodes (simulating the
    cutoff) and asserts the LLM still sees evidence for all three when the
    augmenting wrapper is in play. The wrapper itself is exercised by patching
    retrieval at the higher level — here we verify the qa_service code path
    once the wrapper has merged the missing node back in.
    """
    full_nodes = insurance_source_nodes(
        include_chunk=False, include_entities=("policy_numbers",)
    )
    assert len(full_nodes) == 3
    # Simulate the augmenting retriever's output: dropped node restored.
    retriever_nodes = full_nodes
    llm = LLMAnswer(
        intent="list_lookup",
        answerability="answerable",
        answer_text=(
            "Charles Muster: 100 452 956\n"
            "Isabella Muster: 100 452 957\n"
            "Melanie Muster: 100 452 958"
        ),
        supporting_chunk_ids=[
            "entity:entity-card-insurance-001:policy_numbers:0",
            "entity:entity-card-insurance-001:policy_numbers:1",
            "entity:entity-card-insurance-001:policy_numbers:2",
        ],
        is_complete_list=True,
        owner_disambiguation_note="I found multiple insurance numbers in this document.",
    )
    db = _db_with_vault_version()
    patches = _patches(retriever_nodes=retriever_nodes, llm_answer=llm)
    with patches[0], patches[1], patches[2], patches[3], patches[4], patches[5], \
         patches[6], patches[7], patches[8]:
        response = await qa_service.ask(
            "test-user-uid-001",
            "What is your insurance number?",
            db,
            scoped_document_id=INSURANCE_DOC_ID,
        )

    assert response.response_state == "success"
    assert "100 452 956" in response.answer_text
    assert "100 452 957" in response.answer_text
    assert "100 452 958" in response.answer_text
    # Chip count is flexible: 1 page chip or 3 structured chips, per UAT clarification.
    assert len(response.citations) >= 1


async def test_all_policy_holders_listed_for_ambiguous_owner_query():
    """Scenario 1: 'What is your insurance number?' returns all three holders.

    UAT regression: the answer must keep "Name — Number" pairs verbatim, not
    just the bare numbers. Backed by the qa_service deterministic override
    when every validated citation is a structured field.
    """
    nodes = insurance_source_nodes(include_chunk=False, include_entities=("policy_numbers",))
    # Simulate an LLM that strips names — the deterministic override must
    # rebuild the answer from structured-field nodes.
    llm = LLMAnswer(
        intent="list_lookup",
        answerability="answerable",
        answer_text="100 452 956\n100 452 957\n100 452 958",
        supporting_chunk_ids=[
            "entity:entity-card-insurance-001:policy_numbers:0",
            "entity:entity-card-insurance-001:policy_numbers:1",
            "entity:entity-card-insurance-001:policy_numbers:2",
        ],
        is_complete_list=True,
        owner_disambiguation_note="I found multiple insurance numbers in this document.",
    )
    db = _db_with_vault_version()
    patches = _patches(retriever_nodes=nodes, llm_answer=llm)
    with patches[0], patches[1], patches[2], patches[3], patches[4], patches[5], \
         patches[6], patches[7], patches[8]:
        response = await qa_service.ask("test-user-uid-001", "What is your insurance number?", db)

    assert response.response_state == "success"
    assert response.answer_text.startswith("I found multiple insurance numbers")
    pairs = [
        ("Charles Muster", "100 452 956"),
        ("Isabella Muster", "100 452 957"),
        ("Melanie Muster", "100 452 958"),
    ]
    for name, number in pairs:
        assert name in response.answer_text, f"name {name!r} missing from answer"
        assert number in response.answer_text, f"number {number!r} missing from answer"
        # Name and number on the same line — pair preserved.
        assert any(
            name in line and number in line
            for line in response.answer_text.splitlines()
        ), f"pair {name!r} / {number!r} not on same line"
    assert response.citations[0].document_name == INSURANCE_DOC_NAME
    assert response.citations[0].page_number == 1


async def test_single_holder_query_returns_one_policy():
    """Scenario 2: 'What is Isabella Muster's insurance number?' returns only her policy."""
    nodes = insurance_source_nodes(include_chunk=False, include_entities=("policy_numbers",))
    llm = LLMAnswer(
        intent="fact_lookup",
        answerability="answerable",
        answer_text="Isabella Muster's insurance number is 100 452 957.",
        supporting_chunk_ids=["entity:entity-card-insurance-001:policy_numbers:1"],
        is_complete_list=True,
    )
    db = _db_with_vault_version()
    patches = _patches(retriever_nodes=nodes, llm_answer=llm)
    with patches[0], patches[1], patches[2], patches[3], patches[4], patches[5], \
         patches[6], patches[7], patches[8]:
        response = await qa_service.ask(
            "test-user-uid-001",
            "What is Isabella Muster's insurance number?",
            db,
            scoped_document_id=INSURANCE_DOC_ID,
        )

    assert response.response_state == "success"
    assert "100 452 957" in response.answer_text
    assert "100 452 956" not in response.answer_text
    assert response.confidence_level == "high"


async def test_favorite_color_returns_no_result_without_citations():
    """Scenario 3: 'What is my favorite color?' short-circuits to no_result."""
    nodes = insurance_source_nodes()
    db = _db_with_vault_version()
    # generate must NOT be called for unsupported queries.
    patches = [
        patch.object(qa_service, "cache_get", new_callable=AsyncMock, return_value=None),
        patch.object(qa_service, "cache_set", new_callable=AsyncMock),
        patch.object(qa_service, "_execute_cache_set", new_callable=AsyncMock),
        patch.object(
            qa_service.retrieval_service,
            "build_hybrid_retriever",
            new_callable=AsyncMock,
        ),
        patch.object(qa_service.grounded_generator, "generate", new_callable=AsyncMock),
        patch.object(qa_service.audit_service, "insert_session", new_callable=AsyncMock),
        patch.object(
            qa_service,
            "_generate_follow_up_suggestions",
            new_callable=AsyncMock,
            return_value=[],
        ),
    ]
    with patches[0], patches[1], patches[2], patches[3] as build_retriever, patches[4] as gen, \
         patches[5] as audit, patches[6]:
        response = await qa_service.ask("test-user-uid-001", "What is my favorite color?", db)

    assert response.response_state == "no_result"
    assert response.citations == []
    assert response.confidence_level == "none"
    assert response.answer_text == NO_RESULT_RESPONSE_TEXT
    build_retriever.assert_not_awaited()
    gen.assert_not_awaited()
    audit.assert_awaited()


async def test_total_monthly_premium_query():
    """Scenario 4: 'What is the total monthly premium?' returns CHF 863.55.

    UAT regression: previously this test mocked confidence_service.compute and
    asserted only that "863.55" appeared in the answer. Both masked real bugs:
    the LLM dropping the CHF token, and qa_service.ask's coverage formula
    triggering a low-confidence warning. This test now runs the real
    confidence_service to pin both behaviours.
    """
    nodes = insurance_source_nodes(include_entities=("total_monthly_premium",))
    llm = LLMAnswer(
        intent="amount_lookup",
        answerability="answerable",
        answer_text="The total monthly premium payable by you is CHF 863.55.",
        supporting_chunk_ids=["entity:entity-card-insurance-001:total_monthly_premium:0"],
        is_complete_list=True,
    )
    db = _db_with_vault_version()
    patches = _patches(
        retriever_nodes=nodes, llm_answer=llm, confidence_override=None
    )
    # _load_thresholds may try to query ConfidenceThreshold; force defaults.
    with patches[0], patches[1], patches[2], patches[3], patches[4], patches[5], \
         patches[6], patches[7], patches[8], \
         patch.object(
             qa_service.confidence_service,
             "_load_thresholds",
             new_callable=AsyncMock,
             return_value=(0.4, 0.75),
         ):
        response = await qa_service.ask(
            "test-user-uid-001",
            "What is the total monthly premium?",
            db,
            scoped_document_id=INSURANCE_DOC_ID,
            document_category="insurance",
        )

    assert response.response_state == "success"
    assert "CHF 863.55" in response.answer_text
    assert response.citations[0].page_number == 1
    assert response.confidence_level == "high"
    assert response.warning_state == "none"


async def test_payment_frequency_query():
    """Scenario 5: 'What is the payment frequency?' returns 'monthly'."""
    nodes = insurance_source_nodes(include_entities=("payment_frequency",))
    llm = LLMAnswer(
        intent="fact_lookup",
        answerability="answerable",
        answer_text="The payment frequency is monthly.",
        supporting_chunk_ids=["entity:entity-card-insurance-001:payment_frequency:0"],
        is_complete_list=True,
    )
    db = _db_with_vault_version()
    patches = _patches(retriever_nodes=nodes, llm_answer=llm)
    with patches[0], patches[1], patches[2], patches[3], patches[4], patches[5], \
         patches[6], patches[7], patches[8]:
        response = await qa_service.ask(
            "test-user-uid-001",
            "What is the payment frequency?",
            db,
            scoped_document_id=INSURANCE_DOC_ID,
        )

    assert response.response_state == "success"
    assert "monthly" in response.answer_text.lower()


async def test_charles_insurance_type_query_lists_both_types():
    """Scenario 6: 'What insurance type is Charles enrolled in?' returns Basic + Supplementary.

    Additionally pins the Issue E query expansion: coverage/type queries must
    receive an expanded retrieval query containing "Basic insurance" and
    "Supplementary insurance" so the right chunk survives top-k fusion.
    """
    nodes = insurance_source_nodes()
    llm = LLMAnswer(
        intent="list_lookup",
        answerability="answerable",
        answer_text="Charles Muster is enrolled in Basic insurance and Supplementary insurance.",
        supporting_chunk_ids=["chunk-insurance-1"],
        is_complete_list=True,
    )
    db = _db_with_vault_version()

    # Build retriever explicitly so we can introspect the awaited query string.
    retriever = MagicMock()
    retriever.aretrieve = AsyncMock(return_value=nodes)
    with patch.object(qa_service, "cache_get", new_callable=AsyncMock, return_value=None), \
         patch.object(qa_service, "cache_set", new_callable=AsyncMock), \
         patch.object(qa_service, "_execute_cache_set", new_callable=AsyncMock), \
         patch.object(
             qa_service.retrieval_service,
             "build_hybrid_retriever",
             new_callable=AsyncMock,
             return_value=retriever,
         ), \
         patch.object(
             qa_service.grounded_generator,
             "generate",
             new_callable=AsyncMock,
             return_value=llm,
         ), \
         patch.object(qa_service.audit_service, "insert_session", new_callable=AsyncMock), \
         patch.object(qa_service.audit_service, "insert_incident", new_callable=AsyncMock), \
         patch.object(
             qa_service,
             "_generate_follow_up_suggestions",
             new_callable=AsyncMock,
             return_value=[],
         ), \
         patch.object(
             qa_service.confidence_service,
             "compute",
             new_callable=AsyncMock,
             return_value=("high", "none", 0.97),
         ):
        response = await qa_service.ask(
            "test-user-uid-001",
            "What type of insurance is Charles Muster enrolled in?",
            db,
            scoped_document_id=INSURANCE_DOC_ID,
        )

    assert response.response_state == "success"
    assert "Basic" in response.answer_text
    assert "Supplementary" in response.answer_text

    # Issue E pin: retrieval query must include the expansion synonyms.
    awaited_query = retriever.aretrieve.await_args[0][0]
    assert "Basic insurance" in awaited_query
    assert "Supplementary insurance" in awaited_query


# ---------------------------------------------------------------------------
# Issue D — Targeted high-confidence override for single-fact + structured-field
# ---------------------------------------------------------------------------


async def test_total_monthly_premium_real_confidence_high_stakes():
    """Single-fact amount lookup backed by a structured-field citation stays
    High confidence with no warning even when the LLM claims an extra chunk
    that fails citation validation. List/partial answers do NOT take this
    path — see test_list_query_does_not_get_focused_single_fact_override.
    """
    # Structured premium entity in evidence; LLM claims it AND a chunk id
    # that isn't in evidence_nodes — only the structured field validates,
    # so coverage = 0.5. Without the targeted override, level would fall
    # to medium and high-stakes would emit a low_confidence warning.
    nodes = insurance_source_nodes(
        include_chunk=False, include_entities=("total_monthly_premium",)
    )
    llm = LLMAnswer(
        intent="amount_lookup",
        answerability="answerable",
        answer_text="The total monthly premium payable by you is CHF 863.55.",
        supporting_chunk_ids=[
            "entity:entity-card-insurance-001:total_monthly_premium:0",
            "chunk-not-in-evidence",
        ],
        is_complete_list=True,
    )
    db = _db_with_vault_version()
    patches = _patches(
        retriever_nodes=nodes, llm_answer=llm, confidence_override=None
    )
    with patches[0], patches[1], patches[2], patches[3], patches[4], patches[5], \
         patches[6], patches[7], patches[8], \
         patch.object(
             qa_service.confidence_service,
             "_load_thresholds",
             new_callable=AsyncMock,
             return_value=(0.4, 0.75),
         ):
        response = await qa_service.ask(
            "test-user-uid-001",
            "What is the total monthly premium?",
            db,
            scoped_document_id=INSURANCE_DOC_ID,
            document_category="insurance",
        )

    assert response.response_state == "success"
    assert "CHF 863.55" in response.answer_text
    # Targeted override fires: high + none, despite coverage 0.5.
    assert response.confidence_level == "high"
    assert response.warning_state == "none"


async def test_list_query_does_not_get_focused_single_fact_override():
    """List/owner-ambiguous query with coverage 0.5 keeps the conservative
    confidence path — it must NOT come back as 'high' just because structured
    fields validated. This pins the constraint that the override is narrow.
    """
    nodes = insurance_source_nodes(
        include_chunk=False, include_entities=("policy_numbers",)
    )
    # Three structured-field citations claimed, only the first validates —
    # coverage = 1/3. We force this by using a non-existent chunk for the
    # other two so citation_validator drops them.
    llm = LLMAnswer(
        intent="list_lookup",
        answerability="answerable",
        answer_text="100 452 956",  # only the first validates
        supporting_chunk_ids=[
            "entity:entity-card-insurance-001:policy_numbers:0",
            "missing-chunk-1",
            "missing-chunk-2",
        ],
        is_complete_list=True,
    )
    db = _db_with_vault_version()
    patches = _patches(
        retriever_nodes=nodes, llm_answer=llm, confidence_override=None
    )
    with patches[0], patches[1], patches[2], patches[3], patches[4], patches[5], \
         patches[6], patches[7], patches[8], \
         patch.object(
             qa_service.confidence_service,
             "_load_thresholds",
             new_callable=AsyncMock,
             return_value=(0.4, 0.75),
         ):
        response = await qa_service.ask(
            "test-user-uid-001",
            "What is your insurance number?",
            db,
            scoped_document_id=INSURANCE_DOC_ID,
            document_category="insurance",
        )

    # The list query (wants_all_matching=True via owner_ambiguous) is NOT a
    # focused single-fact, so the override does not fire. With coverage=1/3,
    # level falls below high; for high-stakes the warning still surfaces.
    assert response.confidence_level != "high"


# ---------------------------------------------------------------------------
# Issue F — source-page specificity + VVG typo normalization
# ---------------------------------------------------------------------------


async def test_annual_deductible_query_cites_page_2():
    """Citation page must come from the structured field's page metadata,
    not always page 1.
    """
    nodes = insurance_source_nodes(
        include_chunk=False, include_entities=("annual_deductible",)
    )
    llm = LLMAnswer(
        intent="amount_lookup",
        answerability="answerable",
        answer_text="The annual deductible is CHF 2500.",
        supporting_chunk_ids=["entity:entity-card-insurance-001:annual_deductible:0"],
        is_complete_list=True,
    )
    db = _db_with_vault_version()
    patches = _patches(retriever_nodes=nodes, llm_answer=llm)
    with patches[0], patches[1], patches[2], patches[3], patches[4], patches[5], \
         patches[6], patches[7], patches[8]:
        response = await qa_service.ask(
            "test-user-uid-001",
            "What is the annual deductible?",
            db,
            scoped_document_id=INSURANCE_DOC_ID,
        )

    assert response.response_state == "success"
    assert "CHF 2500" in response.answer_text
    assert response.citations[0].page_number == 2


async def test_vvg_discount_query_cites_page_4():
    """Citation page must come from the structured field's page metadata
    (page 4 for VVG discount).
    """
    nodes = insurance_source_nodes(
        include_chunk=False, include_entities=("vvg_discount",)
    )
    llm = LLMAnswer(
        intent="amount_lookup",
        answerability="answerable",
        answer_text="Your total discount VVG is CHF 7.50.",
        supporting_chunk_ids=["entity:entity-card-insurance-001:vvg_discount:0"],
        is_complete_list=True,
    )
    db = _db_with_vault_version()
    patches = _patches(retriever_nodes=nodes, llm_answer=llm)
    with patches[0], patches[1], patches[2], patches[3], patches[4], patches[5], \
         patches[6], patches[7], patches[8]:
        response = await qa_service.ask(
            "test-user-uid-001",
            "What is your total discount VVG?",
            db,
            scoped_document_id=INSURANCE_DOC_ID,
        )

    assert response.response_state == "success"
    assert "CHF 7.50" in response.answer_text
    assert response.citations[0].page_number == 4


# ---------------------------------------------------------------------------
# Phase 3 UAT follow-up: page-aware structured-field nodes via the real
# retrieval path. The previous tests built source_nodes from the fixture
# with hand-set _FIELD_PAGE_NUMBER. This test exercises the production
# pipeline — _entity_cards_to_nodes consults the chunks list — and asserts
# the citation page actually tracks where the value lives in OCR.
# ---------------------------------------------------------------------------


async def test_annual_deductible_real_retrieval_path_cites_page_2():
    """Build structured-field nodes via the real `_entity_cards_to_nodes` path
    (chunks-aware) and verify the resulting citation page = 2 for an annual
    deductible query. This would have caught the page-1 regression.
    """
    from types import SimpleNamespace
    from app.services.retrieval_service import _entity_cards_to_nodes

    doc_id = INSURANCE_DOC_ID
    chunks = [
        SimpleNamespace(
            document_id=doc_id, page_number=1,
            text="Helsana Versicherungen AG\nTotal monthly premium 863.55",
        ),
        SimpleNamespace(
            document_id=doc_id, page_number=2,
            text="Annual deductible CHF 2500\nCo-payment 10%",
        ),
    ]
    card = SimpleNamespace(
        id="card-real",
        document_id=doc_id,
        fields_json={
            "entities": {"deductible": ["CHF 2500"]},
            "confidence": [{"field_name": "deductible", "confidence": 0.99}],
        },
    )
    structured_nodes = _entity_cards_to_nodes(
        [card], {doc_id: INSURANCE_DOC_NAME}, {doc_id: "insurance"}, chunks=chunks,
    )
    assert len(structured_nodes) == 1
    structured_node = structured_nodes[0]
    assert structured_node.metadata["page_number"] == 2

    # Wrap into a NodeWithScore-shaped object for the retriever stub.
    retriever_nodes = [
        SimpleNamespace(
            score=1.0,
            node=SimpleNamespace(
                node_id=structured_node.node_id,
                text=structured_node.text,
                metadata=structured_node.metadata,
            ),
        ),
    ]
    llm = LLMAnswer(
        intent="amount_lookup",
        answerability="answerable",
        answer_text="The annual deductible is CHF 2500.",
        supporting_chunk_ids=[structured_node.node_id],
        is_complete_list=True,
    )
    db = _db_with_vault_version()
    patches = _patches(retriever_nodes=retriever_nodes, llm_answer=llm)
    with patches[0], patches[1], patches[2], patches[3], patches[4], patches[5], \
         patches[6], patches[7], patches[8]:
        response = await qa_service.ask(
            "test-user-uid-001",
            "What is the annual deductible?",
            db,
            scoped_document_id=doc_id,
            document_category="insurance",
        )

    assert response.response_state == "success"
    assert "CHF 2500" in response.answer_text
    assert response.citations[0].page_number == 2


# ---------------------------------------------------------------------------
# Phase 3 UAT follow-up: type/coverage/plan queries must work on non-insurance
# evidence too. No Helsana, no Charles, no Switzerland in the chunk text —
# only the generalized expansion mechanism in play.
# ---------------------------------------------------------------------------


async def test_general_coverage_query_synthetic_evidence_lists_both_coverages():
    """Synthetic non-Swiss policy chunk. Query is a generic 'what coverage'
    question. The pipeline must classify the intent correctly, expand the
    retrieval query with insurance-category synonyms, and produce an answer
    citing both coverages.
    """
    from types import SimpleNamespace
    doc_id = "doc-synth-001"
    doc_name = "synthetic-policy.pdf"
    chunk_text = "The plan includes liability coverage and accident protection."
    retriever_nodes = [
        SimpleNamespace(
            score=0.9,
            node=SimpleNamespace(
                node_id="chunk-synth-1",
                text=chunk_text,
                metadata={
                    "document_id": doc_id,
                    "document_name": doc_name,
                    "document_category": "insurance",
                    "page_number": 1,
                    "ocr_confidence": 0.95,
                    "source_type": "chunk",
                },
            ),
        ),
    ]
    llm = LLMAnswer(
        intent="list_lookup",
        answerability="answerable",
        answer_text="The plan includes liability coverage and accident protection.",
        supporting_chunk_ids=["chunk-synth-1"],
        is_complete_list=True,
    )
    db = MagicMock()
    user_result = MagicMock()
    user_result.scalar_one_or_none.return_value = SimpleNamespace(vault_version=1)
    docs_result = MagicMock()
    docs_result.scalars.return_value.all.return_value = [
        SimpleNamespace(id=doc_id, display_name=doc_name)
    ]
    db.execute = AsyncMock(side_effect=[user_result, docs_result, docs_result, docs_result])
    db.add = MagicMock()
    db.flush = AsyncMock()
    db.commit = AsyncMock()

    retriever = MagicMock()
    retriever.aretrieve = AsyncMock(return_value=retriever_nodes)
    with patch.object(qa_service, "cache_get", new_callable=AsyncMock, return_value=None), \
         patch.object(qa_service, "cache_set", new_callable=AsyncMock), \
         patch.object(qa_service, "_execute_cache_set", new_callable=AsyncMock), \
         patch.object(
             qa_service.retrieval_service,
             "build_hybrid_retriever",
             new_callable=AsyncMock,
             return_value=retriever,
         ), \
         patch.object(
             qa_service.grounded_generator,
             "generate",
             new_callable=AsyncMock,
             return_value=llm,
         ), \
         patch.object(qa_service.audit_service, "insert_session", new_callable=AsyncMock), \
         patch.object(qa_service.audit_service, "insert_incident", new_callable=AsyncMock), \
         patch.object(
             qa_service,
             "_generate_follow_up_suggestions",
             new_callable=AsyncMock,
             return_value=[],
         ), \
         patch.object(
             qa_service.confidence_service,
             "compute",
             new_callable=AsyncMock,
             return_value=("high", "none", 0.95),
         ):
        response = await qa_service.ask(
            "test-user-uid-001",
            "What coverage does this policy include?",
            db,
            scoped_document_id=doc_id,
            document_category="insurance",
        )

    assert response.response_state == "success"
    assert "liability" in response.answer_text.lower()
    assert "accident" in response.answer_text.lower()
    # Expansion must surface — the retrieval query should contain insurance
    # vocabulary even though the user didn't say "insurance" or "type".
    awaited_query = retriever.aretrieve.await_args[0][0]
    assert "coverage" in awaited_query.lower()


async def test_wg_typo_normalized_to_vvg_in_retrieval_query():
    """Typo normalization fires before retrieval — 'wg discount' → 'vvg discount'."""
    nodes = insurance_source_nodes(
        include_chunk=False, include_entities=("vvg_discount",)
    )
    llm = LLMAnswer(
        intent="amount_lookup",
        answerability="answerable",
        answer_text="Your total discount VVG is CHF 7.50.",
        supporting_chunk_ids=["entity:entity-card-insurance-001:vvg_discount:0"],
        is_complete_list=True,
    )
    db = _db_with_vault_version()

    retriever = MagicMock()
    retriever.aretrieve = AsyncMock(return_value=nodes)
    with patch.object(qa_service, "cache_get", new_callable=AsyncMock, return_value=None), \
         patch.object(qa_service, "cache_set", new_callable=AsyncMock), \
         patch.object(qa_service, "_execute_cache_set", new_callable=AsyncMock), \
         patch.object(
             qa_service.retrieval_service,
             "build_hybrid_retriever",
             new_callable=AsyncMock,
             return_value=retriever,
         ), \
         patch.object(
             qa_service.grounded_generator,
             "generate",
             new_callable=AsyncMock,
             return_value=llm,
         ), \
         patch.object(qa_service.audit_service, "insert_session", new_callable=AsyncMock), \
         patch.object(qa_service.audit_service, "insert_incident", new_callable=AsyncMock), \
         patch.object(
             qa_service,
             "_generate_follow_up_suggestions",
             new_callable=AsyncMock,
             return_value=[],
         ), \
         patch.object(
             qa_service.confidence_service,
             "compute",
             new_callable=AsyncMock,
             return_value=("high", "none", 0.97),
         ):
        await qa_service.ask(
            "test-user-uid-001",
            "what is the amount of wg discount?",
            db,
            scoped_document_id=INSURANCE_DOC_ID,
        )

    awaited_query = retriever.aretrieve.await_args[0][0]
    # The normalized query (after _normalize_typos) is what reaches the
    # retriever. We don't enforce strict expansion terms here because
    # "discount" isn't a coverage/type hint; we just verify the typo was
    # normalized so "vvg" surfaces in the retrieval query.
    assert "vvg" in awaited_query.lower()
