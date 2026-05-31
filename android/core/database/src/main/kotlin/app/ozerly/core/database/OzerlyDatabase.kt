package app.ozerly.core.database

import androidx.room.Database
import androidx.room.RoomDatabase
import androidx.room.migration.Migration
import app.ozerly.core.database.entities.DocumentEntity
import app.ozerly.core.database.entities.EntityFieldEntity
import app.ozerly.core.database.entities.ObligationEntity
import app.ozerly.core.database.entities.UploadQueueEntity
import androidx.sqlite.db.SupportSQLiteDatabase

/**
 * Room database for Ozerly local persistence.
 *
 * Version history:
 *   1 — Initial schema: documents + entity_fields (Phase 2)
 *   2 — Added upload_queue table for offline upload queue (Plan 02-06)
 *   3 — Added obligations table for proactive dashboard cache (Plan 04-06)
 *
 * exportSchema = false for MVP; enable for production migration tracking.
 *
 * Per-user data isolation: all DAOs enforce user_id filtering at the query level (NFR-07).
 * On user change, call DocumentDao.deleteAllForUser() to clear the previous user's cache (T-02-21).
 */
@Database(
    entities = [
        DocumentEntity::class,
        EntityFieldEntity::class,
        UploadQueueEntity::class,
        ObligationEntity::class
    ],
    version = 3,
    exportSchema = false
)
abstract class OzerlyDatabase : RoomDatabase() {

    abstract fun documentDao(): DocumentDao

    abstract fun uploadQueueDao(): UploadQueueDao

    abstract fun obligationDao(): ObligationDao
}

val MIGRATION_2_3 = object : Migration(2, 3) {
    override fun migrate(database: SupportSQLiteDatabase) {
        database.execSQL(
            """
            CREATE TABLE IF NOT EXISTS obligations (
                obligation_id TEXT NOT NULL PRIMARY KEY,
                user_id TEXT NOT NULL,
                document_id TEXT NOT NULL,
                document_name TEXT NOT NULL,
                obligation_type TEXT NOT NULL,
                action_prompt TEXT NOT NULL,
                rule_explanation TEXT NOT NULL,
                calculated_deadline TEXT,
                display_date TEXT NOT NULL,
                confidence TEXT NOT NULL,
                source_field_name TEXT NOT NULL,
                source_page_number INTEGER,
                urgency_rank REAL NOT NULL,
                is_dismissed INTEGER NOT NULL DEFAULT 0,
                fetched_at TEXT NOT NULL
            )
            """.trimIndent()
        )
        database.execSQL("CREATE INDEX IF NOT EXISTS index_obligations_user_id ON obligations (user_id)")
        database.execSQL(
            "CREATE INDEX IF NOT EXISTS index_obligations_user_id_display_date ON obligations (user_id, display_date)"
        )
    }
}
