package app.ozerly.feature.proactive

import android.content.Context
import androidx.core.app.NotificationManagerCompat
import com.google.firebase.messaging.FirebaseMessaging
import dagger.hilt.android.qualifiers.ApplicationContext
import java.util.TimeZone
import javax.inject.Inject
import kotlinx.coroutines.tasks.await

class FcmTokenRegistrar @Inject constructor(
    @ApplicationContext private val context: Context,
    private val api: NotificationsApiService,
) {
    suspend fun registerCurrentToken() {
        registerWithToken(FirebaseMessaging.getInstance().token.await())
    }

    suspend fun registerWithToken(token: String) {
        if (token.isBlank()) return
        val granted = NotificationManagerCompat.from(context).areNotificationsEnabled()
        api.registerFcmToken(
            RegisterFcmTokenRequest(
                fcmToken = token,
                notificationPermissionGranted = granted,
                timezone = TimeZone.getDefault().id,
            ),
        )
    }
}
