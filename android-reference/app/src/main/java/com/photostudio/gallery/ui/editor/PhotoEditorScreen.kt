package com.photostudio.gallery.ui.editor

import android.content.ContentValues
import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.media.MediaScannerConnection
import android.os.Build
import android.os.Environment
import android.provider.MediaStore
import android.widget.FrameLayout
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.outlined.Redo
import androidx.compose.material.icons.automirrored.outlined.RotateRight
import androidx.compose.material.icons.automirrored.outlined.Undo
import androidx.compose.material.icons.outlined.BlurOn
import androidx.compose.material.icons.outlined.Brush
import androidx.compose.material.icons.outlined.Close
import androidx.compose.material.icons.outlined.Compare
import androidx.compose.material.icons.outlined.Crop
import androidx.compose.material.icons.outlined.FilterVintage
import androidx.compose.material.icons.outlined.Flip
import androidx.compose.material.icons.outlined.Save
import androidx.compose.material.icons.outlined.TextFields
import androidx.compose.material.icons.outlined.Tune
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Slider
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.graphics.toArgb
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.core.graphics.scale
import androidx.core.net.toUri
import com.canhub.cropper.CropImageView
import androidx.compose.foundation.layout.PaddingValues
import com.photostudio.core.model.MediaItem
import com.photostudio.core.model.MediaSourceType
import com.photostudio.core.model.MediaType
import com.photostudio.gallery.ui.designsystem.GlassPanel
import com.photostudio.gallery.ui.designsystem.PhotoStudioStatusBadge
import com.photostudio.gallery.ui.designsystem.glassContainerColor
import com.photostudio.gallery.ui.theme.PhotoStudioMonoStyle
import com.photostudio.gallery.ui.theme.PhotoStudioTheme
import ja.burhanrashid52.photoeditor.PhotoEditor
import ja.burhanrashid52.photoeditor.PhotoEditorView
import ja.burhanrashid52.photoeditor.PhotoFilter
import ja.burhanrashid52.photoeditor.TextStyleBuilder
import ja.burhanrashid52.photoeditor.shape.ShapeBuilder
import java.io.ByteArrayOutputStream
import java.io.File
import java.io.FileOutputStream
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

enum class EditorTabMode {
    CROP_ROTATE,
    DRAW_TEXT_FILTER,
    ADJUST_RESIZE,
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun PhotoEditorScreen(
    item: MediaItem,
    isPairedToPc: Boolean,
    onUploadEditedCopyToPc: (originalMediaId: Long?, filename: String, bytes: ByteArray) -> Unit,
    onSavedLocalCopy: (String) -> Unit,
    onDismiss: () -> Unit,
) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()

    var mode by remember { mutableStateOf(EditorTabMode.CROP_ROTATE) }
    var originalBitmap by remember { mutableStateOf<Bitmap?>(null) }
    var workingBitmap by remember { mutableStateOf<Bitmap?>(null) }
    var showOriginalCompare by remember { mutableStateOf(false) }
    var isSaving by remember { mutableStateOf(false) }
    var cropViewRef by remember { mutableStateOf<CropImageView?>(null) }
    var photoEditorRef by remember { mutableStateOf<PhotoEditor?>(null) }
    var photoEditorViewRef by remember { mutableStateOf<PhotoEditorView?>(null) }
    var brushActive by remember { mutableStateOf(false) }
    var showTextPrompt by remember { mutableStateOf(false) }
    var showSaveDialog by remember { mutableStateOf(false) }
    var textInput by remember { mutableStateOf("") }
    var selectedFilter by remember { mutableStateOf(PhotoFilter.NONE) }
    var maxExportEdge by remember { mutableIntStateOf(0) }
    var brightness by remember { mutableFloatStateOf(0f) }
    var contrast by remember { mutableFloatStateOf(1f) }
    var saturation by remember { mutableFloatStateOf(1f) }
    // Track Crop & Rotate transform history so users can undo/redo rotations and flips.
    var transformHistory by remember { mutableStateOf(listOf(Pair(0, false))) }
    var transformIndex by remember { mutableIntStateOf(0) }
    val primaryColor = MaterialTheme.colorScheme.primary.toArgb()

    fun applyTransformState(target: Pair<Int, Boolean>) {
        val view = cropViewRef ?: return
        val current = transformHistory[transformIndex]
        val deltaAngle = (target.first - current.first + 360) % 360
        if (deltaAngle != 0) {
            view.rotateImage(deltaAngle)
        }
        if (target.second != current.second) {
            view.flipImageHorizontally()
        }
    }

    fun recordTransform(next: Pair<Int, Boolean>) {
        val truncated = transformHistory.take(transformIndex + 1)
        transformHistory = truncated + next
        transformIndex = transformHistory.lastIndex
    }

    LaunchedEffect(item.contentUri) {
        if (item.contentUri.isBlank()) return@LaunchedEffect
        val loaded = withContext(Dispatchers.IO) {
            runCatching {
                context.contentResolver.openInputStream(item.contentUri.toUri())?.use {
                    BitmapFactory.decodeStream(it)
                }
            }.getOrNull()
        }
        originalBitmap = loaded
        workingBitmap = loaded
    }

    val canvasBg = MaterialTheme.colorScheme.background
    val chromeFg = MaterialTheme.colorScheme.onSurface
    Scaffold(
        containerColor = canvasBg,
        topBar = {
            TopAppBar(
                colors = TopAppBarDefaults.topAppBarColors(
                    containerColor = glassContainerColor(isNav = true),
                    titleContentColor = chromeFg,
                    navigationIconContentColor = chromeFg,
                    actionIconContentColor = chromeFg,
                ),
                title = {
                    Text(
                        text = item.displayName,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                        style = MaterialTheme.typography.titleMedium,
                    )
                },
                navigationIcon = {
                    IconButton(onClick = onDismiss) {
                        Icon(Icons.Outlined.Close, contentDescription = "Close editor")
                    }
                },
                actions = {
                    if (originalBitmap != null && mode != EditorTabMode.CROP_ROTATE) {
                        IconButton(onClick = { showOriginalCompare = !showOriginalCompare }) {
                            Icon(
                                imageVector = Icons.Outlined.Compare,
                                contentDescription = "Compare before and after",
                                tint = if (showOriginalCompare) MaterialTheme.colorScheme.primary else chromeFg,
                            )
                        }
                    }
                    if (mode == EditorTabMode.CROP_ROTATE) {
                        IconButton(
                            onClick = {
                                val nextIndex = transformIndex - 1
                                if (nextIndex >= 0) {
                                    applyTransformState(transformHistory[nextIndex])
                                    transformIndex = nextIndex
                                }
                            },
                            enabled = transformIndex > 0,
                        ) {
                            Icon(Icons.AutoMirrored.Outlined.Undo, contentDescription = "Undo")
                        }
                        IconButton(
                            onClick = {
                                val nextIndex = transformIndex + 1
                                if (nextIndex < transformHistory.size) {
                                    applyTransformState(transformHistory[nextIndex])
                                    transformIndex = nextIndex
                                }
                            },
                            enabled = transformIndex < transformHistory.lastIndex,
                        ) {
                            Icon(Icons.AutoMirrored.Outlined.Redo, contentDescription = "Redo")
                        }
                    } else if (mode == EditorTabMode.DRAW_TEXT_FILTER) {
                        IconButton(onClick = { photoEditorRef?.undo() }) {
                            Icon(Icons.AutoMirrored.Outlined.Undo, contentDescription = "Undo")
                        }
                        IconButton(onClick = { photoEditorRef?.redo() }) {
                            Icon(Icons.AutoMirrored.Outlined.Redo, contentDescription = "Redo")
                        }
                    }
                    IconButton(onClick = { showSaveDialog = true }, enabled = !isSaving) {
                        Icon(Icons.Outlined.Save, contentDescription = "Save")
                    }
                },
            )
        },
        bottomBar = {
            GlassPanel(
                isNav = true,
                cornerRadius = 24.dp,
                contentPadding = PaddingValues(horizontal = 12.dp, vertical = 10.dp),
                modifier = Modifier
                    .fillMaxWidth()
                    .navigationBarsPadding()
                    .padding(horizontal = 10.dp, vertical = 6.dp),
            ) {
                Column(
                    modifier = Modifier.fillMaxWidth(),
                    verticalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .horizontalScroll(rememberScrollState()),
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                    ) {
                        FilterChip(
                            selected = mode == EditorTabMode.CROP_ROTATE,
                            onClick = {
                                showOriginalCompare = false
                                mode = EditorTabMode.CROP_ROTATE
                            },
                            label = { Text("Crop & Rotate") },
                            leadingIcon = { Icon(Icons.Outlined.Crop, contentDescription = null) },
                        )
                        FilterChip(
                            selected = mode == EditorTabMode.DRAW_TEXT_FILTER,
                            onClick = {
                                showOriginalCompare = false
                                if (mode == EditorTabMode.CROP_ROTATE) {
                                    cropViewRef?.getCroppedImage()?.let { workingBitmap = it }
                                    transformHistory = listOf(Pair(0, false))
                                    transformIndex = 0
                                }
                                mode = EditorTabMode.DRAW_TEXT_FILTER
                            },
                            label = { Text("Markup & Filters") },
                            leadingIcon = { Icon(Icons.Outlined.Brush, contentDescription = null) },
                        )
                        FilterChip(
                            selected = mode == EditorTabMode.ADJUST_RESIZE,
                            onClick = {
                                showOriginalCompare = false
                                if (mode == EditorTabMode.CROP_ROTATE) {
                                    cropViewRef?.getCroppedImage()?.let { workingBitmap = it }
                                    transformHistory = listOf(Pair(0, false))
                                    transformIndex = 0
                                }
                                mode = EditorTabMode.ADJUST_RESIZE
                            },
                            label = { Text("Adjust & Resize") },
                            leadingIcon = { Icon(Icons.Outlined.Tune, contentDescription = null) },
                        )
                    }

                    when (mode) {
                        EditorTabMode.CROP_ROTATE -> {
                            Row(
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .horizontalScroll(rememberScrollState()),
                                horizontalArrangement = Arrangement.spacedBy(8.dp),
                            ) {
                                OutlinedButton(
                                    onClick = {
                                        cropViewRef?.rotateImage(90)
                                        val cur = transformHistory[transformIndex]
                                        recordTransform(Pair((cur.first + 90) % 360, cur.second))
                                    },
                                ) {
                                    Icon(Icons.AutoMirrored.Outlined.RotateRight, contentDescription = null)
                                    Text("Rotate 90°")
                                }
                                OutlinedButton(
                                    onClick = {
                                        cropViewRef?.flipImageHorizontally()
                                        val cur = transformHistory[transformIndex]
                                        recordTransform(Pair(cur.first, !cur.second))
                                    },
                                ) {
                                    Icon(Icons.Outlined.Flip, contentDescription = null)
                                    Text("Flip H")
                                }
                                FilterChip(
                                    selected = false,
                                    onClick = { cropViewRef?.setFixedAspectRatio(false) },
                                    label = { Text("Free") },
                                )
                                FilterChip(
                                    selected = false,
                                    onClick = { cropViewRef?.setAspectRatio(1, 1) },
                                    label = { Text("1:1") },
                                )
                                FilterChip(
                                    selected = false,
                                    onClick = { cropViewRef?.setAspectRatio(4, 3) },
                                    label = { Text("4:3") },
                                )
                                FilterChip(
                                    selected = false,
                                    onClick = { cropViewRef?.setAspectRatio(16, 9) },
                                    label = { Text("16:9") },
                                )
                            }
                        }

                        EditorTabMode.DRAW_TEXT_FILTER -> {
                            Row(
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .horizontalScroll(rememberScrollState()),
                                horizontalArrangement = Arrangement.spacedBy(8.dp),
                            ) {
                                FilterChip(
                                    selected = brushActive,
                                    onClick = {
                                        brushActive = !brushActive
                                        photoEditorRef?.setBrushDrawingMode(brushActive)
                                        photoEditorRef?.setShape(
                                            ShapeBuilder()
                                                .withShapeColor(primaryColor)
                                                .withShapeSize(18f),
                                        )
                                    },
                                    label = { Text("Brush") },
                                    leadingIcon = { Icon(Icons.Outlined.Brush, contentDescription = null) },
                                )
                                OutlinedButton(onClick = { showTextPrompt = true }) {
                                    Icon(Icons.Outlined.TextFields, contentDescription = null)
                                    Text("Text")
                                }
                                OutlinedButton(
                                    onClick = {
                                        workingBitmap?.let { bmp ->
                                            scope.launch {
                                                val pixelated = withContext(Dispatchers.Default) {
                                                    pixelateCenterBand(bmp)
                                                }
                                                workingBitmap = pixelated
                                                photoEditorViewRef?.source?.setImageBitmap(pixelated)
                                            }
                                        }
                                    },
                                ) {
                                    Icon(Icons.Outlined.BlurOn, contentDescription = null)
                                    Text("Blur Strip")
                                }
                                listOf(
                                    PhotoFilter.NONE to "Original",
                                    PhotoFilter.GRAY_SCALE to "Mono",
                                    PhotoFilter.SEPIA to "Sepia",
                                    PhotoFilter.CONTRAST to "Contrast",
                                    PhotoFilter.VIGNETTE to "Vignette",
                                ).forEach { (filter, label) ->
                                    FilterChip(
                                        selected = selectedFilter == filter,
                                        onClick = {
                                            selectedFilter = filter
                                            photoEditorRef?.setFilterEffect(filter)
                                        },
                                        label = { Text(label) },
                                        leadingIcon = { Icon(Icons.Outlined.FilterVintage, contentDescription = null) },
                                    )
                                }
                            }
                        }

                        EditorTabMode.ADJUST_RESIZE -> {
                            Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
                                Row(
                                    modifier = Modifier
                                        .fillMaxWidth()
                                        .horizontalScroll(rememberScrollState()),
                                    horizontalArrangement = Arrangement.spacedBy(6.dp),
                                ) {
                                    listOf(0 to "Original", 2048 to "2048px", 1280 to "1280px", 800 to "800px").forEach { (edge, label) ->
                                        FilterChip(
                                            selected = maxExportEdge == edge,
                                            onClick = { maxExportEdge = edge },
                                            label = { Text(label) },
                                        )
                                    }
                                }
                                SliderRow("Brightness", "${(brightness * 100).toInt()}%", brightness, -0.5f..0.5f) {
                                    brightness = it
                                }
                                SliderRow("Contrast", "${(contrast * 100).toInt()}%", contrast, 0.5f..1.8f) {
                                    contrast = it
                                }
                                SliderRow("Saturation", "${(saturation * 100).toInt()}%", saturation, 0f..2f) {
                                    saturation = it
                                }
                            }
                        }
                    }
                }
            }
        },
    ) { padding ->
        Box(
            modifier = Modifier
                .fillMaxSize()
                .background(canvasBg)
                .padding(padding),
        ) {
            if (isSaving) {
                LinearProgressIndicator(modifier = Modifier.fillMaxWidth())
            }

            if (showOriginalCompare && originalBitmap != null) {
                Image(
                    bitmap = originalBitmap!!.asImageBitmap(),
                    contentDescription = "Original before edits",
                    contentScale = ContentScale.Fit,
                    modifier = Modifier.fillMaxSize(),
                )
                PhotoStudioStatusBadge(
                    label = "Original (Before)",
                    color = MaterialTheme.colorScheme.primary,
                    modifier = Modifier
                        .align(Alignment.TopStart)
                        .padding(12.dp),
                )
            } else if (mode == EditorTabMode.CROP_ROTATE) {
                AndroidView(
                    modifier = Modifier.fillMaxSize(),
                    factory = { ctx ->
                        CropImageView(ctx).apply {
                            layoutParams = FrameLayout.LayoutParams(
                                FrameLayout.LayoutParams.MATCH_PARENT,
                                FrameLayout.LayoutParams.MATCH_PARENT,
                            )
                            cropViewRef = this
                            val bmp = workingBitmap
                            if (bmp != null) {
                                setImageBitmap(bmp)
                                tag = bmp
                            } else if (item.contentUri.isNotBlank()) {
                                setImageUriAsync(item.contentUri.toUri())
                            }
                        }
                    },
                    update = { view ->
                        val bmp = workingBitmap
                        if (bmp != null && view.tag !== bmp) {
                            view.setImageBitmap(bmp)
                            view.tag = bmp
                        }
                    },
                )
            } else {
                AndroidView(
                    modifier = Modifier.fillMaxSize(),
                    factory = { ctx ->
                        PhotoEditorView(ctx).apply {
                            layoutParams = FrameLayout.LayoutParams(
                                FrameLayout.LayoutParams.MATCH_PARENT,
                                FrameLayout.LayoutParams.MATCH_PARENT,
                            )
                            workingBitmap?.let { source.setImageBitmap(it) }
                            photoEditorViewRef = this
                            photoEditorRef = PhotoEditor.Builder(ctx, this)
                                .setPinchTextScalable(true)
                                .build()
                        }
                    },
                    update = { view ->
                        val bmp = workingBitmap
                        if (bmp != null) {
                            val adjusted = PhotoEditorColorHelper.applyAdjustmentsAndResize(
                                src = bmp,
                                maxEdge = 0,
                                brightness = brightness,
                                contrast = contrast,
                                saturation = saturation,
                            )
                            view.source.setImageBitmap(adjusted)
                        }
                    },
                )
            }
        }
    }

    if (showTextPrompt) {
        AlertDialog(
            onDismissRequest = { showTextPrompt = false },
            title = { Text("Add Text Overlay") },
            text = {
                OutlinedTextField(
                    value = textInput,
                    onValueChange = { textInput = it },
                    label = { Text("Caption text") },
                    singleLine = true,
                )
            },
            confirmButton = {
                TextButton(
                    onClick = {
                        if (textInput.isNotBlank()) {
                            val style = TextStyleBuilder().apply { withTextColor(primaryColor) }
                            photoEditorRef?.addText(textInput.trim(), style)
                        }
                        textInput = ""
                        showTextPrompt = false
                    },
                ) { Text("Add") }
            },
            dismissButton = {
                TextButton(onClick = { showTextPrompt = false }) { Text("Cancel") }
            },
        )
    }

    if (showSaveDialog) {
        val runExport: (uploadToPc: Boolean) -> Unit = { uploadToPc ->
            showSaveDialog = false
            scope.launch {
                isSaving = true
                val rawBitmap = captureEditedBitmap(mode, cropViewRef, photoEditorRef, workingBitmap)
                if (rawBitmap != null) {
                    val outBitmap = withContext(Dispatchers.Default) {
                        PhotoEditorColorHelper.applyAdjustmentsAndResize(
                            src = rawBitmap,
                            maxEdge = maxExportEdge,
                            brightness = brightness,
                            contrast = contrast,
                            saturation = saturation,
                        )
                    }
                    val outName = "EDIT_${System.currentTimeMillis()}_${item.displayName.substringBeforeLast('.')}.jpg"
                    val encodedBytes = exportEditedBitmapToPhoneAndBytes(
                        context = context,
                        displayName = outName,
                        bitmap = outBitmap,
                        encodeCopy = uploadToPc && isPairedToPc,
                    )
                    if (encodedBytes != null) {
                        onUploadEditedCopyToPc(item.remoteId?.toLongOrNull(), outName, encodedBytes)
                    }
                    onSavedLocalCopy("Saved edited copy $outName")
                }
                isSaving = false
                onDismiss()
            }
        }

        AlertDialog(
            onDismissRequest = { showSaveDialog = false },
            title = { Text("Export Edited Photo") },
            text = {
                Text("Non-destructive save preserves your original file untouched. Choose destination:")
            },
            confirmButton = {
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedButton(onClick = { runExport(false) }) {
                        Text("Save Locally")
                    }
                    if (isPairedToPc) {
                        Button(onClick = { runExport(true) }) {
                            Text("Save & Upload to PC")
                        }
                    }
                }
            },
            dismissButton = {
                TextButton(onClick = { showSaveDialog = false }) { Text("Cancel") }
            },
        )
    }
}

@Composable
private fun SliderRow(
    label: String,
    valueText: String,
    value: Float,
    range: ClosedFloatingPointRange<Float>,
    onValueChange: (Float) -> Unit,
) {
    Column {
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
        ) {
            Text(label, style = MaterialTheme.typography.labelSmall, fontWeight = FontWeight.Medium)
            Text(valueText, style = PhotoStudioMonoStyle)
        }
        Slider(
            value = value,
            onValueChange = onValueChange,
            valueRange = range,
        )
    }
}

private suspend fun captureEditedBitmap(
    mode: EditorTabMode,
    cropView: CropImageView?,
    photoEditor: PhotoEditor?,
    fallback: Bitmap?,
): Bitmap? {
    return when (mode) {
        EditorTabMode.CROP_ROTATE -> withContext(Dispatchers.Main) { cropView?.getCroppedImage() } ?: fallback
        EditorTabMode.DRAW_TEXT_FILTER -> runCatching { photoEditor?.saveAsBitmap() }.getOrNull() ?: fallback
        EditorTabMode.ADJUST_RESIZE -> fallback
    }
}

private fun pixelateCenterBand(src: Bitmap): Bitmap {
    val copy = src.copy(Bitmap.Config.ARGB_8888, true)
    val w = copy.width
    val h = copy.height
    if (w < 32 || h < 32) return copy
    val rx = w / 4
    val ry = h / 3
    val rw = w / 2
    val rh = h / 4
    val crop = Bitmap.createBitmap(copy, rx, ry, rw, rh)
    val down = crop.scale(maxOf(4, rw / 16), maxOf(4, rh / 16), filter = false)
    val blurred = down.scale(rw, rh, filter = false)
    val canvas = android.graphics.Canvas(copy)
    canvas.drawBitmap(blurred, rx.toFloat(), ry.toFloat(), null)
    return copy
}

private suspend fun exportEditedBitmapToPhoneAndBytes(
    context: Context,
    displayName: String,
    bitmap: Bitmap,
    encodeCopy: Boolean,
): ByteArray? = withContext(Dispatchers.IO) {
    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
        val values = ContentValues().apply {
            put(MediaStore.Images.Media.DISPLAY_NAME, displayName)
            put(MediaStore.Images.Media.MIME_TYPE, "image/jpeg")
            put(MediaStore.Images.Media.RELATIVE_PATH, "${Environment.DIRECTORY_PICTURES}/PhotoStudio/Edited")
            put(MediaStore.Images.Media.IS_PENDING, 1)
        }
        val uri = context.contentResolver.insert(MediaStore.Images.Media.EXTERNAL_CONTENT_URI, values)
        if (uri != null) {
            context.contentResolver.openOutputStream(uri)?.use { out ->
                bitmap.compress(Bitmap.CompressFormat.JPEG, 92, out)
            }
            values.clear()
            values.put(MediaStore.Images.Media.IS_PENDING, 0)
            context.contentResolver.update(uri, values, null, null)
        }
    } else {
        val dir = File(
            Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_PICTURES),
            "PhotoStudio/Edited",
        ).apply { mkdirs() }
        val target = File(dir, displayName)
        FileOutputStream(target).use { out ->
            bitmap.compress(Bitmap.CompressFormat.JPEG, 92, out)
        }
        MediaScannerConnection.scanFile(
            context,
            arrayOf(target.absolutePath),
            arrayOf("image/jpeg"),
            null,
        )
    }
    if (encodeCopy) {
        ByteArrayOutputStream().apply {
            bitmap.compress(Bitmap.CompressFormat.JPEG, 92, this)
        }.toByteArray()
    } else {
        null
    }
}

@Preview(showBackground = true)
@Composable
private fun PhotoEditorToolbarPreview() {
    PhotoStudioTheme {
        PhotoEditorScreen(
            item = MediaItem(
                id = "1",
                contentUri = "",
                displayName = "IMG_PREVIEW.jpg",
                mimeType = "image/jpeg",
                mediaType = MediaType.IMAGE,
                sourceType = MediaSourceType.LOCAL,
                dateTakenMs = 0L,
                dateModifiedMs = 0L,
                sizeBytes = 1024L,
                width = 1080,
                height = 720,
                durationMs = 0L,
                bucketId = null,
                bucketName = "Camera",
                relativePath = null,
                isFavorite = false,
                isTrashed = false,
                sha256 = null,
                remoteId = null,
            ),
            isPairedToPc = false,
            onUploadEditedCopyToPc = { _, _, _ -> },
            onSavedLocalCopy = {},
            onDismiss = {},
        )
    }
}
