package app.ozerly.feature.auth

import app.ozerly.core.util.UiState

// AuthUiState maps directly to core UiState<Unit>.
// Empty = initial / unattempted, Loading = in-flight, Success = auth succeeded, Error = auth failed.
typealias AuthUiState = UiState<Unit>
