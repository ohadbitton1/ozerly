<!-- generated-by: gsd-doc-writer -->
# Ozerly

A smart personal document assistant that turns scattered household paperwork into organized, searchable, and actionable intelligence — built for Android-first with a FastAPI backend.

## What it does

Ozerly lets users upload household documents (leases, insurance policies, warranties, bills, receipts, subscriptions) and then:

- **Auto-categorizes** each document into one of seven household categories
- **Extracts key entities** (dates, amounts, parties, obligations) into structured information cards
- **Answers natural language questions** with source citations grounded strictly in the uploaded corpus
- **Surfaces proactive deadlines** via the "What Matters Now" dashboard — upcoming renewals, expiring warranties, payment obligations

## Stack

| Layer | Technology |
|---|---|
| API | FastAPI 0.136.1 + Uvicorn, Python >= 3.11 |
| Database | PostgreSQL 16 (SQLModel + Alembic) |
| Vector store | Qdrant latest (hybrid BM25 + semantic search) |
| Embeddings / LLM | OpenAI `text-embedding-3-small` + `gpt-4o-mini` via LlamaIndex |
| OCR | Google Cloud Vision |
| Object storage | Google Cloud Storage |
| Encryption | Google Cloud KMS (AES-256 per-user keys) |
| Auth | Firebase JWT |
| Task queue | Google Cloud Tasks (falls back to FastAPI `BackgroundTasks` locally) |
| Cache | Redis 7 |

## Installation

Clone the repo, then install the backend:

```bash
git clone <repo-url>
cd ozerly/backend
pip install -e ".[dev]"
```

Or use [`uv`](https://github.com/astral-sh/uv) (recommended):

```bash
cd ozerly/backend
uv pip install -e ".[dev]"
```

> **Requirements:** Python >= 3.11

## Quick start

1. Copy the environment file and fill in your credentials:

   ```bash
   cp backend/.env.example backend/.env
   ```

2. Start local infrastructure (PostgreSQL, Qdrant, Redis):

   ```bash
   cd backend
   docker compose up -d postgres qdrant redis
   ```

3. Apply database migrations:

   ```bash
   cd backend
   uv run alembic upgrade head
   ```

4. Start the API server:

   ```bash
   cd backend
   uv run uvicorn app.main:app --reload
   ```

The API is available at `http://localhost:8000`. Interactive docs are at `http://localhost:8000/docs`.

## Usage examples

**Upload a document**

```bash
# 1. Create a signed upload session
curl -X POST http://localhost:8000/api/v1/documents/upload-session \
  -H "Authorization: Bearer <firebase-jwt>" \
  -H "Content-Type: application/json" \
  -d '{"display_name": "Lease Agreement", "content_type": "application/pdf"}'

# 2. Upload to the returned GCS signed URL, then notify the server
curl -X POST http://localhost:8000/api/v1/documents/<document_id>/upload-complete \
  -H "Authorization: Bearer <firebase-jwt>" \
  -H "Content-Type: application/json" \
  -d '{"gcs_path": "<returned-gcs-path>"}'
```

**Ask a question about your vault**

```bash
curl -X POST http://localhost:8000/api/v1/qa/ask \
  -H "Authorization: Bearer <firebase-jwt>" \
  -H "Content-Type: application/json" \
  -d '{"query": "What is my notice period for breaking the lease?"}'
```

Response includes `answer_text`, `citations` (with source passage references), and a `confidence_level`.

**Check the proactive dashboard**

```bash
curl http://localhost:8000/api/v1/proactive/dashboard \
  -H "Authorization: Bearer <firebase-jwt>"
```

Returns `hero` (most urgent item) and `upcoming` (time-sorted obligation list).

## Running tests

```bash
cd backend
uv run python -m pytest -q --ignore=tests/perf
```

Performance tests require a live environment and are excluded from the default run.

## Environment variables

See `backend/.env.example` for the full list. Key required variables:

| Variable | Description |
|---|---|
| `FIREBASE_PROJECT_ID` | Firebase project for JWT auth |
| `GOOGLE_APPLICATION_CREDENTIALS` | Path to GCP service account JSON |
| `POSTGRES_URL` | PostgreSQL connection string |
| `GCS_BUCKET_NAME` | GCS bucket for document storage |
| `GCP_PROJECT_ID` | GCP project (Vision OCR, KMS, Tasks) |
| `QDRANT_URL` | Qdrant vector store URL |
| `OPENAI_API_KEY` | OpenAI API key (embeddings + LLM) |
| `ADMIN_TOKEN` | Strong secret for admin endpoints |
| `REDIS_URL` | Redis cache URL |
