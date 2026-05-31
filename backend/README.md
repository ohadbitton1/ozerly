# Ozerly Backend — Local Dev Runbook

## Prerequisites

- Python 3.11+, `uv` installed
- Docker (for Postgres, Qdrant, Redis)
- `GOOGLE_APPLICATION_CREDENTIALS` pointing at a service account JSON with
  Vision API + KMS access (for OCR and per-user envelope keys)

## First-time setup

```
cp .env.example .env       # then edit values (POSTGRES_URL, OPENAI_API_KEY, ADMIN_TOKEN, ...)
uv sync
docker compose up -d postgres qdrant redis
uv run alembic upgrade head
```

The last command is **required** before first start. The server refuses to boot
if `qa_sessions` is missing the Phase 3 audit columns (`scoped_document_id`,
`validated_passage_ids`, `answerability`, `response_state`, `intent`); you will
see a `RuntimeError` with the same `alembic upgrade head` command in the logs.

## Run

```
uv run uvicorn app.main:app --reload
```

## Test

```
uv run python -m pytest -q --ignore=tests/perf
```

## Add a new migration

```
uv run alembic revision -m "describe change"
# edit the generated file in migrations/versions/, then:
uv run alembic upgrade head
```
