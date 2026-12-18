package com.photostudio.gallery.ui.theme

import android.app.ActivityManager
import android.content.Context
import android.os.Build
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.ColorScheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Shapes
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.dynamicDarkColorScheme
import androidx.compose.material3.dynamicLightColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.Immutable
import androidx.compose.runtime.ReadOnlyComposable
import androidx.compose.runtime.remember
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.lerp
import androidx.compose.ui.graphics.luminance
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import com.photostudio.core.model.AccentColorOption
import com.photostudio.core.model.AnimationIntensityOption
import com.photostudio.core.model.AppThemeMode
import com.photostudio.core.model.CardStyleOption
import com.photostudio.core.model.CornerRadiusOption
import com.photostudio.core.model.GridSpacingOption
import com.photostudio.core.model.IconStyleOption
import com.photostudio.core.model.NavigationStyleOption
import com.photostudio.core.model.TextScaleOption
import com.photostudio.core.model.VisualEffectsMode

enum class ResolvedVisualEffectsMode {
    PREMIUM_GLASS,
    BALANCED_GLASS,
    PERFORMANCE,
}

fun resolveVisualEffectsMode(
    requested: VisualEffectsMode,
    isLowRamDevice: Boolean,
    sdkInt: Int,
): ResolvedVisualEffectsMode = when (requested) {
    VisualEffectsMode.AUTOMATIC -> when {
        isLowRamDevice -> ResolvedVisualEffectsMode.PERFORMANCE
        sdkInt >= Build.VERSION_CODES.S -> ResolvedVisualEffectsMode.PREMIUM_GLASS
        else -> ResolvedVisualEffectsMode.BALANCED_GLASS
    }
    VisualEffectsMode.PREMIUM_GLASS -> ResolvedVisualEffectsMode.PREMIUM_GLASS
    VisualEffectsMode.BALANCED_GLASS -> ResolvedVisualEffectsMode.BALANCED_GLASS
    VisualEffectsMode.PERFORMANCE -> ResolvedVisualEffectsMode.PERFORMANCE
}

@Immutable
data class PhotoStudioStatusColors(
    val success: Color,
    val warning: Color,
    val error: Color,
    val info: Color,
    val cooling: Color,
    val upload: Color,
    val download: Color,
)

@Immutable
data class PhotoStudioDesignTokens(
    val isDark: Boolean = true,
    val isMidnightGlass: Boolean = true,
    val visualEffectsMode: VisualEffectsMode = VisualEffectsMode.AUTOMATIC,
    val resolvedEffects: ResolvedVisualEffectsMode = ResolvedVisualEffectsMode.PREMIUM_GLASS,
    val cardStyle: CardStyleOption = CardStyleOption.TONAL,
    val cornerRadius: CornerRadiusOption = CornerRadiusOption.ROUNDED,
    val iconStyle: IconStyleOption = IconStyleOption.OUTLINED,
    val gridSpacing: GridSpacingOption = GridSpacingOption.COMPACT,
    val navigationStyle: NavigationStyleOption = NavigationStyleOption.FLOATING,
    val animationIntensity: AnimationIntensityOption = AnimationIntensityOption.FULL,
    val hapticsEnabled: Boolean = true,
    val compactLayout: Boolean = false,
    val spacingXs: Dp = 4.dp,
    val spacingSm: Dp = 8.dp,
    val spacingMd: Dp = 12.dp,
    val spacingLg: Dp = 16.dp,
    val spacingXl: Dp = 24.dp,
    val status: PhotoStudioStatusColors = PhotoStudioStatusColors(
        success = StatusSuccessDark,
        warning = StatusWarningDark,
        error = StatusErrorDark,
        info = StatusInfoDark,
        cooling = StatusCoolingDark,
        upload = BrandLimeGreen,
        download = StatusInfoDark,
    ),
) {
    val cardCornerRadius: Dp
        get() = cornerRadius.cardRadiusDp.dp

    val chipCornerRadius: Dp
        get() = cornerRadius.chipRadiusDp.dp

    val outerFrameRadius: Dp
        get() = (cornerRadius.cardRadiusDp + 6).dp

    val gridGap: Dp
        get() = gridSpacing.spacingDp.dp

    val gridTileRadius: Dp
        get() = gridSpacing.tileRadiusDp.dp

    val sectionGap: Dp
        get() = if (compactLayout) 10.dp else 16.dp

    val screenPadding: Dp
        get() = if (compactLayout) 12.dp else 16.dp

    val glassPrimarySurfaceAlpha: Float
        get() = when (resolvedEffects) {
            ResolvedVisualEffectsMode.PREMIUM_GLASS -> if (isDark) 0.72f else 0.84f
            ResolvedVisualEffectsMode.BALANCED_GLASS -> if (isDark) 0.84f else 0.90f
            ResolvedVisualEffectsMode.PERFORMANCE -> if (isDark) 0.96f else 0.98f
        }

    val glassSecondarySurfaceAlpha: Float
        get() = when (resolvedEffects) {
            ResolvedVisualEffectsMode.PREMIUM_GLASS -> if (isDark) 0.56f else 0.72f
            ResolvedVisualEffectsMode.BALANCED_GLASS -> if (isDark) 0.74f else 0.84f
            ResolvedVisualEffectsMode.PERFORMANCE -> if (isDark) 0.92f else 0.95f
        }

    val glassNavAlpha: Float
        get() = when (resolvedEffects) {
            ResolvedVisualEffectsMode.PREMIUM_GLASS -> if (isDark) 0.78f else 0.88f
            ResolvedVisualEffectsMode.BALANCED_GLASS -> if (isDark) 0.88f else 0.94f
            ResolvedVisualEffectsMode.PERFORMANCE -> if (isDark) 0.97f else 0.98f
        }

    val glassBorderAlpha: Float
        get() = when (resolvedEffects) {
            ResolvedVisualEffectsMode.PREMIUM_GLASS -> if (isDark) 0.20f else 0.24f
            ResolvedVisualEffectsMode.BALANCED_GLASS -> if (isDark) 0.16f else 0.20f
            ResolvedVisualEffectsMode.PERFORMANCE -> if (isDark) 0.12f else 0.16f
        }

    val glassBlurRadiusDp: Dp
        get() = when (resolvedEffects) {
            ResolvedVisualEffectsMode.PREMIUM_GLASS -> 18.dp
            ResolvedVisualEffectsMode.BALANCED_GLASS -> 8.dp
            ResolvedVisualEffectsMode.PERFORMANCE -> 0.dp
        }

    val selectedGlowAlpha: Float
        get() = when (resolvedEffects) {
            ResolvedVisualEffectsMode.PREMIUM_GLASS -> 0.24f
            ResolvedVisualEffectsMode.BALANCED_GLASS -> 0.16f
            ResolvedVisualEffectsMode.PERFORMANCE -> 0.10f
        }

    fun motionDuration(baseMs: Int): Int = when {
        resolvedEffects == ResolvedVisualEffectsMode.PERFORMANCE &&
            animationIntensity == AnimationIntensityOption.MINIMAL -> 0
        resolvedEffects == ResolvedVisualEffectsMode.PERFORMANCE ->
            (baseMs / 3).coerceAtLeast(45)
        animationIntensity == AnimationIntensityOption.FULL -> baseMs
        animationIntensity == AnimationIntensityOption.REDUCED -> (baseMs / 2).coerceAtLeast(60)
        else -> 0
    }
}

val LocalPhotoStudioTokens = staticCompositionLocalOf { PhotoStudioDesignTokens() }

object PhotoStudioDesign {
    val tokens: PhotoStudioDesignTokens
        @Composable
        @ReadOnlyComposable
        get() = LocalPhotoStudioTokens.current
}

@Composable
fun PhotoStudioTheme(
    themeMode: AppThemeMode = AppThemeMode.MIDNIGHT_GLASS,
    accentColor: AccentColorOption = AccentColorOption.LIME_GREEN,
    visualEffectsMode: VisualEffectsMode = VisualEffectsMode.AUTOMATIC,
    cardStyle: CardStyleOption = CardStyleOption.TONAL,
    cornerRadius: CornerRadiusOption = CornerRadiusOption.ROUNDED,
    iconStyle: IconStyleOption = IconStyleOption.OUTLINED,
    gridSpacing: GridSpacingOption = GridSpacingOption.COMPACT,
    navigationStyle: NavigationStyleOption = NavigationStyleOption.FLOATING,
    animationIntensity: AnimationIntensityOption = AnimationIntensityOption.FULL,
    textScale: TextScaleOption = TextScaleOption.DEFAULT,
    hapticsEnabled: Boolean = true,
    compactLayout: Boolean = false,
    customPrimaryArgb: Long = 0xFFA3E635L,
    customAccentArgb: Long = 0xFF38BDF8L,
    customBackgroundArgb: Long = 0xFF0A101AL,
    customSurfaceArgb: Long = 0xFF152030L,
    content: @Composable () -> Unit,
) {
    val systemDark = isSystemInDarkTheme()
    val context = LocalContext.current
    val isLowRamDevice = remember(context) {
        val am = context.getSystemService(Context.ACTIVITY_SERVICE) as? ActivityManager
        am?.isLowRamDevice == true
    }

    val resolvedMode = when (themeMode) {
        AppThemeMode.FOLLOW_SYSTEM -> if (systemDark) AppThemeMode.MIDNIGHT_GLASS else AppThemeMode.GOLDEN_LIGHT
        else -> themeMode
    }

    val isDark = when (resolvedMode) {
        AppThemeMode.GOLDEN_LIGHT, AppThemeMode.MINIMAL_WHITE, AppThemeMode.SAGE -> false
        AppThemeMode.MATERIAL_DYNAMIC -> systemDark
        AppThemeMode.CUSTOM -> isColorDark(Color(customBackgroundArgb.toInt()))
        AppThemeMode.MIDNIGHT_GLASS,
        AppThemeMode.GOLDEN_TAUPE,
        AppThemeMode.GOLDEN_DARK,
        AppThemeMode.AMOLED_BLACK,
        AppThemeMode.GRAPHITE,
        AppThemeMode.OCEAN,
        AppThemeMode.FOLLOW_SYSTEM,
        -> true
    }

    val resolvedEffects = resolveVisualEffectsMode(
        requested = visualEffectsMode,
        isLowRamDevice = isLowRamDevice,
        sdkInt = Build.VERSION.SDK_INT,
    )

    val colorScheme = if (resolvedMode == AppThemeMode.MATERIAL_DYNAMIC && Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
        if (systemDark) dynamicDarkColorScheme(context) else dynamicLightColorScheme(context)
    } else {
        buildColorScheme(
            mode = resolvedMode,
            accentOption = accentColor,
            systemDark = systemDark,
            customPrimary = Color(customPrimaryArgb.toInt()),
            customAccent = Color(customAccentArgb.toInt()),
            customBackground = Color(customBackgroundArgb.toInt()),
            customSurface = Color(customSurfaceArgb.toInt()),
        )
    }

    val statusColors = if (isDark) {
        PhotoStudioStatusColors(
            success = accessibleAccentColor(StatusSuccessDark, colorScheme.surface, minRatio = 4.5f),
            warning = accessibleAccentColor(StatusWarningDark, colorScheme.surface, minRatio = 4.5f),
            error = accessibleAccentColor(StatusErrorDark, colorScheme.surface, minRatio = 4.5f),
            info = accessibleAccentColor(StatusInfoDark, colorScheme.surface, minRatio = 4.5f),
            cooling = accessibleAccentColor(StatusCoolingDark, colorScheme.surface, minRatio = 4.5f),
            upload = colorScheme.primary,
            download = accessibleAccentColor(StatusInfoDark, colorScheme.surface, minRatio = 4.5f),
        )
    } else {
        PhotoStudioStatusColors(
            success = accessibleAccentColor(StatusSuccessLight, colorScheme.surface, minRatio = 4.5f),
            warning = accessibleAccentColor(StatusWarningLight, colorScheme.surface, minRatio = 4.5f),
            error = accessibleAccentColor(StatusErrorLight, colorScheme.surface, minRatio = 4.5f),
            info = accessibleAccentColor(StatusInfoLight, colorScheme.surface, minRatio = 4.5f),
            cooling = accessibleAccentColor(StatusCoolingLight, colorScheme.surface, minRatio = 4.5f),
            upload = colorScheme.primary,
            download = accessibleAccentColor(StatusInfoLight, colorScheme.surface, minRatio = 4.5f),
        )
    }

    val designTokens = PhotoStudioDesignTokens(
        isDark = isDark,
        isMidnightGlass = resolvedMode == AppThemeMode.MIDNIGHT_GLASS,
        visualEffectsMode = visualEffectsMode,
        resolvedEffects = resolvedEffects,
        cardStyle = cardStyle,
        cornerRadius = cornerRadius,
        iconStyle = iconStyle,
        gridSpacing = gridSpacing,
        navigationStyle = navigationStyle,
        animationIntensity = animationIntensity,
        hapticsEnabled = hapticsEnabled,
        compactLayout = compactLayout,
        status = statusColors,
    )

    val shapes = Shapes(
        extraSmall = RoundedCornerShape((cornerRadius.chipRadiusDp / 2).coerceAtLeast(4)),
        small = RoundedCornerShape(cornerRadius.chipRadiusDp.dp),
        medium = RoundedCornerShape(cornerRadius.cardRadiusDp.dp),
        large = RoundedCornerShape((cornerRadius.cardRadiusDp + 4).dp),
        extraLarge = RoundedCornerShape((cornerRadius.cardRadiusDp + 8).dp),
    )

    val typography = buildPhotoStudioTypography(textScale)

    CompositionLocalProvider(LocalPhotoStudioTokens provides designTokens) {
        MaterialTheme(
            colorScheme = colorScheme,
            typography = typography,
            shapes = shapes,
        ) {
            CompositionLocalProvider(
                androidx.compose.material3.LocalContentColor provides colorScheme.onBackground,
                content = content,
            )
        }
    }
}

fun buildColorScheme(
    mode: AppThemeMode,
    accentOption: AccentColorOption,
    systemDark: Boolean = true,
    customPrimary: Color = BrandLimeGreen,
    customAccent: Color = StatusInfoDark,
    customBackground: Color = MidnightBgDeep,
    customSurface: Color = MidnightSurfacePrimary,
): ColorScheme {
    val accent = when (accentOption) {
        AccentColorOption.LIME_GREEN -> BrandLimeGreen
        AccentColorOption.GOLDEN_TAUPE -> GoldenTaupe
        AccentColorOption.WARM_AMBER -> WarmAmber
        AccentColorOption.CHAMPAGNE_GOLD -> ChampagneGold
        AccentColorOption.SLATE_BLUE -> SlateBlue
        AccentColorOption.EMERALD_TEAL -> EmeraldTeal
        AccentColorOption.CORAL_TERRACOTTA -> CoralTerracotta
    }

    return when (mode) {
        AppThemeMode.MIDNIGHT_GLASS, AppThemeMode.FOLLOW_SYSTEM -> {
            val primary = accessibleAccentColor(accent, MidnightSurfacePrimary, minRatio = 4.5f)
            val primaryContainer = if (accentOption == AccentColorOption.LIME_GREEN) {
                BrandLimeContainerDark
            } else {
                blendColor(MidnightSurfaceSecondary, primary, 0.24f)
            }
            darkColorScheme(
                primary = primary,
                onPrimary = contrastForeground(primary),
                primaryContainer = primaryContainer,
                onPrimaryContainer = accessibleForeground(primaryContainer),
                secondary = StatusInfoDark,
                onSecondary = contrastForeground(StatusInfoDark),
                secondaryContainer = MidnightSurfaceElevated,
                onSecondaryContainer = accessibleForeground(MidnightSurfaceElevated),
                tertiary = StatusCoolingDark,
                onTertiary = contrastForeground(StatusCoolingDark),
                background = MidnightBgDeep,
                onBackground = MidnightOnSurface,
                surface = MidnightSurfacePrimary,
                onSurface = MidnightOnSurface,
                surfaceVariant = MidnightSurfaceSecondary,
                onSurfaceVariant = accessibleSecondaryForeground(MidnightSurfacePrimary, MidnightOnSurfaceVariant),
                surfaceContainerLowest = MidnightBgDeep,
                surfaceContainerLow = MidnightBgBase,
                surfaceContainer = MidnightSurfacePrimary,
                surfaceContainerHigh = MidnightSurfaceSecondary,
                surfaceContainerHighest = MidnightSurfaceElevated,
                outline = Color(0xFF475C7A),
                outlineVariant = Color(0xFF283952),
                error = StatusErrorDark,
                onError = contrastForeground(StatusErrorDark),
                errorContainer = Color(0xFF5C1921),
                onErrorContainer = Color(0xFFFFDAD6),
            )
        }

        AppThemeMode.GOLDEN_TAUPE -> {
            val primary = accessibleAccentColor(accent, GoldenTaupeSurface, minRatio = 4.5f)
            val primaryContainer = blendColor(GoldenTaupeSurfaceVariant, primary, 0.22f)
            val secondaryContainer = Color(0xFF3A3524)
            darkColorScheme(
                primary = primary,
                onPrimary = contrastForeground(primary),
                primaryContainer = primaryContainer,
                onPrimaryContainer = accessibleForeground(primaryContainer),
                secondary = BrandTaupe,
                onSecondary = contrastForeground(BrandTaupe),
                secondaryContainer = secondaryContainer,
                onSecondaryContainer = accessibleForeground(secondaryContainer),
                background = GoldenTaupeBg,
                onBackground = GoldenTaupeOnSurface,
                surface = GoldenTaupeSurface,
                onSurface = GoldenTaupeOnSurface,
                surfaceVariant = GoldenTaupeSurfaceVariant,
                onSurfaceVariant = accessibleSecondaryForeground(GoldenTaupeSurface, GoldenTaupeOnSurfaceVariant),
                surfaceContainerLowest = GoldenTaupeBg,
                surfaceContainerLow = blendColor(GoldenTaupeBg, GoldenTaupeSurface, 0.55f),
                surfaceContainer = GoldenTaupeSurface,
                surfaceContainerHigh = GoldenTaupeSurfaceVariant,
                surfaceContainerHighest = blendColor(GoldenTaupeSurfaceVariant, Color.White, 0.08f),
                outline = Color(0xFF6B6146),
                outlineVariant = Color(0xFF3E3828),
                error = StatusErrorDark,
                onError = contrastForeground(StatusErrorDark),
                errorContainer = Color(0xFF5E1B1B),
                onErrorContainer = Color(0xFFFFDAD6),
            )
        }

        AppThemeMode.GOLDEN_LIGHT -> {
            val rawPrimary = when (accentOption) {
                AccentColorOption.GOLDEN_TAUPE -> GoldenTaupeDeep
                AccentColorOption.LIME_GREEN -> BrandLimeGreenDeep
                else -> accent
            }
            val lightPrimary = accessibleAccentColor(rawPrimary, GoldenLightSurface, minRatio = 4.5f)
            val lightSecondary = accessibleAccentColor(GoldenTaupeSoft, GoldenLightSurface, minRatio = 4.5f)
            lightColorScheme(
                primary = lightPrimary,
                onPrimary = contrastForeground(lightPrimary),
                primaryContainer = GoldenTaupeContainerLight,
                onPrimaryContainer = accessibleForeground(GoldenTaupeContainerLight),
                secondary = lightSecondary,
                onSecondary = contrastForeground(lightSecondary),
                secondaryContainer = GoldenTaupeIvory,
                onSecondaryContainer = accessibleForeground(GoldenTaupeIvory),
                background = GoldenLightBackground,
                onBackground = GoldenLightOnSurface,
                surface = GoldenLightSurface,
                onSurface = GoldenLightOnSurface,
                surfaceVariant = GoldenLightSurfaceVariant,
                onSurfaceVariant = accessibleSecondaryForeground(GoldenLightSurface, GoldenLightOnSurfaceVariant),
                surfaceContainerLowest = Color.White,
                surfaceContainerLow = GoldenLightBackground,
                surfaceContainer = Color(0xFFF9F6E4),
                surfaceContainerHigh = GoldenLightSurfaceVariant,
                surfaceContainerHighest = Color(0xFFEBE4C4),
                outline = Color(0xFF8C8462),
                outlineVariant = Color(0xFFDAD3B4),
                error = StatusErrorLight,
                onError = Color.White,
                errorContainer = Color(0xFFFEE2E2),
                onErrorContainer = Color(0xFF7F1D1D),
            )
        }

        AppThemeMode.AMOLED_BLACK -> {
            val primary = accessibleAccentColor(accent, AmoledSurface, minRatio = 4.5f)
            val primaryContainer = if (accentOption == AccentColorOption.LIME_GREEN) {
                BrandLimeContainerDark
            } else {
                GoldenTaupeContainerDark
            }
            val secondaryContainer = Color(0xFF1A1D22)
            darkColorScheme(
                primary = primary,
                onPrimary = contrastForeground(primary),
                primaryContainer = primaryContainer,
                onPrimaryContainer = accessibleForeground(primaryContainer),
                secondary = GoldenTaupeSoft,
                onSecondary = contrastForeground(GoldenTaupeSoft),
                secondaryContainer = secondaryContainer,
                onSecondaryContainer = accessibleForeground(secondaryContainer),
                background = AmoledBackground,
                onBackground = GoldenDarkOnSurface,
                surface = AmoledSurface,
                onSurface = GoldenDarkOnSurface,
                surfaceVariant = AmoledSurfaceVariant,
                onSurfaceVariant = accessibleSecondaryForeground(AmoledSurface, GoldenDarkOnSurfaceVariant),
                surfaceContainerLowest = AmoledBackground,
                surfaceContainerLow = Color(0xFF070707),
                surfaceContainer = AmoledSurface,
                surfaceContainerHigh = AmoledSurfaceVariant,
                surfaceContainerHighest = Color(0xFF1F1E1A),
                outline = Color(0xFF524D3C),
                outlineVariant = Color(0xFF28251C),
                error = StatusErrorDark,
                onError = contrastForeground(StatusErrorDark),
                errorContainer = Color(0xFF5C1921),
                onErrorContainer = Color(0xFFFFDAD6),
            )
        }

        AppThemeMode.MINIMAL_WHITE -> {
            val rawPrimary = when (accentOption) {
                AccentColorOption.GOLDEN_TAUPE -> Color(0xFF1F2329)
                AccentColorOption.LIME_GREEN -> BrandLimeGreenDeep
                else -> accent
            }
            val primary = accessibleAccentColor(rawPrimary, MinimalWhiteSurface, minRatio = 4.5f)
            val secondary = Color(0xFF4B5563)
            val primaryContainer = Color(0xFFE9ECF2)
            val secondaryContainer = Color(0xFFF3F4F6)
            lightColorScheme(
                primary = primary,
                onPrimary = contrastForeground(primary),
                primaryContainer = primaryContainer,
                onPrimaryContainer = accessibleForeground(primaryContainer),
                secondary = secondary,
                onSecondary = contrastForeground(secondary),
                secondaryContainer = secondaryContainer,
                onSecondaryContainer = accessibleForeground(secondaryContainer),
                background = MinimalWhiteBackground,
                onBackground = MinimalWhiteOnSurface,
                surface = MinimalWhiteSurface,
                onSurface = MinimalWhiteOnSurface,
                surfaceVariant = MinimalWhiteSurfaceVariant,
                onSurfaceVariant = accessibleSecondaryForeground(MinimalWhiteSurface, MinimalWhiteOnSurfaceVariant),
                surfaceContainerLowest = Color.White,
                surfaceContainerLow = MinimalWhiteBackground,
                surfaceContainer = Color(0xFFF4F5F7),
                surfaceContainerHigh = MinimalWhiteSurfaceVariant,
                surfaceContainerHighest = Color(0xFFE5E7EC),
                outline = Color(0xFF9CA3AF),
                outlineVariant = Color(0xFFD9DCE3),
                error = StatusErrorLight,
                onError = Color.White,
                errorContainer = Color(0xFFFEE2E2),
                onErrorContainer = Color(0xFF7F1D1D),
            )
        }

        AppThemeMode.GRAPHITE -> {
            val primary = accessibleAccentColor(accent, GraphiteSurface, minRatio = 4.5f)
            val primaryContainer = Color(0xFF2E333D)
            val secondary = Color(0xFF94A3B8)
            val secondaryContainer = Color(0xFF2A2F38)
            darkColorScheme(
                primary = primary,
                onPrimary = contrastForeground(primary),
                primaryContainer = primaryContainer,
                onPrimaryContainer = accessibleForeground(primaryContainer),
                secondary = secondary,
                onSecondary = contrastForeground(secondary),
                secondaryContainer = secondaryContainer,
                onSecondaryContainer = accessibleForeground(secondaryContainer),
                background = GraphiteBackground,
                onBackground = GraphiteOnSurface,
                surface = GraphiteSurface,
                onSurface = GraphiteOnSurface,
                surfaceVariant = GraphiteSurfaceVariant,
                onSurfaceVariant = accessibleSecondaryForeground(GraphiteSurface, GraphiteOnSurfaceVariant),
                surfaceContainerLowest = GraphiteBackground,
                surfaceContainerLow = Color(0xFF181B20),
                surfaceContainer = GraphiteSurface,
                surfaceContainerHigh = GraphiteSurfaceVariant,
                surfaceContainerHighest = Color(0xFF30353E),
                outline = Color(0xFF565E6B),
                outlineVariant = Color(0xFF313741),
                error = StatusErrorDark,
                onError = contrastForeground(StatusErrorDark),
                errorContainer = Color(0xFF5C1921),
                onErrorContainer = Color(0xFFFFDAD6),
            )
        }

        AppThemeMode.OCEAN -> {
            val rawPrimary = if (accentOption == AccentColorOption.GOLDEN_TAUPE) OceanPrimary else accent
            val primary = accessibleAccentColor(rawPrimary, OceanSurface, minRatio = 4.5f)
            val secondary = Color(0xFF64D8CB)
            val secondaryContainer = Color(0xFF1A3348)
            darkColorScheme(
                primary = primary,
                onPrimary = contrastForeground(primary),
                primaryContainer = OceanContainer,
                onPrimaryContainer = accessibleForeground(OceanContainer),
                secondary = secondary,
                onSecondary = contrastForeground(secondary),
                secondaryContainer = secondaryContainer,
                onSecondaryContainer = accessibleForeground(secondaryContainer),
                background = OceanBackground,
                onBackground = OceanOnSurface,
                surface = OceanSurface,
                onSurface = OceanOnSurface,
                surfaceVariant = OceanSurfaceVariant,
                onSurfaceVariant = accessibleSecondaryForeground(OceanSurface, OceanOnSurfaceVariant),
                surfaceContainerLowest = OceanBackground,
                surfaceContainerLow = Color(0xFF111C29),
                surfaceContainer = OceanSurface,
                surfaceContainerHigh = OceanSurfaceVariant,
                surfaceContainerHighest = Color(0xFF283E57),
                outline = Color(0xFF476382),
                outlineVariant = Color(0xFF283D55),
                error = StatusErrorDark,
                onError = contrastForeground(StatusErrorDark),
                errorContainer = Color(0xFF5C1921),
                onErrorContainer = Color(0xFFFFDAD6),
            )
        }

        AppThemeMode.SAGE -> {
            val rawPrimary = when (accentOption) {
                AccentColorOption.GOLDEN_TAUPE -> SagePrimary
                AccentColorOption.LIME_GREEN -> BrandLimeGreenDeep
                else -> accent
            }
            val primary = accessibleAccentColor(rawPrimary, SageSurface, minRatio = 4.5f)
            val secondary = accessibleAccentColor(Color(0xFF446350), SageSurface, minRatio = 4.5f)
            val secondaryContainer = Color(0xFFE3EFE5)
            lightColorScheme(
                primary = primary,
                onPrimary = contrastForeground(primary),
                primaryContainer = SageContainer,
                onPrimaryContainer = accessibleForeground(SageContainer),
                secondary = secondary,
                onSecondary = contrastForeground(secondary),
                secondaryContainer = secondaryContainer,
                onSecondaryContainer = accessibleForeground(secondaryContainer),
                background = SageBackground,
                onBackground = SageOnSurface,
                surface = SageSurface,
                onSurface = SageOnSurface,
                surfaceVariant = SageSurfaceVariant,
                onSurfaceVariant = accessibleSecondaryForeground(SageSurface, SageOnSurfaceVariant),
                surfaceContainerLowest = Color.White,
                surfaceContainerLow = SageBackground,
                surfaceContainer = Color(0xFFEDF3EC),
                surfaceContainerHigh = SageSurfaceVariant,
                surfaceContainerHighest = Color(0xFFD7E2D6),
                outline = Color(0xFF7D9381),
                outlineVariant = Color(0xFFC5D5C7),
                error = StatusErrorLight,
                onError = Color.White,
                errorContainer = Color(0xFFFEE2E2),
                onErrorContainer = Color(0xFF7F1D1D),
            )
        }

        AppThemeMode.CUSTOM -> {
            val opaqueBg = customBackground.copy(alpha = 1f)
            val opaqueSurface = customSurface.copy(alpha = 1f)
            val darkBg = isColorDark(opaqueBg)
            val safeSurface = if (isColorDark(opaqueSurface) != darkBg) {
                blendColor(opaqueBg, if (darkBg) Color.White else Color.Black, 0.08f)
            } else {
                opaqueSurface
            }
            val onBg = accessibleForeground(opaqueBg)
            val onSurface = accessibleForeground(safeSurface)
            val surfaceVariant = blendColor(safeSurface, if (darkBg) Color.White else Color.Black, 0.10f)
            val surfaceLow = blendColor(opaqueBg, safeSurface, 0.55f)
            val surfaceHigh = blendColor(safeSurface, if (darkBg) Color.White else Color.Black, 0.12f)
            val surfaceHighest = blendColor(safeSurface, if (darkBg) Color.White else Color.Black, 0.18f)
            val safePrimary = accessibleAccentColor(customPrimary.copy(alpha = 1f), safeSurface, minRatio = 4.5f)
            val safeSecondary = accessibleAccentColor(customAccent.copy(alpha = 1f), safeSurface, minRatio = 4.5f)
            val primaryContainer = blendColor(safeSurface, safePrimary, 0.24f)
            val onSurfaceVar = accessibleSecondaryForeground(
                safeSurface,
                if (darkBg) MidnightOnSurfaceVariant else Color(0xFF4B4D54),
            )
            if (darkBg) {
                darkColorScheme(
                    primary = safePrimary,
                    onPrimary = contrastForeground(safePrimary),
                    primaryContainer = primaryContainer,
                    onPrimaryContainer = accessibleForeground(primaryContainer),
                    secondary = safeSecondary,
                    onSecondary = contrastForeground(safeSecondary),
                    secondaryContainer = surfaceVariant,
                    onSecondaryContainer = accessibleForeground(surfaceVariant),
                    background = opaqueBg,
                    onBackground = onBg,
                    surface = safeSurface,
                    onSurface = onSurface,
                    surfaceVariant = surfaceVariant,
                    onSurfaceVariant = onSurfaceVar,
                    surfaceContainerLowest = opaqueBg,
                    surfaceContainerLow = surfaceLow,
                    surfaceContainer = safeSurface,
                    surfaceContainerHigh = surfaceHigh,
                    surfaceContainerHighest = surfaceHighest,
                    outline = blendColor(safeSurface, onSurface, 0.35f),
                    outlineVariant = blendColor(safeSurface, onSurface, 0.18f),
                    error = StatusErrorDark,
                    onError = contrastForeground(StatusErrorDark),
                    errorContainer = Color(0xFF5C1921),
                    onErrorContainer = Color(0xFFFFDAD6),
                )
            } else {
                lightColorScheme(
                    primary = safePrimary,
                    onPrimary = contrastForeground(safePrimary),
                    primaryContainer = primaryContainer,
                    onPrimaryContainer = accessibleForeground(primaryContainer),
                    secondary = safeSecondary,
                    onSecondary = contrastForeground(safeSecondary),
                    secondaryContainer = surfaceVariant,
                    onSecondaryContainer = accessibleForeground(surfaceVariant),
                    background = opaqueBg,
                    onBackground = onBg,
                    surface = safeSurface,
                    onSurface = onSurface,
                    surfaceVariant = surfaceVariant,
                    onSurfaceVariant = onSurfaceVar,
                    surfaceContainerLowest = safeSurface,
                    surfaceContainerLow = surfaceLow,
                    surfaceContainer = blendColor(safeSurface, opaqueBg, 0.4f),
                    surfaceContainerHigh = surfaceHigh,
                    surfaceContainerHighest = surfaceHighest,
                    outline = blendColor(safeSurface, onSurface, 0.38f),
                    outlineVariant = blendColor(safeSurface, onSurface, 0.18f),
                    error = StatusErrorLight,
                    onError = Color.White,
                    errorContainer = Color(0xFFFEE2E2),
                    onErrorContainer = Color(0xFF7F1D1D),
                )
            }
        }

        AppThemeMode.MATERIAL_DYNAMIC -> {
            if (systemDark) {
                buildColorScheme(AppThemeMode.MIDNIGHT_GLASS, accentOption)
            } else {
                buildColorScheme(AppThemeMode.GOLDEN_LIGHT, accentOption)
            }
        }

        AppThemeMode.GOLDEN_DARK -> {
            val primary = accessibleAccentColor(accent, GoldenDarkSurface, minRatio = 4.5f)
            val secondaryContainer = Color(0xFF2E291B)
            darkColorScheme(
                primary = primary,
                onPrimary = contrastForeground(primary),
                primaryContainer = GoldenTaupeContainerDark,
                onPrimaryContainer = accessibleForeground(GoldenTaupeContainerDark),
                secondary = GoldenTaupeSoft,
                onSecondary = contrastForeground(GoldenTaupeSoft),
                secondaryContainer = secondaryContainer,
                onSecondaryContainer = accessibleForeground(secondaryContainer),
                background = GoldenDarkBackground,
                onBackground = GoldenDarkOnSurface,
                surface = GoldenDarkSurface,
                onSurface = GoldenDarkOnSurface,
                surfaceVariant = GoldenDarkSurfaceVariant,
                onSurfaceVariant = accessibleSecondaryForeground(GoldenDarkSurface, GoldenDarkOnSurfaceVariant),
                surfaceContainerLowest = GoldenDarkBackground,
                surfaceContainerLow = Color(0xFF17140E),
                surfaceContainer = GoldenDarkSurface,
                surfaceContainerHigh = GoldenDarkSurfaceVariant,
                surfaceContainerHighest = Color(0xFF332E22),
                outline = Color(0xFF635B44),
                outlineVariant = Color(0xFF353023),
                error = StatusErrorDark,
                onError = contrastForeground(StatusErrorDark),
                errorContainer = Color(0xFF5C1921),
                onErrorContainer = Color(0xFFFFDAD6),
            )
        }
    }
}

fun isColorDark(color: Color): Boolean = color.luminance() < 0.35f

fun compositeOver(foreground: Color, background: Color): Color {
    val alpha = foreground.alpha.coerceIn(0f, 1f)
    if (alpha >= 0.999f) return foreground.copy(alpha = 1f)
    val bgAlpha = background.alpha.coerceIn(0f, 1f)
    val outAlpha = alpha + bgAlpha * (1f - alpha)
    if (outAlpha <= 0.0001f) return Color.Transparent
    val r = (foreground.red * alpha + background.red * bgAlpha * (1f - alpha)) / outAlpha
    val g = (foreground.green * alpha + background.green * bgAlpha * (1f - alpha)) / outAlpha
    val b = (foreground.blue * alpha + background.blue * bgAlpha * (1f - alpha)) / outAlpha
    return Color(r.coerceIn(0f, 1f), g.coerceIn(0f, 1f), b.coerceIn(0f, 1f), outAlpha.coerceIn(0f, 1f))
}

fun wcagContrastRatio(foreground: Color, background: Color): Float {
    val effectiveFg = if (foreground.alpha < 1f) compositeOver(foreground, background) else foreground
    val l1 = effectiveFg.luminance()
    val l2 = background.luminance()
    return (maxOf(l1, l2) + 0.05f) / (minOf(l1, l2) + 0.05f)
}

fun contrastForeground(background: Color): Color =
    accessibleForeground(background, preferredDark = BrandLimeOnDark, preferredLight = Color(0xFFFFFFFF), minRatio = 4.5f)

fun accessibleForeground(
    background: Color,
    preferredDark: Color = BrandLimeOnDark,
    preferredLight: Color = MidnightOnSurface,
    minRatio: Float = 4.5f,
): Color {
    val darkContrast = wcagContrastRatio(preferredDark, background)
    val lightContrast = wcagContrastRatio(preferredLight, background)
    val chosen = if (lightContrast >= darkContrast) preferredLight else preferredDark
    if (wcagContrastRatio(chosen, background) >= minRatio) return chosen
    val pureWhite = Color(0xFFFFFFFF)
    val pureBlack = Color(0xFF000000)
    return if (wcagContrastRatio(pureWhite, background) >= wcagContrastRatio(pureBlack, background)) {
        pureWhite
    } else {
        pureBlack
    }
}

fun accessibleSecondaryForeground(
    background: Color,
    preferred: Color,
    minRatio: Float = 4.5f,
): Color {
    if (wcagContrastRatio(preferred, background) >= minRatio) return preferred
    val target = accessibleForeground(background, minRatio = minRatio)
    for (step in 1..12) {
        val candidate = lerp(preferred, target, step / 12f)
        if (wcagContrastRatio(candidate, background) >= minRatio) return candidate
    }
    return target
}

fun accessibleAccentColor(
    accent: Color,
    background: Color,
    minRatio: Float = 4.5f,
): Color {
    if (wcagContrastRatio(accent, background) >= minRatio) return accent
    val toward = if (isColorDark(background)) Color(0xFFFFFFFF) else Color(0xFF000000)
    for (step in 1..16) {
        val shifted = lerp(accent, toward, step / 16f)
        if (wcagContrastRatio(shifted, background) >= minRatio) return shifted
    }
    return accessibleForeground(background, minRatio = minRatio)
}

private fun blendColor(base: Color, overlay: Color, ratio: Float): Color =
    lerp(base, overlay, ratio.coerceIn(0f, 1f))


