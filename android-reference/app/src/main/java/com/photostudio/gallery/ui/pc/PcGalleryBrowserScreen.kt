package com.photostudio.gallery.ui.pc

import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.GridItemSpan
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.itemsIndexed
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Add
import androidx.compose.material.icons.outlined.CheckCircle
import androidx.compose.material.icons.outlined.Close
import androidx.compose.material.icons.outlined.Collections
import androidx.compose.material.icons.outlined.Computer
import androidx.compose.material.icons.outlined.DeleteOutline
import androidx.compose.material.icons.outlined.DriveFileRenameOutline
import androidx.compose.material.icons.outlined.Folder
import androidx.compose.material.icons.outlined.MovieCreation
import androidx.compose.material.icons.outlined.PhotoLibrary
import androidx.compose.material.icons.outlined.PlayCircle
import androidx.compose.material.icons.outlined.Refresh
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.AssistChip
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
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
import com.photostudio.core.model.NavDestination
import com.photostudio.core.model.RemoteAlbumDto
import com.photostudio.core.model.RemoteMediaItem
import com.photostudio.core.network.ContractUrls
import com.photostudio.gallery.R
import com.photostudio.gallery.ui.designsystem.PhotoStudioCard
import com.photostudio.gallery.ui.designsystem.PhotoStudioEmptyState
import com.photostudio.gallery.ui.designsystem.PhotoStudioPrimaryButton
import com.photostudio.gallery.ui.designsystem.PhotoStudioSearchBar
import com.photostudio.gallery.ui.designsystem.PhotoStudioSectionHeader
import com.photostudio.gallery.ui.designsystem.PhotoStudioStatusBadge
import com.photostudio.gallery.ui.theme.PhotoStudioDesign

@Composable
fun PcScopeContent(
    destination: NavDestination,
    uiState: DesktopConnectionUiState,
    columnCount: Int,
    onNavigateToPairing: () -> Unit,
    onRefresh: () -> Unit,
    onFilterChanged: (RemoteMediaFilter) -> Unit,
    onSearchChanged: (String) -> Unit,
    onClearFolderFilter: () -> Unit,
    onClearAlbumFilter: () -> Unit,
    onSelectFolder: (String) -> Unit,
    onSelectAlbum: (RemoteAlbumDto) -> Unit,
    onLoadMore: () -> Unit,
    onOpenRemoteViewer: (Int) -> Unit,
    onCreateOrRenameAlbum: (name: String, albumId: Long?) -> Unit,
    onMoveToTrash: (List<Long>) -> Unit = {},
    onOpenV2p: (RemoteMediaItem) -> Unit = {},
    modifier: Modifier = Modifier,
) {
    val session = uiState.pairedSession
    if (session == null) {
        Box(modifier = modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
            PhotoStudioEmptyState(
                icon = Icons.Outlined.Computer,
                title = "Ubuntu PC Library",
                body = stringResource(R.string.pc_scope_requires_pairing),
                actionLabel = stringResource(R.string.pc_go_to_pairing),
                onAction = onNavigateToPairing,
            )
        }
        return
    }

    when (destination) {
        NavDestination.GALLERY -> PcRemoteTimelineGrid(
            baseUrl = session.baseUrl,
            uiState = uiState,
            columnCount = columnCount,
            onRefresh = onRefresh,
            onFilterChanged = onFilterChanged,
            onSearchChanged = onSearchChanged,
            onClearFolderFilter = onClearFolderFilter,
            onClearAlbumFilter = onClearAlbumFilter,
            onLoadMore = onLoadMore,
            onOpenViewer = onOpenRemoteViewer,
            onMoveToTrash = onMoveToTrash,
            onOpenV2p = onOpenV2p,
            modifier = modifier,
        )

        NavDestination.ALBUMS -> PcRemoteAlbumsList(
            baseUrl = session.baseUrl,
            uiState = uiState,
            onSelectAlbum = onSelectAlbum,
            onCreateOrRenameAlbum = onCreateOrRenameAlbum,
            modifier = modifier,
        )

        NavDestination.FOLDERS -> PcRemoteFoldersList(
            uiState = uiState,
            onSelectFolder = onSelectFolder,
            modifier = modifier,
        )

        else -> Unit
    }
}

@Composable
private fun PcRemoteTimelineGrid(
    baseUrl: String,
    uiState: DesktopConnectionUiState,
    columnCount: Int,
    onRefresh: () -> Unit,
    onFilterChanged: (RemoteMediaFilter) -> Unit,
    onSearchChanged: (String) -> Unit,
    onClearFolderFilter: () -> Unit,
    onClearAlbumFilter: () -> Unit,
    onLoadMore: () -> Unit,
    onOpenViewer: (Int) -> Unit,
    onMoveToTrash: (List<Long>) -> Unit,
    onOpenV2p: (RemoteMediaItem) -> Unit,
    modifier: Modifier = Modifier,
) {
    val tokens = PhotoStudioDesign.tokens
    var selectedIds by remember { mutableStateOf(emptySet<Long>()) }
    var showTrashConfirm by remember { mutableStateOf(false) }
    val canManageAlbums = uiState.pairedSession?.permissions?.get("manage_albums") == true
    val supportsV2p = uiState.capabilities?.supportsVideoToPicture == true

    if (showTrashConfirm && selectedIds.isNotEmpty()) {
        AlertDialog(
            onDismissRequest = { showTrashConfirm = false },
            title = { Text("Move to PC Trash?") },
            text = { Text("Move ${selectedIds.size} selected item(s) to non-destructive PC Trash? Originals can be restored from PC Operations.") },
            confirmButton = {
                Button(
                    onClick = {
                        onMoveToTrash(selectedIds.toList())
                        selectedIds = emptySet()
                        showTrashConfirm = false
                    },
                ) {
                    Text("Move to Trash")
                }
            },
            dismissButton = {
                TextButton(onClick = { showTrashConfirm = false }) {
                    Text("Cancel")
                }
            },
        )
    }

    Column(modifier = modifier) {
        if (selectedIds.isNotEmpty()) {
            val selectedItems = uiState.remoteMediaItems.filter { it.id in selectedIds }
            val singleVideo = selectedItems.singleOrNull()?.takeIf { it.kind.equals("video", ignoreCase = true) }
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .background(MaterialTheme.colorScheme.surfaceVariant)
                    .padding(horizontal = 12.dp, vertical = 6.dp),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Text("${selectedIds.size} selected", style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.SemiBold)
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
                    if (supportsV2p && singleVideo != null) {
                        OutlinedButton(
                            onClick = {
                                onOpenV2p(singleVideo)
                                selectedIds = emptySet()
                            },
                        ) {
                            Icon(Icons.Outlined.MovieCreation, contentDescription = null, modifier = Modifier.size(16.dp))
                            Spacer(Modifier.width(4.dp))
                            Text("V2P")
                        }
                    }
                    if (canManageAlbums) {
                        OutlinedButton(onClick = { showTrashConfirm = true }) {
                            Icon(Icons.Outlined.DeleteOutline, contentDescription = null, modifier = Modifier.size(16.dp))
                            Spacer(Modifier.width(4.dp))
                            Text("PC Trash")
                        }
                    }
                    IconButton(onClick = { selectedIds = emptySet() }) {
                        Icon(Icons.Outlined.Close, contentDescription = "Clear selection")
                    }
                }
            }
        }
        uiState.activeDownloadLabel?.let { dl ->
            LinearProgressIndicator(modifier = Modifier.fillMaxWidth())
            Text(
                text = dl,
                style = MaterialTheme.typography.labelSmall,
                modifier = Modifier.padding(horizontal = tokens.screenPadding, vertical = 4.dp),
            )
        }

        Column(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = tokens.screenPadding, vertical = 8.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            Row(
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                PhotoStudioSearchBar(
                    query = uiState.remoteSearchQuery,
                    onQueryChange = onSearchChanged,
                    placeholder = stringResource(R.string.gallery_search_hint),
                    modifier = Modifier.weight(1f),
                )
                IconButton(onClick = onRefresh) {
                    if (uiState.isLoadingRemoteMedia) {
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
                FilterChip(
                    selected = uiState.remoteFilter == RemoteMediaFilter.ALL,
                    onClick = { onFilterChanged(RemoteMediaFilter.ALL) },
                    label = { Text(stringResource(R.string.filter_all)) },
                )
                FilterChip(
                    selected = uiState.remoteFilter == RemoteMediaFilter.PHOTOS,
                    onClick = { onFilterChanged(RemoteMediaFilter.PHOTOS) },
                    label = { Text(stringResource(R.string.filter_photos)) },
                )
                FilterChip(
                    selected = uiState.remoteFilter == RemoteMediaFilter.VIDEOS,
                    onClick = { onFilterChanged(RemoteMediaFilter.VIDEOS) },
                    label = { Text(stringResource(R.string.filter_videos)) },
                )
                FilterChip(
                    selected = uiState.remoteFilter == RemoteMediaFilter.FAVOURITES,
                    onClick = { onFilterChanged(RemoteMediaFilter.FAVOURITES) },
                    label = { Text(stringResource(R.string.filter_favorites)) },
                )
                uiState.selectedRemoteFolderPath?.let { folderPath ->
                    AssistChip(
                        onClick = onClearFolderFilter,
                        label = { Text(folderPath.substringAfterLast('/')) },
                        trailingIcon = { Icon(Icons.Outlined.Close, contentDescription = null, modifier = Modifier.size(16.dp)) },
                    )
                }
                uiState.selectedRemoteAlbumName?.let { albumName ->
                    AssistChip(
                        onClick = onClearAlbumFilter,
                        label = { Text("Album: $albumName") },
                        trailingIcon = { Icon(Icons.Outlined.Close, contentDescription = null, modifier = Modifier.size(16.dp)) },
                    )
                }
            }
        }

        if (uiState.remoteMediaItems.isEmpty() && !uiState.isLoadingRemoteMedia) {
            Box(modifier = Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
                PhotoStudioEmptyState(
                    icon = Icons.Outlined.PhotoLibrary,
                    title = stringResource(R.string.gallery_empty_title),
                    body = uiState.errorMessage ?: "No matching items found in Ubuntu library.",
                    actionLabel = stringResource(R.string.gallery_refresh),
                    onAction = onRefresh,
                )
            }
        } else {
            LazyVerticalGrid(
                columns = GridCells.Fixed(columnCount.coerceIn(2, 6)),
                contentPadding = PaddingValues(tokens.gridGap),
                horizontalArrangement = Arrangement.spacedBy(tokens.gridGap),
                verticalArrangement = Arrangement.spacedBy(tokens.gridGap),
                modifier = Modifier.fillMaxSize(),
            ) {
                itemsIndexed(
                    items = uiState.remoteMediaItems,
                    key = { _, item -> item.id },
                ) { index, item ->
                    val isSelected = item.id in selectedIds
                    RemoteMediaGridTile(
                        baseUrl = baseUrl,
                        item = item,
                        selected = isSelected,
                        onClick = {
                            if (selectedIds.isNotEmpty()) {
                                selectedIds = if (isSelected) selectedIds - item.id else selectedIds + item.id
                            } else {
                                onOpenViewer(index)
                            }
                        },
                        onLongClick = {
                            selectedIds = if (isSelected) selectedIds - item.id else selectedIds + item.id
                        },
                    )
                }

                if (uiState.hasMoreRemoteMedia) {
                    item(span = { GridItemSpan(maxLineSpan) }) {
                        Box(
                            modifier = Modifier
                                .fillMaxWidth()
                                .padding(12.dp),
                            contentAlignment = Alignment.Center,
                        ) {
                            OutlinedButton(
                                onClick = onLoadMore,
                                enabled = !uiState.isLoadingRemoteMedia,
                            ) {
                                Text(stringResource(R.string.pc_load_more))
                            }
                        }
                    }
                }
            }
        }
    }
}

@OptIn(ExperimentalFoundationApi::class)
@Composable
private fun RemoteMediaGridTile(
    baseUrl: String,
    item: RemoteMediaItem,
    selected: Boolean = false,
    onClick: () -> Unit,
    onLongClick: () -> Unit = {},
) {
    val tokens = PhotoStudioDesign.tokens
    val context = LocalContext.current
    val thumbUrl = ContractUrls.thumbnailUrl(baseUrl, item.id)
    val request = remember(thumbUrl) {
        ImageRequest.Builder(context)
            .data(thumbUrl)
            .crossfade(false)
            .build()
    }
    Box(
        modifier = Modifier
            .aspectRatio(1f)
            .clip(RoundedCornerShape(tokens.gridTileRadius))
            .background(MaterialTheme.colorScheme.surfaceVariant)
            .then(
                if (selected) {
                    Modifier.border(2.dp, MaterialTheme.colorScheme.primary, RoundedCornerShape(tokens.gridTileRadius))
                } else {
                    Modifier
                },
            )
            .combinedClickable(onClick = onClick, onLongClick = onLongClick),
    ) {
        AsyncImage(
            model = request,
            contentDescription = item.path,
            contentScale = ContentScale.Crop,
            modifier = Modifier.fillMaxSize(),
        )
        Text(
            text = stringResource(R.string.library_pc),
            color = Color.White,
            style = MaterialTheme.typography.labelSmall,
            modifier = Modifier
                .align(Alignment.TopStart)
                .padding(4.dp)
                .background(Color.Black.copy(alpha = 0.78f), RoundedCornerShape(4.dp))
                .padding(horizontal = 4.dp, vertical = 1.dp),
        )
        if (selected) {
            Icon(
                imageVector = Icons.Outlined.CheckCircle,
                contentDescription = "Selected",
                tint = MaterialTheme.colorScheme.primary,
                modifier = Modifier
                    .align(Alignment.TopEnd)
                    .padding(4.dp)
                    .size(22.dp),
            )
        }
        if (item.kind.equals("video", ignoreCase = true)) {
            Icon(
                imageVector = Icons.Outlined.PlayCircle,
                contentDescription = null,
                tint = Color.White,
                modifier = Modifier
                    .align(Alignment.Center)
                    .size(28.dp),
            )
        }
    }
}

@Composable
private fun PcRemoteAlbumsList(
    baseUrl: String,
    uiState: DesktopConnectionUiState,
    onSelectAlbum: (RemoteAlbumDto) -> Unit,
    onCreateOrRenameAlbum: (name: String, albumId: Long?) -> Unit,
    modifier: Modifier = Modifier,
) {
    val tokens = PhotoStudioDesign.tokens
    var showCreateDialog by rememberSaveable { mutableStateOf(false) }
    var renameTarget by remember { mutableStateOf<RemoteAlbumDto?>(null) }

    Column(
        modifier = modifier
            .padding(tokens.screenPadding)
            .navigationBarsPadding(),
        verticalArrangement = Arrangement.spacedBy(tokens.sectionGap),
    ) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Text(
                text = stringResource(R.string.nav_albums),
                style = MaterialTheme.typography.headlineSmall,
                fontWeight = FontWeight.SemiBold,
            )
            PhotoStudioPrimaryButton(
                text = stringResource(R.string.albums_new),
                icon = Icons.Outlined.Add,
                onClick = { showCreateDialog = true },
            )
        }

        if (uiState.capabilities?.supports("album_item_mutation") != true) {
            PhotoStudioCard(
                contentPadding = PaddingValues(12.dp),
                modifier = Modifier.fillMaxWidth(),
            ) {
                Row(
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    PhotoStudioStatusBadge(label = "Read-only Items", color = tokens.status.info)
                    Text(
                        text = stringResource(R.string.pc_capability_planned_album_items),
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
            }
        }

        if (uiState.remoteAlbums.isEmpty()) {
            Box(modifier = Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
                PhotoStudioEmptyState(
                    icon = Icons.Outlined.Collections,
                    title = "No PC Albums Yet",
                    body = "Create an album on your Ubuntu controller to organize remote media.",
                    actionLabel = stringResource(R.string.albums_new),
                    onAction = { showCreateDialog = true },
                )
            }
        } else {
            LazyColumn(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                items(uiState.remoteAlbums, key = { it.id }) { album ->
                    PhotoStudioCard(
                        onClick = { onSelectAlbum(album) },
                        contentPadding = PaddingValues(12.dp),
                        modifier = Modifier.fillMaxWidth(),
                    ) {
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.spacedBy(12.dp),
                        ) {
                            val coverId = album.coverMediaId
                            if (coverId != null) {
                                AsyncImage(
                                    model = ContractUrls.thumbnailUrl(baseUrl, coverId),
                                    contentDescription = album.name,
                                    contentScale = ContentScale.Crop,
                                    modifier = Modifier
                                        .size(56.dp)
                                        .clip(RoundedCornerShape(tokens.chipCornerRadius)),
                                )
                            } else {
                                Box(
                                    modifier = Modifier
                                        .size(56.dp)
                                        .clip(RoundedCornerShape(tokens.chipCornerRadius))
                                        .background(MaterialTheme.colorScheme.surfaceVariant),
                                    contentAlignment = Alignment.Center,
                                ) {
                                    Icon(Icons.Outlined.Collections, contentDescription = null)
                                }
                            }
                            Column(modifier = Modifier.weight(1f)) {
                                Text(
                                    text = album.name,
                                    style = MaterialTheme.typography.titleMedium,
                                    maxLines = 1,
                                    overflow = TextOverflow.Ellipsis,
                                )
                                Text(
                                    text = pluralStringResource(R.plurals.items_count_format, album.itemCount, album.itemCount),
                                    style = MaterialTheme.typography.bodySmall,
                                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                                )
                            }
                            IconButton(onClick = { renameTarget = album }) {
                                Icon(Icons.Outlined.DriveFileRenameOutline, contentDescription = stringResource(R.string.pc_rename_album))
                            }
                        }
                    }
                }
            }
        }
    }

    if (showCreateDialog) {
        AlbumNameInputDialog(
            title = stringResource(R.string.albums_new),
            initialName = "",
            onDismiss = { showCreateDialog = false },
            onConfirm = { name ->
                onCreateOrRenameAlbum(name, null)
                showCreateDialog = false
            },
        )
    }

    renameTarget?.let { target ->
        AlbumNameInputDialog(
            title = stringResource(R.string.pc_rename_album),
            initialName = target.name,
            onDismiss = { renameTarget = null },
            onConfirm = { name ->
                onCreateOrRenameAlbum(name, target.id)
                renameTarget = null
            },
        )
    }
}

@Composable
private fun PcRemoteFoldersList(
    uiState: DesktopConnectionUiState,
    onSelectFolder: (String) -> Unit,
    modifier: Modifier = Modifier,
) {
    val tokens = PhotoStudioDesign.tokens
    Column(
        modifier = modifier
            .padding(tokens.screenPadding)
            .navigationBarsPadding(),
        verticalArrangement = Arrangement.spacedBy(tokens.sectionGap),
    ) {
        PhotoStudioSectionHeader(
            title = stringResource(R.string.nav_folders),
            subtitle = "Ubuntu library directory roots",
        )
        if (uiState.remoteFolders.isEmpty()) {
            Box(modifier = Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
                PhotoStudioEmptyState(
                    icon = Icons.Outlined.Folder,
                    title = "No PC Folders",
                    body = "No indexed folders were returned from the Ubuntu controller.",
                )
            }
        } else {
            LazyColumn(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                items(uiState.remoteFolders, key = { it.path }) { folder ->
                    PhotoStudioCard(
                        onClick = { onSelectFolder(folder.path) },
                        contentPadding = PaddingValues(14.dp),
                        modifier = Modifier.fillMaxWidth(),
                    ) {
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.spacedBy(12.dp),
                        ) {
                            Icon(Icons.Outlined.Folder, contentDescription = null, tint = MaterialTheme.colorScheme.primary)
                            Column(modifier = Modifier.weight(1f)) {
                                Text(folder.name, style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.Medium)
                                Text(
                                    text = folder.path,
                                    style = MaterialTheme.typography.bodySmall,
                                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                                    maxLines = 1,
                                    overflow = TextOverflow.Ellipsis,
                                )
                            }
                            Text(
                                text = pluralStringResource(R.plurals.items_count_format, folder.itemCount, folder.itemCount),
                                style = MaterialTheme.typography.labelMedium,
                            )
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun AlbumNameInputDialog(
    title: String,
    initialName: String,
    onDismiss: () -> Unit,
    onConfirm: (String) -> Unit,
) {
    var text by rememberSaveable(initialName) { mutableStateOf(initialName) }
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text(title) },
        text = {
            OutlinedTextField(
                value = text,
                onValueChange = { text = it },
                singleLine = true,
                label = { Text(stringResource(R.string.album_name_hint)) },
                modifier = Modifier.fillMaxWidth(),
            )
        },
        confirmButton = {
            Button(
                onClick = { if (text.isNotBlank()) onConfirm(text.trim()) },
                enabled = text.isNotBlank(),
            ) {
                Text(stringResource(R.string.dialog_confirm))
            }
        },
        dismissButton = {
            TextButton(onClick = onDismiss) {
                Text(stringResource(R.string.dialog_cancel))
            }
        },
    )
}
