package app.ozerly.core.database

import androidx.room.Dao
import androidx.room.Insert
import androidx.room.OnConflictStrategy
import androidx.room.Query
import app.ozerly.core.database.entities.ObligationEntity
import kotlinx.coroutines.flow.Flow

@Dao
interface ObligationDao {
    /**
     * Emit an obligation only while its source document still exists locally.
     *
     * The INNER JOIN to `documents` is a render-time referential-integrity gate: an
     * orphaned obligation (whose document row was deleted) is never emitted, so the
     * dashboard never renders a card for a missing source — not even transiently — and
     * never fires `markSeen` for it. Room watches both tables, so deleting a document
     * row immediately re-emits this Flow without that obligation.
     */
    @Query(
        """
        SELECT o.* FROM obligations AS o
        INNER JOIN documents AS d
            ON d.document_id = o.document_id AND d.user_id = o.user_id
        WHERE o.user_id = :userId AND o.is_dismissed = 0
        ORDER BY o.urgency_rank ASC
        """
    )
    fun observeForUser(userId: String): Flow<List<ObligationEntity>>

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun upsertAll(items: List<ObligationEntity>)

    @Query("DELETE FROM obligations WHERE user_id = :userId")
    suspend fun deleteAllForUser(userId: String)

    @Query("DELETE FROM obligations WHERE user_id = :userId AND obligation_id NOT IN (:keepIds)")
    suspend fun deleteMissingForUser(userId: String, keepIds: List<String>)

    /** Cascade: remove obligations derived from a document when that document is deleted. */
    @Query("DELETE FROM obligations WHERE document_id = :documentId")
    suspend fun deleteForDocument(documentId: String)

    /** Housekeeping: drop obligations whose source document no longer exists locally. */
    @Query(
        """
        DELETE FROM obligations
        WHERE user_id = :userId
          AND document_id NOT IN (SELECT document_id FROM documents WHERE user_id = :userId)
        """
    )
    suspend fun deleteOrphanedForUser(userId: String)
}
