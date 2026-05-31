from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    firebase_project_id: str = ""
    google_application_credentials: str = ""
    postgres_url: str = "postgresql+asyncpg://ozerly:ozerly_dev@localhost:5432/ozerly_dev"
    gcs_bucket_name: str = "ozerly-documents-dev"
    gcp_project_id: str = ""
    gcp_location: str = "us-central1"
    kms_key_ring_id: str = "ozerly-users"
    # When False, user provisioning skips Cloud KMS key creation and stores a
    # null kms_key_name. Defaults True (production-safe); set KMS_ENABLED=false
    # in environments where the Cloud KMS API is not enabled (e.g. local UAT).
    kms_enabled: bool = True
    qdrant_url: str = "http://localhost:6333"
    qdrant_api_key: str = ""
    redis_url: str = "redis://localhost:6379/0"
    admin_token: str = ""

    @field_validator("admin_token")
    @classmethod
    def admin_token_must_be_set(cls, v: str) -> str:
        if not v or v == "changeme-admin-token":
            raise ValueError(
                "ADMIN_TOKEN must be set to a strong secret. "
                "Do not use the default value in production."
            )
        return v

    low_confidence_threshold_default: float = 0.4
    high_confidence_floor: float = 0.75
    high_stakes_ocr_floor: float = 0.55

    # Phase 2: ingestion, processing, and vault configuration
    cloud_tasks_queue_name: str = ""
    cloud_tasks_worker_url: str = ""
    cloud_tasks_service_account_email: str = ""
    openai_api_key: str = ""
    max_upload_bytes: int = 26214400  # 25 MiB
    signed_url_ttl_minutes: int = 15
    processing_sla_seconds: int = 30

    # Phase 3 follow-up: audit + schema sanity
    audit_strict_mode: bool = False
    startup_schema_check: bool = True


settings = Settings()
