from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class UserResponse(BaseModel):
    id: str
    email: str
    created_at: datetime
    vault_version: int


class ApiResponse(BaseModel):
    data: dict
    meta: dict


# ---------------------------------------------------------------------------
# Phase 2: Document response models
# All fields snake_case — never camelCase (AGENTS.md constraint).
# ---------------------------------------------------------------------------

class DocumentResponse(BaseModel):
    """Summary view of a document — used in the vault list endpoint."""
    document_id: str
    user_id: str
    display_name: str
    original_filename: str
    content_type: str
    file_extension: str
    document_category: Optional[str]
    processing_status: str
    status_detail: Optional[str]
    created_at: datetime
    updated_at: datetime


class ExtractedFieldResponse(BaseModel):
    field_name: str
    field_value: str
    confidence_score: float


class DocumentPageTextResponse(BaseModel):
    """OCR text for one page of the source document.

    Used by the Original tab as a fallback when inline PDF rendering or
    signed download URLs are unavailable (Issue A — UAT follow-up).
    """
    page_number: int
    text: str


class DocumentDetailResponse(BaseModel):
    """Full detail view of a document — used in the detail endpoint.

    Includes extracted entity card fields and confidence summary.
    Card/Original tab pattern per D-10: clients default to card tab.
    """
    document_id: str
    user_id: str
    display_name: str
    original_filename: str
    content_type: str
    file_extension: str
    document_category: Optional[str]
    processing_status: str
    status_detail: Optional[str]
    gcs_path: Optional[str]
    thumbnail_gcs_path: Optional[str]
    original_download_url: Optional[str] = None
    field_confidence_summary: Optional[Dict[str, Any]]
    extracted_fields: List[ExtractedFieldResponse] = Field(default_factory=list)
    no_fields_reason: Optional[str] = None
    chunk_count: int = 0
    text_available: bool = False
    pages: List[DocumentPageTextResponse] = Field(default_factory=list)
    replaced_by_document_id: Optional[str]
    created_at: datetime
    updated_at: datetime


class DocumentStatusResponse(BaseModel):
    """Lightweight status-only response for polling the processing state."""
    document_id: str
    processing_status: str
    status_detail: Optional[str]
    updated_at: datetime


class DocumentUploadSessionResponse(BaseModel):
    """Response for POST /api/v1/documents/upload-session.

    T-02-07: signed_url is a short-lived signed PUT URL (15 min TTL).
    """
    document_id: str
    signed_url: str
    expires_in_seconds: int
    processing_status: str


class DocumentListResponse(BaseModel):
    """Paginated envelope for GET /api/v1/documents."""
    data: List[DocumentResponse]
    meta: Dict[str, Any]
