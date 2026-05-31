"""Provider diagnostics for document processing dependencies.

These helpers return operator-facing reason codes only. They must never include
API keys, tokens, OCR text, chunk text, or source document content.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Optional

from app.core.config import settings


@dataclass(frozen=True)
class ProviderDiagnostic:
    provider: str
    reason_code: str
    detail: str


def google_credentials_diagnostic() -> Optional[ProviderDiagnostic]:
    credentials_path = settings.google_application_credentials.strip()
    if not credentials_path:
        return ProviderDiagnostic(
            provider="google",
            reason_code="google_credentials_missing",
            detail="GOOGLE_APPLICATION_CREDENTIALS is not configured.",
        )
    if not os.path.exists(credentials_path):
        return ProviderDiagnostic(
            provider="google",
            reason_code="google_credentials_file_missing",
            detail="GOOGLE_APPLICATION_CREDENTIALS points to a missing file.",
        )
    return None


def vision_exception_diagnostic(exc: Exception) -> Optional[ProviderDiagnostic]:
    google_diag = google_credentials_diagnostic()
    if google_diag is not None:
        return google_diag

    try:
        from google.api_core import exceptions as google_exceptions  # type: ignore
    except ImportError:
        google_exceptions = None

    if google_exceptions is not None and isinstance(
        exc,
        (
            google_exceptions.Forbidden,
            google_exceptions.PermissionDenied,
        ),
    ):
        return ProviderDiagnostic(
            provider="vision",
            reason_code="vision_api_unavailable",
            detail=(
                "Cloud Vision OCR is unavailable. Enable vision.googleapis.com "
                "for GCP_PROJECT_ID and grant the service account Vision/GCS access."
            ),
        )
    if google_exceptions is not None and isinstance(
        exc,
        (
            google_exceptions.ServiceUnavailable,
            google_exceptions.DeadlineExceeded,
        ),
    ):
        return ProviderDiagnostic(
            provider="vision",
            reason_code="vision_temporarily_unavailable",
            detail="Cloud Vision OCR is temporarily unavailable.",
        )
    if google_exceptions is not None and isinstance(exc, google_exceptions.Unauthenticated):
        return ProviderDiagnostic(
            provider="vision",
            reason_code="vision_auth_failed",
            detail="Cloud Vision rejected the configured Google credentials.",
        )
    return None


def openai_config_diagnostic() -> Optional[ProviderDiagnostic]:
    if not settings.openai_api_key.strip():
        return ProviderDiagnostic(
            provider="openai",
            reason_code="openai_api_key_missing",
            detail="OPENAI_API_KEY is not configured.",
        )
    return None


def qdrant_config_diagnostic() -> Optional[ProviderDiagnostic]:
    if not settings.qdrant_url.strip():
        return ProviderDiagnostic(
            provider="qdrant",
            reason_code="qdrant_url_missing",
            detail="QDRANT_URL is not configured.",
        )
    return None


def diagnostic_extra(diagnostic: Optional[ProviderDiagnostic]) -> dict:
    if diagnostic is None:
        return {}
    return {
        "provider": diagnostic.provider,
        "provider_reason_code": diagnostic.reason_code,
        "provider_detail": diagnostic.detail,
    }
