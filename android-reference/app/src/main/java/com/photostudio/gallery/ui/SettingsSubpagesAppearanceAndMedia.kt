package com.photostudio.gallery.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.CloudSync
import androidx.compose.material.icons.outlined.Computer
import androidx.compose.material.icons.outlined.Folder
import androidx.compose.material.icons.outlined.People
import androidx.compose.material.icons.outlined.Tune
import androidx.compose.material3.FilterChip
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.photostudio.core.model.ConflictResolutionPolicy
import com.photostudio.core.model.GalleryLayoutMode
import com.photostudio.core.model.GallerySortOrder
import com.photostudio.core.model.GridSpacingOption
import com.photostudio.core.model.NavDestination
import com.photostudio.core.model.NavigationStyleOption
import com.photostudio.core.model.TimelineGroupingMode
import com.photostudio.gallery.RootUiState
import com.photostudio.gallery.ui.designsystem.PhotoStudioCard
import com.photostudio.gallery.ui.designsystem.PhotoStudioKeyValueRow
import com.photostudio.gallery.ui.designsystem.PhotoStudioTonalButton
import com.photostudio.gallery.ui.gallery.GalleryUiState
import com.photostudio.gallery.ui.pc.DesktopConnectionUiState
import com.photostudio.gallery.ui.people.PeopleUiState
import com.photostudio.gallery.ui.sync.SyncUiState

@OptIn(ExperimentalLayoutApi::class)
@Composable
internal fun AppearanceAndMediaSettingsSubpage(
    category: SettingsCategory,
    uiState: RootUiState,
    galleryUiState: GalleryUiState,
    desktopUiState: DesktopConnectionUiState,
    syncUiState: SyncUiState,
    peopleUiState: PeopleUiState,
    overlayState: RootOverlayState,
    appCallbacks: RootAppCallbacks,
    galleryCallbacks: GalleryCallbacks,
    desktopCallbacks: DesktopCallbacks,
    syncCallbacks: SyncCallbacks,
    onNavigate: (NavDestination) -> Unit,
    onOpenCustomizer: () -> Unit,
    onOpenTrash: () -> Unit,
) {
    val prefs = uiState.preferences

    when (category) {
        SettingsCategory.THEME -> {
            ThemeStudioSection(preferences = prefs, appCallbacks = appCallbacks)
        }

        SettingsCategory.NAVIGATION -> {
            PhotoStudioCard(modifier = Modifier.fillMaxWidth()) {
                Text("Navigation Bar Style", style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.SemiBold)
                FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    NavigationStyleOption.entries.forEach { navStyle ->
                        FilterChip(
                            selected = prefs.navigationStyle == navStyle,
                            onClick = { appCallbacks.onNavStyleSelected(navStyle) },
                            label = { Text(navStyle.label) },
                        )
                    }
                }
                Text("Startup Screen", style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.SemiBold)
                FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    NavDestination.entries.forEach { dest ->
                        FilterChip(
                            selected = prefs.startupTab == dest,
                            onClick = { appCallbacks.onStartupTabSelected(dest) },
                            label = { Text(destinationLabel(dest)) },
                        )
                    }
                }
                PhotoStudioTonalButton(
                    text = "Open Module & Tab Customizer (${prefs.hiddenModules.size} hidden)",
                    icon = Icons.Outlined.Tune,
                    onClick = onOpenCustomizer,
                )
            }
        }

        SettingsCategory.GALLERY -> {
            PhotoStudioCard(modifier = Modifier.fillMaxWidth()) {
                Text("Gallery Layout", style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.SemiBold)
                FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    GalleryLayoutMode.entries.forEach { mode ->
                        FilterChip(
                            selected = prefs.galleryLayoutMode == mode,
                            onClick = { appCallbacks.onGalleryLayoutModeSelected(mode) },
                            label = { Text(mode.label) },
                        )
                    }
                }
                Text("Timeline Grouping", style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.SemiBold)
                FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    TimelineGroupingMode.entries.forEach { grp ->
                        FilterChip(
                            selected = prefs.timelineGrouping == grp,
                            onClick = { appCallbacks.onTimelineGroupingSelected(grp) },
                            label = { Text(grp.label) },
                        )
                    }
                }
                Text("Grid Columns (${prefs.galleryColumnCount})", style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.SemiBold)
                FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    (2..6).forEach { cols ->
                        FilterChip(
                            selected = prefs.galleryColumnCount == cols,
                            onClick = { galleryCallbacks.onColumnCountChanged(cols) },
                            label = { Text("$cols cols") },
                        )
                    }
                }
                Text("Grid Spacing", style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.SemiBold)
                FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    GridSpacingOption.entries.forEach { spacing ->
                        FilterChip(
                            selected = prefs.gridSpacing == spacing,
                            onClick = { appCallbacks.onGridSpacingSelected(spacing) },
                            label = { Text(spacing.label) },
                        )
                    }
                }
                Text("Default Sort Order", style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.SemiBold)
                FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    GallerySortOrder.entries.forEach { sort ->
                        FilterChip(
                            selected = galleryUiState.filterQuery.sortOrder == sort,
                            onClick = { galleryCallbacks.onSortSelected(sort) },
                            label = { Text(sort.name.lowercase().replace('_', ' ').replaceFirstChar { it.uppercase() }) },
                        )
                    }
                }
                SettingsSwitchRow(
                    title = "Show Media Overlay Badges",
                    subtitle = "Display video durations, RAW/GIF pills, and favorite heart marks.",
                    checked = prefs.showMediaBadges,
                    onCheckedChange = appCallbacks.onShowMediaBadgesChanged,
                )
                SettingsSwitchRow(
                    title = "Show Hidden Albums",
                    subtitle = "Include albums marked hidden inside the Albums & Folders views.",
                    checked = prefs.showHiddenAlbums,
                    onCheckedChange = galleryCallbacks.onToggleShowHiddenAlbums,
                )
                Text("Trash Retention (${prefs.trashRetentionDays} days)", style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.SemiBold)
                FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    listOf(7, 15, 30, 60, 90).forEach { days ->
                        FilterChip(
                            selected = prefs.trashRetentionDays == days,
                            onClick = { galleryCallbacks.onRetentionDaysChanged(days) },
                            label = { Text("$days d") },
                        )
                    }
                }
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    PhotoStudioTonalButton(text = "Open Folders", icon = Icons.Outlined.Folder, onClick = { onNavigate(NavDestination.FOLDERS) })
                    PhotoStudioTonalButton(text = "Open Trash", onClick = onOpenTrash)
                }
            }
        }

        SettingsCategory.MEDIA_VIEWER -> {
            PhotoStudioCard(modifier = Modifier.fillMaxWidth()) {
                PhotoStudioKeyValueRow("Fullscreen Gesture Mode", "Edge-to-edge swipe + pinch zoom")
                PhotoStudioKeyValueRow("Playback Engine", "Media3 ExoPlayer + Cast / DLNA")
                PhotoStudioKeyValueRow("Active Transition Motion", prefs.animationIntensity.label)
                overlayState.castUiState.activeDeviceName?.let { deviceName ->
                    PhotoStudioKeyValueRow("Active Cast Route", deviceName)
                }
            }
        }

        SettingsCategory.EDITORS -> {
            PhotoStudioCard(modifier = Modifier.fillMaxWidth()) {
                PhotoStudioKeyValueRow("Photo Editor Save Policy", "Non-destructive new JPEG copy")
                PhotoStudioKeyValueRow("Video Export Engine", "Media3 Transformer (Trim + Audio)")
                PhotoStudioKeyValueRow(
                    "Direct PC Upload Ready",
                    if (desktopUiState.pairedSession != null) "Paired (${desktopUiState.pairedSession.host})" else "Offline Local Only",
                )
            }
        }

        SettingsCategory.CONNECTIONS -> {
            PhotoStudioCard(modifier = Modifier.fillMaxWidth()) {
                PhotoStudioKeyValueRow(
                    "Controller Status",
                    when {
                        desktopUiState.pairedSession == null -> "Unpaired"
                        desktopUiState.isMockMode -> "Contract Fixture Mode"
                        desktopUiState.isConnected -> "Connected (${desktopUiState.pairedSession.host})"
                        else -> "Paired (Offline)"
                    },
                )
                SettingsSwitchRow(
                    title = "Auto-Reconnect on Wi-Fi Launch",
                    subtitle = "Automatically verify controller health over TLS on trusted Wi-Fi.",
                    checked = prefs.autoReconnectEnabled,
                    onCheckedChange = desktopCallbacks.onAutoReconnectChanged,
                )
                SettingsSwitchRow(
                    title = "Online Task Manager (Port 8770)",
                    subtitle = "Probe authorized remote controller endpoint via Tailscale/HTTPS.",
                    checked = prefs.onlineTaskManagerEnabled,
                    onCheckedChange = desktopCallbacks.onSetOnlineTaskManagerEnabled,
                )
                PhotoStudioTonalButton(
                    text = "Open PC Controller",
                    icon = Icons.Outlined.Computer,
                    onClick = { onNavigate(NavDestination.PC_CONTROLLER) },
                )
            }
        }

        SettingsCategory.BACKUP_SYNC -> {
            PhotoStudioCard(modifier = Modifier.fillMaxWidth()) {
                SettingsSwitchRow(
                    title = "Auto-Backup in Background",
                    subtitle = "Schedule periodic WorkManager LAN uploads to paired PC.",
                    checked = syncUiState.autoBackupEnabled,
                    onCheckedChange = syncCallbacks.onSetAutoBackup,
                )
                SettingsSwitchRow(
                    title = "Wi-Fi / Unmetered Only",
                    subtitle = "Block bulk transfers on cellular networks.",
                    checked = syncUiState.wifiOnlySync,
                    onCheckedChange = syncCallbacks.onSetWifiOnlySync,
                )
                SettingsSwitchRow(
                    title = "Charging Only Backup",
                    subtitle = "Defer scheduled uploads until device is plugged in.",
                    checked = syncUiState.chargingOnlyBackup,
                    onCheckedChange = syncCallbacks.onSetChargingOnlySync,
                )
                Text("Conflict Resolution Policy", style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.SemiBold)
                FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    ConflictResolutionPolicy.entries.forEach { policy ->
                        FilterChip(
                            selected = syncUiState.conflictPolicy == policy,
                            onClick = { syncCallbacks.onSetConflictPolicy(policy) },
                            label = { Text(policy.name.lowercase().replace('_', ' ').replaceFirstChar { it.uppercase() }) },
                        )
                    }
                }
                PhotoStudioTonalButton(
                    text = "Open Backup & Sync",
                    icon = Icons.Outlined.CloudSync,
                    onClick = { onNavigate(NavDestination.SYNC) },
                )
            }
        }

        SettingsCategory.PEOPLE_AI -> {
            PhotoStudioCard(modifier = Modifier.fillMaxWidth()) {
                PhotoStudioKeyValueRow("Synced Profiles", "${peopleUiState.people.size}")
                PhotoStudioKeyValueRow("Pending AI Face Reviews", "${peopleUiState.pendingReviews.size}")
                PhotoStudioKeyValueRow("Active Subscriptions", "${peopleUiState.subscriptions.count { it.autoDownload }}")
                PhotoStudioTonalButton(
                    text = "Open People & AI Review",
                    icon = Icons.Outlined.People,
                    onClick = { onNavigate(NavDestination.PEOPLE) },
                )
            }
        }

        else -> Unit
    }
}
