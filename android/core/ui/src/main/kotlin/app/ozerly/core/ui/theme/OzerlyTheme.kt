package app.ozerly.core.ui.theme

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable

private val OzerlyLightColorScheme = lightColorScheme(
    primary = OzerlyPrimary,
    onPrimary = OzerlyOnPrimary,
    background = OzerlyBackground,
    surface = OzerlyBackground,
    surfaceContainerLow = OzerlySurfaceContainerLow,
    error = OzerlyError,
    errorContainer = OzerlyErrorContainer,
    onSurface = OzerlyOnSurface,
    onSurfaceVariant = OzerlyOnSurfaceVariant,
    outline = OzerlyOutline,
    outlineVariant = OzerlyOutlineVariant,
)

@Composable
fun OzerlyTheme(
    content: @Composable () -> Unit
) {
    MaterialTheme(
        colorScheme = OzerlyLightColorScheme,
        typography = OzerlyTypography,
        shapes = OzerlyShapes,
        content = content,
    )
}
