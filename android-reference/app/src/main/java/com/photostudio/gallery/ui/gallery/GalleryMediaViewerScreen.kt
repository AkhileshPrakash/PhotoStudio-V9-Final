package com.photostudio.gallery.ui.gallery

import androidx.activity.compose.BackHandler
import androidx.annotation.OptIn
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.pager.HorizontalPager
import androidx.compose.foundation.pager.rememberPagerState
import androidx.compose.ui.graphics.Brush
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.outlined.ArrowBack
import androidx.compose.material.icons.automirrored.outlined.VolumeOff
import androidx.compose.material.icons.automirrored.outlined.VolumeUp
import androidx.compose.material.icons.outlined.Cast
import androidx.compose.material.icons.outlined.CastConnected
import androidx.compose.material.icons.outlined.CloudUpload
import androidx.compose.material.icons.outlined.CollectionsBookmark
import androidx.compose.material.icons.outlined.Delete
import androidx.compose.material.icons.outlined.Download
import androidx.compose.material.icons.outlined.DriveFileRenameOutline
import androidx.compose.material.icons.outlined.Edit
import androidx.compose.material.icons.outlined.Favorite
import androidx.compose.material.icons.outlined.FavoriteBorder
import androidx.compose.material.icons.outlined.Folder
import androidx.compose.material.icons.outlined.Info
import androidx.compose.material.icons.outlined.Lock
import androidx.compose.material.icons.outlined.MovieCreation
import androidx.compose.material.icons.outlined.Pause
import androidx.compose.material.icons.outlined.PlayArrow
import androidx.compose.material.icons.outlined.Share
import androidx.compose.material.icons.outlined.Slideshow
import androidx.compose.material.icons.outlined.Stop
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Slider
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.core.net.toUri
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.LifecycleEventEffect
import androidx.media3.common.MediaItem as ExoMediaItem
import androidx.media3.common.Player
import androidx.media3.common.util.UnstableApi
import androidx.media3.datasource.okhttp.OkHttpDataSource
import androidx.media3.exoplayer.ExoPlayer
import androidx.media3.exoplayer.source.DefaultMediaSourceFactory
import androidx.media3.ui.compose.PlayerSurface
import androidx.media3.ui.compose.SURFACE_TYPE_SURFACE_VIEW
import com.photostudio.core.model.MediaItem
import com.photostudio.core.model.MediaSourceType
import com.photostudio.core.model.MediaType
import com.photostudio.gallery.R
import com.photostudio.gallery.cast.ActiveCastProtocol
import com.photostudio.gallery.cast.CastUiState
import kotlin.time.Duration.Companion.milliseconds
import kotlinx.coroutines.delay
import me.saket.telephoto.zoomable.coil3.ZoomableAsyncImage
import okhttp3.Call

@Composable
fun MediaViewerScreen(
    items: List<MediaItem>,
    initialIndex: Int,
    remoteCallFactory: Call.Factory? = null,
    onDismiss: () -> Unit,
    onToggleFavorite: (MediaItem) -> Unit,
    onShare: (MediaItem) -> Unit,
    onRename: (MediaItem) -> Unit,
    onCopyMove: (MediaItem) -> Unit,
    onAddToAlbum: (MediaItem) -> Unit,
    onShowInfo: (MediaItem) -> Unit,
    onMoveToTrash: (MediaItem) -> Unit,
    onDownloadOriginal: ((MediaItem) -> Unit)? = null,
    onOpenVideoToPicture: ((MediaItem) -> Unit)? = null,
    onEdit: ((MediaItem) -> Unit)? = null,
    onLockInVault: ((MediaItem) -> Unit)? = null,
    onSlideshow: ((Int) -> Unit)? = null,
    onUploadToPc: ((MediaItem) -> Unit)? = null,
    castUiState: CastUiState = CastUiState(),
    onOpenCastSheet: ((MediaItem) -> Unit)? = null,
    onToggleCastPlayPause: (() -> Unit)? = null,
    onStopCast: (() -> Unit)? = null,
) {
    BackHandler(onBack = onDismiss)

    if (items.isEmpty()) {
        LaunchedEffect(Unit) { onDismiss() }
        return
    }

    val safeInitial = initialIndex.coerceIn(0, items.lastIndex)
    val pagerState = rememberPagerState(initialPage = safeInitial, pageCount = { items.size })
    var showChrome by remember { mutableStateOf(true) }
    val currentItem = items.getOrNull(pagerState.currentPage) ?: items.first()
    val isRemoteItem = currentItem.sourceType == MediaSourceType.REMOTE

    Box(
        modifier = Modifier
            .fillMaxSize()
            .background(Color.Black),
    ) {
        HorizontalPager(
            state = pagerState,
            key = { index -> items[index].id },
            modifier = Modifier.fillMaxSize(),
        ) { page ->
            val item = items[page]
            val isActivePage = pagerState.currentPage == page
            if (item.mediaType == MediaType.VIDEO) {
                VideoPlayerPage(
                    item = item,
                    isActivePage = isActivePage,
                    remoteCallFactory = remoteCallFactory,
                    onToggleChrome = { showChrome = !showChrome },
                )
            } else {
                ZoomableAsyncImage(
                    model = item.contentUri,
                    contentDescription = item.displayName,
                    contentScale = ContentScale.Fit,
                    onClick = { showChrome = !showChrome },
                    modifier = Modifier.fillMaxSize(),
                )
            }
        }

        AnimatedVisibility(
            visible = showChrome,
            enter = fadeIn(tween(180)),
            exit = fadeOut(tween(140)),
            modifier = Modifier
                .fillMaxWidth()
                .align(Alignment.TopCenter),
        ) {
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .background(
                        Brush.verticalGradient(
                            colors = listOf(Color.Black.copy(alpha = 0.72f), Color.Black.copy(alpha = 0.25f), Color.Transparent),
                        ),
                    )
                    .statusBarsPadding(),
            ) {
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(horizontal = 8.dp, vertical = 6.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    IconButton(onClick = onDismiss) {
                        Icon(Icons.AutoMirrored.Outlined.ArrowBack, contentDescription = "Close", tint = Color.White)
                    }
                    androidx.compose.foundation.layout.Spacer(modifier = Modifier.padding(2.dp))
                    androidx.compose.material3.Surface(
                        color = if (isRemoteItem) {
                            MaterialTheme.colorScheme.primary
                        } else {
                            Color.White.copy(alpha = 0.16f)
                        },
                        shape = androidx.compose.foundation.shape.RoundedCornerShape(999.dp),
                        border = androidx.compose.foundation.BorderStroke(
                            width = 1.dp,
                            color = if (isRemoteItem) {
                                MaterialTheme.colorScheme.primary
                            } else {
                                Color.White.copy(alpha = 0.24f)
                            },
                        ),
                        modifier = Modifier.padding(end = 8.dp),
                    ) {
                        Text(
                            text = stringResource(if (isRemoteItem) R.string.library_pc else R.string.library_phone),
                            color = if (isRemoteItem) MaterialTheme.colorScheme.onPrimary else Color.White,
                            style = MaterialTheme.typography.labelSmall,
                            modifier = Modifier.padding(horizontal = 8.dp, vertical = 3.dp),
                        )
                    }
                    Text(
                        text = currentItem.displayName,
                        color = Color.White,
                        style = MaterialTheme.typography.titleMedium,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                        modifier = Modifier.weight(1f),
                    )
                    if (onOpenCastSheet != null) {
                        IconButton(onClick = { onOpenCastSheet(currentItem) }) {
                            Icon(
                                imageVector = if (castUiState.activeProtocol == ActiveCastProtocol.NONE) {
                                    Icons.Outlined.Cast
                                } else {
                                    Icons.Outlined.CastConnected
                                },
                                contentDescription = stringResource(R.string.viewer_cast),
                                tint = if (castUiState.activeProtocol == ActiveCastProtocol.NONE) {
                                    Color.White
                                } else {
                                    MaterialTheme.colorScheme.primary
                                },
                            )
                        }
                    }
                    if (!isRemoteItem && onSlideshow != null) {
                        IconButton(onClick = { onSlideshow(pagerState.currentPage) }) {
                            Icon(Icons.Outlined.Slideshow, contentDescription = stringResource(R.string.viewer_slideshow), tint = Color.White)
                        }
                    }
                    IconButton(onClick = { onShowInfo(currentItem) }) {
                        Icon(Icons.Outlined.Info, contentDescription = stringResource(R.string.viewer_info), tint = Color.White)
                    }
                }

                if (castUiState.activeProtocol != ActiveCastProtocol.NONE) {
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .background(Color.Black.copy(alpha = 0.72f))
                            .padding(horizontal = 12.dp, vertical = 4.dp),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                    ) {
                        Text(
                            text = "Casting to ${castUiState.activeDeviceName ?: castUiState.activeProtocol.name}",
                            color = Color.White,
                            style = MaterialTheme.typography.labelMedium,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis,
                            modifier = Modifier.weight(1f),
                        )
                        if (onToggleCastPlayPause != null) {
                            IconButton(onClick = onToggleCastPlayPause) {
                                Icon(
                                    imageVector = if (castUiState.isPlaying) Icons.Outlined.Pause else Icons.Outlined.PlayArrow,
                                    contentDescription = "Cast Play/Pause",
                                    tint = Color.White,
                                )
                            }
                        }
                        if (onStopCast != null) {
                            IconButton(onClick = onStopCast) {
                                Icon(
                                    imageVector = Icons.Outlined.Stop,
                                    contentDescription = "Stop Cast",
                                    tint = Color.White,
                                )
                            }
                        }
                    }
                }
            }
        }

        AnimatedVisibility(
            visible = showChrome,
            enter = fadeIn(tween(180)),
            exit = fadeOut(tween(140)),
            modifier = Modifier
                .fillMaxWidth()
                .align(Alignment.BottomCenter),
        ) {
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .background(
                        Brush.verticalGradient(
                            colors = listOf(Color.Transparent, Color.Black.copy(alpha = 0.55f), Color.Black.copy(alpha = 0.82f)),
                        ),
                    )
                    .navigationBarsPadding()
                    .padding(horizontal = 4.dp, vertical = 6.dp),
                horizontalArrangement = Arrangement.SpaceEvenly,
                verticalAlignment = Alignment.CenterVertically,
            ) {
                if (isRemoteItem) {
                    IconButton(onClick = { onDownloadOriginal?.invoke(currentItem) }) {
                        Icon(
                            Icons.Outlined.Download,
                            contentDescription = stringResource(R.string.pc_download_original),
                            tint = Color.White,
                        )
                    }
                    if (currentItem.mediaType == MediaType.VIDEO && onOpenVideoToPicture != null) {
                        IconButton(onClick = { onOpenVideoToPicture(currentItem) }) {
                            Icon(
                                Icons.Outlined.MovieCreation,
                                contentDescription = "Video to Picture",
                                tint = Color.White,
                            )
                        }
                    }
                    IconButton(onClick = { onShowInfo(currentItem) }) {
                        Icon(
                            Icons.Outlined.Info,
                            contentDescription = stringResource(R.string.viewer_info),
                            tint = Color.White,
                        )
                    }
                } else {
                    IconButton(onClick = { onToggleFavorite(currentItem) }) {
                        Icon(
                            imageVector = if (currentItem.isFavorite) Icons.Outlined.Favorite else Icons.Outlined.FavoriteBorder,
                            contentDescription = stringResource(R.string.viewer_favorite),
                            tint = if (currentItem.isFavorite) Color(0xFFFF6B6B) else Color.White,
                        )
                    }
                    if (onEdit != null) {
                        IconButton(onClick = { onEdit(currentItem) }) {
                            Icon(Icons.Outlined.Edit, contentDescription = stringResource(R.string.viewer_edit), tint = Color.White)
                        }
                    }
                    if (onLockInVault != null) {
                        IconButton(onClick = { onLockInVault(currentItem) }) {
                            Icon(Icons.Outlined.Lock, contentDescription = stringResource(R.string.viewer_lock_vault), tint = Color.White)
                        }
                    }
                    if (onUploadToPc != null) {
                        IconButton(onClick = { onUploadToPc(currentItem) }) {
                            Icon(Icons.Outlined.CloudUpload, contentDescription = stringResource(R.string.viewer_upload_pc), tint = Color.White)
                        }
                    }
                    IconButton(onClick = { onShare(currentItem) }) {
                        Icon(Icons.Outlined.Share, contentDescription = stringResource(R.string.viewer_share), tint = Color.White)
                    }
                    IconButton(onClick = { onRename(currentItem) }) {
                        Icon(Icons.Outlined.DriveFileRenameOutline, contentDescription = stringResource(R.string.viewer_rename), tint = Color.White)
                    }
                    IconButton(onClick = { onCopyMove(currentItem) }) {
                        Icon(Icons.Outlined.Folder, contentDescription = stringResource(R.string.viewer_copy_move), tint = Color.White)
                    }
                    IconButton(onClick = { onAddToAlbum(currentItem) }) {
                        Icon(Icons.Outlined.CollectionsBookmark, contentDescription = stringResource(R.string.viewer_add_to_album), tint = Color.White)
                    }
                    IconButton(onClick = { onMoveToTrash(currentItem) }) {
                        Icon(Icons.Outlined.Delete, contentDescription = stringResource(R.string.viewer_trash), tint = Color.White)
                    }
                }
            }
        }
    }
}

@OptIn(UnstableApi::class)
@Composable
private fun VideoPlayerPage(
    item: MediaItem,
    isActivePage: Boolean,
    remoteCallFactory: Call.Factory?,
    onToggleChrome: () -> Unit,
) {
    val context = LocalContext.current
    val player = remember(item.contentUri, remoteCallFactory) {
        val isHttpStream = item.contentUri.startsWith("http://", ignoreCase = true) ||
            item.contentUri.startsWith("https://", ignoreCase = true)
        val builder = ExoPlayer.Builder(context)
        if (isHttpStream && remoteCallFactory != null) {
            builder.setMediaSourceFactory(
                DefaultMediaSourceFactory(OkHttpDataSource.Factory(remoteCallFactory)),
            )
        }
        builder.build().apply {
            setMediaItem(ExoMediaItem.fromUri(item.contentUri.toUri()))
            repeatMode = Player.REPEAT_MODE_ONE
            prepare()
        }
    }

    var isPlaying by remember { mutableStateOf(false) }
    var isMuted by remember { mutableStateOf(false) }
    var positionMs by remember { mutableLongStateOf(0L) }
    var durationMs by remember { mutableLongStateOf(item.durationMs.coerceAtLeast(1L)) }

    LifecycleEventEffect(Lifecycle.Event.ON_PAUSE) {
        player.pause()
        isPlaying = false
    }

    LaunchedEffect(isActivePage) {
        if (isActivePage) {
            player.playWhenReady = true
            player.play()
            isPlaying = true
        } else {
            player.pause()
            isPlaying = false
        }
    }

    LaunchedEffect(player, isPlaying) {
        while (true) {
            positionMs = player.currentPosition.coerceAtLeast(0L)
            val d = player.duration
            if (d > 0L) durationMs = d
            isPlaying = player.isPlaying
            delay(250.milliseconds)
        }
    }

    DisposableEffect(player) {
        onDispose {
            player.release()
        }
    }

    Box(
        modifier = Modifier
            .fillMaxSize()
            .clickable(onClick = onToggleChrome),
    ) {
        PlayerSurface(
            player = player,
            surfaceType = SURFACE_TYPE_SURFACE_VIEW,
            modifier = Modifier.fillMaxSize(),
        )

        Column(
            modifier = Modifier
                .align(Alignment.BottomCenter)
                .fillMaxWidth()
                .navigationBarsPadding()
                .padding(bottom = 58.dp, start = 16.dp, end = 16.dp),
        ) {
            Row(
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                IconButton(
                    onClick = {
                        if (player.isPlaying) {
                            player.pause()
                            isPlaying = false
                        } else {
                            player.play()
                            isPlaying = true
                        }
                    },
                ) {
                    Icon(
                        imageVector = if (isPlaying) Icons.Outlined.Pause else Icons.Outlined.PlayArrow,
                        contentDescription = "Play/Pause",
                        tint = Color.White,
                    )
                }
                Text(
                    text = "${formatDuration(positionMs)} / ${formatDuration(durationMs)}",
                    color = Color.White,
                    style = MaterialTheme.typography.labelSmall,
                )
                Slider(
                    value = positionMs.toFloat().coerceIn(0f, durationMs.toFloat()),
                    onValueChange = { player.seekTo(it.toLong()) },
                    valueRange = 0f..durationMs.toFloat().coerceAtLeast(1f),
                    modifier = Modifier.weight(1f),
                )
                IconButton(
                    onClick = {
                        isMuted = !isMuted
                        player.volume = if (isMuted) 0f else 1f
                    },
                ) {
                    Icon(
                        imageVector = if (isMuted) Icons.AutoMirrored.Outlined.VolumeOff else Icons.AutoMirrored.Outlined.VolumeUp,
                        contentDescription = "Mute",
                        tint = Color.White,
                    )
                }
            }
        }
    }
}
