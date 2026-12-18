package com.photostudio.gallery

import android.Manifest
import android.annotation.SuppressLint
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.provider.Settings
import android.graphics.Color as AndroidColor
import androidx.activity.SystemBarStyle
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.IntentSenderRequest
import androidx.activity.result.contract.ActivityResultContracts
import androidx.activity.viewModels
import androidx.biometric.BiometricManager
import androidx.biometric.BiometricPrompt
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.SideEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import androidx.core.content.ContextCompat
import androidx.core.net.toUri
import androidx.fragment.app.FragmentActivity
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.paging.compose.collectAsLazyPagingItems
import com.photostudio.core.media.MediaPermissionHelper
import com.photostudio.core.model.ApkChannelReleaseDto
import com.photostudio.core.model.ApkManifestResponse
import com.photostudio.core.model.LibraryScope
import com.photostudio.core.model.MediaItem
import com.photostudio.gallery.cast.CastAndDlnaManager
import com.photostudio.gallery.ui.DesktopCallbacks
import com.photostudio.gallery.ui.ExtrasCallbacks
import com.photostudio.gallery.ui.GalleryCallbacks
import com.photostudio.gallery.ui.GalleryCollectionsState
import com.photostudio.gallery.ui.PeopleCallbacks
import com.photostudio.gallery.ui.PhotoStudioRootScreen
import com.photostudio.gallery.ui.RootAppCallbacks
import com.photostudio.gallery.ui.RootOverlayState
import com.photostudio.gallery.ui.SyncCallbacks
import com.photostudio.gallery.ui.VaultCallbacks
import com.photostudio.gallery.ui.extras.ApkUpdateManager
import com.photostudio.gallery.ui.extras.ApkVerificationResult
import com.photostudio.gallery.ui.gallery.GalleryViewModel
import com.photostudio.gallery.ui.pc.DesktopConnectionViewModel
import com.photostudio.gallery.ui.people.PeopleViewModel
import com.photostudio.gallery.ui.sync.SyncViewModel
import com.photostudio.gallery.ui.theme.PhotoStudioDesign
import com.photostudio.gallery.ui.theme.PhotoStudioTheme
import com.photostudio.gallery.ui.vault.PrivateVaultViewModel
import dagger.hilt.android.AndroidEntryPoint
import javax.inject.Inject
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.launch

@AndroidEntryPoint
class MainActivity : FragmentActivity() {

    private val rootViewModel: RootViewModel by viewModels()
    private val galleryViewModel: GalleryViewModel by viewModels()
    private val desktopViewModel: DesktopConnectionViewModel by viewModels()
    private val syncViewModel: SyncViewModel by viewModels()
    private val peopleViewModel: PeopleViewModel by viewModels()
    private val privateVaultViewModel: PrivateVaultViewModel by viewModels()

    private var vaultBackgroundedAtMs: Long = 0L

    @Inject
    lateinit var apkUpdateManager: ApkUpdateManager

    @Inject
    lateinit var castAndDlnaManager: CastAndDlnaManager

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        setContent {
            MainActivityRootContent()
        }
    }

    @Composable
    private fun MainActivityRootContent() {
        val uiState by rootViewModel.uiState.collectAsStateWithLifecycle()
        val galleryUiState by galleryViewModel.uiState.collectAsStateWithLifecycle()
        val desktopUiState by desktopViewModel.uiState.collectAsStateWithLifecycle()
        val syncUiState by syncViewModel.uiState.collectAsStateWithLifecycle()
        val peopleUiState by peopleViewModel.uiState.collectAsStateWithLifecycle()
        val vaultUiState by privateVaultViewModel.uiState.collectAsStateWithLifecycle()

        val timelineItems = galleryViewModel.pagedTimelineEntries.collectAsLazyPagingItems()
        val albumMediaItems = galleryViewModel.pagedLogicalAlbumMedia.collectAsLazyPagingItems()
        val viewerItems by galleryViewModel.viewerMediaList.collectAsStateWithLifecycle()
        val buckets by galleryViewModel.buckets.collectAsStateWithLifecycle()
        val logicalAlbums by galleryViewModel.logicalAlbums.collectAsStateWithLifecycle()
        val safFolders by galleryViewModel.safFolders.collectAsStateWithLifecycle()
        val trashedItems by galleryViewModel.trashedItems.collectAsStateWithLifecycle()
        val activeCount by galleryViewModel.activeCount.collectAsStateWithLifecycle()
        val trashCount by galleryViewModel.trashCount.collectAsStateWithLifecycle()
        val castUiState by castAndDlnaManager.uiState.collectAsStateWithLifecycle()

        val scope = rememberCoroutineScope()
        var apkManifest by remember { mutableStateOf<ApkManifestResponse?>(null) }
        var apkIsChecking by remember { mutableStateOf(false) }
        var apkIsDownloading by remember { mutableStateOf(false) }
        var apkDownloadProgress by remember { mutableStateOf<Float?>(null) }
        var apkStatusMessage by remember { mutableStateOf<String?>(null) }
        var selectedPdfUri by remember { mutableStateOf<Uri?>(null) }
        var castSheetItem by remember { mutableStateOf<MediaItem?>(null) }

        val remoteViewerItems = remember(desktopUiState.remoteMediaItems, desktopUiState.activeBaseUrl) {
            val baseUrl = desktopUiState.activeBaseUrl
            if (baseUrl.isNullOrBlank()) {
                emptyList()
            } else {
                desktopViewModel.toGalleryMediaItems(desktopUiState.remoteMediaItems, baseUrl)
            }
        }

        val permissionLauncher = rememberLauncherForActivityResult(
            contract = ActivityResultContracts.RequestMultiplePermissions(),
        ) {
            rootViewModel.refreshMediaAccess()
            galleryViewModel.refreshPermissionsAndSync()
        }

        val notificationPermissionLauncher = rememberLauncherForActivityResult(
            contract = ActivityResultContracts.RequestPermission(),
        ) { _ -> }

        fun ensureNotificationsPermitted() {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                val granted = ContextCompat.checkSelfPermission(
                    this,
                    Manifest.permission.POST_NOTIFICATIONS,
                ) == PackageManager.PERMISSION_GRANTED
                if (!granted) {
                    notificationPermissionLauncher.launch(Manifest.permission.POST_NOTIFICATIONS)
                }
            }
        }

        val safTreeLauncher = rememberLauncherForActivityResult(
            contract = ActivityResultContracts.OpenDocumentTree(),
        ) { uri ->
            if (uri != null) {
                persistSafPermission(uri)
                galleryViewModel.addSafFolder(uri)
            }
        }

        val pdfOpenLauncher = rememberLauncherForActivityResult(
            contract = ActivityResultContracts.OpenDocument(),
        ) { uri ->
            selectedPdfUri = uri
        }

        val intentSenderLauncher = rememberLauncherForActivityResult(
            contract = ActivityResultContracts.StartIntentSenderForResult(),
        ) { result ->
            galleryViewModel.onConfirmationResult(result.resultCode == RESULT_OK)
        }

        LaunchedEffect(galleryUiState.pendingConfirmation) {
            val pending = galleryUiState.pendingConfirmation ?: return@LaunchedEffect
            intentSenderLauncher.launch(IntentSenderRequest.Builder(pending.intentSender).build())
        }

        val vaultIntentSenderLauncher = rememberLauncherForActivityResult(
            contract = ActivityResultContracts.StartIntentSenderForResult(),
        ) { result ->
            privateVaultViewModel.onConfirmationResult(result.resultCode == RESULT_OK)
        }

        LaunchedEffect(vaultUiState.pendingConfirmation) {
            val pending = vaultUiState.pendingConfirmation ?: return@LaunchedEffect
            vaultIntentSenderLauncher.launch(IntentSenderRequest.Builder(pending.intentSender).build())
        }

        val appCallbacks = remember { buildRootAppCallbacks() }
        val galleryCallbacks = remember(permissionLauncher, safTreeLauncher) {
            buildGalleryCallbacks(
                onRequestMediaPermissions = {
                    permissionLauncher.launch(MediaPermissionHelper.requiredMediaPermissions())
                },
                onAddSafFolder = { safTreeLauncher.launch(null) },
            )
        }
        val desktopCallbacks = remember { buildDesktopCallbacks() }
        val syncCallbacks = remember(notificationPermissionLauncher) {
            buildSyncCallbacks(ensureNotifications = ::ensureNotificationsPermitted)
        }
        val peopleCallbacks = remember { buildPeopleCallbacks() }
        val vaultCallbacks = remember { buildVaultCallbacks() }
        val extrasCallbacks = remember(scope, pdfOpenLauncher, notificationPermissionLauncher) {
            buildExtrasCallbacks(
                scope = scope,
                ensureNotifications = ::ensureNotificationsPermitted,
                onPickPdf = { pdfOpenLauncher.launch(arrayOf("application/pdf")) },
                onClearPdf = { selectedPdfUri = null },
                getCastItem = { castSheetItem },
                setCastItem = { castSheetItem = it },
                onApkStateUpdate = { checking, manifest, downloading, progress, status ->
                    if (checking != null) apkIsChecking = checking
                    if (manifest != null) apkManifest = manifest
                    if (downloading != null) apkIsDownloading = downloading
                    apkDownloadProgress = progress
                    if (status != null) apkStatusMessage = status
                },
            )
        }

        val overlayState = RootOverlayState(
            apkManifest = apkManifest,
            apkIsChecking = apkIsChecking,
            apkIsDownloading = apkIsDownloading,
            apkDownloadProgress = apkDownloadProgress,
            apkStatusMessage = apkStatusMessage,
            selectedPdfUri = selectedPdfUri,
            castUiState = castUiState,
            castSheetItem = castSheetItem,
        )

        val collections = GalleryCollectionsState(
            timelineItems = timelineItems,
            albumMediaItems = albumMediaItems,
            viewerItems = viewerItems,
            remoteViewerItems = remoteViewerItems,
            remoteCallFactory = desktopViewModel.callFactory,
            buckets = buckets,
            logicalAlbums = logicalAlbums,
            safFolders = safFolders,
            trashedItems = trashedItems,
            activeCount = activeCount,
            trashCount = trashCount,
        )

        val prefs = uiState.preferences
        PhotoStudioTheme(
            themeMode = prefs.themeMode,
            accentColor = prefs.accentColor,
            visualEffectsMode = prefs.visualEffectsMode,
            cardStyle = prefs.cardStyle,
            cornerRadius = prefs.cornerRadius,
            iconStyle = prefs.iconStyle,
            gridSpacing = prefs.gridSpacing,
            navigationStyle = prefs.navigationStyle,
            animationIntensity = prefs.animationIntensity,
            textScale = prefs.textScale,
            hapticsEnabled = prefs.hapticsEnabled,
            compactLayout = prefs.compactLayout,
            customPrimaryArgb = prefs.customPrimaryArgb,
            customAccentArgb = prefs.customAccentArgb,
            customBackgroundArgb = prefs.customBackgroundArgb,
            customSurfaceArgb = prefs.customSurfaceArgb,
        ) {
            val isDarkTheme = PhotoStudioDesign.tokens.isDark
            SideEffect {
                val barStyle = if (isDarkTheme) {
                    SystemBarStyle.dark(AndroidColor.TRANSPARENT)
                } else {
                    SystemBarStyle.light(AndroidColor.TRANSPARENT, AndroidColor.TRANSPARENT)
                }
                enableEdgeToEdge(
                    statusBarStyle = barStyle,
                    navigationBarStyle = barStyle,
                )
            }
            PhotoStudioRootScreen(
                uiState = uiState,
                galleryUiState = galleryUiState,
                desktopUiState = desktopUiState,
                syncUiState = syncUiState,
                peopleUiState = peopleUiState,
                vaultUiState = vaultUiState,
                overlayState = overlayState,
                collections = collections,
                appCallbacks = appCallbacks,
                galleryCallbacks = galleryCallbacks,
                desktopCallbacks = desktopCallbacks,
                syncCallbacks = syncCallbacks,
                peopleCallbacks = peopleCallbacks,
                vaultCallbacks = vaultCallbacks,
                extrasCallbacks = extrasCallbacks,
            )
        }
    }

    private fun persistSafPermission(uri: Uri) {
        runCatching {
            contentResolver.takePersistableUriPermission(
                uri,
                Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_GRANT_WRITE_URI_PERMISSION,
            )
        }.onFailure {
            runCatching {
                contentResolver.takePersistableUriPermission(
                    uri,
                    Intent.FLAG_GRANT_READ_URI_PERMISSION,
                )
            }
        }
    }

    private fun buildRootAppCallbacks(): RootAppCallbacks = RootAppCallbacks(
        onThemeSelected = rootViewModel::setThemeMode,
        onAccentSelected = rootViewModel::setAccentColor,
        onVisualEffectsModeSelected = rootViewModel::setVisualEffectsMode,
        onCardStyleSelected = rootViewModel::setCardStyle,
        onCornerRadiusSelected = rootViewModel::setCornerRadius,
        onIconStyleSelected = rootViewModel::setIconStyle,
        onGridSpacingSelected = rootViewModel::setGridSpacing,
        onNavStyleSelected = rootViewModel::setNavigationStyle,
        onAnimationIntensitySelected = rootViewModel::setAnimationIntensity,
        onTextScaleSelected = rootViewModel::setTextScale,
        onGalleryLayoutModeSelected = rootViewModel::setGalleryLayoutMode,
        onTimelineGroupingSelected = rootViewModel::setTimelineGrouping,
        onShowMediaBadgesChanged = rootViewModel::setShowMediaBadges,
        onHapticsChanged = rootViewModel::setHapticsEnabled,
        onCompactLayoutChanged = rootViewModel::setCompactLayout,
        onCustomColorsChanged = rootViewModel::setCustomThemeColors,
        onLibraryScopeSelected = rootViewModel::setLibraryScope,
        onTogglePinnedTab = rootViewModel::togglePinnedTab,
        onMovePinnedTab = rootViewModel::movePinnedTab,
        onToggleModuleVisibility = rootViewModel::toggleModuleVisibility,
        onToggleFavoriteModule = rootViewModel::toggleFavoriteModule,
        onStartupTabSelected = rootViewModel::setStartupTab,
        onPerformanceModeSelected = rootViewModel::setPerformanceMode,
        onOsmTilesConsentChanged = rootViewModel::setOsmTilesConsent,
        onResetThemeDefaults = rootViewModel::resetThemeDefaults,
    )

    private fun buildGalleryCallbacks(
        onRequestMediaPermissions: () -> Unit,
        onAddSafFolder: () -> Unit,
    ): GalleryCallbacks = GalleryCallbacks(
        onRequestMediaPermissions = onRequestMediaPermissions,
        onAddSafFolder = onAddSafFolder,
        onRemoveSafFolder = galleryViewModel::removeSafFolder,
        onSearchChanged = galleryViewModel::setSearchQuery,
        onFilterSelected = galleryViewModel::setFilter,
        onSortSelected = galleryViewModel::setSortOrder,
        onColumnCountChanged = galleryViewModel::setGridColumns,
        onRefreshCatalog = galleryViewModel::refreshMediaCatalog,
        onRefreshStorage = galleryViewModel::refreshStorageSummary,
        onClearThumbnailCache = galleryViewModel::clearThumbnailCache,
        onScanLocalDuplicates = galleryViewModel::scanLocalDuplicates,
        onOpenBucket = { bucket -> galleryViewModel.openBucket(bucket.bucketId, bucket.name) },
        onCloseBucket = galleryViewModel::closeBucket,
        onOpenLogicalAlbum = galleryViewModel::openLogicalAlbum,
        onCloseLogicalAlbum = galleryViewModel::closeLogicalAlbum,
        onOpenSmartAlbum = galleryViewModel::openSmartAlbum,
        onCloseSmartAlbum = galleryViewModel::closeSmartAlbum,
        onLoadPhotoLocations = galleryViewModel::loadLocationTaggedItems,
        onCreateLogicalAlbum = galleryViewModel::createLogicalAlbum,
        onTogglePinAlbum = galleryViewModel::togglePinAlbum,
        onToggleShowHiddenAlbums = galleryViewModel::setShowHiddenAlbums,
        onToggleHideLogicalAlbum = galleryViewModel::toggleLogicalAlbumHidden,
        onToggleHideBucket = galleryViewModel::toggleBucketHidden,
        onHideSelectedMedia = galleryViewModel::hideSelectedMedia,
        onDeleteAlbum = galleryViewModel::deleteLogicalAlbum,
        onToggleSelection = galleryViewModel::toggleSelection,
        onSelectAllVisible = galleryViewModel::selectAllVisible,
        onClearSelection = galleryViewModel::clearSelection,
        onBackupBucketToPc = { bucket -> syncViewModel.uploadBucketNow(bucket.bucketId) },
        onBatchUploadToPc = syncViewModel::uploadBatch,
        onAddItemsToAlbum = galleryViewModel::addItemsToLogicalAlbum,
        onToggleFavorite = galleryViewModel::toggleFavorite,
        onMoveToTrash = galleryViewModel::moveToTrash,
        onRestoreFromTrash = galleryViewModel::restoreFromTrash,
        onDeletePermanently = galleryViewModel::deletePermanently,
        onRetentionDaysChanged = galleryViewModel::setTrashRetentionDays,
        onPurgeExpiredTrash = galleryViewModel::purgeExpiredTrash,
        onRenameMedia = galleryViewModel::renameMedia,
        onCopyOrMove = galleryViewModel::copyOrMove,
        onShareItems = ::shareMediaItems,
        onLoadExif = galleryViewModel::loadExifMetadata,
        onClearExif = galleryViewModel::clearExifMetadata,
        onConsumeSnackbar = galleryViewModel::consumeSnackbar,
    )

    private fun buildDesktopCallbacks(): DesktopCallbacks = DesktopCallbacks(
        onStartLanDiscovery = desktopViewModel::startManualDiscovery,
        onPairManual = { host, port, code, pin ->
            desktopViewModel.pairWithController(host, port, code, pin)
        },
        onPairQr = desktopViewModel::pairFromQrPayload,
        onActivateMockMode = desktopViewModel::activateContractMockMode,
        onReconnectPc = desktopViewModel::reconnectAndRefresh,
        onDisconnectPc = desktopViewModel::disconnectManually,
        onUpgradeLegacyPin = desktopViewModel::upgradeLegacySessionPin,
        onSwitchRememberedController = desktopViewModel::switchRememberedController,
        onForgetRememberedController = desktopViewModel::forgetRememberedController,
        onRenewPcToken = desktopViewModel::renewAuthToken,
        onUnpairPc = desktopViewModel::revokeAndUnpair,
        onAutoReconnectChanged = desktopViewModel::setAutoReconnect,
        onRefreshRemote = { desktopViewModel.loadRemoteLibrary(reset = true) },
        onRemoteFilterChanged = desktopViewModel::setRemoteFilter,
        onRemoteSearchChanged = desktopViewModel::setRemoteSearchQuery,
        onClearRemoteFolder = { desktopViewModel.selectRemoteFolder(null) },
        onSelectRemoteFolder = desktopViewModel::selectRemoteFolder,
        onClearRemoteAlbum = { desktopViewModel.selectRemoteAlbum(null) },
        onSelectRemoteAlbum = desktopViewModel::selectRemoteAlbum,
        onLoadMoreRemote = { desktopViewModel.loadRemoteLibrary(reset = false) },
        onCreateOrRenameRemoteAlbum = desktopViewModel::createOrRenameRemoteAlbum,
        onInspectRemoteDetails = desktopViewModel::inspectRemoteMediaDetails,
        onClearRemoteExif = desktopViewModel::clearRemoteExifMetadata,
        onDownloadRemoteOriginal = desktopViewModel::downloadOriginalToPhone,
        onRefreshPcOps = desktopViewModel::refreshOperationsTelemetry,
        onCreatePcTask = desktopViewModel::createAiTask,
        onPcTaskAction = desktopViewModel::performTaskAction,
        onSendPcWol = desktopViewModel::sendWorkerWol,
        onMoveRemoteToTrash = desktopViewModel::moveRemoteMediaToTrash,
        onRestoreRemoteTrash = desktopViewModel::restoreRemoteFromTrash,
        onOpenV2p = desktopViewModel::openV2pSheet,
        onCloseV2p = desktopViewModel::closeV2pSheet,
        onPreviewV2pFrame = desktopViewModel::previewV2pFrame,
        onStartV2pExtract = desktopViewModel::startV2pExtraction,
        onRefreshV2pTasks = desktopViewModel::refreshV2pTasks,
        onCancelV2pTask = desktopViewModel::cancelV2pTask,
        onDownloadV2pFrame = desktopViewModel::downloadV2pFrameToPhone,
        onMoveRemoteToFolder = desktopViewModel::moveRemoteMediaToFolder,
        onMutatePcAlbumItems = desktopViewModel::mutateRemoteAlbumItems,
        onSetOnlineTaskManagerEnabled = rootViewModel::setOnlineTaskManagerEnabled,
        onProbeOnlineTaskManager = desktopViewModel::probeOnlineTaskManager,
        onUploadEditedCopyToPc = desktopViewModel::uploadEditedCopy,
        onRunConnectionDiagnostics = desktopViewModel::runConnectionDiagnostics,
        onConsumePcMessages = desktopViewModel::consumeMessages,
    )

    private fun buildSyncCallbacks(ensureNotifications: () -> Unit): SyncCallbacks = SyncCallbacks(
        onSetWifiOnlySync = syncViewModel::setWifiOnly,
        onSetAutoBackup = { enabled ->
            if (enabled) ensureNotifications()
            syncViewModel.setAutoBackup(enabled)
        },
        onSetChargingOnlySync = syncViewModel::setChargingOnly,
        onSetConflictPolicy = syncViewModel::setConflictPolicy,
        onSyncNow = syncViewModel::syncNow,
        onEnqueueBackgroundSync = syncViewModel::enqueueBackgroundWork,
        onCreateSyncRule = syncViewModel::createSyncRule,
        onToggleSyncRule = syncViewModel::toggleRule,
        onPauseTransfer = syncViewModel::pauseTransfer,
        onResumeTransfer = syncViewModel::resumePausedTransfer,
        onCancelTransfer = syncViewModel::cancelTransfer,
        onPreviewTransfer = syncViewModel::previewTransfer,
        onClearTransferPreview = syncViewModel::clearPreview,
        onRefreshSyncHistory = syncViewModel::refreshRemoteSyncMetadata,
        onClearTombstone = syncViewModel::clearTombstone,
        onStageRelay = syncViewModel::stageRelay,
        onDownloadRelay = syncViewModel::downloadRelayItem,
        onUploadSingleMediaToPc = syncViewModel::uploadMediaItem,
        onConsumeSyncMessages = syncViewModel::consumeMessages,
    )

    private fun buildPeopleCallbacks(): PeopleCallbacks = PeopleCallbacks(
        onRefreshPeople = peopleViewModel::refreshAll,
        onSelectPerson = peopleViewModel::selectPerson,
        onDecideReview = peopleViewModel::decideReview,
        onBulkReview = peopleViewModel::bulkReviewAction,
        onAddExactReference = peopleViewModel::addExactFaceReference,
        onMutateReference = peopleViewModel::mutateReference,
        onVerifyProfile = peopleViewModel::verifyAndRebuildProfile,
        onCreatePersonGroup = peopleViewModel::createPersonGroup,
        onTogglePersonSubscription = peopleViewModel::togglePersonSubscription,
        onStartFaceScanTask = peopleViewModel::startScanTask,
        onViewPersonPhotos = { person ->
            rootViewModel.setLibraryScope(LibraryScope.PC)
            desktopViewModel.setRemoteSearchQuery(person.name)
        },
        onConsumePeopleMessages = peopleViewModel::consumeMessages,
    )

    private fun buildVaultCallbacks(): VaultCallbacks = VaultCallbacks(
        onSetupVaultPin = privateVaultViewModel::setupPin,
        onUnlockVaultPin = privateVaultViewModel::unlockWithPin,
        onChangeVaultPin = privateVaultViewModel::changePin,
        onSetVaultAutoLockSeconds = rootViewModel::setVaultAutoLockSeconds,
        onTriggerVaultBiometric = ::launchBiometricUnlock,
        onLockVault = privateVaultViewModel::lockVault,
        onLockItemsIntoVault = privateVaultViewModel::lockItemsIntoVault,
        onOpenVaultItemPreview = privateVaultViewModel::openDecryptedPreview,
        onCloseVaultItemPreview = privateVaultViewModel::closeDecryptedPreview,
        onExportRestoreVaultItem = privateVaultViewModel::exportAndRemoveFromVault,
        onDeleteVaultItemPermanently = privateVaultViewModel::deleteVaultItemPermanently,
        onUnlockPcPrivate = privateVaultViewModel::unlockAndLoadPcPrivateLibrary,
        onConsumeVaultMessages = privateVaultViewModel::consumeMessages,
    )

    private fun buildExtrasCallbacks(
        scope: CoroutineScope,
        ensureNotifications: () -> Unit,
        onPickPdf: () -> Unit,
        onClearPdf: () -> Unit,
        getCastItem: () -> MediaItem?,
        setCastItem: (MediaItem?) -> Unit,
        onApkStateUpdate: (
            checking: Boolean?,
            manifest: ApkManifestResponse?,
            downloading: Boolean?,
            progress: Float?,
            status: String?,
        ) -> Unit,
    ): ExtrasCallbacks = ExtrasCallbacks(
        onCheckApkUpdates = {
            ensureNotifications()
            scope.launch {
                onApkStateUpdate(true, null, null, null, null)
                apkUpdateManager.fetchManifest()
                    .onSuccess { manifest ->
                        val msg = manifest.latest?.let {
                            "Found ${it.channel} v${it.versionName} (${it.versionCode})"
                        } ?: "No release posted on controller yet."
                        onApkStateUpdate(false, manifest, null, null, msg)
                    }
                    .onFailure { err ->
                        onApkStateUpdate(false, null, null, null, "Update check failed: ${err.message}")
                    }
            }
        },
        onInstallApkRelease = { release: ApkChannelReleaseDto ->
            ensureNotifications()
            scope.launch {
                onApkStateUpdate(null, null, true, 0f, "Downloading & verifying SHA-256 + signing cert…")
                val res = apkUpdateManager.downloadAndVerifyRelease(release) { downloaded, total ->
                    val fraction = if (total > 0L) (downloaded.toFloat() / total.toFloat()).coerceIn(0f, 1f) else null
                    onApkStateUpdate(null, null, null, fraction, null)
                }
                when (res) {
                    is ApkVerificationResult.Verified -> {
                        onApkStateUpdate(null, null, false, null, "Verified v${res.versionName} signature. Opening installer…")
                        postUpdateReadyNotification(res.versionName)
                        if (!packageManager.canRequestPackageInstalls()) {
                            startActivity(
                                Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES).apply {
                                    data = "package:$packageName".toUri()
                                },
                            )
                        } else {
                            startActivity(apkUpdateManager.buildInstallIntent(res.apkFile))
                        }
                    }
                    is ApkVerificationResult.Rejected -> {
                        onApkStateUpdate(null, null, false, null, "Rejected: ${res.reason}")
                    }
                }
            }
        },
        onPickPdfDocument = onPickPdf,
        onClearSelectedPdf = onClearPdf,
        onOpenCastSheet = { item ->
            setCastItem(item)
            castAndDlnaManager.startDiscovery(item)
        },
        onSelectCastRoute = { routeId ->
            val item = getCastItem() ?: return@ExtrasCallbacks
            castAndDlnaManager.selectCastRouteAndCast(routeId, item)
        },
        onScanDlna = { castAndDlnaManager.scanDlnaRenderers() },
        onSelectDlnaRenderer = { renderer ->
            val item = getCastItem() ?: return@ExtrasCallbacks
            castAndDlnaManager.castToDlnaRenderer(renderer, item)
        },
        onToggleCastPlayPause = { castAndDlnaManager.togglePlayPause() },
        onStopCastDisconnect = { castAndDlnaManager.stopAndDisconnect() },
        onDismissCastSheet = {
            setCastItem(null)
            castAndDlnaManager.stopDiscovery()
        },
    )

    override fun onStart() {
        super.onStart()
        val autoLockSecs = rootViewModel.uiState.value.preferences.vaultAutoLockSeconds
        if (autoLockSecs > 0 && vaultBackgroundedAtMs > 0L) {
            val elapsedMs = System.currentTimeMillis() - vaultBackgroundedAtMs
            if (elapsedMs >= autoLockSecs * 1000L) {
                privateVaultViewModel.lockVault()
            }
        }
        vaultBackgroundedAtMs = 0L
    }

    override fun onResume() {
        super.onResume()
        rootViewModel.refreshMediaAccess()
        galleryViewModel.refreshPermissionsAndSync()
        desktopViewModel.refreshLanStatus()
    }

    override fun onStop() {
        super.onStop()
        castAndDlnaManager.stopDiscovery()
        val autoLockSecs = rootViewModel.uiState.value.preferences.vaultAutoLockSeconds
        if (autoLockSecs == 0) {
            privateVaultViewModel.lockVault()
        } else {
            vaultBackgroundedAtMs = System.currentTimeMillis()
        }
    }

    @SuppressLint("MissingPermission")
    private fun postUpdateReadyNotification(versionName: String) {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            val granted = ContextCompat.checkSelfPermission(
                this,
                Manifest.permission.POST_NOTIFICATIONS,
            ) == PackageManager.PERMISSION_GRANTED
            if (!granted) return
        }
        val notification = NotificationCompat.Builder(this, NotificationChannels.UPDATES_CHANNEL_ID)
            .setSmallIcon(R.drawable.ic_launcher_foreground)
            .setContentTitle(getString(R.string.updates_nav_label))
            .setContentText("Verified PhotoStudio v$versionName ready to install")
            .setAutoCancel(true)
            .build()
        NotificationManagerCompat.from(this).notify(NotificationChannels.SYNC_NOTIFICATION_ID + 1, notification)
    }

    private fun launchBiometricUnlock() {
        val biometricManager = BiometricManager.from(this)
        val canAuth = biometricManager.canAuthenticate(
            BiometricManager.Authenticators.BIOMETRIC_STRONG or BiometricManager.Authenticators.DEVICE_CREDENTIAL,
        )
        if (canAuth != BiometricManager.BIOMETRIC_SUCCESS) {
            return
        }
        val executor = ContextCompat.getMainExecutor(this)
        val prompt = BiometricPrompt(
            this,
            executor,
            object : BiometricPrompt.AuthenticationCallback() {
                override fun onAuthenticationSucceeded(result: BiometricPrompt.AuthenticationResult) {
                    super.onAuthenticationSucceeded(result)
                    privateVaultViewModel.onBiometricSuccess()
                }
            },
        )
        val info = BiometricPrompt.PromptInfo.Builder()
            .setTitle(getString(R.string.vault_nav_label))
            .setSubtitle("Unlock hardware-encrypted Private Vault")
            .setAllowedAuthenticators(
                BiometricManager.Authenticators.BIOMETRIC_STRONG or BiometricManager.Authenticators.DEVICE_CREDENTIAL,
            )
            .build()
        prompt.authenticate(info)
    }

    private fun shareMediaItems(items: List<MediaItem>) {
        if (items.isEmpty()) return
        val uris = ArrayList(items.map { it.contentUri.toUri() })
        val intent = if (uris.size == 1) {
            Intent(Intent.ACTION_SEND).apply {
                type = items.first().mimeType
                putExtra(Intent.EXTRA_STREAM, uris.first())
            }
        } else {
            Intent(Intent.ACTION_SEND_MULTIPLE).apply {
                type = "*/*"
                putParcelableArrayListExtra(Intent.EXTRA_STREAM, uris)
            }
        }
        intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        startActivity(Intent.createChooser(intent, getString(R.string.viewer_share)))
    }
}
