package app.ozerly.feature.ask

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

class AskScreenSourceTest {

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

    private val askScreen: String by lazy {
        readFileContent("feature/ask/src/main/kotlin/app/ozerly/feature/ask/AskScreen.kt")
    }

    private val mainActivity: String by lazy {
        readFileContent("app/src/main/kotlin/app/ozerly/MainActivity.kt")
    }

    @Test
    fun `citation chip preserves full navigation data while label truncates`() {
        val citation = CitationChipData(
            documentId = "doc-cv-full-id",
            documentName = "Ohad_Bitton_AI_Developer_with_a_very_long_filename.pdf",
            pageNumber = 7,
        )

        assertEquals("doc-cv-full-id", citation.documentId)
        assertEquals(7, citation.pageNumber)

        assertTrue(
            "Citation visual truncation must be ellipsis-only",
            askScreen.contains("overflow = TextOverflow.Ellipsis")
        )
        assertTrue(
            "Citation tap must navigate with full documentId and pageNumber",
            askScreen.contains("onCitationTap(citation.documentId, citation.pageNumber)")
        )
    }

    @Test
    fun `suggestion and starter chips use FlowRow not horizontalScroll`() {
        assertTrue(
            "AskScreen must use FlowRow for wrapping chip rows (Phase 3 follow-up)",
            askScreen.contains("FlowRow(")
        )
        assertFalse(
            "AskScreen must not horizontalScroll suggestion/starter chips (they clip on narrow phones)",
            askScreen.contains("horizontalScroll(")
        )
    }

    @Test
    fun `answer text uses explicit start alignment for readable paragraphs`() {
        assertTrue(
            "Answer Text must declare textAlign = TextAlign.Start so RTL devices do not mirror it",
            askScreen.contains("textAlign = TextAlign.Start")
        )
    }

    @Test
    fun `confidence label is suppressed when backend returns none`() {
        assertTrue(
            "Confidence Text must be guarded by a check that confidenceLevel != \"none\"",
            askScreen.contains("response.confidenceLevel != \"none\"")
        )
    }

    @Test
    fun `MainActivity pins layout direction to LTR`() {
        assertTrue(
            "MainActivity must wrap NavHost in a LocalLayoutDirection.Ltr override",
            mainActivity.contains("LocalLayoutDirection provides LayoutDirection.Ltr")
        )
    }
}
