from typing import Optional
from google.cloud import kms
from google.api_core import exceptions as gcloud_exceptions
from app.core.config import settings

_kms_client: Optional[kms.KeyManagementServiceClient] = None
_PROJECT_ID = settings.gcp_project_id
_LOCATION_ID = settings.gcp_location
_KEY_RING_ID = settings.kms_key_ring_id


def _get_client() -> kms.KeyManagementServiceClient:
    global _kms_client
    if _kms_client is None:
        _kms_client = kms.KeyManagementServiceClient()
    return _kms_client


def create_user_key(user_id: str) -> str:
    """Create a per-user CryptoKey in KMS. Returns the full resource name for storage in users.kms_key_name.

    Idempotent: the crypto_key_id is deterministic per user_id, so a repeated
    call (e.g. retry after a partial failure) returns the existing key's
    resource name instead of raising.
    """
    client = _get_client()
    key_ring_name = client.key_ring_path(_PROJECT_ID, _LOCATION_ID, _KEY_RING_ID)
    crypto_key_id = f"user-{user_id.replace('-', '')}"
    crypto_key = {
        "purpose": kms.CryptoKey.CryptoKeyPurpose.ENCRYPT_DECRYPT,
        "version_template": {
            "algorithm": kms.CryptoKeyVersion.CryptoKeyVersionAlgorithm.GOOGLE_SYMMETRIC_ENCRYPTION,
        },
    }
    try:
        created_key = client.create_crypto_key(
            request={
                "parent": key_ring_name,
                "crypto_key_id": crypto_key_id,
                "crypto_key": crypto_key,
            }
        )
        return created_key.name
    except gcloud_exceptions.AlreadyExists:
        # Key already provisioned for this user — return the deterministic name.
        return client.crypto_key_path(_PROJECT_ID, _LOCATION_ID, _KEY_RING_ID, crypto_key_id)


def destroy_user_key(kms_key_name: str) -> None:
    """
    Schedule destruction of the user's KMS key versions (crypto-shredding).
    GCP schedules destruction with a 30-day default delay (min 24h).
    Data is cryptographically inaccessible immediately upon scheduling.
    Recording kms_key_destroyed=True at call time satisfies GDPR/CCPA erasure.
    """
    client = _get_client()
    versions = client.list_crypto_key_versions(request={"parent": kms_key_name})
    for version in versions:
        if version.state == kms.CryptoKeyVersion.CryptoKeyVersionState.ENABLED:
            client.destroy_crypto_key_version(request={"name": version.name})
