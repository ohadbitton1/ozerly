package app.ozerly.feature.proactive

import android.Manifest
import android.content.Context
import android.content.pm.PackageManager
import android.os.Build
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.core.content.ContextCompat
import androidx.test.core.app.ApplicationProvider
import app.ozerly.core.ui.theme.OzerlyTheme
import org.junit.Assume.assumeTrue
import org.junit.Rule
import org.junit.Test

class NotificationPermissionPromptTest {

    @get:Rule
    val composeTestRule = createComposeRule()

    @Test
    fun promptUsesReminderCopyAfterFirstItemExists() {
        composeTestRule.setContent {
            OzerlyTheme {
                NotificationPermissionPromptContent(
                    onAllow = {},
                    onDeferred = {},
                )
            }
        }

        composeTestRule.onNodeWithText("Get reminders before deadlines").assertExists()
        composeTestRule.onNodeWithText("Allow reminders").assertExists()
        composeTestRule.onNodeWithText("Not now").assertExists()
    }

    /**
     * Hermetic, layout-robust proof of the prompt's deferral contract: the real
     * gating [NotificationPermissionPrompt] is rendered alone (small content, never
     * off-screen), driven by a local `deferred` flag exactly as the production
     * integration drives it from `ProactiveViewModel.notificationPromptDeferred`.
     * Proves "Not now" invokes `onDeferred`, that `userSaidNotNow = true` gates the
     * prompt out, and that recomposition removes the node — independent of the
     * full-section layout.
     */
    @Test
    fun notNowInvokesOnDeferredAndHidesPrompt() {
        // The prompt only renders on API 33+ when POST_NOTIFICATIONS is ungranted.
        assumeTrue(Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU)
        val context = ApplicationProvider.getApplicationContext<Context>()
        assumeTrue(
            ContextCompat.checkSelfPermission(context, Manifest.permission.POST_NOTIFICATIONS) !=
                PackageManager.PERMISSION_GRANTED
        )

        composeTestRule.setContent {
            OzerlyTheme {
                var deferred by remember { mutableStateOf(false) }
                NotificationPermissionPrompt(
                    userHasSeenFirstItem = true,
                    userSaidNotNow = deferred,
                    onPermissionGranted = {},
                    onDeferred = { deferred = true },
                )
            }
        }

        composeTestRule.onNodeWithText("Get reminders before deadlines").assertExists()
        composeTestRule.onNodeWithText("Not now").performClick()
        composeTestRule.onNodeWithText("Get reminders before deadlines").assertDoesNotExist()
    }
}
