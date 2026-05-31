package app.ozerly.feature.proactive

import android.Manifest
import android.content.Context
import android.content.pm.PackageManager
import android.os.Build
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.ui.Modifier
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.onAllNodesWithContentDescription
import androidx.compose.ui.test.onAllNodesWithText
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performScrollTo
import androidx.core.content.ContextCompat
import androidx.room.Room
import androidx.test.core.app.ApplicationProvider
import app.ozerly.core.database.OzerlyDatabase
import app.ozerly.core.database.entities.DocumentEntity
import app.ozerly.core.database.entities.ObligationEntity
import app.ozerly.core.ui.theme.OzerlyTheme
import kotlinx.coroutines.delay
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Assume.assumeTrue
import org.junit.Rule
import org.junit.Test

class ProactiveDashboardSectionTest {

    @get:Rule
    val composeTestRule = createComposeRule()

    @Test
    fun cachedHeroRendersWithinTwoSecondsAndFiltersByCurrentUser() {
        val context = ApplicationProvider.getApplicationContext<Context>()
        val database = Room.inMemoryDatabaseBuilder(context, OzerlyDatabase::class.java).build()
        runBlocking {
            // The dashboard query gates obligations on a present source document
            // (INNER JOIN), so the visible obligation needs its document row seeded.
            database.documentDao().upsertAll(listOf(document(userId = "")))
            database.obligationDao().upsertAll(
                listOf(
                    obligation(userId = "", actionPrompt = "Give notice by July 3"),
                    obligation(userId = "other-user", obligationId = "obl-other", actionPrompt = "Renew policy by May 1"),
                )
            )
        }
        val viewModel = ProactiveViewModel(
            ProactiveRepository(database.obligationDao(), SlowProactiveApiService()),
            FcmTokenRegistrar(context, FakeNotificationsApiService()),
        )

        composeTestRule.setContent {
            OzerlyTheme {
                ProactiveDashboardSection(
                    viewModel = viewModel,
                    onSourceTap = { _, _ -> },
                    onActionTap = {},
                )
            }
        }

        val t0 = System.currentTimeMillis()
        composeTestRule.waitUntil(timeoutMillis = 2000) {
            composeTestRule.onAllNodesWithText("Give notice by July 3")
                .fetchSemanticsNodes()
                .isNotEmpty()
        }
        val elapsed = System.currentTimeMillis() - t0
        assertTrue("hero rendered in ${elapsed}ms which exceeds 2000ms (NFR-04)", elapsed < 2000)
        composeTestRule.onNodeWithText("What Matters Now").assertExists()
        composeTestRule.onNodeWithText("Renew policy by May 1").assertDoesNotExist()

        database.close()
    }

    @Test
    fun newObligationSurfacesOnUploadSettleWithoutScreenRecreation() {
        // Proves the Layer B mechanism: after an upload settles, the SAME hosted
        // ProactiveViewModel re-fetches and a newly derived, differently-named
        // obligation renders in the ALREADY-COMPOSED section — no setContent
        // re-call (no screen recreation) and no nav destination change.
        val context = ApplicationProvider.getApplicationContext<Context>()
        val database = Room.inMemoryDatabaseBuilder(context, OzerlyDatabase::class.java).build()
        runBlocking {
            // The settling upload's document row is written by the documents poll;
            // the INNER-JOIN dashboard query needs it present for the new obligation.
            database.documentDao().upsertAll(listOf(document(userId = "", documentId = "doc-new")))
        }
        // Returns nothing until the upload "settles", then exposes the NEW
        // obligation — mirroring the backend inline derivation committing it just
        // after the document becomes ready.
        val api = TogglingProactiveApiService(
            settledHero = ObligationCardDto(
                obligationId = "obl-new",
                documentId = "doc-new",
                documentName = "lease_renewal_2.pdf",
                obligationType = "lease_notice",
                actionPrompt = "Give notice by August 9",
                ruleExplanation = "Calculated from lease end date minus 60 days.",
                displayDate = "2026-08-09",
                confidence = "high",
                sourceFieldName = "lease_end_date",
            ),
        )
        val viewModel = ProactiveViewModel(
            ProactiveRepository(database.obligationDao(), api),
            FcmTokenRegistrar(context, FakeNotificationsApiService()),
        )

        composeTestRule.setContent {
            OzerlyTheme {
                ProactiveDashboardSection(
                    viewModel = viewModel,
                    onSourceTap = { _, _ -> },
                    onActionTap = {},
                )
            }
        }

        // Baseline: section present, the new card not yet shown.
        composeTestRule.onNodeWithText("What Matters Now").assertExists()
        composeTestRule.onNodeWithText("Give notice by August 9").assertDoesNotExist()

        // The upload settles → VaultScreen drives the SAME hosted ViewModel.
        api.settled = true
        viewModel.refreshAfterUpload()

        // The new card appears live in the same composition.
        composeTestRule.waitUntil(timeoutMillis = 5000) {
            composeTestRule.onAllNodesWithText("Give notice by August 9")
                .fetchSemanticsNodes()
                .isNotEmpty()
        }
        composeTestRule.onNodeWithText("Give notice by August 9").assertExists()

        database.close()
    }

    @Test
    fun comingUpItemRendersFullExplanationAndControlsNotCompactRow() {
        // Every What Matters Now item — including non-hero "Coming up" items —
        // must be a full, directly-actionable card (explanation + View source +
        // Review action), not an ambiguous compact row.
        val context = ApplicationProvider.getApplicationContext<Context>()
        val database = Room.inMemoryDatabaseBuilder(context, OzerlyDatabase::class.java).build()
        runBlocking {
            // Both obligations' source documents must exist for the INNER-JOIN
            // dashboard query to emit them.
            database.documentDao().upsertAll(
                listOf(
                    document(userId = "", documentId = "doc-1"),
                    document(userId = "", documentId = "doc-2"),
                )
            )
            database.obligationDao().upsertAll(
                listOf(
                    obligation(
                        userId = "",
                        actionPrompt = "Give notice by July 3",
                        obligationId = "obl-hero",
                        documentId = "doc-1",
                        urgencyRank = 0f, // hero (urgency_rank ASC)
                    ),
                    obligation(
                        userId = "",
                        actionPrompt = "Give notice by August 9",
                        obligationId = "obl-upcoming",
                        documentId = "doc-2",
                        ruleExplanation = "Calculated from lease end date minus 90 days.",
                        urgencyRank = 1f, // "Coming up"
                    ),
                )
            )
        }
        val viewModel = ProactiveViewModel(
            ProactiveRepository(database.obligationDao(), SlowProactiveApiService()),
            FcmTokenRegistrar(context, FakeNotificationsApiService()),
        )

        composeTestRule.setContent {
            OzerlyTheme {
                ProactiveDashboardSection(
                    viewModel = viewModel,
                    onSourceTap = { _, _ -> },
                    onActionTap = {},
                )
            }
        }

        composeTestRule.waitUntil(timeoutMillis = 2000) {
            composeTestRule.onAllNodesWithText("Give notice by August 9")
                .fetchSemanticsNodes().isNotEmpty()
        }

        // Hero and Coming up are both present.
        composeTestRule.onNodeWithText("Give notice by July 3").assertExists()
        composeTestRule.onNodeWithText("Coming up").assertExists()

        // The non-hero item shows its OWN explanation (full card, not compact row).
        composeTestRule.onNodeWithText("Calculated from lease end date minus 90 days.")
            .assertExists()
        // BOTH cards expose View source + Review action (one control each).
        assertEquals(
            2,
            composeTestRule.onAllNodesWithText("View source").fetchSemanticsNodes().size,
        )
        assertEquals(
            2,
            composeTestRule.onAllNodesWithContentDescription("Review action")
                .fetchSemanticsNodes().size,
        )

        database.close()
    }

    @Test
    fun tappingNotNowHidesNotificationPromptAndKeepsItSuppressed() {
        val context = ApplicationProvider.getApplicationContext<Context>()
        // The permission prompt only renders on API 33+ when POST_NOTIFICATIONS
        // is not yet granted; otherwise there is nothing to hide. Skip rather
        // than give a false pass on incompatible environments.
        assumeTrue(Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU)
        assumeTrue(
            ContextCompat.checkSelfPermission(context, Manifest.permission.POST_NOTIFICATIONS) !=
                PackageManager.PERMISSION_GRANTED
        )

        val database = Room.inMemoryDatabaseBuilder(context, OzerlyDatabase::class.java).build()
        runBlocking {
            // One cached obligation → userHasSeenFirstItem is true, so the prompt
            // is eligible to render beneath the hero card.
            database.documentDao().upsertAll(listOf(document(userId = "")))
            database.obligationDao().upsertAll(
                listOf(obligation(userId = "", actionPrompt = "Give notice by July 3"))
            )
        }
        val viewModel = ProactiveViewModel(
            ProactiveRepository(database.obligationDao(), SlowProactiveApiService()),
            FcmTokenRegistrar(context, FakeNotificationsApiService()),
        )

        // Scrollable host mirrors production (the section lives in a LazyColumn
        // item in VaultScreen). Without a scroll container the prompt's "Not now"
        // button renders below the viewport on smaller devices, and performClick's
        // touch injection lands off-screen — a no-op that never reaches onDeferred.
        composeTestRule.setContent {
            OzerlyTheme {
                Column(modifier = Modifier.verticalScroll(rememberScrollState())) {
                    ProactiveDashboardSection(
                        viewModel = viewModel,
                        onSourceTap = { _, _ -> },
                        onActionTap = {},
                    )
                }
            }
        }

        // Prompt is shown once the cached hero (first item) renders.
        composeTestRule.waitUntil(timeoutMillis = 2000) {
            composeTestRule.onAllNodesWithText("Get reminders before deadlines")
                .fetchSemanticsNodes().isNotEmpty()
        }

        // Bring "Not now" on-screen, then tap → prompt disappears.
        composeTestRule.onNodeWithText("Not now").performScrollTo().performClick()
        composeTestRule.onNodeWithText("Get reminders before deadlines").assertDoesNotExist()

        // Suppression survives a dashboard refresh within the session.
        viewModel.refresh()
        composeTestRule.waitForIdle()
        composeTestRule.onNodeWithText("Get reminders before deadlines").assertDoesNotExist()

        database.close()
    }

    private fun document(
        userId: String,
        documentId: String = "doc-1",
    ): DocumentEntity = DocumentEntity(
        documentId = documentId,
        userId = userId,
        displayName = "Lease.pdf",
        documentCategory = "contract",
        processingStatus = "READY",
        updatedAt = "2026-05-23T00:00:00Z",
    )

    private fun obligation(
        userId: String,
        actionPrompt: String,
        obligationId: String = "obl-1",
        documentId: String = "doc-1",
        ruleExplanation: String = "Calculated from lease end date minus 60 days.",
        urgencyRank: Float = 0f,
    ): ObligationEntity = ObligationEntity(
        obligationId = obligationId,
        userId = userId,
        documentId = documentId,
        documentName = "Lease.pdf",
        obligationType = "lease_notice",
        actionPrompt = actionPrompt,
        ruleExplanation = ruleExplanation,
        calculatedDeadline = "2026-07-03",
        displayDate = "2026-07-03",
        confidence = "high",
        sourceFieldName = "lease_end_date",
        sourcePageNumber = 2,
        urgencyRank = urgencyRank,
        isDismissed = false,
        fetchedAt = "2026-05-23T00:00:00Z",
    )
}

private class SlowProactiveApiService : ProactiveApiService {
    override suspend fun getDashboard(): DashboardApiResponse {
        delay(10_000)
        return DashboardApiResponse(DashboardResponseData())
    }

    override suspend fun dismiss(obligationId: String) = Unit

    override suspend fun markSeen(obligationId: String) = Unit
}

private class FakeNotificationsApiService : NotificationsApiService {
    override suspend fun registerFcmToken(body: RegisterFcmTokenRequest) = Unit
}

/**
 * Returns an empty dashboard until [settled] flips true (simulating an upload
 * completing and its obligation being derived), after which it returns
 * [settledHero]. Lets a single ProactiveViewModel instance start empty and then
 * surface a new card on the settle-driven refresh.
 */
private class TogglingProactiveApiService(
    private val settledHero: ObligationCardDto,
) : ProactiveApiService {
    @Volatile var settled: Boolean = false

    override suspend fun getDashboard(): DashboardApiResponse =
        if (settled) {
            DashboardApiResponse(DashboardResponseData(hero = settledHero, userHasSeenFirstItem = true))
        } else {
            DashboardApiResponse(DashboardResponseData())
        }

    override suspend fun dismiss(obligationId: String) = Unit

    override suspend fun markSeen(obligationId: String) = Unit
}
