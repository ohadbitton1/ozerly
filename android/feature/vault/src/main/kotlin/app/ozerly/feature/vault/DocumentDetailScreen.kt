package app.ozerly.feature.vault

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.ArrowBack
import androidx.compose.material.icons.rounded.MoreVert
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Tab
import androidx.compose.material3.TabRow
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import android.content.Intent
import android.widget.Toast
import androidx.compose.ui.platform.LocalContext
import androidx.core.content.FileProvider
import androidx.hilt.navigation.compose.hiltViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import app.ozerly.core.util.UiState
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.io.File

/**
 * Document detail screen — Card/Original tabbed view.
 *
 * D-10: Default tab is "Card" (extracted fields). "Original" tab shows source document.
 * D-11: Low-confidence fields display muted text + "Check source" inline label.
 *        No warning icons, no red/amber color.
 * D-12: Overflow menu with exactly "Replace", "Delete", "Export".
 * VAULT-02: Structured field display with field families.
 * VAULT-05: Original source document accessible via tab.
 *
 * Field families displayed in Card tab:
 * dates, amounts, parties, obligations, coverage limits, policy numbers,
 * renewal windows, serial numbers.
 *
 * Threat mitigations:
 * - T-02-30: originalUri shown only via OriginalPreview composable (never raw GCS path).
 * - T-02-31: Replace preserves document identity until replacement completes.
 * - T-02-32: Delete calls ViewModel which calls backend endpoint (UID scoped there).
 * - T-02-33: Export calls ViewModel which calls backend and returns user-scoped ZIP.
 */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun DocumentDetailScreen(
    documentId: String,
    pageNumber: Int = 0,
    onNavigateBack: () -> Unit,
    onReplaceDocument: (documentId: String) -> Unit,
    onAskAboutDocument: (documentId: String, displayName: String) -> Unit = { _, _ -> },
    viewModel: DocumentDetailViewModel = hiltViewModel()
) {
    val context = LocalContext.current
    val uiState by viewModel.uiState.collectAsStateWithLifecycle()
    val exportState by viewModel.exportState.collectAsStateWithLifecycle()
    val deleteState by viewModel.deleteState.collectAsStateWithLifecycle()

    // Load document on first composition
    LaunchedEffect(documentId) {
        viewModel.loadDocument(documentId)
    }

    // Navigate back when deletion completes
    LaunchedEffect(deleteState) {
        if (deleteState is DeleteState.Deleted) {
            onNavigateBack()
        }
    }

    // Tab state — default selected tab is Card (index 0), D-10
    var selectedTabIndex by remember { mutableIntStateOf(0) }
    val tabs = listOf("Card", "Original")

    // D-04: When opened from a citation chip (pageNumber > 0), jump to the Original tab
    // so the user sees the cited source page immediately. D-05 defers bounding-box overlay;
    // scroll-to-page means switching to the Original tab at the correct page indicator.
    LaunchedEffect(pageNumber) {
        if (pageNumber > 0) {
            selectedTabIndex = 1
        }
    }

    // Overflow menu state
    var showOverflowMenu by remember { mutableStateOf(false) }

    // Delete confirmation dialog state
    var showDeleteDialog by remember { mutableStateOf(false) }

    Scaffold(
        topBar = {
            TopAppBar(
                title = {
                    val titleText = when (val state = uiState) {
                        is UiState.Success -> state.data.displayName
                        else -> ""
                    }
                    Text(
                        text = titleText,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                        style = MaterialTheme.typography.titleMedium.copy(
                            fontWeight = FontWeight.Bold
                        )
                    )
                },
                navigationIcon = {
                    IconButton(
                        onClick = onNavigateBack,
                        modifier = Modifier.semantics {
                            contentDescription = "Navigate back"
                        }
                    ) {
                        Icon(
                            imageVector = Icons.AutoMirrored.Rounded.ArrowBack,
                            contentDescription = "Back"
                        )
                    }
                },
                actions = {
                    // 3-dot overflow menu (D-12) — Replace, Delete, Export
                    IconButton(
                        onClick = { showOverflowMenu = true },
                        modifier = Modifier.semantics {
                            contentDescription = "More options"
                        }
                    ) {
                        Icon(
                            imageVector = Icons.Rounded.MoreVert,
                            contentDescription = "More options"
                        )
                    }
                    DropdownMenu(
                        expanded = showOverflowMenu,
                        onDismissRequest = { showOverflowMenu = false }
                    ) {
                        // Replace — opens capture picker (D-12)
                        DropdownMenuItem(
                            text = {
                                Text(
                                    text = "Replace",
                                    style = MaterialTheme.typography.bodyLarge
                                )
                            },
                            onClick = {
                                showOverflowMenu = false
                                onReplaceDocument(documentId)
                            }
                        )
                        // Delete — shows confirmation dialog (D-12)
                        DropdownMenuItem(
                            text = {
                                Text(
                                    text = "Delete",
                                    style = MaterialTheme.typography.bodyLarge,
                                    color = MaterialTheme.colorScheme.error
                                )
                            },
                            onClick = {
                                showOverflowMenu = false
                                showDeleteDialog = true
                            }
                        )
                        // Export — calls export endpoint (D-12, D-13)
                        DropdownMenuItem(
                            text = {
                                Text(
                                    text = "Export",
                                    style = MaterialTheme.typography.bodyLarge
                                )
                            },
                            onClick = {
                                showOverflowMenu = false
                                viewModel.exportDocument(documentId)
                            }
                        )
                    }
                },
                colors = TopAppBarDefaults.topAppBarColors(
                    containerColor = MaterialTheme.colorScheme.background
                )
            )
        },
        containerColor = MaterialTheme.colorScheme.background
    ) { paddingValues ->

        Column(
            modifier = Modifier
                .fillMaxSize()
                .padding(paddingValues)
        ) {
            // M3 TabRow — "Card" and "Original" tabs (D-10)
            // Active tab indicator uses primary color (#006876)
            TabRow(
                selectedTabIndex = selectedTabIndex,
                containerColor = MaterialTheme.colorScheme.background,
                contentColor = MaterialTheme.colorScheme.primary
            ) {
                tabs.forEachIndexed { index, title ->
                    Tab(
                        selected = selectedTabIndex == index,
                        onClick = { selectedTabIndex = index },
                        text = {
                            Text(
                                text = title,
                                style = MaterialTheme.typography.labelMedium.copy(
                                    fontWeight = FontWeight.Bold,
                                    fontSize = 14.sp
                                )
                            )
                        }
                    )
                }
            }

            // D-03: "Ask about this document" CTA — below tab row, above content
            // Outlined button: primary border, primary text, 48dp height, pill shape
            val displayNameForAsk = when (val state = uiState) {
                is UiState.Success -> state.data.displayName
                else -> documentId
            }
            OutlinedButton(
                onClick = { onAskAboutDocument(documentId, displayNameForAsk) },
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(horizontal = 20.dp, vertical = 8.dp)
                    .height(48.dp),
                shape = RoundedCornerShape(percent = 50),
                border = BorderStroke(1.dp, MaterialTheme.colorScheme.primary),
            ) {
                Text(
                    text = "Ask about this document",
                    color = MaterialTheme.colorScheme.primary,
                    style = MaterialTheme.typography.labelLarge,
                )
            }

            // Export progress indicator — non-blocking, shown while preparing (D-13)
            if (exportState is ExportState.Preparing) {
                LinearProgressIndicator(
                    modifier = Modifier.fillMaxWidth(),
                    color = MaterialTheme.colorScheme.primary
                )
            }

            // Tab content
            when (selectedTabIndex) {
                0 -> CardTabContent(uiState = uiState, onRetry = { viewModel.onRetry() })
                1 -> OriginalTabContent(
                    uiState = uiState,
                    currentPage = pageNumber.coerceAtLeast(1),
                )
            }
        }
    }

    // Delete confirmation dialog (D-12, 02-UI-SPEC.md destructive confirmation)
    // Exact copy: "Delete this document? This removes the file and extracted info from your vault."
    // Buttons: "Keep document" (cancel) and "Delete document" (confirm, uses error color)
    if (showDeleteDialog) {
        AlertDialog(
            onDismissRequest = { showDeleteDialog = false },
            title = {
                Text(
                    text = "Delete this document?",
                    style = MaterialTheme.typography.titleMedium.copy(fontWeight = FontWeight.Bold)
                )
            },
            text = {
                Text(
                    text = "This removes the file and extracted info from your vault.",
                    style = MaterialTheme.typography.bodyMedium
                )
            },
            dismissButton = {
                TextButton(onClick = { showDeleteDialog = false }) {
                    Text(
                        text = "Keep document",
                        color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                }
            },
            confirmButton = {
                TextButton(
                    onClick = {
                        showDeleteDialog = false
                        viewModel.deleteDocument(documentId)
                    }
                ) {
                    Text(
                        text = "Delete document",
                        color = MaterialTheme.colorScheme.error
                    )
                }
            }
        )
    }

    // Launch share sheet when ZIP bytes are ready (D-13)
    if (exportState is ExportState.Ready) {
        LaunchedEffect(exportState) {
            val zipBytes = (exportState as ExportState.Ready).zipBytes
            val zipFile = withContext(Dispatchers.IO) {
                val dir = File(context.cacheDir, "exports").also { it.mkdirs() }
                File(dir, "document_export.zip").also { it.writeBytes(zipBytes) }
            }
            val uri = FileProvider.getUriForFile(
                context,
                "${context.packageName}.fileprovider",
                zipFile
            )
            val shareIntent = Intent(Intent.ACTION_SEND).apply {
                type = "application/zip"
                putExtra(Intent.EXTRA_STREAM, uri)
                addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
            }
            context.startActivity(Intent.createChooser(shareIntent, "Share export"))
            viewModel.onExportConsumed()
        }
    }

    // Show toast when export fails
    if (exportState is ExportState.Error) {
        val message = (exportState as ExportState.Error).message
        LaunchedEffect(exportState) {
            Toast.makeText(context, message, Toast.LENGTH_LONG).show()
            viewModel.onExportConsumed()
        }
    }
}

// ---------------------------------------------------------------------------
// Card tab content
// ---------------------------------------------------------------------------

/**
 * Card tab content — extracted fields grouped by family (D-10, VAULT-02).
 *
 * Field families: dates, amounts, parties, obligations, coverage limits,
 * policy numbers, renewal windows, serial numbers.
 *
 * Low-confidence fields display muted text + inline "Check source" label (D-11, PROC-04).
 * No warning icons, no red/amber treatment.
 */
@Composable
private fun CardTabContent(
    uiState: UiState<DocumentDetailUiModel>,
    onRetry: () -> Unit,
    modifier: Modifier = Modifier
) {
    when (uiState) {
        is UiState.Loading -> {
            Box(
                modifier = modifier.fillMaxSize(),
                contentAlignment = Alignment.Center
            ) {
                CircularProgressIndicator(color = MaterialTheme.colorScheme.primary)
            }
        }

        is UiState.Success -> {
            val doc = uiState.data
            if (!doc.hasExtractedFields) {
                Box(
                    modifier = modifier.fillMaxSize(),
                    contentAlignment = Alignment.Center
                ) {
                    Text(
                        text = when {
                            doc.processingStatus.uppercase() == "READY" && doc.canAskFromText ->
                                "No structured fields found for this document type, but you can still ask questions about it."
                            doc.processingStatus.uppercase() == "READY" ->
                                "No structured fields found for this document type."
                            doc.processingStatus.uppercase() == "FAILED" ->
                                "Couldn't read clearly. Use the overflow menu to replace with a clearer photo."
                            else -> "Still processing — extracted fields will appear here when ready."
                        },
                        style = MaterialTheme.typography.bodyMedium,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        textAlign = TextAlign.Center,
                        modifier = Modifier.padding(horizontal = 32.dp)
                    )
                }
            } else {
                ExtractedFieldList(
                    fieldsByFamily = doc.fieldsByFamily,
                    modifier = modifier.fillMaxSize()
                )
            }
        }

        is UiState.Empty -> {
            Box(
                modifier = modifier.fillMaxSize(),
                contentAlignment = Alignment.Center
            ) {
                Text(
                    text = "No extracted information found for this document.",
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    textAlign = TextAlign.Center,
                    modifier = Modifier.padding(horizontal = 32.dp)
                )
            }
        }

        is UiState.Error -> {
            Box(
                modifier = modifier.fillMaxSize(),
                contentAlignment = Alignment.Center
            ) {
                Column(
                    horizontalAlignment = Alignment.CenterHorizontally,
                    verticalArrangement = Arrangement.spacedBy(16.dp),
                    modifier = Modifier.padding(horizontal = 32.dp)
                ) {
                    Text(
                        text = uiState.message,
                        style = MaterialTheme.typography.bodyMedium,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        textAlign = TextAlign.Center
                    )
                    if (uiState.recoverable) {
                        TextButton(onClick = onRetry) {
                            Text(text = "Try again")
                        }
                    }
                }
            }
        }
    }
}

/**
 * Grouped field list for the Card tab.
 *
 * Groups fields by [FieldFamily] and displays each family section.
 * Section headers use the family's [FieldFamily.displayLabel].
 */
@Composable
private fun ExtractedFieldList(
    fieldsByFamily: Map<FieldFamily, List<ExtractedField>>,
    modifier: Modifier = Modifier
) {
    // Family display order — matches 02-UI-SPEC.md and plan requirements
    val familyOrder = listOf(
        FieldFamily.IDENTIFIERS,
        FieldFamily.PROVIDER,
        FieldFamily.PARTIES,
        FieldFamily.PROPERTY,
        FieldFamily.PRODUCT,
        FieldFamily.WARRANTY,
        FieldFamily.DATES,
        FieldFamily.AMOUNTS,
        FieldFamily.OBLIGATIONS,
        FieldFamily.COVERAGE_LIMITS,
        FieldFamily.POLICY_NUMBERS,
        FieldFamily.RENEWAL_WINDOWS,
        FieldFamily.SERIAL_NUMBERS,
        FieldFamily.OTHER
    )

    LazyColumn(
        modifier = modifier,
        contentPadding = PaddingValues(horizontal = 20.dp, vertical = 16.dp),
        verticalArrangement = Arrangement.spacedBy(4.dp)
    ) {
        familyOrder.forEach { family ->
            val fields = fieldsByFamily[family] ?: emptyList()
            if (fields.isNotEmpty()) {
                val visibleFields = dedupeFieldsForDisplay(fields)
                item {
                    FieldFamilySectionHeader(family = family)
                }
                items(visibleFields) { field ->
                    ExtractedFieldRow(
                        field = field,
                        showLabel = family !in listOf(FieldFamily.PARTIES, FieldFamily.PROVIDER)
                    )
                }
                item {
                    Spacer(modifier = Modifier.height(12.dp))
                }
            }
        }
    }
}

/**
 * Section header for a field family group.
 *
 * Labels match the required field families:
 * dates, amounts, parties, obligations, coverage limits,
 * policy numbers, renewal windows, serial numbers.
 */
@Composable
private fun FieldFamilySectionHeader(
    family: FieldFamily,
    modifier: Modifier = Modifier
) {
    Text(
        text = family.displayLabel,
        style = MaterialTheme.typography.labelMedium.copy(
            fontWeight = FontWeight.Bold,
            fontSize = 12.sp
        ),
        color = MaterialTheme.colorScheme.onSurfaceVariant,
        modifier = modifier
            .fillMaxWidth()
            .padding(top = 8.dp, bottom = 4.dp)
    )
}

/**
 * Single extracted field row.
 *
 * High-confidence fields render normally.
 * Low-confidence fields ([ExtractedField.isLowConfidence] = true) render muted text with
 * inline "Check source" label — no warning icon, no red/amber (D-11, PROC-04).
 */
@Composable
private fun ExtractedFieldRow(
    field: ExtractedField,
    showLabel: Boolean = true,
    modifier: Modifier = Modifier
) {
    Column(
        modifier = modifier
            .fillMaxWidth()
            .padding(vertical = 4.dp),
        verticalArrangement = Arrangement.spacedBy(2.dp)
    ) {
        if (showLabel) {
            Text(
                text = field.displayName,
                style = MaterialTheme.typography.labelSmall.copy(fontSize = 12.sp),
                color = if (field.isLowConfidence) {
                    MaterialTheme.colorScheme.onSurfaceVariant.copy(alpha = 0.6f)
                } else {
                    MaterialTheme.colorScheme.onSurfaceVariant
                }
            )
        }

        // Field value + low-confidence "Check source" label (D-11)
        Row(
            horizontalArrangement = Arrangement.spacedBy(8.dp),
            verticalAlignment = Alignment.CenterVertically
        ) {
            Text(
                text = field.fieldValue,
                style = MaterialTheme.typography.bodyMedium.copy(fontSize = 16.sp),
                color = if (field.isLowConfidence) {
                    // Muted text for low-confidence — D-11: calm, not alarming
                    MaterialTheme.colorScheme.onSurface.copy(alpha = 0.5f)
                } else {
                    MaterialTheme.colorScheme.onSurface
                },
                modifier = Modifier.weight(1f, fill = false)
            )

            // "Check source" inline label — only for low-confidence fields (D-11, PROC-04)
            // Uses tertiary/peach color from 02-UI-SPEC.md uncertainty palette
            // No warning icon, no red/amber — calm invitation to verify
            if (field.isLowConfidence) {
                Text(
                    text = "Check source",
                    style = MaterialTheme.typography.labelSmall.copy(
                        fontWeight = FontWeight.Bold,
                        fontSize = 11.sp
                    ),
                    color = Color(0xFFF19640) // tertiary-container per 02-UI-SPEC.md
                )
            }
        }
    }
}

// ---------------------------------------------------------------------------
// Original tab content
// ---------------------------------------------------------------------------

/**
 * Original tab content — source document preview (VAULT-05, D-10).
 *
 * Delegates to [OriginalPreview] composable for display.
 * Card tab remains reachable via the TabRow above this composable.
 */
@Composable
private fun OriginalTabContent(
    uiState: UiState<DocumentDetailUiModel>,
    currentPage: Int = 1,
    modifier: Modifier = Modifier
) {
    when (uiState) {
        is UiState.Loading -> {
            Box(
                modifier = modifier.fillMaxSize(),
                contentAlignment = Alignment.Center
            ) {
                CircularProgressIndicator(color = MaterialTheme.colorScheme.primary)
            }
        }

        is UiState.Success -> {
            OriginalPreview(
                fileName = uiState.data.originalFileName.ifBlank { uiState.data.displayName },
                originalUri = uiState.data.originalFileUri,
                isProcessing = isProcessingStatus(uiState.data.processingStatus),
                contentType = uiState.data.contentType,
                fileExtension = uiState.data.fileExtension,
                pageCount = uiState.data.pageCount,
                currentPage = currentPage,
                pageText = uiState.data.pageTexts[currentPage],
                modifier = modifier
            )
        }

        is UiState.Empty, is UiState.Error -> {
            Box(
                modifier = modifier.fillMaxSize(),
                contentAlignment = Alignment.Center
            ) {
                Text(
                    text = "Original document is not available.",
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    textAlign = TextAlign.Center,
                    modifier = Modifier.padding(horizontal = 32.dp)
                )
            }
        }
    }
}

private fun dedupeFieldsForDisplay(fields: List<ExtractedField>): List<ExtractedField> {
    val seen = linkedSetOf<String>()
    return fields.filter { field ->
        seen.add("${field.fieldName.lowercase()}:${field.fieldValue.trim().lowercase()}")
    }
}
