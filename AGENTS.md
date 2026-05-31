<!-- SPECKIT START -->
For additional context about technologies to be used, project structure,
shell commands, and other important information, read the current plan
<!-- SPECKIT END -->

<!-- GSD:project-start source:PROJECT.md -->
## Project

**Ozerly**

Ozerly is a smart personal document assistant for households. Users upload PDFs, photos, and scans of leases, policies, warranties, receipts, bills, subscriptions, and manuals; Ozerly organizes them into a persistent private vault, extracts key facts into structured cards, answers natural language questions with exact source citations, and helps users act through reminders, email drafts, cancellation templates, and summaries.

The MVP is Android-first with a scoped web companion for desktop uploads, vault review, and operations. The repository is currently planning-only: no backend, Android, or web runtime code has been scaffolded yet.

**Core Value:** Users can trust Ozerly to turn their own household documents into cited answers and useful next actions without reading every document themselves.

### Constraints

- **Platform sequence**: Android MVP first, iOS follow-up, scoped web portal alongside MVP — reduces execution risk while targeting the primary mobile capture workflow.
- **Trust architecture**: Answers must be grounded strictly in uploaded documents with exact citations — this is the product's trust mechanism and liability boundary.
- **Privacy**: User documents cannot be used for model training; per-user isolation, encryption, and deletion must be enforced architecturally, not only promised in policy.
- **Compliance**: GDPR/CCPA right-to-erasure must delete source files, OCR output, chunks, embeddings, entity cards, and session logs; deletion verification is a launch gate.
- **Performance**: Upload-to-card should complete within 30 seconds for standard PDFs and good photos; cited answers should return within 10 seconds p95.
- **Business model**: Freemium subscription with Free proving the core value loop and Pro unlocking expanded storage, full proactive dashboard, automated follow-ups, and advanced reminders.
- **Unit economics**: LLM plus infrastructure cost per active Pro user should stay at or below $3/month before scaling paid acquisition.
- **Store compliance**: Android MVP must satisfy Google Play data safety, camera/storage permission justification, target API, and content rating requirements.
- **Repository state**: Treat BMad and GSD artifacts as planning sources, not implementation proof; product scaffolding still needs to be created.
<!-- GSD:project-end -->

<!-- GSD:stack-start source:codebase/STACK.md -->
## Technology Stack

## Repository Status
- Documentation/planning repository. The top-level tree contains `docs/`, `_bmad-output/`, `_bmad/`, `.specify/`, `.agents/`, `.claude/`, and `.planning/`.
- No application source directories are present for the planned product codebases: `backend/`, `android/`, and `web/` are described in `_bmad-output/planning-artifacts/architecture.md` but do not exist in the workspace.
- No package/runtime manifests were detected at the repository root or current application paths: `package.json`, `pyproject.toml`, `requirements.txt`, `Cargo.toml`, `go.mod`, Gradle files, and lockfiles are absent.
- Existing executable code is tooling/scaffolding only: `_bmad/scripts/*.py`, `.specify/scripts/powershell/*.ps1`, and `.specify/extensions/git/scripts/*`.
## Languages
- Kotlin 2.2+ - Planned Android MVP app in `_bmad-output/planning-artifacts/architecture.md`.
- Python 3.12+ - Planned FastAPI backend and RAG pipeline in `_bmad-output/planning-artifacts/architecture.md`.
- TypeScript - Planned Next.js web portal in `_bmad-output/planning-artifacts/architecture.md`.
- Python 3.11+ - BMAD config resolution scripts in `_bmad/scripts/resolve_config.py` and `_bmad/scripts/resolve_customization.py`; both require stdlib `tomllib`.
- PowerShell - Spec Kit scripts in `.specify/scripts/powershell/` and `.specify/extensions/git/scripts/powershell/`.
- Bash - Spec Kit git-extension scripts in `.specify/extensions/git/scripts/bash/`.
- HTML/CSS - Static UX direction artifact at `_bmad-output/planning-artifacts/ux-design-directions.html`.
- Markdown/TOML/YAML/JSON - Planning, configuration, workflow, and manifest files across `docs/`, `_bmad/`, `_bmad-output/`, and `.specify/`.
## Runtime
- No application runtime is installed or configured by project manifests.
- Spec Kit is configured for Codex with PowerShell scripts in `.specify/integration.json` and `.specify/init-options.json`.
- BMAD tooling is configured through `_bmad/config.toml`, `_bmad/custom/config.toml`, and generated manifests under `_bmad/_config/`.
- Product package managers are not detected.
- Planned web setup uses `npx create-next-app@latest` and `npx shadcn@latest init` per `_bmad-output/planning-artifacts/architecture.md`.
- Planned backend setup uses `copier copy https://github.com/fastapi/full-stack-fastapi-template ozerly-backend --trust` per `_bmad-output/planning-artifacts/architecture.md`.
- Lockfile: missing for product code. No `package-lock.json`, `pnpm-lock.yaml`, `yarn.lock`, Gradle lockfile, `poetry.lock`, or `uv.lock` detected.
## Frameworks
- BMAD - Planning and agent workflow artifacts stored in `_bmad/`, `_bmad-output/planning-artifacts/`, and `_bmad-output/test-artifacts/`.
- Spec Kit 0.8.10.dev0 - Installed with Codex integration in `.specify/integration.json` and `.specify/init-options.json`.
- Spec Kit Git extension - Git initialization, branch numbering, validation, remote detection, and auto-commit hooks in `.specify/extensions/git/README.md` and `.specify/extensions/git/git-config.yml`.
- NowInAndroid architecture starter - Planned reference architecture in `_bmad-output/planning-artifacts/architecture.md`.
- Kotlin 2.2+ with coroutines and Flows - Planned Android app language/runtime.
- Jetpack Compose + Compose BOM 2026.05.00 + Material 3 - Planned Android UI foundation.
- Hilt - Planned dependency injection.
- Jetpack Navigation 2 for Compose - Planned navigation and deep-link support.
- CameraX - Planned camera capture.
- WorkManager - Planned offline upload queue and OCR pipeline initiation.
- Room SQLite - Planned local persistence for cached vault cards and upload queue.
- Retrofit 2 + OkHttp + kotlinx.serialization - Planned REST client and auth-token injection.
- FastAPI 0.136+ - Planned async REST API framework.
- Python 3.12+ - Planned backend runtime.
- SQLModel + PostgreSQL + Alembic - Planned relational schema and migrations.
- pydantic-settings - Planned configuration layer in `backend/app/core/config.py` per architecture.
- Docker + Docker Compose - Planned local backend development and containerization.
- LlamaIndex - Planned indexing, chunking, and retrieval orchestration.
- sentence-transformers and OpenAI embeddings - Planned dense embedding options; final architecture selects OpenAI `text-embedding-3-small`.
- rank-bm25 - Planned lexical retrieval.
- PyMuPDF / pdfplumber - Planned PDF text extraction.
- slowapi + Redis - Planned API rate limiting.
- Next.js 16.2 App Router - Planned scoped web portal.
- React 19 - Planned web UI runtime.
- Tailwind CSS v4 - Planned CSS-first styling.
- shadcn/ui on Radix UI primitives - Planned component layer.
- Turbopack - Planned default bundler from Next.js setup.
- Current repository: no test runner manifest is configured for product code.
- Planned Android testing: JUnit 5, Espresso, Compose testing per `_bmad-output/planning-artifacts/architecture.md`.
- Planned backend testing: FastAPI template testing plus unit/integration suites described under `backend/tests/` in `_bmad-output/planning-artifacts/architecture.md`.
- Planned test architecture support: BMAD TEA configuration in `_bmad/config.toml` references auto-detected test stacks, Playwright utilities enabled, PactJS disabled.
## Key Dependencies
- Python stdlib `argparse`, `json`, `sys`, `pathlib`, `tomllib` - Used by `_bmad/scripts/resolve_config.py`.
- PowerShell scripts - Used by `.specify/scripts/powershell/*.ps1` and `.specify/extensions/git/scripts/powershell/*.ps1`.
- Firebase Auth - Planned identity provider and backend JWT validation.
- Firebase Cloud Messaging - Planned Android push notification delivery.
- Google Cloud Vision API - Planned cloud OCR dependency for MVP.
- Qdrant Cloud - Planned vector database with collection-per-user isolation.
- OpenAI `text-embedding-3-small` - Planned embedding model.
- OpenAI GPT-4o-mini - Planned primary grounded answer generation model.
- Cloud SQL PostgreSQL 16 - Planned managed relational database.
- Google Cloud Storage - Planned raw document and OCR output storage.
- Google Cloud Tasks - Planned async processing queue.
- Google Cloud KMS - Planned per-user encryption key management and cryptographic erasure.
- Redis - Planned answer cache and rate-limiting backing store.
- Stripe - Planned Android/web subscription billing.
- RevenueCat - Planned iOS follow-up subscription abstraction for Apple IAP.
- Sentry - Planned backend and Android error tracking.
## Configuration
- Current workflow configuration is file-based:
- No `.env` contents were read. No product `.env.example` exists because product code directories are not scaffolded.
- Product build config files are not present.
- Planned backend build/config files include `backend/pyproject.toml`, `backend/Dockerfile`, `backend/docker-compose.yml`, `backend/alembic.ini`, and `backend/.env.example` per `_bmad-output/planning-artifacts/architecture.md`.
- Planned Android build/config files include `android/build.gradle.kts`, `android/settings.gradle.kts`, and `android/gradle/libs.versions.toml` per `_bmad-output/planning-artifacts/architecture.md`.
- Planned web build/config files include `web/package.json`, `web/next.config.ts`, `web/tailwind.config.ts`, `web/tsconfig.json`, and `web/components.json` per `_bmad-output/planning-artifacts/architecture.md`.
- Brand tokens and design rules live in `docs/branding/DESIGN.md`.
- Raster brand assets are present in `docs/branding/primary_logo.png`, `docs/branding/icon_only.png`, `docs/branding/horizontal_lockup.png`, and `docs/branding/app_icon.png`.
- UX planning artifacts are in `_bmad-output/planning-artifacts/ux-design-specification.md` and `_bmad-output/planning-artifacts/ux-design-directions.html`.
## Platform Requirements
- Current repository workflows require a shell capable of PowerShell and Git for Spec Kit commands.
- BMAD helper scripts require Python 3.11+ where used.
- Planned backend development requires Python 3.12+, Docker, Docker Compose, PostgreSQL tooling, and access to managed service SDK credentials.
- Planned Android development requires Android Studio/Gradle, Kotlin 2.2+, Android API 26+ minimum support, and current Play Store target API compliance.
- Planned web development requires Node/npm tooling compatible with Next.js 16.2 and React 19.
- Planned production platform is Google Cloud Platform for backend infrastructure: Cloud Run, Cloud SQL, GCS, Cloud Tasks, Cloud KMS, Cloud Logging, and Cloud Monitoring.
- Planned Android MVP distribution targets Google Play.
- Planned web portal deployment uses Vercel preview and production deploys.
- Planned CI/CD uses GitHub Actions for backend, Android, and web pipelines.
## Implementation Gaps
- No `backend/` FastAPI implementation.
- No `android/` Kotlin/Compose project.
- No `web/` Next.js project.
- No database schema, migrations, API routes, SDK clients, service integrations, CI workflow files, Docker files, or tests for the product.
- No package manifests or dependency lockfiles for product code.
- `_bmad-output/planning-artifacts/architecture.md` is the authoritative planned stack and architecture.
- `_bmad-output/planning-artifacts/prd.md` is the authoritative product scope and integration requirements.
- `docs/IR_aspect/ozerly_ir_aspect_markdown.md` contains an earlier/educational IR implementation option set and is less final than the architecture document.
<!-- GSD:stack-end -->

<!-- GSD:conventions-start source:CONVENTIONS.md -->
## Conventions

## Repository State
## Naming Patterns
- Python backend files should use `snake_case`: `documents_service.py`, `ocr_pipeline.py`, `qa_router.py`. Evidence: `_bmad-output/planning-artifacts/architecture.md`.
- Kotlin Android files should use `PascalCase`: `VaultViewModel.kt`, `QAScreen.kt`, `DocumentRepository.kt`. Evidence: `_bmad-output/planning-artifacts/architecture.md`.
- Web portal components should use `PascalCase.tsx`: `DocumentCard.tsx`, `VaultBrowser.tsx`; hooks should use `use{Feature}.ts`: `useDocuments.ts`, `useAuth.ts`; utility files should use `camelCase.ts`: `formatDate.ts`, `buildSignedUrl.ts`. Evidence: `_bmad-output/planning-artifacts/architecture.md`.
- Next.js App Router route files should be `page.tsx`, not `index.tsx`. Evidence: `_bmad-output/planning-artifacts/architecture.md`.
- Spec Kit branch names should use either sequential `001-feature-name` or timestamp `20260319-143022-feature-name` formats. The installed configuration uses sequential numbering. Evidence: `.specify/extensions/git/git-config.yml`, `.specify/extensions/git/commands/speckit.git.validate.md`.
- Python functions should use `snake_case`: `get_document`, `build_collection_name`. Evidence: `_bmad-output/planning-artifacts/architecture.md`.
- Kotlin functions should use `camelCase`: `uploadDocument`. Evidence: `_bmad-output/planning-artifacts/architecture.md`.
- TypeScript utility functions/files should use `camelCase`: `formatDate`, `buildSignedUrl`. Evidence: `_bmad-output/planning-artifacts/architecture.md`.
- Python variables should use `snake_case`: `user_id`, `chunk_confidence`. Evidence: `_bmad-output/planning-artifacts/architecture.md`.
- Kotlin variables should use `camelCase`: `userId`, `chunkConfidence`. Evidence: `_bmad-output/planning-artifacts/architecture.md`.
- Kotlin constants should use `SCREAMING_SNAKE_CASE`: `MAX_DOCUMENT_SIZE_BYTES`, `POLL_INTERVAL_MS`. Evidence: `_bmad-output/planning-artifacts/architecture.md`.
- JSON payload fields across API, FCM, and Cloud Tasks should always use `snake_case`: `user_id`, `document_id`, `ocr_confidence`, `created_at`. Never use `camelCase` in JSON payloads. Evidence: `_bmad-output/planning-artifacts/architecture.md`.
- Python classes should use `PascalCase`: `DocumentService`, `OCRPipeline`, `QAService`. Evidence: `_bmad-output/planning-artifacts/architecture.md`.
- Pydantic schemas should follow `{Entity}{Purpose}`: `DocumentCreateRequest`, `DocumentResponse`, `DocumentDB`. Evidence: `_bmad-output/planning-artifacts/architecture.md`.
- Kotlin ViewModels should follow `{Feature}ViewModel`: `VaultViewModel`, `QAViewModel`, `UploadViewModel`. Evidence: `_bmad-output/planning-artifacts/architecture.md`.
- Kotlin UI state classes should follow `{Feature}UiState`: `VaultUiState`, `QAUiState`. Shared ViewModel state should flow through the planned `UiState<T>` sealed class in `core/util/UiState.kt`. Evidence: `_bmad-output/planning-artifacts/architecture.md`.
- Kotlin repositories should follow `{Entity}Repository`: `DocumentRepository`, `QARepository`. Evidence: `_bmad-output/planning-artifacts/architecture.md`.
## Code Style
- Not detected in current repository: no `.prettierrc`, `biome.json`, `pyproject.toml`, Gradle config, or formatter config is present.
- Future web implementation should use the formatter conventions bundled with `create-next-app` plus TypeScript strict mode and Tailwind CSS v4. Evidence: `_bmad-output/planning-artifacts/architecture.md`.
- Future backend implementation should follow standard Python formatting configured in the selected FastAPI template once `backend/pyproject.toml` exists. Evidence: `_bmad-output/planning-artifacts/architecture.md`.
- Future Android implementation should follow Kotlin/Gradle formatting from the NowInAndroid-style scaffold once `android/` exists. Evidence: `_bmad-output/planning-artifacts/architecture.md`.
- Not detected in current repository: no ESLint, Ruff, Black, ktlint, Detekt, Gradle, or package config exists.
- Planned CI requires lint stages for backend, Android, and web: backend lint before tests/build, Android lint before unit tests/build, and web lint before tests/deploy. Evidence: `_bmad-output/planning-artifacts/architecture.md`.
- Spec Kit task generation includes a setup task for linting and formatting tools. Evidence: `.specify/templates/tasks-template.md`.
## Import Organization
- Web portal should use the `@/*` import alias from the planned `create-next-app` command. Evidence: `_bmad-output/planning-artifacts/architecture.md`.
- No current `tsconfig.json` exists, so the alias is planned only.
## API and Data Conventions
- Use plural nouns for resources: `/api/v1/documents`, `/api/v1/users`, `/api/v1/sessions`. Evidence: `_bmad-output/planning-artifacts/architecture.md`.
- Prefix all API routes with `/api/v1/`. Evidence: `_bmad-output/planning-artifacts/architecture.md`.
- Use path parameters with descriptive snake_case identifiers: `/api/v1/documents/{document_id}`. Evidence: `_bmad-output/planning-artifacts/architecture.md`.
- Use `snake_case` query parameters: `page_size`, `document_category`. Evidence: `_bmad-output/planning-artifacts/architecture.md`.
- Use verb-noun action routes where needed: `/api/v1/documents/{id}/reprocess`, `/api/v1/account/delete`. Evidence: `_bmad-output/planning-artifacts/architecture.md`.
- Successful API responses should use the documented envelope with `data` and `meta`, including `request_id` and `timestamp`. Evidence: `_bmad-output/planning-artifacts/architecture.md`.
- API errors should use RFC 7807 Problem Details fields: `type`, `title`, `status`, `detail`, `instance`. Evidence: `_bmad-output/planning-artifacts/architecture.md`.
- PostgreSQL tables should use plural `snake_case`: `users`, `documents`, `entity_cards`, `session_logs`, `audit_trail`, `chunks`, `confidence_thresholds`. Evidence: `_bmad-output/planning-artifacts/architecture.md`.
- Columns should use `snake_case`: `user_id`, `created_at`, `ocr_confidence`, `document_category`. Evidence: `_bmad-output/planning-artifacts/architecture.md`.
- Foreign keys should use `{referenced_singular}_id`: `user_id`, `document_id`. Evidence: `_bmad-output/planning-artifacts/architecture.md`.
- Timestamps should be `created_at` and `updated_at`. Evidence: `_bmad-output/planning-artifacts/architecture.md`.
- Indexes should use `idx_{table}_{columns}`: `idx_documents_user_id`, `idx_chunks_document_id`. Evidence: `_bmad-output/planning-artifacts/architecture.md`.
- Soft delete should use `deleted_at TIMESTAMPTZ NULL`, not `is_deleted`. Evidence: `_bmad-output/planning-artifacts/architecture.md`.
- Collection names should use `user_{user_id_no_hyphens}`. Evidence: `_bmad-output/planning-artifacts/architecture.md`.
- Always construct collection names through planned `core/qdrant.py:build_collection_name(user_id)`. Do not construct Qdrant collection names inline. Evidence: `_bmad-output/planning-artifacts/architecture.md`.
## Error Handling
- Use RFC 7807 Problem Details for API errors. Evidence: `_bmad-output/planning-artifacts/architecture.md`.
- Represent OCR uncertainty as a recoverable product state, not a system error. Use non-alarming language and keep the user path forward visible. Evidence: `_bmad-output/planning-artifacts/prd.md`, `_bmad-output/planning-artifacts/ux-design-specification.md`.
- Do not generate Q&A answers without retrievable source passages. Return a no-result state with a prompt to upload the missing document type. Evidence: `_bmad-output/planning-artifacts/prd.md`.
- OCR and LLM unavailability should degrade gracefully: uploads remain queued, vault browsing remains available, and no upload is silently lost. Evidence: `_bmad-output/planning-artifacts/prd.md`.
## Logging
- Maintain a full Q&A session audit trail containing query, retrieved passages, OCR confidence scores, generated answer text, and confidence flag state. Evidence: `_bmad-output/planning-artifacts/prd.md`.
- The deletion pipeline must write verifiable audit evidence that source files and embeddings were removed. Evidence: `_bmad-output/planning-artifacts/prd.md`, `_bmad-output/planning-artifacts/architecture.md`.
- Admin/support workflows require incident logging for answer quality issues. Evidence: `_bmad-output/planning-artifacts/prd.md`.
- Future backend logging should align with FastAPI/GCP observability once `backend/` is scaffolded; no concrete logger is configured in this repo.
## Comments
- Current repository content is mostly Markdown planning documentation; there is no source code comment style to inspect.
- In future code, comment cross-cutting safety boundaries where an implementation must not be duplicated: GDPR deletion cascade in `services/deletion_service.py`, Qdrant collection naming in `core/qdrant.py`, and confidence threshold sourcing in `pipeline/confidence_pipeline.py`. Evidence: `_bmad-output/planning-artifacts/architecture.md`.
- Not detected. No TypeScript source exists.
## Function Design
## Module Design
- Put GDPR deletion logic only in planned `backend/app/services/deletion_service.py`; never duplicate deletion logic across routers, workers, or admin code. Evidence: `_bmad-output/planning-artifacts/architecture.md`.
- Put Qdrant collection naming only in planned `backend/app/core/qdrant.py`. Evidence: `_bmad-output/planning-artifacts/architecture.md`.
- Put confidence threshold interpretation in planned `backend/app/pipeline/confidence_pipeline.py`; read thresholds from DB, never hardcode float values. Evidence: `_bmad-output/planning-artifacts/architecture.md`.
- Enforce freemium gating at the backend auth/middleware layer; UI gates are display-only. Evidence: `_bmad-output/planning-artifacts/architecture.md`.
- Use `core/ui/theme/OzerlyTheme.kt` as the single Android MaterialTheme override. Evidence: `_bmad-output/planning-artifacts/architecture.md`.
## Process Conventions
- `AGENTS.md` and `CLAUDE.md` instruct agents to read the current plan for technologies, project structure, shell commands, and other important information.
- Feature branch generation should produce concise 2-4 word action-noun branch names, preserving technical terms and acronyms. Evidence: `.specify/extensions/git/commands/speckit.git.feature.md`.
- Spec Kit tasks must include exact file paths and group work by independently testable user story. Evidence: `.specify/templates/tasks-template.md`.
- Auto-commit hooks are installed but disabled by default. Evidence: `.specify/extensions/git/git-config.yml`.
- Planning artifacts live in `_bmad-output/planning-artifacts/`. Evidence: `_bmad/config.toml`.
- Test artifacts are configured to live in `_bmad-output/test-artifacts/`. Evidence: `_bmad/config.toml`, `_bmad/tea/config.yaml`.
- Project knowledge lives in `docs/`. Evidence: `_bmad/config.toml`.
- Use the "Lively Intelligence" brand system from `docs/branding/DESIGN.md`.
- Use Manrope typography, 8px spacing base, large rounded cards/panels, pill-shaped buttons/chips, and the documented color tokens from `docs/branding/DESIGN.md`.
- For Android, map the brand tokens through Material 3. For web, express the same tokens as Tailwind/CSS custom properties. Evidence: `_bmad-output/planning-artifacts/ux-design-specification.md`.
<!-- GSD:conventions-end -->

<!-- GSD:architecture-start source:ARCHITECTURE.md -->
## Architecture

## Current Implementation Status
- Root contains project context only: `AGENTS.md`, `CLAUDE.md`, `docs/`, `_bmad-output/planning-artifacts/`, `_bmad/`, `.specify/`, `.agents/`, `.claude/`, and `.planning/`.
- No implemented `backend/`, `android/`, `web/`, `.github/workflows/`, package manifests, Gradle files, FastAPI files, Next.js files, Dockerfiles, or source/test directories were detected.
- BMad architecture explicitly defines a planned monorepo structure in `_bmad-output/planning-artifacts/architecture.md`, but those directories do not exist yet in the repository.
- Spec Kit is installed and configured for Codex in `.specify/integration.json` and `.specify/init-options.json`; the constitution in `.specify/memory/constitution.md` is still placeholder text.
## Pattern Overview
- Android-first mobile app, scoped web companion, and Python backend are planned as separate top-level applications.
- Backend is planned around FastAPI REST APIs, asynchronous document processing, hybrid retrieval, and strict source-grounded answer generation.
- Architecture is designed around privacy and compliance boundaries: per-user isolation, encrypted document storage, audit trails, and GDPR/CCPA deletion cascades.
- Current repository acts as the planning/control layer: BMad artifacts define product and architecture, Spec Kit provides workflow scaffolding, and docs capture brand/IR context.
## Layers
- Purpose: Product, UX, architecture, and implementation guidance.
- Location: `_bmad-output/planning-artifacts/`
- Contains: `_bmad-output/planning-artifacts/product-brief-ozerly.md`, `_bmad-output/planning-artifacts/prd.md`, `_bmad-output/planning-artifacts/ux-design-specification.md`, `_bmad-output/planning-artifacts/architecture.md`, `_bmad-output/planning-artifacts/ux-design-directions.html`.
- Depends on: `docs/branding/DESIGN.md`, `docs/IR_aspect/ozerly_ir_aspect_markdown.md`, `docs/IR_aspect/ozerly_mvp_ir_matrix.md`.
- Used by: Future implementation planning and GSD/Speckit/BMad agents.
- Purpose: Agent/workflow scaffolding for planning and implementation commands.
- Location: `_bmad/`, `.specify/`, `.agents/`, `.claude/`
- Contains: BMad configuration in `_bmad/config.toml`, Spec Kit scripts/templates in `.specify/`, installed skills mirrored under `.agents/skills/` and `.claude/skills/`.
- Depends on: Local workflow tool installations, not application runtime code.
- Used by: Codex/Claude/BMad/Spec Kit workflows.
- Purpose: Product knowledge, design system, branding assets, and IR analysis.
- Location: `docs/`
- Contains: `docs/branding/DESIGN.md`, brand PNG assets in `docs/branding/`, IR technical notes in `docs/IR_aspect/`.
- Depends on: No application source.
- Used by: UX specification, planned Android theme, planned web design tokens, future product implementation.
- Purpose: REST API, authentication, document ingestion, RAG pipeline, job worker, storage integrations, subscriptions, admin operations.
- Planned location: `backend/`
- Planned contains: FastAPI app under `backend/app/`, routers under `backend/app/api/v1/`, business services under `backend/app/services/`, RAG/document processing under `backend/app/pipeline/`, integration clients under `backend/app/core/`, Cloud Tasks worker under `backend/app/worker/`, tests under `backend/tests/`.
- Depends on: Firebase Auth, Cloud SQL PostgreSQL, GCS, Cloud Tasks, Cloud Vision, Qdrant, OpenAI, Redis, Cloud KMS, Stripe.
- Used by: Planned Android app, planned web portal, background workers, admin operations.
- Status: Not implemented in current repository.
- Purpose: Android MVP with capture, upload queue, vault, Q&A, actions, proactive dashboard, notifications.
- Planned location: `android/`
- Planned contains: Compose app under `android/app/`, feature modules under `android/feature/`, shared data/network/database/UI utilities under `android/core/`.
- Depends on: Firebase Auth, FCM, CameraX, WorkManager, Room, Retrofit/OkHttp, backend REST API.
- Used by: End users as the primary MVP surface.
- Status: Not implemented in current repository.
- Purpose: Scoped desktop upload, vault review, and admin/ops portal.
- Planned location: `web/`
- Planned contains: Next.js App Router under `web/src/app/`, shadcn/Radix UI components under `web/src/components/`, hooks under `web/src/hooks/`, API/Firebase utilities under `web/src/lib/`.
- Depends on: Backend REST API, Firebase Auth, Tailwind CSS, Radix UI/shadcn.
- Used by: Users for desktop workflows and operators for admin/session audit workflows.
- Status: Not implemented in current repository.
## Planned Data Flow
- Planned backend state is persisted in Cloud SQL PostgreSQL, GCS, Qdrant, Redis cache, and audit logs.
- Planned Android state uses Room for offline vault card cache and upload queue, WorkManager for durable background processing, and `UiState<T>` sealed classes for ViewModel state.
- Planned web state is expected to use Next.js client/server boundaries plus shared API hooks.
- Current repository state is documentation-only; no application state management exists.
## Key Abstractions
- Purpose: Persistent per-user document corpus.
- Evidence: Defined in `_bmad-output/planning-artifacts/prd.md` and `_bmad-output/planning-artifacts/architecture.md`.
- Planned examples: `backend/app/api/v1/documents_router.py`, `backend/app/services/documents_service.py`, `android/feature/vault/`, `web/src/app/vault/page.tsx`.
- Pattern: Upload once, process asynchronously, store structured card metadata and searchable chunks.
- Purpose: Source-grounded answers over user documents.
- Evidence: `_bmad-output/planning-artifacts/architecture.md`, `docs/IR_aspect/ozerly_ir_aspect_markdown.md`, `docs/IR_aspect/ozerly_mvp_ir_matrix.md`.
- Planned examples: `backend/app/pipeline/ocr_pipeline.py`, `backend/app/pipeline/chunking_pipeline.py`, `backend/app/pipeline/embedding_pipeline.py`, `backend/app/services/qa_service.py`, `backend/app/core/qdrant.py`.
- Pattern: OCR/text extraction, preprocessing, classification, chunking, BM25 index, vector index, hybrid retrieval, ranking/re-ranking, grounded LLM generation, citations.
- Purpose: Prevent cross-user retrieval and simplify deletion.
- Evidence: `_bmad-output/planning-artifacts/architecture.md`.
- Planned examples: `backend/app/core/qdrant.py`, `backend/app/core/kms.py`, `backend/app/core/storage.py`, `backend/app/core/auth.py`.
- Pattern: Firebase UID from verified JWT only; collection-per-user Qdrant; GCS per-user prefixes; per-user encryption key management.
- Purpose: Make answers verifiable and communicate uncertainty.
- Evidence: `_bmad-output/planning-artifacts/prd.md`, `_bmad-output/planning-artifacts/ux-design-specification.md`.
- Planned examples: `backend/app/pipeline/confidence_pipeline.py`, `android/core/ui/components/CitationChip.kt`, `android/core/ui/components/ConfidenceLabel.kt`, `web/src/components/shared/CitationChip.tsx`.
- Pattern: Store confidence per field and passage, include inline citation chips, display stronger warning for legal/insurance/financial low-confidence cases.
- Purpose: Manage AI-assisted planning and implementation.
- Examples: `.specify/scripts/powershell/*.ps1`, `.specify/templates/*.md`, `_bmad/config.toml`, `_bmad-output/planning-artifacts/*.md`, `.agents/skills/`, `.claude/skills/`.
- Pattern: Generated workflow assets live outside application code and should not be treated as product runtime.
## Entry Points
- Location: `AGENTS.md`, `CLAUDE.md`
- Triggers: Codex/Claude agent startup.
- Responsibilities: Direct agents to read the current Spec Kit plan for technology, project structure, shell commands, and important context.
- Status: Both files contain the same minimal Spec Kit instruction block.
- Location: `_bmad-output/planning-artifacts/architecture.md`
- Triggers: Architecture and implementation planning.
- Responsibilities: Defines planned stack, monorepo layout, boundaries, data flows, API patterns, deletion cascade, and first implementation priorities.
- Status: Completed planning artifact.
- Location: `_bmad-output/planning-artifacts/prd.md`
- Triggers: Scope, feature, and acceptance planning.
- Responsibilities: Defines 48 functional requirements, non-functional requirements, MVP scope, phased development, and user journeys.
- Location: `_bmad-output/planning-artifacts/ux-design-specification.md`
- Triggers: UI implementation and visual design.
- Responsibilities: Defines Android-first UX, core flows, Material 3 design system mapping, chosen home direction, citation/action patterns.
- Location: `.specify/`
- Triggers: Spec Kit commands and templates.
- Responsibilities: Provides workflow scripts, templates, integration manifests, and placeholder constitution.
## Error Handling
- Backend API errors use RFC 7807 Problem Details format with `type`, `title`, `status`, `detail`, and `instance`.
- Backend logs include structured JSON with `request_id` correlation.
- OCR/LLM outages degrade gracefully: uploads queue or remain processing, and Q&A shows a calm unavailable/no-result state instead of fabricating answers.
- Android upload fallback polls `GET /api/v1/documents/{id}/status` every 3 seconds up to 60 seconds when FCM is missed.
- Low-confidence results are not treated as red error states; UI uses human-language verification prompts.
## Cross-Cutting Concerns
- Scaffold the planned `backend/`, `android/`, and `web/` codebases before feature work.
- Add real package/build/test configuration for each platform.
- Replace placeholder `.specify/memory/constitution.md` content with actual project governance if Spec Kit will be used as an implementation gate.
- Create CI workflows under planned `.github/workflows/`.
- Convert planned diagrams/data flows into executable tests and contracts as implementation begins.
<!-- GSD:architecture-end -->

<!-- GSD:skills-start source:skills/ -->
## Project Skills

| Skill | Description | Path |
|-------|-------------|------|
| bmad-advanced-elicitation | 'Push the LLM to reconsider, refine, and improve its recent output. Use when user asks for deeper critique or mentions a known deeper critique method, e.g. socratic, first principles, pre-mortem, red team.' | `.claude/skills/bmad-advanced-elicitation/SKILL.md` |
| bmad-agent-analyst | Strategic business analyst and requirements expert. Use when the user asks to talk to Mary or requests the business analyst. | `.claude/skills/bmad-agent-analyst/SKILL.md` |
| bmad-agent-architect | System architect and technical design leader. Use when the user asks to talk to Winston or requests the architect. | `.claude/skills/bmad-agent-architect/SKILL.md` |
| bmad-agent-builder | Builds, edits or analyzes Agent Skills through conversational discovery. Use when the user requests to "Create an Agent", "Analyze an Agent" or "Edit an Agent". | `.claude/skills/bmad-agent-builder/SKILL.md` |
| bmad-agent-dev | Senior software engineer for story execution and code implementation. Use when the user asks to talk to Amelia or requests the developer agent. | `.claude/skills/bmad-agent-dev/SKILL.md` |
| bmad-agent-pm | Product manager for PRD creation and requirements discovery. Use when the user asks to talk to John or requests the product manager. | `.claude/skills/bmad-agent-pm/SKILL.md` |
| bmad-agent-tech-writer | Technical documentation specialist and knowledge curator. Use when the user asks to talk to Paige or requests the tech writer. | `.claude/skills/bmad-agent-tech-writer/SKILL.md` |
| bmad-agent-ux-designer | UX designer and UI specialist. Use when the user asks to talk to Sally or requests the UX designer. | `.claude/skills/bmad-agent-ux-designer/SKILL.md` |
| bmad-bmb-setup | Sets up BMad Builder module in a project. Use when the user requests to 'install bmb module', 'configure BMad Builder', or 'setup BMad Builder'. | `.claude/skills/bmad-bmb-setup/SKILL.md` |
| bmad-brainstorming | 'Facilitate interactive brainstorming sessions using diverse creative techniques and ideation methods. Use when the user says help me brainstorm or help me ideate.' | `.claude/skills/bmad-brainstorming/SKILL.md` |
| bmad-check-implementation-readiness | 'Validate PRD, UX, Architecture and Epics specs are complete. Use when the user says "check implementation readiness".' | `.claude/skills/bmad-check-implementation-readiness/SKILL.md` |
| bmad-checkpoint-preview | 'LLM-assisted human-in-the-loop review. Make sense of a change, focus attention where it matters, test. Use when the user says "checkpoint", "human review", or "walk me through this change".' | `.claude/skills/bmad-checkpoint-preview/SKILL.md` |
| bmad-cis-agent-brainstorming-coach | Elite brainstorming specialist for facilitated ideation sessions. Use when the user asks to talk to Carson or requests the Brainstorming Specialist. | `.claude/skills/bmad-cis-agent-brainstorming-coach/SKILL.md` |
| bmad-cis-agent-creative-problem-solver | Master problem solver for systematic problem-solving methodologies. Use when the user asks to talk to Dr. Quinn or requests the Master Problem Solver. | `.claude/skills/bmad-cis-agent-creative-problem-solver/SKILL.md` |
| bmad-cis-agent-design-thinking-coach | Design thinking maestro for human-centered design processes. Use when the user asks to talk to Maya or requests the Design Thinking Maestro. | `.claude/skills/bmad-cis-agent-design-thinking-coach/SKILL.md` |
| bmad-cis-agent-innovation-strategist | Disruptive innovation oracle for business model innovation and strategic disruption. Use when the user asks to talk to Victor or requests the Disruptive Innovation Oracle. | `.claude/skills/bmad-cis-agent-innovation-strategist/SKILL.md` |
| bmad-cis-agent-presentation-master | Visual communication and presentation expert for slide decks, pitch decks, and visual storytelling. Use when the user asks to talk to Caravaggio or requests the Presentation Expert. | `.claude/skills/bmad-cis-agent-presentation-master/SKILL.md` |
| bmad-cis-agent-storyteller | Master storyteller for compelling narratives using proven frameworks. Use when the user asks to talk to Sophia or requests the Master Storyteller. | `.claude/skills/bmad-cis-agent-storyteller/SKILL.md` |
| bmad-cis-design-thinking | 'Guide human-centered design processes using empathy-driven methodologies. Use when the user says "lets run design thinking" or "I want to apply design thinking"' | `.claude/skills/bmad-cis-design-thinking/SKILL.md` |
| bmad-cis-innovation-strategy | 'Identify disruption opportunities and architect business model innovation. Use when the user says "lets create an innovation strategy" or "I want to find disruption opportunities"' | `.claude/skills/bmad-cis-innovation-strategy/SKILL.md` |
| bmad-cis-problem-solving | 'Apply systematic problem-solving methodologies to complex challenges. Use when the user says "guide me through structured problem solving" or "I want to crack this challenge with guided problem solving techniques"' | `.claude/skills/bmad-cis-problem-solving/SKILL.md` |
| bmad-cis-storytelling | 'Craft compelling narratives using story frameworks. Use when the user says "help me with storytelling" or "I want to create a narrative through storytelling"' | `.claude/skills/bmad-cis-storytelling/SKILL.md` |
| bmad-code-review | 'Review code changes adversarially using parallel review layers (Blind Hunter, Edge Case Hunter, Acceptance Auditor) with structured triage into actionable categories. Use when the user says "run code review" or "review this code"' | `.claude/skills/bmad-code-review/SKILL.md` |
| bmad-correct-course | 'Manage significant changes during sprint execution. Use when the user says "correct course" or "propose sprint change"' | `.claude/skills/bmad-correct-course/SKILL.md` |
| bmad-create-architecture | 'Create architecture solution design decisions for AI agent consistency. Use when the user says "lets create architecture" or "create technical architecture" or "create a solution design"' | `.claude/skills/bmad-create-architecture/SKILL.md` |
| bmad-create-epics-and-stories | 'Break requirements into epics and user stories. Use when the user says "create the epics and stories list"' | `.claude/skills/bmad-create-epics-and-stories/SKILL.md` |
| bmad-create-prd | 'Create a PRD from scratch. Use when the user says "lets create a product requirements document" or "I want to create a new PRD"' | `.claude/skills/bmad-create-prd/SKILL.md` |
| bmad-create-story | 'Creates a dedicated story file with all the context the agent will need to implement it later. Use when the user says "create the next story" or "create story [story identifier]"' | `.claude/skills/bmad-create-story/SKILL.md` |
| bmad-create-ux-design | 'Plan UX patterns and design specifications. Use when the user says "lets create UX design" or "create UX specifications" or "help me plan the UX"' | `.claude/skills/bmad-create-ux-design/SKILL.md` |
| bmad-customize | Authors and updates customization overrides for installed BMad skills. Use when the user says 'customize bmad', 'override a skill', 'change agent behavior', or 'customize a workflow'. | `.claude/skills/bmad-customize/SKILL.md` |
| bmad-dev-story | 'Execute story implementation following a context filled story spec file. Use when the user says "dev this story [story file]" or "implement the next story in the sprint plan"' | `.claude/skills/bmad-dev-story/SKILL.md` |
| bmad-distillator | Lossless LLM-optimized compression of source documents. Use when the user requests to 'distill documents' or 'create a distillate'. | `.claude/skills/bmad-distillator/SKILL.md` |
| bmad-document-project | 'Document brownfield projects for AI context. Use when the user says "document this project" or "generate project docs"' | `.claude/skills/bmad-document-project/SKILL.md` |
| bmad-domain-research | 'Conduct domain and industry research. Use when the user says wants to do domain research for a topic or industry' | `.claude/skills/bmad-domain-research/SKILL.md` |
| bmad-edit-prd | 'Edit an existing PRD. Use when the user says "edit this PRD".' | `.claude/skills/bmad-edit-prd/SKILL.md` |
| bmad-editorial-review-prose | 'Clinical copy-editor that reviews text for communication issues. Use when user says review for prose or improve the prose' | `.claude/skills/bmad-editorial-review-prose/SKILL.md` |
| bmad-editorial-review-structure | 'Structural editor that proposes cuts, reorganization, and simplification while preserving comprehension. Use when user requests structural review or editorial review of structure' | `.claude/skills/bmad-editorial-review-structure/SKILL.md` |
| bmad-eval-runner | Run a skill's evals in a clean, isolated environment and report results. Use when the user wants to evaluate a skill, run evals, benchmark a skill, validate triggers, or grade skill outputs. | `.claude/skills/bmad-eval-runner/SKILL.md` |
| bmad-generate-project-context | 'Create project-context.md with AI rules. Use when the user says "generate project context" or "create project context"' | `.claude/skills/bmad-generate-project-context/SKILL.md` |
| bmad-help | 'Analyzes current state and user query to answer BMad questions or recommend the next skill(s) to use. Use when user asks for help, bmad help, what to do next, or what to start with in BMad.' | `.claude/skills/bmad-help/SKILL.md` |
| bmad-index-docs | 'Generates or updates an index.md to reference all docs in the folder. Use if user requests to create or update an index of all files in a specific folder' | `.claude/skills/bmad-index-docs/SKILL.md` |
| bmad-market-research | 'Conduct market research on competition and customers. Use when the user says they need market research' | `.claude/skills/bmad-market-research/SKILL.md` |
| bmad-module-builder | Plans, creates, and validates BMad modules. Use when the user requests to 'ideate module', 'plan a module', 'create module', 'build a module', or 'validate module'. | `.claude/skills/bmad-module-builder/SKILL.md` |
| bmad-party-mode | 'Orchestrates group discussions between installed BMAD agents, enabling natural multi-agent conversations where each agent is a real subagent with independent thinking. Use when user requests party mode, wants multiple agent perspectives, group discussion, roundtable, or multi-agent conversation about their project.' | `.claude/skills/bmad-party-mode/SKILL.md` |
| bmad-prfaq | Working Backwards PRFAQ challenge to forge product concepts. Use when the user requests to 'create a PRFAQ', 'work backwards', or 'run the PRFAQ challenge'. | `.claude/skills/bmad-prfaq/SKILL.md` |
| bmad-product-brief | Create or update product briefs through guided or autonomous discovery. Use when the user requests to create or update a Product Brief. | `.claude/skills/bmad-product-brief/SKILL.md` |
| bmad-qa-generate-e2e-tests | 'Generate end to end automated tests for existing features. Use when the user says "create qa automated tests for [feature]"' | `.claude/skills/bmad-qa-generate-e2e-tests/SKILL.md` |
| bmad-quick-dev | 'Implements any user intent, requirement, story, bug fix or change request by producing clean working code artifacts that follow the project''s existing architecture, patterns and conventions. Use when the user wants to build, fix, tweak, refactor, add or modify any code, component or feature.' | `.claude/skills/bmad-quick-dev/SKILL.md` |
| bmad-retrospective | 'Post-epic review to extract lessons and assess success. Use when the user says "run a retrospective" or "lets retro the epic [epic]"' | `.claude/skills/bmad-retrospective/SKILL.md` |
| bmad-review-adversarial-general | 'Perform a Cynical Review and produce a findings report. Use when the user requests a critical review of something' | `.claude/skills/bmad-review-adversarial-general/SKILL.md` |
| bmad-review-edge-case-hunter | 'Walk every branching path and boundary condition in content, report only unhandled edge cases. Orthogonal to adversarial review - method-driven not attitude-driven. Use when you need exhaustive edge-case analysis of code, specs, or diffs.' | `.claude/skills/bmad-review-edge-case-hunter/SKILL.md` |
| bmad-shard-doc | 'Splits large markdown documents into smaller, organized files based on level 2 (default) sections. Use if the user says perform shard document' | `.claude/skills/bmad-shard-doc/SKILL.md` |
| bmad-sprint-planning | 'Generate sprint status tracking from epics. Use when the user says "run sprint planning" or "generate sprint plan"' | `.claude/skills/bmad-sprint-planning/SKILL.md` |
| bmad-sprint-status | 'Summarize sprint status and surface risks. Use when the user says "check sprint status" or "show sprint status"' | `.claude/skills/bmad-sprint-status/SKILL.md` |
| bmad-tea | Master Test Architect and Quality Advisor. Use when the user asks to talk to Murat or requests the Test Architect. | `.claude/skills/bmad-tea/SKILL.md` |
| bmad-teach-me-testing | 'Teach testing progressively through structured sessions. Use when user says "lets learn testing" or "I want to study test practices"' | `.claude/skills/bmad-teach-me-testing/SKILL.md` |
| bmad-technical-research | 'Conduct technical research on technologies and architecture. Use when the user says they would like to do or produce a technical research report' | `.claude/skills/bmad-technical-research/SKILL.md` |
| bmad-testarch-atdd | 'Generate red-phase acceptance test scaffolds using the TDD cycle. Use when the user says "lets write acceptance tests" or "I want to do ATDD"' | `.claude/skills/bmad-testarch-atdd/SKILL.md` |
| bmad-testarch-automate | 'Expand test automation coverage for codebase. Use when user says "lets expand test coverage" or "I want to automate tests"' | `.claude/skills/bmad-testarch-automate/SKILL.md` |
| bmad-testarch-ci | 'Scaffold CI/CD quality pipeline with test execution. Use when the user says "lets setup CI pipeline" or "I want to create quality gates"' | `.claude/skills/bmad-testarch-ci/SKILL.md` |
| bmad-testarch-framework | 'Initialize test framework with Playwright or Cypress. Use when the user says "lets setup test framework" or "I want to initialize testing framework"' | `.claude/skills/bmad-testarch-framework/SKILL.md` |
| bmad-testarch-nfr | 'Assess NFRs like performance security and reliability. Use when the user says "lets assess NFRs" or "I want to evaluate non-functional requirements"' | `.claude/skills/bmad-testarch-nfr/SKILL.md` |
| bmad-testarch-test-design | 'Create system-level or epic-level test plans. Use when the user says "lets design test plan" or "I want to create test strategy"' | `.claude/skills/bmad-testarch-test-design/SKILL.md` |
| bmad-testarch-test-review | 'Review test quality using best practices validation. Use when user says "lets review tests" or "I want to evaluate test quality"' | `.claude/skills/bmad-testarch-test-review/SKILL.md` |
| bmad-testarch-trace | 'Generate traceability matrix and quality gate decision. Use when the user says "lets create traceability matrix" or "I want to analyze test coverage"' | `.claude/skills/bmad-testarch-trace/SKILL.md` |
| bmad-validate-prd | 'Validate a PRD against standards. Use when the user says "validate this PRD" or "run PRD validation"' | `.claude/skills/bmad-validate-prd/SKILL.md` |
| bmad-workflow-builder | Builds, edits, and analyzes workflows and skills. Use when the user requests to "build a workflow", "modify a workflow", "quality check workflow", or "analyze skill". | `.claude/skills/bmad-workflow-builder/SKILL.md` |
| "speckit-analyze" | "Perform a non-destructive cross-artifact consistency and quality analysis across spec.md, plan.md, and tasks.md after task generation." | `.claude/skills/speckit-analyze/SKILL.md` |
| "speckit-checklist" | "Generate a custom checklist for the current feature based on user requirements." | `.claude/skills/speckit-checklist/SKILL.md` |
| "speckit-clarify" | "Identify underspecified areas in the current feature spec by asking up to 5 highly targeted clarification questions and encoding answers back into the spec." | `.claude/skills/speckit-clarify/SKILL.md` |
| "speckit-constitution" | "Create or update the project constitution from interactive or provided principle inputs, ensuring all dependent templates stay in sync." | `.claude/skills/speckit-constitution/SKILL.md` |
| speckit-git-commit | Auto-commit changes after a Spec Kit command completes | `.claude/skills/speckit-git-commit/SKILL.md` |
| speckit-git-feature | Create a feature branch with sequential or timestamp numbering | `.claude/skills/speckit-git-feature/SKILL.md` |
| speckit-git-initialize | Initialize a Git repository with an initial commit | `.claude/skills/speckit-git-initialize/SKILL.md` |
| speckit-git-remote | Detect Git remote URL for GitHub integration | `.claude/skills/speckit-git-remote/SKILL.md` |
| speckit-git-validate | Validate current branch follows feature branch naming conventions | `.claude/skills/speckit-git-validate/SKILL.md` |
| "speckit-implement" | "Execute the implementation plan by processing and executing all tasks defined in tasks.md" | `.claude/skills/speckit-implement/SKILL.md` |
| "speckit-plan" | "Execute the implementation planning workflow using the plan template to generate design artifacts." | `.claude/skills/speckit-plan/SKILL.md` |
| "speckit-specify" | "Create or update the feature specification from a natural language feature description." | `.claude/skills/speckit-specify/SKILL.md` |
| "speckit-tasks" | "Generate an actionable, dependency-ordered tasks.md for the feature based on available design artifacts." | `.claude/skills/speckit-tasks/SKILL.md` |
| "speckit-taskstoissues" | "Convert existing tasks into actionable, dependency-ordered GitHub issues for the feature based on available design artifacts." | `.claude/skills/speckit-taskstoissues/SKILL.md` |
<!-- GSD:skills-end -->

<!-- GSD:workflow-start source:GSD defaults -->
## GSD Workflow Enforcement

Before using Edit, Write, or other file-changing tools, start work through a GSD command so planning artifacts and execution context stay in sync.

Use these entry points:
- `/gsd-quick` for small fixes, doc updates, and ad-hoc tasks
- `/gsd-debug` for investigation and bug fixing
- `/gsd-execute-phase` for planned phase work

Do not make direct repo edits outside a GSD workflow unless the user explicitly asks to bypass it.
<!-- GSD:workflow-end -->

<!-- GSD:profile-start -->
## Developer Profile

> Profile not yet configured. Run `/gsd-profile-user` to generate your developer profile.
> This section is managed by `generate-claude-profile` -- do not edit manually.
<!-- GSD:profile-end -->
