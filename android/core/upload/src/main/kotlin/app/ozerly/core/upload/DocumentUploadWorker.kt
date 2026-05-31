package app.ozerly.core.upload

import android.content.Context
import android.util.Log
import androidx.hilt.work.HiltWorker
import androidx.work.CoroutineWorker
import androidx.work.WorkerParameters
import app.ozerly.core.database.UploadQueueDao
import app.ozerly.core.database.entities.UploadQueueEntity
import app.ozerly.core.network.CreateUploadSessionRequest
import app.ozerly.core.network.DocumentUploadCompleteRequest
import app.ozerly.core.network.DocumentUploadApiService
import dagger.assisted.Assisted
import dagger.assisted.AssistedInject
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.withContext
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.RequestBody.Companion.asRequestBody
import retrofit2.HttpException
import java.io.File
import java.net.URI
import java.net.URLDecoder
import java.time.Instant

/**
 * WorkManager worker that executes the three-step upload pipeline for a queued document.
 *
 * ## Prerequisites
 * - Network must be available (declared via [Constraints.setRequiredNetworkType(NetworkType.CONNECTED)])
 * - The [UploadQueueEntity] for [KEY_LOCAL_ID] must exist in Room (inserted before this is enqueued)
 *
 * ## Upload pipeline (ING-04, ING-05)
 * 1. Load queue entity from Room; transition status: QUEUED → UPLOADING
 * 2. POST create-upload-session → signed URL + document_id
 * 3. PUT raw bytes to signed URL (T-02-28: no user_id, no JWT to GCS)
 * 4. POST upload-complete → backend triggers OCR/extraction pipeline
 * 5. Update Room status to READING_TEXT (backend will update to EXTRACTING_INFO → READY via SSE/FCM)
 * 6. Delete cached file (T-02-29: app-private cache cleanup)
 *
 * ## Status labels (02-UI-SPEC.md copywriting contract)
 * - QUEUED               → "Waiting for connection" chip on the vault card (offline state)
 * - WAITING_FOR_CONNECTION → "Waiting for connection" chip
 * - UPLOADING            → "Uploading" chip
 * - READING_TEXT         → "Reading text" chip
 * - EXTRACTING_INFO      → "Extracting info" chip
 * - NEEDS_REPLACEMENT    → "Couldn't read clearly" chip + "Replace with a clearer photo" CTA
 *
 * ## Security (T-02-28)
 * This worker uses [DocumentUploadApiService] which routes through [AuthInterceptor].
 * The JWT is never sent to the GCS signed URL; [DocumentUploadApiService.putFileToSignedUrl]
 * marks that request so [AuthInterceptor] skips Firebase bearer injection.
 * NEVER send user_id in any request body — it is derived from the JWT server-side.
 *
 * ## Retry (T-02-37)
 * WorkManager uses exponential backoff (configured at enqueue time by [UploadQueueRepository]).
 * The worker returns [Result.retry()] on transient failures and [Result.failure()] on
 * permanent failures (MIME type rejected by backend, file not found on disk).
 */
@HiltWorker
class DocumentUploadWorker @AssistedInject constructor(
    @Assisted appContext: Context,
    @Assisted workerParams: WorkerParameters,
    private val uploadQueueDao: UploadQueueDao,
    private val uploadApiService: DocumentUploadApiService
) : CoroutineWorker(appContext, workerParams) {

    companion object {
        /** Input data key carrying the client-generated local_id for the queue row. */
        const val KEY_LOCAL_ID = "local_id"

        /**
         * WorkManager tag applied to every upload request.
         * Also used with localId suffix for per-item cancellation:
         *   "$TAG_UPLOAD:$localId"
         */
        const val TAG_UPLOAD = "document_upload"

        // Status constants (matching 02-UI-SPEC.md and UploadQueueEntity documentation)
        const val STATUS_QUEUED = "QUEUED"
        const val STATUS_WAITING_FOR_CONNECTION = "WAITING_FOR_CONNECTION"
        const val STATUS_UPLOADING = "UPLOADING"
        const val STATUS_READING_TEXT = "READING_TEXT"
        const val STATUS_EXTRACTING_INFO = "EXTRACTING_INFO"
        const val STATUS_NEEDS_REPLACEMENT = "NEEDS_REPLACEMENT"
        const val STATUS_COMPLETE = "COMPLETE"
        const val STATUS_CANCELED = "CANCELED"

        private const val STATUS_POLL_ATTEMPTS = 20
        private const val STATUS_POLL_DELAY_MS = 3_000L

        // UI chip labels (02-UI-SPEC.md copywriting contract — must match exactly)
        const val LABEL_WAITING_FOR_CONNECTION = "Waiting for connection"
        const val LABEL_UPLOADING = "Uploading"
        const val LABEL_READING_TEXT = "Reading text"
        const val LABEL_EXTRACTING_INFO = "Extracting info"
        const val LABEL_NEEDS_REPLACEMENT = "Couldn't read clearly"
    }

    override suspend fun doWork(): Result = withContext(Dispatchers.IO) {
        val localId = inputData.getString(KEY_LOCAL_ID)
            ?: return@withContext Result.failure()

        // --- Load entity ---
        val entity = uploadQueueDao.getById(localId)
            ?: return@withContext Result.failure() // Queue row was canceled/deleted; stop silently.

        // If already canceled, do nothing.
        if (entity.status == STATUS_CANCELED || entity.status == STATUS_COMPLETE) {
            return@withContext Result.success()
        }

        // --- Step 1: Transition to UPLOADING ---
        val now = Instant.now().toString()
        val updatedEntity = entity.copy(status = STATUS_UPLOADING, updatedAt = now)
        uploadQueueDao.update(updatedEntity)

        // --- Validate cached file still exists ---
        val cachedFile = File(entity.cachedFilePath)
        if (!cachedFile.exists()) {
            // File was deleted (e.g., storage cleanup) — permanent failure
            markNeedsReplacement(localId, "Cached file not found: ${entity.cachedFilePath}")
            return@withContext Result.failure()
        }

        return@withContext try {
            // --- Step 2: Create upload session (POST) ---
            val sessionRequest = CreateUploadSessionRequest(
                contentType = entity.contentType,
                displayName = entity.displayName,
                fileSizeBytes = cachedFile.length(),
                hintCategory = entity.hintCategory
                // NOTE: no user_id — derived from JWT server-side (T-02-28)
            )
            val session = uploadApiService.createUploadSession(sessionRequest).data

            // Persist document_id returned from backend
            val sessionNow = Instant.now().toString()
            uploadQueueDao.updateStatusAndDocumentId(
                localId = localId,
                status = STATUS_UPLOADING,
                documentId = session.documentId,
                updatedAt = sessionNow
            )

            // --- Step 3: PUT bytes to signed URL (no auth header — T-02-28) ---
            val requestBody = cachedFile.asRequestBody(entity.contentType.toMediaType())
            logSignedPutAttempt(session.signedUrl, entity.contentType, cachedFile.length())
            val putResponse = uploadApiService.putFileToSignedUrl(
                signedUrl = session.signedUrl,
                contentType = entity.contentType,
                body = requestBody
            )
            if (!putResponse.isSuccessful) {
                val errorBody = putResponse.errorBody()?.string().orEmpty()
                val message = buildString {
                    append("GCS PUT failed: HTTP ")
                    append(putResponse.code())
                    val responseMessage = putResponse.message()
                    if (responseMessage.isNotBlank()) {
                        append(" ")
                        append(responseMessage)
                    }
                    if (errorBody.isNotBlank()) {
                        append(" body=")
                        append(errorBody)
                    }
                }
                Log.e("Upload", message)
                markNeedsReplacement(localId, message)
                return@withContext Result.failure()
            }
            Log.d("Upload", "GCS PUT succeeded for document_id=${session.documentId}")

            // --- Step 4: Notify backend upload is complete ---
            // upload-complete endpoint triggers OCR/extraction pipeline
            uploadApiService.uploadComplete(
                documentId = session.documentId,
                request = DocumentUploadCompleteRequest(
                    gcsPath = extractGcsPathFromSignedUrl(session.signedUrl)
                )
            )

            // --- Step 5: Transition to READING_TEXT (backend advances from here via FCM/SSE) ---
            val completeNow = Instant.now().toString()
            uploadQueueDao.updateStatus(localId, STATUS_READING_TEXT, completeNow)
            pollBackendStatus(localId, session.documentId)

            // --- Step 6: Delete cached file (T-02-29) ---
            cachedFile.delete()

            Result.success()

        } catch (e: HttpException) {
            val retryNow = Instant.now().toString()
            when {
                // 4xx — likely a permanent client error (unsupported format, too large)
                e.code() in 400..499 -> {
                    markNeedsReplacement(localId, "Backend rejected upload: ${e.code()} ${e.message}")
                    Result.failure()
                }
                // 5xx or other — transient; WorkManager will retry with exponential backoff
                else -> {
                    uploadQueueDao.update(
                        uploadQueueDao.getById(localId)?.copy(
                            status = STATUS_WAITING_FOR_CONNECTION,
                            retryCount = entity.retryCount + 1,
                            lastError = "HTTP ${e.code()}: ${e.message}",
                            updatedAt = retryNow
                        ) ?: return@withContext Result.failure()
                    )
                    Result.retry()
                }
            }
        } catch (e: Exception) {
            // Network/IO error — transient; retry
            val retryNow = Instant.now().toString()
            uploadQueueDao.update(
                uploadQueueDao.getById(localId)?.copy(
                    status = STATUS_WAITING_FOR_CONNECTION,
                    retryCount = entity.retryCount + 1,
                    lastError = e.message ?: "Unknown error",
                    updatedAt = retryNow
                ) ?: return@withContext Result.failure()
            )
            Result.retry()
        }
    }

    private suspend fun pollBackendStatus(localId: String, documentId: String) {
        repeat(STATUS_POLL_ATTEMPTS) {
            val statusResponse = uploadApiService.getDocumentStatus(documentId).data
            val normalized = statusResponse.processingStatus.uppercase()
            val now = Instant.now().toString()
            when (normalized) {
                "READY" -> {
                    uploadQueueDao.updateStatus(localId, STATUS_COMPLETE, now)
                    return
                }
                "NEEDS_REPLACEMENT", "FAILED" -> {
                    uploadQueueDao.update(
                        uploadQueueDao.getById(localId)?.copy(
                            status = STATUS_NEEDS_REPLACEMENT,
                            lastError = statusResponse.statusDetail,
                            updatedAt = now
                        ) ?: return
                    )
                    return
                }
                "EXTRACTING_INFO" -> uploadQueueDao.updateStatus(localId, STATUS_EXTRACTING_INFO, now)
                "READING_TEXT", "QUEUED", "UPLOADING", "PENDING_UPLOAD" -> {
                    uploadQueueDao.updateStatus(localId, STATUS_READING_TEXT, now)
                }
            }
            delay(STATUS_POLL_DELAY_MS)
        }
    }

    private fun logSignedPutAttempt(signedUrl: String, contentType: String, fileSizeBytes: Long) {
        val uri = URI(signedUrl)
        val host = uri.host.orEmpty()
        val isGcs = host == "storage.googleapis.com" || host.endsWith(".storage.googleapis.com")
        Log.d(
            "Upload",
            "Starting GCS PUT host=$host is_gcs=$isGcs content_type=$contentType file_size_bytes=$fileSizeBytes"
        )
    }

    private suspend fun markNeedsReplacement(localId: String, error: String) {
        val now = Instant.now().toString()
        uploadQueueDao.getById(localId)?.let { current ->
            uploadQueueDao.update(
                current.copy(
                    status = STATUS_NEEDS_REPLACEMENT,
                    lastError = error,
                    updatedAt = now
                )
            )
        }
    }

    private fun extractGcsPathFromSignedUrl(signedUrl: String): String {
        val rawPath = URI(signedUrl).rawPath.orEmpty().trimStart('/')
        val decodedPath = URLDecoder.decode(rawPath, Charsets.UTF_8.name())
        val marker = "/original."
        val originalIndex = decodedPath.lastIndexOf(marker)
        if (originalIndex < 0) {
            return decodedPath
        }

        val beforeOriginal = decodedPath.substring(0, originalIndex)
        val documentStart = beforeOriginal.lastIndexOf('/')
        if (documentStart < 0) {
            return decodedPath
        }
        val userStart = beforeOriginal.lastIndexOf('/', documentStart - 1)
        return if (userStart >= 0) {
            decodedPath.substring(userStart + 1)
        } else {
            decodedPath
        }
    }
}
