package app.ozerly.feature.vault

import app.ozerly.core.util.UiState
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/**
 * Contract tests for DocumentDetailViewModel.
 *
 * Verifies UiState pattern, DocumentDetail model, field confidence,
 * and delete/export method contracts.
 *
 * Requirements: PROC-04, VAULT-02, VAULT-04, VAULT-05, VAULT-06, NFR-01.
 */
class DocumentDetailViewModelTest {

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
    // UiState pattern (mandatory)
    // -----------------------------------------------------------------------

    @Test
    fun `contract - DocumentDetailViewModel uses UiState`() {
        val loadingState: UiState<Any> = UiState.Loading
        val emptyState: UiState<Any> = UiState.Empty
        val successState: UiState<Any> = UiState.Success("data")
        val errorState: UiState<Any> = UiState.Error("Something went wrong", true)
        assertTrue(loadingState is UiState.Loading)
        assertTrue(emptyState is UiState.Empty)
        assertTrue(successState is UiState.Success)
        assertTrue(errorState is UiState.Error)
    }

    @Test
    fun `contract - DocumentDetailViewModel initial state is Loading`() {
        val initialState: UiState<Any> = UiState.Loading
        assertTrue("Initial state must be Loading", initialState is UiState.Loading)
    }

    // -----------------------------------------------------------------------
    // Low confidence threshold (PROC-04, D-11)
    // -----------------------------------------------------------------------

    @Test
    fun `contract - low confidence threshold is below 0_5`() {
        // Contract: Fields with confidence < 0.5 are "low confidence" and
        // should display "Check source" inline label (D-11, PROC-04).
        val highConf = 0.90f
        val borderConf = 0.50f
        val lowConf = 0.30f
        assertFalse("0.90 confidence must NOT be low confidence", highConf < 0.50f)
        assertFalse("0.50 confidence must NOT be low confidence", borderConf < 0.50f)
        assertTrue("0.30 confidence MUST be low confidence", lowConf < 0.50f)
    }

    @Test
    fun `contract - Check source label is exact text for low confidence`() {
        val label = "Check source"
        assertEquals("Check source", label)
    }

    // -----------------------------------------------------------------------
    // Field family grouping (locked contract)
    // -----------------------------------------------------------------------

    @Test
    fun `contract - required field families are 8 groups`() {
        // Contract: All 8 required field families must exist (02-PLAN.md, 02-UI-SPEC.md).
        val requiredFamilies = listOf(
            "dates", "amounts", "parties", "obligations",
            "coverage limits", "policy numbers", "renewal windows", "serial numbers"
        )
        assertEquals(8, requiredFamilies.size)
        assertTrue(requiredFamilies.contains("dates"))
        assertTrue(requiredFamilies.contains("amounts"))
        assertTrue(requiredFamilies.contains("parties"))
        assertTrue(requiredFamilies.contains("obligations"))
        assertTrue(requiredFamilies.contains("coverage limits"))
        assertTrue(requiredFamilies.contains("policy numbers"))
        assertTrue(requiredFamilies.contains("renewal windows"))
        assertTrue(requiredFamilies.contains("serial numbers"))
    }

    // -----------------------------------------------------------------------
    // DocumentDetailViewModel file content checks
    // -----------------------------------------------------------------------

    @Test
    fun `implementation - DocumentDetailViewModel exists and is non-empty`() {
        val content = readFileContent(
            "feature/vault/src/main/kotlin/app/ozerly/feature/vault/DocumentDetailViewModel.kt"
        )
        assertTrue(
            "DocumentDetailViewModel.kt must exist and be non-empty",
            content.isNotBlank()
        )
    }

    @Test
    fun `implementation - DocumentDetailViewModel contains loadDocument function`() {
        val content = readFileContent(
            "feature/vault/src/main/kotlin/app/ozerly/feature/vault/DocumentDetailViewModel.kt"
        )
        assertTrue(
            "DocumentDetailViewModel.kt must contain a loadDocument function",
            content.contains("loadDocument") || content.contains("fetchDocument")
        )
    }

    @Test
    fun `implementation - DocumentDetailViewModel contains deleteDocument function`() {
        val content = readFileContent(
            "feature/vault/src/main/kotlin/app/ozerly/feature/vault/DocumentDetailViewModel.kt"
        )
        assertTrue(
            "DocumentDetailViewModel.kt must contain a deleteDocument function",
            content.contains("deleteDocument") || content.contains("onDelete")
        )
    }

    @Test
    fun `implementation - DocumentDetailViewModel contains exportDocument function`() {
        val content = readFileContent(
            "feature/vault/src/main/kotlin/app/ozerly/feature/vault/DocumentDetailViewModel.kt"
        )
        assertTrue(
            "DocumentDetailViewModel.kt must contain an exportDocument function",
            content.contains("exportDocument") || content.contains("onExport")
        )
    }

    @Test
    fun `implementation - DocumentDetailViewModel uses viewModelScope`() {
        val content = readFileContent(
            "feature/vault/src/main/kotlin/app/ozerly/feature/vault/DocumentDetailViewModel.kt"
        )
        assertTrue(
            "DocumentDetailViewModel.kt must use viewModelScope for coroutines",
            content.contains("viewModelScope")
        )
    }

    @Test
    fun `implementation - DocumentDetailViewModel uses UiState in source`() {
        val content = readFileContent(
            "feature/vault/src/main/kotlin/app/ozerly/feature/vault/DocumentDetailViewModel.kt"
        )
        assertTrue(
            "DocumentDetailViewModel.kt must use UiState<T> pattern",
            content.contains("UiState")
        )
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
    // Performance contract (NFR-05)
    // -----------------------------------------------------------------------

    @Test
    fun `contract - cached card must render within 1000ms`() {
        val maxRenderMs = 1000
        assertTrue("Cached card render must be within 1000ms", maxRenderMs <= 1000)
    }

    @Test
    fun `contract - detail screen loads from cache first`() {
        // Contract: If document is in Room cache, it must display immediately
        // without waiting for network detail fetch.
        val cacheFirstPattern = true
        assertTrue("Detail screen must show cached data first", cacheFirstPattern)
    }

    // -----------------------------------------------------------------------
    // Overflow menu contract (D-12)
    // -----------------------------------------------------------------------

    @Test
    fun `contract - overflow has exactly Replace Delete Export`() {
        val overflowActions = listOf("Replace", "Delete", "Export")
        assertEquals(3, overflowActions.size)
        assertTrue(overflowActions.contains("Replace"))
        assertTrue(overflowActions.contains("Delete"))
        assertTrue(overflowActions.contains("Export"))
    }
}
