package com.photostudio.gallery.ui.editor

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Close
import androidx.compose.material.icons.outlined.Pause
import androidx.compose.material.icons.outlined.PlayArrow
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import coil3.compose.AsyncImage
import com.photostudio.core.model.MediaItem
import com.photostudio.gallery.ui.designsystem.GlassBackdropCanvas
import com.photostudio.gallery.ui.designsystem.glassContainerColor
import com.photostudio.gallery.ui.designsystem.resolvedGlassContentColor
import kotlin.time.Duration.Companion.seconds
import kotlinx.coroutines.delay
import me.saket.telephoto.zoomable.coil3.ZoomableAsyncImage

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun SlideshowScreen(
    items: List<MediaItem>,
    startIndex: Int = 0,
    onDismiss: () -> Unit,
) {
    if (items.isEmpty()) {
        onDismiss()
        return
    }
    var index by remember { mutableIntStateOf(startIndex.coerceIn(0, items.lastIndex)) }
    var playing by remember { mutableStateOf(true) }
    var intervalSec by remember { mutableIntStateOf(4) }

    LaunchedEffect(playing, intervalSec, items.size) {
        if (!playing) return@LaunchedEffect
        while (true) {
            delay(intervalSec.seconds)
            index = (index + 1) % items.size
        }
    }

    val current = items[index]
    Box(
        modifier = Modifier
            .fillMaxSize()
            .background(Color.Black),
    ) {
        AsyncImage(
            model = current.contentUri,
            contentDescription = current.displayName,
            contentScale = ContentScale.Fit,
            modifier = Modifier.fillMaxSize(),
        )
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .align(Alignment.TopCenter)
                .background(Color.Black.copy(alpha = 0.72f))
                .padding(horizontal = 12.dp, vertical = 16.dp),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically,
        ) {
            IconButton(onClick = onDismiss) {
                Icon(Icons.Outlined.Close, contentDescription = "Close slideshow", tint = Color.White)
            }
            Text(
                text = "${index + 1}/${items.size} • ${current.displayName}",
                color = Color.White,
                style = MaterialTheme.typography.titleSmall,
            )
            IconButton(onClick = { playing = !playing }) {
                Icon(
                    imageVector = if (playing) Icons.Outlined.Pause else Icons.Outlined.PlayArrow,
                    contentDescription = "Play or pause",
                    tint = Color.White,
                )
            }
        }
        Row(
            modifier = Modifier
                .align(Alignment.BottomCenter)
                .padding(16.dp),
            horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            listOf(2, 4, 6).forEach { sec ->
                FilterChip(
                    selected = intervalSec == sec,
                    onClick = { intervalSec = sec },
                    label = { Text("${sec}s") },
                )
            }
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun ComparePhotosScreen(
    left: MediaItem,
    right: MediaItem,
    onDismiss: () -> Unit,
) {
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
                    title = { Text("Compare Side-by-Side") },
                    navigationIcon = {
                        IconButton(onClick = onDismiss) {
                            Icon(Icons.Outlined.Close, contentDescription = "Close compare")
                        }
                    },
                )
            },
        ) { padding ->
        Row(
            modifier = Modifier
                .fillMaxSize()
                .padding(padding),
        ) {
            ComparePane(item = left, modifier = Modifier.weight(1f).fillMaxHeight())
            ComparePane(item = right, modifier = Modifier.weight(1f).fillMaxHeight())
        }
    }
    }
}

@Composable
private fun ComparePane(item: MediaItem, modifier: Modifier = Modifier) {
    Column(modifier = modifier.padding(4.dp)) {
        ZoomableAsyncImage(
            model = item.contentUri,
            contentDescription = item.displayName,
            contentScale = ContentScale.Fit,
            modifier = Modifier
                .weight(1f)
                .fillMaxWidth()
                .background(Color.Black),
        )
        Text(item.displayName, fontWeight = FontWeight.Medium, maxLines = 1, style = MaterialTheme.typography.labelMedium)
        Text(
            "${item.width}x${item.height} • ${item.sizeBytes / 1024} KB",
            style = MaterialTheme.typography.labelSmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
    }
}
