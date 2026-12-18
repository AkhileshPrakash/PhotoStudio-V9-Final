package com.photostudio.gallery.ui.pc

import android.graphics.BitmapFactory
import android.util.Base64
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Cancel
import androidx.compose.material.icons.outlined.Close
import androidx.compose.material.icons.outlined.Download
import androidx.compose.material.icons.outlined.MovieCreation
import androidx.compose.material.icons.outlined.Refresh
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Slider
import androidx.compose.material3.Text
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.photostudio.gallery.ui.designsystem.PhotoStudioCard
import com.photostudio.gallery.ui.designsystem.PhotoStudioPrimaryButton
import com.photostudio.gallery.ui.designsystem.PhotoStudioStatusBadge
import com.photostudio.gallery.ui.theme.PhotoStudioMonoStyle
import java.util.Locale
import kotlin.math.roundToInt

private val V2P_MODES = listOf(
    "time_interval" to "Time Interval",
    "frame_interval" to "Every Nth Frame",
    "fixed_count" to "Fixed Count",
    "range" to "Time Range",
    "scene_change" to "Scene Change",
    "best_picture" to "Best Picture",
    "people" to "People",
)

private val V2P_FORMATS = listOf("jpg", "png", "webp")

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun PcVideoToPictureSheet(
    uiState: DesktopConnectionUiState,
    onDismiss: () -> Unit,
    onPreviewFrame: (Double) -> Unit,
    onStartExtract: (
        mode: String,
        intervalSec: Double?,
        everyNthFrame: Int?,
        fixedCount: Int?,
        startSec: Double?,
        endSec: Double?,
        sceneThreshold: Double?,
        targetPerson: String?,
        outputFormat: String,
        quality: Int,
    ) -> Unit,
    onRefreshTasks: () -> Unit,
    onCancelTask: (String) -> Unit,
    onDownloadFrame: (taskId: String, filename: String) -> Unit,
) {
    val sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true)
    val inspect = uiState.v2pInspect
    val maxDuration = (inspect?.durationSec ?: 10.0).coerceAtLeast(1.0).toFloat()

    var scrubSeconds by rememberSaveable(uiState.v2pTargetItem?.id) { mutableFloatStateOf(0f) }
    var selectedMode by rememberSaveable { mutableStateOf("time_interval") }
    var selectedFormat by rememberSaveable { mutableStateOf("jpg") }
    var quality by rememberSaveable { mutableIntStateOf(92) }
    var intervalSecText by rememberSaveable { mutableStateOf("2.0") }
    var frameStepText by rememberSaveable { mutableStateOf("30") }
    var fixedCountText by rememberSaveable { mutableStateOf("8") }
    var targetPersonText by rememberSaveable { mutableStateOf("") }

    val previewBitmap = remember(uiState.v2pPreview?.previewB64) {
        val b64 = uiState.v2pPreview?.previewB64.orEmpty()
        if (b64.isBlank()) {
            null
        } else {
            runCatching {
                val bytes = Base64.decode(b64, Base64.DEFAULT)
                BitmapFactory.decodeByteArray(bytes, 0, bytes.size)?.asImageBitmap()
            }.getOrNull()
        }
    }

    ModalBottomSheet(
        onDismissRequest = onDismiss,
        sheetState = sheetState,
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .verticalScroll(rememberScrollState())
                .padding(horizontal = 16.dp)
                .navigationBarsPadding()
                .padding(bottom = 24.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Icon(Icons.Outlined.MovieCreation, contentDescription = null, tint = MaterialTheme.colorScheme.primary)
                    Column {
                        Text("Video to Picture (PC)", style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.Bold)
                        Text(
                            text = uiState.v2pTargetItem?.path?.substringAfterLast('/') ?: "V2P Extraction Tasks",
                            style = PhotoStudioMonoStyle,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                        )
                    }
                }
                IconButton(onClick = onDismiss) {
                    Icon(Icons.Outlined.Close, contentDescription = "Close")
                }
            }

            if (uiState.isV2pBusy) {
                LinearProgressIndicator(modifier = Modifier.fillMaxWidth())
            }

            if (inspect != null) {
                PhotoStudioCard(modifier = Modifier.fillMaxWidth()) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Text(
                            text = "${inspect.width}x${inspect.height} • ${String.format(Locale.US, "%.1f", inspect.fps)} fps • ${String.format(Locale.US, "%.1f", inspect.durationSec)}s",
                            style = MaterialTheme.typography.bodyMedium,
                            fontWeight = FontWeight.SemiBold,
                        )
                        PhotoStudioStatusBadge(
                            label = buildString {
                                append(inspect.codecName.uppercase(Locale.US).ifBlank { "VIDEO" })
                                if (inspect.isVfr) append(" VFR")
                                if (inspect.rotation != 0) append(" ${inspect.rotation}°")
                            },
                            color = MaterialTheme.colorScheme.primary,
                        )
                    }

                    Spacer(Modifier.height(8.dp))
                    Box(
                        modifier = Modifier
                            .fillMaxWidth()
                            .aspectRatio(16f / 9f)
                            .clip(RoundedCornerShape(12.dp))
                            .background(MaterialTheme.colorScheme.surfaceVariant),
                        contentAlignment = Alignment.Center,
                    ) {
                        if (previewBitmap != null) {
                            Image(
                                bitmap = previewBitmap,
                                contentDescription = "Frame preview",
                                contentScale = ContentScale.Fit,
                                modifier = Modifier.fillMaxWidth(),
                            )
                        } else {
                            Text(
                                text = "Scrub and tap Preview Frame",
                                style = MaterialTheme.typography.bodySmall,
                                color = MaterialTheme.colorScheme.onSurfaceVariant,
                            )
                        }
                    }

                    Slider(
                        value = scrubSeconds.coerceIn(0f, maxDuration),
                        onValueChange = { scrubSeconds = it },
                        valueRange = 0f..maxDuration,
                    )
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Text(
                            text = "t = ${String.format(Locale.US, "%.2f", scrubSeconds)}s" +
                                (uiState.v2pPreview?.let { " (frame #${it.frameNumber})" } ?: ""),
                            style = PhotoStudioMonoStyle,
                        )
                        OutlinedButton(onClick = { onPreviewFrame(scrubSeconds.toDouble()) }) {
                            Text("Preview Frame")
                        }
                    }
                }

                PhotoStudioCard(modifier = Modifier.fillMaxWidth()) {
                    Text("Extraction Mode", style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold)
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .horizontalScroll(rememberScrollState()),
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                    ) {
                        V2P_MODES.forEach { (key, label) ->
                            FilterChip(
                                selected = selectedMode == key,
                                onClick = { selectedMode = key },
                                label = { Text(label) },
                            )
                        }
                    }

                    when (selectedMode) {
                        "time_interval" -> OutlinedTextField(
                            value = intervalSecText,
                            onValueChange = { intervalSecText = it },
                            label = { Text("Interval (seconds)") },
                            singleLine = true,
                            modifier = Modifier.fillMaxWidth(),
                        )
                        "frame_interval" -> OutlinedTextField(
                            value = frameStepText,
                            onValueChange = { frameStepText = it },
                            label = { Text("Every Nth frame") },
                            singleLine = true,
                            modifier = Modifier.fillMaxWidth(),
                        )
                        "fixed_count" -> OutlinedTextField(
                            value = fixedCountText,
                            onValueChange = { fixedCountText = it },
                            label = { Text("Number of frames") },
                            singleLine = true,
                            modifier = Modifier.fillMaxWidth(),
                        )
                        "people" -> OutlinedTextField(
                            value = targetPersonText,
                            onValueChange = { targetPersonText = it },
                            label = { Text("Target person name (optional)") },
                            singleLine = true,
                            modifier = Modifier.fillMaxWidth(),
                        )
                    }

                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Text("Format:", style = MaterialTheme.typography.bodyMedium)
                        V2P_FORMATS.forEach { fmt ->
                            FilterChip(
                                selected = selectedFormat == fmt,
                                onClick = { selectedFormat = fmt },
                                label = { Text(fmt.uppercase(Locale.US)) },
                            )
                        }
                    }

                    Text("Quality: $quality%", style = MaterialTheme.typography.bodySmall)
                    Slider(
                        value = quality.toFloat(),
                        onValueChange = { quality = it.roundToInt().coerceIn(50, 100) },
                        valueRange = 50f..100f,
                    )

                    PhotoStudioPrimaryButton(
                        text = "Queue Extraction on PC",
                        enabled = !uiState.isV2pBusy,
                        onClick = {
                            onStartExtract(
                                selectedMode,
                                intervalSecText.toDoubleOrNull(),
                                frameStepText.toIntOrNull(),
                                fixedCountText.toIntOrNull(),
                                if (selectedMode == "range") 0.0 else null,
                                if (selectedMode == "range") inspect.durationSec else null,
                                if (selectedMode == "scene_change") 0.35 else null,
                                targetPersonText.takeIf { it.isNotBlank() },
                                selectedFormat,
                                quality,
                            )
                        },
                        modifier = Modifier.fillMaxWidth(),
                    )
                }
            }

            PhotoStudioCard(modifier = Modifier.fillMaxWidth()) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Text("V2P Tasks (${uiState.v2pTasks.size})", style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold)
                    IconButton(onClick = onRefreshTasks) {
                        Icon(Icons.Outlined.Refresh, contentDescription = "Refresh V2P tasks")
                    }
                }
                if (uiState.v2pTasks.isEmpty()) {
                    Text(
                        text = "No Video-to-Picture tasks queued yet.",
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                } else {
                    uiState.v2pTasks.take(10).forEach { task ->
                        Column(
                            modifier = Modifier
                                .fillMaxWidth()
                                .padding(vertical = 4.dp),
                            verticalArrangement = Arrangement.spacedBy(4.dp),
                        ) {
                            Row(
                                modifier = Modifier.fillMaxWidth(),
                                horizontalArrangement = Arrangement.SpaceBetween,
                                verticalAlignment = Alignment.CenterVertically,
                            ) {
                                Column(modifier = Modifier.weight(1f)) {
                                    Text("${task.mode} • ${task.status}", style = MaterialTheme.typography.bodyMedium, fontWeight = FontWeight.SemiBold)
                                    Text("${task.videoPath.substringAfterLast('/')} (${task.completedWork}/${task.totalWork})", style = PhotoStudioMonoStyle)
                                }
                                if (task.status.equals("Running", ignoreCase = true) || task.status.equals("Queued", ignoreCase = true)) {
                                    IconButton(onClick = { onCancelTask(task.taskId) }) {
                                        Icon(Icons.Outlined.Cancel, contentDescription = "Cancel")
                                    }
                                }
                            }
                            if (task.results.isNotEmpty()) {
                                Row(
                                    modifier = Modifier
                                        .fillMaxWidth()
                                        .horizontalScroll(rememberScrollState()),
                                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                                ) {
                                    task.results.take(8).forEach { frame ->
                                        OutlinedButton(onClick = { onDownloadFrame(task.taskId, frame.filename) }) {
                                            Icon(Icons.Outlined.Download, contentDescription = null)
                                            Spacer(Modifier.width(4.dp))
                                            Text(frame.filename)
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}
