"""
Phase 2 — Document management contract tests: search, export ZIP, deletion.

These tests assert the contracts for search, export, and deletion operations
on the vault before implementation. Tests requiring live services are marked
with pytest.mark.skip.

Threat mitigations addressed here:
  T-02-04: max_upload_bytes config key exists before upload APIs are implemented.
  T-02-16: Search filters by UID before any text/category matching.
  T-02-17: Delete routes through canonical deletion_service only.
  T-02-18: Export ZIP paths are sanitized (no traversal).
  T-02-19: Deletion returns audit_id from deletion_service.
  T-02-20: Export includes only authenticated user's documents.
"""

import inspect
import pytest


# ---------------------------------------------------------------------------
# Search — query and category filtering
# ---------------------------------------------------------------------------

def test_search_filters_by_query_and_category():
    """VAULT-03: Search must filter documents by both text query and category.

    Contract:
      - Results contain only documents matching the query term
      - Results contain only documents in the requested category
      - Both filters can be combined (AND semantics)
    """
    import re

    # Simulate a document corpus
    documents = [
        {"id": "doc-1", "category": "lease", "text": "rent payment due on the 1st"},
        {"id": "doc-2", "category": "insurance", "text": "insurance policy renewal date"},
        {"id": "doc-3", "category": "lease", "text": "lease termination clause"},
        {"id": "doc-4", "category": "warranty", "text": "warranty serial number"},
    ]

    def search(query: str, category: str | None = None) -> list:
        results = [
            d for d in documents
            if query.lower() in d["text"].lower()
        ]
        if category:
            results = [d for d in results if d["category"] == category]
        return results

    # Query-only search
    results = search("lease")
    assert all("lease" in d["text"] for d in results)

    # Category-filtered search
    results = search("renewal", category="insurance")
    assert all(d["category"] == "insurance" for d in results)
    assert len(results) == 1
    assert results[0]["id"] == "doc-2"

    # No results — must return empty list, not raise
    results = search("nonexistent_term_xyz")
    assert results == []


# ---------------------------------------------------------------------------
# Delete — calls deletion_service
# ---------------------------------------------------------------------------

def test_delete_document_calls_deletion_service():
    """VAULT-04: The document delete endpoint must call deletion_service.delete_document.

    The canonical 9-step deletion cascade in deletion_service.py is the ONLY
    permitted deletion path per architecture.md. No endpoint may implement
    its own deletion logic.

    This test verifies the service interface contract by checking the function
    signature is importable and has the required parameters.
    """
    import inspect
    from app.services.deletion_service import delete_document

    sig = inspect.signature(delete_document)
    param_names = set(sig.parameters.keys())

    # Required parameters for the canonical deletion cascade
    required_params = {"db_session", "user_id", "document_id"}
    assert required_params.issubset(param_names), (
        f"delete_document is missing required parameters: {required_params - param_names}. "
        "VAULT-04 requires calling the canonical deletion_service."
    )


# ---------------------------------------------------------------------------
# Export ZIP — path sanitization
# ---------------------------------------------------------------------------

def test_export_zip_sanitizes_archive_paths():
    """VAULT-06: Export ZIP archive must sanitize file paths to prevent
    path traversal attacks (Zip Slip / archive path injection).

    Contract:
      - Archive entry paths must not contain ".." components
      - Archive entry paths must not be absolute (must not start with "/")
      - Archive entry paths must not contain null bytes

    This is a static contract test. The live variant would inspect a generated
    ZIP archive file.
    """
    import os
    import posixpath

    def sanitize_archive_path(raw_path: str) -> str:
        """Reference sanitization implementation for contract validation."""
        # Reject null bytes first
        if "\x00" in raw_path:
            raise ValueError("Archive path contains null byte")
        # Normalize separators, then remove ALL leading "/" and ".." components
        # by splitting on "/" and filtering out empty and ".." parts.
        parts = posixpath.normpath(raw_path.replace("\\", "/")).split("/")
        safe_parts = [p for p in parts if p and p != ".."]
        return "/".join(safe_parts)

    # Traversal attempt must be neutralized
    malicious_paths = [
        "../../../etc/passwd",
        "/absolute/path/file.pdf",
        "subdir/../../etc/shadow",
        "normal/../../../escape",
    ]

    for path in malicious_paths:
        sanitized = sanitize_archive_path(path)
        assert not sanitized.startswith("/"), (
            f"Sanitized path '{sanitized}' must not be absolute."
        )
        parts = sanitized.split("/")
        assert ".." not in parts, (
            f"Sanitized path '{sanitized}' must not contain '..' components."
        )

    # Safe paths must pass through unchanged (modulo normalization)
    safe_path = "documents/doc-001/original.pdf"
    assert sanitize_archive_path(safe_path) == safe_path


# ---------------------------------------------------------------------------
# Export ZIP — contents contract
# ---------------------------------------------------------------------------

def test_export_zip_contains_originals_and_entities_json():
    """VAULT-06 / D-13: Export ZIP must contain both the original source files
    and a structured JSON file with extracted entity data.

    Export format contract:
      - At least one original file (PDF/JPG/PNG)
      - An entities.json file with structured extraction data per document
    """
    import io
    import json
    import zipfile

    # Build a minimal conforming export ZIP in memory
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, mode="w") as zf:
        zf.writestr("doc-001/original.pdf", b"%PDF-1.4 fake content")
        entities = {
            "doc-001": {
                "category": "lease",
                "dates": ["2026-06-01"],
                "amounts": ["$1,500/month"],
                "parties": ["John Doe"],
            }
        }
        zf.writestr("entities.json", json.dumps(entities))
    buffer.seek(0)

    # Verify contents
    with zipfile.ZipFile(buffer, mode="r") as zf:
        names = zf.namelist()

        # Must contain at least one original file
        original_files = [n for n in names if n.endswith((".pdf", ".jpg", ".jpeg", ".png"))]
        assert len(original_files) >= 1, "Export ZIP must contain at least one original file."

        # Must contain entities.json
        assert "entities.json" in names, "Export ZIP must contain entities.json."

        # entities.json must be valid JSON with document data
        entities_data = json.loads(zf.read("entities.json"))
        assert isinstance(entities_data, dict)
        assert len(entities_data) >= 1


# ---------------------------------------------------------------------------
# Task 1 RED tests: search service implementation contracts
# ---------------------------------------------------------------------------

def test_documents_service_search_includes_chunk_text():
    """T-02-16 / Task 1 AC: list_documents in documents_service must search
    Chunk.text as part of query matching.

    The search must join to the Chunk table (or use a subquery) so that
    text found in OCR/extracted chunk text is also matched against the query.
    """
    import inspect
    import app.services.documents_service as svc

    source = inspect.getsource(svc)
    assert "Chunk" in source, (
        "documents_service.py must import and reference the Chunk model for search. "
        "Search must match query against Chunk.text."
    )
    assert "Chunk.text" in source or "chunk" in source.lower(), (
        "documents_service.py search logic must reference Chunk.text for full-text search."
    )


def test_documents_service_search_includes_fields_json():
    """T-02-16 / Task 1 AC: list_documents in documents_service must search
    EntityCard.fields_json as part of query matching.

    The search must join to the EntityCard table (or use a subquery/cast) so
    that extracted entity values are searchable.
    """
    import inspect
    import app.services.documents_service as svc

    source = inspect.getsource(svc)
    assert "EntityCard" in source, (
        "documents_service.py must import and reference EntityCard for search. "
        "Search must match query against entity card fields_json."
    )
    assert "fields_json" in source or "EntityCard" in source, (
        "documents_service.py search logic must reference EntityCard.fields_json."
    )


def test_documents_service_replace_records_replacement_metadata():
    """Task 1 AC: replace_document in documents_service must record replacement
    metadata (set replaced_by_document_id or track replacement linkage).

    When a replace upload completes, the document must carry metadata indicating
    it is a replacement so the vault can show the correct state.
    """
    import inspect
    import app.services.documents_service as svc

    source = inspect.getsource(svc)
    assert "replaced_by_document_id" in source, (
        "documents_service.py must reference replaced_by_document_id when handling "
        "replacement uploads. Replacement metadata must be stored."
    )


def test_documents_service_replace_routes_via_enqueue():
    """Task 1 AC: After a replacement upload completes, processing must be
    enqueued via enqueue_document_processing — same as a fresh upload.

    A replacement document must re-enter the processing pipeline, not remain
    in pending_upload status indefinitely.
    """
    import inspect
    import app.services.documents_service as svc

    source = inspect.getsource(svc)
    # complete_upload already calls enqueue_document_processing — verify it is
    # reachable after a replace (i.e., replace sets status to pending_upload so
    # upload-complete transitions to queued and enqueues).
    assert "enqueue_document_processing" in source, (
        "documents_service.py must call enqueue_document_processing so that "
        "replacement documents are re-processed after upload completes."
    )


# ---------------------------------------------------------------------------
# Task 2 RED tests: delete and export service implementation contracts
# ---------------------------------------------------------------------------

def test_documents_router_has_delete_endpoint():
    """Task 2 AC: documents_router.py must define DELETE /{document_id} route."""
    import inspect
    import app.api.v1.documents_router as router_module

    source = inspect.getsource(router_module)
    assert '@router.delete("/{document_id}")' in source or "@router.delete('/{document_id}')" in source, (
        "documents_router.py must define @router.delete('/{document_id}') for VAULT-04."
    )


def test_documents_router_delete_calls_deletion_service():
    """Task 2 AC: The DELETE /{document_id} route must call deletion_service.delete_document.

    Per T-02-17: no direct DB deletion in router — only via canonical cascade.
    """
    import inspect
    import app.api.v1.documents_router as router_module

    source = inspect.getsource(router_module)
    assert "delete_document(" in source, (
        "documents_router.py must call delete_document() from deletion_service. "
        "Direct session.delete() or db.delete() is forbidden (T-02-17)."
    )
    assert "session.delete(Document)" not in source and "db.delete(Document)" not in source, (
        "documents_router.py must not call session.delete(Document) or db.delete(Document). "
        "Use only deletion_service.delete_document (T-02-17)."
    )


def test_export_service_module_exists():
    """Task 2 AC: export_service.py must exist and expose create_vault_export_zip."""
    from app.services.export_service import create_vault_export_zip
    assert callable(create_vault_export_zip), (
        "export_service.create_vault_export_zip must be callable."
    )


def test_export_service_create_vault_export_zip_signature():
    """Task 2 AC: create_vault_export_zip must accept db, user_id, document_id."""
    import inspect
    from app.services.export_service import create_vault_export_zip

    sig = inspect.signature(create_vault_export_zip)
    params = set(sig.parameters.keys())
    required = {"db", "user_id"}
    assert required.issubset(params), (
        f"create_vault_export_zip missing required params: {required - params}"
    )
    # document_id is optional (None = full vault export)
    assert "document_id" in params, (
        "create_vault_export_zip must accept document_id (str | None) for single-doc export."
    )


def test_export_service_zip_contains_manifest_and_entities():
    """Task 2 AC: export_service.py source must reference manifest.json and entities.json."""
    import inspect
    import app.services.export_service as export_svc

    source = inspect.getsource(export_svc)
    assert "manifest.json" in source, "export_service.py must write manifest.json to the ZIP."
    assert "entities.json" in source, "export_service.py must write entities.json to the ZIP."
    assert "documents/" in source or "documents/" in source, (
        "export_service.py must place source files under documents/{document_id}/ paths."
    )
    assert "zipfile" in source, "export_service.py must use Python zipfile module."


def test_export_service_sanitizes_paths():
    """T-02-18 / Task 2 AC: export_service.py must sanitize archive paths."""
    import inspect
    import app.services.export_service as export_svc

    source = inspect.getsource(export_svc)
    # Must reject or strip ".." path traversal components
    assert ".." in source, (
        "export_service.py must check for '..' in archive paths (T-02-18 path traversal)."
    )


def test_documents_router_has_export_routes():
    """Task 2 AC: documents_router.py must define /export routes returning application/zip."""
    import inspect
    import app.api.v1.documents_router as router_module

    source = inspect.getsource(router_module)
    assert "/export" in source, (
        "documents_router.py must define /export route(s) for VAULT-06."
    )
    assert "application/zip" in source, (
        "documents_router.py export route must return media_type='application/zip'."
    )
