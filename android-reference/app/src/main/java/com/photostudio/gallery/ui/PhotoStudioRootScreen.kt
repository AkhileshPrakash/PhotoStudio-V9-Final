package com.photostudio.gallery.ui

import android.app.Activity
import android.view.WindowManager
import androidx.activity.compose.BackHandler
import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.togetherWith
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.outlined.ArrowBack
import androidx.compose.material.icons.outlined.Search
import androidx.compose.material.icons.outlined.Settings
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SegmentedButton
import androidx.compose.material3.SegmentedButtonDefaults
import androidx.compose.material3.SingleChoiceSegmentedButtonRow
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.photostudio.core.model.AppModule
import com.photostudio.core.model.LibraryScope
import com.photostudio.core.model.MediaFilterKind
import com.photostudio.core.model.MediaItem
import com.photostudio.core.model.MediaType
import com.photostudio.core.model.NavDestination
import com.photostudio.core.model.SmartAlbumType
import com.photostudio.gallery.R
import com.photostudio.gallery.RootUiState
import com.photostudio.gallery.cast.CastAndDlnaSheet
import com.photostudio.gallery.ui.designsystem.GlassBackdropCanvas
import com.photostudio.gallery.ui.designsystem.glassContainerColor
import com.photostudio.gallery.ui.designsystem.resolvedGlassContentColor
import com.photostudio.gallery.ui.editor.ComparePhotosScreen
import com.photostudio.gallery.ui.editor.PhotoEditorScreen
import com.photostudio.gallery.ui.editor.SlideshowScreen
import com.photostudio.gallery.ui.editor.VideoEditorScreen
import com.photostudio.gallery.ui.extras.ApkUpdateSheet
import com.photostudio.gallery.ui.extras.DocumentViewerScreen
import com.photostudio.gallery.ui.extras.PhotoMapScreen
import com.photostudio.gallery.ui.gallery.AlbumsScreen
import com.photostudio.gallery.ui.gallery.CopyMoveFolderDialog
import com.photostudio.gallery.ui.gallery.ExifInfoBottomSheet
import com.photostudio.gallery.ui.gallery.FoldersScreen
import com.photostudio.gallery.ui.gallery.GalleryUiState
import com.photostudio.gallery.ui.gallery.MediaViewerScreen
import com.photostudio.gallery.ui.gallery.MultiSelectActionBar
import com.photostudio.gallery.ui.gallery.PickAlbumDialog
import com.photostudio.gallery.ui.gallery.RenameMediaDialog
import com.photostudio.gallery.ui.gallery.TimelineScreen
import com.photostudio.gallery.ui.gallery.TrashManagementSheet
import com.photostudio.gallery.ui.pc.DesktopConnectionUiState
import com.photostudio.gallery.ui.pc.PcControllerScreen
import com.photostudio.gallery.ui.pc.PcScopeContent
import com.photostudio.gallery.ui.pc.PcVideoToPictureSheet
import com.photostudio.gallery.ui.people.PeopleScreen
import com.photostudio.gallery.ui.people.PeopleUiState
import com.photostudio.gallery.ui.sync.SyncScreen
import com.photostudio.gallery.ui.sync.SyncUiState
import com.photostudio.gallery.ui.theme.PhotoStudioDesign
import com.photostudio.gallery.ui.vault.PrivateVaultScreen
import com.photostudio.gallery.ui.vault.PrivateVaultUiState

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun PhotoStudioRootScreen(
    uiState: RootUiState,
    galleryUiState: GalleryUiState,
    desktopUiState: DesktopConnectionUiState,
    syncUiState: SyncUiState,
    peopleUiState: PeopleUiState,
    vaultUiState: PrivateVaultUiState,
    overlayState: RootOverlayState,
    collections: GalleryCollectionsState,
    appCallbacks: RootAppCallbacks,
    galleryCallbacks: GalleryCallbacks,
    desktopCallbacks: DesktopCallbacks,
    syncCallbacks: SyncCallbacks,
    peopleCallbacks: PeopleCallbacks,
    vaultCallbacks: VaultCallbacks,
    extrasCallbacks: ExtrasCallbacks,
) {
    var userNavigated by rememberSaveable { mutableStateOf(false) }
    var startupApplied by rememberSaveable { mutableStateOf(false) }
    var selectedDestination by rememberSaveable {
        mutableStateOf(uiState.preferences.startupTab)
    }
    LaunchedEffect(uiState.preferences.startupTab, uiState.preferences.installationId) {
        if (!startupApplied && !userNavigated && (uiState.preferences.installationId.isNotBlank() || uiState.preferences.startupTab != NavDestination.GALLERY)) {
            selectedDestination = uiState.preferences.startupTab
            startupApplied = true
        }
    }
    var viewerInitialIndex by remember { mutableStateOf<Int?>(null) }
    var viewerIsRemote by remember { mutableStateOf(false) }
    var showTrashSheet by remember { mutableStateOf(false) }
    var showVaultOverlay by remember { mutableStateOf(false) }
    var showMapOverlay by remember { mutableStateOf(false) }
    var showUpdateSheet by remember { mutableStateOf(false) }
    var showSettingsOverlay by remember { mutableStateOf(false) }
    var showModuleCustomizer by remember { mutableStateOf(false) }
    var showGlobalSearch by remember { mutableStateOf(false) }
    var activePhotoEditorItem by remember { mutableStateOf<MediaItem?>(null) }
    var activeVideoEditorItem by remember { mutableStateOf<MediaItem?>(null) }
    var slideshowStartIndex by remember { mutableStateOf<Int?>(null) }
    var comparePair by remember { mutableStateOf<Pair<MediaItem, MediaItem>?>(null) }
    var pendingPickAlbumIds by remember { mutableStateOf<List<Long>?>(null) }
    var pendingRenameItem by remember { mutableStateOf<MediaItem?>(null) }
    var pendingCopyMoveIds by remember { mutableStateOf<List<Long>?>(null) }

    val snackbarHostState = remember { SnackbarHostState() }
    RootSnackbarEffects(
        snackbarHostState = snackbarHostState,
        galleryMessage = galleryUiState.snackbarMessage,
        desktopMessage = desktopUiState.statusMessage,
        syncMessage = syncUiState.statusMessage,
        peopleMessage = peopleUiState.statusMessage,
        vaultMessage = vaultUiState.statusMessage,
        onConsumeGallery = galleryCallbacks.onConsumeSnackbar,
        onConsumeDesktop = desktopCallbacks.onConsumePcMessages,
        onConsumeSync = syncCallbacks.onConsumeSyncMessages,
        onConsumePeople = peopleCallbacks.onConsumePeopleMessages,
        onConsumeVault = vaultCallbacks.onConsumeVaultMessages,
    )

    val hiddenModules = uiState.preferences.hiddenModules
    val pinnedTabs = remember(uiState.preferences.pinnedNavDestinations, hiddenModules) {
        uiState.preferences.pinnedNavDestinations.filter { dest ->
            val mod = AppModule.entries.firstOrNull { it.navDestination == dest }
            mod == null || !hiddenModules.contains(mod)
        }.ifEmpty { listOf(NavDestination.GALLERY, NavDestination.MORE) }
    }
    val columnCount = uiState.preferences.galleryColumnCount

    val view = LocalView.current
    DisposableEffect(showVaultOverlay) {
        val window = (view.context as? Activity)?.window
        if (showVaultOverlay) {
            window?.addFlags(WindowManager.LayoutParams.FLAG_SECURE)
        } else {
            window?.clearFlags(WindowManager.LayoutParams.FLAG_SECURE)
        }
        onDispose {
            window?.clearFlags(WindowManager.LayoutParams.FLAG_SECURE)
        }
    }

    val handleOpenModule: (AppModule) -> Unit = { mod ->
        launchBentoModule(
            module = mod,
            onNavigate = {
                userNavigated = true
                selectedDestination = it
            },
            onOpenPrivateVault = { showVaultOverlay = true },
            onOpenMap = {
                galleryCallbacks.onLoadPhotoLocations()
                showMapOverlay = true
            },
            onOpenSelfUpdater = { showUpdateSheet = true },
            onOpenSettings = { showSettingsOverlay = true },
            onOpenFavorites = {
                galleryCallbacks.onFilterSelected(MediaFilterKind.FAVORITES)
                selectedDestination = NavDestination.GALLERY
            },
            onOpenVideos = {
                galleryCallbacks.onFilterSelected(MediaFilterKind.VIDEOS)
                selectedDestination = NavDestination.GALLERY
            },
            onOpenMemories = {
                galleryCallbacks.onOpenSmartAlbum(SmartAlbumType.RECENT_30_DAYS)
                selectedDestination = NavDestination.ALBUMS
            },
            onScanLocalDuplicates = galleryCallbacks.onScanLocalDuplicates,
            onRunConnectionDiagnostics = desktopCallbacks.onRunConnectionDiagnostics,
        )
    }

    GlassBackdropCanvas(modifier = Modifier.fillMaxSize()) {
        BoxWithConstraints(modifier = Modifier.fillMaxSize()) {
            val useNavigationRail = maxWidth >= 840.dp

            Scaffold(
                containerColor = Color.Transparent,
                modifier = Modifier.fillMaxSize(),
                snackbarHost = { SnackbarHost(hostState = snackbarHostState) },
                topBar = {
                    RootTopBar(
                        uiState = uiState,
                        galleryUiState = galleryUiState,
                        desktopUiState = desktopUiState,
                        collections = collections,
                        appCallbacks = appCallbacks,
                        galleryCallbacks = galleryCallbacks,
                        vaultCallbacks = vaultCallbacks,
                        onOpenGlobalSearch = { showGlobalSearch = true },
                        onOpenSettings = { showSettingsOverlay = true },
                        onPickAlbum = { pendingPickAlbumIds = it },
                        onCopyMove = { pendingCopyMoveIds = it },
                        onCompare = { pair -> comparePair = pair },
                    )
                },
                bottomBar = {
                    if (!useNavigationRail) {
                        PhotoStudioBottomNavigation(
                            destinations = pinnedTabs,
                            selectedDestination = selectedDestination,
                            onSelectDestination = { userNavigated = true; selectedDestination = it },
                            hiddenModules = hiddenModules,
                            onOpenModule = handleOpenModule,
                        )
                    }
                },
            ) { innerPadding ->
            Row(
                modifier = Modifier
                    .fillMaxSize()
                    .padding(innerPadding),
            ) {
                if (useNavigationRail) {
                    PhotoStudioNavigationRail(
                        destinations = pinnedTabs,
                        selectedDestination = selectedDestination,
                        onSelectDestination = { userNavigated = true; selectedDestination = it },
                    )
                }

                RootTabContent(
                    selectedDestination = selectedDestination,
                    onSelectDestination = { userNavigated = true; selectedDestination = it },
                    uiState = uiState,
                    galleryUiState = galleryUiState,
                    desktopUiState = desktopUiState,
                    syncUiState = syncUiState,
                    peopleUiState = peopleUiState,
                    collections = collections,
                    columnCount = columnCount,
                    appCallbacks = appCallbacks,
                    galleryCallbacks = galleryCallbacks,
                    desktopCallbacks = desktopCallbacks,
                    syncCallbacks = syncCallbacks,
                    peopleCallbacks = peopleCallbacks,
                    onOpenViewer = { idx, remote ->
                        viewerIsRemote = remote
                        viewerInitialIndex = idx
                    },
                    onOpenTrash = { showTrashSheet = true },
                    onOpenVault = { showVaultOverlay = true },
                    onOpenMap = {
                        galleryCallbacks.onLoadPhotoLocations()
                        showMapOverlay = true
                    },
                    onOpenPdfPicker = extrasCallbacks.onPickPdfDocument,
                    onOpenSelfUpdater = { showUpdateSheet = true },
                    onOpenSettings = { showSettingsOverlay = true },
                    onOpenModuleCustomizer = { showModuleCustomizer = true },
                    onCompareDuplicateItems = { left, right -> comparePair = Pair(left, right) },
                    modifier = Modifier
                        .weight(1f)
                        .fillMaxHeight(),
                )
            }
        }
        }
    }

    PhotoStudioOverlays(
        uiState = uiState,
        galleryUiState = galleryUiState,
        desktopUiState = desktopUiState,
        syncUiState = syncUiState,
        peopleUiState = peopleUiState,
        vaultUiState = vaultUiState,
        overlayState = overlayState,
        collections = collections,
        viewerInitialIndex = viewerInitialIndex,
        viewerIsRemote = viewerIsRemote,
        showTrashSheet = showTrashSheet,
        showVaultOverlay = showVaultOverlay,
        showMapOverlay = showMapOverlay,
        showUpdateSheet = showUpdateSheet,
        showSettingsOverlay = showSettingsOverlay,
        showModuleCustomizer = showModuleCustomizer,
        showGlobalSearch = showGlobalSearch,
        activePhotoEditorItem = activePhotoEditorItem,
        activeVideoEditorItem = activeVideoEditorItem,
        slideshowStartIndex = slideshowStartIndex,
        comparePair = comparePair,
        pendingPickAlbumIds = pendingPickAlbumIds,
        pendingRenameItem = pendingRenameItem,
        pendingCopyMoveIds = pendingCopyMoveIds,
        appCallbacks = appCallbacks,
        galleryCallbacks = galleryCallbacks,
        desktopCallbacks = desktopCallbacks,
        syncCallbacks = syncCallbacks,
        peopleCallbacks = peopleCallbacks,
        vaultCallbacks = vaultCallbacks,
        extrasCallbacks = extrasCallbacks,
        onSelectDestination = { userNavigated = true; selectedDestination = it },
        onDismissViewer = { viewerInitialIndex = null },
        onOpenViewer = { idx, remote ->
            viewerIsRemote = remote
            viewerInitialIndex = idx
        },
        onOpenPhotoEditor = { activePhotoEditorItem = it },
        onDismissPhotoEditor = { activePhotoEditorItem = null },
        onOpenVideoEditor = { activeVideoEditorItem = it },
        onDismissVideoEditor = { activeVideoEditorItem = null },
        onOpenSlideshow = { slideshowStartIndex = it },
        onDismissSlideshow = { slideshowStartIndex = null },
        onDismissCompare = { comparePair = null },
        onDismissTrash = { showTrashSheet = false },
        onOpenTrash = { showTrashSheet = true },
        onDismissVault = { showVaultOverlay = false },
        onOpenVault = { showVaultOverlay = true },
        onDismissMap = { showMapOverlay = false },
        onDismissUpdateSheet = { showUpdateSheet = false },
        onOpenUpdateSheet = { showUpdateSheet = true },
        onDismissSettings = { showSettingsOverlay = false },
        onOpenModuleCustomizer = { showModuleCustomizer = true },
        onDismissModuleCustomizer = { showModuleCustomizer = false },
        onDismissGlobalSearch = { showGlobalSearch = false },
        onRequestPickAlbum = { pendingPickAlbumIds = it },
        onRequestRename = { pendingRenameItem = it },
        onRequestCopyMove = { pendingCopyMoveIds = it },
        hiddenModules = hiddenModules,
        onOpenModule = handleOpenModule,
    )
}

@Composable
private fun RootSnackbarEffects(
    snackbarHostState: SnackbarHostState,
    galleryMessage: String?,
    desktopMessage: String?,
    syncMessage: String?,
    peopleMessage: String?,
    vaultMessage: String?,
    onConsumeGallery: () -> Unit,
    onConsumeDesktop: () -> Unit,
    onConsumeSync: () -> Unit,
    onConsumePeople: () -> Unit,
    onConsumeVault: () -> Unit,
) {
    LaunchedEffect(galleryMessage) {
        val msg = galleryMessage ?: return@LaunchedEffect
        snackbarHostState.showSnackbar(msg)
        onConsumeGallery()
    }
    LaunchedEffect(desktopMessage) {
        val msg = desktopMessage ?: return@LaunchedEffect
        snackbarHostState.showSnackbar(msg)
        onConsumeDesktop()
    }
    LaunchedEffect(syncMessage) {
        val msg = syncMessage ?: return@LaunchedEffect
        snackbarHostState.showSnackbar(msg)
        onConsumeSync()
    }
    LaunchedEffect(peopleMessage) {
        val msg = peopleMessage ?: return@LaunchedEffect
        snackbarHostState.showSnackbar(msg)
        onConsumePeople()
    }
    LaunchedEffect(vaultMessage) {
        val msg = vaultMessage ?: return@LaunchedEffect
        snackbarHostState.showSnackbar(msg)
        onConsumeVault()
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun RootTopBar(
    uiState: RootUiState,
    galleryUiState: GalleryUiState,
    desktopUiState: DesktopConnectionUiState,
    collections: GalleryCollectionsState,
    appCallbacks: RootAppCallbacks,
    galleryCallbacks: GalleryCallbacks,
    vaultCallbacks: VaultCallbacks,
    onOpenGlobalSearch: () -> Unit,
    onOpenSettings: () -> Unit,
    onPickAlbum: (List<Long>) -> Unit,
    onCopyMove: (List<Long>) -> Unit,
    onCompare: (Pair<MediaItem, MediaItem>) -> Unit,
) {
    if (galleryUiState.selectedIds.isNotEmpty()) {
        val selectedItems = collections.viewerItems.filter { it.id.toLongOrNull() in galleryUiState.selectedIds }
        MultiSelectActionBar(
            selectedCount = galleryUiState.selectedIds.size,
            onClearSelection = galleryCallbacks.onClearSelection,
            onSelectAll = galleryCallbacks.onSelectAllVisible,
            onShare = { galleryCallbacks.onShareItems(selectedItems) },
            onFavorite = {
                val allFav = selectedItems.isNotEmpty() && selectedItems.all { it.isFavorite }
                galleryCallbacks.onToggleFavorite(galleryUiState.selectedIds.toList(), !allFav)
            },
            onAddToAlbum = { onPickAlbum(galleryUiState.selectedIds.toList()) },
            onCopyMove = { onCopyMove(galleryUiState.selectedIds.toList()) },
            onTrash = { galleryCallbacks.onMoveToTrash(galleryUiState.selectedIds.toList()) },
            onLockInVault = {
                vaultCallbacks.onLockItemsIntoVault(selectedItems, true)
                galleryCallbacks.onClearSelection()
            },
            onHideSelected = galleryCallbacks.onHideSelectedMedia,
            onUploadSelectedToPc = if (desktopUiState.pairedSession != null) {
                {
                    galleryCallbacks.onBatchUploadToPc(selectedItems)
                    galleryCallbacks.onClearSelection()
                }
            } else {
                null
            },
            onCompare = if (selectedItems.size == 2) {
                {
                    onCompare(selectedItems[0] to selectedItems[1])
                    galleryCallbacks.onClearSelection()
                }
            } else {
                null
            },
        )
    } else {
        val statusDotColor = when {
            desktopUiState.isConnected -> PhotoStudioDesign.tokens.status.success
            desktopUiState.pairedSession != null -> PhotoStudioDesign.tokens.status.warning
            else -> MaterialTheme.colorScheme.outline
        }
        val navContainer = glassContainerColor(isNav = true)
        val navFg = resolvedGlassContentColor(navContainer)
        TopAppBar(
            colors = TopAppBarDefaults.topAppBarColors(
                containerColor = navContainer,
                titleContentColor = navFg,
                navigationIconContentColor = navFg,
                actionIconContentColor = navFg,
            ),
            title = {
                Column {
                    Row(
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(6.dp),
                    ) {
                        Text(
                            text = stringResource(R.string.app_name),
                            style = MaterialTheme.typography.titleLarge,
                            fontWeight = FontWeight.Bold,
                        )
                        Box(
                            modifier = Modifier
                                .size(8.dp)
                                .clip(CircleShape)
                                .background(statusDotColor),
                        )
                    }
                    val caps = uiState.capabilities
                    if (caps != null) {
                        val pcBadge = when {
                            desktopUiState.pairedSession == null -> ""
                            desktopUiState.isMockMode -> " • PC Mock"
                            desktopUiState.isConnected -> " • PC Online"
                            else -> " • PC Paired"
                        }
                        Text(
                            text = if (caps.isIsolatedProfile) {
                                "${stringResource(R.string.profile_isolated)}$pcBadge"
                            } else {
                                "${collections.activeCount} items$pcBadge"
                            },
                            style = MaterialTheme.typography.labelSmall,
                            color = MaterialTheme.colorScheme.primary,
                        )
                    }
                }
            },
            actions = {
                IconButton(onClick = onOpenGlobalSearch) {
                    Icon(Icons.Outlined.Search, contentDescription = "Global Search")
                }
                IconButton(onClick = onOpenSettings) {
                    Icon(Icons.Outlined.Settings, contentDescription = "Settings")
                }
                SingleChoiceSegmentedButtonRow(
                    modifier = Modifier.padding(end = 10.dp),
                ) {
                    LibraryScope.entries.forEachIndexed { index, scope ->
                        SegmentedButton(
                            selected = uiState.preferences.lastLibraryScope == scope,
                            onClick = { appCallbacks.onLibraryScopeSelected(scope) },
                            shape = SegmentedButtonDefaults.itemShape(
                                index = index,
                                count = LibraryScope.entries.size,
                            ),
                        ) {
                            Text(
                                text = when (scope) {
                                    LibraryScope.PHONE -> stringResource(R.string.library_phone)
                                    LibraryScope.PC -> stringResource(R.string.library_pc)
                                },
                                style = MaterialTheme.typography.labelSmall,
                            )
                        }
                    }
                }
            },
        )
    }
}

@Composable
private fun RootTabContent(
    selectedDestination: NavDestination,
    onSelectDestination: (NavDestination) -> Unit,
    uiState: RootUiState,
    galleryUiState: GalleryUiState,
    desktopUiState: DesktopConnectionUiState,
    syncUiState: SyncUiState,
    peopleUiState: PeopleUiState,
    collections: GalleryCollectionsState,
    columnCount: Int,
    appCallbacks: RootAppCallbacks,
    galleryCallbacks: GalleryCallbacks,
    desktopCallbacks: DesktopCallbacks,
    syncCallbacks: SyncCallbacks,
    peopleCallbacks: PeopleCallbacks,
    onOpenViewer: (index: Int, isRemote: Boolean) -> Unit,
    onOpenTrash: () -> Unit,
    onOpenVault: () -> Unit,
    onOpenMap: () -> Unit,
    onOpenPdfPicker: () -> Unit,
    onOpenSelfUpdater: () -> Unit,
    onOpenSettings: () -> Unit,
    onOpenModuleCustomizer: () -> Unit,
    onCompareDuplicateItems: (MediaItem, MediaItem) -> Unit,
    modifier: Modifier = Modifier,
) {
    val motionDuration = PhotoStudioDesign.tokens.motionDuration(180)
    AnimatedContent(
        targetState = Triple(selectedDestination, uiState.preferences.lastLibraryScope, desktopUiState.pairedSession != null),
        transitionSpec = { fadeIn(tween(motionDuration)) togetherWith fadeOut(tween((motionDuration * 0.8f).toInt())) },
        label = "root_tab_transition",
        modifier = modifier,
    ) { (dest, scope, _) ->
        val isPcScope = scope == LibraryScope.PC
        if (isPcScope && dest in setOf(NavDestination.GALLERY, NavDestination.ALBUMS, NavDestination.FOLDERS)) {
            PcScopeContent(
                destination = dest,
                uiState = desktopUiState,
                columnCount = columnCount,
                onNavigateToPairing = { onSelectDestination(NavDestination.PC_CONTROLLER) },
                onRefresh = desktopCallbacks.onRefreshRemote,
                onFilterChanged = desktopCallbacks.onRemoteFilterChanged,
                onSearchChanged = desktopCallbacks.onRemoteSearchChanged,
                onClearFolderFilter = desktopCallbacks.onClearRemoteFolder,
                onClearAlbumFilter = desktopCallbacks.onClearRemoteAlbum,
                onSelectFolder = { path ->
                    desktopCallbacks.onSelectRemoteFolder(path)
                    onSelectDestination(NavDestination.GALLERY)
                },
                onSelectAlbum = { album ->
                    desktopCallbacks.onSelectRemoteAlbum(album)
                    onSelectDestination(NavDestination.GALLERY)
                },
                onLoadMore = desktopCallbacks.onLoadMoreRemote,
                onOpenRemoteViewer = { idx -> onOpenViewer(idx, true) },
                onCreateOrRenameAlbum = desktopCallbacks.onCreateOrRenameRemoteAlbum,
                onMoveToTrash = desktopCallbacks.onMoveRemoteToTrash,
                onOpenV2p = desktopCallbacks.onOpenV2p,
                modifier = Modifier.fillMaxSize(),
            )
        } else {
            when (dest) {
                NavDestination.GALLERY -> TimelineScreen(
                    uiState = galleryUiState,
                    timelineItems = collections.timelineItems,
                    columnCount = columnCount,
                    trashCount = collections.trashCount,
                    onRequestPermissions = galleryCallbacks.onRequestMediaPermissions,
                    onSearchChanged = galleryCallbacks.onSearchChanged,
                    onFilterSelected = galleryCallbacks.onFilterSelected,
                    onSortSelected = galleryCallbacks.onSortSelected,
                    onColumnCountChanged = galleryCallbacks.onColumnCountChanged,
                    onOpenTrash = onOpenTrash,
                    onRefresh = galleryCallbacks.onRefreshCatalog,
                    onClearBucketFilter = galleryCallbacks.onCloseBucket,
                    onMediaClick = { item ->
                        val idx = collections.viewerItems.indexOfFirst { it.id == item.id }.coerceAtLeast(0)
                        onOpenViewer(idx, false)
                    },
                    onMediaLongClick = { item ->
                        item.id.toLongOrNull()?.let(galleryCallbacks.onToggleSelection)
                    },
                    layoutMode = uiState.preferences.galleryLayoutMode,
                    groupingMode = uiState.preferences.timelineGrouping,
                    showMediaBadges = uiState.preferences.showMediaBadges,
                    onLayoutModeSelected = appCallbacks.onGalleryLayoutModeSelected,
                    onGroupingModeSelected = appCallbacks.onTimelineGroupingSelected,
                    modifier = Modifier.fillMaxSize(),
                )

                NavDestination.ALBUMS -> AlbumsScreen(
                    logicalAlbums = collections.logicalAlbums,
                    deviceBuckets = collections.buckets,
                    smartAlbums = galleryUiState.smartAlbums,
                    activeSmartAlbumType = galleryUiState.activeSmartAlbumType,
                    smartAlbumItems = galleryUiState.smartAlbumItems,
                    activeLogicalAlbum = galleryUiState.activeLogicalAlbum,
                    albumMedia = collections.albumMediaItems,
                    columnCount = columnCount,
                    selectedIds = galleryUiState.selectedIds,
                    showHiddenAlbums = uiState.preferences.showHiddenAlbums,
                    onToggleShowHidden = galleryCallbacks.onToggleShowHiddenAlbums,
                    onCreateAlbum = galleryCallbacks.onCreateLogicalAlbum,
                    onTogglePinAlbum = galleryCallbacks.onTogglePinAlbum,
                    onToggleHideLogicalAlbum = galleryCallbacks.onToggleHideLogicalAlbum,
                    onToggleHideBucket = galleryCallbacks.onToggleHideBucket,
                    onDeleteAlbum = galleryCallbacks.onDeleteAlbum,
                    onOpenLogicalAlbum = galleryCallbacks.onOpenLogicalAlbum,
                    onCloseLogicalAlbum = galleryCallbacks.onCloseLogicalAlbum,
                    onOpenSmartAlbum = galleryCallbacks.onOpenSmartAlbum,
                    onCloseSmartAlbum = galleryCallbacks.onCloseSmartAlbum,
                    onOpenBucket = { bucket ->
                        galleryCallbacks.onOpenBucket(bucket)
                        onSelectDestination(NavDestination.GALLERY)
                    },
                    onMediaClick = { item ->
                        val idx = collections.viewerItems.indexOfFirst { it.id == item.id }.coerceAtLeast(0)
                        onOpenViewer(idx, false)
                    },
                    onMediaLongClick = { item ->
                        item.id.toLongOrNull()?.let(galleryCallbacks.onToggleSelection)
                    },
                    modifier = Modifier.fillMaxSize(),
                )

                NavDestination.FOLDERS -> FoldersScreen(
                    deviceBuckets = collections.buckets,
                    safFolders = collections.safFolders,
                    showHiddenAlbums = uiState.preferences.showHiddenAlbums,
                    isPairedToPc = desktopUiState.pairedSession != null,
                    onAddSafFolder = galleryCallbacks.onAddSafFolder,
                    onRemoveSafFolder = galleryCallbacks.onRemoveSafFolder,
                    onOpenBucket = { bucket ->
                        galleryCallbacks.onOpenBucket(bucket)
                        onSelectDestination(NavDestination.GALLERY)
                    },
                    onToggleHideBucket = galleryCallbacks.onToggleHideBucket,
                    onBackupBucket = galleryCallbacks.onBackupBucketToPc,
                    modifier = Modifier.fillMaxSize(),
                )

                NavDestination.SYNC -> SyncScreen(
                    uiState = syncUiState,
                    onSetWifiOnly = syncCallbacks.onSetWifiOnlySync,
                    onSetAutoBackup = syncCallbacks.onSetAutoBackup,
                    onSetChargingOnly = syncCallbacks.onSetChargingOnlySync,
                    onSetConflictPolicy = syncCallbacks.onSetConflictPolicy,
                    onSyncNow = syncCallbacks.onSyncNow,
                    onEnqueueBackgroundWork = syncCallbacks.onEnqueueBackgroundSync,
                    onCreateRule = syncCallbacks.onCreateSyncRule,
                    onToggleRule = syncCallbacks.onToggleSyncRule,
                    onPauseTransfer = syncCallbacks.onPauseTransfer,
                    onResumeTransfer = syncCallbacks.onResumeTransfer,
                    onCancelTransfer = syncCallbacks.onCancelTransfer,
                    onPreviewTransfer = syncCallbacks.onPreviewTransfer,
                    onClearPreview = syncCallbacks.onClearTransferPreview,
                    onRefreshHistory = syncCallbacks.onRefreshSyncHistory,
                    onClearTombstone = syncCallbacks.onClearTombstone,
                    onNavigateToPairing = { onSelectDestination(NavDestination.PC_CONTROLLER) },
                    onStageRelay = syncCallbacks.onStageRelay,
                    onDownloadRelay = syncCallbacks.onDownloadRelay,
                    modifier = Modifier.fillMaxSize(),
                )

                NavDestination.PEOPLE -> PeopleScreen(
                    uiState = peopleUiState,
                    onRefresh = peopleCallbacks.onRefreshPeople,
                    onSelectPerson = peopleCallbacks.onSelectPerson,
                    onDecideReview = peopleCallbacks.onDecideReview,
                    onBulkReview = peopleCallbacks.onBulkReview,
                    onAddExactReference = peopleCallbacks.onAddExactReference,
                    onMutateReference = peopleCallbacks.onMutateReference,
                    onVerifyProfile = peopleCallbacks.onVerifyProfile,
                    onCreateGroup = peopleCallbacks.onCreatePersonGroup,
                    onToggleSubscription = peopleCallbacks.onTogglePersonSubscription,
                    onStartScanTask = peopleCallbacks.onStartFaceScanTask,
                    onViewPersonPhotos = { person ->
                        peopleCallbacks.onViewPersonPhotos(person)
                        onSelectDestination(NavDestination.GALLERY)
                    },
                    onNavigateToPairing = { onSelectDestination(NavDestination.PC_CONTROLLER) },
                    modifier = Modifier.fillMaxSize(),
                )

                NavDestination.PC_CONTROLLER -> PcControllerScreen(
                    uiState = desktopUiState,
                    installationType = uiState.installationType,
                    onStartDiscovery = desktopCallbacks.onStartLanDiscovery,
                    onPairManual = desktopCallbacks.onPairManual,
                    onPairQr = desktopCallbacks.onPairQr,
                    onActivateMockMode = desktopCallbacks.onActivateMockMode,
                    onReconnect = desktopCallbacks.onReconnectPc,
                    onDisconnect = desktopCallbacks.onDisconnectPc,
                    onUpgradeLegacyPin = desktopCallbacks.onUpgradeLegacyPin,
                    onSwitchRememberedController = desktopCallbacks.onSwitchRememberedController,
                    onForgetRememberedController = desktopCallbacks.onForgetRememberedController,
                    onRenewToken = desktopCallbacks.onRenewPcToken,
                    onUnpair = desktopCallbacks.onUnpairPc,
                    onAutoReconnectChanged = desktopCallbacks.onAutoReconnectChanged,
                    onRefreshOps = desktopCallbacks.onRefreshPcOps,
                    onCreateTask = desktopCallbacks.onCreatePcTask,
                    onTaskAction = desktopCallbacks.onPcTaskAction,
                    onSendWol = desktopCallbacks.onSendPcWol,
                    onRestoreRemoteTrash = desktopCallbacks.onRestoreRemoteTrash,
                    onMoveRemoteToFolder = desktopCallbacks.onMoveRemoteToFolder,
                    onMutateAlbumItems = desktopCallbacks.onMutatePcAlbumItems,
                    onSetOnlineTaskManagerEnabled = desktopCallbacks.onSetOnlineTaskManagerEnabled,
                    onProbeOnlineTaskManager = desktopCallbacks.onProbeOnlineTaskManager,
                    modifier = Modifier.fillMaxSize(),
                )

                NavDestination.MORE -> MoreFoundationScreen(
                    uiState = uiState,
                    galleryUiState = galleryUiState,
                    desktopUiState = desktopUiState,
                    trashCount = collections.trashCount,
                    onNavigate = onSelectDestination,
                    onOpenPrivateVault = onOpenVault,
                    onOpenMap = onOpenMap,
                    onOpenTrash = onOpenTrash,
                    onOpenPdfPicker = onOpenPdfPicker,
                    onOpenSelfUpdater = onOpenSelfUpdater,
                    onOpenSettings = onOpenSettings,
                    onOpenModuleCustomizer = onOpenModuleCustomizer,
                    onOpenFavorites = {
                        galleryCallbacks.onFilterSelected(MediaFilterKind.FAVORITES)
                        onSelectDestination(NavDestination.GALLERY)
                    },
                    onOpenVideos = {
                        galleryCallbacks.onFilterSelected(MediaFilterKind.VIDEOS)
                        onSelectDestination(NavDestination.GALLERY)
                    },
                    onOpenMemories = {
                        galleryCallbacks.onOpenSmartAlbum(SmartAlbumType.RECENT_30_DAYS)
                        onSelectDestination(NavDestination.ALBUMS)
                    },
                    onRefreshStorage = galleryCallbacks.onRefreshStorage,
                    onClearThumbnailCache = galleryCallbacks.onClearThumbnailCache,
                    onScanLocalDuplicates = galleryCallbacks.onScanLocalDuplicates,
                    onCompareDuplicateItems = onCompareDuplicateItems,
                    onTrashDuplicateItem = { item -> item.id.toLongOrNull()?.let { galleryCallbacks.onMoveToTrash(listOf(it)) } },
                    onRunConnectionDiagnostics = desktopCallbacks.onRunConnectionDiagnostics,
                    modifier = Modifier.fillMaxSize(),
                )
            }
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun PhotoStudioOverlays(
    uiState: RootUiState,
    galleryUiState: GalleryUiState,
    desktopUiState: DesktopConnectionUiState,
    syncUiState: SyncUiState,
    peopleUiState: PeopleUiState,
    vaultUiState: PrivateVaultUiState,
    overlayState: RootOverlayState,
    collections: GalleryCollectionsState,
    viewerInitialIndex: Int?,
    viewerIsRemote: Boolean,
    showTrashSheet: Boolean,
    showVaultOverlay: Boolean,
    showMapOverlay: Boolean,
    showUpdateSheet: Boolean,
    showSettingsOverlay: Boolean,
    showModuleCustomizer: Boolean,
    showGlobalSearch: Boolean,
    activePhotoEditorItem: MediaItem?,
    activeVideoEditorItem: MediaItem?,
    slideshowStartIndex: Int?,
    comparePair: Pair<MediaItem, MediaItem>?,
    pendingPickAlbumIds: List<Long>?,
    pendingRenameItem: MediaItem?,
    pendingCopyMoveIds: List<Long>?,
    appCallbacks: RootAppCallbacks,
    galleryCallbacks: GalleryCallbacks,
    desktopCallbacks: DesktopCallbacks,
    syncCallbacks: SyncCallbacks,
    peopleCallbacks: PeopleCallbacks,
    vaultCallbacks: VaultCallbacks,
    extrasCallbacks: ExtrasCallbacks,
    onSelectDestination: (NavDestination) -> Unit,
    onDismissViewer: () -> Unit,
    onOpenViewer: (index: Int, isRemote: Boolean) -> Unit,
    onOpenPhotoEditor: (MediaItem) -> Unit,
    onDismissPhotoEditor: () -> Unit,
    onOpenVideoEditor: (MediaItem) -> Unit,
    onDismissVideoEditor: () -> Unit,
    onOpenSlideshow: (Int) -> Unit,
    onDismissSlideshow: () -> Unit,
    onDismissCompare: () -> Unit,
    onDismissTrash: () -> Unit,
    onOpenTrash: () -> Unit,
    onDismissVault: () -> Unit,
    onOpenVault: () -> Unit,
    onDismissMap: () -> Unit,
    onDismissUpdateSheet: () -> Unit,
    onOpenUpdateSheet: () -> Unit,
    onDismissSettings: () -> Unit,
    onOpenModuleCustomizer: () -> Unit,
    onDismissModuleCustomizer: () -> Unit,
    onDismissGlobalSearch: () -> Unit,
    onRequestPickAlbum: (List<Long>?) -> Unit,
    onRequestRename: (MediaItem?) -> Unit,
    onRequestCopyMove: (List<Long>?) -> Unit,
    hiddenModules: Set<AppModule>,
    onOpenModule: (AppModule) -> Unit,
) {
    viewerInitialIndex?.let { initialIdx ->
        val activeViewerItems = if (viewerIsRemote) collections.remoteViewerItems else collections.viewerItems
        MediaViewerScreen(
            items = activeViewerItems,
            initialIndex = initialIdx,
            remoteCallFactory = collections.remoteCallFactory,
            onDismiss = onDismissViewer,
            onToggleFavorite = { item ->
                item.id.toLongOrNull()?.let { id -> galleryCallbacks.onToggleFavorite(listOf(id), !item.isFavorite) }
            },
            onShare = { item -> galleryCallbacks.onShareItems(listOf(item)) },
            onRename = { item -> onRequestRename(item) },
            onCopyMove = { item -> item.id.toLongOrNull()?.let { onRequestCopyMove(listOf(it)) } },
            onAddToAlbum = { item -> item.id.toLongOrNull()?.let { onRequestPickAlbum(listOf(it)) } },
            onShowInfo = { item ->
                if (viewerIsRemote) desktopCallbacks.onInspectRemoteDetails(item) else galleryCallbacks.onLoadExif(item)
            },
            onMoveToTrash = { item ->
                if (viewerIsRemote) {
                    item.id.toLongOrNull()?.let { desktopCallbacks.onMoveRemoteToTrash(listOf(it)) }
                } else {
                    item.id.toLongOrNull()?.let { galleryCallbacks.onMoveToTrash(listOf(it)) }
                }
                onDismissViewer()
            },
            onDownloadOriginal = desktopCallbacks.onDownloadRemoteOriginal,
            onOpenVideoToPicture = if (viewerIsRemote && desktopUiState.capabilities?.supportsVideoToPicture == true) {
                { item ->
                    val target = desktopUiState.remoteMediaItems.firstOrNull { it.id.toString() == item.id }
                    onDismissViewer()
                    desktopCallbacks.onOpenV2p(target)
                }
            } else {
                null
            },
            onEdit = { item ->
                onDismissViewer()
                if (item.mediaType == MediaType.VIDEO) {
                    onOpenVideoEditor(item)
                } else {
                    onOpenPhotoEditor(item)
                }
            },
            onLockInVault = { item ->
                vaultCallbacks.onLockItemsIntoVault(listOf(item), true)
                onDismissViewer()
            },
            onSlideshow = { pageIdx ->
                onDismissViewer()
                onOpenSlideshow(pageIdx)
            },
            onUploadToPc = { item -> syncCallbacks.onUploadSingleMediaToPc(item) },
            castUiState = overlayState.castUiState,
            onOpenCastSheet = extrasCallbacks.onOpenCastSheet,
            onToggleCastPlayPause = extrasCallbacks.onToggleCastPlayPause,
            onStopCast = extrasCallbacks.onStopCastDisconnect,
        )
    }

    activePhotoEditorItem?.let { item ->
        PhotoEditorScreen(
            item = item,
            isPairedToPc = desktopUiState.pairedSession != null,
            onUploadEditedCopyToPc = desktopCallbacks.onUploadEditedCopyToPc,
            onSavedLocalCopy = {
                galleryCallbacks.onRefreshCatalog()
                onDismissPhotoEditor()
            },
            onDismiss = onDismissPhotoEditor,
        )
    }

    activeVideoEditorItem?.let { item ->
        VideoEditorScreen(
            item = item,
            isPairedToPc = desktopUiState.pairedSession != null,
            onUploadExportedCopy = syncCallbacks.onUploadSingleMediaToPc,
            onExportComplete = {
                galleryCallbacks.onRefreshCatalog()
                onDismissVideoEditor()
            },
            onDismiss = onDismissVideoEditor,
        )
    }

    slideshowStartIndex?.let { startIdx ->
        SlideshowScreen(
            items = collections.viewerItems,
            startIndex = startIdx,
            onDismiss = onDismissSlideshow,
        )
    }

    comparePair?.let { (left, right) ->
        ComparePhotosScreen(
            left = left,
            right = right,
            onDismiss = onDismissCompare,
        )
    }

    if (showVaultOverlay) {
        BackHandler { onDismissVault() }
        GlassBackdropCanvas(modifier = Modifier.fillMaxSize()) {
            Scaffold(
                containerColor = Color.Transparent,
                topBar = {
                    val vaultBarBg = glassContainerColor(isNav = true)
                    val vaultBarFg = resolvedGlassContentColor(vaultBarBg)
                    TopAppBar(
                        colors = TopAppBarDefaults.topAppBarColors(
                            containerColor = vaultBarBg,
                            titleContentColor = vaultBarFg,
                            navigationIconContentColor = vaultBarFg,
                            actionIconContentColor = vaultBarFg,
                        ),
                        title = { Text(stringResource(R.string.vault_nav_label)) },
                        navigationIcon = {
                            IconButton(onClick = onDismissVault) {
                                Icon(Icons.AutoMirrored.Outlined.ArrowBack, contentDescription = "Close Vault")
                            }
                        },
                    )
                },
            ) { vaultPadding ->
                PrivateVaultScreen(
                    uiState = vaultUiState,
                    onSetupPin = vaultCallbacks.onSetupVaultPin,
                    onUnlockPin = vaultCallbacks.onUnlockVaultPin,
                    onTriggerBiometric = vaultCallbacks.onTriggerVaultBiometric,
                    onLockVault = vaultCallbacks.onLockVault,
                    onOpenItemPreview = vaultCallbacks.onOpenVaultItemPreview,
                    onCloseItemPreview = vaultCallbacks.onCloseVaultItemPreview,
                    onExportRestoreItem = vaultCallbacks.onExportRestoreVaultItem,
                    onUnlockPcPrivate = vaultCallbacks.onUnlockPcPrivate,
                    onChangePin = vaultCallbacks.onChangeVaultPin,
                    onSetAutoLockSeconds = vaultCallbacks.onSetVaultAutoLockSeconds,
                    onDeleteItemPermanently = vaultCallbacks.onDeleteVaultItemPermanently,
                    modifier = Modifier.padding(vaultPadding),
                )
            }
        }
    }

    if (showMapOverlay) {
        BackHandler { onDismissMap() }
        PhotoMapScreen(
            locatedItems = galleryUiState.locatedItems,
            osmTilesConsent = uiState.preferences.osmTilesConsent,
            onOsmTilesConsentChanged = appCallbacks.onOsmTilesConsentChanged,
            onOpenMedia = { item ->
                onDismissMap()
                val idx = collections.viewerItems.indexOfFirst { it.id == item.id }.coerceAtLeast(0)
                onOpenViewer(idx, false)
            },
            onDismiss = onDismissMap,
        )
    }

    overlayState.castSheetItem?.let { item ->
        CastAndDlnaSheet(
            item = item,
            uiState = overlayState.castUiState,
            onSelectCastRoute = extrasCallbacks.onSelectCastRoute,
            onScanDlna = extrasCallbacks.onScanDlna,
            onSelectDlnaRenderer = extrasCallbacks.onSelectDlnaRenderer,
            onTogglePlayPause = extrasCallbacks.onToggleCastPlayPause,
            onStopDisconnect = extrasCallbacks.onStopCastDisconnect,
            onDismiss = extrasCallbacks.onDismissCastSheet,
        )
    }

    overlayState.selectedPdfUri?.let { uri ->
        BackHandler { extrasCallbacks.onClearSelectedPdf() }
        DocumentViewerScreen(
            pdfUri = uri,
            title = uri.lastPathSegment ?: "PDF Document",
            onDismiss = extrasCallbacks.onClearSelectedPdf,
        )
    }

    if (showUpdateSheet) {
        ApkUpdateSheet(
            manifest = overlayState.apkManifest,
            isChecking = overlayState.apkIsChecking,
            isDownloading = overlayState.apkIsDownloading,
            downloadProgressFraction = overlayState.apkDownloadProgress,
            statusMessage = overlayState.apkStatusMessage,
            onCheckUpdates = extrasCallbacks.onCheckApkUpdates,
            onInstallRelease = extrasCallbacks.onInstallApkRelease,
            onDismiss = onDismissUpdateSheet,
        )
    }

    if (showTrashSheet) {
        TrashManagementSheet(
            trashedItems = collections.trashedItems,
            retentionDays = uiState.preferences.trashRetentionDays,
            onRetentionDaysChanged = galleryCallbacks.onRetentionDaysChanged,
            onPurgeExpired = galleryCallbacks.onPurgeExpiredTrash,
            onDismiss = onDismissTrash,
            onRestore = galleryCallbacks.onRestoreFromTrash,
            onDeleteForever = galleryCallbacks.onDeletePermanently,
        )
    }

    pendingPickAlbumIds?.let { ids ->
        PickAlbumDialog(
            albums = collections.logicalAlbums,
            onDismiss = { onRequestPickAlbum(null) },
            onSelectAlbum = { albumId ->
                galleryCallbacks.onAddItemsToAlbum(albumId, ids)
                onRequestPickAlbum(null)
            },
            onCreateNewAlbum = { name ->
                galleryCallbacks.onCreateLogicalAlbum(name)
                onRequestPickAlbum(null)
            },
        )
    }

    pendingRenameItem?.let { item ->
        RenameMediaDialog(
            initialName = item.displayName,
            onDismiss = { onRequestRename(null) },
            onConfirm = { newName ->
                item.id.toLongOrNull()?.let { id -> galleryCallbacks.onRenameMedia(id, newName) }
                onRequestRename(null)
            },
        )
    }

    pendingCopyMoveIds?.let { ids ->
        CopyMoveFolderDialog(
            onDismiss = { onRequestCopyMove(null) },
            onCopy = { path ->
                galleryCallbacks.onCopyOrMove(ids, path, false)
                onRequestCopyMove(null)
            },
            onMove = { path ->
                galleryCallbacks.onCopyOrMove(ids, path, true)
                onRequestCopyMove(null)
            },
        )
    }

    galleryUiState.activeExifMetadata?.let { meta ->
        ExifInfoBottomSheet(
            metadata = meta,
            onDismiss = galleryCallbacks.onClearExif,
        )
    }

    desktopUiState.remoteExifMetadata?.let { meta ->
        ExifInfoBottomSheet(
            metadata = meta,
            onDismiss = desktopCallbacks.onClearRemoteExif,
        )
    }

    if (showGlobalSearch) {
        BackHandler { onDismissGlobalSearch() }
        GlobalSearchOverlay(
            localItems = collections.viewerItems,
            logicalAlbums = collections.logicalAlbums,
            buckets = collections.buckets,
            people = peopleUiState.people,
            onOpenMedia = { item ->
                onDismissGlobalSearch()
                val idx = collections.viewerItems.indexOfFirst { it.id == item.id }.coerceAtLeast(0)
                onOpenViewer(idx, false)
            },
            onOpenLogicalAlbum = { album ->
                onDismissGlobalSearch()
                galleryCallbacks.onOpenLogicalAlbum(album)
                onSelectDestination(NavDestination.ALBUMS)
            },
            onOpenBucket = { bucket ->
                onDismissGlobalSearch()
                galleryCallbacks.onOpenBucket(bucket)
                onSelectDestination(NavDestination.GALLERY)
            },
            onOpenPerson = { person ->
                onDismissGlobalSearch()
                peopleCallbacks.onViewPersonPhotos(person)
                onSelectDestination(NavDestination.GALLERY)
            },
            onApplyTimelineSearch = { q ->
                onDismissGlobalSearch()
                galleryCallbacks.onSearchChanged(q)
                onSelectDestination(NavDestination.GALLERY)
            },
            onDismiss = onDismissGlobalSearch,
            hiddenModules = hiddenModules,
            onOpenModule = onOpenModule,
        )
    }

    if (showSettingsOverlay) {
        SettingsScreen(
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
            vaultCallbacks = vaultCallbacks,
            extrasCallbacks = extrasCallbacks,
            onNavigate = onSelectDestination,
            onOpenCustomizer = onOpenModuleCustomizer,
            onOpenVault = onOpenVault,
            onOpenTrash = onOpenTrash,
            onOpenSelfUpdater = onOpenUpdateSheet,
            onDismiss = onDismissSettings,
        )
    }

    if (showModuleCustomizer) {
        ModuleCustomizerSheet(
            preferences = uiState.preferences,
            appCallbacks = appCallbacks,
            onDismiss = onDismissModuleCustomizer,
        )
    }

    if (desktopUiState.v2pSheetOpen) {
        PcVideoToPictureSheet(
            uiState = desktopUiState,
            onDismiss = desktopCallbacks.onCloseV2p,
            onPreviewFrame = desktopCallbacks.onPreviewV2pFrame,
            onStartExtract = desktopCallbacks.onStartV2pExtract,
            onRefreshTasks = desktopCallbacks.onRefreshV2pTasks,
            onCancelTask = desktopCallbacks.onCancelV2pTask,
            onDownloadFrame = desktopCallbacks.onDownloadV2pFrame,
        )
    }
}
