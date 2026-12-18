package com.photostudio.gallery.ui

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.os.Build
import android.provider.Settings
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.CleaningServices
import androidx.compose.material.icons.outlined.Computer
import androidx.compose.material.icons.outlined.ContentCopy
import androidx.compose.material.icons.outlined.Description
import androidx.compose.material.icons.outlined.Language
import androidx.compose.material.icons.outlined.Lock
import androidx.compose.material.icons.outlined.NetworkCheck
import androidx.compose.material.icons.outlined.Notifications
import androidx.compose.material.icons.outlined.Share
import androidx.compose.material.icons.outlined.SystemUpdate
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.FilterChip
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.core.app.NotificationManagerCompat
import androidx.core.net.toUri
import com.photostudio.core.model.AnimationIntensityOption
import com.photostudio.core.model.NavDestination
import com.photostudio.core.model.PerformanceMode
import com.photostudio.core.model.VisualEffectsMode
import com.photostudio.gallery.BuildConfig
import com.photostudio.gallery.R
import com.photostudio.gallery.RootUiState
import com.photostudio.gallery.ui.designsystem.ChartSegment
import com.photostudio.gallery.ui.designsystem.PhotoStudioCard
import com.photostudio.gallery.ui.designsystem.PhotoStudioKeyValueRow
import com.photostudio.gallery.ui.designsystem.PhotoStudioPrimaryButton
import com.photostudio.gallery.ui.designsystem.PhotoStudioStackedBarChart
import com.photostudio.gallery.ui.designsystem.PhotoStudioStatusBadge
import com.photostudio.gallery.ui.designsystem.PhotoStudioTonalButton
import com.photostudio.gallery.ui.gallery.GalleryUiState
import com.photostudio.gallery.ui.gallery.formatBytes
import com.photostudio.gallery.ui.pc.DesktopConnectionUiState
import com.photostudio.gallery.ui.theme.PhotoStudioDesign

@OptIn(ExperimentalLayoutApi::class)
@Composable
internal fun ConnectivityAndSystemSettingsSubpage(
    category: SettingsCategory,
    uiState: RootUiState,
    galleryUiState: GalleryUiState,
    desktopUiState: DesktopConnectionUiState,
    overlayState: RootOverlayState,
    appCallbacks: RootAppCallbacks,
    galleryCallbacks: GalleryCallbacks,
    desktopCallbacks: DesktopCallbacks,
    vaultCallbacks: VaultCallbacks,
    onNavigate: (NavDestination) -> Unit,
    onOpenVault: () -> Unit,
    onOpenSelfUpdater: () -> Unit,
) {
    val prefs = uiState.preferences
    val context = LocalContext.current

    when (category) {
        SettingsCategory.WORKERS -> {
            val onlineWorkers = desktopUiState.workers.count { it.isOnline }
            PhotoStudioCard(modifier = Modifier.fillMaxWidth()) {
                PhotoStudioKeyValueRow("Registered Workers", "${desktopUiState.workers.size}")
                PhotoStudioKeyValueRow("Online Nodes", "$onlineWorkers")
                PhotoStudioKeyValueRow("Active Queue Tasks", "${desktopUiState.tasks.size}")
                PhotoStudioTonalButton(
                    text = "Open Worker & Task Dashboard",
                    icon = Icons.Outlined.Computer,
                    onClick = { onNavigate(NavDestination.PC_CONTROLLER) },
                )
            }
        }

        SettingsCategory.PRIVACY_SECURITY -> {
            PhotoStudioCard(modifier = Modifier.fillMaxWidth()) {
                Text("Private Vault Auto-Lock Timer", style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.SemiBold)
                FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    listOf(0 to "Immediate", 30 to "30s", 60 to "1m", 180 to "3m", 300 to "5m").forEach { (sec, label) ->
                        FilterChip(
                            selected = prefs.vaultAutoLockSeconds == sec,
                            onClick = { vaultCallbacks.onSetVaultAutoLockSeconds(sec) },
                            label = { Text(label) },
                        )
                    }
                }
                SettingsSwitchRow(
                    title = "OpenStreetMap Online Map Tiles",
                    subtitle = "Allow loading live map tiles in Photo Map (disabled by default for privacy).",
                    checked = prefs.osmTilesConsent,
                    onCheckedChange = appCallbacks.onOsmTilesConsentChanged,
                )
                PhotoStudioTonalButton(
                    text = "Open Private Vault (Password / Biometrics)",
                    icon = Icons.Outlined.Lock,
                    onClick = onOpenVault,
                )
            }
        }

        SettingsCategory.STORAGE -> {
            val storage = galleryUiState.storageSummary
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
                                galleryCallbacks.onClearThumbnailCache()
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

            PhotoStudioCard(modifier = Modifier.fillMaxWidth()) {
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
                    PhotoStudioKeyValueRow("Device Free / Total", "${formatBytes(storage.deviceFreeBytes)} / ${formatBytes(storage.deviceTotalBytes)}", monospaceValue = true)
                    PhotoStudioKeyValueRow("Photos (${storage.photosCount})", formatBytes(storage.photosBytes), monospaceValue = true)
                    PhotoStudioKeyValueRow("Videos (${storage.videosCount})", formatBytes(storage.videosBytes), monospaceValue = true)
                    PhotoStudioKeyValueRow("Thumbnail Disk Cache", formatBytes(storage.thumbnailCacheBytes), monospaceValue = true)
                } else {
                    Text("Inspect storage breakdown, thumbnail cache, and local duplicates.", style = MaterialTheme.typography.bodySmall)
                }
                FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    PhotoStudioTonalButton(text = "Refresh", onClick = galleryCallbacks.onRefreshStorage)
                    PhotoStudioTonalButton(
                        text = "Clear Cache",
                        icon = Icons.Outlined.CleaningServices,
                        onClick = { showClearCacheConfirm = true },
                        modifier = Modifier.testTag("settings_clear_cache_button"),
                    )
                    PhotoStudioPrimaryButton(
                        text = if (galleryUiState.isScanningDuplicates) "Scanning…" else "Scan Duplicates",
                        icon = Icons.Outlined.ContentCopy,
                        enabled = !galleryUiState.isScanningDuplicates,
                        onClick = galleryCallbacks.onScanLocalDuplicates,
                    )
                }
            }
        }

        SettingsCategory.PERFORMANCE -> {
            PhotoStudioCard(modifier = Modifier.fillMaxWidth()) {
                Text("Visual Effects Tier (${PhotoStudioDesign.tokens.resolvedEffects.name.replace('_', ' ')})", style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.SemiBold)
                FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    VisualEffectsMode.entries.forEach { mode ->
                        FilterChip(
                            selected = prefs.visualEffectsMode == mode,
                            onClick = { appCallbacks.onVisualEffectsModeSelected(mode) },
                            label = { Text(mode.label) },
                        )
                    }
                }
                Text("Performance Profile", style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.SemiBold)
                FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    PerformanceMode.entries.forEach { mode ->
                        FilterChip(
                            selected = prefs.performanceMode == mode,
                            onClick = { appCallbacks.onPerformanceModeSelected(mode) },
                            label = { Text(mode.name.lowercase().replace('_', ' ').replaceFirstChar { it.uppercase() }) },
                        )
                    }
                }
                Text("Motion & Animations", style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.SemiBold)
                FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    AnimationIntensityOption.entries.forEach { anim ->
                        FilterChip(
                            selected = prefs.animationIntensity == anim,
                            onClick = { appCallbacks.onAnimationIntensitySelected(anim) },
                            label = { Text(anim.label) },
                        )
                    }
                }
                SettingsSwitchRow(
                    title = "Compact Layout Density",
                    subtitle = "Reduces margins and card padding across dashboards.",
                    checked = prefs.compactLayout,
                    onCheckedChange = appCallbacks.onCompactLayoutChanged,
                )
                SettingsSwitchRow(
                    title = "Tactile Haptics",
                    subtitle = "Subtle haptic feedback on tab switches and selection.",
                    checked = prefs.hapticsEnabled,
                    onCheckedChange = appCallbacks.onHapticsChanged,
                )
            }
        }

        SettingsCategory.NOTIFICATIONS -> {
            val enabled = NotificationManagerCompat.from(context).areNotificationsEnabled()
            PhotoStudioCard(modifier = Modifier.fillMaxWidth()) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Text("Notification Permission", style = MaterialTheme.typography.bodyMedium, fontWeight = FontWeight.Medium)
                    PhotoStudioStatusBadge(
                        label = if (enabled) "Enabled" else "Blocked",
                        color = if (enabled) PhotoStudioDesign.tokens.status.success else PhotoStudioDesign.tokens.status.warning,
                    )
                }
                PhotoStudioTonalButton(
                    text = "Open Android Notification Channels",
                    icon = Icons.Outlined.Notifications,
                    onClick = {
                        val intent = Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS).apply {
                            putExtra(Settings.EXTRA_APP_PACKAGE, context.packageName)
                        }
                        runCatching { context.startActivity(intent) }
                    },
                )
            }
        }

        SettingsCategory.LANGUAGE -> {
            val currentLocale = LocalConfiguration.current.locales[0].displayName
            PhotoStudioCard(modifier = Modifier.fillMaxWidth()) {
                PhotoStudioKeyValueRow("Active App Locale", currentLocale)
                PhotoStudioKeyValueRow("Bundled Languages", "English (default), Tamil (தமிழ்)")
                PhotoStudioTonalButton(
                    text = "Change App Language",
                    icon = Icons.Outlined.Language,
                    onClick = {
                        val intent = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                            Intent(Settings.ACTION_APP_LOCALE_SETTINGS, "package:${context.packageName}".toUri())
                        } else {
                            Intent(Settings.ACTION_LOCALE_SETTINGS)
                        }
                        runCatching { context.startActivity(intent) }
                    },
                )
            }
        }

        SettingsCategory.UPDATES -> {
            PhotoStudioCard(modifier = Modifier.fillMaxWidth()) {
                PhotoStudioKeyValueRow("Installed Version", "${BuildConfig.VERSION_NAME} (${BuildConfig.VERSION_CODE})", monospaceValue = true)
                overlayState.apkManifest?.latest?.let { latest ->
                    PhotoStudioKeyValueRow("Latest Release", latest.versionName, monospaceValue = true)
                }
                PhotoStudioPrimaryButton(
                    text = "Open Signed Self-Updater",
                    icon = Icons.Outlined.SystemUpdate,
                    onClick = onOpenSelfUpdater,
                )
            }
        }

        SettingsCategory.HELP_DIAGNOSTICS -> {
            var copiedFeedback by rememberSaveable { mutableStateOf(false) }
            val caps = uiState.capabilities
            val connLabel = when {
                desktopUiState.pairedSession == null -> "Unpaired"
                desktopUiState.isMockMode -> "Mock Fixtures"
                desktopUiState.isConnected -> "Connected"
                else -> "Paired (Offline)"
            }
            val redactedReport = buildRedactedDiagnosticReport(
                appVersionName = BuildConfig.VERSION_NAME,
                appVersionCode = BuildConfig.VERSION_CODE,
                contractVersion = uiState.contractVersion,
                apiVersion = uiState.apiVersion,
                installationType = uiState.installationType.wireValue,
                installationId = prefs.installationId,
                themeModeName = prefs.themeMode.displayName,
                accentName = prefs.accentColor.displayName,
                visualEffectsName = PhotoStudioDesign.tokens.resolvedEffects.name,
                deviceSummary = caps?.let { "${it.deviceManufacturer} ${it.deviceModel}" },
                androidRelease = caps?.androidRelease,
                sdkInt = caps?.sdkInt,
                storageMode = caps?.storagePermissionMode?.name,
                profileMode = caps?.profileIsolationMode?.name,
                connectionStateLabel = connLabel,
                diagnosticsProbeSummary = desktopUiState.connectionDiagnosticsReport,
            )

            PhotoStudioCard(modifier = Modifier.fillMaxWidth()) {
                if (caps != null) {
                    PhotoStudioKeyValueRow("Device", "${caps.deviceManufacturer} ${caps.deviceModel}")
                    PhotoStudioKeyValueRow("Android API", "${caps.androidRelease} (API ${caps.sdkInt})", monospaceValue = true)
                    PhotoStudioKeyValueRow("Storage Mode", caps.storagePermissionMode.name)
                    PhotoStudioKeyValueRow("Profile Mode", caps.profileIsolationMode.name)
                }
                PhotoStudioKeyValueRow("Installation ID", "${prefs.installationId.take(8).ifBlank { "pending" }}***", monospaceValue = true)
                PhotoStudioTonalButton(
                    text = if (desktopUiState.isRunningConnectionDiagnostics) "Running Probes…" else "Run Connection Diagnostics",
                    icon = Icons.Outlined.NetworkCheck,
                    enabled = !desktopUiState.isRunningConnectionDiagnostics,
                    onClick = desktopCallbacks.onRunConnectionDiagnostics,
                )
                desktopUiState.connectionDiagnosticsReport?.let { report ->
                    Text(report, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.primary)
                }
                FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    PhotoStudioTonalButton(
                        text = if (copiedFeedback) "Report Copied" else "Copy Diagnostic Report",
                        icon = Icons.Outlined.ContentCopy,
                        onClick = {
                            val cm = context.getSystemService(Context.CLIPBOARD_SERVICE) as? ClipboardManager
                            cm?.setPrimaryClip(ClipData.newPlainText("PhotoStudio Diagnostics", redactedReport))
                            copiedFeedback = true
                        },
                        modifier = Modifier.testTag("settings_copy_diagnostics_button"),
                    )
                    PhotoStudioTonalButton(
                        text = "Share Report",
                        icon = Icons.Outlined.Share,
                        onClick = {
                            val sendIntent = Intent(Intent.ACTION_SEND).apply {
                                type = "text/plain"
                                putExtra(Intent.EXTRA_SUBJECT, "PhotoStudio Diagnostic Report")
                                putExtra(Intent.EXTRA_TEXT, redactedReport)
                            }
                            runCatching { context.startActivity(Intent.createChooser(sendIntent, "Share Diagnostic Report")) }
                        },
                        modifier = Modifier.testTag("settings_share_diagnostics_button"),
                    )
                }
            }
        }

        SettingsCategory.ABOUT -> {
            var showLicensesDialog by rememberSaveable { mutableStateOf(false) }

            if (showLicensesDialog) {
                OpenSourceLicensesDialog(onDismiss = { showLicensesDialog = false })
            }

            PhotoStudioCard(modifier = Modifier.fillMaxWidth()) {
                PhotoStudioKeyValueRow("Application", "PhotoStudio")
                PhotoStudioKeyValueRow("Version", "${BuildConfig.VERSION_NAME} (${BuildConfig.VERSION_CODE})", monospaceValue = true)
                PhotoStudioKeyValueRow("Contract Version", uiState.contractVersion, monospaceValue = true)
                PhotoStudioKeyValueRow("API Version", uiState.apiVersion, monospaceValue = true)
                PhotoStudioKeyValueRow("Installation Scope", uiState.installationType.wireValue)
                PhotoStudioTonalButton(
                    text = "Open-Source Licenses",
                    icon = Icons.Outlined.Description,
                    onClick = { showLicensesDialog = true },
                    modifier = Modifier.testTag("settings_open_source_licenses_button"),
                )
            }
        }

        else -> Unit
    }
}

@Composable
private fun OpenSourceLicensesDialog(onDismiss: () -> Unit) {
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text("Open-Source Licenses") },
        text = {
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .heightIn(max = 360.dp)
                    .verticalScroll(rememberScrollState()),
                verticalArrangement = Arrangement.spacedBy(10.dp),
            ) {
                SettingsCatalog.openSourceLicenses.forEachIndexed { idx, entry ->
                    Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
                        Text(entry.library, style = MaterialTheme.typography.labelLarge, fontWeight = FontWeight.SemiBold)
                        Text("${entry.license} • ${entry.purpose}", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                    }
                    if (idx < SettingsCatalog.openSourceLicenses.lastIndex) {
                        HorizontalDivider()
                    }
                }
            }
        },
        confirmButton = {
            TextButton(onClick = onDismiss) {
                Text(stringResource(R.string.dialog_confirm))
            }
        },
    )
}

@Composable
internal fun SettingsSwitchRow(
    title: String,
    subtitle: String,
    checked: Boolean,
    onCheckedChange: (Boolean) -> Unit,
) {
    Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Column(modifier = Modifier.weight(1f)) {
            Text(title, style = MaterialTheme.typography.bodyMedium, fontWeight = FontWeight.Medium)
            Text(subtitle, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
        }
        Switch(checked = checked, onCheckedChange = onCheckedChange)
    }
}
