package app.ozerly.core.util

/**
 * Sealed class for all ViewModel UI state.
 * Source of truth: architecture.md ViewModel State pattern.
 * ALL ViewModels MUST use this class — never raw boolean flags (isLoading, isError).
 *
 * recoverable = true → show retry button
 * recoverable = false → show support contact
 */
sealed class UiState<out T> {
    object Loading : UiState<Nothing>()
    data class Success<T>(val data: T) : UiState<T>()
    data class Error(val message: String, val recoverable: Boolean) : UiState<Nothing>()
    object Empty : UiState<Nothing>()
}
