package app.ozerly.feature.proactive

import kotlinx.serialization.encodeToString
import kotlinx.serialization.json.Json
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class RegisterFcmTokenRequestTest {

    private val json = Json { encodeDefaults = true }

    @Test
    fun `serializes to backend contract field names`() {
        val request = RegisterFcmTokenRequest(
            fcmToken = "token-1234567890",
            notificationPermissionGranted = true,
            timezone = "Asia/Jerusalem",
        )
        val encoded = json.encodeToString(request)

        assertTrue("fcm_token field missing", encoded.contains("\"fcm_token\""))
        assertTrue("os field missing", encoded.contains("\"os\""))
        assertTrue("notification_permission_granted field missing", encoded.contains("\"notification_permission_granted\""))
        assertTrue("timezone field missing", encoded.contains("\"timezone\""))
        assertFalse("old 'platform' field still present", encoded.contains("\"platform\""))
        assertFalse("bare 'token' key still present", encoded.contains("\"token\":"))
    }
}
