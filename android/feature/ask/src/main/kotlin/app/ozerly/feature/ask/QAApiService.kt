package app.ozerly.feature.ask

import retrofit2.http.Body
import retrofit2.http.POST

/**
 * Retrofit interface for POST /api/v1/qa/ask.
 *
 * Authentication is handled by AuthInterceptor on the shared OkHttpClient.
 */
interface QAApiService {

    @POST("api/v1/qa/ask")
    suspend fun ask(@Body request: QARequest): QAApiResponse
}
