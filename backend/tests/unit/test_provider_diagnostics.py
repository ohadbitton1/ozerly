from google.api_core import exceptions as google_exceptions


def test_google_credentials_diagnostic_reports_missing_file(monkeypatch):
    from app.core.config import settings
    from app.core.provider_diagnostics import google_credentials_diagnostic

    monkeypatch.setattr(settings, "google_application_credentials", "missing-service-account.json")

    diagnostic = google_credentials_diagnostic()

    assert diagnostic is not None
    assert diagnostic.provider == "google"
    assert diagnostic.reason_code == "google_credentials_file_missing"


def test_vision_permission_diagnostic_mentions_enable_api(monkeypatch, tmp_path):
    from app.core.config import settings
    from app.core.provider_diagnostics import vision_exception_diagnostic

    credentials = tmp_path / "service-account.json"
    credentials.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(settings, "google_application_credentials", str(credentials))

    diagnostic = vision_exception_diagnostic(
        google_exceptions.PermissionDenied("Cloud Vision API disabled")
    )

    assert diagnostic is not None
    assert diagnostic.provider == "vision"
    assert diagnostic.reason_code == "vision_api_unavailable"
    assert "vision.googleapis.com" in diagnostic.detail


def test_openai_config_diagnostic_reports_missing_key(monkeypatch):
    from app.core.config import settings
    from app.core.provider_diagnostics import openai_config_diagnostic

    monkeypatch.setattr(settings, "openai_api_key", "")

    diagnostic = openai_config_diagnostic()

    assert diagnostic is not None
    assert diagnostic.provider == "openai"
    assert diagnostic.reason_code == "openai_api_key_missing"
