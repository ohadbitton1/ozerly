package app.ozerly.feature.proactive

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.provider.CalendarContract

object IntentBuilders {
    fun calendar(title: String, beginTimeMs: Long, description: String): Intent =
        Intent(Intent.ACTION_INSERT, CalendarContract.Events.CONTENT_URI).apply {
            putExtra(CalendarContract.Events.TITLE, title)
            putExtra(CalendarContract.EXTRA_EVENT_BEGIN_TIME, beginTimeMs)
            putExtra(CalendarContract.Events.DESCRIPTION, description)
        }

    fun email(recipient: String? = null, subject: String, body: String): Intent =
        Intent(Intent.ACTION_SEND).apply {
            type = "message/rfc822"
            recipient?.takeIf { it.isNotBlank() }?.let {
                putExtra(Intent.EXTRA_EMAIL, arrayOf(it))
            }
            putExtra(Intent.EXTRA_SUBJECT, subject)
            putExtra(Intent.EXTRA_TEXT, body)
        }

    fun share(text: String, title: String): Intent {
        val sendIntent = Intent(Intent.ACTION_SEND).apply {
            type = "text/plain"
            putExtra(Intent.EXTRA_TEXT, text)
        }
        return Intent.createChooser(sendIntent, title)
    }

    fun copyToClipboard(context: Context, text: String) {
        val clipboard = context.getSystemService(ClipboardManager::class.java)
        clipboard.setPrimaryClip(ClipData.newPlainText("Ozerly action draft", text))
    }
}
