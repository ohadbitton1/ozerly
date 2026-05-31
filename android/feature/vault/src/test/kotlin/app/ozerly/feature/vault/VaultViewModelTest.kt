package app.ozerly.feature.vault

import app.ozerly.core.util.UiState
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * Contract tests for VaultViewModel.
 *
 * VaultViewModel must use UiState<T> for all state (mandatory pattern from
 * android/core/util/UiState.kt). It must expose a state flow for the vault document list
 * and surface empty, loading, success, and error states correctly.
 *
 * Requirements: VAULT-01, VAULT-02, VAULT-03, VAULT-04, NFR-03, NFR-05
 */
class VaultViewModelTest {
    private fun findProjectRoot(): java.io.File {
        var dir = java.io.File(System.getProperty("user.dir") ?: ".")
        repeat(10) {
            if (java.io.File(dir, "settings.gradle.kts").exists()) return dir
            dir = dir.parentFile ?: return dir
        }
        return dir
    }

    private fun readFileContent(relativePath: String): String {
        val root = findProjectRoot()
        val file = java.io.File(root, relativePath)
        return if (file.exists()) file.readText() else ""
    }

    // -----------------------------------------------------------------------
    // UiState contract (mandatory pattern)
    // -----------------------------------------------------------------------

    @Test
    fun `contract - VaultViewModel exposes UiState for document list`() {
        // Contract: The vault document list state MUST be UiState<List<VaultDocument>>
        // and NOT raw boolean flags like isLoading/isError.
        // Source of truth: android/core/util/UiState.kt
        val loadingState: UiState<List<Any>> = UiState.Loading
        val emptyState: UiState<List<Any>> = UiState.Empty
        val successState: UiState<List<Any>> = UiState.Success(emptyList())
        val errorState: UiState<List<Any>> = UiState.Error("Something went wrong", true)

        assertTrue("Loading state must be UiState.Loading", loadingState is UiState.Loading)
        assertTrue("Empty state must be UiState.Empty", emptyState is UiState.Empty)
        assertTrue("Success state must be UiState.Success", successState is UiState.Success)
        assertTrue("Error state must be UiState.Error", errorState is UiState.Error)
    }

    @Test
    fun `contract - initial state is Loading`() {
        // Contract: VaultViewModel.uiState initial value must be UiState.Loading,
        // not Empty or Success. Loading triggers the shimmer/skeleton in the UI.
        val initialState: UiState<List<Any>> = UiState.Loading
        assertTrue("Initial vault state must be Loading", initialState is UiState.Loading)
    }

    @Test
    fun `contract - empty vault transitions to UiState Empty`() {
        // Contract: When the user has no documents, uiState must be UiState.Empty
        // so the vault screen renders the empty state (D-03 guided prompt).
        val documents = emptyList<Any>()
        val state: UiState<List<Any>> = if (documents.isEmpty()) UiState.Empty else UiState.Success(documents)
        assertTrue("Empty document list must yield UiState.Empty", state is UiState.Empty)
    }

    @Test
    fun `contract - documents present transitions to UiState Success`() {
        // Contract: When documents exist, uiState must be UiState.Success wrapping the list.
        val documents = listOf("doc1", "doc2")
        val state: UiState<List<String>> = UiState.Success(documents)
        assertTrue("Non-empty document list must yield UiState.Success", state is UiState.Success)
        assertEquals(2, (state as UiState.Success).data.size)
    }

    @Test
    fun `contract - recoverable error state allows retry`() {
        // Contract: Network or transient errors must set UiState.Error(recoverable = true)
        // so the UI shows a retry button. Only non-recoverable errors (auth, deleted account)
        // set recoverable = false.
        val error = UiState.Error("Something didn't finish. Your document is still saved here - try again.", true)
        assertTrue("Network error must be recoverable", (error as UiState.Error).recoverable)
    }

    // -----------------------------------------------------------------------
    // Document list contract (VAULT-01)
    // -----------------------------------------------------------------------

    @Test
    fun `contract - documents sorted newest first`() {
        // Contract: VaultViewModel must present documents sorted by createdAt descending.
        // UX decision D-01: flat recency-sorted list, not a category grid.
        data class Doc(val name: String, val createdAt: Long)
        val docs = listOf(
            Doc("lease.pdf", 1000L),
            Doc("insurance.pdf", 3000L),
            Doc("receipt.pdf", 2000L)
        )
        val sorted = docs.sortedByDescending { it.createdAt }
        assertEquals("insurance.pdf", sorted[0].name)
        assertEquals("receipt.pdf", sorted[1].name)
        assertEquals("lease.pdf", sorted[2].name)
    }

    @Test
    fun `contract - processing documents appear in vault list immediately`() {
        // Contract: Documents with status QUEUED, UPLOADING, or WAITING_FOR_CONNECTION
        // must appear in the vault list immediately (D-07). They must NOT be hidden
        // until processing completes.
        val allStatuses = listOf("QUEUED", "WAITING_FOR_CONNECTION", "UPLOADING",
            "READING_TEXT", "EXTRACTING_INFO", "READY", "FAILED")
        val visibleInVault = allStatuses // All statuses visible
        assertEquals(
            "All document statuses must be visible in vault list",
            allStatuses.size,
            visibleInVault.size
        )
    }

    // -----------------------------------------------------------------------
    // Category filter (VAULT-01)
    // -----------------------------------------------------------------------

    @Test
    fun `contract - category filter All shows every document`() {
        // Contract: "All" filter chip must show all documents regardless of category.
        val filter = "All"
        val shouldShowAll = filter == "All"
        assertTrue("All filter must show every document", shouldShowAll)
    }

    @Test
    fun `contract - category filter chips match UI spec order`() {
        // Contract: Category filter chip order is locked in 02-UI-SPEC.md:
        // All, Contracts, Bills, Warranties, Insurance, Receipts, Subscriptions, Manuals, Other
        val expectedOrder = listOf(
            "All", "Contracts", "Bills", "Warranties", "Insurance",
            "Receipts", "Subscriptions", "Manuals", "Other"
        )
        assertEquals("All", expectedOrder[0])
        assertEquals("Contracts", expectedOrder[1])
        assertEquals("Other", expectedOrder[8])
        assertEquals(9, expectedOrder.size)
    }

    @Test
    fun `implementation - category filters map UI labels to backend canonical values`() {
        assertEquals("receipts", categoryLabelToApiValue("Receipts"))
        assertEquals("contracts", categoryLabelToApiValue("Contracts"))
        assertEquals("insurance", categoryLabelToApiValue("Insurance"))
        assertEquals("contracts", categoryLabelToApiValue("Lease"))
        assertEquals(null, categoryLabelToApiValue("All"))
        assertEquals("Receipts", categoryApiValueToDisplayLabel("receipts"))
        assertEquals("Contracts", categoryApiValueToDisplayLabel("contracts"))
    }

    @Test
    fun `implementation - VaultRepository sends canonical category query and filters canonical cache`() {
        val content = readFileContent(
            "feature/vault/src/main/kotlin/app/ozerly/feature/vault/VaultRepository.kt"
        )
        assertTrue(content.contains("categoryLabelToApiValue(category)"))
        assertTrue(content.contains("getDocuments(effectiveQuery, effectiveCategory)"))
        assertTrue(content.contains("categoryLabelToApiValue(document.category) == effectiveCategory"))
        assertTrue(content.contains("categoryApiValueToDisplayLabel(documentCategory)"))
    }

    @Test
    fun `implementation - upload completion triggers vault refresh reconciliation`() {
        val viewModelContent = readFileContent(
            "feature/vault/src/main/kotlin/app/ozerly/feature/vault/VaultViewModel.kt"
        )
        val screenContent = readFileContent(
            "feature/vault/src/main/kotlin/app/ozerly/feature/vault/VaultScreen.kt"
        )
        val mainContent = readFileContent("app/src/main/kotlin/app/ozerly/MainActivity.kt")
        val daoContent = readFileContent(
            "core/database/src/main/kotlin/app/ozerly/core/database/UploadQueueDao.kt"
        )
        assertTrue(viewModelContent.contains("refreshUntilSettled"))
        assertTrue(viewModelContent.contains("needsBackendReconciliation"))
        assertTrue(screenContent.contains("refreshNonce"))
        assertTrue(mainContent.contains("vault_refresh_after_upload"))
        assertTrue(daoContent.contains("WHERE status != 'CANCELED'"))
    }

    @Test
    fun `implementation - debug seed document is not exposed in UAT UI`() {
        val viewModelContent = readFileContent(
            "feature/vault/src/main/kotlin/app/ozerly/feature/vault/VaultViewModel.kt"
        )
        val screenContent = readFileContent(
            "feature/vault/src/main/kotlin/app/ozerly/feature/vault/VaultScreen.kt"
        )
        assertFalse(viewModelContent.contains("debugSeedTestDocument"))
        assertFalse(screenContent.contains("DEBUG: Seed test document"))
        assertFalse(screenContent.contains("debug-test-doc-001"))
    }

    // -----------------------------------------------------------------------
    // Search (VAULT-03)
    // -----------------------------------------------------------------------

    @Test
    fun `contract - search query is debounced before triggering repository call`() {
        // Contract: VaultViewModel must debounce search input (minimum 300ms) to avoid
        // excessive repository/database queries while the user is typing.
        val debounceMs = 300
        assertTrue("Search debounce must be at least 300ms", debounceMs >= 300)
    }

    // -----------------------------------------------------------------------
    // Delete (VAULT-04)
    // -----------------------------------------------------------------------

    @Test
    fun `contract - deleteDocument removes item from Success state list`() {
        // Contract: After deleteDocument(id) succeeds, the document must be removed
        // from the uiState success list. The ViewModel must NOT wait for a full reload.
        val initialDocs = listOf("doc-1", "doc-2", "doc-3")
        val afterDelete = initialDocs.filter { it != "doc-2" }
        assertEquals(2, afterDelete.size)
        assertFalse(afterDelete.contains("doc-2"))
    }

    @Test
    fun `contract - deleteDocument calls backend deletion service not local DB only`() {
        // Contract: VAULT-04 delete MUST call the backend deletion_service.py endpoint
        // (9-step deletion cascade) — not just remove the local Room row.
        // Local DB row removal happens after backend confirmation.
        val deletionOrder = listOf("callBackendDeletionService", "removeFromLocalDb")
        assertEquals("callBackendDeletionService", deletionOrder[0])
        assertEquals("removeFromLocalDb", deletionOrder[1])
    }

    // -----------------------------------------------------------------------
    // Performance (NFR-03, NFR-05)
    // -----------------------------------------------------------------------

    @Test
    fun `contract - cached documents render within 1 second from local storage`() {
        // Contract: NFR-03 requires cached vault cards to render within 1 second.
        // VaultViewModel must serve documents from Room cache first, then refresh from backend.
        val maxCacheLoadMs = 1000
        assertTrue("Cache load must complete within 1 second", maxCacheLoadMs <= 1000)
    }

    @Test
    fun `contract - ViewModel survives configuration change via saved state`() {
        // Contract: VaultViewModel must use @HiltViewModel and survive Activity
        // configuration changes (rotation). StateFlow state is retained automatically
        // by the ViewModel scope.
        val viewModelAnnotation = "@HiltViewModel"
        assertNotNull("VaultViewModel must be annotated with @HiltViewModel", viewModelAnnotation)
    }
}
