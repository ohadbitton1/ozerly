package app.ozerly.feature.proactive

import android.content.Intent
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.hilt.navigation.compose.hiltViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import app.ozerly.core.util.UiState

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun ActionReviewSheet(
    documentId: String,
    obligationId: String?,
    initialActionType: String,
    onDismiss: () -> Unit,
    modifier: Modifier = Modifier,
    viewModel: ActionViewModel = hiltViewModel(),
    canResolveIntent: (Intent) -> Boolean = defaultIntentResolver(),
) {
    val uiState by viewModel.uiState.collectAsStateWithLifecycle()
    val saveState by viewModel.saveState.collectAsStateWithLifecycle()
    LaunchedEffect(documentId, obligationId, initialActionType) {
        viewModel.resetSaveState()
        viewModel.generate(documentId, obligationId, initialActionType)
    }
    val currentActionType = (uiState as? UiState.Success)?.data?.actionType ?: initialActionType

    ModalBottomSheet(
        onDismissRequest = onDismiss,
        containerColor = MaterialTheme.colorScheme.surface,
        modifier = modifier,
    ) {
        ActionReviewSheetContent(
            uiState = uiState,
            onDismiss = onDismiss,
            canResolveIntent = canResolveIntent,
            saveState = saveState,
            canSave = obligationId != null,
            onSaveDraft = { editedText ->
                viewModel.saveDraft(
                    documentId = documentId,
                    obligationId = obligationId,
                    actionType = currentActionType,
                    editedText = editedText,
                )
            },
        )
    }
}

@Composable
fun ActionReviewSheetContent(
    uiState: UiState<ActionDraftUiModel>,
    onDismiss: () -> Unit,
    canResolveIntent: (Intent) -> Boolean,
    modifier: Modifier = Modifier,
    saveState: SaveUiState = SaveUiState.Idle,
    canSave: Boolean = true,
    onSaveDraft: (String) -> Unit = {},
) {
    val context = LocalContext.current
    var editedText by remember { mutableStateOf("") }
    var fallbackMessage by remember { mutableStateOf<String?>(null) }
    var copied by remember { mutableStateOf(false) }
    val success = (uiState as? UiState.Success)?.data

    LaunchedEffect(success?.draftText) {
        success?.draftText?.let { editedText = it }
    }

    Column(
        verticalArrangement = Arrangement.spacedBy(12.dp),
        modifier = modifier
            .fillMaxWidth()
            .padding(horizontal = 24.dp)
            .padding(bottom = 32.dp),
    ) {
        Text(
            text = "Review before you use it",
            style = MaterialTheme.typography.titleLarge.copy(fontWeight = FontWeight.Bold),
        )
        Text(
            text = "Edit anything before it leaves Ozerly.",
            style = MaterialTheme.typography.bodyMedium,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )

        when (uiState) {
            is UiState.Loading -> {
                Spacer(modifier = Modifier.height(8.dp))
                CircularProgressIndicator(color = MaterialTheme.colorScheme.primary)
            }

            is UiState.Error -> {
                Text(
                    text = uiState.message,
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.error,
                )
            }

            is UiState.Empty -> {
                Text(
                    text = "Choose an action to draft from this document.",
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }

            is UiState.Success -> {
                val data = uiState.data
                OutlinedTextField(
                    value = editedText,
                    onValueChange = {
                        editedText = it
                        copied = false
                    },
                    modifier = Modifier
                        .fillMaxWidth()
                        .heightIn(min = 160.dp),
                    textStyle = MaterialTheme.typography.bodyMedium,
                    label = { Text(text = "Draft") },
                )
                if (data.citations.isNotEmpty()) {
                    Text(
                        text = data.citations.joinToString(separator = "  ") {
                            "${it.documentName}, p. ${it.pageNumber}"
                        },
                        style = MaterialTheme.typography.labelMedium,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
                fallbackMessage?.let {
                    Text(
                        text = it,
                        style = MaterialTheme.typography.bodyMedium,
                        color = MaterialTheme.colorScheme.tertiary,
                    )
                }
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Button(
                        onClick = {
                            val intent = data.toIntent(editedText)
                            if (canResolveIntent(intent)) {
                                context.startActivity(intent)
                            } else {
                                fallbackMessage = if (data.actionType == ActionViewModel.ACTION_TYPE_CALENDAR) {
                                    "Calendar access is off. Copy the reminder details or add it manually."
                                } else {
                                    "That app was not available. You can copy the same content instead."
                                }
                            }
                        },
                    ) {
                        Text(text = data.primaryActionLabel())
                    }
                    OutlinedButton(
                        onClick = {
                            IntentBuilders.copyToClipboard(context, editedText)
                            copied = true
                        },
                    ) {
                        Text(text = if (copied) "Copied" else "Copy text")
                    }
                }

                val saving = saveState is SaveUiState.Saving
                val saved = saveState is SaveUiState.Saved
                OutlinedButton(
                    onClick = { onSaveDraft(editedText) },
                    enabled = canSave && !saving && !saved && editedText.isNotBlank(),
                ) {
                    Text(
                        text = when {
                            saving -> "Saving…"
                            saved -> "Saved"
                            else -> "Save draft"
                        }
                    )
                }
                if (saveState is SaveUiState.Error) {
                    Text(
                        text = saveState.message,
                        style = MaterialTheme.typography.bodyMedium,
                        color = MaterialTheme.colorScheme.error,
                    )
                }
            }
        }
        TextButton(onClick = onDismiss) {
            Text(text = "Close")
        }
    }
}

@Composable
private fun defaultIntentResolver(): (Intent) -> Boolean {
    val context = LocalContext.current
    return remember(context) {
        { intent -> intent.resolveActivity(context.packageManager) != null }
    }
}

private fun ActionDraftUiModel.primaryActionLabel(): String =
    when (actionType) {
        ActionViewModel.ACTION_TYPE_CALENDAR -> "Add reminder"
        ActionViewModel.ACTION_TYPE_EMAIL -> "Open email"
        else -> "Share summary"
    }

private fun ActionDraftUiModel.toIntent(editedText: String): Intent =
    when (actionType) {
        ActionViewModel.ACTION_TYPE_CALENDAR -> {
            val event = calendarEvent
            IntentBuilders.calendar(
                title = event?.title ?: "Ozerly reminder",
                beginTimeMs = event?.beginTimeMs ?: System.currentTimeMillis(),
                description = editedText,
            )
        }

        ActionViewModel.ACTION_TYPE_EMAIL -> IntentBuilders.email(
            subject = sourceDocumentName?.let { "About $it" } ?: "Ozerly action draft",
            body = editedText,
        )

        else -> IntentBuilders.share(editedText, "Share Ozerly summary")
    }
