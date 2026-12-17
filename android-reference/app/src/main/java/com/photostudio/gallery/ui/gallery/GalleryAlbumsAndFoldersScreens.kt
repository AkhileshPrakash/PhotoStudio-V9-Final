package com.photostudio.gallery.ui.gallery

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items as gridItems
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.outlined.ArrowBack
import androidx.compose.material.icons.automirrored.outlined.ViewList
import androidx.compose.material.icons.outlined.Add
import androidx.compose.material.icons.outlined.AutoAwesome
import androidx.compose.material.icons.outlined.CloudUpload
import androidx.compose.material.icons.outlined.Collections
import androidx.compose.material.icons.outlined.CreateNewFolder
import androidx.compose.material.icons.outlined.DeleteOutline
import androidx.compose.material.icons.outlined.Download
import androidx.compose.material.icons.outlined.Favorite
import androidx.compose.material.icons.outlined.Folder
import androidx.compose.material.icons.outlined.GifBox
import androidx.compose.material.icons.outlined.GridView
import androidx.compose.material.icons.outlined.PhotoCamera
import androidx.compose.material.icons.outlined.PushPin
import androidx.compose.material.icons.outlined.Screenshot
import androidx.compose.material.icons.outlined.Videocam
import androidx.compose.material.icons.outlined.Visibility
import androidx.compose.material.icons.outlined.VisibilityOff
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.res.pluralStringResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.paging.compose.LazyPagingItems
import androidx.paging.compose.itemKey
import coil3.compose.AsyncImage
import com.photostudio.core.model.LogicalAlbum
import com.photostudio.core.model.MediaFolderSummary
import com.photostudio.core.model.MediaItem
import com.photostudio.core.model.SafRootFolder
import com.photostudio.core.model.SmartAlbumSummary
import com.photostudio.core.model.SmartAlbumType
import com.photostudio.gallery.R
import com.photostudio.gallery.ui.designsystem.PhotoStudioCard
import com.photostudio.gallery.ui.designsystem.PhotoStudioEmptyState
import com.photostudio.gallery.ui.designsystem.PhotoStudioFloatingActionButton
import com.photostudio.gallery.ui.designsystem.PhotoStudioPrimaryButton
import com.photostudio.gallery.ui.designsystem.PhotoStudioSectionHeader
import com.photostudio.gallery.ui.designsystem.PhotoStudioStatusBadge
import com.photostudio.gallery.ui.designsystem.PhotoStudioTonalButton
import com.photostudio.gallery.ui.theme.PhotoStudioDesign

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun AlbumsScreen(
    logicalAlbums: List<LogicalAlbum>,
    deviceBuckets: List<MediaFolderSummary>,
    smartAlbums: List<SmartAlbumSummary>,
    activeSmartAlbumType: SmartAlbumType?,
    smartAlbumItems: List<MediaItem>,
    activeLogicalAlbum: LogicalAlbum?,
    albumMedia: LazyPagingItems<MediaItem>,
    columnCount: Int,
    selectedIds: Set<Long>,
    showHiddenAlbums: Boolean,
    onToggleShowHidden: (Boolean) -> Unit,
    onCreateAlbum: (String) -> Unit,
    onTogglePinAlbum: (LogicalAlbum) -> Unit,
    onToggleHideLogicalAlbum: (LogicalAlbum) -> Unit,
    onToggleHideBucket: (MediaFolderSummary) -> Unit,
    onDeleteAlbum: (String) -> Unit,
    onOpenLogicalAlbum: (LogicalAlbum) -> Unit,
    onCloseLogicalAlbum: () -> Unit,
    onOpenSmartAlbum: (SmartAlbumType) -> Unit,
    onCloseSmartAlbum: () -> Unit,
    onOpenBucket: (MediaFolderSummary) -> Unit,
    onMediaClick: (MediaItem) -> Unit,
    onMediaLongClick: (MediaItem) -> Unit,
    modifier: Modifier = Modifier,
) {
    var showCreateDialog by remember { mutableStateOf(false) }
    var useGridCards by remember { mutableStateOf(true) }
    var compactAlbumCards by remember { mutableStateOf(false) }
    val tokens = PhotoStudioDesign.tokens
    val gridGap = tokens.gridGap

    if (activeSmartAlbumType != null) {
        Column(modifier = modifier.fillMaxSize()) {
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(horizontal = 8.dp, vertical = 6.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                IconButton(onClick = onCloseSmartAlbum) {
                    Icon(Icons.AutoMirrored.Outlined.ArrowBack, contentDescription = "Back")
                }
                Text(
                    text = smartAlbumLabel(activeSmartAlbumType),
                    style = MaterialTheme.typography.titleMedium,
                    fontWeight = FontWeight.SemiBold,
                    modifier = Modifier.weight(1f),
                )
            }
            LazyVerticalGrid(
                columns = GridCells.Fixed(columnCount.coerceIn(2, 6)),
                contentPadding = PaddingValues(gridGap),
                horizontalArrangement = Arrangement.spacedBy(gridGap),
                verticalArrangement = Arrangement.spacedBy(gridGap),
                modifier = Modifier.fillMaxSize(),
            ) {
                gridItems(smartAlbumItems, key = { it.id }) { item ->
                    val id = item.id.toLongOrNull()
                    MediaGridTile(
                        item = item,
                        isSelected = id != null && selectedIds.contains(id),
                        selectionMode = selectedIds.isNotEmpty(),
                        onClick = {
                            if (selectedIds.isNotEmpty() && id != null) onMediaLongClick(item) else onMediaClick(item)
                        },
                        onLongClick = { onMediaLongClick(item) },
                    )
                }
            }
        }
        return
    }

    if (activeLogicalAlbum != null) {
        Column(modifier = modifier.fillMaxSize()) {
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(horizontal = 8.dp, vertical = 6.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                IconButton(onClick = onCloseLogicalAlbum) {
                    Icon(Icons.AutoMirrored.Outlined.ArrowBack, contentDescription = "Back")
                }
                Text(
                    text = activeLogicalAlbum.name,
                    style = MaterialTheme.typography.titleMedium,
                    fontWeight = FontWeight.SemiBold,
                    modifier = Modifier.weight(1f),
                )
            }
            LazyVerticalGrid(
                columns = GridCells.Fixed(columnCount.coerceIn(2, 6)),
                contentPadding = PaddingValues(gridGap),
                horizontalArrangement = Arrangement.spacedBy(gridGap),
                verticalArrangement = Arrangement.spacedBy(gridGap),
                modifier = Modifier.fillMaxSize(),
            ) {
                items(
                    count = albumMedia.itemCount,
                    key = albumMedia.itemKey { it.id },
                ) { index ->
                    val item = albumMedia[index] ?: return@items
                    val id = item.id.toLongOrNull()
                    MediaGridTile(
                        item = item,
                        isSelected = id != null && selectedIds.contains(id),
                        selectionMode = selectedIds.isNotEmpty(),
                        onClick = {
                            if (selectedIds.isNotEmpty() && id != null) onMediaLongClick(item) else onMediaClick(item)
                        },
                        onLongClick = { onMediaLongClick(item) },
                    )
                }
            }
        }
        return
    }

    val visibleLogicalAlbums = remember(logicalAlbums, showHiddenAlbums) {
        if (showHiddenAlbums) logicalAlbums else logicalAlbums.filterNot { it.isHidden }
    }
    val visibleBuckets = remember(deviceBuckets, showHiddenAlbums) {
        if (showHiddenAlbums) deviceBuckets else deviceBuckets.filterNot { it.isHidden }
    }
    val hiddenCount = remember(logicalAlbums, deviceBuckets) {
        logicalAlbums.count { it.isHidden } + deviceBuckets.count { it.isHidden }
    }

    Box(modifier = modifier.fillMaxSize()) {
        LazyColumn(
            contentPadding = PaddingValues(tokens.screenPadding),
            verticalArrangement = Arrangement.spacedBy(tokens.sectionGap),
            modifier = Modifier.fillMaxSize(),
        ) {
            item {
                PhotoStudioSectionHeader(
                    title = stringResource(R.string.smart_albums_title),
                    subtitle = "Auto-curated collections",
                )
            }

            if (smartAlbums.isNotEmpty()) {
                item {
                    LazyRow(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                        items(smartAlbums, key = { it.type.name }) { summary ->
                            PhotoStudioCard(
                                onClick = { onOpenSmartAlbum(summary.type) },
                                contentPadding = PaddingValues(12.dp),
                                modifier = Modifier.width(136.dp),
                            ) {
                                Icon(
                                    imageVector = smartAlbumIcon(summary.type),
                                    contentDescription = null,
                                    tint = MaterialTheme.colorScheme.primary,
                                    modifier = Modifier.size(20.dp),
                                )
                                Text(
                                    text = smartAlbumLabel(summary.type),
                                    fontWeight = FontWeight.SemiBold,
                                    style = MaterialTheme.typography.labelLarge,
                                    maxLines = 1,
                                    overflow = TextOverflow.Ellipsis,
                                )
                                Text(
                                    text = pluralStringResource(R.plurals.items_count_format, summary.count, summary.count),
                                    style = MaterialTheme.typography.labelSmall,
                                    color = MaterialTheme.colorScheme.primary,
                                )
                            }
                        }
                    }
                }
            }

            item {
                FlowRow(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                    verticalArrangement = Arrangement.spacedBy(6.dp),
                ) {
                    FilterChip(
                        selected = useGridCards,
                        onClick = { useGridCards = !useGridCards },
                        label = { Text(if (useGridCards) "Grid Cards" else "List Rows") },
                        leadingIcon = {
                            Icon(
                                imageVector = if (useGridCards) Icons.Outlined.GridView else Icons.AutoMirrored.Outlined.ViewList,
                                contentDescription = null,
                                modifier = Modifier.size(16.dp),
                            )
                        },
                    )
                    if (useGridCards) {
                        FilterChip(
                            selected = compactAlbumCards,
                            onClick = { compactAlbumCards = !compactAlbumCards },
                            label = { Text(if (compactAlbumCards) "Compact Cards" else "Large Cards") },
                        )
                    }
                    FilterChip(
                        selected = showHiddenAlbums,
                        onClick = { onToggleShowHidden(!showHiddenAlbums) },
                        label = {
                            val label = stringResource(R.string.albums_show_hidden)
                            Text(if (hiddenCount > 0) "$label ($hiddenCount)" else label)
                        },
                        leadingIcon = {
                            Icon(
                                imageVector = if (showHiddenAlbums) Icons.Outlined.Visibility else Icons.Outlined.VisibilityOff,
                                contentDescription = null,
                                modifier = Modifier.size(16.dp),
                            )
                        },
                    )
                }
            }

            item {
                PhotoStudioSectionHeader(
                    title = stringResource(R.string.albums_logical_section),
                    subtitle = "${visibleLogicalAlbums.size} custom albums",
                )
            }

            if (visibleLogicalAlbums.isEmpty()) {
                item {
                    PhotoStudioEmptyState(
                        icon = Icons.Outlined.Collections,
                        title = "No custom albums",
                        body = stringResource(R.string.albums_empty),
                        actionLabel = stringResource(R.string.albums_new),
                        onAction = { showCreateDialog = true },
                    )
                }
            } else {
                items(visibleLogicalAlbums, key = { it.id }) { album ->
                    PhotoStudioCard(
                        onClick = { onOpenLogicalAlbum(album) },
                        contentPadding = PaddingValues(12.dp),
                        modifier = Modifier.fillMaxWidth(),
                    ) {
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.spacedBy(12.dp),
                        ) {
                            if (album.coverUri != null) {
                                AsyncImage(
                                    model = album.coverUri,
                                    contentDescription = album.name,
                                    contentScale = ContentScale.Crop,
                                    modifier = Modifier
                                        .size(58.dp)
                                        .clip(RoundedCornerShape(tokens.chipCornerRadius)),
                                )
                            } else {
                                Box(
                                    modifier = Modifier
                                        .size(58.dp)
                                        .clip(RoundedCornerShape(tokens.chipCornerRadius))
                                        .background(MaterialTheme.colorScheme.primaryContainer),
                                    contentAlignment = Alignment.Center,
                                ) {
                                    Icon(Icons.Outlined.Folder, contentDescription = null, tint = MaterialTheme.colorScheme.onPrimaryContainer)
                                }
                            }
                            Column(modifier = Modifier.weight(1f)) {
                                Row(
                                    verticalAlignment = Alignment.CenterVertically,
                                    horizontalArrangement = Arrangement.spacedBy(6.dp),
                                ) {
                                    Text(
                                        album.name,
                                        style = MaterialTheme.typography.titleSmall,
                                        fontWeight = FontWeight.SemiBold,
                                        maxLines = 1,
                                        overflow = TextOverflow.Ellipsis,
                                        modifier = Modifier.weight(1f, fill = false),
                                    )
                                    if (album.isPinned) {
                                        PhotoStudioStatusBadge(
                                            label = "Pinned",
                                            color = MaterialTheme.colorScheme.primary,
                                            showDot = false,
                                        )
                                    }
                                    if (album.isHidden) {
                                        HiddenBadge()
                                    }
                                }
                                Text(
                                    pluralStringResource(R.plurals.items_count_format, album.itemCount, album.itemCount),
                                    style = MaterialTheme.typography.bodySmall,
                                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                                )
                            }
                            IconButton(onClick = { onToggleHideLogicalAlbum(album) }) {
                                Icon(
                                    imageVector = if (album.isHidden) Icons.Outlined.Visibility else Icons.Outlined.VisibilityOff,
                                    contentDescription = stringResource(
                                        if (album.isHidden) R.string.albums_unhide else R.string.albums_hide,
                                    ),
                                )
                            }
                            IconButton(onClick = { onTogglePinAlbum(album) }) {
                                Icon(
                                    Icons.Outlined.PushPin,
                                    contentDescription = "Pin",
                                    tint = if (album.isPinned) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.onSurfaceVariant,
                                )
                            }
                            IconButton(onClick = { onDeleteAlbum(album.id) }) {
                                Icon(Icons.Outlined.DeleteOutline, contentDescription = "Delete Album")
                            }
                        }
                    }
                }
            }

            item {
                Spacer(modifier = Modifier.height(4.dp))
                PhotoStudioSectionHeader(
                    title = stringResource(R.string.albums_device_section),
                    subtitle = "${visibleBuckets.size} folders",
                )
            }

            if (useGridCards) {
                val perRow = if (compactAlbumCards) 3 else 2
                items(visibleBuckets.chunked(perRow), key = { row -> row.joinToString("_") { it.bucketId } }) { rowBuckets ->
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.spacedBy(10.dp),
                    ) {
                        rowBuckets.forEach { bucket ->
                            AlbumCoverGridCard(
                                bucket = bucket,
                                compact = compactAlbumCards,
                                onClick = { onOpenBucket(bucket) },
                                onToggleHide = { onToggleHideBucket(bucket) },
                                modifier = Modifier.weight(1f),
                            )
                        }
                        repeat(perRow - rowBuckets.size) {
                            Spacer(modifier = Modifier.weight(1f))
                        }
                    }
                }
            } else {
                items(visibleBuckets, key = { it.bucketId }) { bucket ->
                    BucketRowCard(
                        bucket = bucket,
                        onClick = { onOpenBucket(bucket) },
                        onToggleHide = { onToggleHideBucket(bucket) },
                    )
                }
            }

            item { Spacer(modifier = Modifier.height(72.dp)) }
        }

        PhotoStudioFloatingActionButton(
            icon = Icons.Outlined.Add,
            contentDescription = stringResource(R.string.albums_new),
            onClick = { showCreateDialog = true },
            modifier = Modifier
                .align(Alignment.BottomEnd)
                .padding(16.dp),
        )
    }

    if (showCreateDialog) {
        CreateAlbumDialog(
            onDismiss = { showCreateDialog = false },
            onCreate = { name ->
                showCreateDialog = false
                onCreateAlbum(name)
            },
        )
    }
}

@Composable
private fun AlbumCoverGridCard(
    bucket: MediaFolderSummary,
    compact: Boolean,
    onClick: () -> Unit,
    onToggleHide: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val tokens = PhotoStudioDesign.tokens
    PhotoStudioCard(
        onClick = onClick,
        contentPadding = PaddingValues(0.dp),
        modifier = modifier,
    ) {
        Box(
            modifier = Modifier
                .fillMaxWidth()
                .aspectRatio(if (compact) 1f else 1.2f)
                .clip(RoundedCornerShape(topStart = tokens.cardCornerRadius, topEnd = tokens.cardCornerRadius)),
        ) {
            if (bucket.coverUri != null) {
                AsyncImage(
                    model = bucket.coverUri,
                    contentDescription = bucket.name,
                    contentScale = ContentScale.Crop,
                    modifier = Modifier.fillMaxSize(),
                )
            } else {
                Box(
                    modifier = Modifier
                        .fillMaxSize()
                        .background(MaterialTheme.colorScheme.primaryContainer),
                    contentAlignment = Alignment.Center,
                ) {
                    Icon(Icons.Outlined.Folder, contentDescription = null, tint = MaterialTheme.colorScheme.onPrimaryContainer)
                }
            }
            Box(
                modifier = Modifier
                    .fillMaxWidth()
                    .align(Alignment.BottomCenter)
                    .background(Brush.verticalGradient(listOf(Color.Transparent, Color.Black.copy(alpha = 0.78f))))
                    .padding(8.dp),
            ) {
                Text(
                    text = pluralStringResource(R.plurals.items_count_format, bucket.itemCount, bucket.itemCount),
                    style = MaterialTheme.typography.labelSmall,
                    color = Color.White,
                    fontWeight = FontWeight.SemiBold,
                )
            }
            if (bucket.isHidden) {
                Box(modifier = Modifier.align(Alignment.TopStart).padding(6.dp)) {
                    HiddenBadge()
                }
            }
        }
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 10.dp, vertical = 8.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.SpaceBetween,
        ) {
            Column(modifier = Modifier.weight(1f)) {
                Text(
                    text = bucket.name,
                    style = if (compact) MaterialTheme.typography.labelLarge else MaterialTheme.typography.titleSmall,
                    fontWeight = FontWeight.SemiBold,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
                if (!compact) {
                    Text(
                        text = formatBytes(bucket.totalBytes),
                        style = MaterialTheme.typography.labelSmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
            }
            IconButton(onClick = onToggleHide, modifier = Modifier.size(32.dp)) {
                Icon(
                    imageVector = if (bucket.isHidden) Icons.Outlined.Visibility else Icons.Outlined.VisibilityOff,
                    contentDescription = stringResource(if (bucket.isHidden) R.string.albums_unhide else R.string.albums_hide),
                    modifier = Modifier.size(18.dp),
                )
            }
        }
    }
}

@Composable
fun FoldersScreen(
    deviceBuckets: List<MediaFolderSummary>,
    safFolders: List<SafRootFolder>,
    showHiddenAlbums: Boolean,
    isPairedToPc: Boolean,
    onAddSafFolder: () -> Unit,
    onRemoveSafFolder: (String) -> Unit,
    onOpenBucket: (MediaFolderSummary) -> Unit,
    onToggleHideBucket: (MediaFolderSummary) -> Unit,
    onBackupBucket: (MediaFolderSummary) -> Unit,
    modifier: Modifier = Modifier,
) {
    val visibleBuckets = remember(deviceBuckets, showHiddenAlbums) {
        if (showHiddenAlbums) deviceBuckets else deviceBuckets.filterNot { it.isHidden }
    }
    val tokens = PhotoStudioDesign.tokens

    LazyColumn(
        contentPadding = PaddingValues(tokens.screenPadding),
        verticalArrangement = Arrangement.spacedBy(tokens.sectionGap),
        modifier = modifier.fillMaxSize(),
    ) {
        item {
            PhotoStudioSectionHeader(title = stringResource(R.string.folders_saf_section))
            Spacer(modifier = Modifier.height(6.dp))
            PhotoStudioPrimaryButton(
                text = stringResource(R.string.folders_add_saf),
                icon = Icons.Outlined.CreateNewFolder,
                onClick = onAddSafFolder,
            )
        }

        items(safFolders, key = { it.treeUri }) { saf ->
            PhotoStudioCard(
                contentPadding = PaddingValues(12.dp),
                modifier = Modifier.fillMaxWidth(),
            ) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.SpaceBetween,
                ) {
                    Column(modifier = Modifier.weight(1f)) {
                        Text(saf.displayName, fontWeight = FontWeight.SemiBold)
                        Text(
                            saf.treeUri,
                            style = MaterialTheme.typography.bodySmall,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                        )
                    }
                    PhotoStudioTonalButton(text = "Unlink", onClick = { onRemoveSafFolder(saf.treeUri) })
                }
            }
        }

        item {
            Spacer(modifier = Modifier.height(4.dp))
            PhotoStudioSectionHeader(
                title = stringResource(R.string.folders_device_section),
                subtitle = "${visibleBuckets.size} local folders",
            )
        }

        items(visibleBuckets, key = { it.bucketId }) { bucket ->
            BucketRowCard(
                bucket = bucket,
                onClick = { onOpenBucket(bucket) },
                onToggleHide = { onToggleHideBucket(bucket) },
                onBackupNow = if (isPairedToPc) ({ onBackupBucket(bucket) }) else null,
            )
        }
    }
}

@Composable
private fun BucketRowCard(
    bucket: MediaFolderSummary,
    onClick: () -> Unit,
    onToggleHide: (() -> Unit)? = null,
    onBackupNow: (() -> Unit)? = null,
) {
    val tokens = PhotoStudioDesign.tokens
    PhotoStudioCard(
        onClick = onClick,
        contentPadding = PaddingValues(12.dp),
        modifier = Modifier.fillMaxWidth(),
    ) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            if (bucket.coverUri != null) {
                AsyncImage(
                    model = bucket.coverUri,
                    contentDescription = bucket.name,
                    contentScale = ContentScale.Crop,
                    modifier = Modifier
                        .size(60.dp)
                        .aspectRatio(1f)
                        .clip(RoundedCornerShape(tokens.chipCornerRadius)),
                )
            } else {
                Icon(Icons.Outlined.Folder, contentDescription = null, modifier = Modifier.size(40.dp))
            }
            Column(modifier = Modifier.weight(1f)) {
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(6.dp),
                ) {
                    Text(
                        bucket.name,
                        fontWeight = FontWeight.SemiBold,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                        modifier = Modifier.weight(1f, fill = false),
                    )
                    if (bucket.isHidden) {
                        HiddenBadge()
                    }
                }
                if (!bucket.relativePath.isNullOrBlank()) {
                    Text(
                        bucket.relativePath.orEmpty(),
                        style = MaterialTheme.typography.bodySmall,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
                Text(
                    "${pluralStringResource(R.plurals.items_count_format, bucket.itemCount, bucket.itemCount)} • ${formatBytes(bucket.totalBytes)}",
                    style = MaterialTheme.typography.labelMedium,
                    color = MaterialTheme.colorScheme.primary,
                )
            }
            if (onBackupNow != null) {
                IconButton(onClick = onBackupNow) {
                    Icon(
                        imageVector = Icons.Outlined.CloudUpload,
                        contentDescription = stringResource(R.string.folders_backup_now),
                    )
                }
            }
            if (onToggleHide != null) {
                IconButton(onClick = onToggleHide) {
                    Icon(
                        imageVector = if (bucket.isHidden) Icons.Outlined.Visibility else Icons.Outlined.VisibilityOff,
                        contentDescription = stringResource(
                            if (bucket.isHidden) R.string.albums_unhide else R.string.albums_hide,
                        ),
                    )
                }
            }
        }
    }
}

@Composable
private fun HiddenBadge() {
    Surface(
        color = MaterialTheme.colorScheme.secondaryContainer,
        shape = RoundedCornerShape(6.dp),
    ) {
        Text(
            text = stringResource(R.string.albums_hidden_badge),
            style = MaterialTheme.typography.labelSmall,
            color = MaterialTheme.colorScheme.onSecondaryContainer,
            modifier = Modifier.padding(horizontal = 6.dp, vertical = 2.dp),
        )
    }
}

private fun smartAlbumIcon(type: SmartAlbumType): ImageVector = when (type) {
    SmartAlbumType.RECENT_30_DAYS -> Icons.Outlined.AutoAwesome
    SmartAlbumType.SCREENSHOTS -> Icons.Outlined.Screenshot
    SmartAlbumType.CAMERA_VIDEOS -> Icons.Outlined.Videocam
    SmartAlbumType.FAVOURITES -> Icons.Outlined.Favorite
    SmartAlbumType.RAW_PRO -> Icons.Outlined.PhotoCamera
    SmartAlbumType.ANIMATED_GIFS -> Icons.Outlined.GifBox
    SmartAlbumType.DOWNLOADS -> Icons.Outlined.Download
}

@Composable
private fun smartAlbumLabel(type: SmartAlbumType): String = when (type) {
    SmartAlbumType.RECENT_30_DAYS -> stringResource(R.string.smart_recent_30)
    SmartAlbumType.SCREENSHOTS -> stringResource(R.string.smart_screenshots)
    SmartAlbumType.CAMERA_VIDEOS -> stringResource(R.string.smart_camera_videos)
    SmartAlbumType.FAVOURITES -> stringResource(R.string.smart_favorites)
    SmartAlbumType.RAW_PRO -> stringResource(R.string.smart_raw)
    SmartAlbumType.ANIMATED_GIFS -> stringResource(R.string.smart_gifs)
    SmartAlbumType.DOWNLOADS -> stringResource(R.string.smart_downloads)
}
