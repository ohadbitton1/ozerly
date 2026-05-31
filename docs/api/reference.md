<!-- generated-by: gsd-doc-writer -->
# API Reference

Ozerly backend exposes a versioned REST API served by FastAPI. All routes are prefixed with `/api/v1`.

---

## Authentication

All client-facing endpoints require a Firebase ID token passed as a Bearer token in the `Authorization` header. The backend validates the token with Firebase Admin SDK (`check_revoked=True`) and extracts the authenticated UID server-side. The UID is **never** accepted from the request body, query string, or path parameters.

```
Authorization: Bearer <firebase-id-token>
```

**Auth error responses:**

| HTTP Status | Detail | Cause |
|---|---|---|
| `401` | `Missing authorization header` | No `Authorization` header present |
| `401` | `Token has expired` | Firebase `ExpiredIdTokenError` |
| `401` | `Token has been revoked` | Firebase `RevokedIdTokenError` |
| `401` | `Invalid token` | Firebase `InvalidIdTokenError` |
| `403` | `User account is disabled` | Firebase `UserDisabledError` |

### Admin endpoints

Admin routes (`/api/v1/admin/*`) use a static `X-Admin-Token` header instead of Firebase auth. The token must match the `ADMIN_TOKEN` environment variable.

```
X-Admin-Token: <admin-token>
```

### Worker endpoints

Worker routes (`/api/v1/worker/*`) are authenticated by a Google OIDC token issued by Cloud Tasks. In local development (when `CLOUD_TASKS_WORKER_URL` is not set), OIDC verification is skipped.

---

## Response Envelope

All endpoints return a consistent JSON envelope:

```json
{
  "data": { ... },
  "meta": {
    "request_id": "uuid-string",
    "timestamp": "2026-05-23T10:00:00.000000"
  }
}
```

Errors from FastAPI `HTTPException` carry the same shape in the `detail` field when applicable.

---

## Endpoints Overview

| Method | Path | Description | Auth |
|---|---|---|---|
| `POST` | `/api/v1/users` | Register a new user | Firebase JWT |
| `GET` | `/api/v1/users/me` | Get authenticated user profile | Firebase JWT |
| `DELETE` | `/api/v1/users/account` | Full GDPR/CCPA account deletion cascade | Firebase JWT |
| `POST` | `/api/v1/documents/upload-session` | Create a signed GCS upload session | Firebase JWT |
| `POST` | `/api/v1/documents/{document_id}/upload-complete` | Signal upload completion, enqueue processing | Firebase JWT |
| `GET` | `/api/v1/documents` | List vault documents (paginated, filterable) | Firebase JWT |
| `GET` | `/api/v1/documents/{document_id}` | Full document detail with extracted fields | Firebase JWT |
| `GET` | `/api/v1/documents/{document_id}/status` | Lightweight processing status poll | Firebase JWT |
| `POST` | `/api/v1/documents/{document_id}/replace` | Initiate a replacement upload | Firebase JWT |
| `DELETE` | `/api/v1/documents/{document_id}` | Permanently delete a vault document | Firebase JWT |
| `GET` | `/api/v1/documents/export` | Download full vault as a ZIP archive | Firebase JWT |
| `GET` | `/api/v1/documents/{document_id}/export` | Download a single document as ZIP | Firebase JWT |
| `POST` | `/api/v1/qa/ask` | Ask a natural language question about the vault | Firebase JWT |
| `GET` | `/api/v1/proactive/dashboard` | Load the "What Matters Now" dashboard payload | Firebase JWT |
| `POST` | `/api/v1/proactive/obligations/{obligation_id}/dismiss` | Soft-dismiss an obligation | Firebase JWT |
| `POST` | `/api/v1/proactive/obligations/{obligation_id}/seen` | Record that user has seen an obligation | Firebase JWT |
| `GET` | `/api/v1/admin/sessions` | List Q&A audit sessions | `X-Admin-Token` |
| `PATCH` | `/api/v1/admin/thresholds` | Upsert a confidence threshold | `X-Admin-Token` |
| `POST` | `/api/v1/admin/incidents` | Create a Q&A quality incident | `X-Admin-Token` |
| `GET` | `/api/v1/admin/incidents` | List Q&A incidents | `X-Admin-Token` |
| `POST` | `/api/v1/worker/process-document` | Trigger document processing pipeline (internal) | Cloud Tasks OIDC |
| `POST` | `/api/v1/worker/proactive-scan` | Daily full proactive scan for all users (internal) | Cloud Tasks OIDC |
| `POST` | `/api/v1/worker/proactive-scan/{user_id}` | Per-user opportunistic proactive scan (internal) | Cloud Tasks OIDC |

---

## Users

### `POST /api/v1/users`

Register a new user. Creates a Postgres user row, a Cloud KMS key, and a per-user Qdrant vector collection. Returns `409` if the UID already exists.

**Request body:**

```json
{
  "email": "user@example.com"
}
```

**Response `201`:**

```json
{
  "data": {
    "id": "firebase-uid",
    "email": "user@example.com",
    "created_at": "2026-05-23T10:00:00+00:00",
    "vault_version": 0
  },
  "meta": { "request_id": "...", "timestamp": "..." }
}
```

**Error codes:** `409 Conflict` — user already exists.

---

### `GET /api/v1/users/me`

Return the authenticated user's profile.

**Response `200`:** Same `data` shape as `POST /api/v1/users`.

**Error codes:** `404 Not Found` — user record does not exist.

---

### `DELETE /api/v1/users/account`

Permanently delete the account and all associated data (GDPR/CCPA erasure). Cascades across: documents, chunks, embeddings (Qdrant), entity cards, session logs, audit log, and the KMS key (cryptographic erasure). Returns an `audit_id` for verification.

**Response `200`:**

```json
{
  "data": {
    "message": "Account and all associated data have been deleted.",
    "audit_id": "uuid-string"
  },
  "meta": { "request_id": "...", "timestamp": "..." }
}
```

**Error codes:** `404 Not Found` — user not found.

---

## Documents

### `POST /api/v1/documents/upload-session`

Create a signed GCS PUT URL for direct client-to-GCS upload. The backend creates a document row in `pending_upload` status and returns a short-lived signed URL (TTL: `SIGNED_URL_TTL_MINUTES`, default 15 minutes).

**Allowed `content_type` values:** `application/pdf`, `image/jpeg`, `image/png`.

**Request body:**

```json
{
  "display_name": "Lease Agreement 2026",
  "content_type": "application/pdf",
  "original_filename": "lease-2026.pdf",
  "hint_category": "contracts",
  "file_size_bytes": 1048576
}
```

Fields `original_filename`, `hint_category`, and `file_size_bytes` are optional. `user_id` is never accepted in the body.

**Response `201`:**

```json
{
  "data": {
    "document_id": "doc-uuid",
    "signed_url": "https://storage.googleapis.com/...",
    "expires_in_seconds": 900,
    "processing_status": "pending_upload"
  },
  "meta": { "request_id": "...", "timestamp": "..." }
}
```

---

### `POST /api/v1/documents/{document_id}/upload-complete`

Signal that the GCS PUT to the signed URL has completed. Transitions the document to `queued` status and enqueues the processing pipeline via Cloud Tasks.

**Request body:**

```json
{
  "gcs_path": "users/firebase-uid/documents/doc-uuid.pdf"
}
```

**Response `200`:** Returns a `DocumentResponse` in the `data` field (see [Document object](#document-object)).

---

### `GET /api/v1/documents`

List the authenticated user's vault documents. Scoped strictly to the JWT UID — no cross-user access is structurally possible.

**Query parameters:**

| Parameter | Type | Description |
|---|---|---|
| `document_category` | `string` (optional) | Filter by category (e.g., `contracts`, `bills`, `insurance`) |
| `processing_status` | `string` (optional) | Filter by status (e.g., `ready`, `queued`) |
| `query` | `string` (optional) | Natural language search within the vault |
| `page` | `int` (default: `1`) | Page number |
| `page_size` | `int` (default: `20`) | Results per page |

**Response `200`:**

```json
{
  "data": [ /* array of DocumentResponse objects */ ],
  "meta": {
    "total": 42,
    "page": 1,
    "page_size": 20,
    "request_id": "...",
    "timestamp": "..."
  }
}
```

---

### `GET /api/v1/documents/{document_id}`

Return full document detail including extracted entity fields, per-page OCR text, and chunk count.

**Response `200`:** Returns a `DocumentDetailResponse` in the `data` field (see [Document detail object](#document-detail-object)).

**Error codes:** `404 Not Found` — document not found or does not belong to the authenticated user.

---

### `GET /api/v1/documents/{document_id}/status`

Lightweight poll for processing status. Use this to poll after `upload-complete` rather than fetching the full detail.

**Response `200`:**

```json
{
  "data": {
    "document_id": "doc-uuid",
    "processing_status": "reading_text",
    "status_detail": null,
    "updated_at": "2026-05-23T10:05:00+00:00"
  },
  "meta": { "request_id": "...", "timestamp": "..." }
}
```

**Processing status values:** `pending_upload` | `uploading` | `queued` | `reading_text` | `extracting_info` | `ready` | `needs_replacement` | `processing_longer_than_expected` | `deleted`

---

### `POST /api/v1/documents/{document_id}/replace`

Initiate a replacement upload for an existing document. Preserves the visible `document_id` (PROC-05). Returns a new signed upload session. After the replacement upload completes, the old source remains visible until processing finishes.

**Request body:**

```json
{
  "content_type": "application/pdf",
  "original_filename": "lease-2026-corrected.pdf",
  "display_name": "Lease Agreement 2026 (corrected)"
}
```

`display_name` is optional — if omitted the existing display name is kept.

**Response `200`:** Returns a `DocumentUploadSessionResponse` in the `data` field.

---

### `DELETE /api/v1/documents/{document_id}`

Permanently delete a vault document and cascade across all derived data: chunks, embeddings, entity cards, and notification schedules. Ownership is verified before deletion. Writes a `DeletionAuditLog` row.

**Response `200`:**

```json
{
  "data": {
    "audit_id": "uuid-string",
    "document_id": "doc-uuid"
  },
  "meta": { "request_id": "...", "timestamp": "..." }
}
```

Deleting a non-existent document returns `200` with only the `document_id` (idempotent).

---

### `GET /api/v1/documents/export`

Download the full vault as a ZIP archive containing all the user's documents. Only the authenticated user's documents are included and archive paths are sanitized.

**Response `200`:** `application/zip` binary response with `Content-Disposition: attachment; filename="ozerly-vault-export.zip"`.

---

### `GET /api/v1/documents/{document_id}/export`

Download a single document as a ZIP archive. Ownership is verified before export.

**Response `200`:** Same as vault export — `application/zip` binary.

---

## Q&A

### `POST /api/v1/qa/ask`

Ask a natural language question against the authenticated user's vault. Uses hybrid RAG (BM25 + semantic retrieval) and returns a grounded answer with inline citations and a confidence label. Provider error text is never leaked to clients.

**Request body:**

```json
{
  "query": "When does my home insurance renew?",
  "scoped_document_id": null,
  "prior_turns": [],
  "document_category": "default"
}
```

| Field | Type | Required | Description |
|---|---|---|---|
| `query` | `string` | Yes | 1–2000 characters |
| `scoped_document_id` | `string` | No | Restrict retrieval to a single document |
| `prior_turns` | `array` | No | Conversation history for multi-turn context |
| `document_category` | `string` | No | Category hint for threshold selection (default: `"default"`) |

**Response `200`:**

```json
{
  "data": {
    "answer_text": "Your home insurance renews on 1 March 2027 [1].",
    "citations": [ { "chunk_id": "...", "page_number": 2, "excerpt": "..." } ],
    "confidence_level": "high",
    "warning_state": "none",
    "ocr_confidence_min": 0.91,
    "from_cache": false,
    "follow_up_suggestions": ["What is covered by my policy?"],
    "session_id": "uuid-string",
    "response_state": "success"
  },
  "meta": { "request_id": "...", "timestamp": "..." }
}
```

**`response_state` values:**

| Value | Meaning |
|---|---|
| `success` | Answer with citations and confidence label |
| `partial_result` | Incomplete list or partially-answerable verdict |
| `no_result` | Answerability gate or evidence filter rejected the query |
| `technical_unavailable` | LLM, Redis, or Qdrant is misconfigured or unreachable |
| `validation_error` | Pydantic validation failed on the request body |

**`confidence_level` values:** `high` | `medium` | `low` | `none`

**`warning_state` values:** `none` | `high_stakes` | `low_confidence`

**Error codes:** `400 Bad Request` — validation error. `503 Service Unavailable` — technical unavailability (calm copy returned, never raw provider error).

---

## Proactive Intelligence

### `GET /api/v1/proactive/dashboard`

Return the "What Matters Now" dashboard payload for the authenticated user. Hard-filtered on the JWT UID.

**Response `200`:**

```json
{
  "data": {
    "hero": {
      "obligation_id": "uuid-string",
      "obligation_type": "lease_expiry",
      "display_date": "2026-08-31",
      "action_prompt": "Your lease expires on 31 August 2026. Review renewal options.",
      "confidence": "high"
    },
    "upcoming": [ /* array of obligation objects */ ],
    "user_has_seen_first_item": false
  },
  "meta": { "request_id": "...", "timestamp": "..." }
}
```

**Obligation types:** `lease_notice` | `lease_expiry` | `warranty_expiry` | `insurance_renewal` | `subscription_renewal` | `payment_due` | `cancellation_window` | `processing_complete` | `raw_date_uncertain`

**Error codes:** `503 Service Unavailable` — technical failure (calm envelope returned).

---

### `POST /api/v1/proactive/obligations/{obligation_id}/dismiss`

Soft-dismiss an obligation so it no longer appears in the dashboard. Silent no-op when the `obligation_id` does not belong to the authenticated user.

**Response `204 No Content`**

---

### `POST /api/v1/proactive/obligations/{obligation_id}/seen`

Record that the user has seen an obligation in the dashboard. Used by the Android client to gate the notification-permission prompt (D-09): the prompt is only shown after the user has viewed at least one "What Matters Now" item. Silent no-op for unowned obligations.

**Response `204 No Content`**

---

## Admin

All admin endpoints require `X-Admin-Token: <admin-token>`. Returns `403` for an invalid token.

### `GET /api/v1/admin/sessions`

List Q&A audit sessions from the `qa_sessions` table.

**Query parameters:** `limit` (default: `50`), `offset` (default: `0`).

**Response `200`:** Array of session objects in `data`.

---

### `PATCH /api/v1/admin/thresholds`

Upsert a confidence threshold for a document category. Creates a new row or updates the existing one.

**Request body:**

```json
{
  "category": "insurance",
  "query_type": null,
  "low_threshold": 0.4,
  "high_threshold": 0.75
}
```

| Field | Type | Required | Constraints |
|---|---|---|---|
| `category` | `string` | Yes | min length 1 |
| `query_type` | `string` | No | optional refinement |
| `low_threshold` | `float` | Yes | 0.0–1.0 |
| `high_threshold` | `float` | Yes | 0.0–1.0 |

**Response `200`:** The upserted threshold object in `data`.

---

### `POST /api/v1/admin/incidents`

Log a Q&A quality incident for operator review.

**Request body:**

```json
{
  "session_id": "uuid-string",
  "category": "hallucination",
  "description": "Answer cited a non-existent page number.",
  "severity": "high",
  "created_by": "ops-team"
}
```

`session_id` is optional. `severity` must be one of: `low` | `medium` | `high` | `critical`.

**Response `201`:** The incident object in `data`.

---

### `GET /api/v1/admin/incidents`

List Q&A incidents.

**Query parameters:** `limit` (default: `50`), `offset` (default: `0`).

**Response `200`:** Array of incident objects in `data`.

---

## Worker (Internal)

These endpoints are internal — called by Google Cloud Tasks or Cloud Scheduler. They are not intended for client use.

### `POST /api/v1/worker/process-document`

Trigger the full document processing pipeline (OCR → classification → entity extraction → embedding → confidence scoring).

**Authentication:** Cloud Tasks OIDC token in production; skipped in local development.

**Request body:**

```json
{
  "user_id": "firebase-uid",
  "document_id": "doc-uuid"
}
```

**Response `204 No Content`**

---

### `POST /api/v1/worker/proactive-scan`

Daily full scan triggered by Cloud Scheduler. Re-derives obligations and reconciles notification schedules for every user. Idempotent — running twice produces no duplicate rows.

**Response `204 No Content`**

---

### `POST /api/v1/worker/proactive-scan/{user_id}`

Per-user opportunistic scan. Enqueued after a document replacement so freshly-replaced documents have their obligations refreshed without waiting for the daily tick. The `user_id` path parameter identifies the target user; the OIDC token is the authorization mechanism.

**Response `204 No Content`**

---

## Data Objects

### Document object

Returned by list and upload-complete endpoints.

| Field | Type | Description |
|---|---|---|
| `document_id` | `string` | Unique document identifier |
| `user_id` | `string` | Firebase UID of the owning user |
| `display_name` | `string` | User-visible document name |
| `original_filename` | `string` | Filename as uploaded |
| `content_type` | `string` | MIME type (`application/pdf`, `image/jpeg`, `image/png`) |
| `file_extension` | `string` | File extension (`pdf`, `jpg`, `png`) |
| `document_category` | `string \| null` | One of the category values or `null` if unclassified |
| `processing_status` | `string` | Current processing lifecycle status |
| `status_detail` | `string \| null` | Human-readable supplemental status |
| `created_at` | `datetime` | ISO 8601 UTC timestamp |
| `updated_at` | `datetime` | ISO 8601 UTC timestamp |

**`document_category` values:** `contracts` | `bills` | `warranties` | `insurance` | `receipts` | `subscriptions` | `manuals` | `other`

### Document detail object

Extends the document object with fields returned by `GET /api/v1/documents/{document_id}`.

| Additional field | Type | Description |
|---|---|---|
| `gcs_path` | `string \| null` | GCS object path (set on upload-complete) |
| `thumbnail_gcs_path` | `string \| null` | GCS path of the generated thumbnail |
| `original_download_url` | `string \| null` | Signed download URL for the source file |
| `field_confidence_summary` | `object \| null` | Map of `field_name → confidence float` |
| `extracted_fields` | `array` | List of extracted entity field objects |
| `no_fields_reason` | `string \| null` | Explanation when no fields were extracted |
| `chunk_count` | `int` | Number of indexed text chunks |
| `text_available` | `bool` | `true` when at least one chunk with text exists |
| `pages` | `array` | Per-page OCR text (page_number, text) |
| `replaced_by_document_id` | `string \| null` | ID of the replacement document if replaced |

### Extracted field object

```json
{
  "field_name": "renewal_date",
  "field_value": "2027-03-01",
  "confidence_score": 0.92
}
```

---

## Error Codes

| HTTP Status | Common causes |
|---|---|
| `400 Bad Request` | Request body validation failure |
| `401 Unauthorized` | Missing, expired, revoked, or invalid Firebase token |
| `403 Forbidden` | User account disabled; invalid admin token; unauthorized Cloud Tasks service account |
| `404 Not Found` | Resource not found or does not belong to the authenticated user |
| `409 Conflict` | User already registered |
| `503 Service Unavailable` | LLM, Qdrant, or Redis unavailable; unhandled server exception |

Provider error messages are **never** forwarded to the client in `503` responses. The `answer_text` field in Q&A `503` responses always returns a calm, user-facing message: `"Answers aren't available right now. Your vault is still here."`

---

## Rate Limits

<!-- VERIFY: rate limiting configuration — no rate-limit middleware was detected in the codebase at the time of doc generation -->

No rate-limit middleware was detected in the source code. Infrastructure-level rate limits (e.g., Google Cloud Endpoints or load balancer rules) may apply in production.
