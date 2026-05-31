package app.ozerly.core.network

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.JsonElement

/**
 * Network DTOs for document list and detail API responses.
 *
 * All field names use snake_case with @SerialName to map to backend JSON.
 * Do NOT add user_id or auth fields here — AuthInterceptor injects the Firebase token.
 * Source: T-02-22 (Spoofing mitigation — no user_id DTO fields in requests).
 */
@Serializable
data class DocumentNetworkModel(
    @SerialName("document_id") val documentId: String,
    @SerialName("display_name") val displayName: String,
    @SerialName("document_category") val documentCategory: String? = null,
    @SerialName("processing_status") val processingStatus: String,
    @SerialName("updated_at") val updatedAt: String,
    @SerialName("field_confidence_summary") val fieldConfidenceSummary: Float? = null
)

@Serializable
data class DocumentListResponse(
    @SerialName("data") val documents: List<DocumentNetworkModel>,
    @SerialName("meta") val meta: Map<String, JsonElement> = emptyMap()
)

@Serializable
data class DocumentDetailApiResponse(
    @SerialName("data") val data: DocumentDetailResponse
)

@Serializable
data class DocumentDetailResponse(
    @SerialName("document_id") val documentId: String,
    @SerialName("display_name") val displayName: String,
    @SerialName("original_filename") val originalFilename: String? = null,
    @SerialName("content_type") val contentType: String? = null,
    @SerialName("file_extension") val fileExtension: String? = null,
    @SerialName("document_category") val documentCategory: String? = null,
    @SerialName("processing_status") val processingStatus: String,
    @SerialName("updated_at") val updatedAt: String,
    @SerialName("original_download_url") val originalDownloadUrl: String? = null,
    @SerialName("no_fields_reason") val noFieldsReason: String? = null,
    @SerialName("chunk_count") val chunkCount: Int = 0,
    @SerialName("text_available") val textAvailable: Boolean = false,
    @SerialName("field_confidence_summary") val fieldConfidenceSummary: JsonElement? = null,
    @SerialName("extracted_fields") val extractedFields: List<ExtractedFieldNetwork>? = null,
    @SerialName("pages") val pages: List<DocumentPageNetwork> = emptyList()
)

@Serializable
data class ExtractedFieldNetwork(
    @SerialName("field_name") val fieldName: String,
    @SerialName("field_value") val fieldValue: String,
    @SerialName("confidence_score") val confidenceScore: Float
)

/**
 * Per-page OCR text fallback for the Original tab — populated whenever the
 * backend has indexed chunk text for the document. The Android Original tab
 * renders the cited page's text when no signed download URL is available
 * (Issue A — UAT follow-up).
 */
@Serializable
data class DocumentPageNetwork(
    @SerialName("page_number") val pageNumber: Int,
    @SerialName("text") val text: String
)

/**
 * Response from DELETE /api/v1/documents/{document_id}.
 *
 * [auditId] is returned by the backend deletion cascade (DeletionAuditLog).
 * T-02-32: Backend owns UID scoping; client only receives confirmation.
 */
@Serializable
data class DeleteDocumentResponse(
    @SerialName("audit_id") val auditId: String? = null,
    @SerialName("document_id") val documentId: String
)

@Serializable
data class DeleteDocumentApiResponse(
    @SerialName("data") val data: DeleteDocumentResponse
)

/**
 * Response from GET /api/v1/documents/{document_id}/replace-session.
 *
 * Returns a signed upload URL for the replacement file (T-02-31).
 * Backend preserves document identity until replacement processing succeeds.
 */
@Serializable
data class ReplaceDocumentResponse(
    @SerialName("document_id") val documentId: String,
    @SerialName("upload_url") val uploadUrl: String,
    @SerialName("upload_session_id") val uploadSessionId: String
)
