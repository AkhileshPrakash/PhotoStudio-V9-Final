package com.photostudio.gallery.ui.editor

import android.content.ContentUris
import android.content.ContentValues
import android.content.Context
import android.media.MediaScannerConnection
import android.net.Uri
import android.os.Build
import android.os.Environment
import android.provider.MediaStore
import androidx.annotation.OptIn
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Close
import androidx.compose.material.icons.outlined.MovieCreation
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.RangeSlider
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.unit.dp
import androidx.media3.common.Effect
import androidx.media3.common.MediaItem as Media3Item
import androidx.media3.common.util.UnstableApi
import androidx.media3.effect.Presentation
import androidx.media3.effect.ScaleAndRotateTransformation
import androidx.media3.transformer.Composition
import androidx.media3.transformer.EditedMediaItem
import androidx.media3.transformer.Effects
import androidx.media3.transformer.ExportException
import androidx.media3.transformer.ExportResult
import androidx.media3.transformer.ProgressHolder
import androidx.media3.transformer.Transformer
import androidx.compose.ui.graphics.Color
import androidx.compose.material3.TopAppBarDefaults
import com.photostudio.core.model.MediaItem
import com.photostudio.core.model.MediaSourceType
import com.photostudio.core.model.MediaType
import com.photostudio.gallery.ui.designsystem.GlassBackdropCanvas
import com.photostudio.gallery.ui.designsystem.PhotoStudioCard
import com.photostudio.gallery.ui.designsystem.PhotoStudioPrimaryButton
import com.photostudio.gallery.ui.designsystem.PhotoStudioSectionHeader
import com.photostudio.gallery.ui.designsystem.PhotoStudioStatusBadge
import com.photostudio.gallery.ui.designsystem.PhotoStudioUsageBar
import com.photostudio.gallery.ui.designsystem.SelectionPill
import com.photostudio.gallery.ui.designsystem.glassContainerColor
import com.photostudio.gallery.ui.designsystem.resolvedGlassContentColor
import com.photostudio.gallery.ui.theme.PhotoStudioDesign
import com.photostudio.gallery.ui.theme.PhotoStudioMonoStyle
import com.photostudio.gallery.ui.theme.PhotoStudioTheme
import java.io.File
import java.io.FileInputStream
import kotlinx.coroutines.delay

@OptIn(UnstableApi::class)
@kotlin.OptIn(ExperimentalMaterial3Api::class, ExperimentalLayoutApi::class)
@Composable
fun VideoEditorScreen(
    item: MediaItem,
    onExportComplete: (String) -> Unit,
    onDismiss: () -> Unit,
    isPairedToPc: Boolean = false,
    onUploadExportedCopy: (MediaItem) -> Unit = {},
) {
    val tokens = PhotoStudioDesign.tokens
    val context = LocalContext.current
    val totalMs = item.durationMs.coerceAtLeast(1_000L)
    var trimRange by remember { mutableStateOf(0f..totalMs.toFloat()) }
    var muteAudio by remember { mutableStateOf(false) }
    var targetHeight by remember { mutableIntStateOf(0) }
    var rotationDegrees by remember { mutableIntStateOf(0) }
    var uploadToPcAfterExport by remember { mutableStateOf(false) }
    var isExporting by remember { mutableStateOf(false) }
    var exportProgress by remember { mutableIntStateOf(0) }
    var activeTransformer by remember { mutableStateOf<Transformer?>(null) }
    var statusText by remember { mutableStateOf<String?>(null) }

    val startSec = trimRange.start.toLong() / 1000
    val endSec = trimRange.endInclusive.toLong() / 1000
    val clipSec = (endSec - startSec).coerceAtLeast(0L)

    LaunchedEffect(isExporting, activeTransformer) {
        val transformer = activeTransformer ?: return@LaunchedEffect
        val holder = ProgressHolder()
        while (isExporting) {
            val state = transformer.getProgress(holder)
            if (state == Transformer.PROGRESS_STATE_AVAILABLE) {
                exportProgress = holder.progress.coerceIn(0, 100)
            }
            delay(250L)
        }
    }

    DisposableEffect(Unit) {
        onDispose {
            activeTransformer?.cancel()
            activeTransformer = null
        }
    }

    GlassBackdropCanvas(modifier = Modifier.fillMaxSize()) {
        Scaffold(
            containerColor = Color.Transparent,
            topBar = {
                val topBarContainer = glassContainerColor(isNav = true)
                val topBarContent = resolvedGlassContentColor(topBarContainer)
                TopAppBar(
                    colors = TopAppBarDefaults.topAppBarColors(
                        containerColor = topBarContainer,
                        titleContentColor = topBarContent,
                        navigationIconContentColor = topBarContent,
                        actionIconContentColor = topBarContent,
                    ),
                    title = {
                        Text(
                            text = "Video Export: ${item.displayName}",
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis,
                        )
                    },
                    navigationIcon = {
                        IconButton(
                            onClick = {
                                activeTransformer?.cancel()
                                onDismiss()
                            },
                        ) {
                            Icon(Icons.Outlined.Close, contentDescription = "Close")
                        }
                    },
                )
            },
        ) { padding ->
        Column(
            modifier = Modifier
                .fillMaxSize()
                .padding(padding)
                .verticalScroll(rememberScrollState())
                .padding(tokens.screenPadding)
                .navigationBarsPadding(),
            verticalArrangement = Arrangement.spacedBy(tokens.sectionGap),
        ) {
            PhotoStudioCard(modifier = Modifier.fillMaxWidth()) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    PhotoStudioSectionHeader(
                        title = "Trim Timeline",
                        subtitle = "Non-destructive Media3 copy",
                        modifier = Modifier.weight(1f),
                    )
                    PhotoStudioStatusBadge(
                        label = "${clipSec}s / ${totalMs / 1000}s",
                        color = MaterialTheme.colorScheme.primary,
                    )
                }
                Text(
                    text = "Start: ${startSec}s  —  End: ${endSec}s",
                    style = PhotoStudioMonoStyle,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
                RangeSlider(
                    value = trimRange,
                    onValueChange = { trimRange = it },
                    valueRange = 0f..totalMs.toFloat(),
                )
            }

            PhotoStudioCard(modifier = Modifier.fillMaxWidth()) {
                PhotoStudioSectionHeader(title = "Audio & Transform")
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Column(modifier = Modifier.weight(1f)) {
                        Text("Mute Audio Track", style = MaterialTheme.typography.bodyLarge, fontWeight = FontWeight.Medium)
                        Text("Remove audio stream in exported copy", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                    }
                    Switch(checked = muteAudio, onCheckedChange = { muteAudio = it })
                }

                Text("Rotate Video", style = MaterialTheme.typography.labelLarge)
                FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    listOf(0, 90, 180, 270).forEach { deg ->
                        SelectionPill(
                            label = "${deg}°",
                            selected = rotationDegrees == deg,
                            onClick = { rotationDegrees = deg },
                        )
                    }
                }

                Text("Output Resolution", style = MaterialTheme.typography.labelLarge)
                FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    listOf(0 to "Original", 720 to "720p", 1080 to "1080p").forEach { (h, label) ->
                        SelectionPill(
                            label = label,
                            selected = targetHeight == h,
                            onClick = { targetHeight = h },
                        )
                    }
                }
            }

            if (isPairedToPc) {
                PhotoStudioCard(modifier = Modifier.fillMaxWidth()) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Column(modifier = Modifier.weight(1f)) {
                            Text("Upload Exported Copy to PC", style = MaterialTheme.typography.bodyLarge, fontWeight = FontWeight.Medium)
                            Text("Send exported MP4 to PhotoStudio desktop after saving locally", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                        }
                        Switch(checked = uploadToPcAfterExport, onCheckedChange = { uploadToPcAfterExport = it })
                    }
                }
            }

            if (isExporting) {
                PhotoStudioCard(modifier = Modifier.fillMaxWidth()) {
                    PhotoStudioUsageBar(
                        label = "Exporting MP4…",
                        fraction = (exportProgress / 100f).coerceIn(0f, 1f),
                        valueText = "$exportProgress%",
                    )
                    OutlinedButton(
                        onClick = {
                            activeTransformer?.cancel()
                            activeTransformer = null
                            isExporting = false
                            statusText = "Export cancelled."
                        },
                        modifier = Modifier.fillMaxWidth(),
                    ) {
                        Text("Cancel Export")
                    }
                }
            }

            statusText?.let {
                Text(it, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.primary)
            }

            Spacer(Modifier.height(4.dp))

            PhotoStudioPrimaryButton(
                text = "Export Trimmed Copy",
                icon = Icons.Outlined.MovieCreation,
                enabled = !isExporting,
                onClick = {
                    isExporting = true
                    exportProgress = 0
                    statusText = "Exporting via Media3 Transformer..."
                    activeTransformer = exportTrimmedVideo(
                        context = context,
                        item = item,
                        startMs = trimRange.start.toLong(),
                        endMs = trimRange.endInclusive.toLong(),
                        muteAudio = muteAudio,
                        targetHeight = targetHeight,
                        rotationDegrees = rotationDegrees,
                        onSuccess = { msg, exportedItem ->
                            isExporting = false
                            exportProgress = 100
                            activeTransformer = null
                            statusText = msg
                            if (uploadToPcAfterExport && exportedItem != null && isPairedToPc) {
                                onUploadExportedCopy(exportedItem)
                            }
                            onExportComplete(msg)
                        },
                        onError = { err ->
                            isExporting = false
                            activeTransformer = null
                            statusText = "Export failed: $err"
                        },
                    )
                },
                modifier = Modifier.fillMaxWidth(),
            )
        }
    }
    }
}

@OptIn(UnstableApi::class)
private fun exportTrimmedVideo(
    context: Context,
    item: MediaItem,
    startMs: Long,
    endMs: Long,
    muteAudio: Boolean,
    targetHeight: Int,
    rotationDegrees: Int,
    onSuccess: (String, MediaItem?) -> Unit,
    onError: (String) -> Unit,
): Transformer {
    val exportDir = File(context.cacheDir, "exports").apply { mkdirs() }
    val outName = "CLIP_${System.currentTimeMillis()}_${item.displayName.substringBeforeLast('.')}.mp4"
    val tempOut = File(exportDir, outName)

    val mediaItem = Media3Item.Builder()
        .setUri(item.contentUri)
        .setClippingConfiguration(
            Media3Item.ClippingConfiguration.Builder()
                .setStartPositionMs(startMs.coerceAtLeast(0L))
                .setEndPositionMs(endMs.coerceAtLeast(startMs + 200L))
                .build(),
        )
        .build()

    val videoEffects = buildList<Effect> {
        if (rotationDegrees != 0) {
            add(
                ScaleAndRotateTransformation.Builder()
                    .setRotationDegrees(rotationDegrees.toFloat())
                    .build(),
            )
        }
        if (targetHeight > 0) {
            add(Presentation.createForHeight(targetHeight))
        }
    }

    val editedMediaItem = EditedMediaItem.Builder(mediaItem)
        .setRemoveAudio(muteAudio)
        .setEffects(Effects(emptyList(), videoEffects))
        .build()

    val transformer = Transformer.Builder(context)
        .addListener(
            object : Transformer.Listener {
                override fun onCompleted(composition: Composition, exportResult: ExportResult) {
                    val publishedUri = publishVideoToMediaStore(context, tempOut, outName)
                    val exportedMediaItem = publishedUri?.let { uri ->
                        val rowId = runCatching { ContentUris.parseId(uri) }.getOrNull()?.toString()
                            ?: System.currentTimeMillis().toString()
                        MediaItem(
                            id = rowId,
                            contentUri = uri.toString(),
                            displayName = outName,
                            mimeType = "video/mp4",
                            mediaType = MediaType.VIDEO,
                            sourceType = MediaSourceType.LOCAL,
                            dateTakenMs = System.currentTimeMillis(),
                            dateModifiedMs = System.currentTimeMillis(),
                            sizeBytes = tempOut.length(),
                            width = item.width,
                            height = if (targetHeight > 0) targetHeight else item.height,
                            durationMs = (endMs - startMs).coerceAtLeast(0L),
                            bucketId = null,
                            bucketName = "Edited",
                            relativePath = "${Environment.DIRECTORY_MOVIES}/PhotoStudio/Edited",
                            isFavorite = false,
                            isTrashed = false,
                            sha256 = null,
                            remoteId = null,
                        )
                    }
                    onSuccess("Exported $outName (${tempOut.length() / 1024} KB)", exportedMediaItem)
                }

                override fun onError(
                    composition: Composition,
                    exportResult: ExportResult,
                    exportException: ExportException,
                ) {
                    onError(exportException.message ?: "Unknown Transformer error")
                }
            },
        )
        .build()

    transformer.start(editedMediaItem, tempOut.absolutePath)
    return transformer
}

private fun publishVideoToMediaStore(context: Context, source: File, displayName: String): Uri? {
    if (!source.exists()) return null
    return if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
        val values = ContentValues().apply {
            put(MediaStore.Video.Media.DISPLAY_NAME, displayName)
            put(MediaStore.Video.Media.MIME_TYPE, "video/mp4")
            put(MediaStore.Video.Media.RELATIVE_PATH, "${Environment.DIRECTORY_MOVIES}/PhotoStudio/Edited")
            put(MediaStore.Video.Media.IS_PENDING, 1)
        }
        val uri = context.contentResolver.insert(MediaStore.Video.Media.EXTERNAL_CONTENT_URI, values)
        if (uri != null) {
            context.contentResolver.openOutputStream(uri)?.use { out ->
                FileInputStream(source).use { it.copyTo(out) }
            }
            values.clear()
            values.put(MediaStore.Video.Media.IS_PENDING, 0)
            context.contentResolver.update(uri, values, null, null)
        }
        uri
    } else {
        val dir = File(
            Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_MOVIES),
            "PhotoStudio/Edited",
        ).apply { mkdirs() }
        val target = File(dir, displayName)
        source.copyTo(target, overwrite = true)
        MediaScannerConnection.scanFile(
            context,
            arrayOf(target.absolutePath),
            arrayOf("video/mp4"),
            null,
        )
        Uri.fromFile(target)
    }
}

@Preview(showBackground = true)
@Composable
private fun VideoEditorPreview() {
    PhotoStudioTheme {
        VideoEditorScreen(
            item = MediaItem(
                id = "2",
                contentUri = "",
                displayName = "VID_2026.mp4",
                mimeType = "video/mp4",
                mediaType = MediaType.VIDEO,
                sourceType = MediaSourceType.LOCAL,
                dateTakenMs = 0L,
                dateModifiedMs = 0L,
                sizeBytes = 10_000_000L,
                width = 1920,
                height = 1080,
                durationMs = 24_000L,
                bucketId = null,
                bucketName = "Camera",
                relativePath = null,
                isFavorite = false,
                isTrashed = false,
                sha256 = null,
                remoteId = null,
            ),
            onExportComplete = {},
            onDismiss = {},
        )
    }
}
