package app.ozerly.core.database.entities

import androidx.room.ColumnInfo
import androidx.room.Entity
import androidx.room.Index
import androidx.room.PrimaryKey

/**
 * Room entity for the offline upload queue.
 *
 * A row is inserted BEFORE the WorkManager request is enqueued (T-02-35: Room insert
 * before network work). This guarantees that if the process dies between enqueue and
 * worker execution, the document survives in persistent storage and can be re-queued
 * on next boot.
 *
 * The local_id is a client-generated UUID; document_id is the backend-assigned UUID
 * returned from the create-upload-session API (null until that call completes).
 *
 * Status values (exact strings used in UI chips — 02-UI-SPEC.md copywriting contract):
 *   QUEUED                  — inserted but WorkManager not yet started
 *   WAITING_FOR_CONNECTION  — WorkManager waiting for NetworkType.CONNECTED
 *   UPLOADING               — bytes being PUT to signed URL
 *   READING_TEXT            — backend OCR in progress
 *   EXTRACTING_INFO         — backend extraction/classification in progress
 *   NEEDS_REPLACEMENT       — upload failed; user prompted to replace
 *   CANCELED                — user canceled upload
 *   COMPLETE                — upload-complete API confirmed
 *
 * Privacy: cached_file_path must be deleted after COMPLETE or CANCELED (T-02-29).
 * Security: source_uri is an untrusted content:// or file:// URI copied to app-private
 *   cache before any background work (T-02-25).
 * Size: files exceeding max_upload_bytes are rejected at enqueue time (T-02-26).
 */
@Entity(
    tableName = "upload_queue",
    indices = [
        Index(value = ["status"]),
        Index(value = ["created_at"])
    ]
)
data class UploadQueueEntity(

    /** Client-generated UUID — primary key for local queue management. */
    @PrimaryKey
    @ColumnInfo(name = "local_id")
    val localId: String,

    /**
     * Backend-assigned document UUID from the create-upload-session response.
     * Null until the first API call completes successfully.
     */
    @ColumnInfo(name = "document_id")
    val documentId: String? = null,

    /**
     * Original content:// or file:// URI from the picker/camera.
     * Stored for display only; actual bytes are read from cached_file_path.
     * T-02-25: this URI is untrusted; never send it to the backend.
     */
    @ColumnInfo(name = "source_uri")
    val sourceUri: String,

    /**
     * App-private file path of the cached copy. Set immediately on enqueue;
     * cleared after COMPLETE or CANCELED (T-02-29).
     */
    @ColumnInfo(name = "cached_file_path")
    val cachedFilePath: String,

    /**
     * MIME type of the document: application/pdf, image/jpeg, or image/png.
     * Validated at enqueue time; rejected if not in the allowed set (T-02-25).
     */
    @ColumnInfo(name = "content_type")
    val contentType: String,

    /** Human-readable file name shown in the upload confirmation screen. */
    @ColumnInfo(name = "display_name")
    val displayName: String,

    /**
     * Optional category hint from the empty-state chip that triggered the capture flow.
     * Sent to the backend as a hint only — never forces classification (D-03, D-06).
     */
    @ColumnInfo(name = "hint_category")
    val hintCategory: String? = null,

    /**
     * Current queue status. See status values above.
     * Initial value is QUEUED; updated by the Worker as it progresses.
     */
    @ColumnInfo(name = "status")
    val status: String = "QUEUED",

    /**
     * ISO-8601 creation timestamp (set once on enqueue; never updated).
     * Used for ordering the queue and for debugging.
     */
    @ColumnInfo(name = "created_at")
    val createdAt: String,

    /**
     * ISO-8601 last-update timestamp. Updated on every status change.
     */
    @ColumnInfo(name = "updated_at")
    val updatedAt: String,

    /** WorkManager retry count — incremented by the Worker on each attempt. */
    @ColumnInfo(name = "retry_count")
    val retryCount: Int = 0,

    /**
     * Last error message for debugging and "Couldn't read clearly" UI state.
     * Null when status is QUEUED, UPLOADING, READING_TEXT, EXTRACTING_INFO, or COMPLETE.
     */
    @ColumnInfo(name = "last_error")
    val lastError: String? = null
)
