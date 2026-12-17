package com.photostudio.gallery.ui.theme

import androidx.compose.material3.Typography
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.Font
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.sp
import com.photostudio.core.model.TextScaleOption
import com.photostudio.gallery.R

val PhotoStudioDisplayFont = FontFamily(
    Font(R.font.plus_jakarta_sans, FontWeight.Normal),
    Font(R.font.plus_jakarta_sans, FontWeight.Medium),
    Font(R.font.plus_jakarta_sans, FontWeight.SemiBold),
    Font(R.font.plus_jakarta_sans, FontWeight.Bold),
)

val PhotoStudioBodyFont = FontFamily(
    Font(R.font.inter, FontWeight.Normal),
    Font(R.font.inter, FontWeight.Medium),
    Font(R.font.inter, FontWeight.SemiBold),
    Font(R.font.inter, FontWeight.Bold),
)

val PhotoStudioMonoFont = FontFamily(
    Font(R.font.jetbrains_mono, FontWeight.Normal),
    Font(R.font.jetbrains_mono, FontWeight.Medium),
)

val PhotoStudioMonoStyle = TextStyle(
    fontFamily = PhotoStudioMonoFont,
    fontWeight = FontWeight.Normal,
    fontSize = 12.sp,
    lineHeight = 16.sp,
    letterSpacing = 0.2.sp,
    fontFeatureSettings = "tnum",
)

fun buildPhotoStudioTypography(scale: TextScaleOption = TextScaleOption.DEFAULT): Typography {
    val f = scale.scaleFactor
    return Typography(
        displaySmall = TextStyle(
            fontFamily = PhotoStudioDisplayFont,
            fontWeight = FontWeight.SemiBold,
            fontSize = (32f * f).sp,
            lineHeight = (38f * f).sp,
            letterSpacing = (-0.25).sp,
        ),
        headlineMedium = TextStyle(
            fontFamily = PhotoStudioDisplayFont,
            fontWeight = FontWeight.SemiBold,
            fontSize = (24f * f).sp,
            lineHeight = (30f * f).sp,
            letterSpacing = (-0.2).sp,
        ),
        headlineSmall = TextStyle(
            fontFamily = PhotoStudioDisplayFont,
            fontWeight = FontWeight.SemiBold,
            fontSize = (20f * f).sp,
            lineHeight = (26f * f).sp,
            letterSpacing = (-0.15).sp,
        ),
        titleLarge = TextStyle(
            fontFamily = PhotoStudioDisplayFont,
            fontWeight = FontWeight.SemiBold,
            fontSize = (19f * f).sp,
            lineHeight = (25f * f).sp,
            letterSpacing = (-0.1).sp,
        ),
        titleMedium = TextStyle(
            fontFamily = PhotoStudioDisplayFont,
            fontWeight = FontWeight.SemiBold,
            fontSize = (16f * f).sp,
            lineHeight = (22f * f).sp,
            letterSpacing = 0.sp,
        ),
        titleSmall = TextStyle(
            fontFamily = PhotoStudioDisplayFont,
            fontWeight = FontWeight.Medium,
            fontSize = (14f * f).sp,
            lineHeight = (20f * f).sp,
            letterSpacing = 0.05.sp,
        ),
        bodyLarge = TextStyle(
            fontFamily = PhotoStudioBodyFont,
            fontWeight = FontWeight.Normal,
            fontSize = (15.5f * f).sp,
            lineHeight = (22f * f).sp,
            letterSpacing = 0.1.sp,
        ),
        bodyMedium = TextStyle(
            fontFamily = PhotoStudioBodyFont,
            fontWeight = FontWeight.Normal,
            fontSize = (14f * f).sp,
            lineHeight = (20f * f).sp,
            letterSpacing = 0.15.sp,
        ),
        bodySmall = TextStyle(
            fontFamily = PhotoStudioBodyFont,
            fontWeight = FontWeight.Normal,
            fontSize = (12.5f * f).sp,
            lineHeight = (18f * f).sp,
            letterSpacing = 0.2.sp,
        ),
        labelLarge = TextStyle(
            fontFamily = PhotoStudioBodyFont,
            fontWeight = FontWeight.SemiBold,
            fontSize = (13.5f * f).sp,
            lineHeight = (18f * f).sp,
            letterSpacing = 0.1.sp,
        ),
        labelMedium = TextStyle(
            fontFamily = PhotoStudioBodyFont,
            fontWeight = FontWeight.Medium,
            fontSize = (12f * f).sp,
            lineHeight = (16f * f).sp,
            letterSpacing = 0.3.sp,
        ),
        labelSmall = TextStyle(
            fontFamily = PhotoStudioBodyFont,
            fontWeight = FontWeight.Medium,
            fontSize = (11f * f).sp,
            lineHeight = (14f * f).sp,
            letterSpacing = 0.4.sp,
        ),
    )
}

val Typography: Typography = buildPhotoStudioTypography(TextScaleOption.DEFAULT)