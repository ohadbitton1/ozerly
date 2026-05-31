package app.ozerly.feature.proactive

import retrofit2.http.GET
import retrofit2.http.POST
import retrofit2.http.Path

interface ProactiveApiService {
    @GET("api/v1/proactive/dashboard")
    suspend fun getDashboard(): DashboardApiResponse

    @POST("api/v1/proactive/obligations/{obligation_id}/dismiss")
    suspend fun dismiss(@Path("obligation_id") obligationId: String)

    @POST("api/v1/proactive/obligations/{obligation_id}/seen")
    suspend fun markSeen(@Path("obligation_id") obligationId: String)
}
