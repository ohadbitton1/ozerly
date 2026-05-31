package app.ozerly.feature.vault

import app.ozerly.core.database.DocumentDao
import app.ozerly.core.database.ObligationDao
import app.ozerly.core.database.entities.DocumentEntity
import app.ozerly.core.database.entities.UploadQueueEntity
import app.ozerly.core.network.DocumentApiService
import app.ozerly.core.upload.UploadQueueRepository
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.combine
import javax.inject.Inject
import javax.inject.Singleton

/**
 * Cache-first vault repository.
 *
 * Pattern:
 *   1. [observeVault] emits cached Room rows immediately (NFR-05 — render within 1 second).
 *   2. Callers invoke [refreshVault] after subscribing to trigger a network refresh.
 *   3. Network response is upserted into Room; the Flow from [observeVault] automatically
 *      re-emits with the updated rows (Room's reactive Flow contract).
 *
 * Per-user isolation: [userId] is required for all operations. Cache is scoped by userId.
 * T-02-21: Only documents returned by the authenticated backend are cached here.
 * T-02-22: AuthInterceptor injects the Firebase token; no user_id in request DTOs.
 * T-02-23: Network failures produce a recoverable error without hiding cached rows.
 */
@Singleton
class VaultRepository @Inject constructor(
    private val documentDao: DocumentDao,
    private val obligationDao: ObligationDao,
    private val uploadQueueRepository: UploadQueueRepository,
    private val documentApiService: DocumentApiService
) {

    /**
     * Observe the vault document list from the local Room cache.
     *
     * Returns a [Flow] that emits immediately with cached rows, then re-emits automatically
     * whenever the underlying Room table changes (e.g., after [refreshVault] upserts new rows).
     *
     * @param userId Firebase UID of the current authenticated user.
     * @param query Optional keyword/natural-language search string (VAULT-03).
     * @param category Optional category filter; null or "All" means no category filter.
     */
    fun observeVault(
        userId: String,
        query: String? = null,
        category: String? = null
    ): Flow<List<VaultDocument>> {
        val effectiveQuery = query?.takeIf { it.isNotBlank() }
        val effectiveCategory = categoryLabelToApiValue(category)
        return combine(
            documentDao.observeVault(userId, effectiveQuery, effectiveCategory),
            uploadQueueRepository.observePending()
        ) { documentEntities, uploadQueueEntities ->
            val cachedDocuments = documentEntities.map { it.toVaultDocument() }
            val cachedDocumentIds = documentEntities.map { it.documentId }.toSet()
            val pendingUploads = uploadQueueEntities
                .filter { queueItem ->
                    queueItem.documentId == null || queueItem.documentId !in cachedDocumentIds
                }
                .map { it.toVaultDocument() }

            (pendingUploads + cachedDocuments)
                .filter { document ->
                    effectiveQuery == null ||
                        document.displayName.contains(effectiveQuery, ignoreCase = true)
                }
                .filter { document ->
                    effectiveCategory == null ||
                        categoryLabelToApiValue(document.category) == effectiveCategory
                }
                .sortedByDescending { it.updatedAt }
        }
    }

    /**
     * Refresh vault documents from the backend and upsert into Room cache.
     *
     * This is a suspend function that completes when the network call and upsert finish.
     * Throws on network error — callers (VaultViewModel) catch and set UiState.Error.
     *
     * @param userId Firebase UID — used to tag upserted rows for per-user isolation.
     * @param query Optional search filter forwarded to the backend API.
     * @param category Optional category filter forwarded to the backend API.
     */
    suspend fun refreshVault(
        userId: String,
        query: String? = null,
        category: String? = null
    ) {
        val effectiveQuery = query?.takeIf { it.isNotBlank() }
        val effectiveCategory = categoryLabelToApiValue(category)
        val response = documentApiService.getDocuments(effectiveQuery, effectiveCategory)
        val entities = response.documents.map { dto ->
            DocumentEntity(
                documentId = dto.documentId,
                userId = userId,
                displayName = dto.displayName,
                documentCategory = categoryLabelToApiValue(dto.documentCategory) ?: "other",
                processingStatus = dto.processingStatus,
                updatedAt = dto.updatedAt,
                fieldConfidenceSummary = dto.fieldConfidenceSummary
            )
        }
        if (entities.isEmpty() && effectiveQuery == null && effectiveCategory == null) {
            documentDao.deleteAllForUser(userId)
        } else if (entities.isNotEmpty()) {
            documentDao.upsertAll(entities)
            if (effectiveQuery == null && effectiveCategory == null) {
                documentDao.deleteMissingForUser(userId, entities.map { it.documentId })
            }
            entities.forEach { entity ->
                uploadQueueRepository.deleteQueueEntriesForDocument(entity.documentId)
            }
        }

        // After a full unfiltered reconcile, the documents cache equals server truth,
        // so any obligation without a backing document row is orphaned — drop it.
        // (The dashboard query also gates on this via INNER JOIN; this keeps the table tidy.)
        if (effectiveQuery == null && effectiveCategory == null) {
            obligationDao.deleteOrphanedForUser(userId)
        }
    }

    /**
     * Delete through the backend first so the server-side deletion cascade remains
     * authoritative, then remove any local cache or upload queue card for the same ID.
     */
    suspend fun deleteDocument(documentId: String, userId: String) {
        try {
            documentApiService.deleteDocument(documentId)
        } catch (e: Exception) {
            if (e.httpStatusCode() != 404) {
                throw e
            }
        }
        forceDeleteLocalCard(documentId, userId)
    }

    /**
     * Delete a document locally after backend deletion confirmation.
     *
     * VAULT-04: Backend deletion_service.py (9-step cascade) MUST be called by the caller
     * before invoking this. This method only removes the local Room row.
     *
     * @param documentId Backend document UUID.
     * @param userId Firebase UID — enforces per-user isolation on delete.
     */
    suspend fun deleteLocalDocument(documentId: String, userId: String) {
        documentDao.delete(documentId, userId)
        uploadQueueRepository.deleteQueueEntriesForDocument(documentId)
    }

    /**
     * Aggressively remove a visible vault card from all local stores.
     *
     * Older broken upload runs can leave the UI card keyed by either backend
     * document_id or upload_queue.local_id. After backend deletion succeeds, or the
     * backend says the document is already gone, the local card must disappear.
     */
    suspend fun forceDeleteLocalCard(cardId: String, userId: String) {
        documentDao.delete(cardId, userId)
        documentDao.deleteByDocumentIdOnly(cardId)
        obligationDao.deleteForDocument(cardId)
        uploadQueueRepository.deleteQueueEntriesForDocument(cardId)
    }

    /**
     * Clear the entire local cache for a user on sign-out.
     * T-02-21: Cache must be partitioned/cleared when the active Firebase UID changes.
     */
    suspend fun clearCacheForUser(userId: String) {
        documentDao.deleteAllForUser(userId)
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
// Extension: DocumentEntity -> VaultDocument
// ---------------------------------------------------------------------------

private fun DocumentEntity.toVaultDocument(): VaultDocument = VaultDocument(
    documentId = documentId,
    displayName = displayName,
    category = categoryApiValueToDisplayLabel(documentCategory),
    statusLabel = mapProcessingStatus(processingStatus),
    updatedAt = updatedAt,
    fieldConfidenceSummary = fieldConfidenceSummary,
    isProcessing = isProcessingStatus(processingStatus),
    isOfflineQueued = isOfflineQueuedStatus(processingStatus),
    isFailed = isFailedStatus(processingStatus)
)

private fun UploadQueueEntity.toVaultDocument(): VaultDocument = VaultDocument(
    documentId = documentId ?: localId,
    displayName = displayName,
    category = categoryApiValueToDisplayLabel(categoryLabelToApiValue(hintCategory)),
    statusLabel = mapProcessingStatus(status),
    updatedAt = updatedAt,
    fieldConfidenceSummary = null,
    isProcessing = isProcessingStatus(status),
    isOfflineQueued = isOfflineQueuedStatus(status),
    isFailed = status == "NEEDS_REPLACEMENT",
    needsBackendReconciliation = status == "COMPLETE"
)
