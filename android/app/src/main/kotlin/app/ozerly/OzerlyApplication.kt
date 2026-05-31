package app.ozerly

import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.Application
import android.os.Build
import androidx.hilt.work.HiltWorkerFactory
import androidx.work.Configuration
import dagger.hilt.android.HiltAndroidApp
import javax.inject.Inject

@HiltAndroidApp
class OzerlyApplication : Application(), Configuration.Provider {

    @Inject
    lateinit var workerFactory: HiltWorkerFactory

    override val workManagerConfiguration: Configuration
        get() = Configuration.Builder()
            .setWorkerFactory(workerFactory)
            .build()

    override fun onCreate() {
        super.onCreate()
        registerNotificationChannels()
    }

    private fun registerNotificationChannels() {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.O) return
        val notificationManager = getSystemService(NotificationManager::class.java)
        notificationManager.createNotificationChannel(
            NotificationChannel(
                "ozerly_processing",
                "Document processing",
                NotificationManager.IMPORTANCE_DEFAULT,
            ).apply {
                description = "Notifications for when your uploaded documents finish processing."
            }
        )
        notificationManager.createNotificationChannel(
            NotificationChannel(
                "ozerly_reminders",
                "Reminders",
                NotificationManager.IMPORTANCE_DEFAULT,
            ).apply {
                description = "30-day and 7-day reminders for upcoming deadlines from your documents."
            }
        )
        notificationManager.createNotificationChannel(
            NotificationChannel(
                "ozerly_reminders_urgent",
                "Urgent reminders",
                NotificationManager.IMPORTANCE_HIGH,
            ).apply {
                description = "Last-call reminders the day before a deadline."
            }
        )
    }
}
