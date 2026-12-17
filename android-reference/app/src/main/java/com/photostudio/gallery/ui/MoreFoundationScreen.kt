package com.photostudio.gallery.ui

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.AutoAwesome
import androidx.compose.material.icons.outlined.CleaningServices
import androidx.compose.material.icons.outlined.CloudSync
import androidx.compose.material.icons.outlined.Collections
import androidx.compose.material.icons.outlined.Computer
import androidx.compose.material.icons.outlined.ContentCopy
import androidx.compose.material.icons.outlined.DeleteOutline
import androidx.compose.material.icons.outlined.FavoriteBorder
import androidx.compose.material.icons.outlined.Folder
import androidx.compose.material.icons.outlined.HealthAndSafety
import androidx.compose.material.icons.outlined.Lock
import androidx.compose.material.icons.outlined.Map
import androidx.compose.material.icons.outlined.Memory
import androidx.compose.material.icons.outlined.NetworkCheck
import androidx.compose.material.icons.outlined.Palette
import androidx.compose.material.icons.outlined.People
import androidx.compose.material.icons.outlined.PhotoLibrary
import androidx.compose.material.icons.outlined.PictureAsPdf
import androidx.compose.material.icons.outlined.Settings
import androidx.compose.material.icons.outlined.SmartDisplay
import androidx.compose.material.icons.outlined.Storage
import androidx.compose.material.icons.outlined.SystemUpdate
import androidx.compose.material.icons.outlined.Tune
import androidx.compose.material.icons.outlined.Videocam
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.unit.dp
import com.photostudio.core.model.AppModule
import com.photostudio.core.model.AppThemeMode
import com.photostudio.core.model.InstallationType
import com.photostudio.core.model.NavDestination
import com.photostudio.core.security.AppPreferences
import com.photostudio.gallery.R
import com.photostudio.gallery.RootUiState
import com.photostudio.gallery.ui.designsystem.ActivityBarPoint
import com.photostudio.gallery.ui.designsystem.ActivityChart
import com.photostudio.gallery.ui.designsystem.BentoGrid
import com.photostudio.gallery.ui.designsystem.ChartSegment
import com.photostudio.gallery.ui.designsystem.ConnectionCard
import com.photostudio.gallery.ui.designsystem.ExpandableNavigationItem
import com.photostudio.gallery.ui.designsystem.GlassCard
import com.photostudio.gallery.ui.designsystem.MetricCard
import com.photostudio.gallery.ui.designsystem.PhotoStudioKeyValueRow
import com.photostudio.gallery.ui.designsystem.PhotoStudioPrimaryButton
import com.photostudio.gallery.ui.designsystem.PhotoStudioSectionHeader
import com.photostudio.gallery.ui.designsystem.PhotoStudioStackedBarChart
import com.photostudio.gallery.ui.designsystem.PhotoStudioStatusBadge
import com.photostudio.gallery.ui.designsystem.PhotoStudioTonalButton
import com.photostudio.gallery.ui.designsystem.ProgressRing
import com.photostudio.gallery.ui.designsystem.SelectionPill
import com.photostudio.gallery.ui.gallery.GalleryUiState
import com.photostudio.gallery.ui.gallery.formatBytes
import com.photostudio.gallery.ui.pc.DesktopConnectionUiState
import com.photostudio.gallery.ui.theme.PhotoStudioDesign
import com.photostudio.gallery.ui.theme.PhotoStudioTheme

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun MoreFoundationScreen(
    uiState: RootUiState,
    galleryUiState: GalleryUiState,
    desktopUiState: DesktopConnectionUiState,
    trashCount: Int,
    onNavigate: (NavDestination) -> Unit,
    onOpenPrivateVault: () -> Unit,
    onOpenMap: () -> Unit,
    onOpenTrash: () -> Unit,
    onOpenPdfPicker: () -> Unit,
    onOpenSelfUpdater: () -> Unit,
    onRefreshStorage: () -> Unit,
    onClearThumbnailCache: () -> Unit,
    onScanLocalDuplicates: () -> Unit,
    onRunConnectionDiagnostics: () -> Unit,
    modifier: Modifier = Modifier,
    onOpenSettings: () -> Unit = {},
    onOpenModuleCustomizer: () -> Unit = {},
    onOpenFavorites: () -> Unit = {},
    onOpenVideos: () -> Unit = {},
    onOpenMemories: () -> Unit = {},
    onCompareDuplicateItems: (com.photostudio.core.model.MediaItem, com.photostudio.core.model.MediaItem) -> Unit = { _, _ -> },
    onTrashDuplicateItem: (com.photostudio.core.model.MediaItem) -> Unit = {},
) {
    LaunchedEffect(Unit) {
        if (galleryUiState.storageSummary == null) {
            onRefreshStorage()
        }
    }

    val prefs = uiState.preferences
    val visibleFavoriteModules = prefs.favoriteModules.filter { !prefs.hiddenModules.contains(it) }
    val statusColors = PhotoStudioDesign.tokens.status
    val activeModuleCount = AppModule.entries.size - prefs.hiddenModules.size

    Column(
        modifier = modifier
            .verticalScroll(rememberScrollState())
            .padding(horizontal = PhotoStudioDesign.tokens.screenPadding, vertical = 14.dp),
        verticalArrangement = Arrangement.spacedBy(PhotoStudioDesign.tokens.sectionGap),
    ) {
        ConnectionCard(
            title = "PhotoStudio Bento Hub",
            endpoint = "${prefs.themeMode.displayName} • ${prefs.accentColor.displayName} • $activeModuleCount modules",
            statusLabel = when {
                desktopUiState.isMockMode -> "Mock Mode"
                desktopUiState.isConnected -> "PC Online"
                desktopUiState.pairedSession != null -> "PC Paired"
                else -> "Standalone"
            },
            connected = desktopUiState.isConnected,
            contractBadge = PhotoStudioDesign.tokens.resolvedEffects.name.replace('_', ' '),
            onClick = { onNavigate(NavDestination.PC_CONTROLLER) },
            actions = {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    PhotoStudioPrimaryButton(
                        text = "Settings",
                        icon = Icons.Outlined.Settings,
                        onClick = onOpenSettings,
                        modifier = Modifier.weight(1f),
                    )
                    PhotoStudioTonalButton(
                        text = "Customize",
                        icon = Icons.Outlined.Tune,
                        onClick = onOpenModuleCustomizer,
                        modifier = Modifier.weight(1f),
                    )
                }
            },
        )

        val onlineWorkers = desktopUiState.workers.count { it.isOnline }
        val storage = galleryUiState.storageSummary
        val storageUsedFraction = if (storage != null && storage.deviceTotalBytes > 0L) {
            ((storage.deviceTotalBytes - storage.deviceFreeBytes).toFloat() / storage.deviceTotalBytes.toFloat()).coerceIn(0f, 1f)
        } else {
            0.34f
        }

        BentoGrid(
            compactColumns = 2,
            mediumColumns = 3,
            expandedColumns = 4,
            items = listOf(
                {
                    MetricCard(
                        label = "Active Workers",
                        value = "$onlineWorkers/${desktopUiState.workers.size}",
                        sublabel = "${desktopUiState.tasks.size} tasks queued",
                        icon = Icons.Outlined.Memory,
                        accentColor = if (onlineWorkers > 0) statusColors.success else MaterialTheme.colorScheme.primary,
                        progressFraction = if (desktopUiState.workers.isEmpty()) 0f else onlineWorkers.toFloat() / desktopUiState.workers.size.toFloat(),
                        onClick = { onNavigate(NavDestination.PC_CONTROLLER) },
                    )
                },
                {
                    MetricCard(
                        label = "Theme & Glass",
                        value = prefs.themeMode.displayName,
                        sublabel = "${prefs.accentColor.displayName} • ${prefs.visualEffectsMode.label}",
                        icon = Icons.Outlined.Palette,
                        onClick = onOpenSettings,
                    )
                },
                {
                    MetricCard(
                        label = "Media Library",
                        value = storage?.let { "${it.photosCount + it.videosCount}" } ?: "${uiState.capabilities?.sdkInt ?: "--"} API",
                        sublabel = storage?.let { "${formatBytes(it.photosBytes + it.videosBytes)} media" } ?: "Tap to inspect",
                        icon = Icons.Outlined.Storage,
                        progressFraction = storageUsedFraction,
                        onClick = onRefreshStorage,
                    )
                },
                {
                    MetricCard(
                        label = "Trash & Health",
                        value = "$trashCount trashed",
                        sublabel = "${galleryUiState.duplicateGroups.size} dup groups",
                        icon = Icons.Outlined.DeleteOutline,
                        accentColor = if (trashCount > 0) statusColors.warning else statusColors.info,
                        onClick = onOpenTrash,
                    )
                },
            ),
        )

        if (visibleFavoriteModules.isNotEmpty()) {
            PhotoStudioSectionHeader(
                title = "Pinned Bento Modules",
                actionLabel = "Customize",
                onActionClick = onOpenModuleCustomizer,
            )
            BentoGrid(
                compactColumns = 2,
                mediumColumns = 3,
                expandedColumns = 4,
                items = visibleFavoriteModules.map { module ->
                    @Composable {
                        ExpandableNavigationItem(
                            title = module.title,
                            subtitle = bentoModuleSubtitle(module, desktopUiState, galleryUiState),
                            icon = bentoModuleIcon(module),
                            selected = false,
                            onClick = {
                                launchBentoModule(
                                    module = module,
                                    onNavigate = onNavigate,
                                    onOpenPrivateVault = onOpenPrivateVault,
                                    onOpenMap = onOpenMap,
                                    onOpenSelfUpdater = onOpenSelfUpdater,
                                    onOpenSettings = onOpenSettings,
                                    onOpenFavorites = onOpenFavorites,
                                    onOpenVideos = onOpenVideos,
                                    onOpenMemories = onOpenMemories,
                                    onScanLocalDuplicates = onScanLocalDuplicates,
                                    onRunConnectionDiagnostics = onRunConnectionDiagnostics,
                                )
                            },
                        )
                    }
                },
            )
        }

        PhotoStudioSectionHeader(title = "All Modules & Tools")
        FlowRow(
            horizontalArrangement = Arrangement.spacedBy(8.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            if (!prefs.hiddenModules.contains(AppModule.PRIVATE_VAULT)) {
                SelectionPill(
                    label = stringResource(R.string.vault_nav_label),
                    icon = Icons.Outlined.Lock,
                    selected = false,
                    onClick = onOpenPrivateVault,
                )
            }
            if (!prefs.hiddenModules.contains(AppModule.LOCATIONS)) {
                SelectionPill(
                    label = stringResource(R.string.map_nav_label),
                    icon = Icons.Outlined.Map,
                    selected = false,
                    onClick = onOpenMap,
                )
            }
            if (!prefs.hiddenModules.contains(AppModule.FOLDERS)) {
                SelectionPill(
                    label = stringResource(R.string.nav_folders),
                    icon = Icons.Outlined.Folder,
                    selected = false,
                    onClick = { onNavigate(NavDestination.FOLDERS) },
                )
            }
            if (!prefs.hiddenModules.contains(AppModule.SYNCHRONIZATION)) {
                SelectionPill(
                    label = stringResource(R.string.nav_sync),
                    icon = Icons.Outlined.CloudSync,
                    selected = false,
                    onClick = { onNavigate(NavDestination.SYNC) },
                )
            }
            SelectionPill(
                label = stringResource(R.string.gallery_trash),
                badgeText = "$trashCount",
                icon = Icons.Outlined.DeleteOutline,
                selected = false,
                onClick = onOpenTrash,
            )
            SelectionPill(
                label = stringResource(R.string.pdf_nav_label),
                icon = Icons.Outlined.PictureAsPdf,
                selected = false,
                onClick = onOpenPdfPicker,
            )
            if (!prefs.hiddenModules.contains(AppModule.APPLICATION_UPDATES)) {
                SelectionPill(
                    label = stringResource(R.string.updates_nav_label),
                    icon = Icons.Outlined.SystemUpdate,
                    selected = false,
                    onClick = onOpenSelfUpdater,
                )
            }
        }

        LocalStorageAndDuplicatesCard(
            galleryUiState = galleryUiState,
            desktopUiState = desktopUiState,
            trashCount = trashCount,
            storageUsedFraction = storageUsedFraction,
            onRefreshStorage = onRefreshStorage,
            onClearThumbnailCache = onClearThumbnailCache,
            onScanLocalDuplicates = onScanLocalDuplicates,
            onCompareDuplicateItems = onCompareDuplicateItems,
            onTrashDuplicateItem = onTrashDuplicateItem,
        )

        FoundationDiagnosticsCard(
            uiState = uiState,
            desktopUiState = desktopUiState,
            onRunConnectionDiagnostics = onRunConnectionDiagnostics,
        )

        Spacer(modifier = Modifier.height(14.dp))
    }
}

fun launchBentoModule(
    module: AppModule,
    onNavigate: (NavDestination) -> Unit,
    onOpenPrivateVault: () -> Unit,
    onOpenMap: () -> Unit,
    onOpenSelfUpdater: () -> Unit,
    onOpenSettings: () -> Unit,
    onOpenFavorites: () -> Unit,
    onOpenVideos: () -> Unit,
    onOpenMemories: () -> Unit,
    onScanLocalDuplicates: () -> Unit,
    onRunConnectionDiagnostics: () -> Unit,
) {
    when (module) {
        AppModule.PRIVATE_VAULT -> onOpenPrivateVault()
        AppModule.LOCATIONS -> onOpenMap()
        AppModule.APPLICATION_UPDATES -> onOpenSelfUpdater()
        AppModule.SETTINGS -> onOpenSettings()
        AppModule.FAVORITES -> onOpenFavorites()
        AppModule.VIDEOS -> onOpenVideos()
        AppModule.MEMORIES -> onOpenMemories()
        AppModule.DUPLICATE_MANAGEMENT -> onScanLocalDuplicates()
        AppModule.NETWORK_DIAGNOSTICS -> onRunConnectionDiagnostics()
        AppModule.AI_TASKS, AppModule.WORKER_MANAGEMENT, AppModule.MEDIA_HEALTH, AppModule.PC_LIBRARY ->
            onNavigate(NavDestination.PC_CONTROLLER)
        AppModule.STORAGE_ANALYSIS -> onOpenSettings()
        AppModule.PHOTO_EDITOR, AppModule.VIDEO_EDITOR -> onNavigate(NavDestination.GALLERY)
        else -> module.navDestination?.let(onNavigate)
    }
}

private fun bentoModuleIcon(module: AppModule): ImageVector = when (module) {
    AppModule.PHOTOS -> Icons.Outlined.PhotoLibrary
    AppModule.ALBUMS -> Icons.Outlined.Collections
    AppModule.FOLDERS -> Icons.Outlined.Folder
    AppModule.PEOPLE -> Icons.Outlined.People
    AppModule.FAVORITES -> Icons.Outlined.FavoriteBorder
    AppModule.MEMORIES -> Icons.Outlined.AutoAwesome
    AppModule.LOCATIONS -> Icons.Outlined.Map
    AppModule.VIDEOS -> Icons.Outlined.Videocam
    AppModule.PRIVATE_VAULT -> Icons.Outlined.Lock
    AppModule.PC_LIBRARY, AppModule.PC_CONTROLLER -> Icons.Outlined.Computer
    AppModule.BACKUP, AppModule.SYNCHRONIZATION -> Icons.Outlined.CloudSync
    AppModule.AI_TASKS -> Icons.Outlined.SmartDisplay
    AppModule.WORKER_MANAGEMENT -> Icons.Outlined.Memory
    AppModule.STORAGE_ANALYSIS -> Icons.Outlined.CleaningServices
    AppModule.DUPLICATE_MANAGEMENT -> Icons.Outlined.ContentCopy
    AppModule.MEDIA_HEALTH -> Icons.Outlined.HealthAndSafety
    AppModule.PHOTO_EDITOR, AppModule.VIDEO_EDITOR -> Icons.Outlined.Tune
    AppModule.APPLICATION_UPDATES -> Icons.Outlined.SystemUpdate
    AppModule.NETWORK_DIAGNOSTICS -> Icons.Outlined.NetworkCheck
    AppModule.SETTINGS -> Icons.Outlined.Settings
}

private fun bentoModuleSubtitle(
    module: AppModule,
    desktopUiState: DesktopConnectionUiState,
    galleryUiState: GalleryUiState,
): String = when (module) {
    AppModule.AI_TASKS -> "${desktopUiState.tasks.size} desktop tasks"
    AppModule.WORKER_MANAGEMENT -> "${desktopUiState.workers.count { it.isOnline }}/${desktopUiState.workers.size} workers online"
    AppModule.DUPLICATE_MANAGEMENT -> "${galleryUiState.duplicateGroups.size} groups"
    AppModule.PC_CONTROLLER, AppModule.PC_LIBRARY ->
        if (desktopUiState.isConnected) "Connected" else if (desktopUiState.pairedSession != null) "Paired" else "Offline"
    else -> module.category.label
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun LocalStorageAndDuplicatesCard(
    galleryUiState: GalleryUiState,
    desktopUiState: DesktopConnectionUiState,
    trashCount: Int,
    storageUsedFraction: Float,
    onRefreshStorage: () -> Unit,
    onClearThumbnailCache: () -> Unit,
    onScanLocalDuplicates: () -> Unit,
    onCompareDuplicateItems: (com.photostudio.core.model.MediaItem, com.photostudio.core.model.MediaItem) -> Unit = { _, _ -> },
    onTrashDuplicateItem: (com.photostudio.core.model.MediaItem) -> Unit = {},
) {
    var showClearCacheConfirm by rememberSaveable { mutableStateOf(false) }

    if (showClearCacheConfirm) {
        AlertDialog(
            onDismissRequest = { showClearCacheConfirm = false },
            title = { Text(stringResource(R.string.storage_clear_cache)) },
            text = {
                Text("Clear cached image and video thumbnails stored on this device? Original photos and videos are never touched.")
            },
            confirmButton = {
                TextButton(
                    onClick = {
                        showClearCacheConfirm = false
                        onClearThumbnailCache()
                    },
                ) {
                    Text(stringResource(R.string.dialog_confirm))
                }
            },
            dismissButton = {
                TextButton(onClick = { showClearCacheConfirm = false }) {
                    Text(stringResource(R.string.dialog_cancel))
                }
            },
        )
    }

    GlassCard(modifier = Modifier.fillMaxWidth()) {
        PhotoStudioSectionHeader(title = stringResource(R.string.storage_local_title))
        val storage = galleryUiState.storageSummary
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(14.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            ProgressRing(
                fraction = storageUsedFraction,
                centerLabel = "${(storageUsedFraction * 100).toInt()}%",
                caption = "Disk Used",
                sizeDp = 76.dp,
            )
            Column(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                if (storage != null) {
                    val photosMb = (storage.photosBytes / (1024f * 1024f)).coerceAtLeast(0.1f)
                    val videosMb = (storage.videosBytes / (1024f * 1024f)).coerceAtLeast(0.1f)
                    val trashMb = (storage.trashBytes / (1024f * 1024f))
                    PhotoStudioStackedBarChart(
                        segments = listOf(
                            ChartSegment("Photos", photosMb, MaterialTheme.colorScheme.primary),
                            ChartSegment("Videos", videosMb, PhotoStudioDesign.tokens.status.info),
                            ChartSegment("Trash", trashMb, PhotoStudioDesign.tokens.status.warning),
                        ),
                    )
                    PhotoStudioKeyValueRow(
                        "Free / Total",
                        "${formatBytes(storage.deviceFreeBytes)} / ${formatBytes(storage.deviceTotalBytes)}",
                        monospaceValue = true,
                    )
                    PhotoStudioKeyValueRow("Thumb Cache", formatBytes(storage.thumbnailCacheBytes), monospaceValue = true)
                } else {
                    Text(
                        text = "Tap Refresh to inspect device capacity, disk cache, and media footprint.",
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
            }
        }

        ActivityChart(
            points = listOf(
                ActivityBarPoint("Photos", (storage?.photosCount ?: 12).toFloat(), highlighted = true),
                ActivityBarPoint("Videos", (storage?.videosCount ?: 4).toFloat()),
                ActivityBarPoint("Tasks", desktopUiState.tasks.size.coerceAtLeast(1).toFloat(), highlighted = desktopUiState.tasks.isNotEmpty()),
                ActivityBarPoint("Nodes", desktopUiState.workers.count { it.isOnline }.coerceAtLeast(1).toFloat()),
                ActivityBarPoint("Trash", trashCount.coerceAtLeast(1).toFloat()),
            ),
            height = 60.dp,
        )

        FlowRow(
            horizontalArrangement = Arrangement.spacedBy(8.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            PhotoStudioTonalButton(text = stringResource(R.string.storage_refresh), onClick = onRefreshStorage)
            PhotoStudioTonalButton(
                text = stringResource(R.string.storage_clear_cache),
                icon = Icons.Outlined.CleaningServices,
                onClick = { showClearCacheConfirm = true },
            )
            PhotoStudioPrimaryButton(
                text = stringResource(R.string.storage_scan_duplicates),
                icon = if (galleryUiState.isScanningDuplicates) null else Icons.Outlined.ContentCopy,
                enabled = !galleryUiState.isScanningDuplicates,
                onClick = onScanLocalDuplicates,
            )
        }
        if (galleryUiState.isScanningDuplicates) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                CircularProgressIndicator(modifier = Modifier.size(16.dp), strokeWidth = 2.dp)
                Spacer(modifier = Modifier.width(8.dp))
                Text("Scanning local media hashes…", style = MaterialTheme.typography.bodySmall)
            }
        }
        if (galleryUiState.duplicateGroups.isNotEmpty()) {
            var reviewingGroup by remember { mutableStateOf<com.photostudio.core.model.DuplicateMediaGroup?>(null) }
            Text(
                text = "Duplicate Groups Found (${galleryUiState.duplicateGroups.size})",
                style = MaterialTheme.typography.labelLarge,
                color = MaterialTheme.colorScheme.primary,
            )
            galleryUiState.duplicateGroups.take(5).forEach { group ->
                Surface(
                    shape = RoundedCornerShape(10.dp),
                    color = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.55f),
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(vertical = 3.dp)
                        .clickable { reviewingGroup = group },
                ) {
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(horizontal = 10.dp, vertical = 8.dp),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Text(
                            text = "${group.items.size} copies (${formatBytes(group.sizeBytes)} each): ${group.items.joinToString(", ") { it.displayName }}",
                            style = MaterialTheme.typography.bodySmall,
                            modifier = Modifier.weight(1f),
                        )
                        Spacer(modifier = Modifier.width(8.dp))
                        Text(
                            text = "Review",
                            style = MaterialTheme.typography.labelMedium,
                            color = MaterialTheme.colorScheme.primary,
                        )
                    }
                }
            }
            reviewingGroup?.let { grp ->
                AlertDialog(
                    onDismissRequest = { reviewingGroup = null },
                    title = { Text("Duplicate Group (${grp.items.size} copies)") },
                    text = {
                        Column(
                            modifier = Modifier.verticalScroll(rememberScrollState()),
                            verticalArrangement = Arrangement.spacedBy(8.dp),
                        ) {
                            Text(
                                text = "Each copy is ${formatBytes(grp.sizeBytes)}. PhotoStudio preserves all originals until you choose to remove duplicates.",
                                style = MaterialTheme.typography.bodySmall,
                            )
                            grp.items.forEachIndexed { idx, item ->
                                Surface(
                                    shape = RoundedCornerShape(8.dp),
                                    color = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.5f),
                                    modifier = Modifier.fillMaxWidth(),
                                ) {
                                    Column(modifier = Modifier.padding(10.dp)) {
                                        Text(
                                            text = item.displayName,
                                            style = MaterialTheme.typography.labelLarge,
                                        )
                                        Text(
                                            text = item.bucketName ?: item.contentUri.toString(),
                                            style = MaterialTheme.typography.bodySmall,
                                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                                        )
                                        if (idx == 0) {
                                            Text(
                                                text = "Recommended Keep",
                                                style = MaterialTheme.typography.labelSmall,
                                                color = MaterialTheme.colorScheme.primary,
                                            )
                                        } else {
                                            TextButton(
                                                onClick = {
                                                    onTrashDuplicateItem(item)
                                                    reviewingGroup = null
                                                },
                                            ) {
                                                Text(
                                                    text = "Move Copy to Trash",
                                                    color = MaterialTheme.colorScheme.error,
                                                )
                                            }
                                        }
                                    }
                                }
                            }
                        }
                    },
                    dismissButton = {
                        if (grp.items.size >= 2) {
                            TextButton(
                                onClick = {
                                    onCompareDuplicateItems(grp.items[0], grp.items[1])
                                    reviewingGroup = null
                                },
                            ) {
                                Text("Compare Side-by-Side")
                            }
                        }
                    },
                    confirmButton = {
                        TextButton(onClick = { reviewingGroup = null }) {
                            Text("Close")
                        }
                    },
                )
            }
        }
    }
}

@Composable
private fun FoundationDiagnosticsCard(
    uiState: RootUiState,
    desktopUiState: DesktopConnectionUiState,
    onRunConnectionDiagnostics: () -> Unit,
) {
    GlassCard(modifier = Modifier.fillMaxWidth()) {
        PhotoStudioSectionHeader(title = stringResource(R.string.diagnostics_title))
        val caps = uiState.capabilities
        if (caps != null) {
            PhotoStudioKeyValueRow("Device", "${caps.deviceManufacturer} ${caps.deviceModel}")
            PhotoStudioKeyValueRow("Android API", "${caps.androidRelease} (API ${caps.sdkInt})", monospaceValue = true)
            PhotoStudioKeyValueRow("Storage Mode", caps.storagePermissionMode.name)
            PhotoStudioKeyValueRow("Profile Mode", caps.profileIsolationMode.name)
        }
        val idPrefix = uiState.preferences.installationId.take(8).ifBlank { "initializing" }
        PhotoStudioKeyValueRow("Installation Scope", "${uiState.installationType.wireValue} ($idPrefix)", monospaceValue = true)
        val connLabel = when {
            desktopUiState.pairedSession == null -> "Unpaired"
            desktopUiState.isMockMode -> "Mock Fixtures"
            desktopUiState.isConnected -> "Connected (${desktopUiState.pairedSession.host})"
            else -> "Paired (Offline)"
        }
        PhotoStudioKeyValueRow("Contract Status", "${uiState.contractVersion} ($connLabel)", monospaceValue = true)

        Spacer(modifier = Modifier.height(4.dp))
        PhotoStudioTonalButton(
            text = stringResource(R.string.diagnostics_run_probes),
            icon = Icons.Outlined.NetworkCheck,
            enabled = !desktopUiState.isRunningConnectionDiagnostics,
            onClick = onRunConnectionDiagnostics,
        )
        desktopUiState.connectionDiagnosticsReport?.let { report ->
            Text(
                text = report,
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.primary,
            )
        }
    }
}

@Preview(showBackground = true)
@Composable
private fun MoreFoundationPreview() {
    PhotoStudioTheme {
        MoreFoundationScreen(
            uiState = RootUiState(
                preferences = AppPreferences(themeMode = AppThemeMode.MIDNIGHT_GLASS),
                installationType = InstallationType.NORMAL,
            ),
            galleryUiState = GalleryUiState(),
            desktopUiState = DesktopConnectionUiState(),
            trashCount = 0,
            onNavigate = {},
            onOpenPrivateVault = {},
            onOpenMap = {},
            onOpenTrash = {},
            onOpenPdfPicker = {},
            onOpenSelfUpdater = {},
            onRefreshStorage = {},
            onClearThumbnailCache = {},
            onScanLocalDuplicates = {},
            onRunConnectionDiagnostics = {},
        )
    }
}
