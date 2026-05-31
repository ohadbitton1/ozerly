from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.core.auth import get_current_uid
from app.core.database import get_db_session
from app.main import app


async def test_signup_flow():
    """
    ACCT-01: POST /api/v1/users with valid Firebase token creates user record in PostgreSQL,
    creates KMS key, creates Qdrant collection. Assert HTTP 201, user exists in DB.
    """
    test_uid = "test-user-uid-001"
    test_email = "test@ozerly.app"
    test_kms_key = "projects/test/locations/us-central1/keyRings/ozerly-users/cryptoKeys/user-testuseruid001"
    added = []
    mock_db = MagicMock()
    mock_db.add.side_effect = added.append
    mock_db.commit = AsyncMock()
    mock_db.refresh = AsyncMock()

    def override_uid():
        return test_uid

    async def override_db():
        yield mock_db

    app.dependency_overrides[get_current_uid] = override_uid
    app.dependency_overrides[get_db_session] = override_db
    try:
        with patch("app.api.v1.users_router.create_user_key", return_value=test_kms_key) as mock_kms, \
             patch("app.api.v1.users_router.create_user_collection", new_callable=AsyncMock) as mock_qdrant:
            with TestClient(app) as client:
                response = client.post("/api/v1/users", json={"email": test_email})
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 201
    payload = response.json()
    assert payload["data"]["id"] == test_uid
    assert payload["data"]["email"] == test_email
    assert "request_id" in payload["meta"]
    assert "timestamp" in payload["meta"]
    assert added, "User record was not added to the DB session"
    assert added[0].id == test_uid
    assert added[0].email == test_email
    assert added[0].kms_key_name == test_kms_key
    mock_kms.assert_called_once_with(test_uid)
    mock_qdrant.assert_awaited_once_with(test_uid)


async def test_invalid_token_returns_401():
    """
    ACCT-01, T-1-01: GET /api/v1/users/me with invalid Bearer token returns HTTP 401 (not 403).
    HTTPBearer(auto_error=False) required — auto_error=True returns 403 instead of 401.
    """
    from firebase_admin.auth import InvalidIdTokenError

    with patch("app.core.auth.auth.verify_id_token", side_effect=InvalidIdTokenError("Invalid token")):
        with TestClient(app) as client:
            response = client.get("/api/v1/users/me", headers={"Authorization": "Bearer invalid.jwt.token"})
    assert response.status_code == 401


async def test_missing_auth_header_returns_401():
    """
    ACCT-01: GET /api/v1/users/me with no Authorization header returns HTTP 401.
    """
    with TestClient(app) as client:
        response = client.get("/api/v1/users/me")

    assert response.status_code == 401
    assert response.json()["detail"] == "Missing authorization header"


async def test_expired_token_returns_401():
    """
    ACCT-01, T-1-02: Expired Firebase token returns HTTP 401 with detail 'Token has expired'.
    """
    from firebase_admin.auth import ExpiredIdTokenError

    with patch("app.core.auth.auth.verify_id_token", side_effect=ExpiredIdTokenError("Token expired", ValueError("expired"))):
        with TestClient(app) as client:
            response = client.get("/api/v1/users/me", headers={"Authorization": "Bearer expired.jwt.token"})

    assert response.status_code == 401
    assert response.json()["detail"] == "Token has expired"


@pytest.mark.skip(reason="stub — implement after auth.py created in plan 03")
async def test_http_rejected():
    """
    NFR-09: Backend accessible only via HTTPS (Cloud Run GFE enforces TLS).
    For unit coverage: verify no endpoint accepts unencrypted transport hints.
    """
    pass
