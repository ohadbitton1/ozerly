<!-- generated-by: gsd-doc-writer -->
# Configuration

All runtime configuration for the Ozerly backend is managed through environment variables loaded by `pydantic-settings` in `backend/app/core/config.py`. Copy `.env.example` to `.env` in the `backend/` directory and fill in the values before running the server or tests.

```bash
cp backend/.env.example backend/.env
```

---

## Environment Variables

| Variable | Required | Default | Description |
|---|---|---|---|
| `FIREBASE_PROJECT_ID` | Required | — | Firebase project ID used by the Admin SDK to verify ID tokens. |
| `GOOGLE_APPLICATION_CREDENTIALS` | Required | — | Absolute path to a GCP service-account JSON file. Required for Firebase Admin SDK, Cloud Vision, GCS, KMS, and Cloud Tasks. |
| `POSTGRES_URL` | Required | `postgresql+asyncpg://ozerly:ozerly_dev@localhost:5432/ozerly_dev` | Async SQLAlchemy connection string for PostgreSQL. |
| `GCS_BUCKET_NAME` | Required | `ozerly-documents-dev` | GCS bucket that stores raw uploaded files and OCR output. |
| `GCP_PROJECT_ID` | Required | — | GCP project ID used by Cloud KMS, Cloud Tasks, and Cloud Vision. |
| `GCP_LOCATION` | Optional | `us-central1` | GCP region for Cloud KMS key ring and Cloud Tasks queue. |
| `KMS_KEY_RING_ID` | Optional | `ozerly-users` | Cloud KMS key ring name that holds per-user encryption keys. |
| `QDRANT_URL` | Required | `http://localhost:6333` | Qdrant endpoint. Use the local Docker service in development; set to the Qdrant Cloud URL in production. |
| `QDRANT_API_KEY` | Optional | _(empty)_ | Qdrant API key. Leave blank when running Qdrant locally. Required for Qdrant Cloud. |
| `REDIS_URL` | Required | `redis://localhost:6379/0` | Redis connection URL used for Q&A answer caching. |
| `OPENAI_API_KEY` | Required | — | OpenAI API key for GPT-4o-mini inference and `text-embedding-3-small` embeddings. |
| `ADMIN_TOKEN` | Required | — | Static bearer token that protects admin-only endpoints (`/api/v1/admin/*`). Must be a strong secret — the server will **refuse to start** if this is blank or set to `changeme-admin-token`. |
| `CLOUD_TASKS_QUEUE_NAME` | Optional | _(empty)_ | Cloud Tasks queue name. Leave blank in local development — document processing falls back to FastAPI `BackgroundTasks`. |
| `CLOUD_TASKS_WORKER_URL` | Optional | _(empty)_ | Base URL of the `ozerly-worker` Cloud Run service (e.g., `https://worker.ozerly.app`). Leave blank in local development. |
| `CLOUD_TASKS_SERVICE_ACCOUNT_EMAIL` | Optional | _(empty)_ | Service account email used to sign Cloud Tasks OIDC tokens. Required when `CLOUD_TASKS_WORKER_URL` is set. |
| `EVAL_AUTH_TOKEN` | Optional | _(empty)_ | Bearer token used by the eval harness to call the staging API. Only needed when running `backend/evals/run_evals.py`. |

### Required vs optional — startup enforcement

The only variable with a hard startup check is `ADMIN_TOKEN`. The `Settings.admin_token_must_be_set` validator in `config.py` raises a `ValueError` at process start if the value is empty or equals `changeme-admin-token`.

All other variables have code-level defaults (shown above) and will not block startup, but missing values for `FIREBASE_PROJECT_ID`, `GOOGLE_APPLICATION_CREDENTIALS`, `GCP_PROJECT_ID`, and `OPENAI_API_KEY` will cause runtime failures the first time the corresponding code path is exercised.

---

## Config File Format

There is no YAML/TOML application config file. All settings are loaded from the `.env` file (or the process environment) by the `Settings` class in `backend/app/core/config.py`, which uses `pydantic-settings` with `SettingsConfigDict(env_file=".env")`.

The Settings class exposes a singleton `settings` object imported by all other modules:

```python
from app.core.config import settings
# e.g., settings.qdrant_url, settings.max_upload_bytes
```

---

## Defaults

The following optional settings have non-empty defaults defined directly in `config.py`:

| Setting | Default | Where used |
|---|---|---|
| `POSTGRES_URL` | `postgresql+asyncpg://ozerly:ozerly_dev@localhost:5432/ozerly_dev` | `core/database.py` — SQLAlchemy async engine |
| `GCS_BUCKET_NAME` | `ozerly-documents-dev` | `core/storage.py` — GCS bucket name |
| `GCP_LOCATION` | `us-central1` | `core/kms.py`, `core/tasks.py` — Cloud region |
| `KMS_KEY_RING_ID` | `ozerly-users` | `core/kms.py` — KMS key ring |
| `QDRANT_URL` | `http://localhost:6333` | `core/qdrant.py` — Qdrant client |
| `REDIS_URL` | `redis://localhost:6379/0` | `core/cache.py` — Redis async client |
| `max_upload_bytes` | `26214400` (25 MiB) | Upload size enforcement in `documents_router.py` |
| `signed_url_ttl_minutes` | `15` | GCS signed URL expiry in `core/storage.py` |
| `processing_sla_seconds` | `30` | Cloud Tasks dispatch deadline (`processing_sla_seconds * 2`) |
| `audit_strict_mode` | `False` | Enables strict audit-log failure mode |
| `startup_schema_check` | `True` | Verifies `qa_sessions` schema on startup via `core/schema_check.py` |
| `low_confidence_threshold_default` | `0.4` | Fallback low-confidence floor for OCR scoring |
| `high_confidence_floor` | `0.75` | Threshold above which confidence is considered high |
| `high_stakes_ocr_floor` | `0.55` | Minimum OCR confidence for high-stakes document categories |

---

## Local Development Services

Three infrastructure services are required locally and are defined in `backend/docker-compose.yml`:

```bash
cd backend
docker compose up -d postgres qdrant redis
```

| Service | Image | Port | Persistent volume |
|---|---|---|---|
| PostgreSQL | `postgres:16` | `5432` | `postgres_data` |
| Qdrant | `qdrant/qdrant:latest` | `6333` (HTTP), `6334` (gRPC) | `qdrant_data` |
| Redis | `redis:7` | `6379` | `redis_data` |

After starting the services, apply Alembic migrations before first run:

```bash
cd backend
uv run alembic upgrade head
```

---

## Per-Environment Overrides

There are no `.env.development` or `.env.production` files in the repository. Environment separation is achieved by:

1. **Local development** — `.env` file in `backend/` (never committed; gitignored). Cloud Tasks variables are left blank, causing the processing pipeline to run via `FastAPI BackgroundTasks` instead of Cloud Tasks.

2. **CI (GitHub Actions)** — Relevant variables are injected as workflow environment variables or repository secrets. The backend CI workflow (`/.github/workflows/backend-ci.yml`) sets `POSTGRES_URL`, `QDRANT_URL`, and `FIREBASE_PROJECT_ID` directly in the job `env:` block for integration tests. The `STAGING_EVAL_TOKEN` is stored as a repository secret and passed to the eval gate job.

3. **Production (Cloud Run)** — <!-- VERIFY: production environment variables are set via Cloud Run service environment configuration or Secret Manager — confirm the exact mechanism with the infrastructure owner -->

---

## GCS Object Path Convention

Raw documents uploaded to GCS follow this path pattern (defined in `core/storage.py`):

```
{user_id}/{document_id}/original.{ext}
{user_id}/{document_id}/ocr_output.json
```

Supported upload content types and their extensions:

| Content-Type | Extension |
|---|---|
| `application/pdf` | `pdf` |
| `image/jpeg` | `jpg` |
| `image/png` | `png` |

Clients always access GCS objects via signed URLs (never directly). Upload signed URLs expire after `signed_url_ttl_minutes` (default 15 minutes). Download signed URLs also expire after 15 minutes.

---

## Qdrant Collection Naming

Qdrant collections are named per-user using the canonical utility in `core/qdrant.py`:

```python
def build_collection_name(user_id: str) -> str:
    return f"user_{user_id.replace('-', '')}"
# e.g., "user_550e8400e29b41d4a716446655440000"
```

All code that interacts with Qdrant **must** call `build_collection_name(user_id)` from `core/qdrant.py`. Never construct collection names with inline string interpolation.

Collections use 1536-dimension cosine-distance vectors (matching OpenAI `text-embedding-3-small`).

---

## Redis Cache

The Q&A answer cache key is built from:

```
SHA256("{user_id}:{query_normalized}:{vault_version}:{prompt_version}")
```

- Default TTL: **3600 seconds** (1 hour)
- Cache is automatically invalidated when `vault_version` increments (on document upload or deletion)
- `prompt_version` (currently `"v2"`) busts cache on pipeline changes

If Redis is unavailable, `cache_get` and `cache_set` log a warning and return gracefully — the Q&A path continues without caching.

---

## Cloud Tasks vs Local Background Processing

When `CLOUD_TASKS_WORKER_URL` is blank, document processing runs in-process via `FastAPI BackgroundTasks`. This is the default for local development and CI.

When `CLOUD_TASKS_WORKER_URL` is set, the `enqueue_document_processing` function in `core/tasks.py` dispatches an HTTP task to the `ozerly-worker` Cloud Run service at:

```
POST {CLOUD_TASKS_WORKER_URL}/api/v1/worker/process-document
```

The task payload is minimal — it contains only `user_id` and `document_id`. No source document text is ever included in the task payload. OIDC authentication is required via `CLOUD_TASKS_SERVICE_ACCOUNT_EMAIL`.

---

## LLM and Embedding Configuration

LLM and embedding models are initialised at application startup in `app/main.py` via LlamaIndex global settings:

| Setting | Value |
|---|---|
| LLM | `gpt-4o-mini`, temperature `0.0`, max tokens `1024` |
| Embedding model | `text-embedding-3-small` (1536 dimensions) |

These values are not currently environment-configurable — changing them requires a code change in `app/main.py`. Both depend on `OPENAI_API_KEY`.
