package app.ozerly.feature.capture

import android.net.Uri
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.CameraAlt
import androidx.compose.material.icons.rounded.FolderOpen
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.SheetState
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

/**
 * M3 modal bottom sheet for document capture entry point.
 *
 * Shown when the user taps the vault FAB or an empty-state category chip.
 * Contains exactly two options: "Take Photo" and "Choose File" (D-05, 02-UI-SPEC.md).
 * The Android share sheet (ING-03) is system-level — no in-app option needed here.
 *
 * @param onTakePhoto     Callback when "Take Photo" is selected. Launches CameraCaptureScreen.
 * @param onChooseFile    Callback when "Choose File" is selected. Launches system file picker.
 * @param onDismiss       Callback when sheet is dismissed without selection.
 * @param hintCategory    Optional category hint from the empty-state chip that triggered this sheet.
 *                        Passed through to the capture flow as a hint only — never forced (D-03).
 */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun CaptureBottomSheet(
    onTakePhoto: (hintCategory: String?) -> Unit,
    onChooseFile: (hintCategory: String?) -> Unit,
    onDismiss: () -> Unit,
    hintCategory: String? = null,
    sheetState: SheetState = rememberModalBottomSheetState()
) {
    ModalBottomSheet(
        onDismissRequest = onDismiss,
        sheetState = sheetState,
        containerColor = MaterialTheme.colorScheme.surfaceContainerLow
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 24.dp)
                .padding(bottom = 32.dp)
        ) {
            // Sheet title — "Add a document" (02-UI-SPEC.md copywriting contract)
            Text(
                text = "Add a document",
                style = MaterialTheme.typography.titleLarge.copy(
                    fontWeight = FontWeight.Bold,
                    fontSize = 20.sp
                ),
                modifier = Modifier.padding(bottom = 24.dp)
            )

            // Option 1: Take Photo (ING-01)
            CaptureOptionRow(
                icon = {
                    Icon(
                        imageVector = Icons.Rounded.CameraAlt,
                        contentDescription = null,
                        modifier = Modifier.size(24.dp),
                        tint = MaterialTheme.colorScheme.primary
                    )
                },
                label = "Take Photo",
                onClick = { onTakePhoto(hintCategory) }
            )

            Spacer(modifier = Modifier.height(8.dp))

            // Option 2: Choose File (ING-02)
            CaptureOptionRow(
                icon = {
                    Icon(
                        imageVector = Icons.Rounded.FolderOpen,
                        contentDescription = null,
                        modifier = Modifier.size(24.dp),
                        tint = MaterialTheme.colorScheme.primary
                    )
                },
                label = "Choose File",
                onClick = { onChooseFile(hintCategory) }
            )
        }
    }
}

/**
 * Single option row inside the capture bottom sheet.
 *
 * 48dp minimum height for accessibility (NFR-20, 02-UI-SPEC.md touch target contract).
 */
@Composable
private fun CaptureOptionRow(
    icon: @Composable () -> Unit,
    label: String,
    onClick: () -> Unit,
    modifier: Modifier = Modifier
) {
    Surface(
        onClick = onClick,
        modifier = modifier
            .fillMaxWidth()
            .height(56.dp)
            .semantics { contentDescription = label },
        color = MaterialTheme.colorScheme.surfaceContainerLow,
        shape = MaterialTheme.shapes.medium
    ) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 8.dp),
            verticalAlignment = Alignment.CenterVertically
        ) {
            icon()
            Spacer(modifier = Modifier.width(16.dp))
            Text(
                text = label,
                style = MaterialTheme.typography.bodyLarge.copy(
                    fontWeight = FontWeight.Bold
                ),
                color = MaterialTheme.colorScheme.onSurface
            )
        }
    }
}
