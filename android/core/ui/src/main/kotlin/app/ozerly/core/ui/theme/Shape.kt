package app.ozerly.core.ui.theme

import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Shapes
import androidx.compose.ui.unit.dp

val OzerlyShapes = Shapes(
    // Text input fields — 16dp corner radius per UI-SPEC.md Component Inventory
    small = RoundedCornerShape(16.dp),
    // Cards — deferred to Phase 2; 16dp for now
    medium = RoundedCornerShape(16.dp),
    // Cards / surfaces — 16dp
    large = RoundedCornerShape(16.dp),
    // Primary buttons — pill shape per UI-SPEC.md Component Inventory
    // Apply RoundedCornerShape(9999.dp) directly at call site for pill buttons
    extraLarge = RoundedCornerShape(9999.dp),  // pill — use for all primary buttons
)
