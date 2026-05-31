package app.ozerly

import android.app.PendingIntent
import android.content.Intent
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import app.ozerly.feature.proactive.FcmTokenRegistrar
import com.google.firebase.auth.FirebaseAuth
import com.google.firebase.messaging.FirebaseMessagingService
import com.google.firebase.messaging.RemoteMessage
import dagger.hilt.android.AndroidEntryPoint
import javax.inject.Inject
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.launch

@AndroidEntryPoint
class OzerlyMessagingService : FirebaseMessagingService() {

    @Inject
    lateinit var tokenRegistrar: FcmTokenRegistrar

    private val serviceScope = CoroutineScope(SupervisorJob() + Dispatchers.IO)

    override fun onNewToken(token: String) {
        // Only register a rotated token for a real (non-anonymous) user — the
        // backend users row is created during the SessionViewModel readiness gate.
        val user = FirebaseAuth.getInstance().currentUser
        if (user == null || user.isAnonymous) return
        serviceScope.launch {
            runCatching { tokenRegistrar.registerWithToken(token) }
        }
    }

    override fun onMessageReceived(message: RemoteMessage) {
        val deepLink = message.data["deep_link"].orEmpty()
        val channelId = message.data["channel_id"]?.ifBlank { "ozerly_reminders" } ?: "ozerly_reminders"
        val title = message.notification?.title ?: message.data["title"] ?: "Ozerly"
        val body = message.notification?.body ?: message.data["body"] ?: "A document reminder is ready."
        val intent = Intent(Intent.ACTION_VIEW).apply {
            setPackage(packageName)
            data = android.net.Uri.parse(deepLink.ifBlank { "ozerly://vault" })
            flags = Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP
        }
        val pendingIntent = PendingIntent.getActivity(
            this,
            message.messageId?.hashCode() ?: System.currentTimeMillis().toInt(),
            intent,
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )
        val notification = NotificationCompat.Builder(this, channelId)
            .setSmallIcon(R.drawable.ic_notification)
            .setContentTitle(title)
            .setContentText(body)
            .setStyle(NotificationCompat.BigTextStyle().bigText(body))
            .setAutoCancel(true)
            .setContentIntent(pendingIntent)
            .build()

        runCatching {
            NotificationManagerCompat.from(this)
                .notify(message.messageId?.hashCode() ?: System.currentTimeMillis().toInt(), notification)
        }
    }
}
