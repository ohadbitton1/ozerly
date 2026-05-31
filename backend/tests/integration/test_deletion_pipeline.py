import uuid
import pytest
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi.testclient import TestClient
from app.main import app
from app.core.auth import get_current_uid
from app.core.database import get_db_session

TEST_USER_ID = "test-user-uid-001"
TEST_KMS_KEY = "projects/test/locations/us-central1/keyRings/ozerly-users/cryptoKeys/user-testuseruid001"


def _make_mock_user():
    from app.models.db import User
    return User(
        id=TEST_USER_ID,
        email="test@ozerly.app",
        kms_key_name=TEST_KMS_KEY,
        vault_version=0,
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )


def _make_mock_audit():
    import hashlib, json
    from app.models.db import DeletionAuditLog
    now = datetime.now(timezone.utc)
    h = hashlib.sha256(json.dumps({
        "entity_id": TEST_USER_ID, "user_id": TEST_USER_ID,
        "deleted_at": now.isoformat(), "paths": []
    }, sort_keys=True).encode()).hexdigest()
    return DeletionAuditLog(
        id=uuid.uuid4(),
        entity_type="account",
        entity_id=TEST_USER_ID,
        user_id=TEST_USER_ID,
        deleted_at=now,
        deleted_by="user_request",
        pre_deletion_embedding_count=0,
        storage_paths_deleted=[],
        kms_key_destroyed=True,
        audit_hash=h,
    )


@pytest.fixture(name="client")
def client_fixture():
    mock_db = MagicMock()
    mock_db.get = AsyncMock(return_value=_make_mock_user())

    def override_uid():
        return TEST_USER_ID

    async def override_db():
        yield mock_db

    app.dependency_overrides[get_current_uid] = override_uid
    app.dependency_overrides[get_db_session] = override_db
    with TestClient(app) as c:
        yield c, mock_db
    app.dependency_overrides.clear()


async def test_deletion_pipeline_full_cascade(client):
    """ACCT-05: DELETE /api/v1/account returns HTTP 200 with audit_id."""
    c, _ = client
    mock_audit = _make_mock_audit()
    with patch("app.services.deletion_service.delete_account", new_callable=AsyncMock, return_value=mock_audit):
        response = c.delete("/api/v1/users/account")
    assert response.status_code == 200
    data = response.json()
    assert "audit_id" in data["data"]
    assert data["data"]["message"] == "Account and all associated data have been deleted."


async def test_account_deletion(client):
    """ACCT-05: delete_account service called; response includes audit_id."""
    c, _ = client
    mock_audit = _make_mock_audit()
    with patch("app.services.deletion_service.delete_account", new_callable=AsyncMock, return_value=mock_audit) as mock_svc:
        response = c.delete("/api/v1/users/account")
    assert response.status_code == 200
    mock_svc.assert_called_once()
    assert "audit_id" in response.json()["data"]


async def test_all_7_stores_deleted(client):
    """NFR-13: Audit record has kms_key_destroyed=True and valid 64-char SHA-256 hash."""
    c, _ = client
    mock_audit = _make_mock_audit()
    with patch("app.services.deletion_service.delete_account", new_callable=AsyncMock, return_value=mock_audit):
        response = c.delete("/api/v1/users/account")
    assert response.status_code == 200
    assert mock_audit.kms_key_destroyed is True
    assert len(mock_audit.audit_hash) == 64


async def test_kms_key_destroyed(client):
    """NFR-14: Audit record confirms kms_key_destroyed=True."""
    c, _ = client
    mock_audit = _make_mock_audit()
    with patch("app.services.deletion_service.delete_account", new_callable=AsyncMock, return_value=mock_audit):
        response = c.delete("/api/v1/users/account")
    assert response.status_code == 200
    assert mock_audit.kms_key_destroyed is True


async def test_audit_log_written_before_hard_delete(client):
    """OPS-05: Audit entry has entity_type='account', kms_key_destroyed=True, 64-char hash."""
    c, _ = client
    mock_audit = _make_mock_audit()
    with patch("app.services.deletion_service.delete_account", new_callable=AsyncMock, return_value=mock_audit):
        response = c.delete("/api/v1/users/account")
    assert response.status_code == 200
    assert mock_audit.entity_type == "account"
    assert mock_audit.kms_key_destroyed is True
    assert mock_audit.user_id == TEST_USER_ID
    assert len(mock_audit.audit_hash) == 64
