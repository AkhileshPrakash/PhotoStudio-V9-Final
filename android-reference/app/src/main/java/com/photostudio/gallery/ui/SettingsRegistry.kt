package com.photostudio.gallery.ui

import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.AutoAwesome
import androidx.compose.material.icons.outlined.CloudSync
import androidx.compose.material.icons.outlined.Computer
import androidx.compose.material.icons.outlined.DashboardCustomize
import androidx.compose.material.icons.outlined.Edit
import androidx.compose.material.icons.outlined.HealthAndSafety
import androidx.compose.material.icons.outlined.Info
import androidx.compose.material.icons.outlined.Language
import androidx.compose.material.icons.outlined.Lock
import androidx.compose.material.icons.outlined.Memory
import androidx.compose.material.icons.outlined.Notifications
import androidx.compose.material.icons.outlined.Palette
import androidx.compose.material.icons.outlined.People
import androidx.compose.material.icons.outlined.PhotoLibrary
import androidx.compose.material.icons.outlined.Slideshow
import androidx.compose.material.icons.outlined.Speed
import androidx.compose.material.icons.outlined.Storage
import androidx.compose.material.icons.outlined.SystemUpdate
import androidx.compose.ui.graphics.vector.ImageVector

enum class SettingsCategory(
    val title: String,
    val subtitle: String,
    val keywords: String,
) {
    THEME(
        title = "Theme",
        subtitle = "Midnight Glass, 11 presets, 7 accents, cards & typography",
        keywords = "theme color colour accent midnight glass lime green golden taupe amoled dark light custom palette reset font typography card radius icons",
    ),
    NAVIGATION(
        title = "Navigation",
        subtitle = "Floating pill, bar style, startup screen & pinned modules",
        keywords = "navigation floating pill compact standard bar tab startup screen modules customizer hide pin reorder",
    ),
    GALLERY(
        title = "Gallery",
        subtitle = "Timeline grouping, masonry/grid, columns, folders & trash",
        keywords = "gallery timeline grouping day month year masonry grid columns spacing sort badges hidden albums trash retention folders saf",
    ),
    MEDIA_VIEWER(
        title = "Media viewer",
        subtitle = "Fullscreen gestures, Media3 playback & Cast / DLNA status",
        keywords = "media viewer fullscreen zoom gesture playback exoplayer cast dlna slideshow exif",
    ),
    EDITORS(
        title = "Editors",
        subtitle = "Non-destructive photo copies, video export & PC upload",
        keywords = "editors photo editor video editor crop trim rotate export jpeg media3 copy upload",
    ),
    CONNECTIONS(
        title = "Connections",
        subtitle = "Ubuntu PC controller pairing, Wi-Fi auto-reconnect & port 8770",
        keywords = "connections pc controller ubuntu wifi wi-fi lan pairing tls sha256 auto reconnect tailscale port 8770 task manager",
    ),
    BACKUP_SYNC(
        title = "Backup & sync",
        subtitle = "Auto-backup schedule, Wi-Fi/charging gates & conflict policy",
        keywords = "backup sync auto-backup wifi wi-fi unmetered charging conflict keep both skip upload rules",
    ),
    PEOPLE_AI(
        title = "People & AI",
        subtitle = "Face profiles, AI review queue & auto-download subscriptions",
        keywords = "people ai face recognition review queue confidence profiles subscriptions",
    ),
    WORKERS(
        title = "Workers",
        subtitle = "Distributed compute nodes, queue status & Wake-on-LAN",
        keywords = "workers gpu cpu compute nodes queue tasks wake on lan wol",
    ),
    PRIVACY_SECURITY(
        title = "Privacy & security",
        subtitle = "Private Vault lock timer, password/PIN, biometrics & map consent",
        keywords = "privacy security vault password pin passkey biometric auto lock aes gcm openstreetmap osm tiles consent",
    ),
    STORAGE(
        title = "Storage",
        subtitle = "Device storage breakdown, thumbnail cache & duplicate scan",
        keywords = "storage space disk thumbnail cache clear duplicates trash footprint",
    ),
    PERFORMANCE(
        title = "Performance",
        subtitle = "Visual effects tier, thermal profile, motion & haptics",
        keywords = "performance visual effects glass blur battery thermal animation motion compact layout density haptics",
    ),
    NOTIFICATIONS(
        title = "Notifications",
        subtitle = "Sync alerts, update notifications & Android channels",
        keywords = "notifications alerts channels permission sync updates",
    ),
    LANGUAGE(
        title = "Language",
        subtitle = "App language (English / Tamil) & Android locale settings",
        keywords = "language locale english tamil translation",
    ),
    UPDATES(
        title = "Updates",
        subtitle = "Signed APK release checks & version status",
        keywords = "updates apk self updater signature version release",
    ),
    HELP_DIAGNOSTICS(
        title = "Help & diagnostics",
        subtitle = "Device capabilities, connection probes & diagnostic report",
        keywords = "help diagnostics probes logs report copy share capability device api android network",
    ),
    ABOUT(
        title = "About",
        subtitle = "App version, API contract & open-source licenses",
        keywords = "about version contract package photostudio open source licenses",
    ),
}

fun SettingsCategory.icon(): ImageVector = when (this) {
    SettingsCategory.THEME -> Icons.Outlined.Palette
    SettingsCategory.NAVIGATION -> Icons.Outlined.DashboardCustomize
    SettingsCategory.GALLERY -> Icons.Outlined.PhotoLibrary
    SettingsCategory.MEDIA_VIEWER -> Icons.Outlined.Slideshow
    SettingsCategory.EDITORS -> Icons.Outlined.Edit
    SettingsCategory.CONNECTIONS -> Icons.Outlined.Computer
    SettingsCategory.BACKUP_SYNC -> Icons.Outlined.CloudSync
    SettingsCategory.PEOPLE_AI -> Icons.Outlined.People
    SettingsCategory.WORKERS -> Icons.Outlined.Memory
    SettingsCategory.PRIVACY_SECURITY -> Icons.Outlined.Lock
    SettingsCategory.STORAGE -> Icons.Outlined.Storage
    SettingsCategory.PERFORMANCE -> Icons.Outlined.Speed
    SettingsCategory.NOTIFICATIONS -> Icons.Outlined.Notifications
    SettingsCategory.LANGUAGE -> Icons.Outlined.Language
    SettingsCategory.UPDATES -> Icons.Outlined.SystemUpdate
    SettingsCategory.HELP_DIAGNOSTICS -> Icons.Outlined.HealthAndSafety
    SettingsCategory.ABOUT -> Icons.Outlined.Info
}

data class SettingsSearchEntry(
    val id: String,
    val category: SettingsCategory,
    val title: String,
    val subtitle: String,
    val keywords: String,
)

data class OpenSourceLicenseEntry(
    val library: String,
    val license: String,
    val purpose: String,
)

object SettingsCatalog {
    val searchEntries: List<SettingsSearchEntry> = listOf(
        SettingsSearchEntry(
            id = "theme_presets_color",
            category = SettingsCategory.THEME,
            title = "Theme presets & accent color",
            subtitle = "Midnight Glass, Lime Green, custom color palette",
            keywords = "theme preset color colour accent lime green midnight golden amoled dark light custom",
        ),
        SettingsSearchEntry(
            id = "theme_reset",
            category = SettingsCategory.THEME,
            title = "Reset theme to default",
            subtitle = "Restore Midnight Glass + Lime Green defaults",
            keywords = "reset theme default midnight glass",
        ),
        SettingsSearchEntry(
            id = "theme_typography",
            category = SettingsCategory.THEME,
            title = "Typography scale & card styling",
            subtitle = "Text scale, card style, corner radius, icon style",
            keywords = "typography text size font card corner radius icon style",
        ),
        SettingsSearchEntry(
            id = "nav_bar_style",
            category = SettingsCategory.NAVIGATION,
            title = "Navigation bar style & startup tab",
            subtitle = "Floating pill, compact bar, pinned modules",
            keywords = "navigation floating pill compact startup tab modules pin hide",
        ),
        SettingsSearchEntry(
            id = "gallery_grid",
            category = SettingsCategory.GALLERY,
            title = "Timeline grouping, grid columns & spacing",
            subtitle = "Day/Month/Year headers, masonry layout, hidden albums, trash retention",
            keywords = "gallery timeline grouping grid columns masonry spacing sort badges hidden albums trash",
        ),
        SettingsSearchEntry(
            id = "media_viewer_playback",
            category = SettingsCategory.MEDIA_VIEWER,
            title = "Media viewer & Cast / DLNA",
            subtitle = "Zoom gestures, ExoPlayer playback, active cast target",
            keywords = "media viewer zoom cast dlna slideshow exoplayer",
        ),
        SettingsSearchEntry(
            id = "editors_policy",
            category = SettingsCategory.EDITORS,
            title = "Photo & Video editor export policy",
            subtitle = "Non-destructive copies and Media3 video trimming",
            keywords = "editor photo video trim crop export jpeg",
        ),
        SettingsSearchEntry(
            id = "connections_wifi_pairing",
            category = SettingsCategory.CONNECTIONS,
            title = "PC controller & Wi-Fi auto-reconnect",
            subtitle = "Ubuntu pairing, LAN Wi-Fi check, Online Task Manager (8770)",
            keywords = "wi-fi wifi lan connections pc ubuntu controller auto reconnect port 8770 tailscale",
        ),
        SettingsSearchEntry(
            id = "backup_sync_rules",
            category = SettingsCategory.BACKUP_SYNC,
            title = "Auto-backup, Wi-Fi only & charging gates",
            subtitle = "Background sync schedule and conflict resolution policy",
            keywords = "backup sync wi-fi wifi charging auto conflict background",
        ),
        SettingsSearchEntry(
            id = "people_ai_review",
            category = SettingsCategory.PEOPLE_AI,
            title = "People & AI face review",
            subtitle = "Face profiles, pending review queue & subscriptions",
            keywords = "people ai face detection review subscriptions",
        ),
        SettingsSearchEntry(
            id = "workers_nodes",
            category = SettingsCategory.WORKERS,
            title = "AI workers & compute nodes",
            subtitle = "Registered desktop workers and Wake-on-LAN",
            keywords = "workers gpu cpu compute wol nodes queue",
        ),
        SettingsSearchEntry(
            id = "privacy_vault_password",
            category = SettingsCategory.PRIVACY_SECURITY,
            title = "Private Vault password, PIN & auto-lock",
            subtitle = "AES-256-GCM vault lock timer, biometric unlock & OSM map consent",
            keywords = "password pin passkey vault privacy security biometric auto lock osm openstreetmap",
        ),
        SettingsSearchEntry(
            id = "storage_cache_duplicates",
            category = SettingsCategory.STORAGE,
            title = "Storage breakdown & clear thumbnail cache",
            subtitle = "Disk usage chart, cache cleanup & duplicate scanner",
            keywords = "storage cache clear thumbnail duplicates space",
        ),
        SettingsSearchEntry(
            id = "performance_effects",
            category = SettingsCategory.PERFORMANCE,
            title = "Visual effects mode, motion & haptics",
            subtitle = "Premium/Balanced/Performance glass tier, animation & density",
            keywords = "performance visual effects blur glass animation motion compact haptics",
        ),
        SettingsSearchEntry(
            id = "notifications_channels",
            category = SettingsCategory.NOTIFICATIONS,
            title = "Notifications & Android channels",
            subtitle = "Sync progress and signed update notification settings",
            keywords = "notifications alerts permission channels",
        ),
        SettingsSearchEntry(
            id = "language_locale",
            category = SettingsCategory.LANGUAGE,
            title = "App language & locale",
            subtitle = "English (default) and Tamil (தமிழ்)",
            keywords = "language locale tamil english",
        ),
        SettingsSearchEntry(
            id = "updates_self_updater",
            category = SettingsCategory.UPDATES,
            title = "Signed APK updates",
            subtitle = "Installed version and release manifest check",
            keywords = "updates apk version release updater",
        ),
        SettingsSearchEntry(
            id = "help_diagnostics_report",
            category = SettingsCategory.HELP_DIAGNOSTICS,
            title = "Diagnostics & redacted status report",
            subtitle = "Run connection probes and copy/share safe diagnostics",
            keywords = "help diagnostics probes report copy share capability",
        ),
        SettingsSearchEntry(
            id = "about_licenses",
            category = SettingsCategory.ABOUT,
            title = "About & open-source licenses",
            subtitle = "Contract version, API level & third-party licenses",
            keywords = "about version contract open source licenses",
        ),
    )

    val openSourceLicenses: List<OpenSourceLicenseEntry> = listOf(
        OpenSourceLicenseEntry("Jetpack Compose & Material 3", "Apache-2.0", "UI toolkit, adaptive layouts & theming"),
        OpenSourceLicenseEntry("AndroidX Room, WorkManager, Biometric, Paging", "Apache-2.0", "Local SQLite persistence, background sync & auth"),
        OpenSourceLicenseEntry("AndroidX Media3 (ExoPlayer / Transformer / Cast)", "Apache-2.0", "Video playback, trimming & Google Cast routing"),
        OpenSourceLicenseEntry("Hilt & Kotlin Coroutines / Serialization", "Apache-2.0", "Dependency injection, concurrency & JSON contracts"),
        OpenSourceLicenseEntry("OkHttp & Retrofit", "Apache-2.0", "Pinned TLS 1.3 desktop controller API networking"),
        OpenSourceLicenseEntry("Coil 3 & Telephoto Zoomable", "Apache-2.0", "Image/GIF/video thumbnail loading & pinch zoom"),
        OpenSourceLicenseEntry("ZXing Core", "Apache-2.0", "Desktop QR pairing payload decoding"),
        OpenSourceLicenseEntry("MapLibre Native Android", "BSD-2-Clause", "Offline/OSM photo location map rendering"),
        OpenSourceLicenseEntry("Android-Image-Cropper & PhotoEditor", "Apache-2.0 / MIT", "Non-destructive cropping, filters & annotations"),
    )
}

fun searchSettings(query: String): List<SettingsSearchEntry> {
    val normalized = query.trim().lowercase()
    if (normalized.isBlank()) return emptyList()
    val tokens = normalized.split(Regex("\\s+")).filter { it.isNotBlank() }
    return SettingsCatalog.searchEntries.filter { entry ->
        val haystack = buildString {
            append(entry.title.lowercase())
            append(' ')
            append(entry.subtitle.lowercase())
            append(' ')
            append(entry.keywords.lowercase())
            append(' ')
            append(entry.category.title.lowercase())
            append(' ')
            append(entry.category.keywords.lowercase())
        }
        tokens.all { token -> haystack.contains(token) }
    }
}

fun buildRedactedDiagnosticReport(
    appVersionName: String,
    appVersionCode: Int,
    contractVersion: String,
    apiVersion: String,
    installationType: String,
    installationId: String,
    themeModeName: String,
    accentName: String,
    visualEffectsName: String,
    deviceSummary: String?,
    androidRelease: String?,
    sdkInt: Int?,
    storageMode: String?,
    profileMode: String?,
    connectionStateLabel: String,
    diagnosticsProbeSummary: String?,
): String {
    val safeIdPrefix = installationId.trim().take(8).ifBlank { "uninitialized" }
    return buildString {
        appendLine("PhotoStudio Diagnostics Report (Redacted)")
        appendLine("App Version: $appVersionName ($appVersionCode)")
        appendLine("Contract: $contractVersion | API: $apiVersion")
        appendLine("Scope: $installationType (id: $safeIdPrefix***)")
        appendLine("Theme: $themeModeName | Accent: $accentName | Effects: $visualEffectsName")
        if (!deviceSummary.isNullOrBlank()) {
            appendLine("Device: $deviceSummary | Android ${androidRelease ?: "?"} (API ${sdkInt ?: 0})")
        }
        if (!storageMode.isNullOrBlank() || !profileMode.isNullOrBlank()) {
            appendLine("Storage Mode: ${storageMode ?: "unknown"} | Profile: ${profileMode ?: "unknown"}")
        }
        appendLine("PC Connection: $connectionStateLabel")
        if (!diagnosticsProbeSummary.isNullOrBlank()) {
            appendLine("Probe Result: $diagnosticsProbeSummary")
        }
        append("Note: Auth tokens, TLS pins, and Vault credentials are omitted.")
    }
}
