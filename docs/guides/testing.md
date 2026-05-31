<!-- generated-by: gsd-doc-writer -->
# Testing

The Ozerly backend test suite is organized into three tiers — unit, integration, and performance — plus a separate eval harness that acts as a launch gate in CI. All tests live under `backend/tests/`.

---

## Test Framework and Setup

The project uses **pytest** with the **pytest-asyncio** plugin for async test support. The `asyncio_mode = "auto"` setting in `pyproject.toml` means every `async def test_*` function is automatically treated as an async test without requiring `@pytest.mark.asyncio`.

**Key dev dependencies** (from `backend/pyproject.toml`):

| Package | Role |
|---|---|
| `pytest` | Test runner |
| `pytest-asyncio` | Async test support (`asyncio_mode = auto`) |
| `pytest-timeout` | Per-test timeout enforcement |
| `httpx` | ASGI test client (via `fastapi.testclient.TestClient`) |
| `aiosqlite` | In-memory SQLite for async DB tests |

**Install dev dependencies:**

```bash
pip install -e "backend/[dev]"
```

**Global test configuration** is in `backend/pyproject.toml`:

```toml
[tool.pytest.ini_options]
testpaths = ["tests"]
asyncio_mode = "auto"
timeout = 30
```

The `tests/conftest.py` file provides session-scoped and function-scoped fixtures shared across all tiers. The most important session fixture disables the startup Postgres schema-check probe so that TestClient instantiation does not require a live database connection.

---

## Running Tests

All commands must be run from the `backend/` directory.

**Run unit tests only:**

```bash
cd backend && pytest tests/unit/ -x -q --timeout=30
```

**Run integration tests only:**

```bash
cd backend && pytest tests/integration/ -x -q --timeout=60
```

**Run performance tests only:**

```bash
cd backend && pytest tests/perf/ -x -q
```

**Run the full suite:**

```bash
cd backend && pytest -x -q
```

**Run a single test file:**

```bash
cd backend && pytest tests/unit/test_deletion_service.py -v
```

**Run a single test by name:**

```bash
cd backend && pytest tests/unit/test_deletion_service.py::test_audit_hash_computed_correctly -v
```

The `-x` flag stops on the first failure. Remove it when you want to collect all failures in one pass.

---

## Test Tiers

### Unit Tests (`tests/unit/`)

Pure logic tests that mock all external dependencies (database, Qdrant, Firebase, KMS, Redis, OpenAI). They run without any infrastructure services and must complete within the 30-second pytest timeout.

Current unit test modules:

| File | What it tests |
|---|---|
| `test_deletion_service.py` | Audit hash determinism, deletion cascade logic |
| `test_deadline_service.py` | Pure rule library: `derive_obligations`, `ObligationCandidate` |
| `test_proactive_service.py` | Urgency ranking, `_scan_user` orchestration, `load_dashboard` isolation |
| `test_qa_service.py` | Q&A service logic and grounding |
| `test_qa_router.py` | Q&A router request/response shapes |
| `test_grounded_generator.py` | Citation-grounded answer generation |
| `test_retrieval_service.py` | Hybrid retrieval (BM25 + vector) |
| `test_confidence_service.py` | RAG confidence scoring |
| `test_evidence_filter.py` | Evidence filtering rules |
| `test_citation_validator.py` | Citation presence validation |
| `test_query_understanding.py` | Query intent classification |
| `test_embedding_pipeline.py` | Embedding pipeline steps |
| `test_processing_pipeline.py` | Document processing pipeline |
| `test_processing_service.py` | Processing service orchestration |
| `test_documents_service.py` | Document CRUD service |
| `test_action_service.py` | Notification action drafting |
| `test_notification_service.py` | Notification scheduling logic |
| `test_tasks_dispatcher.py` | Cloud Tasks / BackgroundTasks dispatch |
| `test_provider_diagnostics.py` | External provider health checks |
| `test_admin_router.py` | Admin endpoint request handling |
| `test_storage_core.py` | GCS storage primitives |
| `test_qdrant_core.py` | Qdrant client primitives |
| `test_cache.py` | Redis cache layer |
| `test_migration_drift.py` | SQLModel-to-Alembic schema drift detection |
| `test_entity_extraction_insurance.py` | Insurance document entity extraction |

### Integration Tests (`tests/integration/`)

End-to-end request flows that wire together real service code using `fastapi.testclient.TestClient` with mocked infrastructure. Integration tests that need Postgres set the `POSTGRES_URL` env var; others mock the DB session via FastAPI `dependency_overrides`. CI runs these with a live PostgreSQL 16 service container.

Integration test timeout is 60 seconds (`pytest tests/integration/ --timeout=60`).

Current integration test modules:

| File | What it covers |
|---|---|
| `test_auth_middleware.py` | Firebase token validation on all protected routes |
| `test_deletion_pipeline.py` | Full account/document deletion cascade with audit log |
| `test_document_management.py` | Upload, list, and delete document API flows |
| `test_documents_api.py` | Documents API contract |
| `test_qdrant_isolation.py` | Per-user Qdrant collection namespace isolation |
| `test_qa_audit.py` | Q&A audit log write path |
| `test_qa_audit_schema.py` | Audit log schema strictness |
| `test_qa_isolation.py` | Cross-user Q&A data isolation |
| `test_qa_latency.py` | Q&A response latency budget |
| `test_qa_technical_unavailable.py` | Q&A behaviour when retrieval fails |
| `test_qa_unsupported_query_no_citations.py` | Out-of-scope query handling |
| `test_qa_insurance_regression.py` | Insurance document Q&A regression |
| `test_action_drafts.py` | Notification action draft creation |
| `test_notification_dispatch.py` | FCM notification dispatch |
| `test_notification_audit_append_only.py` | Notification audit log immutability |
| `test_phase4_isolation.py` | Phase 4 cross-user proactive data isolation |
| `test_phase4_deletion_cascade.py` | Phase 4 obligation/schedule deletion on account removal |
| `test_proactive_scan.py` | End-to-end `scan_all_users` orchestration |
| `test_proactive_scan_idempotent.py` | Idempotent re-scan behaviour |

### Performance Tests (`tests/perf/`)

Performance contract tests that assert NFR timing budgets. Tests that require a live pipeline are marked `pytest.mark.skip` and are activated once the relevant pipeline phase is implemented.

| File | NFR asserted |
|---|---|
| `test_processing_budget.py` | NFR-01: upload-to-card within 30 s; NFR-07: OCR queue dispatch within 60 s |
| `test_dashboard_endpoint.py` | Phase 4 dashboard latency (stub — activated in Plan 04-03) |

---

## Writing New Tests

**File naming:** `test_<module_name>.py` for unit tests; `test_<feature_or_flow>.py` for integration tests. Place new files in the appropriate tier subdirectory.

**Async tests:** Write `async def test_*` functions freely — `asyncio_mode = "auto"` handles the event loop.

**Shared fixtures** are defined in `backend/tests/conftest.py`. The following fixtures are available to all test files:

| Fixture | Scope | Description |
|---|---|---|
| `_disable_startup_schema_check` | session | Prevents the FastAPI startup lifespan from probing Postgres during TestClient setup. Applied automatically (`autouse=True`). |
| `mock_firebase` | function | Returns a `MagicMock` of `firebase_admin.auth` with `verify_id_token` stubbed to return `{"uid": "test-user-uid-001"}`. |
| `mock_qdrant_client` | function | Returns an `AsyncMock` of `AsyncQdrantClient` with `create_collection`, `delete`, and `delete_collection` stubbed. |
| `mock_kms_client` | function | Returns a `MagicMock` of the Cloud KMS client with `create_crypto_key` and `destroy_crypto_key_version` stubbed. |
| `test_user_id` | function | Constant string `"test-user-uid-001"`. |
| `test_document_id` | function | Constant string `"doc-00000000-0000-0000-0000-000000000001"`. |

**Shared fixtures for Firebase FCM** are available in `backend/tests/fixtures/fcm_fake.py`. Import `make_batch_response` to build deterministic `BatchResponse`-shaped fakes for notification dispatch tests.

**Integration test pattern:** Override FastAPI dependencies using `app.dependency_overrides` inside the test or a fixture, construct a `TestClient(app)`, and restore overrides in teardown:

```python
from fastapi.testclient import TestClient
from app.main import app
from app.core.auth import get_current_uid

def test_my_endpoint():
    app.dependency_overrides[get_current_uid] = lambda: "test-user-uid-001"
    client = TestClient(app)
    response = client.get("/api/v1/users/me")
    assert response.status_code == 200
    app.dependency_overrides.clear()
```

---

## Coverage Requirements

No minimum coverage threshold is configured in `pyproject.toml` or a separate coverage config file. There is no `.nycrc` or `c8` configuration. Coverage is not currently enforced in CI.

---

## Eval Harness (`evals/`)

The `backend/evals/` directory contains a separate launch-gate harness that runs against a live staging API. This is distinct from the pytest suite — it is an integration check against a deployed environment, not a local unit/integration run.

**Run the eval harness (dry run, no network):**

```bash
python backend/evals/run_evals.py --dry-run
```

**Run against staging:**

```bash
python backend/evals/run_evals.py --api-url https://staging-api.ozerly.app --auth-token $TOKEN
```

**Thresholds** are defined in `backend/evals/thresholds.json`:

| Eval Dimension | Threshold | Phase 1 Status |
|---|---|---|
| `deletion_completeness` | 1.00 (100%) | Active |
| `cross_user_isolation` | 1.00 (100%) | Active |
| `auth_security` | 1.00 (100%) | Active |
| `classification_accuracy` | 0.90 (90%) | Scaffolded (requires OCR pipeline) |
| `extraction_field_accuracy` | 0.75 (75%) | Scaffolded (requires OCR pipeline) |
| `no_result_accuracy` | 0.90 (90%) | Scaffolded (requires OCR pipeline) |
| `warning_correctness` | 0.85 (85%) | Scaffolded (requires OCR pipeline) |
| `ocr_quality_tier_accuracy` | 0.80 (80%) | Scaffolded (requires OCR pipeline) |

Exit code 1 from the eval harness fails the CI `eval-gate` job.

---

## CI Integration

Tests run in the **Backend CI** workflow (`.github/workflows/backend-ci.yml`).

**Triggers:** Push to `main` touching `backend/**`, or any pull request touching `backend/**`.

**`test` job** (runs on every push/PR):

1. Starts a PostgreSQL 16 service container (`ozerly` / `ozerly_test` credentials, port 5432).
2. Sets up Python 3.12.
3. Installs dependencies: `pip install -e "backend/[dev]"`.
4. Runs unit tests: `pytest tests/unit/ -x -q --timeout=30`.
5. Runs integration tests with env vars set:
   ```bash
   POSTGRES_URL=postgresql+asyncpg://ozerly:ozerly_test@localhost:5432/ozerly_test \
   pytest tests/integration/ -x -q --timeout=60
   ```
   `QDRANT_URL` and `FIREBASE_PROJECT_ID` are set to empty strings — those dependencies are mocked at the test level.

**`eval-gate` job** (runs on push to `main` only, after `test` passes):

1. Runs `python backend/evals/run_evals.py --api-url https://staging-api.ozerly.app` with `EVAL_AUTH_TOKEN` from the `STAGING_EVAL_TOKEN` repository secret.
2. A non-zero exit code from the eval harness fails this job and blocks the deploy.
