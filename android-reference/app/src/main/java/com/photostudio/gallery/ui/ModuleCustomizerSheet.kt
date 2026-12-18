package com.photostudio.gallery.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.ArrowDownward
import androidx.compose.material.icons.outlined.ArrowUpward
import androidx.compose.material.icons.outlined.PushPin
import androidx.compose.material.icons.outlined.Star
import androidx.compose.material.icons.outlined.StarBorder
import androidx.compose.material.icons.outlined.VisibilityOff
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.photostudio.core.model.AppModule
import com.photostudio.core.model.ModuleCategory
import com.photostudio.core.model.NavDestination
import com.photostudio.core.security.AppPreferences
import com.photostudio.gallery.ui.designsystem.GlassBottomSheet
import com.photostudio.gallery.ui.designsystem.PhotoStudioCard
import com.photostudio.gallery.ui.designsystem.PhotoStudioSectionHeader
import com.photostudio.gallery.ui.designsystem.PhotoStudioStatusBadge
import com.photostudio.gallery.ui.theme.PhotoStudioDesign

@OptIn(ExperimentalMaterial3Api::class, ExperimentalLayoutApi::class)
@Composable
fun ModuleCustomizerSheet(
    preferences: AppPreferences,
    appCallbacks: RootAppCallbacks,
    onDismiss: () -> Unit,
) {
    GlassBottomSheet(onDismissRequest = onDismiss) {
        LazyColumn(
            modifier = Modifier
                .fillMaxWidth()
                .navigationBarsPadding(),
            contentPadding = PaddingValues(horizontal = 16.dp, vertical = 8.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            item {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Column(modifier = Modifier.weight(1f)) {
                        Text(
                            text = "Customize Modules & Navigation",
                            style = MaterialTheme.typography.titleLarge,
                            fontWeight = FontWeight.Bold,
                        )
                        Text(
                            text = "Show/hide optional modules, pin favorites to Hub, and reorder bottom tabs.",
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                        )
                    }
                    TextButton(onClick = onDismiss) { Text("Done") }
                }
            }

            item {
                PhotoStudioCard(modifier = Modifier.fillMaxWidth()) {
                    PhotoStudioSectionHeader(
                        title = "Pinned Bottom Bar Tabs",
                        subtitle = "${preferences.pinnedNavDestinations.size} of 5 max pinned",
                    )
                    FlowRow(
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                        verticalArrangement = Arrangement.spacedBy(6.dp),
                    ) {
                        NavDestination.entries
                            .filter { it != NavDestination.GALLERY && it != NavDestination.MORE }
                            .forEach { dest ->
                                val isPinned = preferences.pinnedNavDestinations.contains(dest)
                                FilterChip(
                                    selected = isPinned,
                                    onClick = { appCallbacks.onTogglePinnedTab(dest) },
                                    label = { Text(destinationLabel(dest)) },
                                    leadingIcon = if (isPinned) {
                                        { Icon(Icons.Outlined.PushPin, contentDescription = null, modifier = Modifier.size(16.dp)) }
                                    } else {
                                        null
                                    },
                                )
                            }
                    }

                    Text(
                        text = "Tab Order",
                        style = MaterialTheme.typography.labelLarge,
                        fontWeight = FontWeight.SemiBold,
                    )
                    preferences.pinnedNavDestinations.forEachIndexed { index, dest ->
                        val anchored = dest == NavDestination.GALLERY || dest == NavDestination.MORE
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            Row(
                                verticalAlignment = Alignment.CenterVertically,
                                horizontalArrangement = Arrangement.spacedBy(8.dp),
                            ) {
                                Icon(
                                    imageVector = iconFor(dest, selected = true),
                                    contentDescription = null,
                                    tint = MaterialTheme.colorScheme.primary,
                                    modifier = Modifier.size(18.dp),
                                )
                                Text(
                                    text = "${index + 1}. ${destinationLabel(dest)}",
                                    style = MaterialTheme.typography.bodyMedium,
                                )
                                if (anchored) {
                                    PhotoStudioStatusBadge(
                                        label = "Anchored",
                                        color = MaterialTheme.colorScheme.primary,
                                        showDot = false,
                                    )
                                }
                            }
                            if (!anchored) {
                                Row {
                                    IconButton(
                                        onClick = { appCallbacks.onMovePinnedTab(dest, -1) },
                                        enabled = index > 1,
                                    ) {
                                        Icon(Icons.Outlined.ArrowUpward, contentDescription = "Move ${destinationLabel(dest)} earlier")
                                    }
                                    IconButton(
                                        onClick = { appCallbacks.onMovePinnedTab(dest, 1) },
                                        enabled = index < preferences.pinnedNavDestinations.lastIndex - 1,
                                    ) {
                                        Icon(Icons.Outlined.ArrowDownward, contentDescription = "Move ${destinationLabel(dest)} later")
                                    }
                                }
                            }
                        }
                    }
                }
            }

            item {
                PhotoStudioCard(modifier = Modifier.fillMaxWidth()) {
                    PhotoStudioSectionHeader(
                        title = "Startup Screen & Layout Density",
                    )
                    FlowRow(
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                        verticalArrangement = Arrangement.spacedBy(6.dp),
                    ) {
                        NavDestination.entries.forEach { dest ->
                            FilterChip(
                                selected = preferences.startupTab == dest,
                                onClick = { appCallbacks.onStartupTabSelected(dest) },
                                label = { Text(destinationLabel(dest)) },
                            )
                        }
                    }
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Column(modifier = Modifier.weight(1f)) {
                            Text("Compact Layout Mode", style = MaterialTheme.typography.bodyMedium, fontWeight = FontWeight.Medium)
                            Text(
                                "Tightens card padding and vertical section spacing.",
                                style = MaterialTheme.typography.bodySmall,
                                color = MaterialTheme.colorScheme.onSurfaceVariant,
                            )
                        }
                        Switch(
                            checked = preferences.compactLayout,
                            onCheckedChange = appCallbacks.onCompactLayoutChanged,
                        )
                    }
                }
            }

            item {
                PhotoStudioCard(
                    containerColor = MaterialTheme.colorScheme.secondaryContainer.copy(alpha = 0.55f),
                    modifier = Modifier.fillMaxWidth(),
                ) {
                    Row(
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                    ) {
                        Icon(Icons.Outlined.VisibilityOff, contentDescription = null, tint = PhotoStudioDesign.tokens.status.info)
                        Text(
                            text = "Hiding an optional module hides navigation shortcuts only — your photos, encrypted Private Vault files, and sync rules remain intact.",
                            style = MaterialTheme.typography.bodySmall,
                        )
                    }
                }
            }

            ModuleCategory.entries.forEach { category ->
                val modulesInCat = AppModule.entries.filter { it.category == category }
                item(key = "cat_${category.name}") {
                    PhotoStudioSectionHeader(title = category.label)
                }
                items(modulesInCat, key = { it.name }) { module ->
                    val isVisible = !preferences.hiddenModules.contains(module)
                    val isFav = preferences.favoriteModules.contains(module)
                    PhotoStudioCard(
                        contentPadding = PaddingValues(horizontal = 14.dp, vertical = 10.dp),
                        modifier = Modifier.fillMaxWidth(),
                    ) {
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            Column(modifier = Modifier.weight(1f)) {
                                Row(
                                    verticalAlignment = Alignment.CenterVertically,
                                    horizontalArrangement = Arrangement.spacedBy(6.dp),
                                ) {
                                    Text(
                                        text = module.title,
                                        style = MaterialTheme.typography.titleSmall,
                                        fontWeight = FontWeight.SemiBold,
                                    )
                                    if (!module.canHide) {
                                        PhotoStudioStatusBadge(
                                            label = "Core",
                                            color = MaterialTheme.colorScheme.primary,
                                            showDot = false,
                                        )
                                    }
                                }
                                Text(
                                    text = if (isVisible) {
                                        if (isFav) "Visible • Pinned to Hub" else "Visible in Workspace"
                                    } else {
                                        "Hidden from Workspace (Data preserved)"
                                    },
                                    style = MaterialTheme.typography.bodySmall,
                                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                                )
                            }
                            Row(verticalAlignment = Alignment.CenterVertically) {
                                IconButton(
                                    onClick = { appCallbacks.onToggleFavoriteModule(module) },
                                ) {
                                    Icon(
                                        imageVector = if (isFav) Icons.Outlined.Star else Icons.Outlined.StarBorder,
                                        contentDescription = "Pin ${module.title} to Hub",
                                        tint = if (isFav) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.onSurfaceVariant,
                                    )
                                }
                                Switch(
                                    checked = isVisible,
                                    enabled = module.canHide,
                                    onCheckedChange = { appCallbacks.onToggleModuleVisibility(module) },
                                )
                            }
                        }
                    }
                }
            }

            item { Spacer(modifier = Modifier.height(16.dp)) }
        }
    }
}
