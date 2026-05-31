<!-- generated-by: gsd-doc-writer -->
# Development Guide

This guide covers everything needed to work on the Ozerly codebase day-to-day: local environment setup, build commands, code style rules, branch conventions, and the pull request process.

---

## Local Setup

### Prerequisites

| Tool | Version | Notes |
|---|---|---|
| Python | >= 3.11 (3.12 used in CI) | `python --version` to check |
| `uv` | latest | Recommended package manager — `pip install uv` |
| Docker + Docker Compose | any recent | Required for local infrastructure |
| JDK | 17 | Android module; `temurin` distribution used in CI |
| Android SDK | API 36 | Required for Android builds |
| Git | any | — |

### Backend setup

```bash
# 1. Clone the repository
git clone <repo-url>
cd ozerly

# 2. Install the backend with dev extras (uv recommended)
cd backend
uv pip install -e ".[dev]"

# 3. Copy the environment template and fill in your values
cp .env.example .env
# Edit backend/.env — required fields: FIREBASE_PROJECT_ID, GOOGLE_APPLICATION_CREDENTIALS,
# GCP_PROJECT_ID, OPENAI_API_KEY, ADMIN_TOKEN

# 4. Start local infrastructure (PostgreSQL 16, Qdrant, Redis 7)
docker compose up -d postgres qdrant redis

# 5. Apply database migrations
uv run alembic upgrade head
```

See `docs/guides/configuration.md` for the full environment variable reference.

### Android setup

```bash
cd android
# Gradle will download all dependencies on first build
./gradlew assembleDebug
```

Place `google-services.json` (downloaded from the Firebase console) into `android/app/` before building.

---

## Build Commands

### Backend

All backend commands are run from the `backend/` directory.

| Command | Description |
|---|---|
| `uv run uvicorn app.main:app --reload` | Start the development API server on port 8000 |
| `uv run python -m pytest -q --ignore=tests/perf` | Run unit + integration tests, skipping perf |
| `uv run python -m pytest tests/unit/ -x -q` | Run unit tests only |
| `uv run python -m pytest tests/integration/ -x -q` | Run integration tests only |
| `uv run alembic upgrade head` | Apply all pending database migrations |
| `uv run alembic revision --autogenerate -m "<desc>"` | Generate a new migration from model changes |
| `uv run alembic downgrade -1` | Roll back the most recent migration |
| `pip install -e ".[dev]"` | Install backend + dev dependencies without `uv` |
| `python backend/evals/run_evals.py --api-url <url>` | Run launch-gate evals against a live or staging API |

There are no dedicated `lint` or `format` scripts in `pyproject.toml` — see the Code Style section below.

### Android

All Android commands are run from the `android/` directory.

| Command | Description |
|---|---|
| `./gradlew assembleDebug` | Build a debug APK |
| `./gradlew test` | Run all Android unit tests |
| `./gradlew lint` | Run Android Lint across all modules |
| `./gradlew :feature:auth:test` | Run tests for a single module |

---

## Code Style

### Backend (Python)

There is no automated formatter or linter configured in `pyproject.toml`. The codebase follows standard Python conventions:

- **Type hints** are used throughout — all new functions and methods must include parameter and return type annotations.
- **Pydantic models** are the canonical data-validation layer; never parse raw dicts manually across service boundaries.
- **Async by default** — use `async def` for all I/O-bound functions. Synchronous blocking calls in async context are not acceptable.
- **No inline collection names** — always call `build_collection_name(user_id)` from `core/qdrant.py` when interacting with Qdrant.
- Import ordering follows stdlib → third-party → local (`app.*`), consistent with `isort` conventions.

To run type checking or formatting locally, install `mypy` or `ruff` separately (`uv pip install ruff mypy`) — neither is a declared dev dependency yet.

### Android (Kotlin)

Android Lint is enforced in CI (`./gradlew lint`). The project uses:

- **Jetpack Compose** for all UI — no XML layouts.
- **Hilt** for dependency injection — all dependencies must be constructor-injected via `@Inject` and `@HiltViewModel`.
- **Kotlin coroutines + Flow** — no RxJava. Use `StateFlow`/`SharedFlow` in ViewModels.
- **kotlinx.serialization** for JSON — no Gson or Moshi.
- **Room** for local persistence — no raw SQLite access.

---

## Branch Conventions

No formal branch naming policy is documented in the repository. The main integration branch is `main`. The following informal patterns are used in recent commits and are recommended:

| Branch type | Pattern | Example |
|---|---|---|
| Feature | `feat/<short-desc>` | `feat/proactive-dashboard` |
| Bug fix | `fix/<short-desc>` | `fix/qa-cache-invalidation` |
| Documentation | `docs/<short-desc>` | `docs/api-reference` |
| Test | `test/<short-desc>` | `test/integration-proactive` |

Do not commit directly to `main`. Open a pull request — CI runs automatically on `pull_request` events for both `backend/**` and `android/**` path changes.

---

## PR Process

There is no PR template in the repository. Follow these steps when opening a pull request:

1. **Write tests first** — the project follows a RED-GREEN pattern (failing tests before implementation). Unit tests live in `backend/tests/unit/`, integration tests in `backend/tests/integration/`. All new behaviour must have test coverage before the PR is opened.
2. **Run the full test suite locally** before pushing:
   ```bash
   cd backend
   uv run python -m pytest -q --ignore=tests/perf
   ```
   For Android: `./gradlew test lint` from the `android/` directory.
3. **Scope PRs narrowly** — one logical change per PR. Backend and Android changes may be in the same PR only when they are tightly coupled (e.g., a new API endpoint consumed immediately by the Android client).
4. **CI must pass** — the `Backend CI` workflow runs unit tests (`tests/unit/`) then integration tests (`tests/integration/`) with a real PostgreSQL 16 service. The `Android CI` workflow runs `./gradlew test` and `./gradlew lint`. Both must be green before merge.
5. **Eval gate (main only)** — merges to `main` additionally trigger the `eval-gate` job, which runs `backend/evals/run_evals.py` against the staging API. A non-zero exit code from the eval script blocks merge.
6. **Migrations** — if your PR adds or modifies SQLModel models, include an Alembic migration generated with `uv run alembic revision --autogenerate -m "<description>"`. Verify the generated migration matches your intent before committing it.

---

## Project Structure Reference

```
ozerly/
├── backend/                    # FastAPI backend
│   ├── app/
│   │   ├── api/v1/             # Route handlers (admin, users, documents, qa, worker, proactive)
│   │   ├── core/               # Cross-cutting infrastructure (auth, config, db, cache, kms, qdrant, storage, tasks)
│   │   ├── pipeline/           # Stateless processing steps (ocr, chunking, classification, embedding, entity extraction, confidence)
│   │   ├── services/           # Business logic (qa, documents, retrieval, deletion, proactive, audit, export, etc.)
│   │   ├── models/             # SQLModel ORM models
│   │   └── main.py             # FastAPI application entry point + LlamaIndex global settings
│   ├── tests/
│   │   ├── unit/               # Fast, in-process tests (no network, no DB)
│   │   └── integration/        # Tests with real PostgreSQL (via aiosqlite fallback in CI for Qdrant)
│   ├── migrations/versions/    # Alembic migration scripts
│   ├── evals/                  # Launch-gate evaluation harness
│   ├── tools/                  # Dev utilities (clear_qdrant_user.py, verify_processing.py)
│   ├── docker-compose.yml      # Local infrastructure (postgres, qdrant, redis)
│   ├── Dockerfile              # Production image (python:3.12-slim, port 8000)
│   └── pyproject.toml          # Project metadata, dependencies, pytest config
│
└── android/                    # Android application (Kotlin + Compose, multi-module)
    ├── app/                    # Application shell and navigation host
    ├── feature/
    │   ├── auth/               # Login and authentication screens
    │   ├── vault/              # Document vault listing
    │   ├── capture/            # Camera capture flow
    │   └── ask/                # Natural language Q&A interface
    ├── core/
    │   ├── ui/                 # Shared Compose design system components
    │   ├── network/            # Retrofit + OkHttp API client
    │   ├── database/           # Room local database
    │   ├── upload/             # Upload coordination (WorkManager)
    │   └── util/               # Shared utilities
    └── gradle/libs.versions.toml  # Version catalog
```
