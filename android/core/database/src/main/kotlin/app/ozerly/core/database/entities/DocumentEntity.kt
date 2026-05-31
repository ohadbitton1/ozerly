package app.ozerly.core.database.entities

import androidx.room.ColumnInfo
import androidx.room.Entity
import androidx.room.Index
import androidx.room.PrimaryKey

/**
 * Room entity for a vault document row.
 *
 * Column names use snake_case to match backend JSON field names for clarity.
 * Per-user isolation: all queries MUST filter by user_id (NFR-07, T-02-21).
 * Cache is populated only from authenticated backend responses — never from unauthenticated sources.
 *
 * Processing statuses (exact strings used in status mapping):
 *   QUEUED, UPLOADING, READING_TEXT, EXTRACTING_INFO, READY, FAILED, WAITING_FOR_CONNECTION
 */
@Entity(
    tableName = "documents",
    indices = [
        Index(value = ["user_id"]),
        Index(value = ["user_id", "updated_at"])
    ]
)
data class DocumentEntity(
    @PrimaryKey
    @ColumnInfo(name = "document_id")
    val documentId: String,

    @ColumnInfo(name = "user_id")
    val userId: String,

    @ColumnInfo(name = "display_name")
    val displayName: String,

    @ColumnInfo(name = "document_category")
    val documentCategory: String,

    @ColumnInfo(name = "processing_status")
    val processingStatus: String,

    /**
     * ISO-8601 timestamp string from the backend. Stored as string to avoid TZ parsing issues;
     * sorted lexicographically (ISO-8601 strings sort correctly as text).
     */
    @ColumnInfo(name = "updated_at")
    val updatedAt: String,

    /**
     * Overall field confidence score (0.0–1.0) from the extraction pipeline.
     * Null while document is processing; non-null once status = READY.
     */
    @ColumnInfo(name = "field_confidence_summary")
    val fieldConfidenceSummary: Float? = null,

    /**
     * JSON blob of extracted structured fields. Null during processing states.
     * Populated once status = READY.
     */
    @ColumnInfo(name = "extracted_json")
    val extractedJson: String? = null,

    /**
     * Local URI of the source file (used during upload queue). May be null for
     * documents that were never locally queued (added via web portal, etc.).
     */
    @ColumnInfo(name = "local_uri")
    val localUri: String? = null,

    @ColumnInfo(name = "mime_type")
    val mimeType: String? = null
)
