package app.ozerly.feature.proactive

import app.ozerly.core.database.ObligationDao
import app.ozerly.core.database.entities.ObligationEntity
import app.ozerly.core.util.UiState
import io.mockk.mockk
import java.io.IOException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.MutableSharedFlow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.flowOf
import kotlinx.coroutines.test.StandardTestDispatcher
import kotlinx.coroutines.test.advanceUntilIdle
import kotlinx.coroutines.test.resetMain
import kotlinx.coroutines.test.runCurrent
import kotlinx.coroutines.test.runTest
import kotlinx.coroutines.test.setMain
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test

@OptIn(ExperimentalCoroutinesApi::class)
class ProactiveViewModelTest {

    private val dispatcher = StandardTestDispatcher()
    private val fakeRegistrar: FcmTokenRegistrar = mockk(relaxed = true)

    @Before
    fun setUp() {
        Dispatchers.setMain(dispatcher)
    }

    @After
    fun tearDown() {
        Dispatchers.resetMain()
    }

    @Test
    fun `cache emits before network completes`() = runTest {
        val viewModel = ProactiveViewModel(
            FakeProactiveRepository(
                observedItems = flowOf(listOf(obligation())),
                refreshBlock = { delay(10_000) }
            ),
            fakeRegistrar,
        )

        runCurrent()

        val state = viewModel.uiState.value
        assertTrue(state is UiState.Success)
        assertEquals("Give notice by July 3", (state as UiState.Success).data.hero?.actionPrompt)
    }

    @Test
    fun `empty cache + failed refresh keeps Error state`() = runTest {
        val viewModel = ProactiveViewModel(
            FakeProactiveRepository(
                observedItems = MutableSharedFlow(replay = 0),
                refreshBlock = { throw IOException("offline") }
            ),
            fakeRegistrar,
        )

        advanceUntilIdle()

        val state = viewModel.uiState.value
        assertTrue(state is UiState.Error)
        assertEquals(ProactiveViewModel.WHAT_MATTERS_NOW_ERROR, (state as UiState.Error).message)
    }

    @Test
    fun `cached data + failed refresh sets isStale = true`() = runTest {
        val viewModel = ProactiveViewModel(
            FakeProactiveRepository(
                observedItems = flowOf(listOf(obligation())),
                refreshBlock = { throw IOException("offline") }
            ),
            fakeRegistrar,
        )

        advanceUntilIdle()

        val state = viewModel.uiState.value
        assertTrue(state is UiState.Success)
        val data = (state as UiState.Success).data
        assertTrue(data.isStale)
        assertNotNull(data.hero)
    }

    @Test
    fun `obligation dropped from gated cache transitions displayed state to Empty`() = runTest {
        // Simulates the INNER-JOIN gate: when an obligation's source document is
        // deleted, observeForUser stops emitting it. The displayed dashboard state
        // must drop to Empty (the hero card disappears) without any user action.
        val items = MutableStateFlow(listOf(obligation()))
        val viewModel = ProactiveViewModel(
            FakeProactiveRepository(observedItems = items, refreshBlock = {}),
            fakeRegistrar,
        )

        advanceUntilIdle()
        assertTrue(viewModel.uiState.value is UiState.Success)

        items.value = emptyList()
        advanceUntilIdle()

        assertTrue(viewModel.uiState.value is UiState.Empty)
    }

    @Test
    fun `refreshAfterUpload polls bounded and surfaces newly present obligation`() = runTest {
        // Start with an empty dashboard (no obligation yet). The upload's inline
        // backend derivation commits the obligation a moment after the document
        // is ready; we simulate refreshDashboard making it visible after a couple
        // of polls, and assert it surfaces into Success WITHOUT recreating the VM.
        val items = MutableStateFlow<List<ObligationCardUiModel>>(emptyList())
        var refreshCount = 0
        val viewModel = ProactiveViewModel(
            FakeProactiveRepository(
                observedItems = items,
                refreshBlock = {
                    refreshCount++
                    // 2nd refreshAfterUpload attempt (init=1, attempt1=2, attempt2=3):
                    // the row now exists; Room observe re-emits it.
                    if (refreshCount == 3) {
                        items.value = listOf(obligation())
                    }
                },
            ),
            fakeRegistrar,
        )

        advanceUntilIdle()
        assertEquals(1, refreshCount) // init refresh only
        assertTrue(viewModel.uiState.value is UiState.Empty)

        viewModel.refreshAfterUpload()
        advanceUntilIdle()

        // Strictly bounded by attempt count: init(1) + REFRESH_AFTER_UPLOAD_ATTEMPTS.
        assertEquals(1 + ProactiveViewModel.REFRESH_AFTER_UPLOAD_ATTEMPTS, refreshCount)
        // The newly-present obligation flowed into Success live (no nav reset).
        val state = viewModel.uiState.value
        assertTrue(state is UiState.Success)
        assertEquals("Give notice by July 3", (state as UiState.Success).data.hero?.actionPrompt)
    }

    @Test
    fun `refreshAfterUpload tolerates per-attempt failures and stays bounded`() = runTest {
        // Transient refresh failures during the post-upload window must not crash
        // the poll or surface an error chip while cached cards exist — the poll
        // simply runs its bounded number of attempts.
        var refreshCount = 0
        val viewModel = ProactiveViewModel(
            FakeProactiveRepository(
                observedItems = flowOf(listOf(obligation())),
                refreshBlock = {
                    refreshCount++
                    throw IOException("offline")
                },
            ),
            fakeRegistrar,
        )

        advanceUntilIdle()
        assertEquals(1, refreshCount) // init refresh attempt

        viewModel.refreshAfterUpload()
        advanceUntilIdle()

        assertEquals(1 + ProactiveViewModel.REFRESH_AFTER_UPLOAD_ATTEMPTS, refreshCount)
        // Cached content survives; no crash.
        assertTrue(viewModel.uiState.value is UiState.Success)
    }

    @Test
    fun `notification prompt deferral defaults to false`() = runTest {
        val viewModel = ProactiveViewModel(
            FakeProactiveRepository(
                observedItems = flowOf(listOf(obligation())),
                refreshBlock = {},
            ),
            fakeRegistrar,
        )

        advanceUntilIdle()

        assertEquals(false, viewModel.notificationPromptDeferred.value)
    }

    @Test
    fun `onNotificationDeferred suppresses prompt and stays suppressed across refresh`() = runTest {
        // "Not now" must hide the permission prompt for the whole session: the
        // deferral flag is independent of the dashboard flow, so a dashboard
        // re-emission / refresh must NOT resurface the prompt.
        val items = MutableStateFlow(listOf(obligation()))
        val viewModel = ProactiveViewModel(
            FakeProactiveRepository(observedItems = items, refreshBlock = {}),
            fakeRegistrar,
        )

        advanceUntilIdle()
        assertEquals(false, viewModel.notificationPromptDeferred.value)

        viewModel.onNotificationDeferred()
        assertTrue(viewModel.notificationPromptDeferred.value)

        // Dashboard reloads (new emission + explicit refresh): suppression holds.
        items.value = listOf(obligation(), obligation())
        viewModel.refresh()
        advanceUntilIdle()

        assertTrue(viewModel.notificationPromptDeferred.value)
    }

    private fun obligation(): ObligationCardUiModel = ObligationCardUiModel(
        obligationId = "obl-1",
        documentId = "doc-1",
        documentName = "Lease.pdf",
        obligationType = "lease_notice",
        actionPrompt = "Give notice by July 3",
        ruleExplanation = "Calculated from lease end date minus 60 days.",
        displayDateLabel = "July 3",
        confidence = "high",
        sourceFieldName = "lease_end_date",
        sourcePageNumber = 2,
        isUncertain = false,
    )
}

private class FakeProactiveRepository(
    private val observedItems: Flow<List<ObligationCardUiModel>>,
    private val refreshBlock: suspend () -> Unit,
) : ProactiveRepository(FakeObligationDao(), FakeProactiveApiService()) {

    override fun observeDashboard(userId: String): Flow<List<ObligationCardUiModel>> = observedItems

    override suspend fun refreshDashboard(userId: String): Boolean {
        refreshBlock()
        return true
    }
}

private class FakeObligationDao : ObligationDao {
    override fun observeForUser(userId: String): Flow<List<ObligationEntity>> = flowOf(emptyList())
    override suspend fun upsertAll(items: List<ObligationEntity>) = Unit
    override suspend fun deleteAllForUser(userId: String) = Unit
    override suspend fun deleteMissingForUser(userId: String, keepIds: List<String>) = Unit
    override suspend fun deleteForDocument(documentId: String) = Unit
    override suspend fun deleteOrphanedForUser(userId: String) = Unit
}

private class FakeProactiveApiService : ProactiveApiService {
    override suspend fun getDashboard(): DashboardApiResponse =
        DashboardApiResponse(DashboardResponseData())

    override suspend fun dismiss(obligationId: String) = Unit

    override suspend fun markSeen(obligationId: String) = Unit
}
