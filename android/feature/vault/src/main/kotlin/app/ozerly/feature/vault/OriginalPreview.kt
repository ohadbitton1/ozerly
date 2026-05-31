package app.ozerly.feature.vault

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.automirrored.rounded.OpenInNew
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Description
import androidx.compose.material.icons.rounded.Image
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalUriHandler
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

/**
 * Original document preview composable for the "Original" tab.
 *
 * Trust surface: the Original tab lets users verify extracted info against the source document.
 * (VAULT-05, D-10, 02-CONTEXT.md)
 *
 * Displays:
 * - File name (displayName / originalFilename) — always visible at top
 * - Page indicator where relevant (e.g., "Page 1 of 3" for PDFs)
 * - Stable aspect ratio placeholder for the document preview so loading does not
 *   resize the surrounding layout (02-UI-SPEC.md component contract)
 * - Card tab remains reachable via the TabRow above this composable
 *
 * T-02-30: Source preview uses authenticated signed download URL or app-private file only.
 * No raw GCS paths displayed.
 *
 * @param fileName      The original file name to display.
 * @param originalUri   The authenticated signed URL or local file URI for the document.
 *                      Null means the document is still processing or preview is unavailable.
 * @param isProcessing  True only when backend/local status is still processing.
 * @param contentType   Backend content type, used to label PDF/image fallback states.
 * @param fileExtension Backend file extension, used when signed URLs do not expose an extension.
 * @param pageCount     Number of pages for PDF documents; null for images.
 * @param currentPage   Currently displayed page (1-indexed); used with [pageCount] for indicator.
 * @param modifier      Compose modifier.
 */
@Composable
fun OriginalPreview(
    fileName: String,
    originalUri: String?,
    isProcessing: Boolean,
    contentType: String? = null,
    fileExtension: String? = null,
    pageCount: Int?,
    currentPage: Int = 1,
    pageText: String? = null,
    modifier: Modifier = Modifier
) {
    val uriHandler = LocalUriHandler.current
    val normalizedExtension = fileExtension.orEmpty().lowercase()
    val normalizedContentType = contentType.orEmpty().lowercase()
    val isPdf = normalizedContentType == "application/pdf" || normalizedExtension == "pdf" ||
        fileName.endsWith(".pdf", ignoreCase = true)
    val isImage = normalizedContentType.startsWith("image/") ||
        normalizedExtension in setOf("jpg", "jpeg", "png") ||
        fileName.endsWith(".jpg", ignoreCase = true) ||
        fileName.endsWith(".jpeg", ignoreCase = true) ||
        fileName.endsWith(".png", ignoreCase = true)

    Column(
        modifier = modifier
            .fillMaxWidth()
            .verticalScroll(rememberScrollState())
            .padding(horizontal = 20.dp, vertical = 16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp)
    ) {
        // File name — always visible, wraps to two lines max
        Row(
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(8.dp),
            modifier = Modifier.fillMaxWidth()
        ) {
            Icon(
                imageVector = if (isImage) Icons.Rounded.Image else Icons.Rounded.Description,
                contentDescription = null,
                modifier = Modifier.size(20.dp),
                tint = MaterialTheme.colorScheme.onSurfaceVariant
            )

            Text(
                text = fileName,
                style = MaterialTheme.typography.titleSmall.copy(
                    fontWeight = FontWeight.Bold,
                    fontSize = 14.sp
                ),
                maxLines = 2,
                overflow = TextOverflow.Ellipsis,
                color = MaterialTheme.colorScheme.onSurface,
                modifier = Modifier.weight(1f)
            )
        }

        // Page indicator — citation navigation can provide a page before page count is known.
        if (pageCount != null && pageCount > 1) {
            Text(
                text = "Page $currentPage of $pageCount",
                style = MaterialTheme.typography.labelSmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant
            )
        } else if (isPdf) {
            Text(
                text = "Page $currentPage",
                style = MaterialTheme.typography.labelSmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant
            )
        }

        Spacer(modifier = Modifier.height(4.dp))

        // Stable aspect ratio preview area — does not resize when content loads
        // Aspect ratio 0.707 approximates A4 / letter page dimensions
        // This prevents layout shifts while the document loads (02-UI-SPEC.md)
        Box(
            modifier = Modifier
                .fillMaxWidth()
                .aspectRatio(0.707f)  // stable aspect ratio (A4 portrait)
                .background(
                    color = MaterialTheme.colorScheme.surfaceContainerLow,
                    shape = MaterialTheme.shapes.medium
                ),
            contentAlignment = Alignment.Center
        ) {
            if (originalUri == null) {
                if (!pageText.isNullOrBlank()) {
                    // OCR-text fallback for the cited page (Issue A — UAT
                    // follow-up). When no signed download URL is available,
                    // render the indexed OCR text for the current page so
                    // citation chips have something to verify against.
                    Column(
                        modifier = Modifier
                            .fillMaxWidth()
                            .verticalScroll(rememberScrollState())
                            .padding(horizontal = 16.dp, vertical = 16.dp),
                        verticalArrangement = Arrangement.spacedBy(8.dp)
                    ) {
                        Text(
                            text = pageText,
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.onSurface
                        )
                    }
                } else {
                    // Document not yet available — show a calm placeholder
                    Column(
                        horizontalAlignment = Alignment.CenterHorizontally,
                        verticalArrangement = Arrangement.spacedBy(8.dp)
                    ) {
                        Icon(
                            imageVector = Icons.Rounded.Description,
                            contentDescription = null,
                            modifier = Modifier.size(48.dp),
                            tint = MaterialTheme.colorScheme.onSurfaceVariant.copy(alpha = 0.5f)
                        )
                        Text(
                            text = if (isProcessing) {
                                "Original document preview will appear here when processing completes."
                            } else {
                                "Original document preview is unavailable."
                            },
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant.copy(alpha = 0.7f),
                            modifier = Modifier.padding(horizontal = 32.dp),
                            textAlign = TextAlign.Center
                        )
                    }
                }
            } else {
                // Inline PDF rendering is not available in this module yet. Present an explicit
                // external-open fallback instead of a blank placeholder.
                Column(
                    horizontalAlignment = Alignment.CenterHorizontally,
                    verticalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    Icon(
                        imageVector = Icons.Rounded.Description,
                        contentDescription = null,
                        modifier = Modifier.size(48.dp),
                        tint = MaterialTheme.colorScheme.primary.copy(alpha = 0.6f)
                    )
                    Text(
                        text = fileName,
                        style = MaterialTheme.typography.bodyMedium.copy(
                            fontWeight = FontWeight.Bold
                        ),
                        color = MaterialTheme.colorScheme.onSurface,
                        maxLines = 2,
                        overflow = TextOverflow.Ellipsis,
                        modifier = Modifier.padding(horizontal = 32.dp),
                        textAlign = TextAlign.Center
                    )
                    if (pageCount != null) {
                        Text(
                            text = "$pageCount ${if (pageCount == 1) "page" else "pages"}",
                            style = MaterialTheme.typography.labelSmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant
                        )
                    }
                    Text(
                        text = if (isPdf) {
                            "Inline PDF preview is unavailable."
                        } else {
                            "Inline preview is unavailable."
                        },
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        textAlign = TextAlign.Center,
                        modifier = Modifier.padding(horizontal = 32.dp)
                    )
                    OutlinedButton(
                        onClick = { uriHandler.openUri(originalUri) },
                    ) {
                        Icon(
                            imageVector = Icons.AutoMirrored.Rounded.OpenInNew,
                            contentDescription = null,
                            modifier = Modifier.size(18.dp)
                        )
                        Text(
                            text = "Open original document",
                            modifier = Modifier.padding(start = 8.dp)
                        )
                    }
                }
            }
        }
    }
}
