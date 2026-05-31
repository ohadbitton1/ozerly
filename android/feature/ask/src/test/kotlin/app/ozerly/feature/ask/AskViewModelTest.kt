package app.ozerly.feature.ask

import androidx.lifecycle.SavedStateHandle
import app.ozerly.core.util.UiState
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.test.StandardTestDispatcher
import kotlinx.coroutines.test.advanceUntilIdle
import kotlinx.coroutines.test.resetMain
import kotlinx.coroutines.test.runTest
import kotlinx.coroutines.test.setMain
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test

@OptIn(ExperimentalCoroutinesApi::class)
class AskViewModelTest {

    private val dispatcher = StandardTestDispatcher()

    @Before
    fun setUp() {
        Dispatchers.setMain(dispatcher)
    }

    @After
    fun tearDown() {
        Dispatchers.resetMain()
    }

    @Test
    fun `successful retry clears previous unavailable ui state`() = runTest {
        val api = FakeQAApiService(
            outcomes = ArrayDeque(
                listOf(
                    Result.failure(RuntimeException("503 service unavailable")),
                    Result.success(
                        QAApiResponse(
                            data = answerResponse(
                                "The total monthly premium payable by you is CHF 863.55",
                                citation = CitationChipData(
                                    documentId = "doc-insurance",
                                    documentName = "insurance-policy-example.pdf",
                                    pageNumber = 1,
                                ),
                                confidenceLevel = "high",
                            )
                        )
                    )
                )
            )
        )
        val viewModel = AskViewModel(api, SavedStateHandle())

        viewModel.ask("what is the total monthly premium?")
        advanceUntilIdle()
        assertTrue(viewModel.uiState.value is UiState.Error)

        viewModel.ask("what is the total monthly premium?")
        advanceUntilIdle()

        assertTrue(viewModel.uiState.value is UiState.Success)
        assertFalse(viewModel.uiState.value is UiState.Error)
        assertTrue(viewModel.thread.value.last() is QaMessageUiState.Answer)
    }

    @Test
    fun `no_result response state routes to NoResult message without citation`() = runTest {
        val api = FakeQAApiService(
            outcomes = ArrayDeque(
                listOf(
                    Result.success(
                        QAApiResponse(
                            data = QAResponse(
                                answerText = "I couldn't find this information in your uploaded documents.",
                                citations = emptyList(),
                                confidenceLevel = "none",
                                warningState = "none",
                                ocrConfidenceMin = 0.0,
                                fromCache = false,
                                followUpSuggestions = emptyList(),
                                sessionId = "session-noresult",
                                responseState = "no_result",
                            )
                        )
                    )
                )
            )
        )
        val viewModel = AskViewModel(api, SavedStateHandle())

        viewModel.ask("what is my favorite color?")
        advanceUntilIdle()

        val tail = viewModel.thread.value.last()
        assertTrue("Expected NoResult got $tail", tail is QaMessageUiState.NoResult)
    }

    @Test
    fun `technical_unavailable response state routes to Error message`() = runTest {
        val api = FakeQAApiService(
            outcomes = ArrayDeque(
                listOf(
                    Result.success(
                        QAApiResponse(
                            data = QAResponse(
                                answerText = "Answers aren't available right now. Your vault is still here.",
                                citations = emptyList(),
                                confidenceLevel = "none",
                                warningState = "none",
                                ocrConfidenceMin = 0.0,
                                fromCache = false,
                                followUpSuggestions = emptyList(),
                                sessionId = "session-tu",
                                responseState = "technical_unavailable",
                            )
                        )
                    )
                )
            )
        )
        val viewModel = AskViewModel(api, SavedStateHandle())

        viewModel.ask("what is my premium?")
        advanceUntilIdle()

        val tail = viewModel.thread.value.last()
        assertTrue("Expected Error got $tail", tail is QaMessageUiState.Error)
        assertTrue((tail as QaMessageUiState.Error).isLlmUnavailable)
    }

    @Test
    fun `confidence label mapping suppresses label when none`() {
        assertEquals("", toConfidenceLabel("none"))
        assertEquals("High confidence", toConfidenceLabel("high"))
        assertEquals("Medium confidence - verify key details", toConfidenceLabel("medium"))
        assertEquals("Low confidence - check source", toConfidenceLabel("low"))
    }

    private fun answerResponse(
        text: String,
        citation: CitationChipData,
        confidenceLevel: String,
    ): QAResponse = QAResponse(
        answerText = text,
        citations = listOf(citation),
        confidenceLevel = confidenceLevel,
        warningState = "none",
        ocrConfidenceMin = 0.96,
        fromCache = false,
        followUpSuggestions = emptyList(),
        sessionId = "session-answer",
        responseState = "success",
    )
}

private class FakeQAApiService(
    private val outcomes: ArrayDeque<Result<QAApiResponse>>
) : QAApiService {
    override suspend fun ask(request: QARequest): QAApiResponse {
        return outcomes.removeFirst().getOrThrow()
    }
}
