package app.ozerly

import android.util.Log
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import app.ozerly.core.network.OzerlyApiService
import app.ozerly.core.network.UserCreateRequest
import app.ozerly.feature.proactive.FcmTokenRegistrar
import com.google.firebase.auth.FirebaseAuth
import com.google.firebase.auth.FirebaseUser
import dagger.hilt.android.lifecycle.HiltViewModel
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch
import javax.inject.Inject
import android.content.pm.ApplicationInfo

/**
 * App-entry readiness gate. Both freshly-signed-in and returning users pass
 * through this so a Firebase-authenticated but backend-unsynced user is never
 * shown the main app and never triggers device registration.
 *
 * Ordering guarantee: the backend `users` row is confirmed (POST /api/v1/users,
 * idempotent) before FCM device registration runs, so `users.timezone` always
 * lands on a real row.
 */
sealed interface SessionState {
    /** Initial — Firebase auth state not yet known. */
    data object Loading : SessionState

    /** No (non-anonymous) Firebase user — show onboarding/auth. */
    data object Unauthenticated : SessionState

    /** Firebase session exists; backend user sync in flight. Not the main app. */
    data object Syncing : SessionState

    /** Backend user row confirmed — main app may render; device registered once. */
    data object Ready : SessionState

    /** Backend sync failed — show a retry surface, never the main app. */
    data object SyncError : SessionState
}

@HiltViewModel
class SessionViewModel @Inject constructor(
    private val api: OzerlyApiService,
    private val tokenRegistrar: FcmTokenRegistrar,
    private val firebaseAuth: FirebaseAuth,
) : ViewModel() {
    private companion object {
        private const val TAG = "SessionSync"
    }

    private val _state = MutableStateFlow<SessionState>(SessionState.Loading)
    val state: StateFlow<SessionState> = _state.asStateFlow()

    private var syncJob: Job? = null
    private var syncedUid: String? = null

    private val authListener = FirebaseAuth.AuthStateListener { auth ->
        onAuthChanged(auth.currentUser)
    }

    init {
        // Fires synchronously with the current user, moving off Loading immediately.
        firebaseAuth.addAuthStateListener(authListener)
    }

    private fun onAuthChanged(user: FirebaseUser?) {
        when {
            user == null -> {
                syncJob?.cancel()
                syncedUid = null
                _state.value = SessionState.Unauthenticated
            }
            // The orphaned anonymous session must never be synced (no email) or
            // treated as ready. Sign it out → listener re-fires null → onboarding.
            user.isAnonymous -> {
                syncJob?.cancel()
                syncedUid = null
                firebaseAuth.signOut()
            }
            _state.value == SessionState.Ready && syncedUid == user.uid -> Unit
            syncJob?.isActive == true && syncedUid == user.uid -> Unit
            else -> startSync(user)
        }
    }

    private fun startSync(user: FirebaseUser) {
        logDebug("Session sync start uid=${user.uid} hasEmail=${!user.email.isNullOrBlank()}")
        syncJob?.cancel()
        syncedUid = user.uid
        _state.value = SessionState.Syncing
        syncJob = viewModelScope.launch {
            try {
                logDebug("registerUser attempt uid=${user.uid}")
                api.registerUser(UserCreateRequest(email = user.email.orEmpty()))
                logDebug("registerUser success uid=${user.uid}")
                _state.value = SessionState.Ready
                // Device registration runs only after the users row is confirmed.
                runCatching { tokenRegistrar.registerCurrentToken() }
            } catch (e: CancellationException) {
                logDebug("Session sync cancelled uid=${user.uid}")
                throw e
            } catch (e: Exception) {
                logDebug(
                    "Session sync failure uid=${user.uid} " +
                        "type=${e::class.java.simpleName} message=${e.message.orEmpty()}"
                )
                _state.value = SessionState.SyncError
            }
        }
    }

    /** Re-attempt backend sync after a [SessionState.SyncError]. */
    fun retrySync() {
        val user = firebaseAuth.currentUser
        logDebug("retrySync invoked hasUser=${user != null} isAnonymous=${user?.isAnonymous == true}")
        when {
            user == null -> _state.value = SessionState.Unauthenticated
            user.isAnonymous -> firebaseAuth.signOut()
            else -> startSync(user)
        }
    }

    override fun onCleared() {
        firebaseAuth.removeAuthStateListener(authListener)
        super.onCleared()
    }

    private fun logDebug(message: String) {
        val isDebuggable = (firebaseAuth.app.applicationContext.applicationInfo.flags and
            ApplicationInfo.FLAG_DEBUGGABLE) != 0
        if (!isDebuggable) return
        runCatching { Log.d(TAG, message) }
    }
}
