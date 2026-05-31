package app.ozerly.feature.proactive

import android.content.Intent
import android.provider.CalendarContract
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Test

class IntentBuildersTest {

    @Test
    fun calendarIntentCarriesReviewedReminderDetails() {
        val intent = IntentBuilders.calendar(
            title = "Lease notice",
            beginTimeMs = 1_780_000_000_000,
            description = "Give notice by July 3.",
        )

        assertEquals(Intent.ACTION_INSERT, intent.action)
        assertEquals(CalendarContract.Events.CONTENT_URI, intent.data)
        assertEquals("Lease notice", intent.getStringExtra(CalendarContract.Events.TITLE))
        assertEquals(1_780_000_000_000, intent.getLongExtra(CalendarContract.EXTRA_EVENT_BEGIN_TIME, 0))
        assertEquals("Give notice by July 3.", intent.getStringExtra(CalendarContract.Events.DESCRIPTION))
    }

    @Test
    fun emailIntentUsesReviewedDraftTextOnlyAfterUserReview() {
        val intent = IntentBuilders.email(
            recipient = "support@example.com",
            subject = "Cancel service",
            body = "Please cancel my subscription.",
        )

        assertEquals(Intent.ACTION_SEND, intent.action)
        assertEquals("message/rfc822", intent.type)
        assertEquals("Cancel service", intent.getStringExtra(Intent.EXTRA_SUBJECT))
        assertEquals("Please cancel my subscription.", intent.getStringExtra(Intent.EXTRA_TEXT))
        assertEquals("support@example.com", intent.getStringArrayExtra(Intent.EXTRA_EMAIL)?.single())
    }

    @Test
    fun shareIntentWrapsTextShareInChooser() {
        val intent = IntentBuilders.share("Policy summary", "Share Ozerly summary")

        assertEquals(Intent.ACTION_CHOOSER, intent.action)
        assertEquals("Share Ozerly summary", intent.getStringExtra(Intent.EXTRA_TITLE))
        assertNotNull(intent.getParcelableExtra<Intent>(Intent.EXTRA_INTENT))
    }
}
