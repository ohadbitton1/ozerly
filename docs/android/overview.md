<!-- generated-by: gsd-doc-writer -->
# Android Module Overview

This document describes the feature and core modules that make up the Ozerly Android application. The app is structured as a multi-module Gradle project (`android/settings.gradle.kts`) with four feature modules under `android/feature/` and five core modules under `android/core/`.

---

## Feature Modules

Feature modules implement user-facing screens. Each follows the same pattern: a Compose screen file, a `@HiltViewModel`, and a Retrofit API service wired through a Hilt DI module that reuses the shared `Retrofit` singleton from `core:network`.

### `feature:auth`

**Purpose:** Handles Firebase Authentication — sign-up, sign-in, password reset, and the one-time privacy disclosure gate.

**Key files:**

| File | Role |
|---|---|
| `AuthViewModel.kt` | `@HiltViewModel` wrapping Firebase Auth SDK calls (`createUserWithEmailAndPassword`, `signInWithEmailAndPassword`, `sendPasswordResetEmail`). Emits `UiState<Unit>` from `core:util`. |
| `AuthPreferences.kt` | Jetpack DataStore singleton (`auth_prefs`) storing the `has_seen_privacy_disclosure` boolean flag. Injected into `AuthViewModel`. |
| `AuthUiState.kt` | Type alias: `typealias AuthUiState = UiState<Unit>`. |
| `PrivacyDisclosureScreen.kt` | One-time disclosure gate. Shown on first launch until the user taps "Continue"; `AuthPreferences.markShown()` is called and the flag is persisted. |
| `SignUpScreen.kt` | Email/password registration form. |
| `SignInScreen.kt` | Email/password sign-in form. |
| `PasswordResetScreen.kt` | Password reset email form. |

**Backend integration:** Firebase Auth is used directly from the Android SDK. No Ozerly backend endpoint is called for authentication itself; subsequent API calls to the backend use the Firebase ID token injected by `core:network`'s `AuthInterceptor`.

**State flow:** `AuthViewModel.uiState: StateFlow<UiState<Unit>>`
- `Empty` — initial, unattempted
- `Loading` — Firebase call in flight
- `Success(Unit)` — auth succeeded; screens navigate to the main app
- `Error(message, recoverable=true)` — recoverable validation or network error

---

### `feature:ask`

**Purpose:** Implements the conversational Q&A interface backed by the RAG pipeline. Users type questions about their household documents; the module calls `POST /api/v1/qa/ask` and renders the answer with confidence labels and source citations.

**Key files:**

| File | Role |
|---|---|
| `AskViewModel.kt` | `@HiltViewModel`. Manages the in-memory conversation thread as `StateFlow<List<QaMessageUiState>>`. Sends `QARequest` (including up to 4 prior turns), handles `QAResponse`, and discriminates `Answer`, `NoResult`, and `Error` display states. |
| `AskModels.kt` | Request/response data classes (`QARequest`, `QAResponse`, `QAApiResponse`, `PriorTurn`, `CitationChipData`). Sealed class `QaMessageUiState` (UserQuestion / Answer / Error / NoResult). Helper functions `toConfidenceLabel()`, `isNoResult()`, `isLlmUnavailable()`. |
| `QAApiService.kt` | Retrofit interface: `POST api/v1/qa/ask` returning `QAApiResponse`. |
| `AskScreen.kt` | Compose UI rendering the message thread, input field, citation chips, and follow-up suggestion chips. |
| `di/AskNetworkModule.kt` | Hilt module providing `QAApiService` by calling `retrofit.create(QAApiService::class.java)` on the shared `Retrofit` singleton. |

**Backend API contract:**

```
POST /api/v1/qa/ask
Body: { query, scoped_document_id?, prior_turns[], document_category }
Response: { data: { answer_text, citations[], confidence_level, warning_state,
            ocr_confidence_min, from_cache, follow_up_suggestions[], session_id,
            response_state } }
```

`response_state` discriminates `"success"`, `"no_result"`, `"partial_result"`, and `"technical_unavailable"`.

**Conversation scope:** Conversation state is ViewModel-only (cleared on process restart). Document scope (`scoped_document_id`) is persisted through `SavedStateHandle` so navigation back from Document Detail restores the scope.

**Confidence labels:**

| Backend value | Displayed label |
|---|---|
| `high` | High confidence |
| `medium` | Medium confidence - verify key details |
| `low` | Low confidence - check source |
| `none` | (label suppressed) |

**Error handling:** HTTP 502/503/504 and messages containing "service unavailable" surface the `QaMessageUiState.Error` card with `isLlmUnavailable=true`. All errors set `recoverable=true` so the user can continue typing.

---

### `feature:capture`

**Purpose:** Manages document ingestion — the entry-point bottom sheet, camera capture screen, file picker, upload confirmation, and the handoff to `core:upload` for background queuing.

**Key files:**

| File | Role |
|---|---|
| `CaptureViewModel.kt` | `@HiltViewModel`. Receives a `Uri` from camera or file picker, resolves MIME type and display name, then calls `UploadQueueRepository.enqueueUpload()`. Emits `CaptureUiState`. |
| `CaptureBottomSheet.kt` | M3 `ModalBottomSheet` shown when the user taps the vault FAB or an empty-state category chip. Offers two options: "Take Photo" and "Choose File". |
| `CameraCaptureScreen.kt` | In-app camera screen (CameraX). Produces a `Uri` for the captured image. |
| `UploadConfirmationScreen.kt` | Shown after enqueue succeeds (`CaptureUiState.Queued`). Starts a 1.5-second auto-return timer back to the vault. |

**UI states (`CaptureUiState`):**

| State | Meaning |
|---|---|
| `Idle` | No upload in progress |
| `Queuing` | Room insert and WorkManager enqueue in progress |
| `Queued(localId)` | Successfully inserted; confirmation screen auto-returns |
| `Error(message)` | Unsupported MIME type, file too large, or IO error |
| `Canceled` | User canceled the upload |

**Category hint:** The `hintCategory` from the empty-state chip is passed through the entire capture flow and forwarded to `UploadQueueRepository` as a hint only. It is never forced as the document's final category; the backend classification pipeline makes the final determination.

**MIME validation:** Supported types are `application/pdf`, `image/jpeg`, and `image/png`. Other types are rejected at enqueue time with a user-facing error message.

---

### `feature:vault`

**Purpose:** The main home screen showing the user's document library. Also contains the Document Detail screen, original document preview, and document management actions (delete, export, replace).

**Key files:**

| File | Role |
|---|---|
| `VaultViewModel.kt` | `@HiltViewModel`. Drives the vault list with a cache-first flow: subscribes to `VaultRepository.observeVault()`, debounces search input 300 ms, triggers background `refreshVault()` on init and category change. |
| `VaultRepository.kt` | Cache-first repository. Combines `DocumentDao.observeVault()` (Room reactive Flow) with `UploadQueueRepository.observePending()` so locally-queued documents appear immediately. Upserts network responses into Room. |
| `VaultModels.kt` | Presentation-layer models: `VaultDocument`, `VaultUiModel`. Status label mapping (`mapProcessingStatus`), category label/API-value conversion, `VAULT_CATEGORY_FILTER_ORDER`. |
| `VaultScreen.kt` | Compose screen — document list, search bar, category filter chips, FAB. |
| `DocumentDetailViewModel.kt` | `@HiltViewModel`. Stale-while-revalidate: hydrates from Room first, then fetches `GET /api/v1/documents/{id}` for full extracted field detail. Manages `ExportState` and `DeleteState` state machines. |
| `DocumentDetailScreen.kt` | Two-tab Compose screen: Card tab (extracted fields with confidence scores) and Original tab (signed download URL or cached OCR text). |
| `DocumentDetailModels.kt` | `DocumentDetailUiModel`, `ExtractedField`, field-family inference. |
| `DocumentManagementActions.kt` | Overflow menu actions: Replace, Delete, Export. |
| `OriginalPreview.kt` | Renders the original document file from a signed GCS URL or falls back to page-level OCR text. |
| `AskComingNextScreen.kt` | Placeholder/teaser screen shown from the vault for the Ask feature. |
| `ProfileScreen.kt` | User profile and account management screen. |

**Cache-first data flow:**

```
VaultScreen init
  └─ VaultViewModel.observeVaultWithFilters()
       ├─ Room emits cached rows immediately (NFR-05: render within 1 s)
       ├─ combine with UploadQueueRepository.observePending() → pending uploads appear at top
       └─ refreshVault() triggers background network fetch
            └─ DocumentApiService.getDocuments() → upsert into Room → Flow re-emits
```

**Processing status labels (exact copy-contract strings):**

| Raw status | Displayed label |
|---|---|
| `QUEUED`, `UPLOADING` | Uploading |
| `READING_TEXT` | Reading text |
| `EXTRACTING_INFO` | Extracting info |
| `READY`, `COMPLETE` | Ready |
| `WAITING_FOR_CONNECTION` | Waiting for connection |
| `FAILED`, `NEEDS_REPLACEMENT` | Couldn't read clearly |

**Deletion order (VAULT-04):** Backend `DELETE /api/v1/documents/{id}` is called first (9-step server-side cascade). The local Room row is removed only after the backend confirms. A 404 response is treated as success and the local row is still removed.

**Export:** `GET /api/v1/documents/{id}/export` returns ZIP bytes from the backend. If the backend is unreachable, `DocumentDetailViewModel` builds a local fallback ZIP from cached Room data.

---

## Core Modules

Core modules provide shared infrastructure consumed by feature modules. They contain no Compose screens or user-facing logic.

### `core:database`

**Purpose:** Room database providing local persistence for vault documents and the offline upload queue.

**Database:** `OzerlyDatabase` (version 2, filename `ozerly.db`). Tables:

| Table | Entity | Purpose |
|---|---|---|
| `documents` | `DocumentEntity` | Cached vault documents, per-user isolated |
| `entity_fields` | `EntityFieldEntity` | Extracted structured fields for document detail |
| `upload_queue` | `UploadQueueEntity` | Offline upload queue entries |

**Key files:**

| File | Role |
|---|---|
| `OzerlyDatabase.kt` | `RoomDatabase` abstract class exposing `documentDao()` and `uploadQueueDao()`. |
| `DocumentDao.kt` | `observeVault()` (reactive `Flow<List<DocumentEntity>>`), `upsertAll()`, `updateStatus()`, `delete()`, `deleteAllForUser()`, `deleteMissingForUser()`, `getFieldsForDocument()`, `insertFields()`. |
| `UploadQueueDao.kt` | Insert, update, cancel, observe pending, delete by localId/documentId operations for the upload queue. |
| `entities/DocumentEntity.kt` | `@Entity(tableName = "documents")`. Indexed on `user_id` and `(user_id, updated_at)`. |
| `entities/UploadQueueEntity.kt` | `@Entity(tableName = "upload_queue")`. Indexed on `status` and `created_at`. |
| `entities/EntityFieldEntity.kt` | `@Entity(tableName = "entity_fields")` storing extracted field name, value, and confidence score per document. |
| `di/DatabaseModule.kt` | Hilt `SingletonComponent` module building `OzerlyDatabase` and providing both DAOs. |

**Per-user isolation:** All `DocumentDao` read/update/delete queries require `userId` (Firebase UID). `deleteAllForUser()` is called on sign-out to clear the previous user's cache (T-02-21, NFR-07).

---

### `core:network`

**Purpose:** Provides the shared OkHttp/Retrofit stack, Firebase token injection, and Retrofit service interfaces for all backend API calls.

**Key files:**

| File | Role |
|---|---|
| `AuthInterceptor.kt` | OkHttp `Interceptor`. Calls `Firebase.auth.currentUser?.getIdToken(false)` on every request and injects `Authorization: Bearer <token>`. Skips injection for requests with `X-Ozerly-Skip-Auth` header (used for GCS signed URL PUT) and for `storage.googleapis.com` hosts. |
| `DocumentApiService.kt` | Retrofit interface for `GET /api/v1/documents`, `GET /api/v1/documents/{id}`, `DELETE /api/v1/documents/{id}`, `GET /api/v1/documents/{id}/export`, `GET /api/v1/documents/export`, `GET /api/v1/documents/{id}/replace-session`. |
| `DocumentUploadApiService.kt` | Retrofit interface for the three-step upload pipeline: `POST /api/v1/documents/upload-session`, `PUT <signed_url>` (direct to GCS), `POST /api/v1/documents/{id}/upload-complete`. Also `GET /api/v1/documents/{id}/status` for upload status polling. |
| `OzerlyApiService.kt` | Retrofit interface for `POST /api/v1/users` and `GET /api/v1/users/me`. |
| `DocumentNetworkModels.kt` | Kotlinx Serialization DTOs: `DocumentNetworkModel`, `DocumentListResponse`, `DocumentDetailApiResponse`, `DocumentDetailResponse`, `ExtractedFieldNetwork`, `DocumentPageNetwork`, `DeleteDocumentApiResponse`, `ReplaceDocumentResponse`. |
| `di/NetworkModule.kt` | Hilt `SingletonComponent` module building the single `OkHttpClient` (with `AuthInterceptor`) and `Retrofit` instance. Provides `DocumentApiService`, `DocumentUploadApiService`, and `OzerlyApiService`. |

**Upload pipeline API contract:**

```
Step 1: POST /api/v1/documents/upload-session
        Body: { content_type, display_name, file_size_bytes, hint_category? }
        Response: { data: { document_id, signed_url } }

Step 2: PUT <signed_url>
        Headers: Content-Type: <mime>   (NO Authorization header)
        Body: raw file bytes

Step 3: POST /api/v1/documents/{document_id}/upload-complete
        Body: { gcs_path }
        Response: { data: { document_id, processing_status } }
```

The JWT is never sent to GCS or any non-Ozerly host (T-02-28). `user_id` is never included in request bodies — derived server-side from the JWT.

---

### `core:upload`

**Purpose:** Implements the offline-capable, background document upload queue using WorkManager and Room.

**Key files:**

| File | Role |
|---|---|
| `UploadQueueRepository.kt` | Singleton repository managing enqueue, cancel, and observation of the upload queue. Enforces ordering: validate MIME → copy URI to app-private cache → insert Room row → enqueue WorkManager request (T-02-35). |
| `DocumentUploadWorker.kt` | `@HiltWorker` `CoroutineWorker`. Executes the three-step upload pipeline (create-session → PUT bytes → upload-complete), transitions Room status on each step, polls backend status up to 20 times at 3-second intervals, deletes the cached file after completion (T-02-29). Uses exponential backoff (10-second initial, doubles per retry). |

**Enqueue constraints:**
- Accepted MIME types: `application/pdf`, `image/jpeg`, `image/png`
- Maximum file size: 50 MB
- `NetworkType.CONNECTED` WorkManager constraint — uploads are deferred when offline

**`EnqueueResult` variants:**

| Variant | Condition |
|---|---|
| `Success(localId)` | Successfully queued |
| `UnsupportedMimeType(mimeType)` | MIME not in allowed set |
| `FileTooLarge(sizeBytes)` | File exceeds 50 MB |
| `CacheCopyFailed(reason)` | URI could not be copied to app-private cache |

**Worker retry behavior:**
- HTTP 4xx → `Result.failure()` (permanent, transitions to `NEEDS_REPLACEMENT`)
- HTTP 5xx or network error → `Result.retry()` (transient, transitions to `WAITING_FOR_CONNECTION`)

**Security:** Cached files are stored in `context.cacheDir/upload_queue/` (app-private). Files are deleted after `COMPLETE` or `CANCELED` status (T-02-29).

---

### `core:util`

**Purpose:** Provides the canonical `UiState<T>` sealed class used by every ViewModel in the project.

**Key file:** `UiState.kt`

```kotlin
sealed class UiState<out T> {
    object Loading : UiState<Nothing>()
    data class Success<T>(val data: T) : UiState<T>()
    data class Error(val message: String, val recoverable: Boolean) : UiState<Nothing>()
    object Empty : UiState<Nothing>()
}
```

`recoverable = true` signals the UI to show a retry button. `recoverable = false` signals a non-recoverable condition (e.g., 404 Not Found) where the UI should show a contact-support path. All ViewModels across all feature modules must use `UiState<T>` — raw boolean flags (`isLoading`, `isError`) are prohibited.

---

### `core:ui`

**Purpose:** Shared Jetpack Compose theme: color tokens, typography, and shapes. Consumed by all feature modules.

**Key files:**

| File | Role |
|---|---|
| `OzerlyTheme.kt` | `@Composable` `OzerlyTheme` wrapping `MaterialTheme` with Ozerly color scheme, typography, and shapes. Light-only theme for the MVP. |
| `Color.kt` | Brand color tokens (60/30/10 split: background/surface-container-low/primary). |
| `Type.kt` | `OzerlyTypography` — Manrope font family (Regular + Bold weights). |
| `Shape.kt` | `OzerlyShapes` — Material 3 shape configuration. |

**Brand colors:**

| Token | Hex | Role |
|---|---|---|
| `OzerlyBackground` | `#f4fafc` | Dominant surface (60%) |
| `OzerlySurfaceContainerLow` | `#eff5f6` | Input field fill (30%) |
| `OzerlyPrimary` | `#006876` | CTA buttons, focus rings, links (10%) |
| `OzerlyError` | `#ba1a1a` | Form validation errors only |
| `OzerlyOnSurface` | `#161d1e` | Primary text and headings |

Font assets (`manrope_bold.ttf`, `manrope_regular.ttf`) are in `core/ui/src/main/res/font/`.

---

## Module Dependency Graph

```
feature:auth    ──────────────────────────────────── core:util
feature:ask     ── core:network (Retrofit) ─────── core:util
feature:capture ── core:upload ──────────────────── core:util
                           └── core:database
                           └── core:network
feature:vault   ── core:network ─────────────────── core:util
                └── core:database
                └── core:upload

All features consume core:ui (OzerlyTheme)
```

Key cross-module contracts:

- Every feature module accesses the network through the shared `Retrofit` singleton from `core:network`. No feature module creates its own `OkHttpClient`.
- `AuthInterceptor` (in `core:network`) is the single point of Firebase token injection. Feature modules never handle tokens directly.
- `UploadQueueRepository` (in `core:upload`) is the single point of entry for enqueuing documents. `feature:capture` calls it; `feature:vault` observes its pending queue via `VaultRepository`.
- `UiState<T>` (in `core:util`) is the mandatory ViewModel state type across all feature modules.
