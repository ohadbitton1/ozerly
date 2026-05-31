package app.ozerly.feature.proactive

import retrofit2.http.Body
import retrofit2.http.POST

interface ActionsApiService {
    @POST("api/v1/actions/draft")
    suspend fun draft(@Body body: DraftActionRequest): ActionApiResponse

    @POST("api/v1/actions/calendar")
    suspend fun calendar(@Body body: CalendarActionRequest): ActionApiResponse

    @POST("api/v1/actions/save")
    suspend fun save(@Body body: SaveDraftRequest): SaveDraftApiResponse
}
