from typing import Optional
from pydantic import BaseModel


class UserCreateRequest(BaseModel):
    email: str  # Echo back for confirmation; actual source of truth is Firebase JWT


# ---------------------------------------------------------------------------
# Phase 2: Document request models
# All fields snake_case — never camelCase (AGENTS.md constraint).
# UID is NEVER accepted from request body; always from Depends(get_current_uid).
# ---------------------------------------------------------------------------

class DocumentUploadCreateRequest(BaseModel):
    """Body for POST /api/v1/documents/upload-session.

    T-02-01: user_id is explicitly absent — owner comes from Firebase token only.
    T-02-02: content_type is validated against SUPPORTED_CONTENT_TYPES in the service.
    T-02-08: file size is validated against settings.max_upload_bytes in the service.
    """
    display_name: str
    content_type: str   # must be one of: application/pdf, image/jpeg, image/png
    original_filename: Optional[str] = None  # derived from display_name if absent
    hint_category: Optional[str] = None      # client-supplied category hint
    file_size_bytes: Optional[int] = None    # accepted but enforcement is GCS-side


class DocumentUploadCompleteRequest(BaseModel):
    """Body for POST /api/v1/documents/{document_id}/upload-complete.

    Signals that the GCS PUT to the signed URL has finished successfully.
    The backend transitions status to 'queued' and enqueues processing.
    """
    gcs_path: str  # the GCS object path that was written — confirmed by client


class DocumentReplaceRequest(BaseModel):
    """Body for POST /api/v1/documents/{document_id}/replace.

    Initiates a replacement upload for an existing document.
    Preserves the visible document_id (PROC-05).
    """
    content_type: str   # must be one of: application/pdf, image/jpeg, image/png
    original_filename: str
    display_name: Optional[str] = None  # if None, keep existing display_name
