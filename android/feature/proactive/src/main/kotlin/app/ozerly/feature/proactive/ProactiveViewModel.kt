package app.ozerly.feature.proactive

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import app.ozerly.core.util.UiState
import com.google.firebase.Firebase
import com.google.firebase.auth.auth
import dagger.hilt.android.lifecycle.HiltViewModel
import javax.inject.Inject
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.catch
import kotlinx.coroutines.flow.launchIn
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.flow.onEach
import kotlinx.coroutines.launch

@HiltViewModel
class ProactiveViewModel @Inject constructor(
    private val repository: ProactiveRepository,
    private val tokenRegistrar: FcmTokenRegistrar,
) : ViewModel() {

    private val _uiState = MutableStateFlow<UiState<DashboardUiModel>>(UiState.Loading)
    val uiState: StateFlow<UiState<DashboardUiModel>> = _uiState.asStateFlow()

    /**
     * Session-scoped suppression for the notification permission prompt. Held
     * here (not in [DashboardUiModel], which is rebuilt on every dashboard
     * emission/refresh, nor in local composable state, which resets when the
     * LazyColumn-hosted section is recycled) so a "Not now" tap keeps the prompt
     * hidden for the lifetime of this ViewModel — i.e., the current Vault session.
     */
    private val _notificationPromptDeferred = MutableStateFlow(false)
    val notificationPromptDeferred: StateFlow<Boolean> = _notificationPromptDeferred.asStateFlow()

    private val currentUserId: String
        get() = runCatching { Firebase.auth.currentUser?.uid.orEmpty() }.getOrDefault("")

    init {
        observe()
    }

    private fun observe() {
        val userId = currentUserId
        repository.observeDashboard(userId)
            .map { items ->
                if (items.isEmpty()) {
                    UiState.Empty
                } else {
                    UiState.Success(
                        DashboardUiModel(
                            hero = items.firstOrNull(),
                            upcoming = items.drop(1),
                            userHasSeenFirstItem = items.isNotEmpty(),
                            isFromCache = true,
                        )
                    )
                }
            }
            .catch {
                _uiState.value = UiState.Error(
                    message = WHAT_MATTERS_NOW_ERROR,
                    recoverable = true,
                )
            }
            .onEach { state -> _uiState.value = state }
            .launchIn(viewModelScope)

        refresh()
    }

    fun refresh() {
        val userId = currentUserId
        viewModelScope.launch {
            try {
                repository.refreshDashboard(userId)
            } catch (e: Exception) {
                val current = _uiState.value
                if (current is UiState.Success) {
                    _uiState.value = current.copy(data = current.data.copy(isStale = true))
                } else if (current is UiState.Loading || current is UiState.Empty) {
                    _uiState.value = UiState.Error(
                        message = WHAT_MATTERS_NOW_ERROR,
                        recoverable = true,
                    )
                }
            }
        }
    }

    /**
     * Bounded poll that re-fetches the dashboard after an upload settles, so a
     * newly derived obligation surfaces in the *already-open* Vault with no
     * manual refresh and no navigation reset.
     *
     * Why a bounded poll and not a single refresh: the backend commits the
     * document `ready` BEFORE it commits the derived obligation (the inline scan
     * requires `ready` first). The documents poll can observe `ready` in the
     * brief window before the obligation is committed, so a short bounded retry
     * guarantees the dashboard re-fetches once the obligation exists, and
     * tolerates processing latency (the upload→card budget is ~30s).
     *
     * Bounded by attempt count (NOT by "non-empty"), so a document with no
     * deterministic deadline settles cleanly without spinning forever. Transient
     * per-attempt failures are tolerated — the Room-backed [observe] flow keeps
     * the cached cards visible, and a later attempt may succeed.
     *
     * This is the app-side half of the *upload* mechanism only. It is NOT used
     * for documents repaired by the server-side backfill (those have no app-side
     * event and surface on the next natural Vault open).
     */
    fun refreshAfterUpload() {
        val userId = currentUserId
        viewModelScope.launch {
            repeat(REFRESH_AFTER_UPLOAD_ATTEMPTS) {
                runCatching { repository.refreshDashboard(userId) }
                delay(REFRESH_AFTER_UPLOAD_INTERVAL_MS)
            }
        }
    }

    fun dismiss(obligationId: String) {
        viewModelScope.launch {
            runCatching { repository.dismiss(obligationId) }
            refresh()
        }
    }

    fun markSeen(obligationId: String) {
        viewModelScope.launch {
            runCatching { repository.markSeen(obligationId) }
        }
    }

    fun onNotificationPermissionGranted() {
        viewModelScope.launch { runCatching { tokenRegistrar.registerCurrentToken() } }
    }

    /** Records a "Not now" tap so the permission prompt stays hidden this session. */
    fun onNotificationDeferred() {
        _notificationPromptDeferred.value = true
    }

    companion object {
        const val WHAT_MATTERS_NOW_ERROR =
            "What Matters Now is unavailable right now. Your vault is still here - try again in a moment."

        /**
         * Attempt count and spacing for [refreshAfterUpload]. 12 × 3s ≈ 36s
         * comfortably covers the ~30s upload→card budget plus the brief
         * ready→obligation-commit gap, while remaining strictly bounded.
         */
        const val REFRESH_AFTER_UPLOAD_ATTEMPTS = 12
        const val REFRESH_AFTER_UPLOAD_INTERVAL_MS = 3_000L
    }
}
