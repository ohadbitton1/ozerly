package app.ozerly.core.upload

import android.content.Context
import android.net.Uri
import androidx.work.BackoffPolicy
import androidx.work.Constraints
import androidx.work.Data
import androidx.work.NetworkType
import androidx.work.OneTimeWorkRequest
import androidx.work.WorkManager
import app.ozerly.core.database.UploadQueueDao
import app.ozerly.core.database.entities.UploadQueueEntity
import dagger.hilt.android.qualifiers.ApplicationContext
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.withContext
import java.io.File
import java.io.FileNotFoundException
import java.io.IOException
import java.time.Instant
import java.util.UUID
import java.util.concurrent.TimeUnit
import javax.inject.Inject
import javax.inject.Singleton

/** Maximum allowed file size before enqueue is rejected (T-02-26 DoS mitigation). */
const val MAX_UPLOAD_BYTES = 50L * 1024 * 1024 // 50 MB

/** Set of MIME types accepted at enqueue time (T-02-25 MIME validation). */
val ALLOWED_MIME_TYPES = setOf("application/pdf", "image/jpeg", "image/png")

/**
 * Result returned by [UploadQueueRepository.enqueueUpload].
 */
sealed class EnqueueResult {
    /** Upload was queued successfully. [localId] is the client-generated UUID. */
    data class Success(val localId: String) : EnqueueResult()
    /** File MIME type is not PDF, JPEG, or PNG (T-02-25). */
    data class UnsupportedMimeType(val mimeType: String?) : EnqueueResult()
    /** File exceeds [MAX_UPLOAD_BYTES] (T-02-26). */
    data class FileTooLarge(val sizeBytes: Long) : EnqueueResult()
    /** Could not copy the source URI to app-private cache. */
    data class CacheCopyFailed(val reason: String) : EnqueueResult()
}

/**
 * Repository responsible for the offline upload queue.
 *
 * ## Ordering contract (T-02-35 — Room insert before network work)
 * 1. Validate MIME type and file size.
 * 2. Copy source URI bytes to app-private cache (T-02-25 — untrusted URI isolation).
 * 3. Insert [UploadQueueEntity] with status=QUEUED into Room.
 * 4. Enqueue [DocumentUploadWorker] OneTimeWorkRequest with [NetworkType.CONNECTED] constraint.
 *
 * This ordering guarantees that if the process dies after step 3 but before step 4 (or
 * after step 4 but before the worker runs), the document row survives in SQLite and can
 * be re-queued on next boot.
 *
 * ## Security (T-02-29)
 * Cached files live in [Context.cacheDir]/upload_queue/ which is app-private storage
 * not accessible to other apps. The worker deletes the cached file after COMPLETE or CANCELED.
 */
@Singleton
class UploadQueueRepository @Inject constructor(
    @ApplicationContext private val context: Context,
    private val uploadQueueDao: UploadQueueDao
) {

    /**
     * Observe all non-terminal upload queue rows.
     *
     * The vault screen subscribes to this to show QUEUED/UPLOADING/WAITING_FOR_CONNECTION
     * documents as in-progress cards.
     */
    fun observePending(): Flow<List<UploadQueueEntity>> = uploadQueueDao.observePending()

    /**
     * Enqueue a document for upload.
     *
     * @param sourceUri The content:// or file:// URI from the file picker or camera output.
     * @param mimeType  MIME type declared by the picker or inferred from the camera capture.
     * @param displayName Human-readable file name for the upload confirmation screen.
     * @param hintCategory Optional category hint from the empty-state chip (never forced).
     *
     * @return [EnqueueResult.Success] on success, or a specific failure variant.
     */
    suspend fun enqueueUpload(
        sourceUri: Uri,
        mimeType: String?,
        displayName: String,
        hintCategory: String? = null
    ): EnqueueResult = withContext(Dispatchers.IO) {

        // --- Step 1: Validate MIME type (T-02-25) ---
        if (mimeType == null || mimeType !in ALLOWED_MIME_TYPES) {
            return@withContext EnqueueResult.UnsupportedMimeType(mimeType)
        }

        // --- Step 2: Copy to app-private cache (T-02-25) ---
        val cacheDir = File(context.cacheDir, "upload_queue").also { it.mkdirs() }
        val localId = UUID.randomUUID().toString()
        val extension = mimeTypeToExtension(mimeType)
        val cachedFile = File(cacheDir, "$localId.$extension")

        try {
            context.contentResolver.openInputStream(sourceUri)?.use { input ->
                cachedFile.outputStream().use { output ->
                    input.copyTo(output)
                }
            } ?: return@withContext EnqueueResult.CacheCopyFailed("Could not open input stream for URI: $sourceUri")
        } catch (e: FileNotFoundException) {
            return@withContext EnqueueResult.CacheCopyFailed("URI not found: ${e.message}")
        } catch (e: IOException) {
            return@withContext EnqueueResult.CacheCopyFailed("IO error copying URI: ${e.message}")
        }

        // --- Validate file size AFTER copy (T-02-26) ---
        val fileSize = cachedFile.length()
        if (fileSize > MAX_UPLOAD_BYTES) {
            cachedFile.delete()
            return@withContext EnqueueResult.FileTooLarge(fileSize)
        }

        val now = Instant.now().toString()

        // --- Step 3: Insert Room row BEFORE WorkManager enqueue (T-02-35) ---
        val entity = UploadQueueEntity(
            localId = localId,
            documentId = null,
            sourceUri = sourceUri.toString(),
            cachedFilePath = cachedFile.absolutePath,
            contentType = mimeType,
            displayName = displayName,
            hintCategory = hintCategory,
            status = "QUEUED",
            createdAt = now,
            updatedAt = now,
            retryCount = 0,
            lastError = null
        )
        uploadQueueDao.insert(entity)

        // --- Step 4: Enqueue WorkManager OneTimeWorkRequest with NetworkType.CONNECTED ---
        val constraints = Constraints.Builder()
            .setRequiredNetworkType(NetworkType.CONNECTED)
            .build()

        val inputData = Data.Builder()
            .putString(DocumentUploadWorker.KEY_LOCAL_ID, localId)
            .build()

        val workRequest = OneTimeWorkRequest.Builder(DocumentUploadWorker::class.java)
            .setConstraints(constraints)
            .setInputData(inputData)
            .setBackoffCriteria(
                BackoffPolicy.EXPONENTIAL,
                10_000L, // 10 second initial backoff; doubles on each retry (T-02-37)
                TimeUnit.MILLISECONDS
            )
            .addTag(DocumentUploadWorker.TAG_UPLOAD)
            .build()

        WorkManager.getInstance(context).enqueue(workRequest)

        EnqueueResult.Success(localId)
    }

    /**
     * Cancel a queued or in-progress upload.
     *
     * If the worker has already started (status != QUEUED), the WorkManager request
     * is still canceled but the backend may have already created a partial session.
     * The status transitions to CANCELED; the vault card disappears.
     *
     * The cached file is deleted immediately (T-02-29).
     */
    suspend fun cancelUpload(localId: String) = withContext(Dispatchers.IO) {
        val entity = uploadQueueDao.getById(localId) ?: return@withContext
        val now = Instant.now().toString()

        // Delete cached file (T-02-29)
        val cachedFile = File(entity.cachedFilePath)
        if (cachedFile.exists()) {
            cachedFile.delete()
        }

        uploadQueueDao.cancel(localId, now)
        WorkManager.getInstance(context).cancelAllWorkByTag("${ DocumentUploadWorker.TAG_UPLOAD}:$localId")
    }

    suspend fun deleteQueueEntriesForDocument(documentId: String) = withContext(Dispatchers.IO) {
        uploadQueueDao.deleteByDocumentId(documentId)
        uploadQueueDao.deleteByLocalId(documentId)
    }

    private fun mimeTypeToExtension(mimeType: String): String = when (mimeType) {
        "application/pdf" -> "pdf"
        "image/jpeg" -> "jpg"
        "image/png" -> "png"
        else -> "bin"
    }
}
