import uuid
from datetime import datetime, date
from typing import Optional, List, Dict, Any

from sqlmodel import SQLModel, Field, Column
from sqlalchemy import JSON, Date, DateTime, Float, text, String, Text
from sqlalchemy.dialects.postgresql import UUID as PG_UUID

# ---------------------------------------------------------------------------
# Phase 2 enum constants — stored as plain strings in the DB (not SQL enums)
# so that adding new statuses never requires a migration.
# ---------------------------------------------------------------------------

PROCESSING_STATUSES = {
    "pending_upload",
    "uploading",
    "queued",
    "reading_text",
    "extracting_info",
    "ready",
    "needs_replacement",
    "processing_longer_than_expected",
    "deleted",
}

DOCUMENT_CATEGORIES = {
    "contracts",
    "bills",
    "warranties",
    "insurance",
    "receipts",
    "subscriptions",
    "manuals",
    "other",
}

# Supported upload content types — used by documents_service for validation.
SUPPORTED_CONTENT_TYPES_LIST = ["application/pdf", "image/jpeg", "image/png"]


class User(SQLModel, table=True):
    __tablename__ = "users"

    id: str = Field(primary_key=True)  # Firebase UID — not a generated UUID
    email: str = Field(unique=True, index=True)
    created_at: datetime = Field(
        default_factory=datetime.utcnow,
        sa_column=Column(DateTime(timezone=True), server_default=text("NOW()")),
    )
    updated_at: datetime = Field(
        default_factory=datetime.utcnow,
        sa_column=Column(DateTime(timezone=True), server_default=text("NOW()"), onupdate=datetime.utcnow),
    )
    deleted_at: Optional[datetime] = Field(
        default=None,
        sa_column=Column(DateTime(timezone=True), nullable=True),
    )
    # Nullable: when KMS provisioning is disabled (settings.kms_enabled=False,
    # e.g. local UAT where the Cloud KMS API is not enabled) the user row is
    # created without a key. Production must run with kms_enabled=True.
    kms_key_name: Optional[str] = Field(
        default=None,
        sa_column=Column(String(), nullable=True),
    )
    vault_version: int = Field(default=0)  # Incremented per upload/delete for cache invalidation

    # Phase 4 — user-local timezone for proactive notification scheduling (D-07/§Time-Zone Handling)
    timezone: str = Field(
        default="UTC",
        sa_column=Column(String(), nullable=False, server_default="UTC"),
    )


class DeletionAuditLog(SQLModel, table=True):
    __tablename__ = "deletion_audit_log"

    id: uuid.UUID = Field(
        default_factory=uuid.uuid4,
        sa_column=Column(PG_UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")),
    )
    entity_type: str  # "document" | "account"
    entity_id: str    # document_id or user_id
    user_id: str = Field(index=True)
    deleted_at: datetime = Field(
        sa_column=Column(DateTime(timezone=True), server_default=text("NOW()"), nullable=False),
    )
    deleted_by: str  # "user_request" | "admin" | "account_deletion"
    pre_deletion_embedding_count: int
    storage_paths_deleted: List[str] = Field(
        sa_column=Column(JSON, nullable=False),
    )
    kms_key_destroyed: bool = Field(default=False)
    audit_hash: str  # SHA-256 hex of (entity_id + user_id + deleted_at + storage_paths_deleted)


class Document(SQLModel, table=True):
    """Full Phase 2 document schema. Table name preserved from Phase 1 for
    deletion_service.py cascade compatibility."""
    __tablename__ = "documents"

    id: str = Field(primary_key=True)
    user_id: str = Field(index=True)

    # Display and file identity
    display_name: str = Field(default="")
    original_filename: str = Field(default="")
    content_type: str = Field(default="")  # e.g. "application/pdf", "image/jpeg"
    file_extension: str = Field(default="pdf")  # e.g. "pdf", "jpg", "png"

    # GCS locations
    gcs_path: Optional[str] = Field(default=None)           # set on upload-complete
    thumbnail_gcs_path: Optional[str] = Field(default=None) # set after OCR/processing

    # Classification
    document_category: Optional[str] = Field(
        default=None,
        sa_column=Column(String, nullable=True),
    )  # one of DOCUMENT_CATEGORIES

    # Processing lifecycle
    processing_status: str = Field(
        default="pending_upload",
        sa_column=Column(String, nullable=False, server_default="pending_upload"),
    )  # one of PROCESSING_STATUSES
    status_detail: Optional[str] = Field(default=None)  # human-readable extra detail

    # Extracted confidence summary — JSON dict mapping field_name -> confidence float
    field_confidence_summary: Optional[Dict[str, Any]] = Field(
        default=None,
        sa_column=Column(JSON, nullable=True),
    )

    # Timestamps
    created_at: datetime = Field(
        default_factory=datetime.utcnow,
        sa_column=Column(DateTime(timezone=True), server_default=text("NOW()")),
    )
    updated_at: datetime = Field(
        default_factory=datetime.utcnow,
        sa_column=Column(DateTime(timezone=True), server_default=text("NOW()"), onupdate=datetime.utcnow),
    )
    deleted_at: Optional[datetime] = Field(
        default=None,
        sa_column=Column(DateTime(timezone=True), nullable=True),
    )

    # Replacement linkage — when a document is replaced, this points to the new doc row
    replaced_by_document_id: Optional[str] = Field(default=None)


class Chunk(SQLModel, table=True):
    """Full Phase 2 chunk schema. Table name preserved for deletion_service compatibility."""
    __tablename__ = "chunks"

    id: uuid.UUID = Field(
        default_factory=uuid.uuid4,
        sa_column=Column(PG_UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")),
    )
    document_id: str = Field(index=True)
    user_id: str = Field(index=True)

    # Phase 2 content fields
    text: Optional[str] = Field(default=None)          # OCR/extracted text for this chunk
    page_number: Optional[int] = Field(default=None)   # source page (1-indexed), None for non-PDF
    ocr_confidence: Optional[float] = Field(default=None)  # Cloud Vision confidence 0.0–1.0
    embedding_model: Optional[str] = Field(default=None)   # e.g. "text-embedding-3-small"
    qdrant_point_id: Optional[str] = Field(default=None)   # UUID of the Qdrant point for deletion


class EntityCard(SQLModel, table=True):
    """Full Phase 2 entity card schema. Table name preserved for deletion_service compatibility."""
    __tablename__ = "entity_cards"

    id: uuid.UUID = Field(
        default_factory=uuid.uuid4,
        sa_column=Column(PG_UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")),
    )
    document_id: str = Field(index=True)
    user_id: str = Field(index=True)

    # Phase 2 content fields
    fields_json: Optional[Dict[str, Any]] = Field(
        default=None,
        sa_column=Column(JSON, nullable=True),
    )  # extracted key-value pairs with confidence
    card_version: int = Field(default=1)  # incremented on re-extraction/replacement


class SessionPassage(SQLModel, table=True):
    __tablename__ = "session_passages"

    id: uuid.UUID = Field(
        default_factory=uuid.uuid4,
        sa_column=Column(PG_UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")),
    )
    document_id: str = Field(index=True)
    user_id: str = Field(index=True)


class QASession(SQLModel, table=True):
    """Append-only Q&A session audit log. NEVER UPDATE OR DELETE rows (OPS-01, D-12)."""

    __tablename__ = "qa_sessions"

    id: uuid.UUID = Field(
        default_factory=uuid.uuid4,
        sa_column=Column(PG_UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")),
    )
    session_id: str = Field(index=True)
    user_id: str = Field(index=True)
    query: str = Field(sa_column=Column(Text, nullable=False))
    retrieved_passage_ids: List[str] = Field(
        sa_column=Column(JSON, nullable=False),
    )
    answer_text: str = Field(sa_column=Column(Text, nullable=False))
    model_version: str
    prompt_version: str
    confidence_flag: bool = Field(default=False)
    warning_state: str = Field(default="none")  # none | high_stakes | low_confidence
    ocr_confidence_min: Optional[float] = Field(default=None)
    from_cache: bool = Field(default=False)

    # Phase 3 quality-ops follow-up: scope, evidence validation, answerability,
    # and response state for incident reconstruction.
    scoped_document_id: Optional[str] = Field(
        default=None,
        sa_column=Column(String, nullable=True, index=True),
    )
    validated_passage_ids: Optional[List[str]] = Field(
        default=None,
        sa_column=Column(JSON, nullable=True),
    )
    answerability: str = Field(default="answerable")  # answerable | partially_answerable | not_answerable
    response_state: str = Field(default="success")    # success | no_result | partial_result | technical_unavailable | validation_error
    intent: Optional[str] = Field(default=None)

    created_at: datetime = Field(
        default_factory=datetime.utcnow,
        sa_column=Column(DateTime(timezone=True), server_default=text("NOW()")),
    )


class ConfidenceThreshold(SQLModel, table=True):
    """Operator-configurable confidence thresholds per document category (OPS-03, D-13)."""

    __tablename__ = "confidence_thresholds"

    id: uuid.UUID = Field(
        default_factory=uuid.uuid4,
        sa_column=Column(PG_UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")),
    )
    category: str  # insurance | legal | financial | default
    query_type: Optional[str] = Field(default=None)
    low_threshold: float = Field(default=0.4)
    high_threshold: float = Field(default=0.75)


class QAIncident(SQLModel, table=True):
    """Operator-created incident log for Q&A quality events (OPS-04, D-14)."""

    __tablename__ = "qa_incidents"

    incident_id: uuid.UUID = Field(
        default_factory=uuid.uuid4,
        sa_column=Column(PG_UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")),
    )
    session_id: Optional[str] = Field(default=None, index=True)  # FK reference to qa_sessions.session_id
    category: str
    description: str = Field(sa_column=Column(Text, nullable=False))
    severity: str  # low | medium | high | critical
    created_by: str
    created_at: datetime = Field(
        default_factory=datetime.utcnow,
        sa_column=Column(DateTime(timezone=True), server_default=text("NOW()")),
    )


# ---------------------------------------------------------------------------
# Phase 4 — proactive intelligence, notifications, and actions
# Five new tables: obligations, notification_schedules, fcm_devices,
# action_drafts (optional persistence), notification_audit (append-only).
# ---------------------------------------------------------------------------


class Obligation(SQLModel, table=True):
    """Per-(document, obligation_type) derived row produced by the proactive scan.

    One row per (document_id, obligation_type) — re-derived on every scan, upserted
    by the natural key. The Phase 4 deletion cascade (deletion_service step 7b)
    deletes rows for a given document_id.
    """

    __tablename__ = "obligations"

    id: uuid.UUID = Field(
        default_factory=uuid.uuid4,
        sa_column=Column(PG_UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")),
    )
    user_id: str = Field(index=True)
    document_id: str = Field(index=True)
    obligation_type: str  # lease_notice | lease_expiry | warranty_expiry | insurance_renewal |
                          # subscription_renewal | payment_due | cancellation_window |
                          # processing_complete | raw_date_uncertain
    source_field_name: str
    source_field_value: str
    source_page_number: Optional[int] = Field(default=None)
    base_date: Optional[date] = Field(
        default=None,
        sa_column=Column(Date(), nullable=True),
    )
    rule_applied: str
    rule_explanation: str
    calculated_deadline: Optional[date] = Field(
        default=None,
        sa_column=Column(Date(), nullable=True),
    )
    display_date: date = Field(sa_column=Column(Date(), nullable=False))
    confidence: str  # high | medium | low | uncertain
    action_prompt: str
    urgency_rank: float = Field(sa_column=Column(Float(), nullable=False))
    is_dismissed: bool = Field(default=False)
    last_seen_in_app_at: Optional[datetime] = Field(
        default=None,
        sa_column=Column(DateTime(timezone=True), nullable=True),
    )
    created_at: datetime = Field(
        default_factory=datetime.utcnow,
        sa_column=Column(DateTime(timezone=True), server_default=text("NOW()")),
    )
    updated_at: datetime = Field(
        default_factory=datetime.utcnow,
        sa_column=Column(DateTime(timezone=True), server_default=text("NOW()"), onupdate=datetime.utcnow),
    )
    deleted_at: Optional[datetime] = Field(
        default=None,
        sa_column=Column(DateTime(timezone=True), nullable=True),
    )


class NotificationSchedule(SQLModel, table=True):
    """One row per (obligation, reminder_offset) — the 30/7/1 cadence (D-07) plus
    immediate processing-complete events. Snapshot of the FCM data payload is frozen
    at schedule creation so re-scans do not alter pending pushes.
    """

    __tablename__ = "notification_schedules"

    id: uuid.UUID = Field(
        default_factory=uuid.uuid4,
        sa_column=Column(PG_UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")),
    )
    user_id: str = Field(index=True)
    obligation_id: Optional[uuid.UUID] = Field(
        default=None,
        sa_column=Column(PG_UUID(as_uuid=True), nullable=True),
    )
    document_id: str = Field(index=True)
    event_type: str  # document_processed | deadline_30d | deadline_7d | deadline_1d
    scheduled_for: datetime = Field(
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )
    dispatched_at: Optional[datetime] = Field(
        default=None,
        sa_column=Column(DateTime(timezone=True), nullable=True),
    )
    dispatch_status: str = Field(default="pending")  # pending | dispatched | suppressed | failed
    suppressed_reason: Optional[str] = Field(default=None)
    payload_snapshot: Dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSON, nullable=False),
    )
    created_at: datetime = Field(
        default_factory=datetime.utcnow,
        sa_column=Column(DateTime(timezone=True), server_default=text("NOW()")),
    )
    updated_at: datetime = Field(
        default_factory=datetime.utcnow,
        sa_column=Column(DateTime(timezone=True), server_default=text("NOW()"), onupdate=datetime.utcnow),
    )


class FcmDevice(SQLModel, table=True):
    """Registered FCM device tokens per user. User-scoped — cascaded only on
    account deletion (NOT on per-document delete).
    """

    __tablename__ = "fcm_devices"

    id: uuid.UUID = Field(
        default_factory=uuid.uuid4,
        sa_column=Column(PG_UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")),
    )
    user_id: str = Field(index=True)
    fcm_token: str
    device_label: Optional[str] = Field(default=None)
    os: str = Field(default="android")
    app_version: Optional[str] = Field(default=None)
    last_registered_at: datetime = Field(
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )
    notification_permission_granted: bool = Field(default=False)
    revoked_at: Optional[datetime] = Field(
        default=None,
        sa_column=Column(DateTime(timezone=True), nullable=True),
    )


class ActionDraft(SQLModel, table=True):
    """Optional persistence of grounded action drafts (email/letter/cancellation/
    summary/calendar). Default flow is discard-on-close; rows are written only on
    explicit "Save draft" opt-in. Cascade-deleted on document deletion (step 7c).
    """

    __tablename__ = "action_drafts"

    id: uuid.UUID = Field(
        default_factory=uuid.uuid4,
        sa_column=Column(PG_UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")),
    )
    user_id: str = Field(index=True)
    document_id: str = Field(index=True)
    obligation_id: Optional[uuid.UUID] = Field(
        default=None,
        sa_column=Column(PG_UUID(as_uuid=True), nullable=True),
    )
    action_type: str  # email | letter | cancellation | summary | calendar
    generated_text: str = Field(sa_column=Column(Text, nullable=False))
    supporting_chunk_ids: List[str] = Field(
        default_factory=list,
        sa_column=Column(JSON, nullable=False),
    )
    model_version: str
    prompt_version: str
    created_at: datetime = Field(
        default_factory=datetime.utcnow,
        sa_column=Column(DateTime(timezone=True), server_default=text("NOW()")),
    )
    deleted_at: Optional[datetime] = Field(
        default=None,
        sa_column=Column(DateTime(timezone=True), nullable=True),
    )


class NotificationAudit(SQLModel, table=True):
    """Append-only notification dispatch audit. NEVER UPDATE OR DELETE rows.
    Mirrors the Phase 3 qa_sessions audit precedent — no `deleted_at`, no `updated_at`,
    only an immutable `created_at` timestamp.
    """

    __tablename__ = "notification_audit"

    id: uuid.UUID = Field(
        default_factory=uuid.uuid4,
        sa_column=Column(PG_UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")),
    )
    user_id: str = Field(index=True)
    notification_schedule_id: Optional[uuid.UUID] = Field(
        default=None,
        sa_column=Column(PG_UUID(as_uuid=True), nullable=True),
    )
    event_type: str
    outcome: str  # dispatched | dispatch_failed | fcm_unregistered | suppressed
    fcm_message_id: Optional[str] = Field(default=None)
    error_class: Optional[str] = Field(default=None)
    document_id: Optional[str] = Field(default=None)
    deep_link: str
    created_at: datetime = Field(
        default_factory=datetime.utcnow,
        sa_column=Column(DateTime(timezone=True), server_default=text("NOW()")),
    )
