package app.ozerly

import android.content.Intent
import android.net.Uri
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import app.ozerly.core.ui.theme.OzerlyTheme
import app.ozerly.feature.capture.UploadConfirmationScreen
import dagger.hilt.android.AndroidEntryPoint

/**
 * Activity that handles Android share-sheet imports (ACTION_SEND / ACTION_SEND_MULTIPLE).
 *
 * Registered in AndroidManifest.xml with intent filters for:
 *   - android.intent.action.SEND with MIME types: application/pdf, image/jpeg, image/png
 *   - android.intent.action.SEND_MULTIPLE with the same MIME types
 *
 * When the user shares a file to Ozerly, this activity extracts the Uri(s) from the
 * intent and routes them into [UploadConfirmationScreen] — the same confirmation flow
 * used by camera capture and the file picker (D-06: all imports use the same path).
 *
 * Security (T-02-25): the raw Uri is passed to [UploadQueueRepository.enqueueUpload]
 * which copies it to app-private cache before any background work. This activity never
 * reads or stores the bytes directly.
 *
 * After the confirmation screen returns, this activity finishes to remove it from the
 * back-stack and return the user to their previous app.
 */
@AndroidEntryPoint
class ShareImportActivity : ComponentActivity() {

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        val importedUris: List<Uri> = when (intent?.action) {
            Intent.ACTION_SEND -> {
                // Single file share
                @Suppress("DEPRECATION")
                val uri = intent.getParcelableExtra<Uri>(Intent.EXTRA_STREAM)
                listOfNotNull(uri)
            }
            Intent.ACTION_SEND_MULTIPLE -> {
                // Multiple files share — process each URI
                @Suppress("DEPRECATION")
                intent.getParcelableArrayListExtra<Uri>(Intent.EXTRA_STREAM)?.toList()
                    ?: emptyList()
            }
            else -> emptyList()
        }

        if (importedUris.isEmpty()) {
            // Nothing usable was shared — close immediately
            finish()
            return
        }

        setContent {
            OzerlyTheme {
                // Route the first imported URI into the upload confirmation flow.
                // Multiple-file imports enqueue sequentially; each shows its own confirmation.
                UploadConfirmationScreen(
                    sourceUri = importedUris.first(),
                    // Remaining URIs (if any) are enqueued silently — multi-import is best-effort
                    additionalUris = importedUris.drop(1),
                    onConfirmed = { finish() },
                    onCanceled = { finish() }
                )
            }
        }
    }
}
