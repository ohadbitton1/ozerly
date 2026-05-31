import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services import deletion_service
from app.services.deletion_service import _compute_audit_hash, delete_document


def test_audit_hash_computed_correctly():
    """OPS-05: audit_hash is deterministic SHA-256 of canonical JSON."""
    entity_id = "doc-001"
    user_id = "user-001"
    deleted_at = datetime(2026, 5, 15, 10, 0, 0, tzinfo=timezone.utc)
    paths = ["/user-001/doc-001/ocr_output.json", "/user-001/doc-001/original.pdf"]

    result = _compute_audit_hash(entity_id, user_id, deleted_at, paths)

    expected_payload = json.dumps(
        {
            "entity_id": entity_id,
            "user_id": user_id,
            "deleted_at": deleted_at.isoformat(),
            "paths": sorted(paths),
        },
        sort_keys=True,
    ).encode()
    expected = hashlib.sha256(expected_payload).hexdigest()

    assert result == expected
    assert len(result) == 64  # SHA-256 hex is always 64 chars


def test_compute_audit_hash_is_deterministic():
    """OPS-05: Same inputs always produce same hash."""
    entity_id = "doc-001"
    user_id = "user-001"
    deleted_at = datetime(2026, 5, 15, 10, 0, 0, tzinfo=timezone.utc)
    paths = ["/a", "/b"]

    assert _compute_audit_hash(entity_id, user_id, deleted_at, paths) == \
           _compute_audit_hash(entity_id, user_id, deleted_at, paths)


def test_compute_audit_hash_path_order_invariant():
    """OPS-05: Hash is identical regardless of paths list order (sorted internally)."""
    deleted_at = datetime(2026, 5, 15, 10, 0, 0, tzinfo=timezone.utc)

    hash_a = _compute_audit_hash("doc-001", "user-001", deleted_at, ["/b", "/a"])
    hash_b = _compute_audit_hash("doc-001", "user-001", deleted_at, ["/a", "/b"])

    assert hash_a == hash_b


def test_audit_log_append_only():
    """OPS-05: PostgreSQL BEFORE trigger prevents UPDATE or DELETE on deletion_audit_log."""
    migration_path = Path("migrations/versions/0001_initial_schema.py")
    if not migration_path.exists():
        migration_path = Path("alembic/versions/0001_initial_schema.py")

    migration_sql = migration_path.read_text(encoding="utf-8")

    assert "CREATE OR REPLACE FUNCTION prevent_audit_log_modification()" in migration_sql
    assert "RAISE EXCEPTION 'deletion_audit_log is append-only. Modifications are not permitted.'" in migration_sql
    assert "CREATE TRIGGER enforce_audit_log_append_only" in migration_sql
    assert "BEFORE UPDATE OR DELETE ON deletion_audit_log" in migration_sql
    assert "FOR EACH ROW EXECUTE FUNCTION prevent_audit_log_modification();" in migration_sql


async def test_deletion_service_handles_missing_gcs_objects_gracefully():
    """ACCT-05: deletion cascade step 2/3 must not fail if GCS object already gone."""
    mock_db = MagicMock()
    mock_db.get = AsyncMock(return_value=None)
    mock_db.execute = AsyncMock()
    mock_db.flush = AsyncMock()
    mock_db.commit = AsyncMock()
    mock_db.add = MagicMock()

    missing_object = deletion_service.GCSNotFound("missing")

    with patch("app.services.deletion_service.storage.delete_gcs_object", side_effect=[missing_object, missing_object]) as mock_delete, \
         patch("app.services.deletion_service.count_vectors_for_document", new_callable=AsyncMock, return_value=0), \
         patch("app.services.deletion_service.delete_vectors_for_document", new_callable=AsyncMock, return_value=0):
        audit_entry = await delete_document(
            mock_db,
            user_id="user-001",
            document_id="doc-001",
            file_extension="pdf",
        )

    assert mock_delete.call_count == 2
    assert audit_entry.entity_type == "document"
    assert audit_entry.entity_id == "doc-001"
    assert audit_entry.storage_paths_deleted == []
    assert len(audit_entry.audit_hash) == 64
    mock_db.commit.assert_awaited_once()


async def test_deletion_service_handles_missing_qdrant_collection_gracefully():
    """Deleting a never-ingested document must not fail on absent Qdrant collection."""
    mock_db = MagicMock()
    mock_db.get = AsyncMock(return_value=None)
    mock_db.execute = AsyncMock()
    mock_db.flush = AsyncMock()
    mock_db.commit = AsyncMock()
    mock_db.add = MagicMock()

    with patch("app.services.deletion_service.storage.delete_gcs_object"), \
         patch("app.services.deletion_service.count_vectors_for_document", new_callable=AsyncMock, return_value=0), \
         patch("app.services.deletion_service.delete_vectors_for_document", new_callable=AsyncMock, return_value=0):
        audit_entry = await delete_document(
            mock_db,
            user_id="user-001",
            document_id="doc-001",
            file_extension="pdf",
        )

    assert audit_entry.pre_deletion_embedding_count == 0
    assert audit_entry.entity_type == "document"
    assert audit_entry.entity_id == "doc-001"
    mock_db.commit.assert_awaited_once()
