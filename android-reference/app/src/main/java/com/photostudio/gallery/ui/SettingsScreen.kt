package com.photostudio.gallery.ui

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.outlined.ArrowBack
import androidx.compose.material.icons.automirrored.outlined.KeyboardArrowRight
import androidx.compose.material.icons.outlined.Search
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.photostudio.core.model.NavDestination
import com.photostudio.gallery.RootUiState
import com.photostudio.gallery.ui.designsystem.GlassBackdropCanvas
import com.photostudio.gallery.ui.designsystem.GlassCard
import com.photostudio.gallery.ui.designsystem.PhotoStudioEmptyState
import com.photostudio.gallery.ui.designsystem.PhotoStudioSearchBar
import com.photostudio.gallery.ui.designsystem.glassContainerColor
import com.photostudio.gallery.ui.designsystem.resolvedGlassContentColor
import com.photostudio.gallery.ui.gallery.GalleryUiState
import com.photostudio.gallery.ui.pc.DesktopConnectionUiState
import com.photostudio.gallery.ui.people.PeopleUiState
import com.photostudio.gallery.ui.sync.SyncUiState
import com.photostudio.gallery.ui.theme.accessibleAccentColor
import com.photostudio.gallery.ui.theme.compositeOver

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun SettingsScreen(
    uiState: RootUiState,
    galleryUiState: GalleryUiState,
    desktopUiState: DesktopConnectionUiState,
    syncUiState: SyncUiState,
    peopleUiState: PeopleUiState,
    overlayState: RootOverlayState,
    appCallbacks: RootAppCallbacks,
    galleryCallbacks: GalleryCallbacks,
    desktopCallbacks: DesktopCallbacks,
    syncCallbacks: SyncCallbacks,
    vaultCallbacks: VaultCallbacks,
    extrasCallbacks: ExtrasCallbacks,
    onNavigate: (NavDestination) -> Unit,
    onOpenCustomizer: () -> Unit,
    onOpenVault: () -> Unit,
    onOpenTrash: () -> Unit,
    onOpenSelfUpdater: () -> Unit,
    onDismiss: () -> Unit,
) {
    var selectedCategoryName by rememberSaveable { mutableStateOf<String?>(null) }
    val selectedCategory = selectedCategoryName?.let { name ->
        SettingsCategory.entries.firstOrNull { it.name == name }
    }

    BackHandler {
        if (selectedCategory != null) {
            selectedCategoryName = null
        } else {
            onDismiss()
        }
    }

    var searchQuery by rememberSaveable { mutableStateOf("") }
    val overviewListState = rememberLazyListState()
    val searchResults = remember(searchQuery) { searchSettings(searchQuery) }

    GlassBackdropCanvas(modifier = Modifier.fillMaxSize()) {
        val topBarContainer = glassContainerColor(isNav = true)
        val topBarContent = resolvedGlassContentColor(topBarContainer)
        val topBarBg = compositeOver(topBarContainer, MaterialTheme.colorScheme.background)
        val topBarAccent = accessibleAccentColor(MaterialTheme.colorScheme.primary, topBarBg, minRatio = 4.5f)

        Scaffold(
            containerColor = Color.Transparent,
            topBar = {
                TopAppBar(
                    colors = TopAppBarDefaults.topAppBarColors(
                        containerColor = topBarContainer,
                        titleContentColor = topBarContent,
                        navigationIconContentColor = topBarContent,
                        actionIconContentColor = topBarContent,
                    ),
                    title = {
                        Column {
                            Text(
                                text = selectedCategory?.title ?: "Settings",
                                style = MaterialTheme.typography.titleLarge,
                                fontWeight = FontWeight.Bold,
                                color = topBarContent,
                                maxLines = 1,
                                overflow = TextOverflow.Ellipsis,
                            )
                            Text(
                                text = selectedCategory?.subtitle ?: "${SettingsCategory.entries.size} categories • Searchable",
                                style = MaterialTheme.typography.labelSmall,
                                color = topBarAccent,
                                maxLines = 1,
                                overflow = TextOverflow.Ellipsis,
                            )
                        }
                    },
                    navigationIcon = {
                        IconButton(
                            onClick = {
                                if (selectedCategory != null) {
                                    selectedCategoryName = null
                                } else {
                                    onDismiss()
                                }
                            },
                            modifier = Modifier.testTag("settings_back_button"),
                        ) {
                            Icon(
                                imageVector = Icons.AutoMirrored.Outlined.ArrowBack,
                                contentDescription = if (selectedCategory != null) "Back to Settings categories" else "Close Settings",
                            )
                        }
                    },
                )
            },
        ) { innerPadding ->
            if (selectedCategory == null) {
                Column(
                    modifier = Modifier
                        .fillMaxSize()
                        .padding(innerPadding)
                        .navigationBarsPadding(),
                ) {
                    PhotoStudioSearchBar(
                        query = searchQuery,
                        onQueryChange = { searchQuery = it },
                        placeholder = "Search settings (wi-fi, color, backup, password, storage…)",
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(horizontal = 16.dp, vertical = 10.dp)
                            .testTag("settings_search_input"),
                    )

                    if (searchQuery.isNotBlank()) {
                        if (searchResults.isEmpty()) {
                            PhotoStudioEmptyState(
                                icon = Icons.Outlined.Search,
                                title = "No matching settings",
                                body = "Try searching for wi-fi, color, backup, password, storage, or notifications.",
                            )
                        } else {
                            LazyColumn(
                                contentPadding = PaddingValues(horizontal = 16.dp, vertical = 6.dp),
                                verticalArrangement = Arrangement.spacedBy(8.dp),
                            ) {
                                items(searchResults, key = { it.id }) { entry ->
                                    SettingsCategoryRow(
                                        icon = entry.category.icon(),
                                        title = entry.title,
                                        subtitle = "${entry.category.title} • ${entry.subtitle}",
                                        onClick = { selectedCategoryName = entry.category.name },
                                        modifier = Modifier.testTag("settings_search_result_${entry.id}"),
                                    )
                                }
                                item { Spacer(modifier = Modifier.height(16.dp)) }
                            }
                        }
                    } else {
                        LazyColumn(
                            state = overviewListState,
                            contentPadding = PaddingValues(horizontal = 16.dp, vertical = 6.dp),
                            verticalArrangement = Arrangement.spacedBy(8.dp),
                        ) {
                            items(SettingsCategory.entries, key = { it.name }) { category ->
                                SettingsCategoryRow(
                                    icon = category.icon(),
                                    title = category.title,
                                    subtitle = category.subtitle,
                                    onClick = { selectedCategoryName = category.name },
                                    modifier = Modifier.testTag("settings_category_${category.name.lowercase()}"),
                                )
                            }
                            item { Spacer(modifier = Modifier.height(16.dp)) }
                        }
                    }
                }
            } else {
                Column(
                    modifier = Modifier
                        .fillMaxSize()
                        .padding(innerPadding)
                        .verticalScroll(rememberScrollState())
                        .padding(horizontal = 16.dp, vertical = 12.dp)
                        .navigationBarsPadding(),
                    verticalArrangement = Arrangement.spacedBy(12.dp),
                ) {
                    val onNavigateAndClose: (NavDestination) -> Unit = { dest ->
                        onDismiss()
                        onNavigate(dest)
                    }
                    when (selectedCategory) {
                        SettingsCategory.THEME,
                        SettingsCategory.NAVIGATION,
                        SettingsCategory.GALLERY,
                        SettingsCategory.MEDIA_VIEWER,
                        SettingsCategory.EDITORS,
                        SettingsCategory.CONNECTIONS,
                        SettingsCategory.BACKUP_SYNC,
                        SettingsCategory.PEOPLE_AI,
                        -> AppearanceAndMediaSettingsSubpage(
                            category = selectedCategory,
                            uiState = uiState,
                            galleryUiState = galleryUiState,
                            desktopUiState = desktopUiState,
                            syncUiState = syncUiState,
                            peopleUiState = peopleUiState,
                            overlayState = overlayState,
                            appCallbacks = appCallbacks,
                            galleryCallbacks = galleryCallbacks,
                            desktopCallbacks = desktopCallbacks,
                            syncCallbacks = syncCallbacks,
                            onNavigate = onNavigateAndClose,
                            onOpenCustomizer = onOpenCustomizer,
                            onOpenTrash = {
                                onDismiss()
                                onOpenTrash()
                            },
                        )

                        SettingsCategory.WORKERS,
                        SettingsCategory.PRIVACY_SECURITY,
                        SettingsCategory.STORAGE,
                        SettingsCategory.PERFORMANCE,
                        SettingsCategory.NOTIFICATIONS,
                        SettingsCategory.LANGUAGE,
                        SettingsCategory.UPDATES,
                        SettingsCategory.HELP_DIAGNOSTICS,
                        SettingsCategory.ABOUT,
                        -> ConnectivityAndSystemSettingsSubpage(
                            category = selectedCategory,
                            uiState = uiState,
                            galleryUiState = galleryUiState,
                            desktopUiState = desktopUiState,
                            overlayState = overlayState,
                            appCallbacks = appCallbacks,
                            galleryCallbacks = galleryCallbacks,
                            desktopCallbacks = desktopCallbacks,
                            vaultCallbacks = vaultCallbacks,
                            onNavigate = onNavigateAndClose,
                            onOpenVault = {
                                onDismiss()
                                onOpenVault()
                            },
                            onOpenSelfUpdater = {
                                onDismiss()
                                onOpenSelfUpdater()
                            },
                        )
                    }
                    Spacer(modifier = Modifier.height(16.dp))
                }
            }
        }
    }
}

@Composable
private fun SettingsCategoryRow(
    icon: androidx.compose.ui.graphics.vector.ImageVector,
    title: String,
    subtitle: String,
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
) {
    GlassCard(
        onClick = onClick,
        contentPadding = PaddingValues(horizontal = 14.dp, vertical = 12.dp),
        modifier = modifier.fillMaxWidth(),
    ) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(14.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Surface(
                color = MaterialTheme.colorScheme.primaryContainer.copy(alpha = 0.7f),
                shape = RoundedCornerShape(12.dp),
                modifier = Modifier.size(40.dp),
            ) {
                Box(contentAlignment = Alignment.Center) {
                    Icon(
                        imageVector = icon,
                        contentDescription = null,
                        tint = MaterialTheme.colorScheme.onPrimaryContainer,
                        modifier = Modifier.size(20.dp),
                    )
                }
            }
            Column(modifier = Modifier.weight(1f)) {
                Text(
                    text = title,
                    style = MaterialTheme.typography.titleSmall,
                    fontWeight = FontWeight.SemiBold,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
                Text(
                    text = subtitle,
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    maxLines = 2,
                    overflow = TextOverflow.Ellipsis,
                )
            }
            Icon(
                imageVector = Icons.AutoMirrored.Outlined.KeyboardArrowRight,
                contentDescription = null,
                tint = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
    }
}
