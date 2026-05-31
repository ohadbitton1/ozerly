<!-- generated-by: gsd-doc-writer -->
# Architecture Overview — Ozerly

## System Overview

Ozerly is a household document assistant that lets users photograph, store, and query their personal documents (contracts, warranties, insurance policies, bills, receipts, subscriptions) using natural language. The system follows a three-tier, async-first architecture: an Android-first mobile app, a Python/FastAPI backend hosting the RAG pipeline and REST API, and a scoped Next.js web portal for desktop access and admin operations. A typical request flows from the mobile client through Firebase-authenticated REST endpoints to a retrieval-augmented generation pipeline that grounds every answer strictly in the user's own retrieved document chunks — no parametric LLM knowledge is ever injected into responses. Document processing is asynchronous: uploads are acknowledged immediately, heavy work (OCR → classification → entity extraction → embedding) runs off-request via Google Cloud Tasks, and completion is signalled back to the device via Firebase Cloud Messaging (FCM).

---

## Component Diagram

```mermaid
graph TD
    subgraph Clients
        A[Android App<br/>Kotlin + Compose]
        W[Web Portal<br/>Next.js 16 + shadcn/ui]
    end

    subgraph Backend — Cloud Run
        API[ozerly-api<br/>FastAPI 0.136]
        WORKER[ozerly-worker<br/>processing pipeline]
    end

    subgraph Storage
        PG[(Cloud SQL<br/>PostgreSQL 16)]
        GCS[Google Cloud Storage<br/>per-user prefix]
        QD[Qdrant Cloud<br/>one collection per user]
        RD[Redis<br/>answer cache + rate limits]
    end

    subgraph External Services
        FB[Firebase Auth + FCM]
        GCV[Cloud Vision API<br/>OCR]
        OAI[OpenAI<br/>text-embedding-3-small<br/>gpt-4o-mini]
        KMS[Cloud KMS<br/>per-user AES-256 key]
        CT[Cloud Tasks<br/>async job queue]
        CS[Cloud Scheduler<br/>daily proactive scan]
    end

    A -->|REST + Firebase JWT| API
    W -->|REST + Firebase JWT| API
    API -->|enqueue job| CT
    CT -->|HTTP + OIDC| WORKER
    WORKER -->|OCR| GCV
    WORKER -->|embeddings| OAI
    WORKER -->|upsert vectors| QD
    WORKER -->|write chunks / entity cards| PG
    WORKER -->|FCM push on completion| FB
    FB -->|push notification| A
    API -->|hybrid retrieval| QD
    API -->|BM25 + chunks| PG
    API -->|grounded QA| OAI
    API -->|answer cache check/set| RD
    API -->|signed URLs| GCS
    API -->|key operations| KMS
    CS -->|POST /api/v1/worker/proactive-scan| WORKER
```

---

## Data Flow

### 1. Document Upload

1. The Android app requests a signed GCS upload URL via `POST /api/v1/documents/upload-session` (Firebase JWT required).
2. The app uploads the file directly to GCS under path `{user_id}/{document_id}/original.{ext}`, then calls `POST /api/v1/documents/{id}/upload-complete`.
3. `ozerly-api` enqueues a Cloud Tasks job containing `{user_id, document_id}` — no document content travels in the payload.
4. Cloud Tasks delivers the job to `POST /api/v1/worker/process-document` on the `ozerly-worker` service (authenticated by OIDC token).
5. The processing pipeline runs sequentially: OCR (Cloud Vision) → classification → entity extraction → chunking → embedding (OpenAI `text-embedding-3-small`) → Qdrant upsert into the user's collection → PostgreSQL chunk/entity-card rows written.
6. On completion the worker sends an FCM push notification with `event_type: document_processed` and a `deep_link` to the new document card.

### 2. Q&A (Hybrid RAG)

1. The app calls `POST /api/v1/qa/ask` with the user query.
2. `qa_service` checks Redis for a cached answer keyed by `SHA256(user_id + query_normalized + vault_version)`.
3. On cache miss, query understanding runs (intent classification, high-stakes detection, completeness hints).
4. Hybrid retrieval: BM25 against chunk text in PostgreSQL (`rank-bm25` rebuilt per query) fused with semantic search against the user's Qdrant collection via `QueryFusionRetriever` (LlamaIndex).
5. Evidence validation filters retrieved nodes by score floor and lexical overlap.
6. A single grounded-generation LLM call to `gpt-4o-mini` returns a structured JSON answer strictly from retrieved passages.
7. Citation validation gates the response; confidence scoring is applied; the `QASession` audit row is written (append-only, never updated or deleted).
8. The response (with inline citations and confidence flag) is cached in Redis with a 24-hour TTL, then returned to the client.

### 3. Proactive Intelligence

1. Cloud Scheduler fires `POST /api/v1/worker/proactive-scan` daily at 08:00 UTC.
2. `proactive_service.scan_all_users` walks every active user, joins `ready` documents with their `EntityCard` rows, and calls `deadline_service.derive_obligations` (pure rule library — no LLM, no I/O).
3. Derived obligations are upserted into the `obligations` table (natural key: `document_id + obligation_type`); `is_dismissed` and `last_seen_in_app_at` are never overwritten by re-scans.
4. Notification schedules (30-day / 7-day / 1-day cadence) are reconciled; past-deadline rows are inserted as `suppressed`.
5. The Android `WhatMattersNowCard` reads `GET /api/v1/proactive/dashboard` to display the hero obligation and upcoming list.

### 4. Document Deletion (GDPR Cascade)

Every deletion routes through `deletion_service.delete_document` — never implemented elsewhere. The canonical 9-step order is:

1. Soft-delete document row (`deleted_at` timestamp).
2. Delete GCS source file.
3. Delete GCS OCR output.
4. Delete `chunks` rows from PostgreSQL.
5. Delete Qdrant vectors filtered by `document_id` payload field.
6. Delete `entity_cards` rows.
7. Delete `session_passages` rows (plus Phase 4 sub-steps 7a–7c: notification schedules, obligations, action drafts).
8. Write `DeletionAuditLog` entry with SHA-256 audit hash (pre-deletion embedding count, GCS paths deleted).
9. Hard-delete document row.

For account deletion, `delete_account` additionally destroys the Cloud KMS key (cryptographic erasure — immediate inaccessibility, 30-day pending window) and deletes the entire Qdrant user collection.

---

## Key Abstractions

| Abstraction | File | Purpose |
|---|---|---|
| `get_current_uid` | `app/core/auth.py` | FastAPI dependency — validates Firebase ID token; all endpoints extract `user_id` here only, never from request body |
| `build_collection_name(user_id)` | `app/core/qdrant.py` | Single canonical function for constructing Qdrant collection names (`user_{uid_no_hyphens}`); direct string interpolation is forbidden |
| `delete_document` / `delete_account` | `app/services/deletion_service.py` | Single entry point for all deletion logic; GDPR 9-step cascade in exact order |
| `QASession` | `app/models/db.py` | Append-only audit table — stores query, retrieved passage IDs, answer text, confidence flag, response state; rows are never updated or deleted |
| `Obligation` | `app/models/db.py` | Per-(document, obligation\_type) derived row; natural-key upsert on every scan; never overwrites `is_dismissed` or `last_seen_in_app_at` |
| `UiState<T>` (Android) | `core/util/UiState.kt` | Sealed class used by every ViewModel — `Loading`, `Success<T>`, `Error(recoverable)`, `Empty`; raw boolean flags are forbidden |
| `Settings` | `app/core/config.py` | `pydantic-settings` configuration object; loaded from `.env`; all config values accessed through this singleton |
| `enqueue_document_processing` | `app/core/tasks.py` | Dispatches Cloud Tasks job in production; falls back to `BackgroundTasks` in local-dev mode when `cloud_tasks_worker_url` is empty |
| `ConfidenceThreshold` | `app/models/db.py` | Operator-configurable thresholds per category/query type stored in PostgreSQL — never hardcoded floats in application code |

---

## Directory Structure Rationale

```
ozerly/
├── backend/               Python FastAPI backend + RAG pipeline
│   ├── app/
│   │   ├── api/v1/        One router per feature domain (documents, qa, proactive, actions, users, admin, worker)
│   │   ├── core/          Cross-cutting infrastructure clients (auth, database, storage, qdrant, kms, cache, tasks)
│   │   ├── models/        db.py (SQLModel — schema source of truth), requests.py, responses.py
│   │   ├── pipeline/      Stateless pipeline stages: ocr, chunking, classification, entity extraction, embedding, confidence
│   │   ├── services/      Business logic orchestrators; deletion_service.py is the single GDPR cascade entry point
│   │   └── main.py        FastAPI app factory + lifespan (Firebase init, LlamaIndex settings)
│   ├── alembic/           Database migrations
│   ├── evals/             RAG quality evaluation harness (run_evals.py — CI eval-gate job)
│   └── tests/
│       ├── unit/          Pure logic tests (no external services)
│       └── integration/   DB + service tests (test_deletion_pipeline.py is a launch gate)
├── android/               Kotlin + Jetpack Compose Android app (NowInAndroid modular architecture)
│   ├── feature/           Feature modules: home, vault, upload, qa, actions
│   └── core/              Shared: data (repositories), network (Retrofit), database (Room), ui (theme + components), util
├── web/                   Next.js web portal + admin UI (planned — not yet scaffolded)
├── docs/                  Project documentation
│   ├── architecture/      Architecture docs (this file)
│   ├── branding/          Design system
│   └── IR_aspect/         Information retrieval analysis
└── .github/workflows/     backend-ci.yml (test + eval-gate), android-ci.yml
```

**Rationale for key structural choices:**

- `core/` contains only infrastructure clients and configuration — no business logic. This keeps the dependency graph clean: routers depend on services, services depend on core, pipeline stages are imported by services.
- `pipeline/` stages are stateless functions (OCR, chunking, classification, embedding, confidence). They are called by `processing_service` and contain no DB or HTTP clients directly, making them independently testable.
- `deletion_service.py` is deliberately isolated as the only file that touches the GDPR deletion cascade. No other service or router may implement deletion logic — this is enforced by code review and the integration launch-gate test.
- `core/qdrant.py` is the single choke-point for all Qdrant collection operations. `build_collection_name()` is the only permitted way to construct collection names; every other call in the codebase imports and uses this function.
- The Android app uses NowInAndroid modular architecture: `feature/` modules contain UI and ViewModels; `core/` contains data, network, database, and UI primitives. Feature modules never import from each other.

---

## Cross-Cutting Concerns

| Concern | Canonical Location |
|---|---|
| Authentication (JWT validation) | `app/core/auth.py:get_current_uid` — all endpoints use this FastAPI dependency |
| GDPR deletion cascade | `app/services/deletion_service.py` only — single entry point, never duplicated |
| Qdrant collection naming | `app/core/qdrant.py:build_collection_name()` — never constructed inline elsewhere |
| Confidence thresholds | `app/models/db.py:ConfidenceThreshold` table + `app/services/confidence_service.py` — read from DB, never hardcoded |
| Answer caching | `app/core/cache.py` — Redis, keyed by `SHA256(user_id + query_normalized + vault_version)` |
| Freemium gating | Enforced at API layer via `user.tier` field in PostgreSQL — UI gates are display-only |
| Audit trail | `QASession` (Q&A audit, append-only) and `DeletionAuditLog` (deletion audit with SHA-256 hash) |
| Proactive scan | `app/services/proactive_service.py:scan_all_users` — Cloud Scheduler entry point |
| Upload queue (offline, Android) | `core/database/UploadQueueDao.kt` + WorkManager |

---

## Technology Stack Summary

| Layer | Technology | Version |
|---|---|---|
| Backend framework | FastAPI | 0.136.1 |
| Python runtime | CPython | >=3.11 |
| ORM + migrations | SQLModel + Alembic | 0.0.37 / 1.18.4 |
| Relational DB | Cloud SQL PostgreSQL | 16 |
| Vector DB | Qdrant Cloud | client 1.18.0 |
| RAG orchestration | LlamaIndex core | >=0.13.1, <0.15.0 |
| Embeddings | OpenAI text-embedding-3-small | 1536 dimensions |
| LLM | OpenAI gpt-4o-mini | — |
| Lexical search | rank-bm25 (in-memory, rebuilt per query) | — |
| Auth | Firebase Admin SDK | 7.4.0 |
| Object storage | Google Cloud Storage | SDK 3.10.1 |
| Key management | Cloud KMS | SDK 3.12.0 |
| OCR | Cloud Vision API | — |
| Async job queue | Google Cloud Tasks | — |
| Push notifications | Firebase Cloud Messaging | — |
| Answer cache + rate limits | Redis | >=5.0.0 |
| Android UI | Kotlin + Jetpack Compose + Material 3 | — |
| Web portal | Next.js 16 + shadcn/ui + Tailwind CSS v4 | — |
| CI | GitHub Actions | backend-ci.yml, android-ci.yml |
