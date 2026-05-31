from unittest.mock import AsyncMock, MagicMock, patch

import pytest


def test_document_category_filter_aliases_normalize_to_canonical_values():
    from app.services.documents_service import normalize_document_category

    assert normalize_document_category("Insurance") == "insurance"
    assert normalize_document_category("Contracts") == "contracts"
    assert normalize_document_category("Receipt") == "receipts"
    assert normalize_document_category("Invoices") == "receipts"
    assert normalize_document_category("Rental Agreement") == "contracts"
    assert normalize_document_category("All") is None
    assert normalize_document_category("unsupported category") == "other"


@pytest.mark.asyncio
async def test_complete_upload_records_canonical_gcs_path():
    """upload-complete must not trust an arbitrary client-supplied gcs_path."""
    from app.models.db import Document, User
    from app.services.documents_service import complete_upload

    doc = MagicMock()
    doc.id = "doc-001"
    doc.user_id = "user-001"
    doc.file_extension = "jpg"
    doc.deleted_at = None
    doc.processing_status = "pending_upload"
    doc.status_detail = "old failure"
    doc.gcs_path = None

    user = MagicMock()
    user.vault_version = 2

    db = AsyncMock()

    async def fake_get(model, key):
        if model is Document and key == "doc-001":
            return doc
        if model is User and key == "user-001":
            return user
        return None

    db.get.side_effect = fake_get
    db.add = MagicMock()
    db.commit = AsyncMock()
    db.refresh = AsyncMock()

    with patch("app.services.documents_service.enqueue_document_processing") as enqueue:
        result = await complete_upload(
            db=db,
            uid="user-001",
            document_id="doc-001",
            gcs_path="attacker/doc-999/original.pdf",
            background_tasks=None,
        )

    assert result is doc
    assert doc.gcs_path == "user-001/doc-001/original.jpg"
    assert doc.processing_status == "queued"
    assert doc.status_detail is None
    assert user.vault_version == 3
    enqueue.assert_called_once_with("user-001", "doc-001", background_tasks=None)
