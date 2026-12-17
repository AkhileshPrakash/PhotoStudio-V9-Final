package com.photostudio.gallery

import android.os.Build
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.luminance
import com.photostudio.core.model.AccentColorOption
import com.photostudio.core.model.AppModule
import com.photostudio.core.model.AppThemeMode
import com.photostudio.core.model.CornerRadiusOption
import com.photostudio.core.model.GalleryLayoutMode
import com.photostudio.core.model.ModuleCategory
import com.photostudio.core.model.NavDestination
import com.photostudio.core.model.NavigationStyleOption
import com.photostudio.core.model.TimelineGroupingMode
import com.photostudio.core.model.VisualEffectsMode
import com.photostudio.core.security.AppPreferences
import com.photostudio.gallery.ui.gallery.GalleryViewModel
import com.photostudio.gallery.ui.theme.BrandLimeGreen
import com.photostudio.gallery.ui.theme.BrandLimeOnDark
import com.photostudio.gallery.ui.theme.MidnightBgDeep
import com.photostudio.gallery.ui.theme.MidnightOnSurface
import com.photostudio.gallery.ui.theme.MidnightSurfacePrimary
import com.photostudio.gallery.ui.theme.ResolvedVisualEffectsMode
import com.photostudio.gallery.ui.theme.accessibleAccentColor
import com.photostudio.gallery.ui.theme.accessibleForeground
import com.photostudio.gallery.ui.theme.buildColorScheme
import com.photostudio.gallery.ui.theme.compositeOver
import com.photostudio.gallery.ui.theme.contrastForeground
import com.photostudio.gallery.ui.theme.resolveVisualEffectsMode
import com.photostudio.gallery.ui.theme.wcagContrastRatio
import java.time.LocalDate
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class ThemeAndNavDesignSystemTest {

    private fun wcagContrast(fg: Color, bg: Color): Float = wcagContrastRatio(fg, bg)

    @Test
    fun `all theme modes and accents produce WCAG AA contrast across surfaces`() {
        AppThemeMode.entries.forEach { mode ->
            AccentColorOption.entries.forEach { accent ->
                val scheme = buildColorScheme(mode = mode, accentOption = accent, systemDark = mode.isDarkSurface)
                val pairs = listOf(
                    "onPrimary/primary" to (scheme.onPrimary to scheme.primary),
                    "onSecondary/secondary" to (scheme.onSecondary to scheme.secondary),
                    "onBackground/background" to (scheme.onBackground to scheme.background),
                    "onSurface/surface" to (scheme.onSurface to scheme.surface),
                    "onSurfaceVariant/surface" to (scheme.onSurfaceVariant to scheme.surface),
                    "onPrimaryContainer/primaryContainer" to (scheme.onPrimaryContainer to scheme.primaryContainer),
                    "onSecondaryContainer/secondaryContainer" to (scheme.onSecondaryContainer to scheme.secondaryContainer),
                    "onErrorContainer/errorContainer" to (scheme.onErrorContainer to scheme.errorContainer),
                )
                pairs.forEach { (label, colors) ->
                    val ratio = wcagContrast(colors.first, colors.second)
                    assertTrue(
                        "WCAG AA contrast < 4.5 for $mode + $accent ($label): $ratio",
                        ratio >= 4.5f,
                    )
                }
            }
        }
        val midnightScheme = buildColorScheme(
            mode = AppThemeMode.MIDNIGHT_GLASS,
            accentOption = AccentColorOption.LIME_GREEN,
            systemDark = true,
        )
        assertEquals(MidnightBgDeep, midnightScheme.background)
        assertEquals(MidnightSurfacePrimary, midnightScheme.surface)
        assertEquals(BrandLimeGreen, midnightScheme.primary)
        assertEquals(BrandLimeOnDark, midnightScheme.onPrimary)
        assertTrue(wcagContrast(midnightScheme.onPrimary, midnightScheme.primary) >= 10.0f)
        assertTrue(wcagContrast(MidnightOnSurface, MidnightSurfacePrimary) >= 10.0f)

        val whiteFg = contrastForeground(Color(0xFF1F2329))
        val darkFg = contrastForeground(Color(0xFFFDFBD4))
        assertTrue(wcagContrast(whiteFg, Color(0xFF1F2329)) > 10.0f)
        assertTrue(wcagContrast(darkFg, Color(0xFFFDFBD4)) > 10.0f)

        val compositedGlass = compositeOver(Color(0xFF152030).copy(alpha = 0.72f), MidnightBgDeep)
        val glassFg = accessibleForeground(compositedGlass)
        assertTrue(wcagContrast(glassFg, compositedGlass) >= 10.0f)
        val adjustedYellowOnWhite = accessibleAccentColor(Color(0xFFFFEB3B), Color(0xFFFFFFFF))
        assertTrue(wcagContrast(adjustedYellowOnWhite, Color(0xFFFFFFFF)) >= 4.5f)
    }

    @Test
    fun `visual effects mode resolves automatically and honors manual overrides`() {
        assertEquals(
            ResolvedVisualEffectsMode.PREMIUM_GLASS,
            resolveVisualEffectsMode(VisualEffectsMode.AUTOMATIC, isLowRamDevice = false, sdkInt = Build.VERSION_CODES.S),
        )
        assertEquals(
            ResolvedVisualEffectsMode.BALANCED_GLASS,
            resolveVisualEffectsMode(VisualEffectsMode.AUTOMATIC, isLowRamDevice = false, sdkInt = Build.VERSION_CODES.R),
        )
        assertEquals(
            ResolvedVisualEffectsMode.PERFORMANCE,
            resolveVisualEffectsMode(VisualEffectsMode.AUTOMATIC, isLowRamDevice = true, sdkInt = Build.VERSION_CODES.TIRAMISU),
        )
        assertEquals(
            ResolvedVisualEffectsMode.PERFORMANCE,
            resolveVisualEffectsMode(VisualEffectsMode.PERFORMANCE, isLowRamDevice = false, sdkInt = Build.VERSION_CODES.TIRAMISU),
        )
        assertEquals(
            ResolvedVisualEffectsMode.PREMIUM_GLASS,
            resolveVisualEffectsMode(VisualEffectsMode.PREMIUM_GLASS, isLowRamDevice = true, sdkInt = Build.VERSION_CODES.Q),
        )
    }

    @Test
    fun `module catalog preserves core non-hideable modules and all categories`() {
        assertEquals(23, AppModule.entries.size)
        assertFalse(AppModule.PHOTOS.canHide)
        assertFalse(AppModule.SETTINGS.canHide)
        assertTrue(AppModule.PRIVATE_VAULT.canHide)
        assertTrue(AppModule.PC_CONTROLLER.canHide)

        val representedCategories = AppModule.entries.map { it.category }.toSet()
        assertEquals(ModuleCategory.entries.toSet(), representedCategories)
    }

    @Test
    fun `default preferences preserve bottom navigation and adopt Midnight Glass Bento defaults`() {
        val defaults = AppPreferences()
        assertEquals(
            listOf(
                NavDestination.GALLERY,
                NavDestination.ALBUMS,
                NavDestination.PEOPLE,
                NavDestination.PC_CONTROLLER,
                NavDestination.MORE,
            ),
            defaults.pinnedNavDestinations,
        )
        assertEquals(AppThemeMode.MIDNIGHT_GLASS, defaults.themeMode)
        assertEquals(AccentColorOption.LIME_GREEN, defaults.accentColor)
        assertEquals(VisualEffectsMode.AUTOMATIC, defaults.visualEffectsMode)
        assertEquals(NavigationStyleOption.FLOATING, defaults.navigationStyle)
        assertEquals(CornerRadiusOption.ROUNDED, defaults.cornerRadius)
        assertEquals(GalleryLayoutMode.TIMELINE_GRID, defaults.galleryLayoutMode)
        assertEquals(TimelineGroupingMode.DAY, defaults.timelineGrouping)
        assertTrue(defaults.hiddenModules.isEmpty())
    }

    @Test
    fun `timeline grouping modes format day month and year headers deterministically`() {
        val sampleDay = LocalDate.of(2026, 6, 15).toEpochDay()
        val dayLabel = GalleryViewModel.formatTimelineDateHeader(sampleDay, "Today", "Yesterday", TimelineGroupingMode.DAY)
        val monthLabel = GalleryViewModel.formatTimelineDateHeader(sampleDay, "Today", "Yesterday", TimelineGroupingMode.MONTH)
        val yearLabel = GalleryViewModel.formatTimelineDateHeader(sampleDay, "Today", "Yesterday", TimelineGroupingMode.YEAR)

        assertTrue(dayLabel.contains("2026"))
        assertEquals("June 2026", monthLabel)
        assertEquals("2026", yearLabel)
    }
}
