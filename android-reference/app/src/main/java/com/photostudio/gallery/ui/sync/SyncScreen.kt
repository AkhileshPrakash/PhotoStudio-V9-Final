package com.photostudio.gallery.ui.sync

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.ArrowDownward
import androidx.compose.material.icons.outlined.ArrowUpward
import androidx.compose.material.icons.outlined.Cancel
import androidx.compose.material.icons.outlined.CheckCircle
import androidx.compose.material.icons.outlined.CloudSync
import androidx.compose.material.icons.outlined.DeleteOutline
import androidx.compose.material.icons.outlined.Download
import androidx.compose.material.icons.outlined.Pause
import androidx.compose.material.icons.outlined.PlayArrow
import androidx.compose.material.icons.outlined.SwapVert
import androidx.compose.material.icons.outlined.WarningAmber
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.AssistChip
import androidx.compose.material3.Button
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.unit.dp
import com.photostudio.core.media.db.SyncRuleEntity
import com.photostudio.core.media.db.TransferRecordEntity
import com.photostudio.core.model.ConflictResolutionPolicy
import com.photostudio.core.model.RelayItemDto
import com.photostudio.gallery.R
import com.photostudio.gallery.ui.designsystem.PhotoStudioCard
import com.photostudio.gallery.ui.designsystem.PhotoStudioEmptyState
import com.photostudio.gallery.ui.designsystem.PhotoStudioErrorBanner
import com.photostudio.gallery.ui.designsystem.PhotoStudioMetricTile
import com.photostudio.gallery.ui.designsystem.PhotoStudioPrimaryButton
import com.photostudio.gallery.ui.designsystem.PhotoStudioSectionHeader
import com.photostudio.gallery.ui.designsystem.PhotoStudioStatusBadge
import com.photostudio.gallery.ui.designsystem.PhotoStudioUsageBar
import com.photostudio.gallery.ui.theme.PhotoStudioDesign
import com.photostudio.gallery.ui.theme.PhotoStudioMonoStyle
import com.photostudio.gallery.ui.theme.PhotoStudioTheme

enum class TransferFilterTab(val label: String) {
    ALL("All"),
    ACTIVE("Active"),
    PAUSED("Paused"),
    COMPLETED("Completed"),
    FAILED("Failed"),
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun SyncScreen(
    uiState: SyncUiState,
    onSetWifiOnly: (Boolean) -> Unit,
    onSetAutoBackup: (Boolean) -> Unit,
    onSetConflictPolicy: (ConflictResolutionPolicy) -> Unit,
    onSyncNow: () -> Unit,
    onEnqueueBackgroundWork: () -> Unit,
    onCreateRule: (folderPath: String, direction: String, wifiOnly: Boolean) -> Unit,
    onToggleRule: (SyncRuleEntity, Boolean) -> Unit,
    onCancelTransfer: (String) -> Unit,
    onPreviewTransfer: (String) -> Unit,
    onClearPreview: () -> Unit,
    onRefreshHistory: () -> Unit,
    onClearTombstone: (String) -> Unit,
    onNavigateToPairing: () -> Unit,
    modifier: Modifier = Modifier,
    onSetChargingOnly: (Boolean) -> Unit = {},
    onPauseTransfer: (String) -> Unit = {},
    onResumeTransfer: (TransferRecordEntity) -> Unit = {},
    onStageRelay: (mediaId: Long, targetDeviceId: String?) -> Unit = { _, _ -> },
    onDownloadRelay: (RelayItemDto) -> Unit = {},
) {
    val tokens = PhotoStudioDesign.tokens
    var newRuleFolder by remember { mutableStateOf("DCIM/Camera") }
    var newRuleDirection by remember { mutableStateOf("upload_only") }
    var relayMediaIdInput by remember { mutableStateOf("") }
    var relayTargetDeviceInput by remember { mutableStateOf("") }
    var selectedTransferTab by remember { mutableStateOf(TransferFilterTab.ALL) }

    val activeCount = remember(uiState.localTransfers) {
        uiState.localTransfers.count { it.state == "RUNNING" || it.state == "PENDING" }
    }
    val completedCount = remember(uiState.localTransfers) {
        uiState.localTransfers.count { it.state == "COMPLETED" || it.state == "DEDUPLICATED" }
    }
    val failedOrPausedCount = remember(uiState.localTransfers) {
        uiState.localTransfers.count { it.state == "FAILED" || it.state == "PAUSED" || it.state == "CANCELLED" }
    }

    val filteredTransfers = remember(uiState.localTransfers, selectedTransferTab) {
        when (selectedTransferTab) {
            TransferFilterTab.ALL -> uiState.localTransfers
            TransferFilterTab.ACTIVE -> uiState.localTransfers.filter { it.state == "RUNNING" || it.state == "PENDING" }
            TransferFilterTab.PAUSED -> uiState.localTransfers.filter { it.state == "PAUSED" }
            TransferFilterTab.COMPLETED -> uiState.localTransfers.filter { it.state == "COMPLETED" || it.state == "DEDUPLICATED" }
            TransferFilterTab.FAILED -> uiState.localTransfers.filter { it.state == "FAILED" || it.state == "CANCELLED" }
        }
    }

    LazyColumn(
        modifier = modifier
            .fillMaxSize()
            .navigationBarsPadding(),
        contentPadding = PaddingValues(tokens.screenPadding),
        verticalArrangement = Arrangement.spacedBy(tokens.sectionGap),
    ) {
        item {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Text(
                    text = stringResource(R.string.nav_sync),
                    style = MaterialTheme.typography.headlineSmall,
                    fontWeight = FontWeight.SemiBold,
                    modifier = Modifier.semantics { heading() },
                )
                PhotoStudioStatusBadge(
                    label = if (uiState.isSseConnected) "SSE Live" else "Poll Standby",
                    color = if (uiState.isSseConnected) tokens.status.success else MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
        }

        if (!uiState.isPaired) {
            item {
                PhotoStudioCard(modifier = Modifier.fillMaxWidth()) {
                    PhotoStudioEmptyState(
                        icon = Icons.Outlined.CloudSync,
                        title = "PC Pairing Required",
                        body = stringResource(R.string.sync_requires_pairing),
                        actionLabel = stringResource(R.string.pc_go_to_pairing),
                        onAction = onNavigateToPairing,
                    )
                }
            }
        }

        uiState.errorMessage?.let { err ->
            item { PhotoStudioErrorBanner(message = err) }
        }

        // Real Summary Metrics
        item {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(tokens.spacingSm),
            ) {
                PhotoStudioMetricTile(
                    label = "Active",
                    value = activeCount.toString(),
                    sublabel = "${uiState.rules.count { it.enabled }} active rules",
                    icon = Icons.Outlined.SwapVert,
                    accentColor = tokens.status.info,
                    modifier = Modifier.weight(1f),
                )
                PhotoStudioMetricTile(
                    label = "Completed",
                    value = completedCount.toString(),
                    sublabel = "Synced items",
                    icon = Icons.Outlined.CheckCircle,
                    accentColor = tokens.status.success,
                    modifier = Modifier.weight(1f),
                )
                PhotoStudioMetricTile(
                    label = "Attention",
                    value = failedOrPausedCount.toString(),
                    sublabel = "Paused / Failed",
                    icon = Icons.Outlined.WarningAmber,
                    accentColor = if (failedOrPausedCount > 0) tokens.status.warning else MaterialTheme.colorScheme.onSurfaceVariant,
                    modifier = Modifier.weight(1f),
                )
            }
        }

        // Sync Controls Card
        item {
            PhotoStudioCard(modifier = Modifier.fillMaxWidth()) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    PhotoStudioSectionHeader(
                        title = "Backup & Live Events",
                        subtitle = uiState.lastLiveEvent?.let { "#${it.id} ${it.eventType}" } ?: "Resumable SHA-256 sync",
                        modifier = Modifier.weight(1f),
                    )
                }

                SyncSwitchRow(
                    title = "Wi-Fi Only Backup",
                    subtitle = "Blocks cellular uploads; requires unmetered LAN",
                    checked = uiState.wifiOnlySync,
                    onCheckedChange = onSetWifiOnly,
                )
                SyncSwitchRow(
                    title = "Auto Background Backup",
                    subtitle = "Periodic WorkManager & catalog-change sync",
                    checked = uiState.autoBackupEnabled,
                    onCheckedChange = onSetAutoBackup,
                )
                SyncSwitchRow(
                    title = stringResource(R.string.sync_charging_only),
                    subtitle = stringResource(R.string.sync_charging_only_desc),
                    checked = uiState.chargingOnlyBackup,
                    onCheckedChange = onSetChargingOnly,
                )

                Text("Conflict Policy", style = MaterialTheme.typography.labelLarge)
                FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    ConflictResolutionPolicy.entries.forEach { policy ->
                        FilterChip(
                            selected = uiState.conflictPolicy == policy,
                            onClick = { onSetConflictPolicy(policy) },
                            label = { Text(policy.name.replace('_', ' '), style = MaterialTheme.typography.labelSmall) },
                        )
                    }
                }

                if (uiState.isSyncingNow) {
                    LinearProgressIndicator(modifier = Modifier.fillMaxWidth())
                }

                FlowRow(
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                    verticalArrangement = Arrangement.spacedBy(6.dp),
                ) {
                    PhotoStudioPrimaryButton(
                        text = "Diff Sync Now",
                        icon = Icons.Outlined.CloudSync,
                        enabled = uiState.isPaired && !uiState.isSyncingNow,
                        onClick = onSyncNow,
                    )
                    OutlinedButton(
                        onClick = onEnqueueBackgroundWork,
                        enabled = uiState.isPaired,
                    ) {
                        Icon(Icons.Outlined.PlayArrow, contentDescription = null)
                        Spacer(Modifier.width(4.dp))
                        Text("WorkManager")
                    }
                    OutlinedButton(
                        onClick = onRefreshHistory,
                        enabled = uiState.isPaired,
                    ) {
                        Text("Refresh")
                    }
                }
            }
        }

        // Sync Rule Builder
        item {
            PhotoStudioCard(modifier = Modifier.fillMaxWidth()) {
                PhotoStudioSectionHeader(title = "Folder, Album & People Rules")
                OutlinedTextField(
                    value = newRuleFolder,
                    onValueChange = { newRuleFolder = it },
                    label = { Text("Folder / Album / Person Path") },
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth(),
                )
                if (uiState.availableBuckets.isNotEmpty() || uiState.remoteFolders.isNotEmpty() || uiState.remoteAlbums.isNotEmpty() || uiState.people.isNotEmpty()) {
                    Text("Quick Select Source", style = MaterialTheme.typography.labelMedium)
                    FlowRow(
                        horizontalArrangement = Arrangement.spacedBy(6.dp),
                        verticalArrangement = Arrangement.spacedBy(4.dp),
                    ) {
                        uiState.availableBuckets.take(6).forEach { bucket ->
                            val candidate = bucket.relativePath?.trimEnd('/') ?: "DCIM/${bucket.name}"
                            AssistChip(
                                onClick = { newRuleFolder = candidate },
                                label = { Text("Phone: ${bucket.name}") },
                            )
                        }
                        uiState.remoteFolders.take(4).forEach { folder ->
                            AssistChip(
                                onClick = { newRuleFolder = folder.path },
                                label = { Text("PC: ${folder.name}") },
                            )
                        }
                        uiState.remoteAlbums.take(4).forEach { album ->
                            AssistChip(
                                onClick = { newRuleFolder = "album:${album.name}" },
                                label = { Text("Album: ${album.name}") },
                            )
                        }
                        uiState.people.take(4).forEach { person ->
                            AssistChip(
                                onClick = { newRuleFolder = "person:${person.name}" },
                                label = { Text("Person: ${person.name}") },
                            )
                        }
                    }
                }
                FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    listOf("upload_only", "two_way", "download_only").forEach { dir ->
                        FilterChip(
                            selected = newRuleDirection == dir,
                            onClick = { newRuleDirection = dir },
                            label = { Text(dir) },
                        )
                    }
                }
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    PhotoStudioPrimaryButton(
                        text = "Save Rule",
                        onClick = { onCreateRule(newRuleFolder, newRuleDirection, uiState.wifiOnlySync) },
                    )
                    OutlinedButton(
                        onClick = { onPreviewTransfer(newRuleFolder) },
                        enabled = uiState.isPaired,
                    ) {
                        Text("Preview Transfer")
                    }
                }
            }
        }

        if (uiState.rules.isNotEmpty()) {
            items(uiState.rules, key = { it.id }) { rule ->
                PhotoStudioCard(
                    contentPadding = PaddingValues(12.dp),
                    modifier = Modifier.fillMaxWidth(),
                ) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Column(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(2.dp)) {
                            Text(rule.folderPath, fontWeight = FontWeight.Medium)
                            Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                                PhotoStudioStatusBadge(
                                    label = rule.direction,
                                    color = if (rule.direction == "upload_only") tokens.status.upload else tokens.status.download,
                                )
                                if (rule.wifiOnly) {
                                    PhotoStudioStatusBadge(
                                        label = "Wi-Fi",
                                        color = tokens.status.info,
                                        showDot = false,
                                    )
                                }
                            }
                        }
                        Switch(checked = rule.enabled, onCheckedChange = { onToggleRule(rule, it) })
                    }
                }
            }
        }

        if (uiState.localTransfers.isNotEmpty()) {
            item {
                PhotoStudioSectionHeader(
                    title = "Resumable Transfers (${filteredTransfers.size}/${uiState.localTransfers.size})",
                )
                Spacer(Modifier.height(6.dp))
                FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    TransferFilterTab.entries.forEach { tab ->
                        FilterChip(
                            selected = selectedTransferTab == tab,
                            onClick = { selectedTransferTab = tab },
                            label = { Text(tab.label) },
                        )
                    }
                }
            }
            items(filteredTransfers, key = { it.transferId }) { tr ->
                val live = uiState.liveProgressMap[tr.transferId]
                val transferred = live?.bytesTransferred ?: tr.transferredBytes
                val total = live?.totalBytes ?: tr.totalBytes
                val fraction = if (total > 0L) (transferred.toFloat() / total.toFloat()).coerceIn(0f, 1f) else 0f
                val pct = (fraction * 100f).toInt()
                val dirColor = if (tr.direction == "UPLOAD") tokens.status.upload else tokens.status.download
                val stateColor = when (tr.state) {
                    "RUNNING", "PENDING" -> tokens.status.info
                    "COMPLETED", "DEDUPLICATED" -> tokens.status.success
                    "PAUSED" -> tokens.status.warning
                    else -> tokens.status.error
                }

                PhotoStudioCard(
                    contentPadding = PaddingValues(12.dp),
                    modifier = Modifier.fillMaxWidth(),
                ) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Column(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                            Row(
                                verticalAlignment = Alignment.CenterVertically,
                                horizontalArrangement = Arrangement.spacedBy(6.dp),
                            ) {
                                Icon(
                                    imageVector = if (tr.direction == "UPLOAD") Icons.Outlined.ArrowUpward else Icons.Outlined.ArrowDownward,
                                    contentDescription = tr.direction,
                                    tint = dirColor,
                                )
                                Text(tr.displayName, fontWeight = FontWeight.Medium, modifier = Modifier.weight(1f))
                                PhotoStudioStatusBadge(label = tr.state, color = stateColor)
                            }

                            val speedSuffix = if (live != null && live.bytesPerSec > 0L) {
                                val speedLabel = if (live.bytesPerSec >= 1024L * 1024L) {
                                    val whole = live.bytesPerSec / (1024L * 1024L)
                                    val tenths = ((live.bytesPerSec % (1024L * 1024L)) * 10L) / (1024L * 1024L)
                                    "$whole.$tenths MB/s"
                                } else {
                                    "${live.bytesPerSec / 1024L} KB/s"
                                }
                                " • $speedLabel • ETA ${live.etaSeconds}s"
                            } else {
                                ""
                            }

                            Text(
                                text = "$pct% • ${transferred / 1024} / ${total / 1024} KB$speedSuffix",
                                style = PhotoStudioMonoStyle,
                                color = MaterialTheme.colorScheme.onSurfaceVariant,
                            )
                            tr.errorMessage?.let {
                                Text(it, style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.error)
                            }
                        }
                        Row {
                            if (tr.state == "RUNNING") {
                                IconButton(onClick = { onPauseTransfer(tr.transferId) }) {
                                    Icon(Icons.Outlined.Pause, contentDescription = "Pause transfer")
                                }
                            }
                            if ((tr.state == "PAUSED" || tr.state == "FAILED" || tr.state == "CANCELLED") && tr.direction == "UPLOAD") {
                                IconButton(onClick = { onResumeTransfer(tr) }) {
                                    Icon(Icons.Outlined.PlayArrow, contentDescription = "Resume transfer")
                                }
                            }
                            if (tr.state == "RUNNING" || tr.state == "PAUSED") {
                                IconButton(onClick = { onCancelTransfer(tr.transferId) }) {
                                    Icon(Icons.Outlined.Cancel, contentDescription = "Cancel transfer")
                                }
                            }
                        }
                    }
                    if (tr.state == "RUNNING" || tr.state == "PAUSED") {
                        PhotoStudioUsageBar(
                            label = if (tr.direction == "UPLOAD") "Uploading" else "Downloading",
                            fraction = fraction,
                            valueText = "$pct%",
                            barColor = dirColor,
                        )
                    }
                }
            }
        }

        if (uiState.tombstones.isNotEmpty()) {
            item {
                PhotoStudioSectionHeader(title = "Deletion Tombstones (Safe Sync)")
            }
            items(uiState.tombstones, key = { it.itemKey }) { tomb ->
                PhotoStudioCard(
                    contentPadding = PaddingValues(12.dp),
                    modifier = Modifier.fillMaxWidth(),
                ) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Column(modifier = Modifier.weight(1f)) {
                            Text(tomb.itemKey, fontWeight = FontWeight.Medium)
                            Text(tomb.reason, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                        }
                        IconButton(onClick = { onClearTombstone(tomb.itemKey) }) {
                            Icon(Icons.Outlined.DeleteOutline, contentDescription = "Clear tombstone")
                        }
                    }
                }
            }
        }

        item {
            PhotoStudioCard(modifier = Modifier.fillMaxWidth()) {
                PhotoStudioSectionHeader(
                    title = "Phone-to-Phone LAN Relay",
                    subtitle = "${uiState.pendingRelays.size} pending transfers",
                )
                OutlinedTextField(
                    value = relayTargetDeviceInput,
                    onValueChange = { relayTargetDeviceInput = it },
                    label = { Text("Target Device ID (optional)") },
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth(),
                )
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    OutlinedTextField(
                        value = relayMediaIdInput,
                        onValueChange = { relayMediaIdInput = it.filter(Char::isDigit) },
                        label = { Text("Remote Media ID") },
                        singleLine = true,
                        modifier = Modifier.weight(1f),
                    )
                    Button(
                        onClick = {
                            relayMediaIdInput.toLongOrNull()?.let { id ->
                                onStageRelay(id, relayTargetDeviceInput.trim().ifBlank { null })
                                relayMediaIdInput = ""
                            }
                        },
                        enabled = uiState.isPaired && relayMediaIdInput.isNotBlank(),
                    ) {
                        Text("Stage Relay")
                    }
                }
                uiState.pendingRelays.forEach { relay ->
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Text(
                            text = "#${relay.mediaId ?: "?"} • ${relay.path} (${relay.status})",
                            style = PhotoStudioMonoStyle,
                            modifier = Modifier.weight(1f),
                        )
                        if (relay.mediaId != null) {
                            IconButton(onClick = { onDownloadRelay(relay) }) {
                                Icon(Icons.Outlined.Download, contentDescription = "Download relay item")
                            }
                        }
                    }
                }
            }
        }

        item { Spacer(Modifier.height(16.dp)) }
    }

    uiState.transferPreview?.let { preview ->
        AlertDialog(
            onDismissRequest = onClearPreview,
            title = { Text("Transfer Preview") },
            text = {
                Text("Files: ${preview.fileCount}\nEstimated Size: ${preview.totalBytes / (1024 * 1024)} MB")
            },
            confirmButton = {
                TextButton(onClick = onClearPreview) { Text("Close") }
            },
        )
    }
}

@Composable
private fun SyncSwitchRow(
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

@Preview(showBackground = true)
@Composable
private fun SyncScreenPreview() {
    PhotoStudioTheme {
        SyncScreen(
            uiState = SyncUiState(
                isPaired = true,
                isSseConnected = true,
                rules = listOf(
                    SyncRuleEntity("r1", "DCIM/Camera", null, "upload_only", wifiOnly = true, enabled = true, updatedEpochMs = 0L),
                ),
                localTransfers = listOf(
                    TransferRecordEntity("t1", "UPLOAD", "IMG_20261201.jpg", null, null, null, null, 2_048_000L, 1_536_000L, "RUNNING", null, 0L),
                ),
            ),
            onSetWifiOnly = {},
            onSetAutoBackup = {},
            onSetConflictPolicy = {},
            onSyncNow = {},
            onEnqueueBackgroundWork = {},
            onCreateRule = { _, _, _ -> },
            onToggleRule = { _, _ -> },
            onCancelTransfer = {},
            onPreviewTransfer = {},
            onClearPreview = {},
            onRefreshHistory = {},
            onClearTombstone = {},
            onNavigateToPairing = {},
        )
    }
}
