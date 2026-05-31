package app.ozerly.feature.capture

import android.net.Uri
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.hilt.navigation.compose.hiltViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import kotlinx.coroutines.delay

/**
 * Upload confirmation screen shown after camera capture, file picker, or share import.
 *
 * Displays:
 * - Document preview placeholder
 * - Heading: "Adding your document" (02-UI-SPEC.md copywriting contract)
 * - Status: "Uploading..." (02-UI-SPEC.md copywriting contract)
 * - Cancel button: "Cancel upload" (02-UI-SPEC.md copywriting contract)
 *
 * Behaviour:
 * - Calls [CaptureViewModel.enqueueUpload] on composition to insert Room row and enqueue WorkManager.
 * - After 1.5 seconds (within the D-06 1-2 second window), navigates back to Vault automatically.
 * - "Cancel upload" calls [CaptureViewModel.cancelUpload] and navigates back immediately.
 *
 * This screen is the single confirmation surface for ALL import paths:
 * camera → here, file picker → here, share sheet → here (D-06, ING-03).
 *
 * @param sourceUri      The URI from camera output, file picker, or share sheet.
 * @param additionalUris Additional URIs for multi-file share imports (enqueued silently).
 * @param onConfirmed    Called after auto-return delay (navigates to Vault).
 * @param onCanceled     Called when user taps "Cancel upload".
 * @param hintCategory   Optional category hint (from empty-state chip — never forced, D-06).
 */
@Composable
fun UploadConfirmationScreen(
    sourceUri: Uri,
    additionalUris: List<Uri> = emptyList(),
    onConfirmed: () -> Unit,
    onCanceled: () -> Unit,
    hintCategory: String? = null,
    viewModel: CaptureViewModel = hiltViewModel()
) {
    val uiState by viewModel.uiState.collectAsStateWithLifecycle()

    // Enqueue upload on first composition (D-06: insert before returning to vault)
    LaunchedEffect(sourceUri) {
        viewModel.enqueueUpload(
            sourceUri = sourceUri,
            hintCategory = hintCategory
        )
        // Enqueue additional URIs silently (multi-file share import)
        additionalUris.forEach { uri ->
            viewModel.enqueueUpload(sourceUri = uri, hintCategory = hintCategory)
        }
    }

    // Auto-return to vault after 1.5 seconds (D-06: 1-2 second return window)
    LaunchedEffect(uiState) {
        if (uiState is CaptureUiState.Queued) {
            delay(1500L)
            onConfirmed()
        }
    }

    Scaffold(
        containerColor = MaterialTheme.colorScheme.background
    ) { paddingValues ->
        Column(
            modifier = Modifier
                .fillMaxSize()
                .padding(paddingValues)
                .padding(horizontal = 32.dp),
            horizontalAlignment = Alignment.CenterHorizontally,
            verticalArrangement = Arrangement.Center
        ) {
            // Document preview placeholder (D-06: show preview)
            DocumentPreview(uri = sourceUri)

            Spacer(modifier = Modifier.height(40.dp))

            // Heading — "Adding your document" (02-UI-SPEC.md copywriting contract)
            Text(
                text = "Adding your document",
                style = MaterialTheme.typography.headlineMedium.copy(
                    fontWeight = FontWeight.Bold,
                    fontSize = 28.sp
                ),
                textAlign = TextAlign.Center,
                color = MaterialTheme.colorScheme.onSurface
            )

            Spacer(modifier = Modifier.height(16.dp))

            // Status — "Uploading..." with progress indicator (02-UI-SPEC.md copywriting contract)
            when (uiState) {
                is CaptureUiState.Queuing, is CaptureUiState.Queued -> {
                    CircularProgressIndicator(
                        modifier = Modifier.size(24.dp),
                        color = MaterialTheme.colorScheme.primary,
                        strokeWidth = 2.dp
                    )
                    Spacer(modifier = Modifier.height(8.dp))
                    Text(
                        text = "Uploading...",
                        style = MaterialTheme.typography.bodyMedium.copy(fontSize = 16.sp),
                        color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                }
                is CaptureUiState.Error -> {
                    Text(
                        text = (uiState as CaptureUiState.Error).message,
                        style = MaterialTheme.typography.bodyMedium,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        textAlign = TextAlign.Center
                    )
                }
                else -> {
                    // Idle / Canceled — still show uploading status while transitioning
                    Text(
                        text = "Uploading...",
                        style = MaterialTheme.typography.bodyMedium.copy(fontSize = 16.sp),
                        color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                }
            }

            Spacer(modifier = Modifier.height(32.dp))

            // Cancel button — "Cancel upload" (02-UI-SPEC.md copywriting contract)
            OutlinedButton(
                onClick = {
                    viewModel.cancelUpload()
                    onCanceled()
                },
                modifier = Modifier
                    .fillMaxWidth()
                    .height(48.dp)
            ) {
                Text(
                    text = "Cancel upload",
                    style = MaterialTheme.typography.labelLarge.copy(fontWeight = FontWeight.Bold)
                )
            }
        }
    }
}

/**
 * Document preview composable.
 *
 * Shows a placeholder with stable aspect ratio while the document loads.
 * Stable aspect ratio prevents layout shifts (02-UI-SPEC.md component inventory).
 */
@Composable
private fun DocumentPreview(
    uri: Uri,
    modifier: Modifier = Modifier
) {
    Box(
        modifier = modifier
            .fillMaxWidth(0.7f)
            .aspectRatio(0.707f) // A4 portrait ratio for document preview
            .clip(MaterialTheme.shapes.medium)
            .background(MaterialTheme.colorScheme.surfaceContainerLow),
        contentAlignment = Alignment.Center
    ) {
        // Thumbnail placeholder — document name as accessibility text
        Text(
            text = uri.lastPathSegment ?: "Document",
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
            textAlign = TextAlign.Center,
            modifier = Modifier.padding(16.dp)
        )
    }
}
