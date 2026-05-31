package app.ozerly.core.ui.theme

import androidx.compose.material3.Typography
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.Font
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.em
import androidx.compose.ui.unit.sp
import app.ozerly.core.ui.R

// Manrope font files must be placed in android/app/src/main/res/font/
// File names: manrope_regular.ttf (weight 400), manrope_bold.ttf (weight 700)
// Download from Google Fonts: fonts.google.com/specimen/Manrope
val ManropeFontFamily = FontFamily(
    Font(resId = R.font.manrope_regular, weight = FontWeight.Normal),
    Font(resId = R.font.manrope_bold, weight = FontWeight.Bold),
)

val OzerlyTypography = Typography(
    // headline-lg-mobile: screen titles (Privacy Disclosure, Sign-Up, Sign-In)
    headlineLarge = TextStyle(
        fontFamily = ManropeFontFamily,
        fontWeight = FontWeight.Bold,     // 700
        fontSize = 28.sp,
        lineHeight = 36.sp,
        letterSpacing = (-0.01).em,
    ),
    // body-md: bullet text, helper text, sub-copy prose
    bodyMedium = TextStyle(
        fontFamily = ManropeFontFamily,
        fontWeight = FontWeight.Normal,   // 400
        fontSize = 16.sp,
        lineHeight = 24.sp,
        letterSpacing = 0.em,
    ),
    // label-md: button labels, field labels, text links
    // Note: DESIGN.md token is weight 600; overridden to 700 for Phase 1 2-weight constraint per UI-SPEC.md
    labelMedium = TextStyle(
        fontFamily = ManropeFontFamily,
        fontWeight = FontWeight.Bold,     // 700 (weight override from 600)
        fontSize = 14.sp,
        lineHeight = 20.sp,
        letterSpacing = (0.01).em,
    ),
    // label-sm: inline form validation error messages
    labelSmall = TextStyle(
        fontFamily = ManropeFontFamily,
        fontWeight = FontWeight.Bold,     // 700
        fontSize = 12.sp,
        lineHeight = 16.sp,
        letterSpacing = 0.em,
    ),
)
