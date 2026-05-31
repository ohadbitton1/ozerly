package app.ozerly.feature.proactive

import kotlinx.serialization.encodeToString
import kotlinx.serialization.json.Json
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class SaveDraftRequestTest {

    private val json = Json { encodeDefaults = true }

    @Test
    fun `serializes to backend contract field names`() {
        val request = SaveDraftRequest(
            documentId = "doc-123",
            obligationId = "obl-456",
            actionType = "calendar",
            generatedText = "Give notice by July 3.",
        )
        val encoded = json.encodeToString(request)

        assertTrue("document_id field missing", encoded.contains("\"document_id\""))
        assertTrue("obligation_id field missing", encoded.contains("\"obligation_id\""))
        assertTrue("action_type field missing", encoded.contains("\"action_type\""))
        assertTrue("generated_text field missing", encoded.contains("\"generated_text\""))
        assertFalse("camelCase documentId leaked", encoded.contains("\"documentId\""))
        assertFalse("camelCase generatedText leaked", encoded.contains("\"generatedText\""))
    }
}
