package app.ozerly.feature.ask

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

/**
 * API request/response models for the grounded Q&A endpoint.
 *
 * JSON fields use snake_case to match the backend API contract.
 */
@Serializable
data class QARequest(
    val query: String,
    @SerialName("scoped_document_id") val scopedDocumentId: String? = null,
    @SerialName("prior_turns") val priorTurns: List<PriorTurn> = emptyList(),
    @SerialName("document_category") val documentCategory: String = "default",
)

@Serializable
data class PriorTurn(
    val role: String,
    val content: String,
)

@Serializable
data class CitationChipData(
    @SerialName("document_id") val documentId: String,
    @SerialName("document_name") val documentName: String,
    @SerialName("page_number") val pageNumber: Int,
)

@Serializable
data class QAResponse(
    @SerialName("answer_text") val answerText: String,
    val citations: List<CitationChipData>,
    @SerialName("confidence_level") val confidenceLevel: String,
    @SerialName("warning_state") val warningState: String,
    @SerialName("ocr_confidence_min") val ocrConfidenceMin: Double,
    @SerialName("from_cache") val fromCache: Boolean = false,
    @SerialName("follow_up_suggestions") val followUpSuggestions: List<String> = emptyList(),
    @SerialName("session_id") val sessionId: String,
    // Phase 3 follow-up: discriminates success vs no_result vs partial_result vs
    // technical_unavailable. Defaults to "success" so older cached payloads keep
    // working with the new UI.
    @SerialName("response_state") val responseState: String = "success",
)

@Serializable
data class QAApiResponse(
    val data: QAResponse,
    val meta: Map<String, String> = emptyMap(),
)

data class ScopedDocument(
    val id: String,
    val displayName: String,
)

/**
 * ViewModel-only thread state for the Ask tab.
 *
 * Conversation history is not persisted on the server in Phase 3.
 */
sealed class QaMessageUiState {
    data class UserQuestion(val text: String) : QaMessageUiState()

    data class Answer(
        val response: QAResponse,
        val confidenceLabel: String = response.toConfidenceLabel(),
    ) : QaMessageUiState()

    data class Error(
        val message: String = "Answers aren't available right now. Your vault is still here.",
        val isLlmUnavailable: Boolean = true,
        val recoverable: Boolean = true,
    ) : QaMessageUiState()

    data class NoResult(
        val suggestedDocumentType: String? = null,
    ) : QaMessageUiState()
}

/**
 * Confidence label mapping. The backend now returns `"none"` for no-result
 * responses; we surface that as an empty string so the UI suppresses the label.
 */
fun toConfidenceLabel(confidenceLevel: String): String = when (confidenceLevel) {
    "high" -> "High confidence"
    "medium" -> "Medium confidence - verify key details"
    "low" -> "Low confidence - check source"
    "none" -> ""
    else -> "Medium confidence - verify key details"
}

fun QAResponse.toConfidenceLabel(): String = toConfidenceLabel(confidenceLevel)

/**
 * True when the backend signaled no_result. Falls back to a structural check on
 * `confidenceLevel == "none"` for older payloads (e.g. cached pre-v2 responses)
 * that did not include `response_state`.
 */
fun QAResponse.isNoResult(): Boolean =
    responseState == "no_result" || (citations.isEmpty() && confidenceLevel == "none")

/**
 * True when the backend signaled that the LLM/Redis/Qdrant pipeline is
 * temporarily unavailable. Surfaces the calm "Answers aren't available right
 * now" card on Android.
 */
fun QAResponse.isLlmUnavailable(): Boolean = responseState == "technical_unavailable"
