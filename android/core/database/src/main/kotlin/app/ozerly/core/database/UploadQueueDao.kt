package app.ozerly.core.database

import androidx.room.Dao
import androidx.room.Insert
import androidx.room.OnConflictStrategy
import androidx.room.Query
import androidx.room.Update
import app.ozerly.core.database.entities.UploadQueueEntity
import kotlinx.coroutines.flow.Flow

/**
 * Room DAO for the offline upload queue.
 *
 * All mutations must go through this DAO so that status transitions are observable
 * via [observePending] — the VaultScreen listens to the queue to show "Waiting for
 * connection" and "Uploading" chips without a separate polling mechanism.
 *
 * Ordering: queue items are served in FIFO order (created_at ASC) so the oldest
 * pending document is uploaded first.
 */
@Dao
interface UploadQueueDao {

    /**
     * Insert a new upload queue row.
     *
     * Called by [UploadQueueRepository.enqueueUpload] BEFORE the WorkManager request
     * is enqueued (T-02-35: Room insert before network work).
     *
     * IGNORE strategy prevents accidental double-insert of the same localId.
     */
    @Insert(onConflict = OnConflictStrategy.IGNORE)
    suspend fun insert(entity: UploadQueueEntity)

    /**
     * Update a queue row (e.g., status, documentId, retryCount, lastError, updatedAt).
     *
     * Used by [DocumentUploadWorker] to transition through status stages.
     */
    @Update
    suspend fun update(entity: UploadQueueEntity)

    /**
     * Fetch a single queue row by its client-generated local ID.
     *
     * Used by the Worker at the start of [DocumentUploadWorker.doWork] to load
     * the full entity before starting the upload pipeline.
     */
    @Query("SELECT * FROM upload_queue WHERE local_id = :localId LIMIT 1")
    suspend fun getById(localId: String): UploadQueueEntity?

    /**
     * Observe all rows that are not yet complete or canceled.
     *
     * Used by the vault UI to show in-progress uploads in the document list.
     * Emits a new list on every status update, enabling reactive status chips.
     */
    @Query(
        """
        SELECT * FROM upload_queue
        WHERE status != 'CANCELED'
        ORDER BY created_at ASC
        """
    )
    fun observePending(): Flow<List<UploadQueueEntity>>

    /**
     * Update only the status column for a given local ID.
     *
     * Convenience method for the Worker to avoid loading and re-saving the full entity
     * when only the status needs to change.
     */
    @Query("UPDATE upload_queue SET status = :status, updated_at = :updatedAt WHERE local_id = :localId")
    suspend fun updateStatus(localId: String, status: String, updatedAt: String)

    /**
     * Update status, documentId, and updatedAt in a single query.
     *
     * Called after the create-upload-session API returns the backend-assigned document_id.
     */
    @Query(
        """
        UPDATE upload_queue
        SET status = :status, document_id = :documentId, updated_at = :updatedAt
        WHERE local_id = :localId
        """
    )
    suspend fun updateStatusAndDocumentId(
        localId: String,
        status: String,
        documentId: String,
        updatedAt: String
    )

    /**
     * Mark a queue row as CANCELED by the user.
     *
     * The cached file path should be deleted from disk separately (T-02-29).
     */
    @Query("UPDATE upload_queue SET status = 'CANCELED', updated_at = :updatedAt WHERE local_id = :localId")
    suspend fun cancel(localId: String, updatedAt: String)

    /**
     * Delete queue rows that are in terminal states (COMPLETE or CANCELED).
     *
     * Called periodically to prevent unbounded queue growth.
     */
    @Query("DELETE FROM upload_queue WHERE status IN ('COMPLETE', 'CANCELED')")
    suspend fun deleteTerminated()

    /**
     * Remove any in-progress queue card associated with a backend document ID after
     * backend deletion has been confirmed.
     */
    @Query("DELETE FROM upload_queue WHERE document_id = :documentId")
    suspend fun deleteByDocumentId(documentId: String)

    /**
     * Remove a queue card by local ID. VaultDocument uses local_id as documentId
     * before the backend upload session assigns document_id.
     */
    @Query("DELETE FROM upload_queue WHERE local_id = :localId")
    suspend fun deleteByLocalId(localId: String)
}
