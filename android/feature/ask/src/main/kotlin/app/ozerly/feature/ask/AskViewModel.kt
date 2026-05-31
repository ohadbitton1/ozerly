package app.ozerly.feature.ask

import androidx.lifecycle.SavedStateHandle
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import app.ozerly.core.util.UiState
import dagger.hilt.android.lifecycle.HiltViewModel
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch
import retrofit2.HttpException
import javax.inject.Inject

/**
 * ViewModel for the Ask tab Q&A pipeline client.
 *
 * Thread state is ViewModel-only in Phase 3. No server-side thread storage is
 * created, and process restart clears the conversation.
 */
@HiltViewModel
class AskViewModel @Inject constructor(
    private val qaApiService: QAApiService,
    private val savedStateHandle: SavedStateHandle,
) : ViewModel() {

    private val _scopedDocument = MutableStateFlow(loadScopedDocument())
    val scopedDocument: StateFlow<ScopedDocument?> = _scopedDocument.asStateFlow()

    private val _thread = MutableStateFlow<List<QaMessageUiState>>(emptyList())
    val thread: StateFlow<List<QaMessageUiState>> = _thread.asStateFlow()

    private val _uiState = MutableStateFlow<UiState<List<QaMessageUiState>>>(UiState.Empty)
    val uiState: StateFlow<UiState<List<QaMessageUiState>>> = _uiState.asStateFlow()

    private val _isLoading = MutableStateFlow(false)
    val isLoading: StateFlow<Boolean> = _isLoading.asStateFlow()

    /**
     * Submit a question. The user bubble appears immediately, then the API call
     * appends either an answer, no-result state, or recoverable error.
     */
    fun ask(query: String) {
        val trimmedQuery = query.trim()
        if (trimmedQuery.isBlank()) return

        viewModelScope.launch {
            _isLoading.value = true
            val previousThread = _thread.value
            val userQuestion = QaMessageUiState.UserQuestion(trimmedQuery)
            updateThread(previousThread + userQuestion)

            try {
                val request = QARequest(
                    query = trimmedQuery,
                    scopedDocumentId = _scopedDocument.value?.id,
                    priorTurns = buildPriorTurns(previousThread),
                )
                val response = qaApiService.ask(request).data
                val messageState = when {
                    response.isLlmUnavailable() -> QaMessageUiState.Error(
                        message = "Answers aren't available right now. Your vault is still here.",
                        isLlmUnavailable = true,
                        recoverable = true,
                    )
                    response.isNoResult() -> QaMessageUiState.NoResult(suggestedDocumentType = null)
                    else -> QaMessageUiState.Answer(response)
                }
                updateThread(_thread.value + messageState)
            } catch (e: Exception) {
                updateThread(
                    _thread.value + QaMessageUiState.Error(
                        message = "Answers aren't available right now. Your vault is still here.",
                        isLlmUnavailable = isServiceUnavailableError(e),
                        recoverable = true,
                    )
                )
                _uiState.value = UiState.Error(
                    message = "Answers aren't available right now. Your vault is still here.",
                    recoverable = true,
                )
            } finally {
                _isLoading.value = false
            }
        }
    }

    fun submitSuggestion(suggestion: String) {
        ask(suggestion)
    }

    /**
     * Clear the ViewModel-only conversation and return to vault-wide retrieval.
     */
    fun clearThread() {
        updateThread(emptyList())
        _scopedDocument.value = null
        savedStateHandle.remove<String>("document_id")
        savedStateHandle.remove<String>("document_name")
    }

    /**
     * Scope the next conversation to a document selected from Document Detail.
     */
    fun setDocumentScope(documentId: String, documentName: String) {
        updateThread(emptyList())
        val scopedDocument = ScopedDocument(documentId, documentName)
        _scopedDocument.value = scopedDocument
        savedStateHandle["document_id"] = documentId
        savedStateHandle["document_name"] = documentName
    }

    private fun loadScopedDocument(): ScopedDocument? {
        val id = savedStateHandle.get<String>("document_id") ?: return null
        val name = savedStateHandle.get<String>("document_name") ?: return null
        return ScopedDocument(id, name)
    }

    private fun updateThread(messages: List<QaMessageUiState>) {
        _thread.value = messages
        _uiState.value = if (messages.isEmpty()) {
            UiState.Empty
        } else {
            UiState.Success(messages)
        }
    }

    private fun buildPriorTurns(messages: List<QaMessageUiState>): List<PriorTurn> =
        messages
            .flatMap { message ->
                when (message) {
                    is QaMessageUiState.UserQuestion -> listOf(PriorTurn("user", message.text))
                    is QaMessageUiState.Answer ->
                        listOf(PriorTurn("assistant", message.response.answerText.take(MAX_PRIOR_TURN_CHARS)))
                    else -> emptyList()
                }
            }
            .takeLast(MAX_PRIOR_TURNS)

    private fun isServiceUnavailableError(e: Exception): Boolean {
        if (e is HttpException && e.code() in SERVICE_UNAVAILABLE_CODES) return true

        val message = e.message?.lowercase().orEmpty()
        return SERVICE_UNAVAILABLE_CODES.any { code -> message.contains(code.toString()) } ||
            message.contains("service unavailable") ||
            message.contains("unavailable")
    }

    private companion object {
        const val MAX_PRIOR_TURNS = 4
        const val MAX_PRIOR_TURN_CHARS = 200
        val SERVICE_UNAVAILABLE_CODES = setOf(502, 503, 504)
    }
}
