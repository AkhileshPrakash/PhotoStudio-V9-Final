package com.photostudio.gallery.ui.gallery

import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.tween
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.horizontalScroll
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
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.outlined.Sort
import androidx.compose.material.icons.outlined.CalendarViewMonth
import androidx.compose.material.icons.outlined.CheckCircle
import androidx.compose.material.icons.outlined.Close
import androidx.compose.material.icons.outlined.CloudUpload
import androidx.compose.material.icons.outlined.CollectionsBookmark
import androidx.compose.material.icons.outlined.Compare
import androidx.compose.material.icons.outlined.Dashboard
import androidx.compose.material.icons.outlined.Delete
import androidx.compose.material.icons.outlined.DeleteForever
import androidx.compose.material.icons.outlined.Favorite
import androidx.compose.material.icons.outlined.FavoriteBorder
import androidx.compose.material.icons.outlined.Folder
import androidx.compose.material.icons.outlined.GridView
import androidx.compose.material.icons.outlined.Lock
import androidx.compose.material.icons.outlined.PlayCircle
import androidx.compose.material.icons.outlined.Refresh
import androidx.compose.material.icons.outlined.RestoreFromTrash
import androidx.compose.material.icons.outlined.SelectAll
import androidx.compose.material.icons.outlined.Share
import androidx.compose.material.icons.outlined.VisibilityOff
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.AssistChip
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.pluralStringResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import coil3.compose.AsyncImage
import coil3.request.ImageRequest
import coil3.request.crossfade
import com.photostudio.core.model.GalleryLayoutMode
import com.photostudio.core.model.GallerySortOrder
import com.photostudio.core.model.LogicalAlbum
import com.photostudio.core.model.MediaExifMetadata
import com.photostudio.core.model.MediaFilterKind
import com.photostudio.core.model.MediaItem
import com.photostudio.core.model.MediaType
import com.photostudio.core.model.TimelineGroupingMode
import com.photostudio.gallery.R
import com.photostudio.gallery.ui.designsystem.GlassBottomSheet
import com.photostudio.gallery.ui.designsystem.GlassCard
import com.photostudio.gallery.ui.designsystem.GlassContextMenu
import com.photostudio.gallery.ui.designsystem.GlassDialog
import com.photostudio.gallery.ui.designsystem.GlassToolbar
import com.photostudio.gallery.ui.designsystem.PhotoStudioCard
import com.photostudio.gallery.ui.designsystem.PhotoStudioPrimaryButton
import com.photostudio.gallery.ui.designsystem.PhotoStudioSearchBar
import com.photostudio.gallery.ui.designsystem.PhotoStudioTonalButton
import com.photostudio.gallery.ui.designsystem.SelectionPill
import com.photostudio.gallery.ui.theme.PhotoStudioDesign
import java.text.DateFormat
import java.util.Date
import java.util.Locale

@Composable
fun MediaPermissionCard(
    isPartialAccessOnly: Boolean,
    hasAnyPermission: Boolean,
    onRequestPermissions: () -> Unit,
    modifier: Modifier = Modifier,
) {
    if (hasAnyPermission && !isPartialAccessOnly) return

    PhotoStudioCard(
        modifier = modifier
            .fillMaxWidth()
            .padding(horizontal = 12.dp, vertical = 6.dp),
    ) {
        if (!hasAnyPermission) {
            Text(
                text = stringResource(R.string.gallery_permission_title),
                style = MaterialTheme.typography.titleMedium,
                fontWeight = FontWeight.SemiBold,
            )
            Text(
                text = stringResource(R.string.gallery_permission_body),
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
            PhotoStudioPrimaryButton(
                text = stringResource(R.string.gallery_grant_permission),
                onClick = onRequestPermissions,
            )
        } else {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Text(
                    text = stringResource(R.string.gallery_partial_access_banner),
                    style = MaterialTheme.typography.bodySmall,
                    modifier = Modifier.weight(1f),
                )
                Spacer(modifier = Modifier.width(8.dp))
                PhotoStudioTonalButton(
                    text = stringResource(R.string.gallery_manage_selection),
                    onClick = onRequestPermissions,
                )
            }
        }
    }
}

@Composable
fun GallerySearchAndFilterBar(
    searchQuery: String,
    onSearchChanged: (String) -> Unit,
    filterKind: MediaFilterKind,
    onFilterSelected: (MediaFilterKind) -> Unit,
    sortOrder: GallerySortOrder,
    onSortSelected: (GallerySortOrder) -> Unit,
    columnCount: Int,
    onCycleColumnCount: () -> Unit,
    trashCount: Int,
    isScanning: Boolean,
    onOpenTrash: () -> Unit,
    onRefresh: () -> Unit,
    modifier: Modifier = Modifier,
    layoutMode: GalleryLayoutMode = GalleryLayoutMode.TIMELINE_GRID,
    onCycleLayoutMode: () -> Unit = {},
    groupingMode: TimelineGroupingMode = TimelineGroupingMode.DAY,
    onCycleGroupingMode: () -> Unit = {},
) {
    var sortMenuExpanded by remember { mutableStateOf(false) }

    Column(
        modifier = modifier
            .fillMaxWidth()
            .padding(horizontal = 12.dp, vertical = 4.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(6.dp),
        ) {
            PhotoStudioSearchBar(
                query = searchQuery,
                onQueryChange = onSearchChanged,
                placeholder = stringResource(R.string.gallery_search_hint),
                modifier = Modifier.weight(1f),
                trailingContent = {
                    Box {
                        IconButton(onClick = { sortMenuExpanded = true }) {
                            Icon(Icons.AutoMirrored.Outlined.Sort, contentDescription = "Sort")
                        }
                        GlassContextMenu(
                            expanded = sortMenuExpanded,
                            onDismissRequest = { sortMenuExpanded = false },
                        ) {
                            GallerySortOrder.entries.forEach { order ->
                                DropdownMenuItem(
                                    text = {
                                        Text(
                                            text = sortLabel(order),
                                            color = if (order == sortOrder) {
                                                MaterialTheme.colorScheme.primary
                                            } else {
                                                MaterialTheme.colorScheme.onSurface
                                            },
                                            fontWeight = if (order == sortOrder) FontWeight.Bold else FontWeight.Normal,
                                        )
                                    },
                                    onClick = {
                                        sortMenuExpanded = false
                                        onSortSelected(order)
                                    },
                                )
                            }
                        }
                    }
                },
            )

            IconButton(onClick = onRefresh) {
                if (isScanning) {
                    CircularProgressIndicator(modifier = Modifier.size(20.dp), strokeWidth = 2.dp)
                } else {
                    Icon(Icons.Outlined.Refresh, contentDescription = stringResource(R.string.gallery_refresh))
                }
            }
        }

        Row(
            modifier = Modifier
                .fillMaxWidth()
                .horizontalScroll(rememberScrollState()),
            horizontalArrangement = Arrangement.spacedBy(8.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            MediaFilterKind.entries.forEach { kind ->
                SelectionPill(
                    label = filterLabel(kind),
                    selected = filterKind == kind,
                    onClick = { onFilterSelected(kind) },
                )
            }
            SelectionPill(
                label = groupingMode.label,
                selected = false,
                icon = Icons.Outlined.CalendarViewMonth,
                onClick = onCycleGroupingMode,
            )
            SelectionPill(
                label = layoutMode.label,
                selected = false,
                icon = Icons.Outlined.Dashboard,
                onClick = onCycleLayoutMode,
            )
            SelectionPill(
                label = pluralStringResource(R.plurals.grid_columns_label, columnCount, columnCount),
                selected = false,
                icon = Icons.Outlined.GridView,
                onClick = onCycleColumnCount,
            )
            SelectionPill(
                label = stringResource(R.string.gallery_trash),
                badgeText = trashCount.toString(),
                selected = false,
                icon = Icons.Outlined.Delete,
                onClick = onOpenTrash,
            )
        }
    }
}

@OptIn(ExperimentalFoundationApi::class)
@Composable
fun MediaGridTile(
    item: MediaItem,
    isSelected: Boolean,
    selectionMode: Boolean,
    onClick: () -> Unit,
    onLongClick: () -> Unit,
    modifier: Modifier = Modifier,
    tileAspectRatio: Float = 1f,
    showBadges: Boolean = true,
) {
    val context = LocalContext.current
    val tokens = PhotoStudioDesign.tokens
    val tileShape = RoundedCornerShape(tokens.gridTileRadius)
    val selectionScale by animateFloatAsState(
        targetValue = if (isSelected) 0.92f else 1f,
        animationSpec = tween(durationMillis = tokens.motionDuration(150)),
        label = "media_tile_scale",
    )
    val request = remember(item.contentUri) {
        ImageRequest.Builder(context)
            .data(item.contentUri)
            .size(360)
            .crossfade(false)
            .build()
    }

    Box(
        modifier = modifier
            .graphicsLayer {
                scaleX = selectionScale
                scaleY = selectionScale
            }
            .aspectRatio(tileAspectRatio)
            .clip(tileShape)
            .then(
                if (isSelected) {
                    Modifier.border(2.5.dp, MaterialTheme.colorScheme.primary, tileShape)
                } else {
                    Modifier
                },
            )
            .combinedClickable(
                onClick = onClick,
                onLongClick = onLongClick,
            ),
    ) {
        AsyncImage(
            model = request,
            contentDescription = item.displayName,
            contentScale = ContentScale.Crop,
            modifier = Modifier.fillMaxSize(),
        )

        if (showBadges) {
            if (item.mediaType == MediaType.VIDEO) {
                Row(
                    modifier = Modifier
                        .align(Alignment.BottomEnd)
                        .padding(4.dp)
                        .background(Color.Black.copy(alpha = 0.78f), RoundedCornerShape(6.dp))
                        .padding(horizontal = 5.dp, vertical = 2.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(2.dp),
                ) {
                    Icon(
                        imageVector = Icons.Outlined.PlayCircle,
                        contentDescription = null,
                        tint = Color.White,
                        modifier = Modifier.size(12.dp),
                    )
                    Text(
                        text = formatDuration(item.durationMs),
                        color = Color.White,
                        style = MaterialTheme.typography.labelSmall,
                    )
                }
            } else if (item.mediaType == MediaType.GIF || item.mediaType == MediaType.RAW || item.mediaType == MediaType.MOTION_PHOTO) {
                val badgeText = when (item.mediaType) {
                    MediaType.GIF -> "GIF"
                    MediaType.RAW -> "RAW"
                    MediaType.MOTION_PHOTO -> "MOTION"
                    else -> ""
                }
                Text(
                    text = badgeText,
                    color = Color.White,
                    style = MaterialTheme.typography.labelSmall,
                    modifier = Modifier
                        .align(Alignment.BottomEnd)
                        .padding(4.dp)
                        .background(Color.Black.copy(alpha = 0.78f), RoundedCornerShape(6.dp))
                        .padding(horizontal = 5.dp, vertical = 2.dp),
                )
            }

            if (item.isFavorite) {
                Icon(
                    imageVector = Icons.Outlined.Favorite,
                    contentDescription = null,
                    tint = Color(0xFFFF6B6B),
                    modifier = Modifier
                        .align(Alignment.BottomStart)
                        .padding(4.dp)
                        .size(15.dp),
                )
            }
        }

        if (selectionMode) {
            Box(
                modifier = Modifier
                    .align(Alignment.TopEnd)
                    .padding(4.dp)
                    .size(22.dp)
                    .background(
                        if (isSelected) MaterialTheme.colorScheme.primary else Color.Black.copy(alpha = 0.68f),
                        CircleShape,
                    ),
                contentAlignment = Alignment.Center,
            ) {
                if (isSelected) {
                    Icon(
                        imageVector = Icons.Outlined.CheckCircle,
                        contentDescription = null,
                        tint = MaterialTheme.colorScheme.onPrimary,
                        modifier = Modifier.size(18.dp),
                    )
                }
            }
        }
    }
}

@Composable
fun MultiSelectActionBar(
    selectedCount: Int,
    onClearSelection: () -> Unit,
    onSelectAll: () -> Unit,
    onShare: () -> Unit,
    onFavorite: () -> Unit,
    onAddToAlbum: () -> Unit,
    onCopyMove: () -> Unit,
    onTrash: () -> Unit,
    modifier: Modifier = Modifier,
    onLockInVault: () -> Unit = {},
    onHideSelected: () -> Unit = {},
    onUploadSelectedToPc: (() -> Unit)? = null,
    onCompare: (() -> Unit)? = null,
) {
    GlassToolbar(
        modifier = modifier.padding(horizontal = 10.dp, vertical = 6.dp),
        contentPadding = PaddingValues(horizontal = 6.dp, vertical = 4.dp),
    ) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .horizontalScroll(rememberScrollState()),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            IconButton(onClick = onClearSelection) {
                Icon(Icons.Outlined.Close, contentDescription = stringResource(R.string.dialog_cancel))
            }
            Text(
                text = pluralStringResource(R.plurals.selected_count_format, selectedCount, selectedCount),
                style = MaterialTheme.typography.titleSmall,
                color = MaterialTheme.colorScheme.primary,
                fontWeight = FontWeight.Bold,
                modifier = Modifier.padding(end = 4.dp),
            )
            IconButton(onClick = onSelectAll) {
                Icon(Icons.Outlined.SelectAll, contentDescription = stringResource(R.string.gallery_select_all))
            }
            if (selectedCount == 2 && onCompare != null) {
                IconButton(onClick = onCompare) {
                    Icon(Icons.Outlined.Compare, contentDescription = stringResource(R.string.viewer_compare))
                }
            }
            if (onUploadSelectedToPc != null) {
                IconButton(onClick = onUploadSelectedToPc) {
                    Icon(Icons.Outlined.CloudUpload, contentDescription = stringResource(R.string.viewer_upload_pc))
                }
            }
            IconButton(onClick = onLockInVault) {
                Icon(Icons.Outlined.Lock, contentDescription = stringResource(R.string.viewer_lock_vault))
            }
            IconButton(onClick = onHideSelected) {
                Icon(Icons.Outlined.VisibilityOff, contentDescription = stringResource(R.string.albums_hide))
            }
            IconButton(onClick = onShare) {
                Icon(Icons.Outlined.Share, contentDescription = stringResource(R.string.viewer_share))
            }
            IconButton(onClick = onFavorite) {
                Icon(Icons.Outlined.FavoriteBorder, contentDescription = stringResource(R.string.viewer_favorite))
            }
            IconButton(onClick = onAddToAlbum) {
                Icon(Icons.Outlined.CollectionsBookmark, contentDescription = stringResource(R.string.viewer_add_to_album))
            }
            IconButton(onClick = onCopyMove) {
                Icon(Icons.Outlined.Folder, contentDescription = stringResource(R.string.viewer_copy_move))
            }
            IconButton(onClick = onTrash) {
                Icon(Icons.Outlined.Delete, contentDescription = stringResource(R.string.viewer_trash))
            }
        }
    }
}

@Composable
fun CreateAlbumDialog(
    onDismiss: () -> Unit,
    onCreate: (String) -> Unit,
) {
    var name by rememberSaveable { mutableStateOf("") }
    GlassDialog(onDismissRequest = onDismiss) {
        Text(
            text = stringResource(R.string.albums_new),
            style = MaterialTheme.typography.titleLarge,
            fontWeight = FontWeight.SemiBold,
        )
        OutlinedTextField(
            value = name,
            onValueChange = { name = it },
            singleLine = true,
            label = { Text(stringResource(R.string.album_name_hint)) },
            modifier = Modifier.fillMaxWidth(),
        )
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.End,
            verticalAlignment = Alignment.CenterVertically,
        ) {
            TextButton(onClick = onDismiss) {
                Text(stringResource(R.string.dialog_cancel))
            }
            Spacer(Modifier.width(8.dp))
            PhotoStudioPrimaryButton(
                text = stringResource(R.string.dialog_create),
                onClick = { onCreate(name) },
                enabled = name.isNotBlank(),
            )
        }
    }
}

@Composable
fun PickAlbumDialog(
    albums: List<LogicalAlbum>,
    onDismiss: () -> Unit,
    onSelectAlbum: (String) -> Unit,
    onCreateNewAlbum: (String) -> Unit,
) {
    var showCreate by remember { mutableStateOf(false) }
    if (showCreate) {
        CreateAlbumDialog(
            onDismiss = { showCreate = false },
            onCreate = { name ->
                showCreate = false
                onCreateNewAlbum(name)
            },
        )
        return
    }

    GlassDialog(onDismissRequest = onDismiss) {
        Text(
            text = stringResource(R.string.viewer_add_to_album),
            style = MaterialTheme.typography.titleLarge,
            fontWeight = FontWeight.SemiBold,
        )
        if (albums.isEmpty()) {
            Text(stringResource(R.string.albums_empty))
        } else {
            LazyColumn(
                verticalArrangement = Arrangement.spacedBy(8.dp),
                modifier = Modifier.height(260.dp),
            ) {
                items(albums, key = { it.id }) { album ->
                    GlassCard(
                        onClick = { onSelectAlbum(album.id) },
                        contentPadding = PaddingValues(12.dp),
                        modifier = Modifier.fillMaxWidth(),
                    ) {
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.SpaceBetween,
                        ) {
                            Text(album.name, fontWeight = FontWeight.Medium)
                            Text(
                                pluralStringResource(R.plurals.items_count_format, album.itemCount, album.itemCount),
                                style = MaterialTheme.typography.bodySmall,
                                color = MaterialTheme.colorScheme.onSurfaceVariant,
                            )
                        }
                    }
                }
            }
        }
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.End,
            verticalAlignment = Alignment.CenterVertically,
        ) {
            TextButton(onClick = onDismiss) {
                Text(stringResource(R.string.dialog_cancel))
            }
            Spacer(Modifier.width(8.dp))
            PhotoStudioTonalButton(
                text = stringResource(R.string.albums_new),
                onClick = { showCreate = true },
            )
        }
    }
}

@Composable
fun RenameMediaDialog(
    initialName: String,
    onDismiss: () -> Unit,
    onConfirm: (String) -> Unit,
) {
    var name by rememberSaveable(initialName) { mutableStateOf(initialName) }
    GlassDialog(onDismissRequest = onDismiss) {
        Text(
            text = stringResource(R.string.rename_title),
            style = MaterialTheme.typography.titleLarge,
            fontWeight = FontWeight.SemiBold,
        )
        OutlinedTextField(
            value = name,
            onValueChange = { name = it },
            singleLine = true,
            label = { Text(stringResource(R.string.rename_hint)) },
            modifier = Modifier.fillMaxWidth(),
        )
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.End,
            verticalAlignment = Alignment.CenterVertically,
        ) {
            TextButton(onClick = onDismiss) {
                Text(stringResource(R.string.dialog_cancel))
            }
            Spacer(Modifier.width(8.dp))
            PhotoStudioPrimaryButton(
                text = stringResource(R.string.dialog_confirm),
                onClick = { onConfirm(name) },
                enabled = name.isNotBlank(),
            )
        }
    }
}

@Composable
fun CopyMoveFolderDialog(
    onDismiss: () -> Unit,
    onCopy: (String) -> Unit,
    onMove: (String) -> Unit,
) {
    var folderPath by rememberSaveable { mutableStateOf("Pictures/PhotoStudio") }
    GlassDialog(onDismissRequest = onDismiss) {
        Text(
            text = stringResource(R.string.copy_move_title),
            style = MaterialTheme.typography.titleLarge,
            fontWeight = FontWeight.SemiBold,
        )
        OutlinedTextField(
            value = folderPath,
            onValueChange = { folderPath = it },
            singleLine = true,
            label = { Text(stringResource(R.string.copy_move_folder_hint)) },
            modifier = Modifier.fillMaxWidth(),
        )
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.End,
            verticalAlignment = Alignment.CenterVertically,
        ) {
            TextButton(onClick = onDismiss) {
                Text(stringResource(R.string.dialog_cancel))
            }
            Spacer(Modifier.width(6.dp))
            PhotoStudioTonalButton(
                text = stringResource(R.string.action_copy),
                onClick = { onCopy(folderPath) },
                enabled = folderPath.isNotBlank(),
            )
            Spacer(Modifier.width(6.dp))
            PhotoStudioPrimaryButton(
                text = stringResource(R.string.action_move),
                onClick = { onMove(folderPath) },
                enabled = folderPath.isNotBlank(),
            )
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class, ExperimentalLayoutApi::class)
@Composable
fun TrashManagementSheet(
    trashedItems: List<MediaItem>,
    retentionDays: Int,
    onRetentionDaysChanged: (Int) -> Unit,
    onPurgeExpired: () -> Unit,
    onDismiss: () -> Unit,
    onRestore: (List<Long>) -> Unit,
    onDeleteForever: (List<Long>) -> Unit,
) {
    GlassBottomSheet(onDismissRequest = onDismiss) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 16.dp, vertical = 8.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Text(
                    text = "${stringResource(R.string.trash_title)} (${trashedItems.size})",
                    style = MaterialTheme.typography.titleLarge,
                    fontWeight = FontWeight.SemiBold,
                )
                if (trashedItems.isNotEmpty()) {
                    TextButton(onClick = { onDeleteForever(trashedItems.mapNotNull { it.id.toLongOrNull() }) }) {
                        Text(stringResource(R.string.trash_empty_action), color = MaterialTheme.colorScheme.error)
                    }
                }
            }

            FlowRow(
                horizontalArrangement = Arrangement.spacedBy(8.dp),
                verticalArrangement = Arrangement.spacedBy(6.dp),
            ) {
                listOf(7, 15, 30, 60).forEach { days ->
                    SelectionPill(
                        label = pluralStringResource(R.plurals.trash_retention_label, days, days),
                        selected = retentionDays == days,
                        onClick = { onRetentionDaysChanged(days) },
                    )
                }
                if (trashedItems.isNotEmpty()) {
                    AssistChip(
                        onClick = onPurgeExpired,
                        label = { Text(stringResource(R.string.trash_purge_expired)) },
                    )
                }
            }

            if (trashedItems.isEmpty()) {
                Text(
                    text = stringResource(R.string.trash_empty_state),
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    modifier = Modifier.padding(vertical = 24.dp),
                )
            } else {
                LazyColumn(
                    verticalArrangement = Arrangement.spacedBy(8.dp),
                    modifier = Modifier.height(340.dp),
                ) {
                    items(trashedItems, key = { it.id }) { item ->
                        GlassCard(
                            isSecondary = true,
                            contentPadding = PaddingValues(10.dp),
                            modifier = Modifier.fillMaxWidth(),
                        ) {
                            Row(
                                modifier = Modifier.fillMaxWidth(),
                                verticalAlignment = Alignment.CenterVertically,
                                horizontalArrangement = Arrangement.spacedBy(10.dp),
                            ) {
                                AsyncImage(
                                    model = item.contentUri,
                                    contentDescription = item.displayName,
                                    contentScale = ContentScale.Crop,
                                    modifier = Modifier
                                        .size(52.dp)
                                        .clip(RoundedCornerShape(8.dp)),
                                )
                                Column(modifier = Modifier.weight(1f)) {
                                    Text(item.displayName, maxLines = 1, overflow = TextOverflow.Ellipsis)
                                    Text(
                                        formatBytes(item.sizeBytes),
                                        style = MaterialTheme.typography.bodySmall,
                                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                                    )
                                }
                                IconButton(onClick = { item.id.toLongOrNull()?.let { onRestore(listOf(it)) } }) {
                                    Icon(Icons.Outlined.RestoreFromTrash, contentDescription = stringResource(R.string.trash_restore))
                                }
                                IconButton(onClick = { item.id.toLongOrNull()?.let { onDeleteForever(listOf(it)) } }) {
                                    Icon(
                                        Icons.Outlined.DeleteForever,
                                        contentDescription = stringResource(R.string.trash_delete_forever),
                                        tint = MaterialTheme.colorScheme.error,
                                    )
                                }
                            }
                        }
                    }
                }
            }
            Spacer(modifier = Modifier.height(16.dp))
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun ExifInfoBottomSheet(
    metadata: MediaExifMetadata,
    onDismiss: () -> Unit,
) {
    GlassBottomSheet(onDismissRequest = onDismiss) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 20.dp, vertical = 12.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            Text(
                text = stringResource(R.string.exif_title),
                style = MaterialTheme.typography.titleLarge,
                fontWeight = FontWeight.SemiBold,
            )
            ExifRow("File", metadata.displayName)
            ExifRow("Type", metadata.mimeType)
            ExifRow("Size", formatBytes(metadata.sizeBytes))
            if (metadata.width > 0 && metadata.height > 0) {
                ExifRow("Resolution", "${metadata.width} × ${metadata.height}")
            }
            if (metadata.durationMs > 0L) {
                ExifRow("Duration", formatDuration(metadata.durationMs))
            }
            ExifRow("Date Taken", DateFormat.getDateTimeInstance().format(Date(metadata.dateTakenMs)))
            metadata.relativePath?.let { ExifRow("Folder", it) }
            val camera = listOfNotNull(metadata.cameraMake, metadata.cameraModel).joinToString(" ")
            if (camera.isNotBlank()) ExifRow("Camera", camera)
            val lensInfo = listOfNotNull(metadata.aperture, metadata.exposureTime, metadata.iso, metadata.focalLength)
                .joinToString(" • ")
            if (lensInfo.isNotBlank()) ExifRow("Exposure", lensInfo)
            if (metadata.latitude != null && metadata.longitude != null) {
                ExifRow(
                    "GPS",
                    String.format(Locale.US, "%.5f, %.5f", metadata.latitude, metadata.longitude),
                )
            }
            Spacer(modifier = Modifier.height(16.dp))
        }
    }
}

@Composable
private fun ExifRow(label: String, value: String) {
    Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.SpaceBetween,
    ) {
        Text(label, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
        Spacer(modifier = Modifier.width(12.dp))
        Text(value, style = MaterialTheme.typography.bodySmall, fontWeight = FontWeight.Medium)
    }
}

@Composable
private fun filterLabel(kind: MediaFilterKind): String = when (kind) {
    MediaFilterKind.ALL -> stringResource(R.string.filter_all)
    MediaFilterKind.PHOTOS -> stringResource(R.string.filter_photos)
    MediaFilterKind.VIDEOS -> stringResource(R.string.filter_videos)
    MediaFilterKind.FAVORITES -> stringResource(R.string.filter_favorites)
    MediaFilterKind.RAW -> stringResource(R.string.filter_raw)
    MediaFilterKind.GIFS -> stringResource(R.string.filter_gifs)
}

@Composable
private fun sortLabel(order: GallerySortOrder): String = when (order) {
    GallerySortOrder.DATE_TAKEN_DESC -> stringResource(R.string.sort_date_desc)
    GallerySortOrder.DATE_TAKEN_ASC -> stringResource(R.string.sort_date_asc)
    GallerySortOrder.DATE_MODIFIED_DESC -> stringResource(R.string.sort_modified_desc)
    GallerySortOrder.NAME_ASC -> stringResource(R.string.sort_name_asc)
    GallerySortOrder.SIZE_DESC -> stringResource(R.string.sort_size_desc)
}

fun formatDuration(durationMs: Long): String {
    val totalSeconds = (durationMs / 1000L).coerceAtLeast(0L)
    val mins = totalSeconds / 60L
    val secs = totalSeconds % 60L
    val hours = mins / 60L
    return if (hours > 0L) {
        String.format(Locale.US, "%d:%02d:%02d", hours, mins % 60L, secs)
    } else {
        String.format(Locale.US, "%d:%02d", mins, secs)
    }
}

fun formatBytes(bytes: Long): String {
    if (bytes < 1024L) return "$bytes B"
    val kb = bytes / 1024.0
    if (kb < 1024.0) return String.format(Locale.US, "%.1f KB", kb)
    val mb = kb / 1024.0
    if (mb < 1024.0) return String.format(Locale.US, "%.1f MB", mb)
    return String.format(Locale.US, "%.2f GB", mb / 1024.0)
}
