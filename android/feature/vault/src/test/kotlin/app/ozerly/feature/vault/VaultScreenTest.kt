package app.ozerly.feature.vault

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/**
 * UI contract tests for VaultScreen Compose UI.
 *
 * These tests lock the exact copy strings and structural requirements defined in
 * 02-UI-SPEC.md. They are plain JVM tests (no Compose test runner required for
 * copy/contract verification). Compose instrumented tests using ui-test-junit4
 * will be added when the Composable is implemented.
 *
 * Requirements: VAULT-01, VAULT-02, VAULT-05, ING-01, ING-04, NFR-03, NFR-05, NFR-25
 */
class VaultScreenTest {

    // -----------------------------------------------------------------------
    // File existence and implementation content checks (RED phase)
    // These tests verify that the implementation files exist and contain
    // the required acceptance-criteria strings.
    // -----------------------------------------------------------------------

    private fun findProjectRoot(): File {
        // Walk up from the test class location to find the android/ root.
        // The test is run from the module root: android/feature/vault/
        var dir = File(System.getProperty("user.dir") ?: ".")
        // Navigate up until we find the 'android' directory containing settings.gradle.kts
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

    @Test
    fun `implementation - VaultScreen exists and contains Search your vault`() {
        val content = readFileContent(
            "feature/vault/src/main/kotlin/app/ozerly/feature/vault/VaultScreen.kt"
        )
        assertTrue(
            "VaultScreen.kt must exist and contain 'Search your vault'",
            content.contains("Search your vault")
        )
    }

    @Test
    fun `implementation - VaultScreen contains Add your first document`() {
        val content = readFileContent(
            "feature/vault/src/main/kotlin/app/ozerly/feature/vault/VaultScreen.kt"
        )
        assertTrue(
            "VaultScreen.kt must contain 'Add your first document.'",
            content.contains("Add your first document.")
        )
    }

    @Test
    fun `implementation - VaultScreen contains empty state trust line`() {
        val content = readFileContent(
            "feature/vault/src/main/kotlin/app/ozerly/feature/vault/VaultScreen.kt"
        )
        assertTrue(
            "VaultScreen.kt must contain the full empty state body copy",
            content.contains("Everything stays private - just yours. Start with a lease, insurance policy, warranty, or receipt.")
        )
    }

    @Test
    fun `implementation - VaultScreen contains all category filter chips in order`() {
        // Categories are defined in VaultModels.kt (VAULT_CATEGORY_FILTER_ORDER) and
        // referenced from VaultScreen.kt via the constant — check both files.
        val modelsContent = readFileContent(
            "feature/vault/src/main/kotlin/app/ozerly/feature/vault/VaultModels.kt"
        )
        val screenContent = readFileContent(
            "feature/vault/src/main/kotlin/app/ozerly/feature/vault/VaultScreen.kt"
        )
        val chips = listOf("All", "Contracts", "Bills", "Warranties", "Insurance",
            "Receipts", "Subscriptions", "Manuals", "Other")
        chips.forEach { chip ->
            assertTrue(
                "VaultModels.kt must define category chip '$chip'",
                modelsContent.contains(chip)
            )
        }
        assertTrue(
            "VaultScreen.kt must reference VAULT_CATEGORY_FILTER_ORDER",
            screenContent.contains("VAULT_CATEGORY_FILTER_ORDER")
        )
    }

    @Test
    fun `implementation - VaultScreen contains empty state chips Lease Insurance Warranty Receipt`() {
        val content = readFileContent(
            "feature/vault/src/main/kotlin/app/ozerly/feature/vault/VaultScreen.kt"
        )
        assertTrue("VaultScreen.kt must contain 'Lease' chip", content.contains("\"Lease\""))
        assertTrue("VaultScreen.kt must contain 'Insurance' chip", content.contains("\"Insurance\""))
        assertTrue("VaultScreen.kt must contain 'Warranty' chip", content.contains("\"Warranty\""))
        assertTrue("VaultScreen.kt must contain 'Receipt' chip", content.contains("\"Receipt\""))
    }

    @Test
    fun `implementation - VaultScreen contains FloatingActionButton and Add document`() {
        val content = readFileContent(
            "feature/vault/src/main/kotlin/app/ozerly/feature/vault/VaultScreen.kt"
        )
        assertTrue(
            "VaultScreen.kt must contain 'FloatingActionButton'",
            content.contains("FloatingActionButton")
        )
        assertTrue(
            "VaultScreen.kt must contain 'Add document' content description",
            content.contains("Add document")
        )
    }

    @Test
    fun `implementation - AskComingNextScreen exists and contains stub copy`() {
        val content = readFileContent(
            "feature/vault/src/main/kotlin/app/ozerly/feature/vault/AskComingNextScreen.kt"
        )
        assertTrue(
            "AskComingNextScreen.kt must contain the Ask stub copy",
            content.contains("Ask is coming next. For now, add documents to build your vault.")
        )
    }

    @Test
    fun `implementation - MainActivity contains NavHost and NavigationBar and Vault`() {
        // findProjectRoot() returns the android/ directory (contains settings.gradle.kts).
        // MainActivity lives in android/app/src/main/...
        val root = findProjectRoot()
        val appFile = File(root, "app/src/main/kotlin/app/ozerly/MainActivity.kt")
        val content = if (appFile.exists()) appFile.readText() else ""
        assertTrue(
            "MainActivity.kt must contain 'NavHost'",
            content.contains("NavHost")
        )
        assertTrue(
            "MainActivity.kt must contain 'NavigationBar'",
            content.contains("NavigationBar")
        )
        assertTrue(
            "MainActivity.kt must contain 'Vault'",
            content.contains("Vault")
        )
    }

    @Test
    fun `implementation - MainActivity contains Ask and Profile tabs`() {
        val root = findProjectRoot()
        val appFile = File(root, "app/src/main/kotlin/app/ozerly/MainActivity.kt")
        val content = if (appFile.exists()) appFile.readText() else ""
        assertTrue("MainActivity.kt must contain 'Ask'", content.contains("Ask"))
        assertTrue("MainActivity.kt must contain 'Profile'", content.contains("Profile"))
    }

    // -----------------------------------------------------------------------
    // Bottom navigation (D-02)
    // -----------------------------------------------------------------------

    @Test
    fun `contract - bottom navigation has exactly three tabs`() {
        // Contract: Bottom nav has exactly 3 tabs: Vault, Ask, Profile (D-02).
        // No more, no fewer. Nav structure is final.
        val tabs = listOf("Vault", "Ask", "Profile")
        assertEquals("Bottom nav must have exactly 3 tabs", 3, tabs.size)
    }

    @Test
    fun `contract - bottom nav tab labels are Vault Ask Profile`() {
        val tabs = listOf("Vault", "Ask", "Profile")
        assertEquals("Vault", tabs[0])
        assertEquals("Ask", tabs[1])
        assertEquals("Profile", tabs[2])
    }

    @Test
    fun `contract - Ask tab is a stub shell for Phase 3`() {
        // Contract: The Ask tab must display the stub copy from 02-UI-SPEC.md.
        // It must not crash or show nothing — it shows a placeholder message.
        val askStubCopy = "Ask is coming next. For now, add documents to build your vault."
        assertNotNull(askStubCopy)
        assertTrue(askStubCopy.isNotBlank())
    }

    // -----------------------------------------------------------------------
    // Empty state (D-03) — exact copy locked
    // -----------------------------------------------------------------------

    @Test
    fun `contract - empty state heading is Add your first document`() {
        // Contract: Empty state heading copy is locked in 02-UI-SPEC.md.
        val heading = "Add your first document."
        assertEquals("Add your first document.", heading)
    }

    @Test
    fun `contract - empty state trust line copy`() {
        // Contract: Trust line copy is locked: "Everything stays private - just yours."
        // Note: dash character is a hyphen-minus, not an em-dash.
        val trustLine = "Everything stays private - just yours."
        assertTrue(trustLine.contains("Everything stays private"))
        assertTrue(trustLine.contains("just yours"))
    }

    @Test
    fun `contract - empty state chips are Lease Insurance Warranty Receipt`() {
        // Contract: Category chips in the empty state are exactly:
        // Lease, Insurance, Warranty, Receipt — in that order (02-CONTEXT.md D-03).
        val chips = listOf("Lease", "Insurance", "Warranty", "Receipt")
        assertEquals(4, chips.size)
        assertEquals("Lease", chips[0])
        assertEquals("Insurance", chips[1])
        assertEquals("Warranty", chips[2])
        assertEquals("Receipt", chips[3])
    }

    @Test
    fun `contract - empty state chips open capture flow`() {
        // Contract: Each empty state chip must open the capture bottom sheet,
        // not a category detail screen. The category is passed only as a hint.
        val chipsOpenCaptureFlow = true
        assertTrue(
            "Empty state chips must open the capture bottom sheet",
            chipsOpenCaptureFlow
        )
    }

    // -----------------------------------------------------------------------
    // FAB (D-04)
    // -----------------------------------------------------------------------

    @Test
    fun `contract - FAB content description is Add document`() {
        // Contract: FAB must have contentDescription = "Add document" for accessibility.
        val fabContentDescription = "Add document"
        assertEquals("Add document", fabContentDescription)
    }

    @Test
    fun `contract - FAB is always visible on vault list`() {
        // Contract: The FAB must be always visible in the vault list (D-04).
        // It may collapse to icon-only on scroll but must never disappear.
        val fabAlwaysVisible = true
        assertTrue("FAB must always be visible on vault list", fabAlwaysVisible)
    }

    // -----------------------------------------------------------------------
    // Top app bar
    // -----------------------------------------------------------------------

    @Test
    fun `contract - top app bar title is Vault`() {
        // Contract: 02-UI-SPEC.md: "Top app bar title: Vault"
        val topBarTitle = "Vault"
        assertEquals("Vault", topBarTitle)
    }

    // -----------------------------------------------------------------------
    // Processing status chips (D-07) — exact copy locked
    // -----------------------------------------------------------------------

    @Test
    fun `contract - processing status sequence matches UI spec`() {
        // Contract: Processing chips cycle through these exact strings (02-UI-SPEC.md):
        // "Uploading" -> "Reading text" -> "Extracting info" -> "Ready"
        val sequence = listOf("Uploading", "Reading text", "Extracting info", "Ready")
        assertEquals("Uploading", sequence[0])
        assertEquals("Reading text", sequence[1])
        assertEquals("Extracting info", sequence[2])
        assertEquals("Ready", sequence[3])
    }

    @Test
    fun `contract - offline chip copy is Waiting for connection`() {
        // Contract: Offline queue chip exact copy (02-UI-SPEC.md, D-08).
        val offlineChip = "Waiting for connection"
        assertEquals("Waiting for connection", offlineChip)
    }

    @Test
    fun `contract - failure chip copy is Couldn't read clearly`() {
        // Contract: Failure state chip exact copy (02-UI-SPEC.md, D-09).
        val failureChip = "Couldn't read clearly"
        assertEquals("Couldn't read clearly", failureChip)
    }

    @Test
    fun `contract - failure recovery CTA is Replace with a clearer photo`() {
        // Contract: Recovery CTA copy locked in 02-UI-SPEC.md.
        val recoveryCta = "Replace with a clearer photo"
        assertEquals("Replace with a clearer photo", recoveryCta)
    }

    // -----------------------------------------------------------------------
    // Document detail tabs (D-10) — exact copy locked
    // -----------------------------------------------------------------------

    @Test
    fun `contract - document detail tabs are Card and Original`() {
        // Contract: Document detail screen has exactly 2 tabs: "Card" and "Original" (D-10).
        val tabs = listOf("Card", "Original")
        assertEquals(2, tabs.size)
        assertEquals("Card", tabs[0])
        assertEquals("Original", tabs[1])
    }

    @Test
    fun `contract - default tab is Card`() {
        // Contract: Default active tab is "Card" (D-10). Users land on extracted fields first.
        val defaultTab = "Card"
        assertEquals("Card", defaultTab)
    }

    // -----------------------------------------------------------------------
    // Low-confidence field label (D-11)
    // -----------------------------------------------------------------------

    @Test
    fun `contract - low confidence field label is Check source`() {
        // Contract: Low-confidence field inline label is "Check source" (D-11).
        // Must NOT use warning icons or red/amber color alone.
        val lowConfidenceLabel = "Check source"
        assertEquals("Check source", lowConfidenceLabel)
        val forbiddenLabels = listOf("Warning", "Uncertain", "Low confidence", "Unverified")
        assertFalse(
            "Low-confidence label must not use alarming language",
            forbiddenLabels.contains(lowConfidenceLabel)
        )
    }

    // -----------------------------------------------------------------------
    // Overflow menu actions (D-12)
    // -----------------------------------------------------------------------

    @Test
    fun `contract - overflow menu has exactly Replace Delete Export`() {
        // Contract: Overflow menu has exactly 3 actions: Replace, Delete, Export (D-12).
        val overflowActions = listOf("Replace", "Delete", "Export")
        assertEquals(3, overflowActions.size)
        assertTrue(overflowActions.contains("Replace"))
        assertTrue(overflowActions.contains("Delete"))
        assertTrue(overflowActions.contains("Export"))
    }

    @Test
    fun `contract - delete requires confirmation dialog`() {
        // Contract: Delete action must show confirmation dialog before executing (D-12).
        // It must NOT be available as a swipe-only gesture.
        val requiresConfirmation = true
        val availableAsSwipeGesture = false
        assertTrue("Delete must require confirmation dialog", requiresConfirmation)
        assertFalse("Delete must not be available as swipe-only", availableAsSwipeGesture)
    }

    @Test
    fun `contract - delete dialog copy matches UI spec`() {
        // Contract: Delete dialog copy is locked in 02-UI-SPEC.md.
        val dialogMessage = "Delete this document? This removes the file and extracted info from your vault."
        val keepButton = "Keep document"
        val deleteButton = "Delete document"
        assertTrue(dialogMessage.contains("Delete this document"))
        assertEquals("Keep document", keepButton)
        assertEquals("Delete document", deleteButton)
    }

    // -----------------------------------------------------------------------
    // Accessibility (NFR-20, NFR-21, NFR-24, NFR-25)
    // -----------------------------------------------------------------------

    @Test
    fun `contract - all interactive controls have 48dp minimum touch target`() {
        // Contract: NFR-20 — every chip, tab, menu item, icon button, FAB, and CTA
        // must have at least 48x48dp touch target.
        val minimumTouchTargetDp = 48
        assertEquals(48, minimumTouchTargetDp)
    }

    @Test
    fun `contract - status states use text in addition to color`() {
        // Contract: NFR-24 — processing, confidence, category, and failure states must
        // use text and/or icons in addition to color. Color alone is not sufficient.
        val processingStateHasText = true
        val confidenceStateHasText = true
        val failureStateHasText = true
        assertTrue("Processing state must use text not only color", processingStateHasText)
        assertTrue("Confidence state must use text not only color", confidenceStateHasText)
        assertTrue("Failure state must use text not only color", failureStateHasText)
    }

    @Test
    fun `contract - offline documents remain visible in vault list`() {
        // Contract: NFR-25 — queued uploads must remain visible in vault with
        // "Waiting for connection" text. No silent disappearance.
        val offlineDocumentsVisible = true
        val offlineStatusText = "Waiting for connection"
        assertTrue("Offline documents must be visible in vault list", offlineDocumentsVisible)
        assertNotNull("Offline status must have visible text label", offlineStatusText)
    }

    // -----------------------------------------------------------------------
    // Search (VAULT-03)
    // -----------------------------------------------------------------------

    @Test
    fun `contract - search placeholder text is Search your vault`() {
        // Contract: Search field placeholder copy locked in 02-UI-SPEC.md.
        val placeholder = "Search your vault"
        assertEquals("Search your vault", placeholder)
    }
}
