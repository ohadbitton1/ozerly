"""
OCR pipeline — extracts text and per-page confidence from document files.

Uses Google Cloud Vision when credentials are configured. In test/dev environments
inject stub text via _stub_text to bypass the cloud provider.

Threat mitigations:
  T-02-13: OCR text is never logged; only document_id and step are logged.
  T-02-14: Provider errors raise OcrError; callers must map to needs_replacement.
"""

import logging
import os
import tempfile
import uuid
from dataclasses import dataclass, field
from typing import Optional

from app.core.config import settings
from app.core.provider_diagnostics import diagnostic_extra, vision_exception_diagnostic

logger = logging.getLogger(__name__)


class OcrError(Exception):
    """Raised when OCR extraction fails unrecoverably."""

    def __init__(self, message: str, diagnostic=None):
        self.diagnostic = diagnostic
        super().__init__(message)


@dataclass
class OcrResult:
    """Result of OCR extraction from a document."""
    text: str
    pages: list = field(default_factory=list)
    # pages: list of {"page_number": int, "confidence": float}


def extract_ocr_text(
    gcs_path: str,
    content_type: str,
    *,
    _stub_text: Optional[str] = None,
) -> OcrResult:
    """Extract text and per-page confidence from a GCS document.

    Args:
        gcs_path: GCS object path (e.g. "user_id/doc_id/original.pdf").
        content_type: MIME type of the document ("application/pdf", "image/jpeg", etc.).
        _stub_text: If provided, skip cloud provider and return this text as the
                    result. Used for unit tests and local development.

    Returns:
        OcrResult with extracted text and per-page confidence scores.

    Raises:
        OcrError: If the provider cannot extract usable text.
    """
    if _stub_text is not None:
        return _build_stub_result(_stub_text, content_type)

    try:
        normalized_gcs_path = _normalize_gcs_object_path(gcs_path)
        if content_type == "application/pdf":
            return _extract_pdf_text_from_gcs(normalized_gcs_path)
        return _extract_image_text_from_gcs(normalized_gcs_path, content_type)
    except Exception as exc:
        is_ocr_error = isinstance(exc, OcrError)
        # T-02-13: log only document identifier context, never the text content
        logger.error(
            "OCR extraction failed: %s",
            exc,
            exc_info=not is_ocr_error,
            extra={
                "gcs_path": gcs_path,
                "content_type": content_type,
                "error_class": type(exc).__name__,
                "step": "ocr",
            },
        )
        if is_ocr_error:
            raise
        raise OcrError(f"OCR failed: {type(exc).__name__}") from exc


def _build_stub_result(text: str, content_type: str) -> OcrResult:
    """Build an OcrResult from stub text without calling any cloud service."""
    # Produce one synthetic page with full confidence for stub/test usage
    return OcrResult(
        text=text,
        pages=[{"page_number": 1, "confidence": 1.0}],
    )


def _extract_with_cloud_vision(gcs_path: str, content_type: str) -> OcrResult:
    """Call Google Cloud Vision to extract text from a GCS object.

    Returns OcrResult. Raises if credentials are unavailable or extraction fails.
    """
    try:
        from google.cloud import vision  # type: ignore
    except ImportError as exc:
        raise OcrError("google-cloud-vision not installed") from exc

    client = vision.ImageAnnotatorClient()

    return _ocr_image(client, gcs_path)


def _normalize_gcs_object_path(gcs_path: str) -> str:
    """Accept object paths, gs:// URIs, or signed-URL paths and return blob name."""
    raw_path = (gcs_path or "").strip()
    if not raw_path:
        raise OcrError("Missing GCS path")

    gs_prefix = "gs://"
    if raw_path.startswith(gs_prefix):
        without_scheme = raw_path[len(gs_prefix):]
        bucket_prefix = f"{settings.gcs_bucket_name}/"
        if without_scheme.startswith(bucket_prefix):
            return without_scheme[len(bucket_prefix):]
        if "/" not in without_scheme:
            raise OcrError("GCS URI is missing object path")
        return without_scheme.split("/", 1)[1]

    storage_prefix = f"{settings.gcs_bucket_name}/"
    if raw_path.startswith(storage_prefix):
        return raw_path[len(storage_prefix):]

    return raw_path.lstrip("/")


def _gcs_uri(gcs_path: str) -> str:
    return f"gs://{settings.gcs_bucket_name}/{_normalize_gcs_object_path(gcs_path)}"


def _extract_pdf_text_from_gcs(gcs_path: str) -> OcrResult:
    """Extract PDF text locally first, then OCR scanned PDFs with Cloud Vision."""
    object_path = _normalize_gcs_object_path(gcs_path)
    temp_path = _download_gcs_object_to_temp_file(object_path, suffix=".pdf")
    try:
        try:
            return _extract_pdf_text_from_file(temp_path)
        except OcrError as exc:
            if "no extractable text" not in str(exc).lower():
                raise
            logger.info(
                "OCR PDF has no embedded text; falling back to Cloud Vision",
                extra={"gcs_path": object_path, "step": "ocr_pdf_fallback"},
            )
            return _ocr_pdf_file_from_gcs(object_path)
    finally:
        try:
            os.remove(temp_path)
        except FileNotFoundError:
            pass
        except Exception as exc:
            logger.warning(
                "OCR temp file cleanup failed: %s",
                exc,
                extra={
                    "gcs_path": object_path,
                    "temp_path": temp_path,
                    "error_class": type(exc).__name__,
                    "step": "ocr_cleanup",
                },
            )


def _extract_image_text_from_gcs(gcs_path: str, content_type: str) -> OcrResult:
    extension = {
        "image/jpeg": ".jpg",
        "image/png": ".png",
    }.get(content_type, ".img")
    object_path = _normalize_gcs_object_path(gcs_path)
    temp_path = _download_gcs_object_to_temp_file(object_path, suffix=extension)
    try:
        return _ocr_image_file(temp_path)
    finally:
        try:
            os.remove(temp_path)
        except FileNotFoundError:
            pass
        except Exception as exc:
            logger.warning(
                "OCR temp file cleanup failed: %s",
                exc,
                extra={
                    "gcs_path": object_path,
                    "temp_path": temp_path,
                    "error_class": type(exc).__name__,
                    "step": "ocr_cleanup",
                },
            )


def _download_gcs_object_to_temp_file(gcs_path: str, suffix: str) -> str:
    """Download a GCS object into an owned temp file and return its local path."""
    try:
        from google.cloud import storage as gcs_storage  # type: ignore
    except ImportError as exc:
        raise OcrError("google-cloud-storage not installed") from exc

    temp_file = tempfile.NamedTemporaryFile(
        prefix="ozerly-ocr-",
        suffix=suffix,
        delete=False,
    )
    temp_path = temp_file.name
    temp_file.close()

    try:
        client = gcs_storage.Client()
        bucket = client.bucket(settings.gcs_bucket_name)
        blob = bucket.blob(gcs_path)
        logger.info(
            "OCR downloading GCS object",
            extra={"gcs_path": gcs_path, "temp_path": temp_path, "step": "ocr_download"},
        )
        blob.download_to_filename(temp_path)
        file_size = os.path.getsize(temp_path)
        logger.info(
            "OCR downloaded GCS object",
            extra={
                "gcs_path": gcs_path,
                "temp_path": temp_path,
                "file_size_bytes": file_size,
                "step": "ocr_download",
            },
        )
        if file_size <= 0:
            raise OcrError("Downloaded GCS object is empty")
        return temp_path
    except Exception as exc:
        try:
            os.remove(temp_path)
        except Exception:
            pass
        logger.error(
            "OCR GCS download failed: %s",
            exc,
            exc_info=True,
            extra={
                "gcs_path": gcs_path,
                "temp_path": temp_path,
                "error_class": type(exc).__name__,
                "step": "ocr_download",
            },
        )
        raise


def _extract_pdf_text_from_file(file_path: str) -> OcrResult:
    try:
        import fitz  # type: ignore
    except ImportError as exc:
        raise OcrError("PyMuPDF not installed") from exc

    try:
        logger.info(
            "OCR parsing PDF temp file",
            extra={"temp_path": file_path, "step": "ocr_pdf_parse"},
        )
        with fitz.open(file_path) as document:
            pages = []
            text_parts = []
            for page_index, page in enumerate(document):
                page_text = page.get_text("text") or ""
                if page_text.strip():
                    text_parts.append(page_text)
                pages.append({"page_number": page_index + 1, "confidence": 1.0})

        text = "\n".join(text_parts).strip()
        if not pages:
            pages = [{"page_number": 1, "confidence": 0.0}]
        if not text:
            raise OcrError("PDF contained no extractable text")

        logger.info(
            "OCR parsed PDF temp file",
            extra={
                "temp_path": file_path,
                "page_count": len(pages),
                "text_length": len(text),
                "step": "ocr_pdf_parse",
            },
        )
        return OcrResult(text=text, pages=pages)
    except Exception as exc:
        logger.error(
            "OCR PDF parsing failed: %s",
            exc,
            exc_info=True,
            extra={
                "temp_path": file_path,
                "error_class": type(exc).__name__,
                "step": "ocr_pdf_parse",
            },
        )
        raise


def _ocr_image_file(file_path: str) -> OcrResult:
    try:
        from google.cloud import vision  # type: ignore
    except ImportError as exc:
        raise OcrError("google-cloud-vision not installed") from exc

    try:
        logger.info(
            "OCR reading image temp file",
            extra={"temp_path": file_path, "step": "ocr_image_read"},
        )
        with open(file_path, "rb") as image_file:
            image_bytes = image_file.read()
        if not image_bytes:
            raise OcrError("Downloaded image file is empty")

        client = vision.ImageAnnotatorClient()
        response = client.document_text_detection(image=vision.Image(content=image_bytes))

        if response.error.message:
            raise OcrError(f"Cloud Vision error: {response.error.message}")

        full_text = response.full_text_annotation.text or ""
        pages = [{"page_number": 1, "confidence": 1.0}]
        if response.full_text_annotation.pages:
            pages = [
                {
                    "page_number": i + 1,
                    "confidence": _page_confidence(page),
                }
                for i, page in enumerate(response.full_text_annotation.pages)
            ]

        logger.info(
            "OCR parsed image temp file",
            extra={
                "temp_path": file_path,
                "page_count": len(pages),
                "text_length": len(full_text),
                "step": "ocr_image_parse",
            },
        )
        return OcrResult(text=full_text, pages=pages)
    except Exception as exc:
        provider_error = _provider_error_message(exc)
        diagnostic = vision_exception_diagnostic(exc)
        logger.error(
            "OCR image parsing failed: %s",
            provider_error or exc,
            exc_info=provider_error is None,
            extra={
                "temp_path": file_path,
                "error_class": type(exc).__name__,
                "step": "ocr_image_parse",
                **diagnostic_extra(diagnostic),
            },
        )
        if provider_error is not None:
            raise OcrError(provider_error, diagnostic=diagnostic) from exc
        raise


def _provider_error_message(exc: Exception) -> str | None:
    if vision_exception_diagnostic(exc) is not None:
        return "Cloud Vision OCR is unavailable or not configured"
    return None


def _ocr_pdf_file_from_gcs(gcs_path: str) -> OcrResult:
    """OCR a PDF stored in GCS using Cloud Vision async PDF processing."""
    try:
        from google.cloud import storage as gcs_storage  # type: ignore
        from google.cloud import vision  # type: ignore
    except ImportError as exc:
        raise OcrError("google-cloud-vision/storage not installed") from exc

    object_path = _normalize_gcs_object_path(gcs_path)
    output_prefix = _vision_output_prefix(object_path)
    gcs_source_uri = _gcs_uri(object_path)
    gcs_destination_uri = f"gs://{settings.gcs_bucket_name}/{output_prefix}"

    try:
        client = vision.ImageAnnotatorClient()
        feature = vision.Feature(type_=vision.Feature.Type.DOCUMENT_TEXT_DETECTION)
        input_config = vision.InputConfig(
            gcs_source=vision.GcsSource(uri=gcs_source_uri),
            mime_type="application/pdf",
        )
        output_config = vision.OutputConfig(
            gcs_destination=vision.GcsDestination(uri=gcs_destination_uri),
            batch_size=10,
        )
        request = vision.AsyncAnnotateFileRequest(
            features=[feature],
            input_config=input_config,
            output_config=output_config,
        )

        logger.info(
            "OCR starting Cloud Vision PDF processing",
            extra={"gcs_path": object_path, "step": "ocr_pdf_vision"},
        )
        operation = client.async_batch_annotate_files(requests=[request])
        operation.result(timeout=300)

        storage_client = gcs_storage.Client()
        result = _read_vision_pdf_output(storage_client, output_prefix)
        if not result.text.strip():
            raise OcrError("Cloud Vision PDF OCR returned empty text")

        logger.info(
            "OCR completed Cloud Vision PDF processing",
            extra={
                "gcs_path": object_path,
                "page_count": len(result.pages),
                "text_length": len(result.text),
                "step": "ocr_pdf_vision",
            },
        )
        return result
    except Exception as exc:
        provider_error = _provider_error_message(exc)
        diagnostic = vision_exception_diagnostic(exc)
        logger.error(
            "OCR Cloud Vision PDF processing failed: %s",
            provider_error or exc,
            exc_info=provider_error is None,
            extra={
                "gcs_path": object_path,
                "error_class": type(exc).__name__,
                "step": "ocr_pdf_vision",
                **diagnostic_extra(diagnostic),
            },
        )
        if provider_error is not None:
            raise OcrError(provider_error, diagnostic=diagnostic) from exc
        raise
    finally:
        _delete_vision_output_prefix(output_prefix)


def _vision_output_prefix(gcs_path: str) -> str:
    object_path = _normalize_gcs_object_path(gcs_path)
    parent_path = object_path.rsplit("/", 1)[0] if "/" in object_path else object_path
    return f"{parent_path}/vision-output/{uuid.uuid4().hex}/"


def _read_vision_pdf_output(storage_client, output_prefix: str) -> OcrResult:
    bucket = storage_client.bucket(settings.gcs_bucket_name)
    blobs = sorted(
        bucket.list_blobs(prefix=output_prefix),
        key=lambda blob: blob.name,
    )
    if not blobs:
        raise OcrError("Cloud Vision PDF OCR produced no output")

    text_parts: list[str] = []
    pages: list[dict] = []
    page_number = 1
    for blob in blobs:
        if not blob.name.endswith(".json"):
            continue
        payload = blob.download_as_bytes()
        data = _json_loads(payload)
        for response in data.get("responses", []):
            annotation = response.get("fullTextAnnotation") or {}
            page_text = annotation.get("text") or ""
            if page_text.strip():
                text_parts.append(page_text)
            annotation_pages = annotation.get("pages") or [{}]
            for page in annotation_pages:
                pages.append(
                    {
                        "page_number": page_number,
                        "confidence": _json_page_confidence(page),
                    }
                )
                page_number += 1

    if not pages:
        pages = [{"page_number": 1, "confidence": 0.0}]
    return OcrResult(text="\n".join(text_parts).strip(), pages=pages)


def _json_loads(payload: bytes) -> dict:
    import json

    return json.loads(payload.decode("utf-8"))


def _json_page_confidence(page: dict) -> float:
    confidences = []
    for block in page.get("blocks", []) or []:
        for paragraph in block.get("paragraphs", []) or []:
            confidence = paragraph.get("confidence")
            if confidence is not None:
                confidences.append(float(confidence))
    if not confidences:
        return 1.0
    return round(sum(confidences) / len(confidences), 4)


def _delete_vision_output_prefix(output_prefix: str) -> None:
    try:
        from google.cloud import storage as gcs_storage  # type: ignore

        bucket = gcs_storage.Client().bucket(settings.gcs_bucket_name)
        for blob in bucket.list_blobs(prefix=output_prefix):
            blob.delete()
    except Exception as exc:
        logger.warning(
            "OCR Vision output cleanup failed: %s",
            exc,
            extra={
                "gcs_path": output_prefix,
                "error_class": type(exc).__name__,
                "step": "ocr_cleanup",
            },
        )


def _ocr_image(client, gcs_path: str) -> OcrResult:
    """OCR a single image via Cloud Vision."""
    from google.cloud import vision  # type: ignore

    image = vision.Image(source=vision.ImageSource(gcs_image_uri=_gcs_uri(gcs_path)))
    response = client.document_text_detection(image=image)

    if response.error.message:
        raise OcrError(f"Cloud Vision error: {response.error.message}")

    full_text = response.full_text_annotation.text or ""
    # Cloud Vision does not return per-page confidence for single images
    pages = [{"page_number": 1, "confidence": 1.0}]

    if response.full_text_annotation.pages:
        pages = [
            {
                "page_number": i + 1,
                "confidence": _page_confidence(page),
            }
            for i, page in enumerate(response.full_text_annotation.pages)
        ]

    return OcrResult(text=full_text, pages=pages)


def _ocr_pdf(client, gcs_path: str) -> OcrResult:
    """OCR a PDF via Cloud Vision async document text detection."""
    from google.cloud import vision  # type: ignore

    # For PDF, use the synchronous single-file approach (up to 5 pages)
    gcs_uri = _gcs_uri(gcs_path)
    image = vision.Image(source=vision.ImageSource(gcs_image_uri=gcs_uri))
    response = client.document_text_detection(image=image)

    if response.error.message:
        raise OcrError(f"Cloud Vision error: {response.error.message}")

    full_text = response.full_text_annotation.text or ""
    pages = []
    for i, page in enumerate(response.full_text_annotation.pages):
        pages.append({
            "page_number": i + 1,
            "confidence": _page_confidence(page),
        })

    if not pages:
        pages = [{"page_number": 1, "confidence": 0.0}]

    return OcrResult(text=full_text, pages=pages)


def _page_confidence(page) -> float:
    """Compute average block confidence for a Vision API page."""
    confidences = []
    for block in getattr(page, "blocks", []):
        for paragraph in getattr(block, "paragraphs", []):
            if paragraph.confidence:
                confidences.append(paragraph.confidence)
    if not confidences:
        return 1.0
    return round(sum(confidences) / len(confidences), 4)
