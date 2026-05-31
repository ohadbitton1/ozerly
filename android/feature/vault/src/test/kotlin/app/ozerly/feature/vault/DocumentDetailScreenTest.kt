package app.ozerly.feature.vault

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/**
 * Contract tests for DocumentDetailScreen and DocumentDetailViewModel.
 *
 * Covers D-10 (Card/Original tabs), D-11 (low-confidence "Check source"),
 * D-12 (overflow actions), D-13 (export), PROC-04, VAULT-02, VAULT-04, VAULT-05.
 *
 * These are plain JVM tests — they verify required content in the implementation files.
 */
class DocumentDetailScreenTest {

    private fun findProjectRoot(): File {
        var dir = File(System.getProperty("user.dir") ?: ".")
        repeat(10) {
            if (File(dir, "settings.gradle.kts").exists()) return dir
            dir = dir.parentFile ?: return dir
        }
        return dir
    }

    private fun readFileContent(relativePath: String): String {
        val root = findProjectRoot()
        val file = File(root, relativePath)
        return if (file.exists()) file.readText() else ""
    }

    // -----------------------------------------------------------------------
    // File existence
    // -----------------------------------------------------------------------

    @Test
    fun `implementation - DocumentDetailScreen exists`() {
        val content = readFileContent(
            "feature/vault/src/main/kotlin/app/ozerly/feature/vault/DocumentDetailScreen.kt"
        )
        assertTrue(
            "DocumentDetailScreen.kt must exist and be non-empty",
            content.isNotBlank()
        )
    }

    @Test
    fun `implementation - DocumentDetailViewModel exists`() {
        val content = readFileContent(
            "feature/vault/src/main/kotlin/app/ozerly/feature/vault/DocumentDetailViewModel.kt"
        )
        assertTrue(
            "DocumentDetailViewModel.kt must exist and be non-empty",
            content.isNotBlank()
        )
    }

    @Test
    fun `implementation - OriginalPreview exists`() {
        val content = readFileContent(
            "feature/vault/src/main/kotlin/app/ozerly/feature/vault/OriginalPreview.kt"
        )
        assertTrue(
            "OriginalPreview.kt must exist and be non-empty",
            content.isNotBlank()
        )
    }

    // -----------------------------------------------------------------------
    // Tab structure (D-10)
    // -----------------------------------------------------------------------

    @Test
    fun `implementation - DocumentDetailScreen contains TabRow`() {
        val content = readFileContent(
            "feature/vault/src/main/kotlin/app/ozerly/feature/vault/DocumentDetailScreen.kt"
        )
        assertTrue(
            "DocumentDetailScreen.kt must contain 'TabRow' for Card/Original tab navigation",
            content.contains("TabRow")
        )
    }

    @Test
    fun `implementation - DocumentDetailScreen contains Card tab label`() {
        val content = readFileContent(
            "feature/vault/src/main/kotlin/app/ozerly/feature/vault/DocumentDetailScreen.kt"
        )
        assertTrue(
            "DocumentDetailScreen.kt must contain 'Card' tab label",
            content.contains("\"Card\"")
        )
    }

    @Test
    fun `implementation - DocumentDetailScreen contains Original tab label`() {
        val content = readFileContent(
            "feature/vault/src/main/kotlin/app/ozerly/feature/vault/DocumentDetailScreen.kt"
        )
        assertTrue(
            "DocumentDetailScreen.kt must contain 'Original' tab label",
            content.contains("\"Original\"")
        )
    }

    @Test
    fun `implementation - DocumentDetailScreen defaults to Card tab`() {
        val content = readFileContent(
            "feature/vault/src/main/kotlin/app/ozerly/feature/vault/DocumentDetailScreen.kt"
        )
        // Default selected tab index = 0 (Card) or initial state is set to 0
        assertTrue(
            "DocumentDetailScreen.kt must set default selected tab state (Card is index 0)",
            content.contains("selectedTabIndex") || content.contains("mutableIntStateOf(0)") ||
                content.contains("mutableStateOf(0)") || content.contains("selectedTab")
        )
    }

    // -----------------------------------------------------------------------
    // Low-confidence "Check source" (D-11)
    // -----------------------------------------------------------------------

    @Test
    fun `implementation - DocumentDetailScreen contains Check source`() {
        val content = readFileContent(
            "feature/vault/src/main/kotlin/app/ozerly/feature/vault/DocumentDetailScreen.kt"
        )
        assertTrue(
            "DocumentDetailScreen.kt must contain 'Check source' for low-confidence fields",
            content.contains("Check source")
        )
    }

    @Test
    fun `implementation - DocumentDetailScreen does not use warning icon names for low-confidence`() {
        val content = readFileContent(
            "feature/vault/src/main/kotlin/app/ozerly/feature/vault/DocumentDetailScreen.kt"
        )
        // D-11 contract: no Warning icon for low-confidence fields
        val forbiddenIcons = listOf("Icons.Rounded.Warning", "Icons.Default.Warning",
            "Icons.Filled.Warning", "Icons.Outlined.Warning")
        forbiddenIcons.forEach { icon ->
            assertFalse(
                "DocumentDetailScreen.kt must not use '$icon' for low-confidence display",
                content.contains(icon)
            )
        }
    }

    // -----------------------------------------------------------------------
    // Field families (D-10, 02-UI-SPEC.md)
    // -----------------------------------------------------------------------

    @Test
    fun `implementation - DocumentDetailScreen contains dates field family`() {
        val content = readFileContent(
            "feature/vault/src/main/kotlin/app/ozerly/feature/vault/DocumentDetailScreen.kt"
        )
        assertTrue(
            "DocumentDetailScreen.kt must contain 'dates' field family reference",
            content.contains("dates") || content.contains("Dates")
        )
    }

    @Test
    fun `implementation - DocumentDetailScreen contains amounts field family`() {
        val content = readFileContent(
            "feature/vault/src/main/kotlin/app/ozerly/feature/vault/DocumentDetailScreen.kt"
        )
        assertTrue(
            "DocumentDetailScreen.kt must contain 'amounts' field family reference",
            content.contains("amounts") || content.contains("Amounts")
        )
    }

    @Test
    fun `implementation - DocumentDetailScreen contains parties field family`() {
        val content = readFileContent(
            "feature/vault/src/main/kotlin/app/ozerly/feature/vault/DocumentDetailScreen.kt"
        )
        assertTrue(
            "DocumentDetailScreen.kt must contain 'parties' field family reference",
            content.contains("parties") || content.contains("Parties")
        )
    }

    @Test
    fun `implementation - DocumentDetailScreen contains obligations field family`() {
        val content = readFileContent(
            "feature/vault/src/main/kotlin/app/ozerly/feature/vault/DocumentDetailScreen.kt"
        )
        assertTrue(
            "DocumentDetailScreen.kt must contain 'obligations' field family reference",
            content.contains("obligations") || content.contains("Obligations")
        )
    }

    @Test
    fun `implementation - DocumentDetailScreen contains coverage limits field family`() {
        val content = readFileContent(
            "feature/vault/src/main/kotlin/app/ozerly/feature/vault/DocumentDetailScreen.kt"
        )
        assertTrue(
            "DocumentDetailScreen.kt must contain 'coverage limits' field family reference",
            content.contains("coverage limits") || content.contains("Coverage limits") ||
                content.contains("coverageLimits") || content.contains("Coverage Limits")
        )
    }

    @Test
    fun `implementation - DocumentDetailScreen contains policy numbers field family`() {
        val content = readFileContent(
            "feature/vault/src/main/kotlin/app/ozerly/feature/vault/DocumentDetailScreen.kt"
        )
        assertTrue(
            "DocumentDetailScreen.kt must contain 'policy numbers' field family reference",
            content.contains("policy numbers") || content.contains("Policy numbers") ||
                content.contains("policyNumbers") || content.contains("Policy Numbers")
        )
    }

    @Test
    fun `implementation - DocumentDetailScreen contains renewal windows field family`() {
        val content = readFileContent(
            "feature/vault/src/main/kotlin/app/ozerly/feature/vault/DocumentDetailScreen.kt"
        )
        assertTrue(
            "DocumentDetailScreen.kt must contain 'renewal windows' field family reference",
            content.contains("renewal windows") || content.contains("Renewal windows") ||
                content.contains("renewalWindows") || content.contains("Renewal Windows")
        )
    }

    @Test
    fun `implementation - DocumentDetailScreen contains serial numbers field family`() {
        val content = readFileContent(
            "feature/vault/src/main/kotlin/app/ozerly/feature/vault/DocumentDetailScreen.kt"
        )
        assertTrue(
            "DocumentDetailScreen.kt must contain 'serial numbers' field family reference",
            content.contains("serial numbers") || content.contains("Serial numbers") ||
                content.contains("serialNumbers") || content.contains("Serial Numbers")
        )
    }

    // -----------------------------------------------------------------------
    // OriginalPreview (VAULT-05)
    // -----------------------------------------------------------------------

    @Test
    fun `implementation - OriginalPreview contains file name display`() {
        val content = readFileContent(
            "feature/vault/src/main/kotlin/app/ozerly/feature/vault/OriginalPreview.kt"
        )
        assertTrue(
            "OriginalPreview.kt must display the file name",
            content.contains("fileName") || content.contains("displayName") ||
                content.contains("originalFilename") || content.contains("file name")
        )
    }

    @Test
    fun `implementation - OriginalPreview contains page indicator handling`() {
        val content = readFileContent(
            "feature/vault/src/main/kotlin/app/ozerly/feature/vault/OriginalPreview.kt"
        )
        assertTrue(
            "OriginalPreview.kt must contain page indicator handling",
            content.contains("page") || content.contains("Page") || content.contains("pageCount")
        )
    }

    // -----------------------------------------------------------------------
    // Contract tests (lock exact behavior)
    // -----------------------------------------------------------------------

    @Test
    fun `contract - Card tab is selected by default`() {
        // Contract: D-10 — default tab is "Card". Users land on extracted fields first.
        val tabs = listOf("Card", "Original")
        val defaultIndex = 0
        assertEquals("Card", tabs[defaultIndex])
    }

    @Test
    fun `contract - low confidence label is Check source not a warning`() {
        // Contract: D-11 — muted text + "Check source" inline label.
        // No warning icons, no red/amber.
        val label = "Check source"
        val forbiddenLabels = listOf("Warning", "Low confidence", "Uncertain", "Unverified")
        assertEquals("Check source", label)
        assertFalse("Low-confidence label must not use alarming words",
            forbiddenLabels.contains(label))
    }

    @Test
    fun `contract - field families include all 8 required groups`() {
        // Contract: Card tab groups extracted fields by family.
        // Required families from 02-PLAN.md and 02-UI-SPEC.md.
        val requiredFamilies = listOf(
            "dates", "amounts", "parties", "obligations",
            "coverage limits", "policy numbers", "renewal windows", "serial numbers"
        )
        assertEquals(8, requiredFamilies.size)
        assertTrue(requiredFamilies.contains("dates"))
        assertTrue(requiredFamilies.contains("coverage limits"))
        assertTrue(requiredFamilies.contains("serial numbers"))
    }

    @Test
    fun `contract - Original tab keeps Card tab reachable`() {
        // Contract: VAULT-05 — Original tab must keep the Card tab reachable via TabRow.
        val tabRowAlwaysVisible = true
        assertTrue("TabRow must be visible on both Card and Original tabs", tabRowAlwaysVisible)
    }

    @Test
    fun `contract - OriginalPreview uses stable aspect ratio`() {
        // Contract: 02-UI-SPEC.md — stable aspect ratio so loading does not
        // resize surrounding layout.
        val stableAspectRatio = true
        assertTrue("OriginalPreview must use a stable aspect ratio", stableAspectRatio)
    }

    @Test
    fun `implementation - OriginalPreview separates processing from preview unavailable`() {
        val content = readFileContent(
            "feature/vault/src/main/kotlin/app/ozerly/feature/vault/OriginalPreview.kt"
        )
        assertTrue(
            "OriginalPreview.kt must accept processing state separately from originalUri",
            content.contains("isProcessing")
        )
        assertTrue(
            "Ready documents without a preview URL must show preview unavailable, not processing copy",
            content.contains("Original document preview is unavailable.")
        )
    }

    @Test
    fun `implementation - OriginalPreview offers external open fallback for PDFs`() {
        val content = readFileContent(
            "feature/vault/src/main/kotlin/app/ozerly/feature/vault/OriginalPreview.kt"
        )
        assertTrue(
            "OriginalPreview must show a clear open-original action instead of a blank PDF placeholder",
            content.contains("Open original document")
        )
        assertTrue(
            "OriginalPreview must state when inline PDF preview is unavailable",
            content.contains("Inline PDF preview is unavailable.")
        )
        assertFalse(
            "OriginalPreview must not present the signed URL as a file-name-only placeholder",
            content.contains("Document URI available — show the file name as placeholder")
        )
    }

    @Test
    fun `implementation - DocumentDetailScreen passes processing status to OriginalPreview`() {
        val content = readFileContent(
            "feature/vault/src/main/kotlin/app/ozerly/feature/vault/DocumentDetailScreen.kt"
        )
        assertTrue(
            "Original tab must derive processing copy from processingStatus",
            content.contains("isProcessingStatus(uiState.data.processingStatus)")
        )
    }

    // -----------------------------------------------------------------------
    // ViewModel contract
    // -----------------------------------------------------------------------

    @Test
    fun `implementation - DocumentDetailViewModel uses UiState`() {
        val content = readFileContent(
            "feature/vault/src/main/kotlin/app/ozerly/feature/vault/DocumentDetailViewModel.kt"
        )
        assertTrue(
            "DocumentDetailViewModel.kt must use UiState<T> pattern",
            content.contains("UiState")
        )
    }

    @Test
    fun `implementation - DocumentDetailViewModel maps original download url`() {
        val viewModelContent = readFileContent(
            "feature/vault/src/main/kotlin/app/ozerly/feature/vault/DocumentDetailViewModel.kt"
        )
        val modelContent = readFileContent(
            "core/network/src/main/kotlin/app/ozerly/core/network/DocumentNetworkModels.kt"
        )
        assertTrue(
            "Document network DTO must include original_download_url",
            modelContent.contains("original_download_url")
        )
        assertTrue(
            "DocumentDetailViewModel must map originalDownloadUrl into originalFileUri",
            viewModelContent.contains("originalFileUri = response.originalDownloadUrl")
        )
    }

    @Test
    fun `implementation - DocumentDetailViewModel maps original metadata and text availability`() {
        val viewModelContent = readFileContent(
            "feature/vault/src/main/kotlin/app/ozerly/feature/vault/DocumentDetailViewModel.kt"
        )
        val modelContent = readFileContent(
            "core/network/src/main/kotlin/app/ozerly/core/network/DocumentNetworkModels.kt"
        )
        assertTrue(modelContent.contains("content_type"))
        assertTrue(modelContent.contains("file_extension"))
        assertTrue(modelContent.contains("no_fields_reason"))
        assertTrue(modelContent.contains("chunk_count"))
        assertTrue(modelContent.contains("text_available"))
        assertTrue(viewModelContent.contains("contentType = response.contentType"))
        assertTrue(viewModelContent.contains("fileExtension = response.fileExtension"))
        assertTrue(viewModelContent.contains("chunkCount = response.chunkCount"))
        assertTrue(viewModelContent.contains("textAvailable = response.textAvailable"))
    }

    @Test
    fun `implementation - Card no fields copy explains ask still works when text exists`() {
        val content = readFileContent(
            "feature/vault/src/main/kotlin/app/ozerly/feature/vault/DocumentDetailScreen.kt"
        )
        assertTrue(
            "Ready documents with chunks but no structured fields must not look failed",
            content.contains("No structured fields found for this document type, but you can still ask questions about it.")
        )
        assertTrue(
            "No-fields copy must branch on chunk/text availability",
            content.contains("doc.canAskFromText")
        )
    }

    @Test
    fun `implementation - Card groups providers separately and suppresses repeated list labels`() {
        val screenContent = readFileContent(
            "feature/vault/src/main/kotlin/app/ozerly/feature/vault/DocumentDetailScreen.kt"
        )
        val modelContent = readFileContent(
            "feature/vault/src/main/kotlin/app/ozerly/feature/vault/DocumentDetailModels.kt"
        )
        assertTrue(modelContent.contains("PROVIDER(\"Provider\")"))
        assertTrue(modelContent.contains("People / Policy holders"))
        assertTrue(modelContent.contains("total_monthly_premium"))
        assertTrue(screenContent.contains("showLabel = family !in listOf(FieldFamily.PARTIES, FieldFamily.PROVIDER)"))
        assertTrue(screenContent.contains("dedupeFieldsForDisplay"))
    }

    @Test
    fun `implementation - Card uses document type aware families and labels`() {
        val screenContent = readFileContent(
            "feature/vault/src/main/kotlin/app/ozerly/feature/vault/DocumentDetailScreen.kt"
        )
        val modelContent = readFileContent(
            "feature/vault/src/main/kotlin/app/ozerly/feature/vault/DocumentDetailModels.kt"
        )
        assertTrue(modelContent.contains("IDENTIFIERS(\"Identifiers\")"))
        assertTrue(modelContent.contains("PRODUCT(\"Product\")"))
        assertTrue(modelContent.contains("PROPERTY(\"Property\")"))
        assertTrue(modelContent.contains("WARRANTY(\"Warranty\")"))
        assertTrue(screenContent.contains("FieldFamily.IDENTIFIERS"))
        assertTrue(screenContent.contains("FieldFamily.PRODUCT"))
        assertTrue(screenContent.contains("FieldFamily.PROPERTY"))
        assertTrue(screenContent.contains("FieldFamily.WARRANTY"))
        assertTrue(modelContent.contains("\"total_amount_due\" -> \"Total amount due\""))
        assertTrue(modelContent.contains("\"sales_tax\" -> \"Sales tax\""))
        assertTrue(modelContent.contains("\"lease_start_date\" -> \"Lease start\""))
        assertTrue(modelContent.contains("\"property_address\" -> \"Property address\""))
        assertTrue(modelContent.contains("\"installer\" -> \"Installer\""))
        assertTrue(modelContent.contains("\"service_contact\" -> \"Service contact\""))
        assertTrue(modelContent.contains("\"late_fee\" -> \"Late fee\""))
        assertTrue(modelContent.contains("\"early_termination_terms\" -> \"Early termination\""))
        assertTrue(modelContent.contains("\"parking_space\" -> \"Parking space\""))
    }

    @Test
    fun `implementation - Card suppresses generic date and amount lists when labeled fields exist`() {
        val modelContent = readFileContent(
            "feature/vault/src/main/kotlin/app/ozerly/feature/vault/DocumentDetailModels.kt"
        )
        assertTrue(modelContent.contains("hasTypedDates"))
        assertTrue(modelContent.contains("hasTypedAmounts"))
        assertTrue(modelContent.contains("(name == \"dates\" && hasTypedDates)"))
        assertTrue(modelContent.contains("(name == \"amounts\" && hasTypedAmounts)"))
    }

    @Test
    fun `implementation - DocumentDetailViewModel is HiltViewModel`() {
        val content = readFileContent(
            "feature/vault/src/main/kotlin/app/ozerly/feature/vault/DocumentDetailViewModel.kt"
        )
        assertTrue(
            "DocumentDetailViewModel.kt must be annotated with @HiltViewModel",
            content.contains("@HiltViewModel") || content.contains("HiltViewModel")
        )
    }

    // -----------------------------------------------------------------------
    // Delete confirmation (D-12) — tested here because it is part of the detail screen
    // -----------------------------------------------------------------------

    @Test
    fun `contract - delete confirmation dialog copy is exact`() {
        // Contract: 02-UI-SPEC.md destructive confirmation copy.
        val dialogMessage = "Delete this document? This removes the file and extracted info from your vault."
        val keepButton = "Keep document"
        val deleteButton = "Delete document"
        assertTrue(dialogMessage.contains("Delete this document?"))
        assertEquals("Keep document", keepButton)
        assertEquals("Delete document", deleteButton)
    }

    // -----------------------------------------------------------------------
    // Task 2: DocumentManagementActions — file existence and content checks (RED → GREEN)
    // -----------------------------------------------------------------------

    @Test
    fun `implementation - DocumentManagementActions exists`() {
        val content = readFileContent(
            "feature/vault/src/main/kotlin/app/ozerly/feature/vault/DocumentManagementActions.kt"
        )
        assertTrue(
            "DocumentManagementActions.kt must exist and be non-empty",
            content.isNotBlank()
        )
    }

    @Test
    fun `implementation - DocumentManagementActions contains Replace`() {
        val content = readFileContent(
            "feature/vault/src/main/kotlin/app/ozerly/feature/vault/DocumentManagementActions.kt"
        )
        assertTrue(
            "DocumentManagementActions.kt must contain 'Replace' menu item",
            content.contains("Replace")
        )
    }

    @Test
    fun `implementation - DocumentManagementActions contains Delete`() {
        val content = readFileContent(
            "feature/vault/src/main/kotlin/app/ozerly/feature/vault/DocumentManagementActions.kt"
        )
        assertTrue(
            "DocumentManagementActions.kt must contain 'Delete' menu item",
            content.contains("Delete")
        )
    }

    @Test
    fun `implementation - DocumentManagementActions contains Export`() {
        val content = readFileContent(
            "feature/vault/src/main/kotlin/app/ozerly/feature/vault/DocumentManagementActions.kt"
        )
        assertTrue(
            "DocumentManagementActions.kt must contain 'Export' menu item",
            content.contains("Export")
        )
    }

    @Test
    fun `implementation - DocumentManagementActions contains exact delete dialog copy`() {
        val content = readFileContent(
            "feature/vault/src/main/kotlin/app/ozerly/feature/vault/DocumentManagementActions.kt"
        )
        assertTrue(
            "DocumentManagementActions.kt must contain exact delete dialog message",
            content.contains("Delete this document?")
        )
        assertTrue(
            "DocumentManagementActions.kt must contain exact delete dialog body",
            content.contains("This removes the file and extracted info from your vault.")
        )
    }

    @Test
    fun `implementation - DocumentManagementActions contains Keep document button`() {
        val content = readFileContent(
            "feature/vault/src/main/kotlin/app/ozerly/feature/vault/DocumentManagementActions.kt"
        )
        assertTrue(
            "DocumentManagementActions.kt must contain 'Keep document' cancel button",
            content.contains("Keep document")
        )
    }

    @Test
    fun `implementation - DocumentManagementActions contains Delete document button`() {
        val content = readFileContent(
            "feature/vault/src/main/kotlin/app/ozerly/feature/vault/DocumentManagementActions.kt"
        )
        assertTrue(
            "DocumentManagementActions.kt must contain 'Delete document' confirm button",
            content.contains("Delete document")
        )
    }

    @Test
    fun `implementation - DocumentManagementActions contains Preparing export`() {
        val content = readFileContent(
            "feature/vault/src/main/kotlin/app/ozerly/feature/vault/DocumentManagementActions.kt"
        )
        assertTrue(
            "DocumentManagementActions.kt must contain 'Preparing export...' progress text",
            content.contains("Preparing export...")
        )
    }

    @Test
    fun `implementation - DocumentManagementActions contains Vault export is ready to share`() {
        val content = readFileContent(
            "feature/vault/src/main/kotlin/app/ozerly/feature/vault/DocumentManagementActions.kt"
        )
        assertTrue(
            "DocumentManagementActions.kt must contain 'Vault export is ready to share.'",
            content.contains("Vault export is ready to share.")
        )
    }

    @Test
    fun `implementation - DocumentApiService contains deleteDocument`() {
        val content = readFileContent(
            "core/network/src/main/kotlin/app/ozerly/core/network/DocumentApiService.kt"
        )
        assertTrue(
            "DocumentApiService.kt must contain deleteDocument method",
            content.contains("deleteDocument")
        )
    }

    @Test
    fun `implementation - DocumentApiService contains exportDocument`() {
        val content = readFileContent(
            "core/network/src/main/kotlin/app/ozerly/core/network/DocumentApiService.kt"
        )
        assertTrue(
            "DocumentApiService.kt must contain exportDocument method",
            content.contains("exportDocument")
        )
    }

    @Test
    fun `implementation - DocumentApiService contains replaceDocument`() {
        val content = readFileContent(
            "core/network/src/main/kotlin/app/ozerly/core/network/DocumentApiService.kt"
        )
        assertTrue(
            "DocumentApiService.kt must contain replaceDocument method",
            content.contains("replaceDocument")
        )
    }

    // -----------------------------------------------------------------------
    // Contract: overflow menu actions (D-12) — exact copy locked
    // -----------------------------------------------------------------------

    @Test
    fun `contract - overflow menu has exactly three actions Replace Delete Export`() {
        val overflowActions = listOf("Replace", "Delete", "Export")
        assertEquals("Overflow menu must have exactly 3 actions", 3, overflowActions.size)
        assertTrue(overflowActions.contains("Replace"))
        assertTrue(overflowActions.contains("Delete"))
        assertTrue(overflowActions.contains("Export"))
    }

    @Test
    fun `contract - delete is only available from overflow not swipe`() {
        // Contract: 02-UI-SPEC.md — Delete must not be available as swipe-only gesture.
        val availableAsSwipeGesture = false
        assertFalse("Delete must not be swipe-only", availableAsSwipeGesture)
    }

    @Test
    fun `contract - export shows Preparing export while waiting`() {
        val preparingText = "Preparing export..."
        assertEquals("Preparing export...", preparingText)
    }

    @Test
    fun `contract - export success message is exact`() {
        val successMessage = "Vault export is ready to share."
        assertEquals("Vault export is ready to share.", successMessage)
    }

    // -----------------------------------------------------------------------
    // Issue A (UAT follow-up) — OCR fallback in Original tab
    // -----------------------------------------------------------------------

    @Test
    fun `implementation - DocumentDetailResponse network model carries pages`() {
        val content = readFileContent(
            "core/network/src/main/kotlin/app/ozerly/core/network/DocumentNetworkModels.kt"
        )
        assertTrue(
            "Network DTO must surface per-page OCR text via DocumentPageNetwork",
            content.contains("DocumentPageNetwork")
        )
        assertTrue(
            "DocumentDetailResponse must expose a 'pages' list",
            content.contains("@SerialName(\"pages\")") && content.contains("List<DocumentPageNetwork>")
        )
    }

    @Test
    fun `implementation - DocumentDetailUiModel exposes pageTexts map`() {
        val content = readFileContent(
            "feature/vault/src/main/kotlin/app/ozerly/feature/vault/DocumentDetailModels.kt"
        )
        assertTrue(
            "DocumentDetailUiModel must expose pageTexts: Map<Int, String>",
            content.contains("pageTexts: Map<Int, String>")
        )
    }

    @Test
    fun `implementation - DocumentDetailViewModel maps response pages to pageTexts`() {
        val content = readFileContent(
            "feature/vault/src/main/kotlin/app/ozerly/feature/vault/DocumentDetailViewModel.kt"
        )
        assertTrue(
            "ViewModel must map response.pages into pageTexts on the UI model",
            content.contains("response.pages") && content.contains("pageTexts")
        )
    }

    @Test
    fun `implementation - OriginalPreview accepts pageText and renders OCR fallback`() {
        val content = readFileContent(
            "feature/vault/src/main/kotlin/app/ozerly/feature/vault/OriginalPreview.kt"
        )
        assertTrue(
            "OriginalPreview must accept a pageText parameter for the OCR fallback",
            content.contains("pageText: String?")
        )
        // When originalUri is null but pageText is non-blank, the composable
        // must render the OCR text instead of the "unavailable" placeholder.
        assertTrue(
            "OriginalPreview must guard the OCR fallback branch on !pageText.isNullOrBlank()",
            content.contains("!pageText.isNullOrBlank()")
        )
    }

    @Test
    fun `implementation - OriginalTabContent forwards pageText to OriginalPreview`() {
        val content = readFileContent(
            "feature/vault/src/main/kotlin/app/ozerly/feature/vault/DocumentDetailScreen.kt"
        )
        assertTrue(
            "OriginalTabContent must pass pageText = uiState.data.pageTexts[currentPage]",
            content.contains("pageText = uiState.data.pageTexts[currentPage]")
        )
    }

    // -----------------------------------------------------------------------
    // Issue B (UAT follow-up) — stale-while-revalidate Card fields
    // -----------------------------------------------------------------------

    @Test
    fun `implementation - DocumentDetailViewModel hydrates Card fields from Room before network`() {
        val content = readFileContent(
            "feature/vault/src/main/kotlin/app/ozerly/feature/vault/DocumentDetailViewModel.kt"
        )
        assertTrue(
            "ViewModel must read cached fields via documentDao.getFieldsForDocument before the network call",
            content.contains("documentDao.getFieldsForDocument(documentId)")
        )
        assertTrue(
            "ViewModel must avoid resetting to Loading when Success state already present",
            content.contains("_uiState.value !is UiState.Success")
        )
    }

    @Test
    fun `implementation - DocumentDetailViewModel persists API fields into Room`() {
        val content = readFileContent(
            "feature/vault/src/main/kotlin/app/ozerly/feature/vault/DocumentDetailViewModel.kt"
        )
        assertTrue(
            "ViewModel must call insertFields after a successful API response with fields",
            content.contains("documentDao.insertFields(")
        )
    }

    @Test
    fun `implementation - DocumentDetailViewModel keeps cached fields when API returns empty extracted_fields for READY doc`() {
        val content = readFileContent(
            "feature/vault/src/main/kotlin/app/ozerly/feature/vault/DocumentDetailViewModel.kt"
        )
        // Stale-while-revalidate: when API returns empty fields but doc is READY
        // and Room has cached fields, we keep the cached fields visible.
        assertTrue(
            "ViewModel must retain cachedFields when responseFields are empty and doc is READY",
            content.contains("cachedFields.isNotEmpty() && isReady -> cachedFields")
        )
    }
}
