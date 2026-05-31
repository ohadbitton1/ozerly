package app.ozerly.core.network

import retrofit2.http.DELETE
import retrofit2.http.GET
import retrofit2.http.Path
import retrofit2.http.Query

/**
 * Retrofit API service for document list, detail, delete, and export endpoints.
 *
 * Authentication is injected automatically by AuthInterceptor — do NOT add auth params here.
 * Query params match the backend API contract: query, document_category, processing_status.
 *
 * Source: T-02-22 (use existing AuthInterceptor; do not add user_id DTO fields).
 * T-02-32: Delete endpoint — backend owns UID scoping and deletion cascade.
 * T-02-33: Export endpoint — backend generates ZIP for authenticated user only.
 */
interface DocumentApiService {

    /**
     * Fetch vault document list with optional search, category, and status filters.
     *
     * @param query Optional keyword/natural-language search string (VAULT-03).
     * @param documentCategory Optional category filter matching backend enum values
     *   (Contracts, Bills, Warranties, Insurance, Receipts, Subscriptions, Manuals, Other).
     * @param processingStatus Optional status filter (QUEUED, UPLOADING, READING_TEXT,
     *   EXTRACTING_INFO, READY, FAILED, WAITING_FOR_CONNECTION).
     */
    @GET("api/v1/documents")
    suspend fun getDocuments(
        @Query("query") query: String? = null,
        @Query("document_category") documentCategory: String? = null,
        @Query("processing_status") processingStatus: String? = null
    ): DocumentListResponse

    /**
     * Fetch a single document with full extracted field detail.
     *
     * @param documentId Backend document UUID.
     */
    @GET("api/v1/documents/{document_id}")
    suspend fun getDocument(
        @Path("document_id") documentId: String
    ): DocumentDetailApiResponse

    /**
     * Delete a document by ID.
     *
     * Backend enforces UID scoping and runs the 9-step deletion cascade
     * (deletion_service.py). The Android client never deletes only the local DB row.
     *
     * T-02-32: Backend owns per-user authorization; Android just calls this endpoint.
     * Returns [DeleteDocumentResponse] with audit_id for confirmation.
     *
     * @param documentId Backend document UUID.
     */
    @DELETE("api/v1/documents/{document_id}")
    suspend fun deleteDocument(
        @Path("document_id") documentId: String
    ): DeleteDocumentApiResponse

    /**
     * Export a single document as a ZIP archive.
     *
     * Backend generates the ZIP for the authenticated user (T-02-33).
     * ZIP contains source files + structured JSON entity data (D-13).
     *
     * @param documentId Backend document UUID.
     */
    @GET("api/v1/documents/{document_id}/export")
    suspend fun exportDocument(
        @Path("document_id") documentId: String
    ): ByteArray

    /**
     * Export the full vault as a ZIP archive.
     *
     * Backend generates the ZIP for the authenticated user (T-02-33).
     * ZIP contains all source files + structured JSON entity data.
     */
    @GET("api/v1/documents/export")
    suspend fun exportVault(): ByteArray

    /**
     * Initiate a document replacement.
     *
     * Replace flow: client calls this endpoint to get a new signed upload URL for
     * the replacement file. Backend preserves document identity (T-02-31).
     * After uploading to the signed URL, call upload-complete as in the initial flow.
     *
     * @param documentId Backend document UUID to replace.
     */
    @GET("api/v1/documents/{document_id}/replace-session")
    suspend fun replaceDocument(
        @Path("document_id") documentId: String
    ): ReplaceDocumentResponse
}
