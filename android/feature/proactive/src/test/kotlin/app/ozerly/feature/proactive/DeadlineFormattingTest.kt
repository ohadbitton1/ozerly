package app.ozerly.feature.proactive

import org.junit.Assert.assertEquals
import org.junit.Test

class DeadlineFormattingTest {

    @Test
    fun `formats iso date as month and day`() {
        assertEquals("July 3", formatDisplayDate("2026-07-03"))
        assertEquals("January 15", formatDisplayDate("2027-01-15"))
    }

    @Test
    fun `null display date returns empty string`() {
        assertEquals("", formatDisplayDate(null))
    }
}
