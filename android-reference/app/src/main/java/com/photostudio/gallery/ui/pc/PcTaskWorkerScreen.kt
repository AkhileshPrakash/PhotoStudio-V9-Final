package com.photostudio.gallery.ui.pc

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
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.AcUnit
import androidx.compose.material.icons.outlined.DeleteOutline
import androidx.compose.material.icons.outlined.PlayArrow
import androidx.compose.material.icons.outlined.PowerSettingsNew
import androidx.compose.material.icons.outlined.Refresh
import androidx.compose.material.icons.outlined.RestoreFromTrash
import androidx.compose.material3.Button
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.unit.dp
import com.photostudio.core.model.DiagnosticsResponse
import com.photostudio.core.model.MediaHealthResponse
import com.photostudio.core.model.RemoteTaskDto
import com.photostudio.core.model.WorkerStatusDto
import com.photostudio.gallery.R
import com.photostudio.gallery.ui.designsystem.GlassCard
import com.photostudio.gallery.ui.designsystem.PhotoStudioCard
import com.photostudio.gallery.ui.designsystem.PhotoStudioKeyValueRow
import com.photostudio.gallery.ui.designsystem.PhotoStudioPrimaryButton
import com.photostudio.gallery.ui.designsystem.PhotoStudioSectionHeader
import com.photostudio.gallery.ui.designsystem.PhotoStudioStatusBadge
import com.photostudio.gallery.ui.designsystem.PhotoStudioUsageBar
import com.photostudio.gallery.ui.designsystem.SelectionPill
import com.photostudio.gallery.ui.theme.PhotoStudioDesign
import com.photostudio.gallery.ui.theme.PhotoStudioMonoStyle
import com.photostudio.gallery.ui.theme.PhotoStudioTheme
import java.text.DateFormat
import java.util.Date

private enum class TaskStatusFilter(val label: String) {
    ALL("All"),
    ACTIVE("Active"),
    QUEUED("Queued"),
    COMPLETED("Completed"),
    FAILED("Failed"),
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun PcOperationsSection(
    uiState: DesktopConnectionUiState,
    onRefreshOps: () -> Unit,
    onCreateTask: (stage: String, scanScope: String, workerId: String?) -> Unit,
    onTaskAction: (taskId: String, action: String) -> Unit,
    onSendWol: (workerId: String) -> Unit,
    onRestoreRemoteTrash: (List<Long>) -> Unit,
    onMoveRemoteToFolder: (mediaIds: List<Long>, targetFolder: String) -> Unit,
    onMutateAlbumItems: (albumId: Long, action: String, mediaIds: List<Long>) -> Unit,
    modifier: Modifier = Modifier,
    onSetOnlineTaskManagerEnabled: (Boolean) -> Unit = {},
    onProbeOnlineTaskManager: (String?) -> Unit = {},
) {
    val tokens = PhotoStudioDesign.tokens
    var selectedWorkerId by remember { mutableStateOf<String?>(null) }
    var selectedScanScope by remember { mutableStateOf("unscanned") }
    var taskStatusFilter by remember { mutableStateOf(TaskStatusFilter.ALL) }
    var onlineTmUrlInput by remember(uiState.onlineTaskManagerUrl) {
        mutableStateOf(uiState.onlineTaskManagerUrl)
    }
    var moveMediaIdsInput by remember { mutableStateOf("") }
    var moveTargetFolderInput by remember { mutableStateOf("Pictures/Curated") }
    var albumMutationIdInput by remember { mutableStateOf("") }
    var albumMutationMediaInput by remember { mutableStateOf("") }

    val filteredTasks = remember(uiState.tasks, taskStatusFilter) {
        when (taskStatusFilter) {
            TaskStatusFilter.ALL -> uiState.tasks
            TaskStatusFilter.ACTIVE -> uiState.tasks.filter {
                it.state.equals("running", ignoreCase = true) || it.state.equals("paused", ignoreCase = true)
            }
            TaskStatusFilter.QUEUED -> uiState.tasks.filter {
                it.state.equals("queued", ignoreCase = true) || it.state.equals("pending", ignoreCase = true)
            }
            TaskStatusFilter.COMPLETED -> uiState.tasks.filter {
                it.state.equals("completed", ignoreCase = true) || it.state.equals("done", ignoreCase = true)
            }
            TaskStatusFilter.FAILED -> uiState.tasks.filter {
                it.state.equals("failed", ignoreCase = true) || it.state.equals("cancelled", ignoreCase = true)
            }
        }
    }

    Column(
        modifier = modifier.fillMaxWidth(),
        verticalArrangement = Arrangement.spacedBy(tokens.sectionGap),
    ) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Text(
                text = "Operations, AI Workers & Tasks",
                style = MaterialTheme.typography.titleLarge,
                fontWeight = FontWeight.SemiBold,
                modifier = Modifier.weight(1f),
            )
            OutlinedButton(onClick = onRefreshOps) {
                Icon(Icons.Outlined.Refresh, contentDescription = null, modifier = Modifier.size(18.dp))
                Spacer(Modifier.width(6.dp))
                Text("Refresh Ops")
            }
        }

        // Diagnostics & Media Health
        uiState.diagnostics?.let { diag ->
            PhotoStudioCard(modifier = Modifier.fillMaxWidth()) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Text("Controller Diagnostics", style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold)
                    PhotoStudioStatusBadge(
                        label = diag.controllerStatus.uppercase(),
                        color = if (diag.controllerStatus.equals("healthy", ignoreCase = true)) {
                            tokens.status.success
                        } else {
                            tokens.status.warning
                        },
                    )
                }
                PhotoStudioKeyValueRow("Schema Version", "v${diag.schemaVersion}", monospaceValue = true)
                PhotoStudioKeyValueRow("Watchdog", if (diag.watchdogActive) "Active" else "Inactive")
                PhotoStudioKeyValueRow("Workers Online", diag.activeWorkers.toString(), monospaceValue = true)
                PhotoStudioKeyValueRow("Pending Tasks", diag.pendingTasks.toString(), monospaceValue = true)
                PhotoStudioKeyValueRow("Uptime", "${diag.uptimeSeconds}s", monospaceValue = true)
            }
        }

        uiState.mediaHealth?.let { mh ->
            PhotoStudioCard(modifier = Modifier.fillMaxWidth()) {
                PhotoStudioSectionHeader(title = "PC Media Health")
                val healthyFraction = if (mh.totalFiles > 0) mh.healthyFiles.toFloat() / mh.totalFiles.toFloat() else 0f
                PhotoStudioUsageBar(
                    label = "Verified Files",
                    fraction = healthyFraction,
                    valueText = "${mh.healthyFiles}/${mh.totalFiles}",
                    barColor = tokens.status.success,
                )
                PhotoStudioKeyValueRow("Corrupt Files", mh.corruptFiles.toString(), monospaceValue = true)
                PhotoStudioKeyValueRow("Duplicate Groups", mh.duplicateGroups.toString(), monospaceValue = true)
            }
        }

        uiState.reportSummary?.let { rep ->
            PhotoStudioCard(modifier = Modifier.fillMaxWidth()) {
                PhotoStudioSectionHeader(title = "Controller Summary")
                PhotoStudioKeyValueRow(
                    label = "Indexed Totals",
                    value = "${rep.totalMedia} Media • ${rep.totalPeople} People • ${rep.totalAlbums} Albums",
                )
                if (rep.summaryText.isNotBlank()) {
                    Text(
                        text = rep.summaryText,
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
            }
        }

        // Online Task Manager (Port 8770 / WAN / Tailscale)
        PhotoStudioCard(modifier = Modifier.fillMaxWidth()) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Column(modifier = Modifier.weight(1f)) {
                    Text(stringResource(R.string.online_tm_title), style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold)
                    Text(
                        "WAN telemetry only (HTTPS; default port 8772). Private Vault & bulk media downloads remain strictly blocked.",
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
                Switch(
                    checked = uiState.onlineTaskManagerEnabled,
                    onCheckedChange = onSetOnlineTaskManagerEnabled,
                )
            }
            if (uiState.onlineTaskManagerEnabled) {
                OutlinedTextField(
                    value = onlineTmUrlInput,
                    onValueChange = { onlineTmUrlInput = it },
                    label = { Text("Online Task Manager URL (e.g. https://host:8772 or :8770)") },
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth(),
                )
                PhotoStudioPrimaryButton(
                    text = if (uiState.isProbingOnlineTaskManager) "Probing Online Task Manager…" else "Probe Online Task Manager",
                    enabled = !uiState.isProbingOnlineTaskManager,
                    onClick = { onProbeOnlineTaskManager(onlineTmUrlInput) },
                )
                uiState.onlineTaskManagerStatus?.let { status ->
                    Text(status, style = PhotoStudioMonoStyle, color = MaterialTheme.colorScheme.primary)
                }
            }
        }

        // Connected Workers + CPU / RAM Usage Bars + Cooling + WoL
        PhotoStudioCard(modifier = Modifier.fillMaxWidth()) {
            PhotoStudioSectionHeader(
                title = "AI Workers (${uiState.workers.size})",
                subtitle = "Tap a worker to target next task",
            )
            if (uiState.workers.isEmpty()) {
                Text(
                    text = "No active AI workers connected.",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            } else {
                uiState.workers.forEach { w ->
                    WorkerCard(
                        worker = w,
                        isSelectedForTask = selectedWorkerId == w.workerId,
                        onSelectToggle = {
                            selectedWorkerId = if (selectedWorkerId == w.workerId) null else w.workerId
                        },
                        onSendWol = { onSendWol(w.workerId) },
                    )
                }
            }
        }

        // Launch AI Task
        PhotoStudioCard(modifier = Modifier.fillMaxWidth()) {
            PhotoStudioSectionHeader(
                title = "Launch AI Task",
                subtitle = "Assigned Worker: ${selectedWorkerId ?: "Auto"}",
            )
            FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                listOf("unscanned", "pending_only", "all_library", "failed_only").forEach { scope ->
                    SelectionPill(
                        label = scope.replace('_', ' '),
                        selected = selectedScanScope == scope,
                        onClick = { selectedScanScope = scope },
                    )
                }
            }
            PhotoStudioPrimaryButton(
                text = "Start Face Scan Task",
                icon = Icons.Outlined.PlayArrow,
                onClick = { onCreateTask("face_scan", selectedScanScope, selectedWorkerId) },
            )
        }

        // Tasks List
        if (uiState.tasks.isNotEmpty()) {
            PhotoStudioCard(modifier = Modifier.fillMaxWidth()) {
                PhotoStudioSectionHeader(title = "AI Tasks (${filteredTasks.size}/${uiState.tasks.size})")
                FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    TaskStatusFilter.entries.forEach { tab ->
                        SelectionPill(
                            label = tab.label,
                            selected = taskStatusFilter == tab,
                            onClick = { taskStatusFilter = tab },
                        )
                    }
                }
                filteredTasks.forEach { task ->
                    TaskCard(
                        task = task,
                        onAction = { action -> onTaskAction(task.taskId, action) },
                    )
                }
            }
        }

        // PC Album Items & Safe Folder Move
        PhotoStudioCard(modifier = Modifier.fillMaxWidth()) {
            PhotoStudioSectionHeader(title = "PC Album Mutation & Folder Move")
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                OutlinedTextField(
                    value = albumMutationIdInput,
                    onValueChange = { albumMutationIdInput = it.filter(Char::isDigit) },
                    label = { Text("Album ID") },
                    singleLine = true,
                    modifier = Modifier.weight(1f),
                )
                OutlinedTextField(
                    value = albumMutationMediaInput,
                    onValueChange = { albumMutationMediaInput = it },
                    label = { Text("Media IDs (e.g. 12,15)") },
                    singleLine = true,
                    modifier = Modifier.weight(2f),
                )
            }
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Button(
                    onClick = {
                        val aId = albumMutationIdInput.toLongOrNull() ?: return@Button
                        val mIds = albumMutationMediaInput.split(',').mapNotNull { it.trim().toLongOrNull() }
                        if (mIds.isNotEmpty()) onMutateAlbumItems(aId, "add", mIds)
                    },
                ) { Text("Add to Album") }
                OutlinedButton(
                    onClick = {
                        val aId = albumMutationIdInput.toLongOrNull() ?: return@OutlinedButton
                        val mIds = albumMutationMediaInput.split(',').mapNotNull { it.trim().toLongOrNull() }
                        if (mIds.isNotEmpty()) onMutateAlbumItems(aId, "remove", mIds)
                    },
                ) { Text("Remove") }
            }

            Spacer(Modifier.height(4.dp))
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                OutlinedTextField(
                    value = moveMediaIdsInput,
                    onValueChange = { moveMediaIdsInput = it },
                    label = { Text("Move Media IDs") },
                    singleLine = true,
                    modifier = Modifier.weight(1f),
                )
                OutlinedTextField(
                    value = moveTargetFolderInput,
                    onValueChange = { moveTargetFolderInput = it },
                    label = { Text("Target PC Folder") },
                    singleLine = true,
                    modifier = Modifier.weight(1f),
                )
            }
            OutlinedButton(
                onClick = {
                    val mIds = moveMediaIdsInput.split(',').mapNotNull { it.trim().toLongOrNull() }
                    if (mIds.isNotEmpty()) onMoveRemoteToFolder(mIds, moveTargetFolderInput)
                },
            ) {
                Text("Move Authorized PC Media")
            }
        }

        // PC Trash Management
        PhotoStudioCard(modifier = Modifier.fillMaxWidth()) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Text("PC Trash (${uiState.remoteTrashItems.size})", style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold)
                if (uiState.remoteTrashItems.isNotEmpty()) {
                    OutlinedButton(onClick = { onRestoreRemoteTrash(uiState.remoteTrashItems.map { it.id }) }) {
                        Icon(Icons.Outlined.RestoreFromTrash, contentDescription = null)
                        Spacer(Modifier.width(4.dp))
                        Text("Restore All")
                    }
                }
            }
            if (uiState.remoteTrashItems.isEmpty()) {
                Text(
                    text = "PC Trash is empty.",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            } else {
                uiState.remoteTrashItems.take(10).forEach { item ->
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Text(
                            text = "#${item.id} ${item.path}",
                            style = PhotoStudioMonoStyle,
                            modifier = Modifier.weight(1f),
                        )
                        IconButton(onClick = { onRestoreRemoteTrash(listOf(item.id)) }) {
                            Icon(Icons.Outlined.DeleteOutline, contentDescription = "Restore")
                        }
                    }
                }
            }
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun WorkerCard(
    worker: WorkerStatusDto,
    isSelectedForTask: Boolean,
    onSelectToggle: () -> Unit,
    onSendWol: () -> Unit,
) {
    val tokens = PhotoStudioDesign.tokens
    GlassCard(
        onClick = onSelectToggle,
        selected = isSelectedForTask,
        isSecondary = true,
        contentPadding = PaddingValues(12.dp),
        modifier = Modifier.fillMaxWidth(),
    ) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Column(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                Text(
                    text = "${worker.hostname} (${worker.workerId})",
                    style = MaterialTheme.typography.titleSmall,
                    fontWeight = FontWeight.SemiBold,
                )
                FlowRow(
                    horizontalArrangement = Arrangement.spacedBy(6.dp),
                    verticalArrangement = Arrangement.spacedBy(4.dp),
                ) {
                    PhotoStudioStatusBadge(
                        label = if (worker.isOnline) "Online" else "Offline",
                        color = if (worker.isOnline) tokens.status.success else MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                    if (worker.version.isNotBlank()) {
                        PhotoStudioStatusBadge(
                            label = "v${worker.version}",
                            color = MaterialTheme.colorScheme.primary,
                            showDot = false,
                        )
                    }
                    if (worker.coolingBreak) {
                        PhotoStudioStatusBadge(
                            label = "Cooling Break",
                            color = tokens.status.cooling,
                            icon = Icons.Outlined.AcUnit,
                        )
                    }
                }
                worker.assignedPerson?.takeIf { it.isNotBlank() }?.let { person ->
                    Text(
                        text = "Assigned Person: $person",
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
            }
            if (!worker.isOnline) {
                IconButton(onClick = onSendWol) {
                    Icon(Icons.Outlined.PowerSettingsNew, contentDescription = "Wake on LAN")
                }
            }
        }
        PhotoStudioUsageBar(
            label = "CPU Load",
            fraction = (worker.cpuLoadPercent / 100f).coerceIn(0f, 1f),
            valueText = "${worker.cpuLoadPercent.toInt()}%",
            barColor = if (worker.cpuLoadPercent > 85f) tokens.status.warning else MaterialTheme.colorScheme.primary,
        )
        PhotoStudioUsageBar(
            label = "RAM Used",
            fraction = (worker.ramUsedPercent / 100f).coerceIn(0f, 1f),
            valueText = "${worker.ramUsedPercent.toInt()}%",
            barColor = tokens.status.info,
        )
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun TaskCard(
    task: RemoteTaskDto,
    onAction: (String) -> Unit,
) {
    val tokens = PhotoStudioDesign.tokens
    val updatedLabel = remember(task.updatedEpochMs) {
        if (task.updatedEpochMs > 0L) {
            DateFormat.getTimeInstance(DateFormat.SHORT).format(Date(task.updatedEpochMs))
        } else {
            null
        }
    }
    val statusColor = when (task.state.lowercase()) {
        "running" -> tokens.status.info
        "completed", "done" -> tokens.status.success
        "paused", "queued", "pending" -> tokens.status.warning
        "failed", "cancelled" -> tokens.status.error
        else -> MaterialTheme.colorScheme.onSurfaceVariant
    }
    val progress = if (task.totalFiles > 0) task.processedFiles.toFloat() / task.totalFiles.toFloat() else 0f

    GlassCard(
        isSecondary = true,
        selected = task.state.equals("running", ignoreCase = true),
        contentPadding = PaddingValues(12.dp),
        modifier = Modifier.fillMaxWidth(),
    ) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Text(
                text = "${task.stage} (${task.taskId})",
                style = MaterialTheme.typography.titleSmall,
                fontWeight = FontWeight.Medium,
                modifier = Modifier.weight(1f),
            )
            PhotoStudioStatusBadge(
                label = task.state.uppercase(),
                color = statusColor,
            )
        }
        PhotoStudioUsageBar(
            label = "Worker: ${task.assignedWorkerId ?: "auto"}${task.scanScope?.let { " • $it" } ?: ""}",
            fraction = progress,
            valueText = "${task.processedFiles}/${task.totalFiles}",
            barColor = statusColor,
        )
        Text(
            text = "Failed: ${task.failedFiles}${updatedLabel?.let { " • Updated $it" } ?: ""}",
            style = MaterialTheme.typography.labelSmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
        FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            listOf("pause", "resume", "cancel", "retry").forEach { act ->
                OutlinedButton(onClick = { onAction(act) }) { Text(act) }
            }
        }
    }
}

@Preview(showBackground = true)
@Composable
private fun PcOperationsPreview() {
    PhotoStudioTheme {
        PcOperationsSection(
            uiState = DesktopConnectionUiState(
                diagnostics = DiagnosticsResponse("healthy", 15, 3600L, true, 1, 1),
                mediaHealth = MediaHealthResponse(1200, 1198, 2, 0, 4),
                workers = listOf(
                    WorkerStatusDto("wrk_1", "ubuntu-desktop", "Ubuntu 24.04", "7.0", true, true, 42f, 55f, "Akhil", false),
                ),
                tasks = listOf(
                    RemoteTaskDto("tsk_42", "face_scan", "wrk_1", 200, 110, 0, "running", "unscanned"),
                ),
            ),
            onRefreshOps = {},
            onCreateTask = { _, _, _ -> },
            onTaskAction = { _, _ -> },
            onSendWol = {},
            onRestoreRemoteTrash = {},
            onMoveRemoteToFolder = { _, _ -> },
            onMutateAlbumItems = { _, _, _ -> },
        )
    }
}
