package app.ozerly.core.network

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import okhttp3.RequestBody
import retrofit2.Response
import retrofit2.http.Body
import retrofit2.http.GET
import retrofit2.http.Header
import retrofit2.http.POST
import retrofit2.http.PUT
import retrofit2.http.Path
import retrofit2.http.Url

/**
 * Retrofit API service for the document upload pipeline.
 *
 * Authentication is injected automatically by [AuthInterceptor] — do NOT add auth params.
 * NEVER send user_id in any request body — it is derived from the JWT server-side (T-02-28).
 *
 * Upload flow:
 *   1. POST /api/v1/documents/upload-session  → signed URL + document_id
 *   2. PUT <signed_url>                       → raw bytes direct to GCS (no auth header)
 *   3. POST /api/v1/documents/{id}/upload-complete → backend triggers OCR/extraction pipeline
 */
interface DocumentUploadApiService {

    /**
     * Create an upload session. Returns a signed GCS URL and the backend document_id.
     *
     * The worker calls this first. The [CreateUploadSessionResponse.signedUrl] is used
     * for the direct PUT; [CreateUploadSessionResponse.documentId] is persisted in the
     * upload queue row and later used to poll/observe processing status.
     */
    @POST("api/v1/documents/upload-session")
    suspend fun createUploadSession(
        @Body request: CreateUploadSessionRequest
    ): UploadApiResponse<CreateUploadSessionResponse>

    /**
     * Upload raw file bytes directly to the GCS signed URL.
     *
     * Uses @Url so Retrofit sends to the absolute signed URL instead of the base URL.
     * [AuthInterceptor.SKIP_AUTH_HEADER] prevents the Firebase token from being sent
     * to GCS/local signed upload URLs (T-02-28 — only Ozerly backend endpoints receive
     * the JWT).
     */
    @PUT
    suspend fun putFileToSignedUrl(
        @Url signedUrl: String,
        @Header(AuthInterceptor.SKIP_AUTH_HEADER) skipAuth: String = "true",
        @Header("Content-Type") contentType: String,
        @Body body: RequestBody
    ): Response<Unit>

    /**
     * Notify the backend that the file bytes have been uploaded to GCS.
     *
     * The backend verifies the GCS object exists and triggers the OCR/classification/
     * extraction pipeline via Cloud Tasks. Document status transitions:
     *   UPLOADING → READING_TEXT → EXTRACTING_INFO → READY (or FAILED)
     */
    @POST("api/v1/documents/{document_id}/upload-complete")
    suspend fun uploadComplete(
        @Path("document_id") documentId: String,
        @Body request: DocumentUploadCompleteRequest
    ): UploadApiResponse<UploadCompleteResponse>

    @GET("api/v1/documents/{document_id}/status")
    suspend fun getDocumentStatus(
        @Path("document_id") documentId: String
    ): UploadApiResponse<DocumentStatusResponse>
}

// ---------------------------------------------------------------------------
// Request / response data classes
// ---------------------------------------------------------------------------

/**
 * Request body for POST /api/v1/documents/upload-session.
 *
 * NEVER include user_id — it is derived from the JWT server-side (T-02-28).
 */
@Serializable
data class CreateUploadSessionRequest(
    @SerialName("content_type") val contentType: String,
    @SerialName("display_name") val displayName: String,
    @SerialName("file_size_bytes") val fileSizeBytes: Long,
    /** Optional document category hint — backend may use it to seed classification. */
    @SerialName("hint_category") val hintCategory: String? = null
)

@Serializable
data class UploadApiResponse<T>(
    val data: T,
    val meta: Map<String, String> = emptyMap()
)

/**
 * Response from POST /api/v1/documents/upload-session.
 */
@Serializable
data class CreateUploadSessionResponse(
    /** Backend-assigned UUID for this document — store in upload_queue.document_id. */
    @SerialName("document_id") val documentId: String,
    /** Time-limited signed GCS URL for the PUT upload step. */
    @SerialName("signed_url") val signedUrl: String
)

@Serializable
data class DocumentUploadCompleteRequest(
    @SerialName("gcs_path") val gcsPath: String
)

/**
 * Response from POST /api/v1/documents/{id}/upload-complete.
 */
@Serializable
data class UploadCompleteResponse(
    @SerialName("document_id") val documentId: String,
    @SerialName("processing_status") val processingStatus: String
)

@Serializable
data class DocumentStatusResponse(
    @SerialName("document_id") val documentId: String,
    @SerialName("processing_status") val processingStatus: String,
    @SerialName("status_detail") val statusDetail: String? = null,
    @SerialName("updated_at") val updatedAt: String
)
