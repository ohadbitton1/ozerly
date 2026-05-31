import pytest
from unittest.mock import MagicMock, AsyncMock

from app.core.config import settings


@pytest.fixture(autouse=True, scope="session")
def _disable_startup_schema_check():
    """Skip the FastAPI lifespan schema probe across the whole test session.

    The probe is dev-only — it queries the real Postgres on every TestClient
    startup, and re-entering that lifespan from multiple tests on Windows
    causes asyncpg's connection pool to use a closed event loop. Tests don't
    need the gate: they assert audit behaviour with mocks (audit_strict_mode
    is set opt-in inside the few tests that exercise the strict path).
    """
    original = settings.startup_schema_check
    settings.startup_schema_check = False
    try:
        yield
    finally:
        settings.startup_schema_check = original


@pytest.fixture
def mock_firebase():
    """Mock firebase_admin.auth.verify_id_token — returns decoded token with uid."""
    mock = MagicMock()
    mock.verify_id_token = MagicMock(return_value={"uid": "test-user-uid-001"})
    return mock


@pytest.fixture
def mock_qdrant_client():
    """Mock AsyncQdrantClient — stubs create_collection, delete, delete_collection, count."""
    mock = AsyncMock()
    mock.create_collection = AsyncMock(return_value=None)
    mock.delete = AsyncMock(return_value=None)
    mock.delete_collection = AsyncMock(return_value=None)
    return mock


@pytest.fixture
def mock_kms_client():
    """Mock Cloud KMS client — stubs create_crypto_key and destroy_crypto_key_version."""
    mock = MagicMock()
    mock.create_crypto_key = MagicMock(
        return_value=MagicMock(
            name="projects/test/locations/us-central1/keyRings/ozerly-users/cryptoKeys/user-testuseruid001"
        )
    )
    mock.destroy_crypto_key_version = MagicMock(return_value=None)
    mock.list_crypto_key_versions = MagicMock(return_value=[])
    return mock


@pytest.fixture
def test_user_id():
    return "test-user-uid-001"


@pytest.fixture
def test_document_id():
    return "doc-00000000-0000-0000-0000-000000000001"
