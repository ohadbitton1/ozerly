package app.ozerly.feature.capture

import android.content.Context
import android.net.Uri
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import app.ozerly.core.upload.EnqueueResult
import app.ozerly.core.upload.UploadQueueRepository
import dagger.hilt.android.lifecycle.HiltViewModel
import dagger.hilt.android.qualifiers.ApplicationContext
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch
import javax.inject.Inject

/**
 * UI state for the upload confirmation screen.
 */
sealed class CaptureUiState {
    /** Initial state — no upload in progress. */
    object Idle : CaptureUiState()
    /** Upload is being enqueued (Room insert + WorkManager enqueue in progress). */
    object Queuing : CaptureUiState()
    /** Upload successfully inserted into Room queue. Auto-return to vault timer starts now. */
    data class Queued(val localId: String) : CaptureUiState()
    /** Enqueue failed (unsupported MIME type, file too large, or IO error). */
    data class Error(val message: String) : CaptureUiState()
    /** User canceled the upload. */
    object Canceled : CaptureUiState()
}

/**
 * ViewModel for the capture flow: CaptureBottomSheet → CameraCaptureScreen/File picker
 * → UploadConfirmationScreen.
 *
 * Follows the canonical ViewModel pattern: @HiltViewModel, MutableStateFlow<UiState>,
 * viewModelScope.launch (android/core/util/UiState.kt reference pattern).
 *
 * Key contract: [enqueueUpload] calls [UploadQueueRepository.enqueueUpload] which
 * copies the URI to app-private cache, inserts the Room row, and enqueues the
 * WorkManager request — in that order (T-02-35).
 *
 * The hint category from the empty-state chip is passed through but NEVER forced as
 * the document's final category (D-03, D-06). The backend may use it as a seed.
 *
 * NEVER send user_id — derived from JWT (T-02-28).
 */
@HiltViewModel
class CaptureViewModel @Inject constructor(
    @ApplicationContext private val context: Context,
    private val uploadQueueRepository: UploadQueueRepository
) : ViewModel() {

    private val _uiState = MutableStateFlow<CaptureUiState>(CaptureUiState.Idle)
    val uiState: StateFlow<CaptureUiState> = _uiState.asStateFlow()

    /** The local_id of the most recently enqueued upload (used for cancel). */
    private var lastEnqueuedLocalId: String? = null

    /**
     * Enqueue a document upload.
     *
     * Resolves display name from the URI if possible; falls back to a timestamp-based name.
     * The hint category is passed as-is and NEVER forces the backend classification (D-03).
     *
     * On success, transitions to [CaptureUiState.Queued] — the confirmation screen then
     * triggers the 1.5 second auto-return timer.
     *
     * @param sourceUri    URI from camera output, file picker, or share sheet.
     * @param hintCategory Optional category hint from empty-state chip (not forced).
     */
    fun enqueueUpload(sourceUri: Uri, hintCategory: String? = null) {
        viewModelScope.launch {
            _uiState.value = CaptureUiState.Queuing

            val mimeType = resolveMimeType(sourceUri)
            val displayName = resolveDisplayName(sourceUri)

            val result = uploadQueueRepository.enqueueUpload(
                sourceUri = sourceUri,
                mimeType = mimeType,
                displayName = displayName,
                hintCategory = hintCategory  // hint only — does not force category (D-03)
            )

            _uiState.value = when (result) {
                is EnqueueResult.Success -> {
                    lastEnqueuedLocalId = result.localId
                    CaptureUiState.Queued(result.localId)
                }
                is EnqueueResult.UnsupportedMimeType ->
                    CaptureUiState.Error(
                        "This file type isn't supported. Please use a PDF, JPEG, or PNG."
                    )
                is EnqueueResult.FileTooLarge ->
                    CaptureUiState.Error(
                        "This file is too large. Please use a smaller file."
                    )
                is EnqueueResult.CacheCopyFailed ->
                    CaptureUiState.Error(
                        "Something didn't finish. Your document is still saved here - try again."
                    )
            }
        }
    }

    /**
     * Cancel the current or most-recently-queued upload.
     *
     * If the WorkManager request has not yet started, cancels before network call.
     * If already in progress, marks as recoverable canceled state (D-06).
     */
    fun cancelUpload() {
        val localId = lastEnqueuedLocalId ?: return
        viewModelScope.launch {
            uploadQueueRepository.cancelUpload(localId)
            _uiState.value = CaptureUiState.Canceled
        }
    }

    /** Reset state to Idle (used when navigating back to capture). */
    fun reset() {
        _uiState.value = CaptureUiState.Idle
        lastEnqueuedLocalId = null
    }

    /**
     * Resolve MIME type from URI. Tries ContentResolver first, then infers from extension.
     * Returns null if MIME type cannot be determined — enqueueUpload will reject it.
     */
    private fun resolveMimeType(uri: Uri): String? {
        return context.contentResolver.getType(uri)
            ?: when (uri.lastPathSegment?.substringAfterLast('.', "")?.lowercase()) {
                "pdf" -> "application/pdf"
                "jpg", "jpeg" -> "image/jpeg"
                "png" -> "image/png"
                else -> null
            }
    }

    /**
     * Resolve a human-readable display name from the URI.
     * Falls back to a timestamp-based name.
     */
    private fun resolveDisplayName(uri: Uri): String {
        // Try to get the display name from the content URI
        if (uri.scheme == "content") {
            try {
                context.contentResolver.query(
                    uri,
                    arrayOf(android.provider.OpenableColumns.DISPLAY_NAME),
                    null, null, null
                )?.use { cursor ->
                    if (cursor.moveToFirst()) {
                        val nameIndex = cursor.getColumnIndex(android.provider.OpenableColumns.DISPLAY_NAME)
                        if (nameIndex >= 0) {
                            return cursor.getString(nameIndex)
                        }
                    }
                }
            } catch (e: Exception) {
                // Fall through to default
            }
        }
        // File URI — use the file name
        uri.lastPathSegment?.let { if (it.isNotBlank()) return it }
        // Fallback
        return "Document ${System.currentTimeMillis()}"
    }
}
