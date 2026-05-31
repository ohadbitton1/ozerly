package app.ozerly.feature.vault

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import app.ozerly.core.database.DocumentDao
import app.ozerly.core.network.DocumentApiService
import app.ozerly.core.util.UiState
import com.google.firebase.Firebase
import com.google.firebase.auth.auth
import dagger.hilt.android.lifecycle.HiltViewModel
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.io.ByteArrayOutputStream
import java.util.zip.ZipEntry
import java.util.zip.ZipOutputStream
import javax.inject.Inject

/**
 * ViewModel for the document detail screen.
 *
 * Manages state for:
 * - Card tab: extracted fields grouped by family, low-confidence "Check source" display (D-10, D-11)
 * - Original tab: signed URL / local file URI source (VAULT-05)
 * - Overflow actions: Replace, Delete, Export (D-12, D-13, VAULT-04, VAULT-06)
 *
 * State pattern: [UiState<DocumentDetailUiModel>] — mandatory UiState<T> pattern.
 * Source of truth: android/core/util/UiState.kt.
 *
 * Threat mitigations:
 * - T-02-30: Original preview uses authenticated signed URL or app-private file only.
 * - T-02-31: Replace flow preserves document identity until replacement succeeds.
 * - T-02-32: Delete delegates to backend endpoint which owns UID scoping.
 * - T-02-33: Export is backend-generated for authenticated user.
 */
@HiltViewModel
class DocumentDetailViewModel @Inject constructor(
    private val documentApiService: DocumentApiService,
    private val vaultRepository: VaultRepository,
    private val documentDao: DocumentDao
) : ViewModel() {

    private val _uiState = MutableStateFlow<UiState<DocumentDetailUiModel>>(UiState.Loading)
    val uiState: StateFlow<UiState<DocumentDetailUiModel>> = _uiState.asStateFlow()

    /** Export state — tracks "Preparing export..." → share URI flow (D-13). */
    private val _exportState = MutableStateFlow<ExportState>(ExportState.Idle)
    val exportState: StateFlow<ExportState> = _exportState.asStateFlow()

    /** Delete state — tracks deletion confirmation flow (D-12). */
    private val _deleteState = MutableStateFlow<DeleteState>(DeleteState.Idle)
    val deleteState: StateFlow<DeleteState> = _deleteState.asStateFlow()

    private var currentDocumentId: String? = null

    private val currentUserId: String?
        get() = Firebase.auth.currentUser?.uid

    /**
     * Load document detail by ID.
     *
     * Stale-while-revalidate: hydrate from Room first (so Card fields stay
     * visible across nav transitions — Issue B), then fetch the full detail
     * from the network. Persist API-fetched fields back to Room so the next
     * load can hydrate without a flash of "no fields found".
     *
     * @param documentId Backend document UUID.
     */
    fun loadDocument(documentId: String) {
        currentDocumentId = documentId
        viewModelScope.launch {
            val cachedFieldEntities = documentDao.getFieldsForDocument(documentId)
            val cachedFields = cachedFieldEntities.map { f ->
                ExtractedField(
                    fieldName = f.fieldName,
                    fieldValue = f.fieldValue,
                    confidenceScore = f.confidenceScore,
                    family = inferFieldFamily(f.fieldName)
                )
            }

            if (_uiState.value !is UiState.Success) {
                if (cachedFields.isNotEmpty()) {
                    val cachedDoc = documentDao.getByDocumentIdOnly(documentId)
                    _uiState.value = UiState.Success(
                        DocumentDetailUiModel(
                            documentId = documentId,
                            displayName = cachedDoc?.displayName ?: "",
                            documentCategory = cachedDoc?.documentCategory ?: "Other",
                            processingStatus = cachedDoc?.processingStatus ?: "READY",
                            extractedFields = cachedFields,
                            originalFileName = cachedDoc?.displayName ?: ""
                        )
                    )
                } else {
                    _uiState.value = UiState.Loading
                }
            }
            // If we already have a Success state in memory, keep it visible
            // while the network refresh runs underneath.

            try {
                val response = documentApiService.getDocument(documentId).data
                val responseFields = response.extractedFields?.map { field ->
                    ExtractedField(
                        fieldName = field.fieldName,
                        fieldValue = field.fieldValue,
                        confidenceScore = field.confidenceScore,
                        family = inferFieldFamily(field.fieldName)
                    )
                } ?: emptyList()

                // Persist fields to Room when present so subsequent loads can
                // hydrate immediately. When the API returns empty fields but
                // we have cached fields and the doc is READY, keep showing
                // the cached fields (Issue B) — the user just saw them.
                val isReady = response.processingStatus.uppercase() == "READY"
                val effectiveFields = when {
                    responseFields.isNotEmpty() -> {
                        // Persist into Room. Wrapped because EntityFieldEntity
                        // has a FK to DocumentEntity — if the parent row hasn't
                        // been cached yet (e.g., direct citation-chip entry into
                        // a fresh process), the insert would otherwise fail.
                        runCatching {
                            documentDao.insertFields(
                                responseFields.map { f ->
                                    app.ozerly.core.database.entities.EntityFieldEntity(
                                        documentId = response.documentId,
                                        fieldName = f.fieldName,
                                        fieldValue = f.fieldValue,
                                        confidenceScore = f.confidenceScore
                                    )
                                }
                            )
                        }
                        responseFields
                    }
                    cachedFields.isNotEmpty() && isReady -> cachedFields
                    else -> responseFields
                }

                val pageTexts: Map<Int, String> = response.pages
                    .associate { it.pageNumber to it.text }

                _uiState.value = UiState.Success(
                    DocumentDetailUiModel(
                        documentId = response.documentId,
                        displayName = response.displayName,
                        documentCategory = response.documentCategory ?: "Other",
                        processingStatus = response.processingStatus,
                        extractedFields = effectiveFields,
                        originalFileUri = response.originalDownloadUrl,
                        originalFileName = response.originalFilename?.takeIf { it.isNotBlank() }
                            ?: response.displayName,
                        contentType = response.contentType,
                        fileExtension = response.fileExtension,
                        noFieldsReason = response.noFieldsReason,
                        chunkCount = response.chunkCount,
                        textAvailable = response.textAvailable,
                        pageCount = pageTexts.keys.maxOrNull(),
                        pageTexts = pageTexts
                    )
                )
            } catch (e: Exception) {
                if (e.httpStatusCode() == 404) {
                    val userId = currentUserId
                    if (userId != null) {
                        vaultRepository.forceDeleteLocalCard(documentId, userId)
                    } else {
                        documentDao.deleteByDocumentIdOnly(documentId)
                    }
                    _uiState.value = UiState.Error(
                        message = "Document not found.",
                        recoverable = false
                    )
                    return@launch
                }
                // Backend unreachable — fall back to Room cache so locally-seeded or
                // previously-synced documents remain viewable without a connection.
                val cached = documentDao.getByDocumentIdOnly(documentId)
                if (cached != null) {
                    val fields = documentDao.getFieldsForDocument(documentId)
                    _uiState.value = UiState.Success(
                        DocumentDetailUiModel(
                            documentId = cached.documentId,
                            displayName = cached.displayName,
                            documentCategory = cached.documentCategory,
                            processingStatus = cached.processingStatus,
                            extractedFields = fields.map { f ->
                                ExtractedField(
                                    fieldName = f.fieldName,
                                    fieldValue = f.fieldValue,
                                    confidenceScore = f.confidenceScore,
                                    family = inferFieldFamily(f.fieldName)
                                )
                            },
                            originalFileName = cached.displayName
                        )
                    )
                } else {
                    _uiState.value = UiState.Error(
                        message = "Something didn't finish. Your document is still saved here - try again.",
                        recoverable = true
                    )
                }
            }
        }
    }

    /**
     * Delete the current document.
     *
     * Deletion order (VAULT-04, T-02-32):
     *   1. Call backend DELETE /api/v1/documents/{document_id} (backend owns cascade + UID scope).
     *   2. Remove local Room row after backend confirms deletion.
     *
     * Sets [deleteState] to [DeleteState.Deleted] on success so the screen navigates back.
     */
    fun deleteDocument(documentId: String) {
        viewModelScope.launch {
            _deleteState.value = DeleteState.InProgress
            try {
                val userId = currentUserId
                if (userId != null) {
                    vaultRepository.deleteDocument(documentId, userId)
                } else {
                    documentApiService.deleteDocument(documentId)
                    documentDao.deleteByDocumentIdOnly(documentId)
                }
                _deleteState.value = DeleteState.Deleted
            } catch (e: Exception) {
                _deleteState.value = DeleteState.Error(
                    "Something didn't finish. Your document is still saved here - try again."
                )
            }
        }
    }

    /**
     * Export document or full vault as a ZIP.
     *
     * Shows "Preparing export..." in a non-blocking surface while waiting (D-13).
     * On success, emits the ZIP content URI for the Android system share sheet.
     * ZIP is generated by the backend for the authenticated user (T-02-33).
     */
    fun exportDocument(documentId: String) {
        viewModelScope.launch {
            _exportState.value = ExportState.Preparing
            val zipBytes = try {
                documentApiService.exportDocument(documentId)
            } catch (_: Exception) {
                buildLocalExportZip(documentId)
            }
            if (zipBytes != null) {
                _exportState.value = ExportState.Ready(zipBytes)
            } else {
                _exportState.value = ExportState.Error(
                    "Export failed. Try again when your document has been processed."
                )
            }
        }
    }

    private suspend fun buildLocalExportZip(documentId: String): ByteArray? =
        withContext(Dispatchers.IO) {
            val doc = documentDao.getByDocumentIdOnly(documentId) ?: return@withContext null
            val fields = documentDao.getFieldsForDocument(documentId)
            val json = buildString {
                appendLine("{")
                appendLine("  \"document_id\": \"${doc.documentId}\",")
                appendLine("  \"display_name\": \"${doc.displayName}\",")
                appendLine("  \"category\": \"${doc.documentCategory}\",")
                appendLine("  \"status\": \"${doc.processingStatus}\",")
                appendLine("  \"exported_at\": \"${java.time.Instant.now()}\",")
                appendLine("  \"fields\": [")
                fields.forEachIndexed { i, f ->
                    val comma = if (i < fields.lastIndex) "," else ""
                    appendLine("    { \"name\": \"${f.fieldName}\", \"value\": \"${f.fieldValue}\", \"confidence\": ${f.confidenceScore} }$comma")
                }
                appendLine("  ]")
                append("}")
            }
            ByteArrayOutputStream().use { baos ->
                ZipOutputStream(baos).use { zip ->
                    zip.putNextEntry(ZipEntry("document_data.json"))
                    zip.write(json.toByteArray(Charsets.UTF_8))
                    zip.closeEntry()
                }
                baos.toByteArray()
            }
        }

    /** Reset export state after share sheet is dismissed. */
    fun onExportConsumed() {
        _exportState.value = ExportState.Idle
    }

    /** Reset delete error state. */
    fun onDeleteErrorConsumed() {
        _deleteState.value = DeleteState.Idle
    }

    /** Retry loading after a recoverable error. */
    fun onRetry() {
        currentDocumentId?.let { loadDocument(it) }
    }

    private fun Throwable.httpStatusCode(): Int? =
        runCatching {
            val codeMethod = javaClass.methods.firstOrNull { method ->
                method.name == "code" && method.parameterCount == 0
            }
            codeMethod?.invoke(this) as? Int
        }.getOrNull()
}

// ---------------------------------------------------------------------------
// Export state sealed class (D-13, 02-UI-SPEC.md)
// ---------------------------------------------------------------------------

/**
 * Export state machine for the detail screen.
 *
 * Idle → Preparing ("Preparing export...") → Ready(zipUri) → (share sheet opened, back to Idle)
 * Idle → Preparing → Error → (error dismissed, back to Idle)
 */
sealed class ExportState {
    object Idle : ExportState()
    /** "Preparing export..." non-blocking progress surface. */
    object Preparing : ExportState()
    /** ZIP bytes ready — triggers share sheet with "Vault export is ready to share." */
    data class Ready(val zipBytes: ByteArray) : ExportState()
    data class Error(val message: String) : ExportState()
}

// ---------------------------------------------------------------------------
// Delete state sealed class (D-12, 02-UI-SPEC.md)
// ---------------------------------------------------------------------------

/**
 * Delete state machine for the detail screen.
 *
 * Idle → InProgress → Deleted (navigate back to Vault)
 * Idle → InProgress → Error (show error, stay on detail screen)
 */
sealed class DeleteState {
    object Idle : DeleteState()
    object InProgress : DeleteState()
    /** Document successfully deleted — caller navigates back to Vault. */
    object Deleted : DeleteState()
    data class Error(val message: String) : DeleteState()
}
