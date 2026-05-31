<!-- generated-by: gsd-doc-writer -->
# Getting Started — Ozerly

This guide takes you from a fresh checkout to a running local backend and a buildable Android app.

---

## Prerequisites

### Backend

| Requirement | Version | Notes |
|---|---|---|
| Python | `>= 3.11` (3.12 used in CI) | `pyproject.toml` `requires-python` |
| [`uv`](https://github.com/astral-sh/uv) | any recent release | Recommended package manager; plain `pip` also works |
| Docker + Docker Compose | any recent release | Required to run PostgreSQL, Qdrant, and Redis locally |
| Git | any | For cloning the repository |

**External accounts required before first run:**

- A **Google Cloud Platform** project with Cloud Vision API, Cloud Storage, and Cloud KMS enabled, and a service-account JSON key downloaded
- A **Firebase** project with Authentication enabled and the same GCP project linked
- An **OpenAI** API key (embeddings + inference)

### Android

| Requirement | Version |
|---|---|
| Android Studio | Hedgehog or newer (recommended) |
| JDK | 17 (configured via `compileOptions` in `android/app/build.gradle.kts`) |
| Android SDK | `compileSdk 36`, `minSdk 26` |

---

## Installation Steps

### 1. Clone the repository

```bash
git clone <repo-url>
cd ozerly
```

### 2. Install backend dependencies

Using `uv` (recommended):

```bash
cd backend
uv pip install -e ".[dev]"
```

Using plain `pip`:

```bash
cd backend
pip install -e ".[dev]"
```

### 3. Configure environment variables

```bash
cp backend/.env.example backend/.env
```

Open `backend/.env` and fill in the required values. The minimum set needed to start the server:

| Variable | What to set |
|---|---|
| `FIREBASE_PROJECT_ID` | Your Firebase project ID |
| `GOOGLE_APPLICATION_CREDENTIALS` | Absolute path to your GCP service-account JSON file |
| `GCP_PROJECT_ID` | Your GCP project ID |
| `OPENAI_API_KEY` | Your OpenAI API key |
| `ADMIN_TOKEN` | Any strong secret string (the server refuses to start if this is blank or `changeme-admin-token`) |

All other variables have working local defaults (see `docs/guides/configuration.md` for the full reference).

### 4. Start local infrastructure

```bash
cd backend
docker compose up -d postgres qdrant redis
```

This starts:
- **PostgreSQL 16** on port `5432`
- **Qdrant** on ports `6333` (HTTP) and `6334` (gRPC)
- **Redis 7** on port `6379`

### 5. Apply database migrations

Run once before the first server start, and again after pulling migrations from the repository:

```bash
cd backend
uv run alembic upgrade head
```

> The server will refuse to start if the `qa_sessions` table is missing Phase 3 columns. Always run migrations before starting the API.

### 6. Build the Android app (optional)

Open the `android/` directory in Android Studio and sync the Gradle project. The debug build defaults to `http://127.0.0.1:8000/`, which is intended for local UAT with `adb reverse`.

For a physical device, connect the device over USB and run:

```bash
adb -s <device_id> reverse tcp:8000 tcp:8000
```

Then confirm `http://localhost:8000/docs` loads in the phone browser before testing the app.

For an emulator or intentional LAN testing, override the API base URL at build time:

```bash
cd android
./gradlew :app:assembleDebug -POZERLY_API_BASE_URL=http://10.0.2.2:8000/
```

---

## First Run

Start the API server:

```bash
cd backend
uv run uvicorn app.main:app --reload
```

The API is now available at:
- **REST API:** `http://localhost:8000`
- **Interactive docs (Swagger UI):** `http://localhost:8000/docs`
- **ReDoc:** `http://localhost:8000/redoc`

On startup the server will:
1. Initialize the Firebase Admin SDK using `GOOGLE_APPLICATION_CREDENTIALS`
2. Verify the `qa_sessions` schema (controlled by `startup_schema_check`, defaults to `True`)
3. Register LlamaIndex global settings for `gpt-4o-mini` and `text-embedding-3-small`

A successful startup produces log output ending with `Application startup complete.`

---

## Common Setup Issues

**Server refuses to start — `ADMIN_TOKEN` error**

```
ValueError: ADMIN_TOKEN must be set to a strong secret. Do not use the default value in production.
```

Set `ADMIN_TOKEN` in `backend/.env` to any strong secret string. The value `changeme-admin-token` is explicitly blocked.

**Migrations fail — `connection refused` on port 5432**

The PostgreSQL container is not running. Ensure Docker is running and execute:

```bash
cd backend
docker compose up -d postgres
```

Then re-run `uv run alembic upgrade head`.

**Server crashes on first Q&A request — embedding or LLM error**

`OPENAI_API_KEY` is missing or invalid. The key is not validated at startup — the error surfaces only when the embedding or inference path is first exercised. Check the value in `backend/.env`.

**`GOOGLE_APPLICATION_CREDENTIALS` not found**

The path must be an absolute path to an existing JSON file. Relative paths and `~` expansions are not resolved by the SDK. Update `backend/.env` with the full path, for example `/home/user/keys/service-account.json`.

**Android build fails — SDK not found**

Ensure the Android SDK is installed via Android Studio's SDK Manager and that `local.properties` in the `android/` directory contains a valid `sdk.dir` path. Android Studio sets this automatically on project open.

**Port conflict on 5432, 6333, or 6379**

Another process is using one of the required ports. Stop the conflicting service or update the port mapping in `backend/docker-compose.yml` and the corresponding environment variable in `backend/.env`.

---

## Next Steps

- **Development setup** — See `docs/guides/development.md` for build commands, code style, and branch conventions.
- **Running tests** — See `docs/guides/testing.md` for how to run the full test suite and coverage thresholds.
- **Environment variables** — See `docs/guides/configuration.md` for the complete variable reference, defaults, and per-environment override guidance.
- **API reference** — See `docs/api/` for endpoint documentation and request/response shapes.
- **Architecture** — See `docs/architecture/overview.md` for a component diagram and data-flow description.
