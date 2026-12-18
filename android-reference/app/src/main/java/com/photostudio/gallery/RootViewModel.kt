package com.photostudio.gallery

import android.content.Context
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.photostudio.core.media.AndroidCapabilityProvider
import com.photostudio.core.media.MediaPermissionHelper
import com.photostudio.core.model.AccentColorOption
import com.photostudio.core.model.AnimationIntensityOption
import com.photostudio.core.model.AppModule
import com.photostudio.core.model.AppThemeMode
import com.photostudio.core.model.CardStyleOption
import com.photostudio.core.model.ContractVersion
import com.photostudio.core.model.CornerRadiusOption
import com.photostudio.core.model.DeviceCapabilities
import com.photostudio.core.model.GalleryLayoutMode
import com.photostudio.core.model.GridSpacingOption
import com.photostudio.core.model.IconStyleOption
import com.photostudio.core.model.InstallationType
import com.photostudio.core.model.LibraryScope
import com.photostudio.core.model.NavDestination
import com.photostudio.core.model.NavigationStyleOption
import com.photostudio.core.model.PerformanceMode
import com.photostudio.core.model.TextScaleOption
import com.photostudio.core.model.TimelineGroupingMode
import com.photostudio.core.model.VisualEffectsMode
import com.photostudio.core.network.DesktopApiClient
import com.photostudio.core.security.AppPreferences
import com.photostudio.core.security.AppPreferencesRepository
import com.photostudio.core.security.ProfileEnvironmentDetector
import dagger.hilt.android.lifecycle.HiltViewModel
import dagger.hilt.android.qualifiers.ApplicationContext
import javax.inject.Inject
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.launch

data class RootUiState(
    val preferences: AppPreferences = AppPreferences(),
    val capabilities: DeviceCapabilities? = null,
    val hasMediaAccess: Boolean = false,
    val contractVersion: String = ContractVersion.CONTRACT_VERSION,
    val apiVersion: String = ContractVersion.API_VERSION,
    val isMockDesktopClient: Boolean = true,
    val installationType: InstallationType = InstallationType.NORMAL,
)

@HiltViewModel
class RootViewModel @Inject constructor(
    @ApplicationContext private val context: Context,
    private val preferencesRepository: AppPreferencesRepository,
    profileEnvironmentDetector: ProfileEnvironmentDetector,
    capabilityProvider: AndroidCapabilityProvider,
    desktopApiClient: DesktopApiClient,
) : ViewModel() {

    private val initialCaps = capabilityProvider.inspect(profileEnvironmentDetector.detectIsolationMode())
    private val installationType = if (initialCaps.isIsolatedProfile) {
        InstallationType.SECURE_FOLDER
    } else {
        InstallationType.NORMAL
    }
    private val capabilitiesState = MutableStateFlow(initialCaps)
    private val mediaAccessState = MutableStateFlow(
        MediaPermissionHelper.hasAnyMediaReadAccess(context),
    )

    val uiState: StateFlow<RootUiState> = combine(
        preferencesRepository.preferences,
        capabilitiesState,
        mediaAccessState,
    ) { prefs, caps, hasMedia ->
        RootUiState(
            preferences = prefs,
            capabilities = caps,
            hasMediaAccess = hasMedia,
            contractVersion = desktopApiClient.contractVersion,
            apiVersion = desktopApiClient.apiVersion,
            isMockDesktopClient = prefs.contractMockModeEnabled,
            installationType = installationType,
        )
    }.stateIn(
        scope = viewModelScope,
        started = SharingStarted.WhileSubscribed(5_000),
        initialValue = RootUiState(
            capabilities = capabilitiesState.value,
            hasMediaAccess = mediaAccessState.value,
            contractVersion = desktopApiClient.contractVersion,
            apiVersion = desktopApiClient.apiVersion,
            isMockDesktopClient = false,
            installationType = installationType,
        ),
    )

    init {
        viewModelScope.launch {
            preferencesRepository.ensureInstallationId()
        }
    }

    fun refreshMediaAccess() {
        mediaAccessState.value = MediaPermissionHelper.hasAnyMediaReadAccess(context)
    }

    fun setThemeMode(mode: AppThemeMode) {
        viewModelScope.launch { preferencesRepository.setThemeMode(mode) }
    }

    fun setAccentColor(option: AccentColorOption) {
        viewModelScope.launch { preferencesRepository.setAccentColor(option) }
    }

    fun setVisualEffectsMode(mode: VisualEffectsMode) {
        viewModelScope.launch { preferencesRepository.setVisualEffectsMode(mode) }
    }

    fun setCardStyle(style: CardStyleOption) {
        viewModelScope.launch { preferencesRepository.setCardStyle(style) }
    }

    fun setCornerRadius(radius: CornerRadiusOption) {
        viewModelScope.launch { preferencesRepository.setCornerRadius(radius) }
    }

    fun setIconStyle(style: IconStyleOption) {
        viewModelScope.launch { preferencesRepository.setIconStyle(style) }
    }

    fun setGridSpacing(spacing: GridSpacingOption) {
        viewModelScope.launch { preferencesRepository.setGridSpacing(spacing) }
    }

    fun setNavigationStyle(style: NavigationStyleOption) {
        viewModelScope.launch { preferencesRepository.setNavigationStyle(style) }
    }

    fun setAnimationIntensity(intensity: AnimationIntensityOption) {
        viewModelScope.launch { preferencesRepository.setAnimationIntensity(intensity) }
    }

    fun setTextScale(scale: TextScaleOption) {
        viewModelScope.launch { preferencesRepository.setTextScale(scale) }
    }

    fun setGalleryLayoutMode(mode: GalleryLayoutMode) {
        viewModelScope.launch { preferencesRepository.setGalleryLayoutMode(mode) }
    }

    fun setTimelineGrouping(grouping: TimelineGroupingMode) {
        viewModelScope.launch { preferencesRepository.setTimelineGrouping(grouping) }
    }

    fun setShowMediaBadges(show: Boolean) {
        viewModelScope.launch { preferencesRepository.setShowMediaBadges(show) }
    }

    fun setHapticsEnabled(enabled: Boolean) {
        viewModelScope.launch { preferencesRepository.setHapticsEnabled(enabled) }
    }

    fun setCompactLayout(compact: Boolean) {
        viewModelScope.launch { preferencesRepository.setCompactLayout(compact) }
    }

    fun setCustomThemeColors(
        primaryArgb: Long,
        accentArgb: Long,
        backgroundArgb: Long,
        surfaceArgb: Long,
    ) {
        viewModelScope.launch {
            preferencesRepository.setCustomColors(
                primaryArgb = primaryArgb,
                accentArgb = accentArgb,
                backgroundArgb = backgroundArgb,
                surfaceArgb = surfaceArgb,
            )
            preferencesRepository.setThemeMode(AppThemeMode.CUSTOM)
        }
    }

    fun resetThemeDefaults() {
        viewModelScope.launch { preferencesRepository.resetThemeDefaults() }
    }

    fun setLibraryScope(scope: LibraryScope) {
        viewModelScope.launch { preferencesRepository.setLastLibraryScope(scope) }
    }

    fun setOsmTilesConsent(enabled: Boolean) {
        viewModelScope.launch { preferencesRepository.setOsmTilesConsent(enabled) }
    }

    fun setStartupTab(destination: NavDestination) {
        viewModelScope.launch { preferencesRepository.setStartupTab(destination) }
    }

    fun setPerformanceMode(mode: PerformanceMode) {
        viewModelScope.launch { preferencesRepository.setPerformanceMode(mode) }
    }

    fun setVaultAutoLockSeconds(seconds: Int) {
        viewModelScope.launch { preferencesRepository.setVaultAutoLockSeconds(seconds) }
    }

    fun setOnlineTaskManagerEnabled(enabled: Boolean) {
        viewModelScope.launch { preferencesRepository.setOnlineTaskManagerEnabled(enabled) }
    }

    fun setOnlineTaskManagerUrl(url: String) {
        viewModelScope.launch { preferencesRepository.setOnlineTaskManagerUrl(url) }
    }

    fun togglePinnedTab(destination: NavDestination) {
        if (destination == NavDestination.GALLERY || destination == NavDestination.MORE) return
        viewModelScope.launch {
            val current = uiState.value.preferences.pinnedNavDestinations.toMutableList()
            if (current.contains(destination)) {
                current.remove(destination)
            } else if (current.size < 5) {
                val insertAt = (current.indexOf(NavDestination.MORE)).let { if (it >= 0) it else current.size }
                current.add(insertAt, destination)
            }
            preferencesRepository.setPinnedNavDestinations(current)
        }
    }

    fun movePinnedTab(destination: NavDestination, delta: Int) {
        if (destination == NavDestination.GALLERY || destination == NavDestination.MORE) return
        viewModelScope.launch {
            val current = uiState.value.preferences.pinnedNavDestinations.toMutableList()
            val idx = current.indexOf(destination)
            if (idx == -1) return@launch
            val targetIdx = (idx + delta).coerceIn(1, (current.size - 2).coerceAtLeast(1))
            if (targetIdx != idx) {
                current.removeAt(idx)
                current.add(targetIdx, destination)
                preferencesRepository.setPinnedNavDestinations(current)
            }
        }
    }

    fun toggleModuleVisibility(module: AppModule) {
        if (!module.canHide) return
        viewModelScope.launch {
            val updated = uiState.value.preferences.hiddenModules.toMutableSet()
            if (updated.contains(module)) {
                updated.remove(module)
            } else {
                updated.add(module)
            }
            preferencesRepository.setHiddenModules(updated)
        }
    }

    fun toggleFavoriteModule(module: AppModule) {
        viewModelScope.launch {
            val updated = uiState.value.preferences.favoriteModules.toMutableSet()
            if (updated.contains(module)) {
                updated.remove(module)
            } else {
                updated.add(module)
            }
            preferencesRepository.setFavoriteModules(updated)
        }
    }
}
