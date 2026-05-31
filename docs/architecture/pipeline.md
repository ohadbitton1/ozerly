<!-- generated-by: gsd-doc-writer -->
# Document Processing Pipeline

## Overview

The Ozerly document processing pipeline transforms a raw uploaded file (PDF or image) into searchable,
structured data. It is triggered asynchronously by `POST /api/v1/worker/process-document`, an internal
Cloud Tasks endpoint secured by Google OIDC token validation. The orchestrator —
`backend/app/services/processing_service.py` — calls the six pipeline stages in strict sequence and
writes durable status transitions to the database throughout.

**Status state machine:**

```
queued -> reading_text -> extracting_info -> ready
queued -> reading_text -> needs_replacement  (on OCR failure)
extracting_info -> needs_replacement         (on extraction/embedding failure)
```

**Full sequence:**

```
extract_ocr_text()
  -> classify_document()
  -> extract_entities()
  -> normalize_field_confidence()
  -> chunk_document_text()
  -> upsert_document_embeddings()
```

All stages share one logging constraint (T-02-13): document text, entity values, and source snippets
are never written to logs. Only document identifiers, step names, and counts appear in log entries.

---

## Stage 1 — OCR (`ocr_pipeline.py`)

**Purpose:** Extract raw text and per-page confidence scores from a GCS-stored document file.

**Entry point:** `extract_ocr_text(gcs_path, content_type, *, _stub_text=None) -> OcrResult`

**Inputs:**

| Parameter | Type | Description |
|---|---|---|
| `gcs_path` | `str` | GCS object path or `gs://` URI for the document |
| `content_type` | `str` | MIME type: `application/pdf`, `image/jpeg`, or `image/png` |
| `_stub_text` | `str \| None` | If set, bypasses cloud provider and returns stub result (test/dev use only) |

**Output:** `OcrResult` dataclass with two fields:
- `text: str` — full extracted text concatenated across all pages
- `pages: list[{"page_number": int, "confidence": float}]` — per-page OCR confidence scores

**PDF extraction strategy (two-phase):**

1. Attempt embedded text extraction using PyMuPDF (`fitz`). Succeeds for digitally-created PDFs.
2. If PyMuPDF returns no extractable text, fall back to Google Cloud Vision async PDF batch processing
   (`async_batch_annotate_files`). OCR output JSON blobs are written to a temporary GCS prefix, read
   back, and deleted after extraction.

**Image extraction:** Downloads the file to a local temp file, then calls
`client.document_text_detection` (Google Cloud Vision) synchronously.

**Error handling:** All extraction failures raise `OcrError`. The orchestrator catches `OcrError` and
transitions the document to `needs_replacement` — the document row is never deleted on failure (T-02-14).
Provider credential failures produce a sanitized diagnostic via `vision_exception_diagnostic()` so that
raw exception messages are not surfaced to callers.

**Key private helpers:**

| Helper | Purpose |
|---|---|
| `_normalize_gcs_object_path()` | Accepts object paths, `gs://` URIs, or signed-URL paths; returns bare blob name |
| `_extract_pdf_text_from_file()` | PyMuPDF embedded-text extraction |
| `_ocr_pdf_file_from_gcs()` | Cloud Vision async PDF batch OCR |
| `_ocr_image_file()` | Cloud Vision synchronous image OCR |
| `_page_confidence()` | Averages paragraph-level confidence scores for a Vision API page |
| `_build_stub_result()` | Constructs a synthetic `OcrResult` for tests; always returns confidence 1.0 |

---

## Stage 2 — Classification (`classification_pipeline.py`)

**Purpose:** Assign one of eight household document categories to the document based on its extracted text
and original filename.

**Entry point:** `classify_document(text, filename) -> str`

**Inputs:**

| Parameter | Type | Description |
|---|---|---|
| `text` | `str` | Full OCR-extracted text |
| `filename` | `str` | Original upload filename — provides a secondary classification signal |

**Output:** A string from the fixed set `{"contracts", "bills", "warranties", "insurance", "receipts",
"subscriptions", "manuals", "other"}`. The output is always a member of `DOCUMENT_CATEGORIES`; unknown
or invalid outputs are mapped to `"other"` (T-02-15).

**Classification approach:** Deterministic keyword/regex rules with no LLM call. The classifier
concatenates `filename` and `text` into a single corpus string, then evaluates compiled regex rule lists
in priority order. The first matching rule wins; the fallback category is `"other"`.

**Rule priority order:**

1. `contracts` — lease/rental/tenancy agreement phrases, landlord/tenant references
2. `insurance` — policy number, premium, coverage, deductible, insurer keywords
3. `warranties` — warranty/guarantee phrases, manufacturer warranty
4. `receipts` — receipt/invoice receipt, transaction ID, subtotal/tax/total patterns
5. `bills` — utility bill types, amount due, due date + payment
6. `subscriptions` — subscription, auto-renew, billing cycle, free trial
7. `manuals` — owner's/user's manual, installation guide, operating instructions

Rules use `re.IGNORECASE | re.DOTALL` flags. All patterns are compiled once at module import time and
cached in `_COMPILED_RULES`.

---

## Stage 3 — Entity Extraction (`entity_extraction_pipeline.py`)

**Purpose:** Extract structured field values from OCR text using deterministic regex rules. All field
families are always returned, as empty lists when no match is found, to avoid downstream `KeyError` risks.

**Entry point:** `extract_entities(text, category) -> Dict[str, List[str]]`

**Inputs:**

| Parameter | Type | Description |
|---|---|---|
| `text` | `str` | Full OCR-extracted text |
| `category` | `str` | Document category from classification stage — controls which field families are active |

**Output:** A flat dictionary mapping every field name in `_REQUIRED_KEYS` to a list of extracted string
values. Empty lists signal "not found" rather than absent keys.

**Field families and category routing:**

Fields are gated by document category to avoid extracting irrelevant information and generating noise.

| Category | Active field families |
|---|---|
| All categories | `dates`, `amounts`, `obligations`, `coverage_limits`, `renewal_windows` |
| `insurance` | `provider`, `valid_from`, `total_monthly_premium`, `payment_frequency`, `deductible`, `co_payment`, `policy_numbers`, `parties`, `coverage_limits`, `renewal_windows` |
| `receipts` | `seller`, `customer`, `invoice_number`, `receipt_number`, `subtotal`, `promotional_discount`, `taxable_amount`, `sales_tax`, `total_amount_due`, `amount_paid`, `balance_due`, `serial_numbers`, and others |
| `contracts` | `landlord`, `tenant`, `property_address`, `lease_start_date`, `lease_end_date`, `monthly_rent`, `security_deposit`, `late_fee`, and others |

**Extraction steps:**

1. **Pattern matching** — each active field's compiled regex list is iterated; group(1) is preferred
   over the full match when a capturing group is present.
2. **Value normalization** — `_normalize_value()` applies field-specific cleanup: removing thousand
   separators, standardizing currency tokens to `"CURRENCY amount"` order, canonicalizing provider names.
3. **Validation** — `_is_valid_value()` filters noise; amount fields require a recognized currency token;
   party/name fields have length and keyword rejection rules.
4. **Label-value parsing** (`_extract_label_value_fields()`) — for `receipts` and `contracts`, the text
   is scanned line-by-line for `"Label: Value"` patterns and two-line `"Label\nValue"` layouts.
5. **Insurance pair merging** (`_merge_insurance_pairs()`) — for `insurance` documents, holder name and
   policy number pairs are extracted together (inline and tabular layouts) and stored as
   `"Name - number"` entries in `policy_numbers`.
6. **Finalization** (`_finalize_entities()`) — clears generic `dates` and `amounts` lists when
   typed equivalents (e.g., `issue_date`, `total_amount_due`) were found, to avoid duplication.

**Multi-currency support:** Amount fields (`total_monthly_premium`, `deductible`) recognize CHF, USD,
EUR, GBP, ILS, NIS, and glyph forms ($, €, £, ₪). Currency tokens are preserved in normalized output.

---

## Stage 4 — Confidence Scoring (`confidence_pipeline.py`)

**Purpose:** Normalize extracted field values into a flat list annotated with confidence scores derived
from the OCR page-level confidence data.

**Entry point:** `normalize_field_confidence(fields, ocr_result) -> List[Dict[str, Any]]`

**Inputs:**

| Parameter | Type | Description |
|---|---|---|
| `fields` | `Dict[str, Any]` | Entity dictionary from `extract_entities()` |
| `ocr_result` | `OcrResult` | OCR result from Stage 1, providing `.pages` confidence data |

**Output:** A list of dicts, one per field:

```python
[
    {"field_name": "dates", "value": ["2026-01-15"], "confidence": 0.96},
    {"field_name": "parties", "value": ["Jane Smith"], "confidence": 0.816},
    ...
]
```

**Confidence calculation:** The mean OCR confidence across all pages is computed as the base confidence.
Each field then has a per-field modifier applied and the result is clamped to `[0.0, 1.0]`:

| Field | Modifier | Rationale |
|---|---|---|
| `dates`, `amounts`, `policy_numbers`, `serial_numbers` | 1.0 | Structural patterns are highly reliable |
| `coverage_limits`, `renewal_windows` | 0.9 | Medium reliability |
| `parties` | 0.85 | Name extraction has more noise |
| `obligations` | 0.75 | Sentence-level extraction is less precise |
| All other fields | 1.0 | Default modifier |

The confidence float is stored as-is (0.0–1.0). Display thresholds are not hardcoded in the backend;
the Android client decides what constitutes "low confidence" for UI presentation.

The orchestrator stores the resulting confidence summary as a `field_name -> float` mapping in
`Document.field_confidence_summary` and persists the full list in `EntityCard.fields_json`.

---

## Stage 5 — Chunking (`chunking_pipeline.py`)

**Purpose:** Split the full OCR text into fixed-size, overlapping chunks suitable for embedding. Each
chunk carries the metadata needed for Qdrant payload construction and deletion cascade.

**Entry point:** `chunk_document_text(document_id, user_id, text, page_confidence) -> List[ChunkPayload]`

**Inputs:**

| Parameter | Type | Description |
|---|---|---|
| `document_id` | `str` | Document row ID — stored in every chunk payload |
| `user_id` | `str` | Owner user ID — stored in every chunk payload |
| `text` | `str` | Full OCR-extracted text |
| `page_confidence` | `List[dict]` | Per-page confidence dicts from `OcrResult.pages` |

**Output:** A list of `ChunkPayload` dataclass instances:

```python
@dataclass
class ChunkPayload:
    document_id: str
    user_id: str
    chunk_id: str     # fresh UUID4 per chunk
    text: str
    page_number: Optional[int]    # approximate, via character-position heuristic
    ocr_confidence: Optional[float]  # confidence of the estimated page
```

**Chunking parameters:**

| Parameter | Value | Rationale |
|---|---|---|
| `_CHUNK_SIZE_CHARS` | 1600 | Targets ~400 tokens at ~4 chars/token for `text-embedding-3-small` |
| `_CHUNK_OVERLAP_CHARS` | 200 | Preserves context across chunk boundaries |
| Effective step | 1400 chars | `CHUNK_SIZE - OVERLAP` |

**Page attribution:** Character position is mapped to a page number by dividing the document into
equal-sized page slices proportional to `total_chars / num_pages`. This is an approximation; actual
page boundaries are not tracked in the raw text.

---

## Stage 6 — Embedding (`embedding_pipeline.py`)

**Purpose:** Generate vector embeddings for each chunk via OpenAI and upsert them into the user's
Qdrant collection.

**Entry point:** `upsert_document_embeddings(user_id, document_id, chunks, *, _stub_vectors=None) -> int`

**Inputs:**

| Parameter | Type | Description |
|---|---|---|
| `user_id` | `str` | Owner user ID — used exclusively via `build_collection_name()` to derive the Qdrant collection name |
| `document_id` | `str` | Stored in every Qdrant point payload for filter-based deletion |
| `chunks` | `List[ChunkPayload]` | Chunk list from Stage 5 |
| `_stub_vectors` | `List[List[float]] \| None` | Pre-computed vectors for unit tests; must match `len(chunks)` |

**Output:** Integer count of vectors upserted.

**Embedding model:** `text-embedding-3-small` (OpenAI, 1536 dimensions). The model name is stored in
each Qdrant point payload under `embedding_model`.

**Per-user isolation (T-02-12):** The Qdrant collection name is always derived from
`build_collection_name(user_id)` — it is never constructed inline. The payload on every point includes
`document_id` so that `delete_vectors_for_document(user_id, document_id)` can remove stale vectors by
filter before each upsert (idempotent re-processing support).

**Upsert sequence:**

1. Pre-flight check: `qdrant_config_diagnostic()` and `openai_config_diagnostic()` — raises
   `EmbeddingProviderError` with a sanitized diagnostic if either provider is misconfigured.
2. `ensure_user_collection(user_id)` — creates the Qdrant collection if it does not exist.
3. `delete_vectors_for_document(user_id, document_id)` — removes any existing vectors for the document.
4. `_qdrant_client.upsert(collection_name, points)` — upserts all new points atomically.

**Qdrant point payload structure:**

```python
{
    "document_id": "<uuid>",
    "chunk_id": "<uuid>",       # also used as the point ID
    "user_id": "<uid>",
    "page_number": 1,
    "ocr_confidence": 0.97,
    "embedding_model": "text-embedding-3-small",
    "text": "<chunk text>",     # LlamaIndex text_key default
    # ... LlamaIndex node metadata fields
}
```

---

## Orchestration — `processing_service.py`

The orchestrator at `backend/app/services/processing_service.py` composes all six stages inside
`process_document(db, user_id, document_id)`. It is invoked by the worker router after OIDC
authentication.

**Worker router entry point:** `POST /api/v1/worker/process-document`
- Production: requires Google Cloud Tasks OIDC token with audience matching `cloud_tasks_worker_url`
  and service account matching `cloud_tasks_service_account_email` (T-02-11).
- Local development: OIDC verification is skipped when `cloud_tasks_worker_url` is empty.

**Orchestration flow:**

```
1. Load Document row — verify ownership (user_id match, not soft-deleted)
2. SET status = reading_text
3. extract_ocr_text()
     on OcrError -> SET status = needs_replacement, return
4. Store OCR output JSON to GCS at {user_id}/{document_id}/ocr_output.json
5. SET status = extracting_info
6. classify_document()  -> doc.document_category
7. extract_entities()   -> raw_entities dict
8. normalize_field_confidence()  -> confidence_fields list
9. Write EntityCard row (fields_json = {entities, confidence})
10. chunk_document_text()  -> ChunkPayload list
11. Write Chunk rows (one DB row per ChunkPayload)
12. upsert_document_embeddings()
     on failure -> SET status = needs_replacement, return
13. SET status = ready
```

**Failure semantics:** Any failure in stages 1–3 (OCR) or stages 5–12 (extraction through embedding)
transitions the document to `needs_replacement`. The document row is never deleted on failure (T-02-14).
The orchestrator logs only document IDs and step names — never text content (T-02-13).

---

## Configuration

Pipeline behaviour is controlled by a small set of fixed constants and environment-sourced settings.

| Setting | Location | Value / Source |
|---|---|---|
| Chunk size | `chunking_pipeline.py` | 1600 characters (`_CHUNK_SIZE_CHARS`) |
| Chunk overlap | `chunking_pipeline.py` | 200 characters (`_CHUNK_OVERLAP_CHARS`) |
| Embedding model | `embedding_pipeline.py` | `text-embedding-3-small` |
| Qdrant vector size | `app/core/qdrant.py` | 1536 dimensions |
| GCS bucket | `app/core/config.py` | `settings.gcs_bucket_name` |
| OpenAI API key | `app/core/config.py` | `settings.openai_api_key` |
| Cloud Vision credentials | Environment | Application Default Credentials (ADC) |

See `docs/guides/configuration.md` for the full environment variable reference.
