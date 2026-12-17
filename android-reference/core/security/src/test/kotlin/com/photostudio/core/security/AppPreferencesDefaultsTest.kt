package com.photostudio.core.security

import com.photostudio.core.model.AccentColorOption
import com.photostudio.core.model.AppThemeMode
import com.photostudio.core.model.CornerRadiusOption
import com.photostudio.core.model.InstallationType
import com.photostudio.core.model.LibraryScope
import com.photostudio.core.model.NavDestination
import com.photostudio.core.model.NavigationStyleOption
import com.photostudio.core.model.PerformanceMode
import com.photostudio.core.model.VisualEffectsMode
import kotlinx.serialization.json.Json
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class AppPreferencesDefaultsTest {

    @Test
    fun `default preferences start in standalone phone gallery mode with Midnight Glass, Lime Green, and privacy-safe map`() {
        val defaults = AppPreferences()
        assertEquals(AppThemeMode.MIDNIGHT_GLASS, defaults.themeMode)
        assertEquals(AccentColorOption.LIME_GREEN, defaults.accentColor)
        assertEquals(VisualEffectsMode.AUTOMATIC, defaults.visualEffectsMode)
        assertEquals(NavigationStyleOption.FLOATING, defaults.navigationStyle)
        assertEquals(CornerRadiusOption.ROUNDED, defaults.cornerRadius)
        assertEquals(NavDestination.GALLERY, defaults.startupTab)
        assertEquals(LibraryScope.PHONE, defaults.lastLibraryScope)
        assertEquals(PerformanceMode.AUTOMATIC, defaults.performanceMode)
        assertFalse(defaults.contractMockModeEnabled)
        assertTrue(defaults.autoReconnectEnabled)
        assertFalse(defaults.osmTilesConsent)
        assertFalse(defaults.chargingOnlyBackup)
        assertFalse(defaults.showHiddenAlbums)
        assertEquals(0, defaults.vaultAutoLockSeconds)
        assertFalse(defaults.onlineTaskManagerEnabled)
        assertEquals("", defaults.onlineTaskManagerUrl)
        assertEquals(3, defaults.galleryColumnCount)
        assertEquals(30, defaults.trashRetentionDays)
        assertTrue(defaults.pinnedNavDestinations.contains(NavDestination.GALLERY))
        assertTrue(defaults.pinnedNavDestinations.contains(NavDestination.MORE))
    }

    @Test
    fun `persisted mobile session flags 16-char legacy pins for migration and validates 64-char pins`() {
        val legacySession = PersistedMobileSession(
            baseUrl = "https://192.168.1.40:8765",
            host = "192.168.1.40",
            port = 8765,
            serverName = "PhotoStudio-Ubuntu",
            deviceId = "mob_sec_001",
            authToken = "tok_abc123",
            certSha256Prefix = "0123456789abcdef",
            installationId = "inst_sf_01",
            installationType = InstallationType.SECURE_FOLDER,
            backupDestDir = "Mobile_Backups/S23FE_secure_folder",
            approvalStatus = "approved",
            permissions = mapOf("browse_library" to true, "upload_media" to true),
            controllerVersion = "7.0.0",
            pairedEpochMs = 1_764_600_000_000L,
            isMockSession = false,
        )
        assertTrue(legacySession.requiresLegacyPinMigration)
        assertFalse(legacySession.hasVerifiedFullSha256Pin)

        val fullSha256 = "337C:6018:DD95:155B:973B:2588:0B5F:52F5:9F00:026E:047B:8963:EB61:6837:6FDA:D9BD"
        val upgradedSession = legacySession.copy(certSha256Prefix = fullSha256)
        assertFalse(upgradedSession.requiresLegacyPinMigration)
        assertTrue(upgradedSession.hasVerifiedFullSha256Pin)
        assertEquals(
            "337c6018dd95155b973b25880b5f52f59f00026e047b8963eb6168376fdad9bd",
            upgradedSession.normalizedCertPin,
        )

        val json = Json { ignoreUnknownKeys = true }
        val decoded = json.decodeFromString<PersistedMobileSession>(json.encodeToString(upgradedSession))
        assertEquals(upgradedSession, decoded)
        assertEquals(InstallationType.SECURE_FOLDER, decoded.installationType)
    }
}
