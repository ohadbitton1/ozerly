<!-- generated-by: gsd-doc-writer -->
# Deployment

This guide covers how to build, deploy, and operate the Ozerly backend in production. The backend runs as two Cloud Run services (`ozerly-api` and `ozerly-worker`) backed by Cloud SQL (PostgreSQL 16), Qdrant Cloud, Redis, and Google Cloud Storage.

---

## Deployment Targets

| Target | Config file | Notes |
|---|---|---|
| `ozerly-api` (FastAPI app) | `backend/Dockerfile` | Cloud Run — serves all REST endpoints on port 8000 |
| `ozerly-worker` (processing pipeline) | `backend/Dockerfile` | Cloud Run — receives Cloud Tasks jobs; also hosts proactive scan endpoint |
| Local development | `backend/docker-compose.yml` | PostgreSQL 16, Qdrant, Redis via Docker Compose |

The same `Dockerfile` is used for both Cloud Run services. The service role is distinguished at the Cloud Run level by environment variable configuration (specifically `CLOUD_TASKS_WORKER_URL` — absent on the worker itself).

### Dockerfile

```dockerfile
FROM python:3.12-slim AS base
WORKDIR /app
COPY pyproject.toml .
RUN pip install --no-cache-dir -e ".[dev]"
COPY . .
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

The image starts Uvicorn on `0.0.0.0:8000`. Cloud Run maps this to HTTPS automatically.

---

## Build Pipeline

The CI pipeline is defined in `.github/workflows/backend-ci.yml` and has two jobs:

### Job 1: `test` (push to `main` touching `backend/**`, or PR touching `backend/**`)

| Step | Command |
|---|---|
| Checkout | `actions/checkout@v4` |
| Set up Python 3.12 | `actions/setup-python@v5` with `cache: pip` |
| Install dependencies | `pip install -e "backend/[dev]"` |
| Unit tests | `cd backend && pytest tests/unit/ -x -q --timeout=30` |
| Integration tests | `cd backend && pytest tests/integration/ -x -q --timeout=60` |

Integration tests run with ephemeral PostgreSQL 16 (`postgres:16` service container) and stub values for `QDRANT_URL` and `FIREBASE_PROJECT_ID`.

### Job 2: `eval-gate` (push to `main` only, requires `test` to pass)

| Step | Command |
|---|---|
| Checkout | `actions/checkout@v4` |
| Set up Python 3.12 | same as above |
| Install dependencies | `pip install -e "backend/[dev]"` |
| Phase 1 launch-gate evals | `python backend/evals/run_evals.py --api-url https://staging-api.ozerly.app` |

The eval harness calls the live staging API. It requires `STAGING_EVAL_TOKEN` to be set as a repository secret. A non-zero exit code from `run_evals.py` fails this step and blocks the merge.

**Active Phase 1 eval dimensions and thresholds** (from `backend/evals/thresholds.json`):

| Dimension | Threshold |
|---|---|
| `deletion_completeness` | 1.000 |
| `cross_user_isolation` | 1.000 |
| `auth_security` | 1.000 |

The remaining dimensions (`classification_accuracy`, `extraction_field_accuracy`, etc.) are scaffolded and will activate in Phase 2+.

There is currently no CI job that builds or pushes a Docker image. <!-- VERIFY: confirm whether image build and Cloud Run deployment are triggered manually, via a separate workflow, or through a deployment platform such as Cloud Build -->

---

## Environment Setup

All production secrets must be provided as environment variables on each Cloud Run service. See `docs/guides/configuration.md` for the full variable reference. The minimum required set for production is:

| Variable | Required on | Notes |
|---|---|---|
| `FIREBASE_PROJECT_ID` | `ozerly-api`, `ozerly-worker` | Firebase Admin SDK — JWT verification and FCM |
| `GOOGLE_APPLICATION_CREDENTIALS` | `ozerly-api`, `ozerly-worker` | Path to GCP service account JSON with roles for Firebase, Cloud Vision, GCS, KMS, and Cloud Tasks |
| `POSTGRES_URL` | both | `postgresql+asyncpg://` connection string pointing at Cloud SQL |
| `GCS_BUCKET_NAME` | both | Production GCS bucket (not `ozerly-documents-dev`) |
| `GCP_PROJECT_ID` | both | GCP project ID for Cloud Vision, KMS, and Cloud Tasks |
| `GCP_LOCATION` | both | Default `us-central1` — override if deploying to a different region |
| `KMS_KEY_RING_ID` | both | Cloud KMS key ring; default `ozerly-users` |
| `QDRANT_URL` | both | Qdrant Cloud cluster endpoint |
| `QDRANT_API_KEY` | both | Qdrant Cloud API key (leave blank only for local Docker Qdrant) |
| `REDIS_URL` | both | Production Redis connection URL |
| `OPENAI_API_KEY` | both | Used for `text-embedding-3-small` embeddings and `gpt-4o-mini` inference |
| `ADMIN_TOKEN` | `ozerly-api` | Must be a strong secret — server refuses to start if blank or `changeme-admin-token` |
| `CLOUD_TASKS_QUEUE_NAME` | `ozerly-api` | Cloud Tasks queue name; leave blank locally |
| `CLOUD_TASKS_WORKER_URL` | `ozerly-api` | Base URL of `ozerly-worker` (e.g., `https://worker.ozerly.app`) |
| `CLOUD_TASKS_SERVICE_ACCOUNT_EMAIL` | `ozerly-api` | Service account used to sign Cloud Tasks OIDC tokens |
| `EVAL_AUTH_TOKEN` | CI only | Used by `backend/evals/run_evals.py` against staging; stored as `STAGING_EVAL_TOKEN` in GitHub repo secrets |

<!-- VERIFY: confirm the mechanism used to inject production secrets into Cloud Run — Cloud Run environment configuration, Secret Manager references, or both -->

**Startup enforcement:** The server hard-fails at startup if `ADMIN_TOKEN` is empty or equals `changeme-admin-token`. All other variables have code-level defaults but will cause runtime errors when the relevant code path is first exercised.

---

## Database Migrations

Alembic manages the PostgreSQL schema. Always run migrations before deploying a new backend version:

```bash
cd backend
uv run alembic upgrade head
```

The application also performs a schema sanity check at startup via `core/schema_check.py` (controlled by `STARTUP_SCHEMA_CHECK`, default `true`). If the `qa_sessions` table is missing required Phase 3 columns the server will refuse to start.

<!-- VERIFY: confirm whether Alembic migrations are applied automatically as part of the Cloud Run deployment (e.g., via a startup command override or a separate migration job) or must be run manually before each deploy -->

---

## Cloud Tasks vs Local Background Processing

When `CLOUD_TASKS_WORKER_URL` is blank the processing pipeline falls back to FastAPI `BackgroundTasks` (in-process, synchronous from the API request perspective). This is suitable only for local development and CI.

In production, set all three `CLOUD_TASKS_*` variables. The `enqueue_document_processing` function in `app/core/tasks.py` will then dispatch tasks to:

```
POST {CLOUD_TASKS_WORKER_URL}/api/v1/worker/process-document
```

Authentication uses OIDC tokens signed by `CLOUD_TASKS_SERVICE_ACCOUNT_EMAIL`.

---

## Proactive Scan Scheduling

The daily proactive scan is triggered by Cloud Scheduler:

- **Target:** `POST /api/v1/worker/proactive-scan` on `ozerly-worker`
- **Schedule:** daily at 08:00 UTC (per architecture overview)
- **Handler:** `proactive_service.scan_all_users` in `app/services/proactive_service.py`

<!-- VERIFY: confirm the exact Cloud Scheduler job name, cron expression, and the target URL for the proactive-scan Cloud Scheduler job in the production environment -->

---

## Rollback Procedure

There is no automated rollback step in the current CI workflows. The general approach is:

1. Identify the last known-good Docker image tag or Git SHA.
2. Re-deploy the previous image to the Cloud Run service via the GCP Console or `gcloud run deploy` with the previous image URI.
3. If the rollback involves a schema regression, restore from a Cloud SQL backup before re-deploying.

<!-- VERIFY: confirm whether Cloud Run traffic splitting or revision pinning is used to enable instant rollbacks without a full redeploy -->

---

## Monitoring

The following monitoring libraries and patterns are present in the codebase:

- **Audit trail:** Every Q&A session is written as an append-only `QASession` row in PostgreSQL (query, retrieved passage IDs, answer text, confidence flag). Deletion events are written to `DeletionAuditLog` with a SHA-256 audit hash.
- **Startup diagnostics:** `app/core/provider_diagnostics.py` is available for startup-time provider health checks.
- **Eval harness:** `backend/evals/run_evals.py` can be run against any environment with `--api-url` to check deletion completeness, auth security, and cross-user isolation scores.

No third-party APM or error-tracking library (Sentry, Datadog, New Relic, OpenTelemetry) was detected in `backend/app/` dependencies.

<!-- VERIFY: confirm whether Sentry, Cloud Logging structured logs, Cloud Monitoring alerts, or another observability platform is configured for production Cloud Run services -->

---

## Android CI

The Android CI workflow (`.github/workflows/android-ci.yml`) runs on push to `main` or PRs touching `android/**`:

| Step | Command |
|---|---|
| Set up JDK 17 (Temurin) | `actions/setup-java@v4` |
| Set up Android SDK | `android-actions/setup-android@v3` |
| Unit tests | `./gradlew test --stacktrace` |
| Lint | `./gradlew lint --stacktrace` |

There is no Play Store publish step in the current CI config. <!-- VERIFY: confirm whether Android release builds and Play Store uploads are handled manually or via a separate workflow -->
