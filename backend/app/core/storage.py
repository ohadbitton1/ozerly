import datetime
from typing import Optional
from google.cloud import storage
from app.core.config import settings

BUCKET_NAME = settings.gcs_bucket_name
_storage_client: Optional[storage.Client] = None

CONTENT_TYPE_EXTENSION_MAP = {
    "application/pdf": "pdf",
    "image/jpeg": "jpg",
    "image/png": "png",
}


def _get_client() -> storage.Client:
    global _storage_client
    if _storage_client is None:
        _storage_client = storage.Client()
    return _storage_client


def get_gcs_path(user_id: str, document_id: str, filename: str) -> str:
    return f"{user_id}/{document_id}/{filename}"


def generate_upload_signed_url(user_id: str, document_id: str, content_type: str) -> str:
    extension = CONTENT_TYPE_EXTENSION_MAP.get(content_type, "bin")
    blob_name = get_gcs_path(user_id, document_id, f"original.{extension}")
    blob = _get_client().bucket(BUCKET_NAME).blob(blob_name)
    return blob.generate_signed_url(
        version="v4",
        expiration=datetime.timedelta(minutes=settings.signed_url_ttl_minutes),
        method="PUT",
        content_type=content_type,
    )


def generate_download_signed_url(gcs_path: str) -> str:
    blob = _get_client().bucket(BUCKET_NAME).blob(gcs_path)
    return blob.generate_signed_url(
        version="v4",
        expiration=datetime.timedelta(minutes=15),
        method="GET",
    )


def delete_gcs_object(gcs_path: str) -> None:
    blob = _get_client().bucket(BUCKET_NAME).blob(gcs_path)
    try:
        blob.delete(if_generation_match=None)
    except Exception:
        pass
