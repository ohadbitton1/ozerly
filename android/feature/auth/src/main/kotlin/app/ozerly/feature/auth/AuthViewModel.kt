package app.ozerly.feature.auth

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.google.firebase.Firebase
import com.google.firebase.auth.FirebaseAuthInvalidCredentialsException
import com.google.firebase.auth.FirebaseAuthUserCollisionException
import com.google.firebase.auth.FirebaseAuthWeakPasswordException
import com.google.firebase.auth.auth
import dagger.hilt.android.lifecycle.HiltViewModel
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch
import kotlinx.coroutines.tasks.await
import app.ozerly.core.util.UiState
import javax.inject.Inject

@HiltViewModel
class AuthViewModel @Inject constructor(
    private val authPreferences: AuthPreferences
) : ViewModel() {

    private val _uiState = MutableStateFlow<UiState<Unit>>(UiState.Empty)
    val uiState: StateFlow<UiState<Unit>> = _uiState.asStateFlow()

    val hasSeenDisclosure: Flow<Boolean> = authPreferences.hasSeenPrivacyDisclosure

    private val auth = Firebase.auth

    fun onContinueToSignUp() {
        viewModelScope.launch {
            authPreferences.markShown()
            _uiState.value = UiState.Success(Unit)
        }
    }

    fun signUp(email: String, password: String) {
        viewModelScope.launch {
            _uiState.value = UiState.Loading
            try {
                auth.createUserWithEmailAndPassword(email, password).await()
                _uiState.value = UiState.Success(Unit)
            } catch (e: FirebaseAuthWeakPasswordException) {
                _uiState.value = UiState.Error(
                    message = "Password must be at least 8 characters.",
                    recoverable = true
                )
            } catch (e: FirebaseAuthInvalidCredentialsException) {
                _uiState.value = UiState.Error(
                    message = "Please enter a valid email address.",
                    recoverable = true
                )
            } catch (e: FirebaseAuthUserCollisionException) {
                _uiState.value = UiState.Error(
                    message = "An account with this email already exists. Try signing in instead.",
                    recoverable = true
                )
            } catch (e: Exception) {
                _uiState.value = UiState.Error(
                    message = "Couldn't connect. Check your internet connection and try again.",
                    recoverable = true
                )
            }
        }
    }

    fun signIn(email: String, password: String) {
        viewModelScope.launch {
            _uiState.value = UiState.Loading
            try {
                auth.signInWithEmailAndPassword(email, password).await()
                _uiState.value = UiState.Success(Unit)
            } catch (e: FirebaseAuthInvalidCredentialsException) {
                _uiState.value = UiState.Error(
                    message = "Email or password is incorrect. Please try again.",
                    recoverable = true
                )
            } catch (e: Exception) {
                _uiState.value = UiState.Error(
                    message = "Couldn't connect. Check your internet connection and try again.",
                    recoverable = true
                )
            }
        }
    }

    fun sendPasswordReset(email: String) {
        viewModelScope.launch {
            _uiState.value = UiState.Loading
            try {
                auth.sendPasswordResetEmail(email).await()
                _uiState.value = UiState.Success(Unit)
            } catch (e: Exception) {
                _uiState.value = UiState.Error(
                    message = "Couldn't connect. Check your internet connection and try again.",
                    recoverable = true
                )
            }
        }
    }

    fun resetState() {
        _uiState.value = UiState.Empty
    }
}
