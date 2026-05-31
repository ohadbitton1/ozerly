from unittest.mock import MagicMock, patch

from app.core import storage


def test_upload_signed_url_preserves_gcs_host():
    blob = MagicMock()
    blob.generate_signed_url.return_value = (
        "https://storage.googleapis.com/ozerly-documents-dev/user-001/doc-001/original.pdf"
        "?X-Goog-Signature=abc"
    )
    bucket = MagicMock()
    bucket.blob.return_value = blob
    client = MagicMock()
    client.bucket.return_value = bucket

    with patch.object(storage, "_get_client", return_value=client):
        url = storage.generate_upload_signed_url("user-001", "doc-001", "application/pdf")

    assert url.startswith("https://storage.googleapis.com/")
    assert "X-Goog-Signature=abc" in url
    assert "user-001/doc-001/original.pdf" in url


def test_upload_signed_url_uses_canonical_jpeg_extension():
    blob = MagicMock()
    blob.generate_signed_url.return_value = (
        "https://storage.googleapis.com/ozerly-documents-dev/user-001/doc-001/original.jpg"
        "?X-Goog-Signature=abc"
    )
    bucket = MagicMock()
    bucket.blob.return_value = blob
    client = MagicMock()
    client.bucket.return_value = bucket

    with patch.object(storage, "_get_client", return_value=client):
        url = storage.generate_upload_signed_url("user-001", "doc-001", "image/jpeg")

    bucket.blob.assert_called_once_with("user-001/doc-001/original.jpg")
    assert "user-001/doc-001/original.jpg" in url
