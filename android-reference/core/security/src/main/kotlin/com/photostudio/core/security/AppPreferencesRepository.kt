package com.photostudio.core.security

import androidx.datastore.core.DataStore
import androidx.datastore.preferences.core.Preferences
import androidx.datastore.preferences.core.booleanPreferencesKey
import androidx.datastore.preferences.core.edit
import androidx.datastore.preferences.core.intPreferencesKey
import androidx.datastore.preferences.core.longPreferencesKey
import androidx.datastore.preferences.core.stringPreferencesKey
import com.photostudio.core.model.AccentColorOption
import com.photostudio.core.model.AnimationIntensityOption
import com.photostudio.core.model.AppModule
import com.photostudio.core.model.AppThemeMode
import com.photostudio.core.model.CardStyleOption
import com.photostudio.core.model.CornerRadiusOption
import com.photostudio.core.model.GalleryLayoutMode
import com.photostudio.core.model.GridSpacingOption
import com.photostudio.core.model.IconStyleOption
import com.photostudio.core.model.LibraryScope
import com.photostudio.core.model.NavDestination
import com.photostudio.core.model.NavigationStyleOption
import com.photostudio.core.model.PerformanceMode
import com.photostudio.core.model.TextScaleOption
import com.photostudio.core.model.TimelineGroupingMode
import com.photostudio.core.model.VisualEffectsMode
import java.util.UUID
import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.map

data class AppPreferences(
    val installationId: String = "",
    val themeMode: AppThemeMode = AppThemeMode.MIDNIGHT_GLASS,
    val accentColor: AccentColorOption = AccentColorOption.LIME_GREEN,
    val visualEffectsMode: VisualEffectsMode = VisualEffectsMode.AUTOMATIC,
    val cardStyle: CardStyleOption = CardStyleOption.TONAL,
    val cornerRadius: CornerRadiusOption = CornerRadiusOption.ROUNDED,
    val iconStyle: IconStyleOption = IconStyleOption.OUTLINED,
    val gridSpacing: GridSpacingOption = GridSpacingOption.COMPACT,
    val navigationStyle: NavigationStyleOption = NavigationStyleOption.FLOATING,
    val animationIntensity: AnimationIntensityOption = AnimationIntensityOption.FULL,
    val textScale: TextScaleOption = TextScaleOption.DEFAULT,
    val galleryLayoutMode: GalleryLayoutMode = GalleryLayoutMode.TIMELINE_GRID,
    val timelineGrouping: TimelineGroupingMode = TimelineGroupingMode.DAY,
    val showMediaBadges: Boolean = true,
    val hapticsEnabled: Boolean = true,
    val compactLayout: Boolean = false,
    val customPrimaryArgb: Long = 0xFFA3E635L,
    val customAccentArgb: Long = 0xFF38BDF8L,
    val customBackgroundArgb: Long = 0xFF0A101AL,
    val customSurfaceArgb: Long = 0xFF152030L,
    val startupTab: NavDestination = NavDestination.GALLERY,
    val lastLibraryScope: LibraryScope = LibraryScope.PHONE,
    val rememberLastLibrary: Boolean = true,
    val pinnedNavDestinations: List<NavDestination> = DEFAULT_PINNED_TABS,
    val hiddenModules: Set<AppModule> = emptySet(),
    val favoriteModules: Set<AppModule> = DEFAULT_FAVORITE_MODULES,
    val performanceMode: PerformanceMode = PerformanceMode.AUTOMATIC,
    val contractMockModeEnabled: Boolean = false,
    val autoReconnectEnabled: Boolean = true,
    val wifiOnlySync: Boolean = true,
    val autoBackupEnabled: Boolean = false,
    val chargingOnlyBackup: Boolean = false,
    val galleryColumnCount: Int = 3,
    val trashRetentionDays: Int = 30,
    val osmTilesConsent: Boolean = false,
    val showHiddenAlbums: Boolean = false,
    val vaultAutoLockSeconds: Int = 0,
    val onlineTaskManagerEnabled: Boolean = false,
    val onlineTaskManagerUrl: String = "",
) {
    companion object {
        val DEFAULT_PINNED_TABS = listOf(
            NavDestination.GALLERY,
            NavDestination.ALBUMS,
            NavDestination.PEOPLE,
            NavDestination.PC_CONTROLLER,
            NavDestination.MORE,
        )

        val DEFAULT_FAVORITE_MODULES = setOf(
            AppModule.PRIVATE_VAULT,
            AppModule.MEMORIES,
            AppModule.LOCATIONS,
            AppModule.SYNCHRONIZATION,
            AppModule.AI_TASKS,
            AppModule.WORKER_MANAGEMENT,
        )
    }
}

@Singleton
class AppPreferencesRepository @Inject constructor(
    private val dataStore: DataStore<Preferences>,
) {
    val preferences: Flow<AppPreferences> = dataStore.data.map { prefs ->
        val pinnedRaw = prefs[Keys.PINNED_NAV_TABS]
        val pinned = if (pinnedRaw.isNullOrBlank()) {
            AppPreferences.DEFAULT_PINNED_TABS
        } else {
            pinnedRaw.split(",")
                .mapNotNull { route -> NavDestination.entries.firstOrNull { it.route == route } }
                .ifEmpty { AppPreferences.DEFAULT_PINNED_TABS }
        }

        val hiddenModules = decodeModules(prefs[Keys.HIDDEN_MODULES])
            ?.filterTo(linkedSetOf()) { it.canHide }
            ?: emptySet()
        val favoriteModules = decodeModules(prefs[Keys.FAVORITE_MODULES])
            ?: AppPreferences.DEFAULT_FAVORITE_MODULES

        AppPreferences(
            installationId = prefs[Keys.INSTALLATION_ID].orEmpty(),
            themeMode = enumByName(prefs[Keys.THEME_MODE], AppThemeMode.MIDNIGHT_GLASS),
            accentColor = enumByName(prefs[Keys.ACCENT_COLOR], AccentColorOption.LIME_GREEN),
            visualEffectsMode = enumByName(prefs[Keys.VISUAL_EFFECTS_MODE], VisualEffectsMode.AUTOMATIC),
            cardStyle = enumByName(prefs[Keys.CARD_STYLE], CardStyleOption.TONAL),
            cornerRadius = enumByName(prefs[Keys.CORNER_RADIUS], CornerRadiusOption.ROUNDED),
            iconStyle = enumByName(prefs[Keys.ICON_STYLE], IconStyleOption.OUTLINED),
            gridSpacing = enumByName(prefs[Keys.GRID_SPACING], GridSpacingOption.COMPACT),
            navigationStyle = enumByName(prefs[Keys.NAV_STYLE], NavigationStyleOption.FLOATING),
            animationIntensity = enumByName(prefs[Keys.ANIMATION_INTENSITY], AnimationIntensityOption.FULL),
            textScale = enumByName(prefs[Keys.TEXT_SCALE], TextScaleOption.DEFAULT),
            galleryLayoutMode = enumByName(prefs[Keys.GALLERY_LAYOUT_MODE], GalleryLayoutMode.TIMELINE_GRID),
            timelineGrouping = enumByName(prefs[Keys.TIMELINE_GROUPING], TimelineGroupingMode.DAY),
            showMediaBadges = prefs[Keys.SHOW_MEDIA_BADGES] ?: true,
            hapticsEnabled = prefs[Keys.HAPTICS_ENABLED] ?: true,
            compactLayout = prefs[Keys.COMPACT_LAYOUT] ?: false,
            customPrimaryArgb = prefs[Keys.CUSTOM_PRIMARY_ARGB] ?: 0xFFA3E635L,
            customAccentArgb = prefs[Keys.CUSTOM_ACCENT_ARGB] ?: 0xFF38BDF8L,
            customBackgroundArgb = prefs[Keys.CUSTOM_BACKGROUND_ARGB] ?: 0xFF0A101AL,
            customSurfaceArgb = prefs[Keys.CUSTOM_SURFACE_ARGB] ?: 0xFF152030L,
            startupTab = enumByName(prefs[Keys.STARTUP_TAB], NavDestination.GALLERY),
            lastLibraryScope = enumByName(prefs[Keys.LAST_LIBRARY_SCOPE], LibraryScope.PHONE),
            rememberLastLibrary = prefs[Keys.REMEMBER_LAST_LIBRARY] ?: true,
            pinnedNavDestinations = pinned,
            hiddenModules = hiddenModules,
            favoriteModules = favoriteModules,
            performanceMode = enumByName(prefs[Keys.PERFORMANCE_MODE], PerformanceMode.AUTOMATIC),
            contractMockModeEnabled = prefs[Keys.CONTRACT_MOCK_MODE] ?: false,
            autoReconnectEnabled = prefs[Keys.AUTO_RECONNECT_ENABLED] ?: true,
            wifiOnlySync = prefs[Keys.WIFI_ONLY_SYNC] ?: true,
            autoBackupEnabled = prefs[Keys.AUTO_BACKUP_ENABLED] ?: false,
            chargingOnlyBackup = prefs[Keys.CHARGING_ONLY_BACKUP] ?: false,
            galleryColumnCount = (prefs[Keys.GALLERY_COLUMN_COUNT] ?: 3).coerceIn(2, 6),
            trashRetentionDays = (prefs[Keys.TRASH_RETENTION_DAYS] ?: 30).coerceIn(1, 365),
            osmTilesConsent = prefs[Keys.OSM_TILES_CONSENT] ?: false,
            showHiddenAlbums = prefs[Keys.SHOW_HIDDEN_ALBUMS] ?: false,
            vaultAutoLockSeconds = (prefs[Keys.VAULT_AUTO_LOCK_SECONDS] ?: 0).coerceIn(0, 300),
            onlineTaskManagerEnabled = prefs[Keys.ONLINE_TASK_MANAGER_ENABLED] ?: false,
            onlineTaskManagerUrl = prefs[Keys.ONLINE_TASK_MANAGER_URL].orEmpty(),
        )
    }

    suspend fun ensureInstallationId(): String {
        var resolved = ""
        dataStore.edit { prefs ->
            val existing = prefs[Keys.INSTALLATION_ID]
            if (existing.isNullOrBlank()) {
                val created = UUID.randomUUID().toString()
                prefs[Keys.INSTALLATION_ID] = created
                resolved = created
            } else {
                resolved = existing
            }
        }
        return resolved
    }

    suspend fun setThemeMode(mode: AppThemeMode) {
        dataStore.edit { it[Keys.THEME_MODE] = mode.name }
    }

    suspend fun setAccentColor(option: AccentColorOption) {
        dataStore.edit { it[Keys.ACCENT_COLOR] = option.name }
    }

    suspend fun setVisualEffectsMode(mode: VisualEffectsMode) {
        dataStore.edit { it[Keys.VISUAL_EFFECTS_MODE] = mode.name }
    }

    suspend fun setCardStyle(style: CardStyleOption) {
        dataStore.edit { it[Keys.CARD_STYLE] = style.name }
    }

    suspend fun setCornerRadius(radius: CornerRadiusOption) {
        dataStore.edit { it[Keys.CORNER_RADIUS] = radius.name }
    }

    suspend fun setIconStyle(style: IconStyleOption) {
        dataStore.edit { it[Keys.ICON_STYLE] = style.name }
    }

    suspend fun setGridSpacing(spacing: GridSpacingOption) {
        dataStore.edit { it[Keys.GRID_SPACING] = spacing.name }
    }

    suspend fun setNavigationStyle(style: NavigationStyleOption) {
        dataStore.edit { it[Keys.NAV_STYLE] = style.name }
    }

    suspend fun setAnimationIntensity(intensity: AnimationIntensityOption) {
        dataStore.edit { it[Keys.ANIMATION_INTENSITY] = intensity.name }
    }

    suspend fun setTextScale(scale: TextScaleOption) {
        dataStore.edit { it[Keys.TEXT_SCALE] = scale.name }
    }

    suspend fun setGalleryLayoutMode(mode: GalleryLayoutMode) {
        dataStore.edit { it[Keys.GALLERY_LAYOUT_MODE] = mode.name }
    }

    suspend fun setTimelineGrouping(grouping: TimelineGroupingMode) {
        dataStore.edit { it[Keys.TIMELINE_GROUPING] = grouping.name }
    }

    suspend fun setShowMediaBadges(show: Boolean) {
        dataStore.edit { it[Keys.SHOW_MEDIA_BADGES] = show }
    }

    suspend fun setHapticsEnabled(enabled: Boolean) {
        dataStore.edit { it[Keys.HAPTICS_ENABLED] = enabled }
    }

    suspend fun setCompactLayout(compact: Boolean) {
        dataStore.edit { it[Keys.COMPACT_LAYOUT] = compact }
    }

    suspend fun setCustomColors(
        primaryArgb: Long,
        accentArgb: Long,
        backgroundArgb: Long,
        surfaceArgb: Long,
    ) {
        dataStore.edit {
            it[Keys.CUSTOM_PRIMARY_ARGB] = primaryArgb
            it[Keys.CUSTOM_ACCENT_ARGB] = accentArgb
            it[Keys.CUSTOM_BACKGROUND_ARGB] = backgroundArgb
            it[Keys.CUSTOM_SURFACE_ARGB] = surfaceArgb
        }
    }

    suspend fun resetThemeDefaults() {
        dataStore.edit { prefs ->
            prefs[Keys.THEME_MODE] = AppThemeMode.MIDNIGHT_GLASS.name
            prefs[Keys.ACCENT_COLOR] = AccentColorOption.LIME_GREEN.name
            prefs[Keys.VISUAL_EFFECTS_MODE] = VisualEffectsMode.AUTOMATIC.name
            prefs[Keys.CARD_STYLE] = CardStyleOption.TONAL.name
            prefs[Keys.CORNER_RADIUS] = CornerRadiusOption.ROUNDED.name
            prefs[Keys.ICON_STYLE] = IconStyleOption.OUTLINED.name
            prefs[Keys.GRID_SPACING] = GridSpacingOption.COMPACT.name
            prefs[Keys.TEXT_SCALE] = TextScaleOption.DEFAULT.name
            prefs[Keys.ANIMATION_INTENSITY] = AnimationIntensityOption.FULL.name
            prefs[Keys.COMPACT_LAYOUT] = false
            prefs[Keys.CUSTOM_PRIMARY_ARGB] = 0xFFA3E635L
            prefs[Keys.CUSTOM_ACCENT_ARGB] = 0xFF38BDF8L
            prefs[Keys.CUSTOM_BACKGROUND_ARGB] = 0xFF0A101AL
            prefs[Keys.CUSTOM_SURFACE_ARGB] = 0xFF152030L
        }
    }

    suspend fun setHiddenModules(modules: Set<AppModule>) {
        dataStore.edit { prefs ->
            prefs[Keys.HIDDEN_MODULES] = modules.filter { it.canHide }.joinToString(",") { it.name }
        }
    }

    suspend fun setFavoriteModules(modules: Set<AppModule>) {
        dataStore.edit { prefs ->
            prefs[Keys.FAVORITE_MODULES] = modules.joinToString(",") { it.name }
        }
    }

    suspend fun setLastLibraryScope(scope: LibraryScope) {
        dataStore.edit { it[Keys.LAST_LIBRARY_SCOPE] = scope.name }
    }

    suspend fun setStartupTab(destination: NavDestination) {
        dataStore.edit { it[Keys.STARTUP_TAB] = destination.name }
    }

    suspend fun setPerformanceMode(mode: PerformanceMode) {
        dataStore.edit { it[Keys.PERFORMANCE_MODE] = mode.name }
    }

    suspend fun setContractMockModeEnabled(enabled: Boolean) {
        dataStore.edit { it[Keys.CONTRACT_MOCK_MODE] = enabled }
    }

    suspend fun setAutoReconnectEnabled(enabled: Boolean) {
        dataStore.edit { it[Keys.AUTO_RECONNECT_ENABLED] = enabled }
    }

    suspend fun setWifiOnlySync(enabled: Boolean) {
        dataStore.edit { it[Keys.WIFI_ONLY_SYNC] = enabled }
    }

    suspend fun setAutoBackupEnabled(enabled: Boolean) {
        dataStore.edit { it[Keys.AUTO_BACKUP_ENABLED] = enabled }
    }

    suspend fun setGalleryColumnCount(columns: Int) {
        dataStore.edit { it[Keys.GALLERY_COLUMN_COUNT] = columns.coerceIn(2, 6) }
    }

    suspend fun setTrashRetentionDays(days: Int) {
        dataStore.edit { it[Keys.TRASH_RETENTION_DAYS] = days.coerceIn(1, 365) }
    }

    suspend fun setOsmTilesConsent(enabled: Boolean) {
        dataStore.edit { it[Keys.OSM_TILES_CONSENT] = enabled }
    }

    suspend fun setChargingOnlyBackup(enabled: Boolean) {
        dataStore.edit { it[Keys.CHARGING_ONLY_BACKUP] = enabled }
    }

    suspend fun setShowHiddenAlbums(show: Boolean) {
        dataStore.edit { it[Keys.SHOW_HIDDEN_ALBUMS] = show }
    }

    suspend fun setVaultAutoLockSeconds(seconds: Int) {
        dataStore.edit { it[Keys.VAULT_AUTO_LOCK_SECONDS] = seconds.coerceIn(0, 300) }
    }

    suspend fun setOnlineTaskManagerEnabled(enabled: Boolean) {
        dataStore.edit { it[Keys.ONLINE_TASK_MANAGER_ENABLED] = enabled }
    }

    suspend fun setOnlineTaskManagerUrl(url: String) {
        dataStore.edit { it[Keys.ONLINE_TASK_MANAGER_URL] = url.trim() }
    }

    suspend fun setPinnedNavDestinations(destinations: List<NavDestination>) {
        if (destinations.isEmpty()) return
        dataStore.edit { prefs ->
            prefs[Keys.PINNED_NAV_TABS] = destinations.distinct().joinToString(",") { it.route }
        }
    }

    private fun decodeModules(raw: String?): Set<AppModule>? {
        if (raw == null) return null
        if (raw.isBlank()) return emptySet()
        return raw.split(",")
            .mapNotNull { token -> AppModule.entries.firstOrNull { it.name == token } }
            .toCollection(linkedSetOf())
    }

    private inline fun <reified T : Enum<T>> enumByName(raw: String?, fallback: T): T {
        if (raw.isNullOrBlank()) return fallback
        return enumValues<T>().firstOrNull { it.name == raw } ?: fallback
    }

    private object Keys {
        val INSTALLATION_ID = stringPreferencesKey("installation_id")
        val THEME_MODE = stringPreferencesKey("theme_mode")
        val ACCENT_COLOR = stringPreferencesKey("accent_color")
        val VISUAL_EFFECTS_MODE = stringPreferencesKey("visual_effects_mode")
        val CARD_STYLE = stringPreferencesKey("card_style")
        val CORNER_RADIUS = stringPreferencesKey("corner_radius")
        val ICON_STYLE = stringPreferencesKey("icon_style")
        val GRID_SPACING = stringPreferencesKey("grid_spacing")
        val NAV_STYLE = stringPreferencesKey("nav_style")
        val ANIMATION_INTENSITY = stringPreferencesKey("animation_intensity")
        val TEXT_SCALE = stringPreferencesKey("text_scale")
        val GALLERY_LAYOUT_MODE = stringPreferencesKey("gallery_layout_mode")
        val TIMELINE_GROUPING = stringPreferencesKey("timeline_grouping")
        val SHOW_MEDIA_BADGES = booleanPreferencesKey("show_media_badges")
        val HAPTICS_ENABLED = booleanPreferencesKey("haptics_enabled")
        val COMPACT_LAYOUT = booleanPreferencesKey("compact_layout")
        val CUSTOM_PRIMARY_ARGB = longPreferencesKey("custom_primary_argb")
        val CUSTOM_ACCENT_ARGB = longPreferencesKey("custom_accent_argb")
        val CUSTOM_BACKGROUND_ARGB = longPreferencesKey("custom_background_argb")
        val CUSTOM_SURFACE_ARGB = longPreferencesKey("custom_surface_argb")
        val STARTUP_TAB = stringPreferencesKey("startup_tab")
        val LAST_LIBRARY_SCOPE = stringPreferencesKey("last_library_scope")
        val REMEMBER_LAST_LIBRARY = booleanPreferencesKey("remember_last_library")
        val PINNED_NAV_TABS = stringPreferencesKey("pinned_nav_tabs")
        val HIDDEN_MODULES = stringPreferencesKey("hidden_modules")
        val FAVORITE_MODULES = stringPreferencesKey("favorite_modules")
        val PERFORMANCE_MODE = stringPreferencesKey("performance_mode")
        val CONTRACT_MOCK_MODE = booleanPreferencesKey("contract_mock_mode")
        val AUTO_RECONNECT_ENABLED = booleanPreferencesKey("auto_reconnect_enabled")
        val WIFI_ONLY_SYNC = booleanPreferencesKey("wifi_only_sync")
        val AUTO_BACKUP_ENABLED = booleanPreferencesKey("auto_backup_enabled")
        val CHARGING_ONLY_BACKUP = booleanPreferencesKey("charging_only_backup")
        val GALLERY_COLUMN_COUNT = intPreferencesKey("gallery_column_count")
        val TRASH_RETENTION_DAYS = intPreferencesKey("trash_retention_days")
        val OSM_TILES_CONSENT = booleanPreferencesKey("osm_tiles_consent")
        val SHOW_HIDDEN_ALBUMS = booleanPreferencesKey("show_hidden_albums")
        val VAULT_AUTO_LOCK_SECONDS = intPreferencesKey("vault_auto_lock_seconds")
        val ONLINE_TASK_MANAGER_ENABLED = booleanPreferencesKey("online_task_manager_enabled")
        val ONLINE_TASK_MANAGER_URL = stringPreferencesKey("online_task_manager_url")
    }
}
