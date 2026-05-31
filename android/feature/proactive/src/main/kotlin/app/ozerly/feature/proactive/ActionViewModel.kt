package app.ozerly.feature.proactive

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import app.ozerly.core.util.UiState
import dagger.hilt.android.lifecycle.HiltViewModel
import javax.inject.Inject
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch

@HiltViewModel
class ActionViewModel @Inject constructor(
    private val api: ActionsApiService,
) : ViewModel() {

    private val _uiState = MutableStateFlow<UiState<ActionDraftUiModel>>(UiState.Empty)
    val uiState: StateFlow<UiState<ActionDraftUiModel>> = _uiState.asStateFlow()

    private val _saveState = MutableStateFlow<SaveUiState>(SaveUiState.Idle)
    val saveState: StateFlow<SaveUiState> = _saveState.asStateFlow()

    fun generate(documentId: String, obligationId: String?, actionType: String) {
        if (documentId.isBlank()) {
            _uiState.value = UiState.Error(ACTION_ERROR, recoverable = true)
            return
        }
        viewModelScope.launch {
            _uiState.value = UiState.Loading
            _uiState.value = runCatching {
                val response = if (actionType == ACTION_TYPE_CALENDAR) {
                    api.calendar(
                        CalendarActionRequest(
                            documentId = documentId,
                            obligationId = obligationId,
                        )
                    )
                } else {
                    api.draft(
                        DraftActionRequest(
                            documentId = documentId,
                            obligationId = obligationId,
                            actionType = actionType,
                        )
                    )
                }
                UiState.Success(response.data.toUiModel())
            }.getOrElse {
                UiState.Error(ACTION_ERROR, recoverable = true)
            }
        }
    }

    fun saveDraft(
        documentId: String,
        obligationId: String?,
        actionType: String,
        editedText: String,
    ) {
        if (documentId.isBlank() || obligationId.isNullOrBlank() || editedText.isBlank()) {
            _saveState.value = SaveUiState.Error(SAVE_ERROR)
            return
        }
        viewModelScope.launch {
            _saveState.value = SaveUiState.Saving
            _saveState.value = runCatching {
                api.save(
                    SaveDraftRequest(
                        documentId = documentId,
                        obligationId = obligationId,
                        actionType = actionType,
                        generatedText = editedText,
                    )
                )
                SaveUiState.Saved
            }.getOrElse {
                SaveUiState.Error(SAVE_ERROR)
            }
        }
    }

    fun resetSaveState() {
        _saveState.value = SaveUiState.Idle
    }

    companion object {
        const val ACTION_TYPE_CALENDAR = "calendar"
        const val ACTION_TYPE_EMAIL = "email"
        const val ACTION_TYPE_SUMMARY = "summary"
        const val ACTION_ERROR = "Action draft is unavailable right now. Your document is still saved here - try again."
        const val SAVE_ERROR = "Couldn't save this draft right now. Your document is still saved here - try again."
    }
}

sealed interface SaveUiState {
    object Idle : SaveUiState
    object Saving : SaveUiState
    object Saved : SaveUiState
    data class Error(val message: String) : SaveUiState
}

data class ActionDraftUiModel(
    val actionType: String,
    val responseState: String,
    val draftText: String,
    val calendarEvent: CalendarEventDto?,
    val citations: List<CitationDto>,
    val sourceDocumentName: String?,
)

private fun ActionGenerationResponseData.toUiModel(): ActionDraftUiModel {
    val calendarText = calendarEvent?.let {
        "${it.title}\n${it.description}"
    }
    return ActionDraftUiModel(
        actionType = actionType,
        responseState = responseState,
        draftText = draftText ?: calendarText.orEmpty(),
        calendarEvent = calendarEvent,
        citations = citations,
        sourceDocumentName = sourceDocumentName,
    )
}
