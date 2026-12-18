package com.photostudio.gallery.ui

import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.expandVertically
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.shrinkVertically
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.defaultMinSize
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.outlined.ArrowBack
import androidx.compose.material.icons.filled.CloudSync
import androidx.compose.material.icons.filled.Collections
import androidx.compose.material.icons.filled.Computer
import androidx.compose.material.icons.filled.Folder
import androidx.compose.material.icons.filled.Menu
import androidx.compose.material.icons.filled.People
import androidx.compose.material.icons.filled.PhotoLibrary
import androidx.compose.material.icons.outlined.Apps
import androidx.compose.material.icons.outlined.Close
import androidx.compose.material.icons.outlined.CloudSync
import androidx.compose.material.icons.outlined.Collections
import androidx.compose.material.icons.outlined.Computer
import androidx.compose.material.icons.outlined.Folder
import androidx.compose.material.icons.outlined.Lock
import androidx.compose.material.icons.outlined.Map
import androidx.compose.material.icons.outlined.Menu
import androidx.compose.material.icons.outlined.People
import androidx.compose.material.icons.outlined.PhotoLibrary
import androidx.compose.material.icons.outlined.Search
import androidx.compose.material.icons.outlined.Settings
import androidx.compose.material.icons.outlined.SystemUpdate
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.NavigationRail
import androidx.compose.material3.NavigationRailItem
import androidx.compose.material3.NavigationRailItemDefaults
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
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.photostudio.core.model.AppModule
import com.photostudio.core.model.IconStyleOption
import com.photostudio.core.model.LogicalAlbum
import com.photostudio.core.model.MediaFolderSummary
import com.photostudio.core.model.MediaItem
import com.photostudio.core.model.NavDestination
import com.photostudio.core.model.NavigationStyleOption
import com.photostudio.core.model.PersonProfileDto
import com.photostudio.gallery.R
import com.photostudio.gallery.ui.designsystem.BentoGrid
import com.photostudio.gallery.ui.designsystem.ExpandableNavigationItem
import com.photostudio.gallery.ui.designsystem.GlassBackdropCanvas
import com.photostudio.gallery.ui.designsystem.GlassCard
import com.photostudio.gallery.ui.designsystem.GlassPanel
import com.photostudio.gallery.ui.designsystem.PhotoStudioEmptyState
import com.photostudio.gallery.ui.designsystem.PhotoStudioSearchBar
import com.photostudio.gallery.ui.designsystem.PhotoStudioSectionHeader
import com.photostudio.gallery.ui.designsystem.glassContainerColor
import com.photostudio.gallery.ui.designsystem.rememberPhotoStudioHaptic
import com.photostudio.gallery.ui.theme.PhotoStudioDesign

@Composable
fun iconFor(destination: NavDestination, selected: Boolean = false): ImageVector {
    val filled = selected || PhotoStudioDesign.tokens.iconStyle == IconStyleOption.FILLED
    return when (destination) {
        NavDestination.GALLERY -> if (filled) Icons.Filled.PhotoLibrary else Icons.Outlined.PhotoLibrary
        NavDestination.ALBUMS -> if (filled) Icons.Filled.Collections else Icons.Outlined.Collections
        NavDestination.PEOPLE -> if (filled) Icons.Filled.People else Icons.Outlined.People
        NavDestination.FOLDERS -> if (filled) Icons.Filled.Folder else Icons.Outlined.Folder
        NavDestination.PC_CONTROLLER -> if (filled) Icons.Filled.Computer else Icons.Outlined.Computer
        NavDestination.SYNC -> if (filled) Icons.Filled.CloudSync else Icons.Outlined.CloudSync
        NavDestination.MORE -> if (filled) Icons.Filled.Menu else Icons.Outlined.Menu
    }
}

@Composable
fun destinationLabel(destination: NavDestination): String = when (destination) {
    NavDestination.GALLERY -> stringResource(R.string.nav_gallery)
    NavDestination.ALBUMS -> stringResource(R.string.nav_albums)
    NavDestination.PEOPLE -> stringResource(R.string.nav_people)
    NavDestination.FOLDERS -> stringResource(R.string.nav_folders)
    NavDestination.PC_CONTROLLER -> stringResource(R.string.nav_pc_controller)
    NavDestination.SYNC -> stringResource(R.string.nav_sync)
    NavDestination.MORE -> stringResource(R.string.nav_more)
}

@Composable
fun PhotoStudioBottomNavigation(
    destinations: List<NavDestination>,
    selectedDestination: NavDestination,
    onSelectDestination: (NavDestination) -> Unit,
    modifier: Modifier = Modifier,
    hiddenModules: Set<AppModule> = emptySet(),
    onOpenModule: ((AppModule) -> Unit)? = null,
) {
    val tokens = PhotoStudioDesign.tokens
    val colors = MaterialTheme.colorScheme
    val triggerHaptic = rememberPhotoStudioHaptic()
    var menuExpanded by remember { mutableStateOf(false) }

    val quickModules = remember(hiddenModules) {
        listOf(
            AppModule.PRIVATE_VAULT to Icons.Outlined.Lock,
            AppModule.LOCATIONS to Icons.Outlined.Map,
            AppModule.SYNCHRONIZATION to Icons.Outlined.CloudSync,
            AppModule.AI_TASKS to Icons.Outlined.Computer,
            AppModule.APPLICATION_UPDATES to Icons.Outlined.SystemUpdate,
            AppModule.SETTINGS to Icons.Outlined.Settings,
        ).filter { (mod, _) -> !hiddenModules.contains(mod) }
    }

    Column(
        modifier = modifier
            .fillMaxWidth()
            .navigationBarsPadding(),
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        AnimatedVisibility(
            visible = menuExpanded && tokens.navigationStyle == NavigationStyleOption.FLOATING && onOpenModule != null,
            enter = expandVertically() + fadeIn(),
            exit = shrinkVertically() + fadeOut(),
        ) {
            GlassPanel(
                isNav = true,
                cornerRadius = tokens.outerFrameRadius,
                contentPadding = PaddingValues(12.dp),
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(horizontal = 16.dp, vertical = 6.dp),
            ) {
                Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Text(
                            text = "Quick Modules",
                            style = MaterialTheme.typography.titleSmall,
                            fontWeight = FontWeight.Bold,
                        )
                        IconButton(
                            onClick = { menuExpanded = false },
                            modifier = Modifier.size(36.dp),
                        ) {
                            Icon(Icons.Outlined.Close, contentDescription = "Close quick menu")
                        }
                    }
                    BentoGrid(
                        compactColumns = 2,
                        mediumColumns = 3,
                        expandedColumns = 3,
                        spacing = 8.dp,
                        items = quickModules.map { (mod, icon) ->
                            @Composable {
                                ExpandableNavigationItem(
                                    title = mod.title,
                                    subtitle = mod.category.label,
                                    icon = icon,
                                    selected = false,
                                    onClick = {
                                        menuExpanded = false
                                        triggerHaptic(HapticFeedbackType.TextHandleMove)
                                        onOpenModule?.invoke(mod)
                                    },
                                )
                            }
                        },
                    )
                }
            }
        }

        when (tokens.navigationStyle) {
            NavigationStyleOption.FLOATING -> {
                Box(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(horizontal = 14.dp, vertical = 8.dp),
                    contentAlignment = Alignment.Center,
                ) {
                    GlassPanel(
                        cornerRadius = 999.dp,
                        isNav = true,
                        contentPadding = PaddingValues(horizontal = 6.dp, vertical = 6.dp),
                        modifier = Modifier.fillMaxWidth(),
                    ) {
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            destinations.forEach { dest ->
                                val isSelected = selectedDestination == dest
                                Row(
                                    modifier = Modifier
                                        .defaultMinSize(minHeight = 46.dp)
                                        .clip(CircleShape)
                                        .background(
                                            if (isSelected) colors.primary else Color.Transparent,
                                        )
                                        .clickable {
                                            menuExpanded = false
                                            triggerHaptic(HapticFeedbackType.TextHandleMove)
                                            onSelectDestination(dest)
                                        }
                                        .padding(
                                            horizontal = if (isSelected) 12.dp else 10.dp,
                                            vertical = 8.dp,
                                        ),
                                    verticalAlignment = Alignment.CenterVertically,
                                    horizontalArrangement = Arrangement.spacedBy(6.dp),
                                ) {
                                    Box(
                                        modifier = Modifier
                                            .size(28.dp)
                                            .clip(CircleShape)
                                            .background(
                                                if (isSelected) {
                                                    colors.onPrimary.copy(alpha = 0.12f)
                                                } else {
                                                    colors.surfaceContainerHighest.copy(alpha = 0.55f)
                                                },
                                            ),
                                        contentAlignment = Alignment.Center,
                                    ) {
                                        Icon(
                                            imageVector = iconFor(dest, selected = isSelected),
                                            contentDescription = destinationLabel(dest),
                                            tint = if (isSelected) colors.onPrimary else colors.onSurfaceVariant,
                                            modifier = Modifier.size(18.dp),
                                        )
                                    }
                                    if (isSelected) {
                                        Text(
                                            text = destinationLabel(dest),
                                            style = MaterialTheme.typography.labelMedium,
                                            color = colors.onPrimary,
                                            fontWeight = FontWeight.Bold,
                                            maxLines = 1,
                                            overflow = TextOverflow.Ellipsis,
                                        )
                                    }
                                }
                            }
                            if (onOpenModule != null) {
                                Box(
                                    modifier = Modifier
                                        .size(44.dp)
                                        .clip(CircleShape)
                                        .background(
                                            if (menuExpanded) colors.primary else colors.surfaceContainerHighest.copy(alpha = 0.65f),
                                        )
                                        .clickable {
                                            triggerHaptic(HapticFeedbackType.TextHandleMove)
                                            menuExpanded = !menuExpanded
                                        },
                                    contentAlignment = Alignment.Center,
                                ) {
                                    Icon(
                                        imageVector = if (menuExpanded) Icons.Outlined.Close else Icons.Outlined.Apps,
                                        contentDescription = "Expand Quick Modules",
                                        tint = if (menuExpanded) colors.onPrimary else colors.primary,
                                        modifier = Modifier.size(20.dp),
                                    )
                                }
                            }
                        }
                    }
                }
            }

            NavigationStyleOption.COMPACT -> {
                GlassPanel(
                    cornerRadius = 0.dp,
                    isNav = true,
                    contentPadding = PaddingValues(horizontal = 8.dp, vertical = 6.dp),
                    modifier = Modifier.fillMaxWidth(),
                ) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceEvenly,
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        destinations.forEach { dest ->
                            val isSelected = selectedDestination == dest
                            Column(
                                modifier = Modifier
                                    .defaultMinSize(minWidth = 48.dp, minHeight = 46.dp)
                                    .clip(CircleShape)
                                    .background(if (isSelected) colors.primary.copy(alpha = 0.16f) else Color.Transparent)
                                    .clickable {
                                        triggerHaptic(HapticFeedbackType.TextHandleMove)
                                        onSelectDestination(dest)
                                    }
                                    .padding(horizontal = 12.dp, vertical = 6.dp),
                                horizontalAlignment = Alignment.CenterHorizontally,
                                verticalArrangement = Arrangement.Center,
                            ) {
                                Icon(
                                    imageVector = iconFor(dest, selected = isSelected),
                                    contentDescription = destinationLabel(dest),
                                    tint = if (isSelected) colors.primary else colors.onSurfaceVariant,
                                    modifier = Modifier.size(21.dp),
                                )
                                if (isSelected) {
                                    Spacer(modifier = Modifier.height(3.dp))
                                    Box(
                                        modifier = Modifier
                                            .size(width = 16.dp, height = 3.dp)
                                            .clip(CircleShape)
                                            .background(colors.primary),
                                    )
                                }
                            }
                        }
                    }
                }
            }

            NavigationStyleOption.STANDARD -> {
                GlassPanel(
                    cornerRadius = 0.dp,
                    isNav = true,
                    contentPadding = PaddingValues(horizontal = 6.dp, vertical = 6.dp),
                    modifier = Modifier.fillMaxWidth(),
                ) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceEvenly,
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        destinations.forEach { destination ->
                            val isSelected = selectedDestination == destination
                            Column(
                                modifier = Modifier
                                    .defaultMinSize(minWidth = 54.dp, minHeight = 48.dp)
                                    .clip(RoundedCornerShape(tokens.chipCornerRadius))
                                    .background(if (isSelected) colors.primary.copy(alpha = 0.18f) else Color.Transparent)
                                    .clickable {
                                        triggerHaptic(HapticFeedbackType.TextHandleMove)
                                        onSelectDestination(destination)
                                    }
                                    .padding(horizontal = 10.dp, vertical = 6.dp),
                                horizontalAlignment = Alignment.CenterHorizontally,
                                verticalArrangement = Arrangement.spacedBy(2.dp),
                            ) {
                                Icon(
                                    imageVector = iconFor(destination, selected = isSelected),
                                    contentDescription = destinationLabel(destination),
                                    tint = if (isSelected) colors.primary else colors.onSurfaceVariant,
                                    modifier = Modifier.size(20.dp),
                                )
                                Text(
                                    text = destinationLabel(destination),
                                    style = MaterialTheme.typography.labelSmall,
                                    color = if (isSelected) colors.primary else colors.onSurfaceVariant,
                                    fontWeight = if (isSelected) FontWeight.Bold else FontWeight.Medium,
                                    maxLines = 1,
                                    overflow = TextOverflow.Ellipsis,
                                )
                            }
                        }
                    }
                }
            }
        }
    }
}

@Composable
fun PhotoStudioNavigationRail(
    destinations: List<NavDestination>,
    selectedDestination: NavDestination,
    onSelectDestination: (NavDestination) -> Unit,
    modifier: Modifier = Modifier,
) {
    val triggerHaptic = rememberPhotoStudioHaptic()
    val colors = MaterialTheme.colorScheme
    NavigationRail(
        containerColor = glassContainerColor(isNav = true),
        modifier = modifier.fillMaxHeight(),
    ) {
        Spacer(modifier = Modifier.height(10.dp))
        destinations.forEach { destination ->
            val isSelected = selectedDestination == destination
            NavigationRailItem(
                selected = isSelected,
                onClick = {
                    triggerHaptic(HapticFeedbackType.TextHandleMove)
                    onSelectDestination(destination)
                },
                colors = NavigationRailItemDefaults.colors(
                    selectedIconColor = colors.onPrimary,
                    selectedTextColor = colors.primary,
                    indicatorColor = colors.primary,
                    unselectedIconColor = colors.onSurfaceVariant,
                    unselectedTextColor = colors.onSurfaceVariant,
                ),
                icon = {
                    Icon(
                        imageVector = iconFor(destination, selected = isSelected),
                        contentDescription = destinationLabel(destination),
                    )
                },
                label = {
                    Text(
                        text = destinationLabel(destination),
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                    )
                },
            )
        }
    }
}

@Composable
fun GlobalSearchOverlay(
    localItems: List<MediaItem>,
    logicalAlbums: List<LogicalAlbum>,
    buckets: List<MediaFolderSummary>,
    people: List<PersonProfileDto>,
    onOpenMedia: (MediaItem) -> Unit,
    onOpenLogicalAlbum: (LogicalAlbum) -> Unit,
    onOpenBucket: (MediaFolderSummary) -> Unit,
    onOpenPerson: (PersonProfileDto) -> Unit,
    onApplyTimelineSearch: (String) -> Unit,
    onDismiss: () -> Unit,
    hiddenModules: Set<AppModule> = emptySet(),
    onOpenModule: ((AppModule) -> Unit)? = null,
) {
    var query by remember { mutableStateOf("") }
    val normalized = query.trim().lowercase()

    val matchingModules = remember(normalized, hiddenModules) {
        if (normalized.isBlank() || onOpenModule == null) emptyList()
        else AppModule.entries.filter {
            !hiddenModules.contains(it) && it.title.lowercase().contains(normalized)
        }.take(6)
    }
    val matchingMedia = remember(normalized, localItems) {
        if (normalized.isBlank()) emptyList()
        else localItems.filter {
            it.displayName.lowercase().contains(normalized) ||
                it.bucketName?.lowercase()?.contains(normalized) == true
        }.take(12)
    }
    val matchingAlbums = remember(normalized, logicalAlbums) {
        if (normalized.isBlank()) logicalAlbums.take(4)
        else logicalAlbums.filter { it.name.lowercase().contains(normalized) }.take(8)
    }
    val matchingBuckets = remember(normalized, buckets) {
        if (normalized.isBlank()) emptyList()
        else buckets.filter { it.name.lowercase().contains(normalized) }.take(8)
    }
    val matchingPeople = remember(normalized, people) {
        if (normalized.isBlank()) people.take(6)
        else people.filter { it.name.lowercase().contains(normalized) }.take(8)
    }

    GlassBackdropCanvas {
        Column(
            modifier = Modifier
                .fillMaxSize()
                .statusBarsPadding()
                .navigationBarsPadding()
                .padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                IconButton(onClick = onDismiss) {
                    Icon(Icons.AutoMirrored.Outlined.ArrowBack, contentDescription = "Close global search")
                }
                PhotoStudioSearchBar(
                    query = query,
                    onQueryChange = { query = it },
                    placeholder = "Search photos, albums, folders, people, modules…",
                    modifier = Modifier.weight(1f),
                )
            }

            if (normalized.isNotBlank()) {
                GlassCard(
                    onClick = { onApplyTimelineSearch(query.trim()) },
                    selected = true,
                    contentPadding = PaddingValues(12.dp),
                ) {
                    Row(
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                    ) {
                        Icon(Icons.Outlined.Search, contentDescription = null, tint = MaterialTheme.colorScheme.primary)
                        Text(
                            text = "Filter timeline gallery for \"${query.trim()}\"",
                            style = MaterialTheme.typography.bodyMedium,
                            fontWeight = FontWeight.Medium,
                        )
                    }
                }
            }

            val noMatches = normalized.isNotBlank() &&
                matchingModules.isEmpty() &&
                matchingMedia.isEmpty() &&
                matchingAlbums.isEmpty() &&
                matchingBuckets.isEmpty() &&
                matchingPeople.isEmpty()

            if (noMatches) {
                PhotoStudioEmptyState(
                    icon = Icons.Outlined.Search,
                    title = "No matching items",
                    body = "Try another filename, album, folder, person, or module name.",
                )
            } else {
                LazyColumn(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    if (matchingModules.isNotEmpty() && onOpenModule != null) {
                        item { PhotoStudioSectionHeader("Modules") }
                        items(matchingModules, key = { "mod_${it.name}" }) { mod ->
                            GlassCard(
                                onClick = {
                                    onDismiss()
                                    onOpenModule(mod)
                                },
                                contentPadding = PaddingValues(12.dp),
                                modifier = Modifier.fillMaxWidth(),
                            ) {
                                Text(mod.title, style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.SemiBold)
                                Text(mod.category.label, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                            }
                        }
                    }

                    if (matchingPeople.isNotEmpty()) {
                        item { PhotoStudioSectionHeader("People") }
                        items(matchingPeople, key = { "person_${it.id}" }) { person ->
                            GlassCard(
                                onClick = { onOpenPerson(person) },
                                contentPadding = PaddingValues(12.dp),
                                modifier = Modifier.fillMaxWidth(),
                            ) {
                                Text(person.name, style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.SemiBold)
                                Text("${person.photoCount} photos on PC", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                            }
                        }
                    }

                    if (matchingAlbums.isNotEmpty()) {
                        item { PhotoStudioSectionHeader("Albums") }
                        items(matchingAlbums, key = { "album_${it.id}" }) { album ->
                            GlassCard(
                                onClick = { onOpenLogicalAlbum(album) },
                                contentPadding = PaddingValues(12.dp),
                                modifier = Modifier.fillMaxWidth(),
                            ) {
                                Text(album.name, style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.SemiBold)
                                Text("${album.itemCount} items", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                            }
                        }
                    }

                    if (matchingBuckets.isNotEmpty()) {
                        item { PhotoStudioSectionHeader("Folders") }
                        items(matchingBuckets, key = { "bucket_${it.bucketId}" }) { bucket ->
                            GlassCard(
                                onClick = { onOpenBucket(bucket) },
                                contentPadding = PaddingValues(12.dp),
                                modifier = Modifier.fillMaxWidth(),
                            ) {
                                Text(bucket.name, style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.SemiBold)
                                Text("${bucket.itemCount} items", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                            }
                        }
                    }

                    if (matchingMedia.isNotEmpty()) {
                        item { PhotoStudioSectionHeader("Photos & Videos") }
                        items(matchingMedia, key = { "media_${it.id}" }) { item ->
                            GlassCard(
                                onClick = { onOpenMedia(item) },
                                contentPadding = PaddingValues(12.dp),
                                modifier = Modifier.fillMaxWidth(),
                            ) {
                                Text(item.displayName, style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.Medium)
                                Text(item.bucketName ?: item.mimeType, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                            }
                        }
                    }
                }
            }
        }
    }
}
