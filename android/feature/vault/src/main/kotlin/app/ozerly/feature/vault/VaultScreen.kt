package app.ozerly.feature.vault

import android.Manifest
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.horizontalScroll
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
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Add
import androidx.compose.material.icons.rounded.CameraAlt
import androidx.compose.material.icons.rounded.FolderOpen
import androidx.compose.material.icons.rounded.Search
import androidx.compose.material3.AssistChip
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.CenterAlignedTopAppBar
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FilterChipDefaults
import androidx.compose.material3.FloatingActionButton
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Surface
import androidx.compose.material3.SuggestionChip
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.core.content.ContextCompat
import androidx.core.content.FileProvider
import androidx.hilt.navigation.compose.hiltViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import app.ozerly.core.util.UiState
import app.ozerly.feature.proactive.ProactiveDashboardSection
import app.ozerly.feature.proactive.ProactiveViewModel
import java.io.File

/**
 * Vault home screen composable.
 *
 * Displays a flat recency-sorted list of all documents (VAULT-01, D-01).
 * Empty state uses exact approved copy (D-03, 02-UI-SPEC.md).
 * Always shows FAB (D-04) and category filter chips (02-UI-SPEC.md chip order).
 *
 * The FAB and empty-state chips both open the capture bottom sheet (CaptureBottomSheet)
 * inline. The sheet title is "Add a document" with exactly two options: "Take Photo"
 * and "Choose File" (D-05).
 *
 * Threat mitigations:
 * - T-02-38: Renders only VaultViewModel state sourced from authenticated cache/network paths.
 *   No client-side user_id selectors in this composable.
 * - T-02-39: Vault is the NavHost startDestination; documents are immediately visible.
 */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun VaultScreen(
    onTakePhoto: (hintCategory: String?) -> Unit = {},
    onPhotoCaptured: (photoUri: Uri, hintCategory: String?) -> Unit = { _, _ -> },
    onChooseFile: (hintCategory: String?) -> Unit = {},
    onAddDocument: () -> Unit = {},
    onDocumentClick: (String) -> Unit = {},
    openCaptureSheet: Boolean = false,
    refreshNonce: Long = 0L,
    onCaptureSheetOpened: () -> Unit = {},
    viewModel: VaultViewModel = hiltViewModel(),
    // Hoisted here so VaultScreen can drive the proactive dashboard refresh on
    // upload-settle. hiltViewModel() resolves to the SAME Vault NavBackStackEntry
    // store, so this is the exact instance ProactiveDashboardSection uses — no
    // second ViewModel and no duplicate fetch.
    proactiveViewModel: ProactiveViewModel = hiltViewModel(),
) {
    val context = LocalContext.current
    val uiState by viewModel.uiState.collectAsStateWithLifecycle()
    val searchQuery by viewModel.searchQuery.collectAsStateWithLifecycle()
    val selectedCategory by viewModel.selectedCategory.collectAsStateWithLifecycle()

    // Bottom sheet state — opened by FAB, empty-state chips, or Replace from detail screen
    var showCaptureSheet by remember { mutableStateOf(false) }

    // Open capture sheet when returning from Replace action in document detail
    LaunchedEffect(openCaptureSheet) {
        if (openCaptureSheet) {
            showCaptureSheet = true
            onCaptureSheetOpened()
        }
    }

    LaunchedEffect(refreshNonce) {
        if (refreshNonce != 0L) {
            viewModel.refreshUntilSettled()
            // Phase 4: an upload just occurred. Bounded-poll the proactive
            // dashboard so a newly derived obligation surfaces live in this
            // still-open Vault — no manual refresh, no nav reset.
            proactiveViewModel.refreshAfterUpload()
        }
    }

    LaunchedEffect(uiState) {
        val documents = (uiState as? UiState.Success)?.data?.documents.orEmpty()
        if (documents.any { it.isProcessing || it.needsBackendReconciliation }) {
            viewModel.refreshUntilSettled()
        }
    }
    var captureHintCategory by remember { mutableStateOf<String?>(null) }
    var pendingPhotoUri by remember { mutableStateOf<Uri?>(null) }
    val sheetState = rememberModalBottomSheetState()

    val takePictureLauncher = rememberLauncherForActivityResult(
        contract = ActivityResultContracts.TakePicture()
    ) { success ->
        val photoUri = pendingPhotoUri
        pendingPhotoUri = null
        if (success && photoUri != null) {
            onPhotoCaptured(photoUri, captureHintCategory)
        }
    }

    val chooseFileLauncher = rememberLauncherForActivityResult(
        contract = ActivityResultContracts.OpenDocument()
    ) { uri ->
        uri ?: return@rememberLauncherForActivityResult
        try {
            context.contentResolver.takePersistableUriPermission(
                uri,
                Intent.FLAG_GRANT_READ_URI_PERMISSION
            )
        } catch (_: SecurityException) {
            // Some providers grant temporary read access only. The upload flow reads immediately.
        }
        onPhotoCaptured(uri, captureHintCategory)
    }

    fun launchCamera() {
        val photoUri = runCatching { createCaptureUri(context) }.getOrNull() ?: return
        pendingPhotoUri = photoUri
        takePictureLauncher.launch(photoUri)
    }

    val cameraPermissionLauncher = rememberLauncherForActivityResult(
        contract = ActivityResultContracts.RequestPermission()
    ) { granted ->
        if (granted) {
            launchCamera()
        }
    }

    fun requestPermissionThenLaunchCamera() {
        when (ContextCompat.checkSelfPermission(context, Manifest.permission.CAMERA)) {
            PackageManager.PERMISSION_GRANTED -> launchCamera()
            else -> cameraPermissionLauncher.launch(Manifest.permission.CAMERA)
        }
    }

    val openCaptureSheet: (String?) -> Unit = { hint ->
        captureHintCategory = hint
        showCaptureSheet = true
        onAddDocument()
    }

    Scaffold(
        topBar = {
            CenterAlignedTopAppBar(
                title = {
                    Text(
                        text = "Vault",
                        style = MaterialTheme.typography.titleLarge.copy(
                            fontWeight = FontWeight.Bold,
                            fontSize = 20.sp
                        )
                    )
                },
                colors = TopAppBarDefaults.centerAlignedTopAppBarColors(
                    containerColor = MaterialTheme.colorScheme.background
                )
            )
        },
        floatingActionButton = {
            FloatingActionButton(
                onClick = { openCaptureSheet(null) },
                containerColor = MaterialTheme.colorScheme.primary,
                contentColor = MaterialTheme.colorScheme.onPrimary,
                modifier = Modifier.semantics {
                    contentDescription = "Add document"
                }
            ) {
                Icon(
                    imageVector = Icons.Rounded.Add,
                    contentDescription = "Add document"
                )
            }
        },
        containerColor = MaterialTheme.colorScheme.background
    ) { paddingValues ->
        // Single scrollable list: What Matters Now hero, search, filters, and the
        // document list all scroll together as one unit (D-01 / D-03 — embedded, no
        // new tab). A non-scrolling Column previously pushed search/filters/list below
        // the fold once the proactive hero grew tall.
        LazyColumn(
            modifier = Modifier
                .fillMaxSize()
                .padding(paddingValues)
        ) {
            // Phase 4: What Matters Now hero (D-01 / D-03 — embedded, no new tab)
            item {
                ProactiveDashboardSection(
                    modifier = Modifier.fillMaxWidth(),
                    viewModel = proactiveViewModel,
                    onSourceTap = { documentId, _ -> onDocumentClick(documentId) },
                    onActionTap = {
                        // ActionReviewSheet is opened inside ProactiveDashboardSection.
                    },
                )
            }

            // Search field — below the hero, above category chips (02-UI-SPEC.md)
            item {
                OutlinedTextField(
                    value = searchQuery,
                    onValueChange = { viewModel.onSearchQueryChanged(it) },
                    placeholder = {
                        Text(
                            text = "Search your vault",
                            style = MaterialTheme.typography.bodyMedium
                        )
                    },
                    leadingIcon = {
                        Icon(
                            imageVector = Icons.Rounded.Search,
                            contentDescription = "Search"
                        )
                    },
                    singleLine = true,
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(horizontal = 20.dp, vertical = 8.dp),
                    shape = MaterialTheme.shapes.extraLarge
                )
            }

            // Category filter chips — horizontally scrollable, exact order from 02-UI-SPEC.md
            item {
                LazyRow(
                    contentPadding = PaddingValues(horizontal = 20.dp),
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(vertical = 4.dp)
                ) {
                    items(VAULT_CATEGORY_FILTER_ORDER) { category ->
                        FilterChip(
                            selected = selectedCategory == category,
                            onClick = { viewModel.onCategorySelected(category) },
                            label = {
                                Text(
                                    text = category,
                                    style = MaterialTheme.typography.labelMedium.copy(
                                        fontWeight = FontWeight.Bold,
                                        fontSize = 14.sp
                                    )
                                )
                            },
                            colors = FilterChipDefaults.filterChipColors(
                                selectedContainerColor = Color(0xFFCDF14C),
                                selectedLabelColor = Color(0xFF171E00)
                            )
                        )
                    }
                }
            }

            item { Spacer(modifier = Modifier.height(8.dp)) }

            // Main content area — driven by UiState. fillParentMaxSize keeps the
            // centered states filling the viewport without the infinite-height crash
            // that Modifier.fillMaxSize() would cause inside a LazyColumn item.
            when (val state = uiState) {
                is UiState.Loading -> item {
                    Box(
                        modifier = Modifier.fillParentMaxSize(),
                        contentAlignment = Alignment.Center
                    ) {
                        CircularProgressIndicator(color = MaterialTheme.colorScheme.primary)
                    }
                }

                is UiState.Empty -> item {
                    VaultEmptyState(
                        onChipClick = { hint -> openCaptureSheet(hint) },
                        modifier = Modifier.fillParentMaxSize()
                    )
                }

                is UiState.Success -> items(
                    items = state.data.documents,
                    key = { it.documentId }
                ) { document ->
                    VaultDocumentCard(
                        document = document,
                        onClick = { onDocumentClick(document.documentId) },
                        modifier = Modifier.padding(horizontal = 20.dp, vertical = 6.dp)
                    )
                }

                is UiState.Error -> item {
                    VaultErrorState(
                        message = state.message,
                        recoverable = state.recoverable,
                        onRetry = { viewModel.onRetry() },
                        modifier = Modifier.fillParentMaxSize()
                    )
                }
            }
        }
    }

    // Capture bottom sheet — shown when FAB or empty-state chip is tapped (D-04, D-05)
    if (showCaptureSheet) {
        ModalBottomSheet(
            onDismissRequest = { showCaptureSheet = false },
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

                // Option 1: Take Photo (ING-01) — 48dp min touch target
                Surface(
                    onClick = {
                        showCaptureSheet = false
                        onTakePhoto(captureHintCategory)
                        requestPermissionThenLaunchCamera()
                    },
                    modifier = Modifier
                        .fillMaxWidth()
                        .height(56.dp)
                        .semantics { contentDescription = "Take Photo" },
                    color = MaterialTheme.colorScheme.surfaceContainerLow,
                    shape = MaterialTheme.shapes.medium
                ) {
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(horizontal = 8.dp),
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Icon(
                            imageVector = Icons.Rounded.CameraAlt,
                            contentDescription = null,
                            modifier = Modifier.size(24.dp),
                            tint = MaterialTheme.colorScheme.primary
                        )
                        Spacer(modifier = Modifier.padding(horizontal = 8.dp))
                        Text(
                            text = "Take Photo",
                            style = MaterialTheme.typography.bodyLarge.copy(
                                fontWeight = FontWeight.Bold
                            ),
                            color = MaterialTheme.colorScheme.onSurface
                        )
                    }
                }

                Spacer(modifier = Modifier.height(8.dp))

                // Option 2: Choose File (ING-02) — 48dp min touch target
                Surface(
                    onClick = {
                        showCaptureSheet = false
                        onChooseFile(captureHintCategory)
                        chooseFileLauncher.launch(arrayOf("image/*", "application/pdf"))
                    },
                    modifier = Modifier
                        .fillMaxWidth()
                        .height(56.dp)
                        .semantics { contentDescription = "Choose File" },
                    color = MaterialTheme.colorScheme.surfaceContainerLow,
                    shape = MaterialTheme.shapes.medium
                ) {
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(horizontal = 8.dp),
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Icon(
                            imageVector = Icons.Rounded.FolderOpen,
                            contentDescription = null,
                            modifier = Modifier.size(24.dp),
                            tint = MaterialTheme.colorScheme.primary
                        )
                        Spacer(modifier = Modifier.padding(horizontal = 8.dp))
                        Text(
                            text = "Choose File",
                            style = MaterialTheme.typography.bodyLarge.copy(
                                fontWeight = FontWeight.Bold
                            ),
                            color = MaterialTheme.colorScheme.onSurface
                        )
                    }
                }
            }
        }
    }
}

private fun createCaptureUri(context: Context): Uri {
    val capturesDir = File(context.filesDir, "captured_documents")
    if (capturesDir.exists() && !capturesDir.isDirectory) {
        capturesDir.delete()
    }
    if (!capturesDir.exists() && !capturesDir.mkdirs()) {
        error("Could not create capture directory: ${capturesDir.absolutePath}")
    }

    val imageFile = File.createTempFile(
        "capture_",
        ".jpg",
        capturesDir
    )
    return FileProvider.getUriForFile(
        context,
        "${context.packageName}.fileprovider",
        imageFile
    )
}

/**
 * Empty vault state — centered, no card, exact approved copy (02-UI-SPEC.md D-03).
 *
 * Heading: "Add your first document."
 * Body: "Everything stays private - just yours. Start with a lease, insurance policy, warranty, or receipt."
 * Chips: "Lease", "Insurance", "Warranty", "Receipt"
 *
 * Each chip calls [onChipClick] with its category label as a hint (D-03: hint only, not forced).
 */
@Composable
private fun VaultEmptyState(
    onChipClick: (String?) -> Unit,
    modifier: Modifier = Modifier
) {
    Box(
        modifier = modifier,
        contentAlignment = Alignment.Center
    ) {
        Column(
            horizontalAlignment = Alignment.CenterHorizontally,
            verticalArrangement = Arrangement.spacedBy(16.dp),
            modifier = Modifier.padding(horizontal = 32.dp)
        ) {
            Text(
                text = "Add your first document.",
                style = MaterialTheme.typography.headlineMedium.copy(
                    fontWeight = FontWeight.Bold,
                    fontSize = 28.sp
                ),
                textAlign = TextAlign.Center,
                color = MaterialTheme.colorScheme.onSurface
            )

            Spacer(modifier = Modifier.height(8.dp))

            Text(
                text = "Everything stays private - just yours. Start with a lease, insurance policy, warranty, or receipt.",
                style = MaterialTheme.typography.bodyMedium.copy(fontSize = 16.sp),
                textAlign = TextAlign.Center,
                color = MaterialTheme.colorScheme.onSurfaceVariant
            )

            Spacer(modifier = Modifier.height(24.dp))

            // Empty state suggestion chips — open the capture flow (D-03)
            // Exact order: Lease, Insurance, Warranty, Receipt
            Row(
                horizontalArrangement = Arrangement.spacedBy(8.dp),
                modifier = Modifier.horizontalScroll(rememberScrollState())
            ) {
                listOf("Lease", "Insurance", "Warranty", "Receipt").forEach { category ->
                    SuggestionChip(
                        onClick = { onChipClick(category) },
                        label = {
                            Text(
                                text = category,
                                style = MaterialTheme.typography.labelMedium.copy(
                                    fontWeight = FontWeight.Bold,
                                    fontSize = 14.sp
                                )
                            )
                        }
                    )
                }
            }
        }
    }
}

/**
 * Single vault document card.
 *
 * Shows: document name, category, date, and status chip.
 * Processing status chip uses exact copy-contract labels (D-07/D-08/D-09).
 * Status states use text in addition to color (NFR-24).
 */
@Composable
private fun VaultDocumentCard(
    document: VaultDocument,
    onClick: () -> Unit,
    modifier: Modifier = Modifier
) {
    Card(
        onClick = onClick,
        modifier = modifier.fillMaxWidth(),
        colors = CardDefaults.cardColors(
            containerColor = MaterialTheme.colorScheme.surfaceContainerLow
        ),
        shape = MaterialTheme.shapes.large
    ) {
        Column(
            modifier = Modifier.padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp)
        ) {
            Text(
                text = document.displayName,
                style = MaterialTheme.typography.titleMedium.copy(fontWeight = FontWeight.Bold),
                maxLines = 2,
                color = MaterialTheme.colorScheme.onSurface
            )

            Row(
                horizontalArrangement = Arrangement.spacedBy(8.dp),
                verticalAlignment = Alignment.CenterVertically
            ) {
                Text(
                    text = document.category,
                    style = MaterialTheme.typography.labelSmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
                Text(
                    text = "·",
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
                Text(
                    text = document.updatedAt,
                    style = MaterialTheme.typography.labelSmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
            }

            // Status chip — always shows text (NFR-24: not color alone)
            // Exact copy-contract labels from 02-UI-SPEC.md (D-07/D-08/D-09)
            if (document.statusLabel != "Ready") {
                AssistChip(
                    onClick = {},
                    label = {
                        Text(
                            text = document.statusLabel,
                            style = MaterialTheme.typography.labelSmall.copy(
                                fontWeight = FontWeight.Bold
                            )
                        )
                    }
                )
            }

            // "Couldn't read clearly" — show recovery CTA
            if (document.isFailed) {
                TextButton(onClick = {}) {
                    Text(
                        text = "Replace with a clearer photo",
                        style = MaterialTheme.typography.labelMedium,
                        color = MaterialTheme.colorScheme.primary
                    )
                }
            }
        }
    }
}

/**
 * Error state composable for recoverable/non-recoverable vault errors.
 *
 * Exact copy: "Something didn't finish. Your document is still saved here - try again."
 */
@Composable
private fun VaultErrorState(
    message: String,
    recoverable: Boolean,
    onRetry: () -> Unit,
    modifier: Modifier = Modifier
) {
    Box(
        modifier = modifier,
        contentAlignment = Alignment.Center
    ) {
        Column(
            horizontalAlignment = Alignment.CenterHorizontally,
            verticalArrangement = Arrangement.spacedBy(16.dp),
            modifier = Modifier.padding(horizontal = 32.dp)
        ) {
            Text(
                text = message,
                style = MaterialTheme.typography.bodyMedium,
                textAlign = TextAlign.Center,
                color = MaterialTheme.colorScheme.onSurfaceVariant
            )

            if (recoverable) {
                TextButton(onClick = onRetry) {
                    Text(text = "Try again")
                }
            }
        }
    }
}
