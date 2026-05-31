"""Integration test: unsupported personal preference queries never cite documents.

Phase 3 UAT bug #1 + #2: 'favorite color' returned a no-answer string but still
attached citations from unrelated documents (insurance, rental). Pin that the
new pipeline returns response_state=no_result with an empty citations array
regardless of what's in the vault.
"""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from app.services import qa_service


def _db_with_vault_version(version: int = 7) -> MagicMock:
    result = MagicMock()
    result.scalar_one_or_none.return_value = SimpleNamespace(vault_version=version)
    db = MagicMock()
    db.execute = AsyncMock(return_value=result)
    db.add = MagicMock()
    db.flush = AsyncMock()
    db.commit = AsyncMock()
    return db


def _populated_vault_nodes():
    insurance = SimpleNamespace(
        score=0.4,
        node=SimpleNamespace(
            node_id="insurance-chunk-1",
            text="Helsana insurance policy for Charles Muster — number 100 452 956",
            metadata={
                "document_id": "doc-insurance",
                "document_name": "insurance-policy-example.pdf",
                "page_number": 1,
                "ocr_confidence": 0.99,
                "source_type": "chunk",
                "document_category": "insurance",
            },
        ),
    )
    lease = SimpleNamespace(
        score=0.3,
        node=SimpleNamespace(
            node_id="lease-chunk-1",
            text="This lease agreement begins on January 1, 2024.",
            metadata={
                "document_id": "doc-lease",
                "document_name": "rental-agreement.pdf",
                "page_number": 1,
                "ocr_confidence": 0.95,
                "source_type": "chunk",
                "document_category": "contracts",
            },
        ),
    )
    return [insurance, lease]


async def test_favorite_color_never_cites_vault_documents():
    db = _db_with_vault_version()
    retriever = MagicMock()
    retriever.aretrieve = AsyncMock(return_value=_populated_vault_nodes())

    with patch.object(qa_service, "cache_get", new_callable=AsyncMock, return_value=None), \
         patch.object(qa_service, "cache_set", new_callable=AsyncMock), \
         patch.object(
             qa_service.retrieval_service,
             "build_hybrid_retriever",
             new_callable=AsyncMock,
             return_value=retriever,
         ) as build_retriever, \
         patch.object(qa_service.grounded_generator, "generate", new_callable=AsyncMock) as gen, \
         patch.object(qa_service.audit_service, "insert_session", new_callable=AsyncMock), \
         patch.object(
             qa_service,
             "_generate_follow_up_suggestions",
             new_callable=AsyncMock,
             return_value=[],
         ):
        response = await qa_service.ask("user-1", "What is my favorite color?", db)

    assert response.response_state == "no_result"
    assert response.citations == []
    assert response.confidence_level == "none"
    # Retrieval and generation are both short-circuited.
    build_retriever.assert_not_awaited()
    gen.assert_not_awaited()


async def test_what_is_my_name_never_cites_vault_documents():
    db = _db_with_vault_version()
    retriever = MagicMock()
    retriever.aretrieve = AsyncMock(return_value=_populated_vault_nodes())

    with patch.object(qa_service, "cache_get", new_callable=AsyncMock, return_value=None), \
         patch.object(qa_service, "cache_set", new_callable=AsyncMock), \
         patch.object(
             qa_service.retrieval_service,
             "build_hybrid_retriever",
             new_callable=AsyncMock,
             return_value=retriever,
         ) as build_retriever, \
         patch.object(qa_service.audit_service, "insert_session", new_callable=AsyncMock) as audit, \
         patch.object(
             qa_service,
             "_generate_follow_up_suggestions",
             new_callable=AsyncMock,
             return_value=[],
         ):
        response = await qa_service.ask("user-1", "what is my name", db)

    assert response.response_state == "no_result"
    assert response.citations == []
    build_retriever.assert_not_awaited()
    audit.assert_awaited()
    audit_payload = audit.await_args.args[1]
    assert audit_payload["intent"] == "unsupported_personal_preference_or_external_knowledge"
