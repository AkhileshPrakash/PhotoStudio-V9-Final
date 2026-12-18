package com.photostudio.gallery

import androidx.compose.ui.graphics.Color
import com.photostudio.core.model.AccentColorOption
import com.photostudio.core.model.AppThemeMode
import com.photostudio.gallery.ui.SettingsCatalog
import com.photostudio.gallery.ui.SettingsCategory
import com.photostudio.gallery.ui.buildRedactedDiagnosticReport
import com.photostudio.gallery.ui.searchSettings
import com.photostudio.gallery.ui.theme.PhotoStudioDesignTokens
import com.photostudio.gallery.ui.theme.ResolvedVisualEffectsMode
import com.photostudio.gallery.ui.theme.StatusCoolingDark
import com.photostudio.gallery.ui.theme.StatusCoolingLight
import com.photostudio.gallery.ui.theme.StatusErrorDark
import com.photostudio.gallery.ui.theme.StatusErrorLight
import com.photostudio.gallery.ui.theme.StatusInfoDark
import com.photostudio.gallery.ui.theme.StatusInfoLight
import com.photostudio.gallery.ui.theme.StatusSuccessDark
import com.photostudio.gallery.ui.theme.StatusSuccessLight
import com.photostudio.gallery.ui.theme.StatusWarningDark
import com.photostudio.gallery.ui.theme.StatusWarningLight
import com.photostudio.gallery.ui.theme.accessibleAccentColor
import com.photostudio.gallery.ui.theme.accessibleForeground
import com.photostudio.gallery.ui.theme.buildColorScheme
import com.photostudio.gallery.ui.theme.compositeOver
import com.photostudio.gallery.ui.theme.wcagContrastRatio
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class SettingsReorganizationAndContrastTest {

    @Test
    fun `settings overview defines exactly 17 system-style categories in order`() {
        val expectedTitles = listOf(
            "Theme",
            "Navigation",
            "Gallery",
            "Media viewer",
            "Editors",
            "Connections",
            "Backup & sync",
            "People & AI",
            "Workers",
            "Privacy & security",
            "Storage",
            "Performance",
            "Notifications",
            "Language",
            "Updates",
            "Help & diagnostics",
            "About",
        )
        assertEquals(17, SettingsCategory.entries.size)
        assertEquals(expectedTitles, SettingsCategory.entries.map { it.title })
    }

    @Test
    fun `settings search routes user queries directly to matching categories`() {
        val wifiMatches = searchSettings("wi-fi").map { it.category }
        assertTrue(wifiMatches.contains(SettingsCategory.CONNECTIONS))
        assertTrue(wifiMatches.contains(SettingsCategory.BACKUP_SYNC))

        assertTrue(searchSettings("color").any { it.category == SettingsCategory.THEME })
        assertTrue(searchSettings("backup").any { it.category == SettingsCategory.BACKUP_SYNC })
        assertTrue(searchSettings("password").any { it.category == SettingsCategory.PRIVACY_SECURITY })
        assertTrue(searchSettings("storage").any { it.category == SettingsCategory.STORAGE })
        assertTrue(searchSettings("notifications").any { it.category == SettingsCategory.NOTIFICATIONS })
        assertTrue(searchSettings("licenses").any { it.category == SettingsCategory.ABOUT })
        assertTrue(searchSettings("").isEmpty())
        assertTrue(SettingsCatalog.openSourceLicenses.isNotEmpty())
    }

    @Test
    fun `redacted diagnostic report omits sensitive secrets and masks installation id`() {
        val report = buildRedactedDiagnosticReport(
            appVersionName = "0.2.0-rc2",
            appVersionCode = 3,
            contractVersion = "1.1.1-ps7.0.0",
            apiVersion = "1.1.1-ps7.0.0",
            installationType = "normal",
            installationId = "abcd1234-secret-uuid-9999",
            themeModeName = "Midnight Glass",
            accentName = "Lime Green",
            visualEffectsName = "PREMIUM_GLASS",
            deviceSummary = "Samsung Galaxy S23 FE",
            androidRelease = "15",
            sdkInt = 35,
            storageMode = "FULL_MEDIA",
            profileMode = "PERSONAL",
            connectionStateLabel = "Connected",
            diagnosticsProbeSummary = "Health 200 OK (12ms)",
        )
        assertTrue(report.contains("0.2.0-rc2"))
        assertTrue(report.contains("abcd1234***"))
        assertFalse(report.contains("secret-uuid-9999"))
        assertTrue(report.contains("Auth tokens, TLS pins, and Vault credentials are omitted"))
    }

    @Test
    fun `composited translucent glass surfaces and extreme custom themes preserve WCAG AA contrast`() {
        val effectsTiers = listOf(
            ResolvedVisualEffectsMode.PREMIUM_GLASS,
            ResolvedVisualEffectsMode.BALANCED_GLASS,
            ResolvedVisualEffectsMode.PERFORMANCE,
        )
        AppThemeMode.entries.forEach { mode ->
            val scheme = buildColorScheme(
                mode = mode,
                accentOption = AccentColorOption.LIME_GREEN,
                systemDark = mode.isDarkSurface,
            )
            effectsTiers.forEach { tier ->
                val tokens = PhotoStudioDesignTokens(isDark = mode.isDarkSurface, resolvedEffects = tier)
                val primaryGlassBg = compositeOver(
                    scheme.surface.copy(alpha = tokens.glassPrimarySurfaceAlpha),
                    scheme.background,
                )
                val secondaryGlassBg = compositeOver(
                    scheme.surfaceVariant.copy(alpha = tokens.glassSecondarySurfaceAlpha),
                    scheme.background,
                )
                val navGlassBg = compositeOver(
                    scheme.surfaceContainerHigh.copy(alpha = tokens.glassNavAlpha),
                    scheme.background,
                )
                assertTrue(wcagContrastRatio(accessibleForeground(primaryGlassBg), primaryGlassBg) >= 4.5f)
                assertTrue(wcagContrastRatio(accessibleForeground(secondaryGlassBg), secondaryGlassBg) >= 4.5f)
                assertTrue(wcagContrastRatio(accessibleForeground(navGlassBg), navGlassBg) >= 4.5f)
            }
        }

        val brightCustom = buildColorScheme(
            mode = AppThemeMode.CUSTOM,
            accentOption = AccentColorOption.WARM_AMBER,
            customPrimary = Color(0xFFFFFF00),
            customAccent = Color(0xFF00FFAA),
            customBackground = Color(0xFFFFFFFF),
            customSurface = Color(0xFFFDFDFD),
        )
        assertTrue(wcagContrastRatio(brightCustom.onPrimary, brightCustom.primary) >= 4.5f)
        assertTrue(wcagContrastRatio(brightCustom.onBackground, brightCustom.background) >= 4.5f)
        assertTrue(wcagContrastRatio(brightCustom.onSurface, brightCustom.surface) >= 4.5f)
        assertTrue(wcagContrastRatio(brightCustom.primary, brightCustom.surface) >= 4.5f)

        val darkCustom = buildColorScheme(
            mode = AppThemeMode.CUSTOM,
            accentOption = AccentColorOption.SLATE_BLUE,
            customPrimary = Color(0xFF0B1220),
            customAccent = Color(0xFF112244),
            customBackground = Color(0xFF050505),
            customSurface = Color(0xFF101318),
        )
        assertTrue(wcagContrastRatio(darkCustom.onPrimary, darkCustom.primary) >= 4.5f)
        assertTrue(wcagContrastRatio(darkCustom.onBackground, darkCustom.background) >= 4.5f)
        assertTrue(wcagContrastRatio(darkCustom.onSurface, darkCustom.surface) >= 4.5f)
    }

    @Test
    fun `status colors adapt cleanly for high contrast on dark and light surfaces`() {
        val darkSurface = Color(0xFF152030)
        val lightSurface = Color(0xFFFFFFFF)
        listOf(StatusSuccessDark, StatusWarningDark, StatusErrorDark, StatusInfoDark, StatusCoolingDark).forEach { color ->
            val resolved = accessibleAccentColor(color, darkSurface, minRatio = 4.5f)
            assertTrue(wcagContrastRatio(resolved, darkSurface) >= 4.5f)
        }
        listOf(StatusSuccessLight, StatusWarningLight, StatusErrorLight, StatusInfoLight, StatusCoolingLight).forEach { color ->
            val resolved = accessibleAccentColor(color, lightSurface, minRatio = 4.5f)
            assertTrue(wcagContrastRatio(resolved, lightSurface) >= 4.5f)
        }
    }
}
