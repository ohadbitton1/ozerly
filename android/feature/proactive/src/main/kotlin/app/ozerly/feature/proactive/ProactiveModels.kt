package app.ozerly.feature.proactive

import app.ozerly.core.database.entities.ObligationEntity
import java.time.LocalDate
import java.time.format.DateTimeFormatter
import java.util.Locale
import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

@Serializable
data class ObligationCardDto(
    @SerialName("obligation_id") val obligationId: String,
    @SerialName("document_id") val documentId: String,
    @SerialName("document_name") val documentName: String,
    @SerialName("obligation_type") val obligationType: String,
    @SerialName("action_prompt") val actionPrompt: String,
    @SerialName("rule_explanation") val ruleExplanation: String,
    @SerialName("calculated_deadline") val calculatedDeadline: String? = null,
    @SerialName("display_date") val displayDate: String,
    val confidence: String,
    @SerialName("source_field_name") val sourceFieldName: String,
    @SerialName("source_page_number") val sourcePageNumber: Int? = null,
)

@Serializable
data class DashboardResponseData(
    val hero: ObligationCardDto? = null,
    val upcoming: List<ObligationCardDto> = emptyList(),
    @SerialName("user_has_seen_first_item") val userHasSeenFirstItem: Boolean = false,
)

@Serializable
data class DashboardApiResponse(
    val data: DashboardResponseData,
    val meta: Map<String, String> = emptyMap(),
)

@Serializable
data class CitationDto(
    @SerialName("chunk_id") val chunkId: String,
    @SerialName("document_id") val documentId: String,
    @SerialName("document_name") val documentName: String,
    @SerialName("page_number") val pageNumber: Int,
)

@Serializable
data class CalendarEventDto(
    val title: String,
    @SerialName("begin_time_ms") val beginTimeMs: Long,
    val description: String,
)

@Serializable
data class ActionGenerationResponseData(
    @SerialName("action_type") val actionType: String,
    @SerialName("response_state") val responseState: String,
    @SerialName("draft_text") val draftText: String? = null,
    @SerialName("calendar_event") val calendarEvent: CalendarEventDto? = null,
    val citations: List<CitationDto> = emptyList(),
    @SerialName("source_document_id") val sourceDocumentId: String? = null,
    @SerialName("source_document_name") val sourceDocumentName: String? = null,
    @SerialName("refusal_reason") val refusalReason: String? = null,
)

@Serializable
data class ActionApiResponse(
    val data: ActionGenerationResponseData,
    val meta: Map<String, String> = emptyMap(),
)

@Serializable
data class DraftActionRequest(
    @SerialName("document_id") val documentId: String,
    @SerialName("obligation_id") val obligationId: String? = null,
    @SerialName("action_type") val actionType: String,
)

@Serializable
data class CalendarActionRequest(
    @SerialName("document_id") val documentId: String,
    @SerialName("obligation_id") val obligationId: String? = null,
)

@Serializable
data class SaveDraftRequest(
    @SerialName("document_id") val documentId: String,
    @SerialName("obligation_id") val obligationId: String,
    @SerialName("action_type") val actionType: String,
    @SerialName("generated_text") val generatedText: String,
)

@Serializable
data class SavedDraftData(
    @SerialName("draft_id") val draftId: String,
    @SerialName("action_type") val actionType: String,
    @SerialName("document_id") val documentId: String,
    @SerialName("obligation_id") val obligationId: String,
    @SerialName("created_at") val createdAt: String,
)

@Serializable
data class SaveDraftApiResponse(
    val data: SavedDraftData,
    val meta: Map<String, String> = emptyMap(),
)

data class ObligationCardUiModel(
    val obligationId: String,
    val documentId: String,
    val documentName: String,
    val obligationType: String,
    val actionPrompt: String,
    val ruleExplanation: String,
    val displayDateLabel: String,
    val confidence: String,
    val sourceFieldName: String,
    val sourcePageNumber: Int?,
    val isUncertain: Boolean,
)

data class DashboardUiModel(
    val hero: ObligationCardUiModel?,
    val upcoming: List<ObligationCardUiModel>,
    val userHasSeenFirstItem: Boolean,
    val isFromCache: Boolean = false,
    val isStale: Boolean = false,
)

fun ObligationCardDto.toEntity(
    userId: String,
    fetchedAt: String,
    urgencyRank: Float = 0f,
): ObligationEntity = ObligationEntity(
    obligationId = obligationId,
    userId = userId,
    documentId = documentId,
    documentName = documentName,
    obligationType = obligationType,
    actionPrompt = actionPrompt,
    ruleExplanation = ruleExplanation,
    calculatedDeadline = calculatedDeadline,
    displayDate = displayDate,
    confidence = confidence,
    sourceFieldName = sourceFieldName,
    sourcePageNumber = sourcePageNumber,
    urgencyRank = urgencyRank,
    isDismissed = false,
    fetchedAt = fetchedAt,
)

fun ObligationEntity.toUiModel(): ObligationCardUiModel = ObligationCardUiModel(
    obligationId = obligationId,
    documentId = documentId,
    documentName = documentName,
    obligationType = obligationType,
    actionPrompt = actionPrompt,
    ruleExplanation = ruleExplanation,
    displayDateLabel = formatDisplayDate(displayDate),
    confidence = confidence,
    sourceFieldName = sourceFieldName,
    sourcePageNumber = sourcePageNumber,
    isUncertain = confidence == "uncertain",
)

fun formatDisplayDate(displayDate: String?): String {
    if (displayDate.isNullOrBlank()) return ""
    return runCatching {
        LocalDate.parse(displayDate).format(DISPLAY_DATE_FORMATTER)
    }.getOrDefault("")
}

private val DISPLAY_DATE_FORMATTER: DateTimeFormatter =
    DateTimeFormatter.ofPattern("MMMM d", Locale.US)
