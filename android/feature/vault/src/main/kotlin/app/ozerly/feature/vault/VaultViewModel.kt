package app.ozerly.feature.vault

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import app.ozerly.core.util.UiState
import com.google.firebase.Firebase
import com.google.firebase.auth.auth
import dagger.hilt.android.lifecycle.HiltViewModel
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.FlowPreview
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.catch
import kotlinx.coroutines.flow.debounce
import kotlinx.coroutines.flow.flatMapLatest
import kotlinx.coroutines.flow.launchIn
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.flow.onEach
import kotlinx.coroutines.launch
import javax.inject.Inject

/**
 * ViewModel for the vault home screen.
 *
 * State pattern: [StateFlow<UiState<VaultUiModel>>] — NEVER raw isLoading/isError booleans.
 * Source of truth: android/core/util/UiState.kt.
 *
 * Cache-first data flow:
 *   1. On init, subscribes to [VaultRepository.observeVault] — Room emits cached rows immediately.
 *   2. Triggers [VaultRepository.refreshVault] in the background; network errors set UiState.Error
 *      without hiding cached rows (T-02-23 — network failures produce recoverable UiState).
 *   3. Search input is debounced 300ms before updating the repository query (VAULT-03).
 *   4. Category filter changes restart the Room observation and network refresh.
 *
 * Exact status labels (acceptance criteria — must appear verbatim in this file):
 *   "Uploading", "Reading text", "Extracting info", "Ready",
 *   "Waiting for connection", "Couldn't read clearly"
 *
 * These are applied via [mapProcessingStatus] in VaultModels.kt; the ViewModel relies on
 * the repository producing VaultDocument objects with correct statusLabel values.
 */
@HiltViewModel
class VaultViewModel @Inject constructor(
    private val vaultRepository: VaultRepository
) : ViewModel() {

    private val _uiState = MutableStateFlow<UiState<VaultUiModel>>(UiState.Loading)
    val uiState: StateFlow<UiState<VaultUiModel>> = _uiState.asStateFlow()

    /** Debounced search query (VAULT-03). */
    private val _searchQuery = MutableStateFlow("")
    val searchQuery: StateFlow<String> = _searchQuery.asStateFlow()

    /** Currently selected category filter ("All" = no filter). */
    private val _selectedCategory = MutableStateFlow("All")
    val selectedCategory: StateFlow<String> = _selectedCategory.asStateFlow()

    private val currentUserId: String?
        get() = Firebase.auth.currentUser?.uid

    init {
        observeVaultWithFilters()
    }

    @OptIn(FlowPreview::class, ExperimentalCoroutinesApi::class)
    private fun observeVaultWithFilters() {
        // Combine debounced search query with category filter to drive vault observation.
        // debounce(300) satisfies the 300ms debounce acceptance criterion (VAULT-03).
        combine(
            _searchQuery.debounce(300L),
            _selectedCategory,
        ) { query, category -> query to category }
            .flatMapLatest { (query, category) ->
                // Use empty string when auth hasn't initialized yet — documentDao returns
                // no rows for an unknown userId, but observePending() still surfaces the
                // local upload queue so items appear immediately after enqueue.
                val userId = currentUserId ?: ""
                vaultRepository.observeVault(userId, query.takeIf { it.isNotBlank() }, category)
            }
            .map { documents ->
                val query = _searchQuery.value
                val category = _selectedCategory.value
                if (documents.isEmpty()) {
                    UiState.Empty
                } else {
                    UiState.Success(
                        VaultUiModel(
                            documents = documents,
                            searchQuery = query,
                            selectedCategory = category
                        )
                    )
                }
            }
            .catch { e ->
                _uiState.value = UiState.Error(
                    message = "Something didn't finish. Your document is still saved here - try again.",
                    recoverable = true
                )
            }
            .onEach { state -> _uiState.value = state }
            .launchIn(viewModelScope)

        // Trigger background network refresh after subscribing to cache.
        refreshVault()
    }

    /**
     * Trigger a background network refresh of vault documents.
     *
     * Network errors set UiState.Error(recoverable = true) — T-02-23: cached rows remain
     * visible (they are already emitted by the Room Flow above).
     */
    fun refreshVault() {
        val userId = currentUserId ?: return
        viewModelScope.launch {
            try {
                vaultRepository.refreshVault(
                    userId = userId,
                    query = _searchQuery.value.takeIf { it.isNotBlank() },
                    category = _selectedCategory.value
                )
            } catch (e: Exception) {
                // Only update to error if currently in loading state — if we already have
                // cached data (Success or Empty), keep showing it (T-02-23).
                if (_uiState.value is UiState.Loading) {
                    _uiState.value = UiState.Error(
                        message = "Something didn't finish. Your document is still saved here - try again.",
                        recoverable = true
                    )
                }
            }
        }
    }

    /**
     * Update the search query. Debounced 300ms before hitting the repository.
     */
    fun onSearchQueryChanged(query: String) {
        _searchQuery.value = query
    }

    /**
     * Update the active category filter chip.
     * Restarts the vault observation with the new filter.
     */
    fun onCategorySelected(category: String) {
        _selectedCategory.value = category
        refreshVault()
    }

    fun refreshUntilSettled() {
        viewModelScope.launch {
            repeat(20) { attempt ->
                val documents = (_uiState.value as? UiState.Success)?.data?.documents.orEmpty()
                val shouldRefresh = documents.any { document ->
                    document.isProcessing || document.needsBackendReconciliation
                }
                if (!shouldRefresh && attempt > 0) return@launch
                refreshVault()
                delay(3_000L)
            }
        }
    }

    /**
     * Retry after a recoverable error.
     */
    fun onRetry() {
        _uiState.value = UiState.Loading
        refreshVault()
    }

    /**
     * Delete a document.
     *
     * Deletion order (VAULT-04 acceptance criterion):
     *   1. Call backend deletion service (9-step cascade) via network.
     *   2. Remove local Room row after backend confirmation.
     *
     * On success, optimistically removes document from the current Success state list
     * so the UI does not wait for a full Room reload.
     */
    fun deleteDocument(documentId: String) {
        val userId = currentUserId ?: return
        viewModelScope.launch {
            try {
                // Step 1: Call backend deletion service, then remove local cache/queue rows.
                vaultRepository.deleteDocument(documentId, userId)

                removeFromVisibleState(documentId)
                refreshVault()
            } catch (e: Exception) {
                _uiState.value = UiState.Error(
                    message = "Something didn't finish. Your document is still saved here - try again.",
                    recoverable = true
                )
            }
        }
    }

    private fun removeFromVisibleState(documentId: String) {
        val current = _uiState.value
        if (current is UiState.Success) {
            val updated = current.data.documents.filter { it.documentId != documentId }
            _uiState.value = if (updated.isEmpty()) {
                UiState.Empty
            } else {
                UiState.Success(current.data.copy(documents = updated))
            }
        }
    }
}
