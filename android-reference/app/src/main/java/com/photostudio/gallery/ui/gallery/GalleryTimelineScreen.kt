package com.photostudio.gallery.ui.gallery

import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.calculateZoom
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.GridItemSpan
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.rememberLazyGridState
import androidx.compose.foundation.lazy.staggeredgrid.LazyVerticalStaggeredGrid
import androidx.compose.foundation.lazy.staggeredgrid.StaggeredGridCells
import androidx.compose.foundation.lazy.staggeredgrid.StaggeredGridItemSpan
import androidx.compose.foundation.lazy.staggeredgrid.rememberLazyStaggeredGridState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.outlined.ArrowBack
import androidx.compose.material.icons.outlined.PhotoLibrary
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.derivedStateOf
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.paging.LoadState
import androidx.paging.compose.LazyPagingItems
import androidx.paging.compose.itemContentType
import androidx.paging.compose.itemKey
import com.photostudio.core.model.GalleryLayoutMode
import com.photostudio.core.model.GallerySortOrder
import com.photostudio.core.model.MediaFilterKind
import com.photostudio.core.model.MediaItem
import com.photostudio.core.model.TimelineGroupingMode
import com.photostudio.gallery.R
import com.photostudio.gallery.ui.designsystem.GlassPanel
import com.photostudio.gallery.ui.designsystem.PhotoStudioEmptyState
import com.photostudio.gallery.ui.designsystem.glassContainerColor
import com.photostudio.gallery.ui.theme.PhotoStudioDesign
import com.photostudio.gallery.ui.theme.accessibleAccentColor
import com.photostudio.gallery.ui.theme.compositeOver

@Composable
fun TimelineScreen(
    uiState: GalleryUiState,
    timelineItems: LazyPagingItems<TimelineUiEntry>,
    columnCount: Int,
    trashCount: Int,
    onRequestPermissions: () -> Unit,
    onSearchChanged: (String) -> Unit,
    onFilterSelected: (MediaFilterKind) -> Unit,
    onSortSelected: (GallerySortOrder) -> Unit,
    onColumnCountChanged: (Int) -> Unit,
    onOpenTrash: () -> Unit,
    onRefresh: () -> Unit,
    onClearBucketFilter: () -> Unit,
    onMediaClick: (MediaItem) -> Unit,
    onMediaLongClick: (MediaItem) -> Unit,
    modifier: Modifier = Modifier,
    layoutMode: GalleryLayoutMode = GalleryLayoutMode.TIMELINE_GRID,
    groupingMode: TimelineGroupingMode = TimelineGroupingMode.DAY,
    showMediaBadges: Boolean = true,
    onLayoutModeSelected: (GalleryLayoutMode) -> Unit = {},
    onGroupingModeSelected: (TimelineGroupingMode) -> Unit = {},
) {
    val todayLabel = stringResource(R.string.gallery_today)
    val yesterdayLabel = stringResource(R.string.gallery_yesterday)
    val selectionMode = uiState.selectedIds.isNotEmpty()
    val tokens = PhotoStudioDesign.tokens
    val gridGap = tokens.gridGap

    val effectiveColumns = when (layoutMode) {
        GalleryLayoutMode.COMPACT_GRID -> (columnCount + 1).coerceIn(3, 6)
        GalleryLayoutMode.TIMELINE_GRID, GalleryLayoutMode.MASONRY_STYLE -> columnCount.coerceIn(2, 6)
    }

    val pinchModifier = Modifier.pointerInput(columnCount) {
        awaitEachGesture {
            var cumulativeZoom = 1f
            while (true) {
                val event = awaitPointerEvent()
                val pressedCount = event.changes.count { it.pressed }
                if (pressedCount == 0) break
                if (pressedCount >= 2) {
                    val zoom = event.calculateZoom()
                    if (zoom != 1f) {
                        cumulativeZoom *= zoom
                        event.changes.forEach { it.consume() }
                        if (cumulativeZoom > 1.22f && columnCount > 2) {
                            onColumnCountChanged(columnCount - 1)
                            cumulativeZoom = 1f
                        } else if (cumulativeZoom < 0.82f && columnCount < 6) {
                            onColumnCountChanged(columnCount + 1)
                            cumulativeZoom = 1f
                        }
                    }
                }
            }
        }
    }

    Column(modifier = modifier.fillMaxSize()) {
        if (uiState.activeBucketName != null) {
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(horizontal = 8.dp, vertical = 4.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                IconButton(onClick = onClearBucketFilter) {
                    Icon(Icons.AutoMirrored.Outlined.ArrowBack, contentDescription = "Back")
                }
                Text(
                    text = uiState.activeBucketName,
                    style = MaterialTheme.typography.titleMedium,
                    fontWeight = FontWeight.SemiBold,
                )
            }
        }

        MediaPermissionCard(
            isPartialAccessOnly = uiState.hasPartialAccessOnly,
            hasAnyPermission = uiState.hasAnyMediaPermission,
            onRequestPermissions = onRequestPermissions,
        )

        GallerySearchAndFilterBar(
            searchQuery = uiState.filterQuery.searchQuery,
            onSearchChanged = onSearchChanged,
            filterKind = uiState.filterQuery.filterKind,
            onFilterSelected = onFilterSelected,
            sortOrder = uiState.filterQuery.sortOrder,
            onSortSelected = onSortSelected,
            columnCount = columnCount,
            onCycleColumnCount = {
                val next = if (columnCount >= 5) 2 else columnCount + 1
                onColumnCountChanged(next)
            },
            layoutMode = layoutMode,
            onCycleLayoutMode = {
                val entries = GalleryLayoutMode.entries
                val next = entries[(entries.indexOf(layoutMode) + 1) % entries.size]
                onLayoutModeSelected(next)
            },
            groupingMode = groupingMode,
            onCycleGroupingMode = {
                val entries = TimelineGroupingMode.entries
                val next = entries[(entries.indexOf(groupingMode) + 1) % entries.size]
                onGroupingModeSelected(next)
            },
            trashCount = trashCount,
            isScanning = uiState.isScanning,
            onOpenTrash = onOpenTrash,
            onRefresh = onRefresh,
        )

        if (timelineItems.itemCount == 0 && timelineItems.loadState.refresh !is LoadState.Loading) {
            PhotoStudioEmptyState(
                icon = Icons.Outlined.PhotoLibrary,
                title = stringResource(R.string.gallery_empty_title),
                body = stringResource(R.string.gallery_empty_body),
                actionLabel = stringResource(R.string.gallery_refresh),
                onAction = onRefresh,
                modifier = Modifier.fillMaxSize(),
            )
        } else if (layoutMode == GalleryLayoutMode.MASONRY_STYLE) {
            val staggeredState = rememberLazyStaggeredGridState()
            val floatingDateLabel by remember(timelineItems.itemCount, groupingMode) {
                derivedStateOf {
                    val idx = staggeredState.firstVisibleItemIndex
                    if (idx <= 0 || timelineItems.itemCount == 0) {
                        null
                    } else {
                        when (val entry = timelineItems.peek(idx.coerceAtMost(timelineItems.itemCount - 1))) {
                            is TimelineUiEntry.DateHeader -> GalleryViewModel.formatTimelineDateHeader(
                                entry.epochDay, todayLabel, yesterdayLabel, groupingMode,
                            )
                            is TimelineUiEntry.Media -> {
                                val epochDay = entry.item.dateTakenMs / 86_400_000L
                                GalleryViewModel.formatTimelineDateHeader(epochDay, todayLabel, yesterdayLabel, groupingMode)
                            }
                            null -> null
                        }
                    }
                }
            }

            Box(modifier = Modifier.fillMaxSize()) {
                LazyVerticalStaggeredGrid(
                    state = staggeredState,
                    columns = StaggeredGridCells.Fixed(effectiveColumns),
                    contentPadding = PaddingValues(horizontal = gridGap, vertical = gridGap),
                    horizontalArrangement = Arrangement.spacedBy(gridGap),
                    verticalItemSpacing = gridGap,
                    modifier = Modifier
                        .fillMaxSize()
                        .then(pinchModifier),
                ) {
                    items(
                        count = timelineItems.itemCount,
                        key = timelineItems.itemKey { entry ->
                            when (entry) {
                                is TimelineUiEntry.DateHeader -> entry.key
                                is TimelineUiEntry.Media -> entry.item.id
                            }
                        },
                        contentType = timelineItems.itemContentType { entry ->
                            when (entry) {
                                is TimelineUiEntry.DateHeader -> "date_header"
                                is TimelineUiEntry.Media -> "media_tile"
                            }
                        },
                        span = { index ->
                            val entry = timelineItems.peek(index)
                            if (entry is TimelineUiEntry.DateHeader) StaggeredGridItemSpan.FullLine else StaggeredGridItemSpan.SingleLane
                        },
                    ) { index ->
                        when (val entry = timelineItems[index]) {
                            is TimelineUiEntry.DateHeader -> {
                                TimelineSectionHeaderRow(
                                    label = GalleryViewModel.formatTimelineDateHeader(
                                        epochDay = entry.epochDay,
                                        todayLabel = todayLabel,
                                        yesterdayLabel = yesterdayLabel,
                                        groupingMode = groupingMode,
                                    ),
                                )
                            }
                            is TimelineUiEntry.Media -> {
                                val mediaId = entry.item.id.toLongOrNull()
                                val isSelected = mediaId != null && uiState.selectedIds.contains(mediaId)
                                val ratio = remember(entry.item.id, entry.item.width, entry.item.height) {
                                    if (entry.item.width > 0 && entry.item.height > 0) {
                                        (entry.item.width.toFloat() / entry.item.height.toFloat()).coerceIn(0.68f, 1.45f)
                                    } else {
                                        when ((entry.item.id.hashCode() and 0x7FFFFFFF) % 3) {
                                            0 -> 0.78f
                                            1 -> 1.0f
                                            else -> 1.28f
                                        }
                                    }
                                }
                                MediaGridTile(
                                    item = entry.item,
                                    isSelected = isSelected,
                                    selectionMode = selectionMode,
                                    tileAspectRatio = ratio,
                                    showBadges = showMediaBadges,
                                    onClick = {
                                        if (selectionMode && mediaId != null) {
                                            onMediaLongClick(entry.item)
                                        } else {
                                            onMediaClick(entry.item)
                                        }
                                    },
                                    onLongClick = { onMediaLongClick(entry.item) },
                                )
                            }
                            null -> Unit
                        }
                    }
                }

                FloatingTimelineDatePill(
                    label = floatingDateLabel,
                    visible = staggeredState.isScrollInProgress && floatingDateLabel != null,
                    modifier = Modifier
                        .align(Alignment.TopEnd)
                        .padding(12.dp),
                )
            }
        } else {
            val gridState = rememberLazyGridState()
            val floatingDateLabel by remember(timelineItems.itemCount, groupingMode) {
                derivedStateOf {
                    val idx = gridState.firstVisibleItemIndex
                    if (idx <= 0 || timelineItems.itemCount == 0) {
                        null
                    } else {
                        when (val entry = timelineItems.peek(idx.coerceAtMost(timelineItems.itemCount - 1))) {
                            is TimelineUiEntry.DateHeader -> GalleryViewModel.formatTimelineDateHeader(
                                entry.epochDay, todayLabel, yesterdayLabel, groupingMode,
                            )
                            is TimelineUiEntry.Media -> {
                                val epochDay = entry.item.dateTakenMs / 86_400_000L
                                GalleryViewModel.formatTimelineDateHeader(epochDay, todayLabel, yesterdayLabel, groupingMode)
                            }
                            null -> null
                        }
                    }
                }
            }

            Box(modifier = Modifier.fillMaxSize()) {
                LazyVerticalGrid(
                    state = gridState,
                    columns = GridCells.Fixed(effectiveColumns),
                    contentPadding = PaddingValues(horizontal = gridGap, vertical = gridGap),
                    horizontalArrangement = Arrangement.spacedBy(gridGap),
                    verticalArrangement = Arrangement.spacedBy(gridGap),
                    modifier = Modifier
                        .fillMaxSize()
                        .then(pinchModifier),
                ) {
                    items(
                        count = timelineItems.itemCount,
                        key = timelineItems.itemKey { entry ->
                            when (entry) {
                                is TimelineUiEntry.DateHeader -> entry.key
                                is TimelineUiEntry.Media -> entry.item.id
                            }
                        },
                        contentType = timelineItems.itemContentType { entry ->
                            when (entry) {
                                is TimelineUiEntry.DateHeader -> "date_header"
                                is TimelineUiEntry.Media -> "media_tile"
                            }
                        },
                        span = { index ->
                            val entry = timelineItems.peek(index)
                            if (entry is TimelineUiEntry.DateHeader) GridItemSpan(maxLineSpan) else GridItemSpan(1)
                        },
                    ) { index ->
                        when (val entry = timelineItems[index]) {
                            is TimelineUiEntry.DateHeader -> {
                                TimelineSectionHeaderRow(
                                    label = GalleryViewModel.formatTimelineDateHeader(
                                        epochDay = entry.epochDay,
                                        todayLabel = todayLabel,
                                        yesterdayLabel = yesterdayLabel,
                                        groupingMode = groupingMode,
                                    ),
                                )
                            }
                            is TimelineUiEntry.Media -> {
                                val mediaId = entry.item.id.toLongOrNull()
                                val isSelected = mediaId != null && uiState.selectedIds.contains(mediaId)
                                MediaGridTile(
                                    item = entry.item,
                                    isSelected = isSelected,
                                    selectionMode = selectionMode,
                                    showBadges = showMediaBadges && layoutMode != GalleryLayoutMode.COMPACT_GRID,
                                    onClick = {
                                        if (selectionMode && mediaId != null) {
                                            onMediaLongClick(entry.item)
                                        } else {
                                            onMediaClick(entry.item)
                                        }
                                    },
                                    onLongClick = { onMediaLongClick(entry.item) },
                                )
                            }
                            null -> Unit
                        }
                    }
                }

                FloatingTimelineDatePill(
                    label = floatingDateLabel,
                    visible = gridState.isScrollInProgress && floatingDateLabel != null,
                    modifier = Modifier
                        .align(Alignment.TopEnd)
                        .padding(12.dp),
                )
            }
        }
    }
}

@Composable
private fun TimelineSectionHeaderRow(label: String) {
    Text(
        text = label,
        style = MaterialTheme.typography.titleSmall,
        fontWeight = FontWeight.SemiBold,
        color = MaterialTheme.colorScheme.onSurface,
        modifier = Modifier
            .fillMaxWidth()
            .padding(horizontal = 10.dp, vertical = 10.dp)
            .semantics { heading() },
    )
}

@Composable
private fun FloatingTimelineDatePill(
    label: String?,
    visible: Boolean,
    modifier: Modifier = Modifier,
) {
    AnimatedVisibility(
        visible = visible && label != null,
        enter = fadeIn(),
        exit = fadeOut(),
        modifier = modifier,
    ) {
        GlassPanel(
            isNav = true,
            selected = true,
            cornerRadius = 999.dp,
            contentPadding = PaddingValues(horizontal = 14.dp, vertical = 6.dp),
        ) {
            val pillBg = compositeOver(
                glassContainerColor(isNav = true, selected = true),
                MaterialTheme.colorScheme.background,
            )
            val pillLabelColor = accessibleAccentColor(
                accent = MaterialTheme.colorScheme.primary,
                background = pillBg,
                minRatio = 4.5f,
            )
            Text(
                text = label.orEmpty(),
                style = MaterialTheme.typography.labelMedium,
                fontWeight = FontWeight.SemiBold,
                color = pillLabelColor,
            )
        }
    }
}
