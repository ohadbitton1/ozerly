package app.ozerly.feature.proactive

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import retrofit2.http.Body
import retrofit2.http.POST

interface NotificationsApiService {
    @POST("api/v1/devices")
    suspend fun registerFcmToken(@Body body: RegisterFcmTokenRequest)
}

@Serializable
data class RegisterFcmTokenRequest(
    @SerialName("fcm_token") val fcmToken: String,
    val os: String = "android",
    @SerialName("app_version") val appVersion: String? = null,
    @SerialName("notification_permission_granted") val notificationPermissionGranted: Boolean = false,
    val timezone: String? = null,
)
