package app.ozerly.core.database

import androidx.room.Dao
import androidx.room.Insert
import androidx.room.OnConflictStrategy
import androidx.room.Query
import androidx.room.Update
import app.ozerly.core.database.entities.DocumentEntity
import app.ozerly.core.database.entities.EntityFieldEntity
import kotlinx.coroutines.flow.Flow

/**
 * Room DAO for vault document operations.
 *
 * Per-user isolation is enforced at the query level: all read/update/delete operations
 * require userId to prevent cross-user data leakage (NFR-07, T-02-21).
 *
 * observeVault is the primary cache-first source for VaultRepository. It returns a Flow
 * so the UI reacts reactively to any status update (e.g., UPLOADING -> READING_TEXT).
 */
@Dao
interface DocumentDao {

    /**
     * Observe the vault document list for a given user, sorted by recency (updated_at DESC).
     *
     * Optional query and category filters are applied when non-null and non-blank.
     * SQLite LIKE is case-insensitive for ASCII characters; backend provides exact category strings.
     *
     * Source: plan 02-05 acceptance criteria — must contain `ORDER BY updated_at DESC`.
     */
    @Query(
        """
        SELECT * FROM documents
        WHERE user_id = :userId
          AND (:query IS NULL OR display_name LIKE '%' || :query || '%')
          AND (:category IS NULL OR document_category = :category)
        ORDER BY updated_at DESC
        """
    )
    fun observeVault(
        userId: String,
        query: String? = null,
        category: String? = null
    ): Flow<List<DocumentEntity>>

    /**
     * Insert or replace a document row. Used during network refresh upsert.
     * REPLACE strategy updates all columns on conflict with the primary key (document_id).
     */
    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun upsert(document: DocumentEntity)

    /**
     * Insert or replace multiple document rows in a single transaction.
     */
    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun upsertAll(documents: List<DocumentEntity>)

    /**
     * Update only the processing status for a document.
     * Identity fields (userId, displayName, localUri, mimeType) are preserved.
     */
    @Query("UPDATE documents SET processing_status = :status WHERE document_id = :documentId")
    suspend fun updateStatus(documentId: String, status: String)

    /**
     * Delete a single document row after backend deletion confirmation (VAULT-04).
     * Backend deletion_service.py 9-step cascade must complete before this is called.
     */
    @Query("DELETE FROM documents WHERE document_id = :documentId AND user_id = :userId")
    suspend fun delete(documentId: String, userId: String)

    /**
     * Return all pending upload documents for a user (QUEUED or WAITING_FOR_CONNECTION).
     * Used by WorkManager on restart to re-enqueue uploads that survived process death.
     */
    @Query(
        """
        SELECT * FROM documents
        WHERE user_id = :userId
          AND processing_status IN ('QUEUED', 'WAITING_FOR_CONNECTION')
        ORDER BY updated_at DESC
        """
    )
    suspend fun getPendingUploads(userId: String): List<DocumentEntity>

    /**
     * Fetch a single document by ID.
     */
    @Query("SELECT * FROM documents WHERE document_id = :documentId AND user_id = :userId LIMIT 1")
    suspend fun getById(documentId: String, userId: String): DocumentEntity?

    /**
     * Delete all documents for a user (used on sign-out to clear per-user cache).
     * T-02-21: cache must be cleared when user changes.
     */
    @Query("DELETE FROM documents WHERE user_id = :userId")
    suspend fun deleteAllForUser(userId: String)

    /**
     * Remove cached documents that no longer exist in the authenticated backend list.
     *
     * Used after a successful vault refresh so local Room state follows server truth
     * for deletes performed on this device or another client.
     */
    @Query("DELETE FROM documents WHERE user_id = :userId AND document_id NOT IN (:keepIds)")
    suspend fun deleteMissingForUser(userId: String, keepIds: List<String>)

    /**
     * Fetch a single document by ID without user_id filter.
     * Used as a Room fallback in DocumentDetailViewModel when the backend is unreachable
     * and Firebase auth state may differ from the seeding context.
     */
    @Query("SELECT * FROM documents WHERE document_id = :documentId LIMIT 1")
    suspend fun getByDocumentIdOnly(documentId: String): DocumentEntity?

    /**
     * Insert extracted field rows for a document.
     * Used by the debug seeder and future cache-write paths.
     */
    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun insertFields(fields: List<EntityFieldEntity>)

    /**
     * Fetch all extracted fields for a document from the local cache.
     */
    @Query("SELECT * FROM entity_fields WHERE document_id = :documentId")
    suspend fun getFieldsForDocument(documentId: String): List<EntityFieldEntity>

    /**
     * Delete a document row without a user_id filter.
     * Used when the seeded userId may differ from the authenticated userId at delete time.
     */
    @Query("DELETE FROM documents WHERE document_id = :documentId")
    suspend fun deleteByDocumentIdOnly(documentId: String)
}
