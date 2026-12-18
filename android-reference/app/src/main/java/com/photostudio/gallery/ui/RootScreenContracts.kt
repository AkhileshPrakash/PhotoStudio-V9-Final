package com.photostudio.gallery.ui

import android.net.Uri
import androidx.compose.runtime.Immutable
import androidx.paging.compose.LazyPagingItems
import com.photostudio.core.media.db.SyncRuleEntity
import com.photostudio.core.media.db.TransferRecordEntity
import com.photostudio.core.model.AccentColorOption
import com.photostudio.core.model.AnimationIntensityOption
import com.photostudio.core.model.ApkChannelReleaseDto
import com.photostudio.core.model.ApkManifestResponse
import com.photostudio.core.model.AppModule
import com.photostudio.core.model.AppThemeMode
import com.photostudio.core.model.CardStyleOption
import com.photostudio.core.model.ConflictResolutionPolicy
import com.photostudio.core.model.CornerRadiusOption
import com.photostudio.core.model.GalleryLayoutMode
import com.photostudio.core.model.GallerySortOrder
import com.photostudio.core.model.GridSpacingOption
import com.photostudio.core.model.IconStyleOption
import com.photostudio.core.model.LibraryScope
import com.photostudio.core.model.LogicalAlbum
import com.photostudio.core.model.MediaFilterKind
import com.photostudio.core.model.MediaFolderSummary
import com.photostudio.core.model.MediaItem
import com.photostudio.core.model.NavDestination
import com.photostudio.core.model.NavigationStyleOption
import com.photostudio.core.model.PerformanceMode
import com.photostudio.core.model.PersonProfileDto
import com.photostudio.core.model.RelayItemDto
import com.photostudio.core.model.RemoteMediaItem
import com.photostudio.core.model.RemoteAlbumDto
import com.photostudio.core.model.SafRootFolder
import com.photostudio.core.model.SmartAlbumType
import com.photostudio.core.model.TextScaleOption
import com.photostudio.core.model.TimelineGroupingMode
import com.photostudio.core.model.VisualEffectsMode
import com.photostudio.core.security.LocalVaultItem
import com.photostudio.gallery.cast.CastUiState
import com.photostudio.gallery.cast.DlnaRenderer
import com.photostudio.gallery.ui.gallery.TimelineUiEntry
import com.photostudio.gallery.ui.pc.RemoteMediaFilter
import okhttp3.Call

@Immutable
data class RootOverlayState(
    val apkManifest: ApkManifestResponse?,
    val apkIsChecking: Boolean,
    val apkIsDownloading: Boolean,
    val apkDownloadProgress: Float?,
    val apkStatusMessage: String?,
    val selectedPdfUri: Uri?,
    val castUiState: CastUiState,
    val castSheetItem: MediaItem?,
)

@Immutable
data class GalleryCollectionsState(
    val timelineItems: LazyPagingItems<TimelineUiEntry>,
    val albumMediaItems: LazyPagingItems<MediaItem>,
    val viewerItems: List<MediaItem>,
    val remoteViewerItems: List<MediaItem>,
    val remoteCallFactory: Call.Factory?,
    val buckets: List<MediaFolderSummary>,
    val logicalAlbums: List<LogicalAlbum>,
    val safFolders: List<SafRootFolder>,
    val trashedItems: List<MediaItem>,
    val activeCount: Int,
    val trashCount: Int,
)

@Immutable
data class RootAppCallbacks(
    val onThemeSelected: (AppThemeMode) -> Unit,
    val onAccentSelected: (AccentColorOption) -> Unit,
    val onVisualEffectsModeSelected: (VisualEffectsMode) -> Unit,
    val onCardStyleSelected: (CardStyleOption) -> Unit,
    val onCornerRadiusSelected: (CornerRadiusOption) -> Unit,
    val onIconStyleSelected: (IconStyleOption) -> Unit,
    val onGridSpacingSelected: (GridSpacingOption) -> Unit,
    val onNavStyleSelected: (NavigationStyleOption) -> Unit,
    val onAnimationIntensitySelected: (AnimationIntensityOption) -> Unit,
    val onTextScaleSelected: (TextScaleOption) -> Unit,
    val onGalleryLayoutModeSelected: (GalleryLayoutMode) -> Unit,
    val onTimelineGroupingSelected: (TimelineGroupingMode) -> Unit,
    val onShowMediaBadgesChanged: (Boolean) -> Unit,
    val onHapticsChanged: (Boolean) -> Unit,
    val onCompactLayoutChanged: (Boolean) -> Unit,
    val onCustomColorsChanged: (Long, Long, Long, Long) -> Unit,
    val onLibraryScopeSelected: (LibraryScope) -> Unit,
    val onTogglePinnedTab: (NavDestination) -> Unit,
    val onMovePinnedTab: (NavDestination, Int) -> Unit,
    val onToggleModuleVisibility: (AppModule) -> Unit,
    val onToggleFavoriteModule: (AppModule) -> Unit,
    val onStartupTabSelected: (NavDestination) -> Unit,
    val onPerformanceModeSelected: (PerformanceMode) -> Unit,
    val onOsmTilesConsentChanged: (Boolean) -> Unit,
    val onResetThemeDefaults: () -> Unit = {},
)

@Immutable
data class GalleryCallbacks(
    val onRequestMediaPermissions: () -> Unit,
    val onAddSafFolder: () -> Unit,
    val onRemoveSafFolder: (String) -> Unit,
    val onSearchChanged: (String) -> Unit,
    val onFilterSelected: (MediaFilterKind) -> Unit,
    val onSortSelected: (GallerySortOrder) -> Unit,
    val onColumnCountChanged: (Int) -> Unit,
    val onRefreshCatalog: () -> Unit,
    val onRefreshStorage: () -> Unit,
    val onClearThumbnailCache: () -> Unit,
    val onScanLocalDuplicates: () -> Unit,
    val onOpenBucket: (MediaFolderSummary) -> Unit,
    val onCloseBucket: () -> Unit,
    val onOpenLogicalAlbum: (LogicalAlbum) -> Unit,
    val onCloseLogicalAlbum: () -> Unit,
    val onOpenSmartAlbum: (SmartAlbumType) -> Unit,
    val onCloseSmartAlbum: () -> Unit,
    val onLoadPhotoLocations: () -> Unit,
    val onCreateLogicalAlbum: (String) -> Unit,
    val onTogglePinAlbum: (LogicalAlbum) -> Unit,
    val onToggleShowHiddenAlbums: (Boolean) -> Unit,
    val onToggleHideLogicalAlbum: (LogicalAlbum) -> Unit,
    val onToggleHideBucket: (MediaFolderSummary) -> Unit,
    val onHideSelectedMedia: () -> Unit,
    val onDeleteAlbum: (String) -> Unit,
    val onToggleSelection: (Long) -> Unit,
    val onSelectAllVisible: () -> Unit,
    val onClearSelection: () -> Unit,
    val onBackupBucketToPc: (MediaFolderSummary) -> Unit,
    val onBatchUploadToPc: (List<MediaItem>) -> Unit,
    val onAddItemsToAlbum: (String, List<Long>) -> Unit,
    val onToggleFavorite: (List<Long>, Boolean) -> Unit,
    val onMoveToTrash: (List<Long>) -> Unit,
    val onRestoreFromTrash: (List<Long>) -> Unit,
    val onDeletePermanently: (List<Long>) -> Unit,
    val onRetentionDaysChanged: (Int) -> Unit,
    val onPurgeExpiredTrash: () -> Unit,
    val onRenameMedia: (Long, String) -> Unit,
    val onCopyOrMove: (List<Long>, String, Boolean) -> Unit,
    val onShareItems: (List<MediaItem>) -> Unit,
    val onLoadExif: (MediaItem) -> Unit,
    val onClearExif: () -> Unit,
    val onConsumeSnackbar: () -> Unit,
)

@Immutable
data class DesktopCallbacks(
    val onStartLanDiscovery: () -> Unit,
    val onPairManual: (host: String, port: Int, code: String, certPin: String) -> Unit,
    val onPairQr: (String) -> Unit,
    val onActivateMockMode: () -> Unit,
    val onReconnectPc: () -> Unit,
    val onDisconnectPc: () -> Unit,
    val onUpgradeLegacyPin: (String) -> Unit,
    val onSwitchRememberedController: (String) -> Unit,
    val onForgetRememberedController: (String) -> Unit,
    val onRenewPcToken: () -> Unit,
    val onUnpairPc: () -> Unit,
    val onAutoReconnectChanged: (Boolean) -> Unit,
    val onRefreshRemote: () -> Unit,
    val onRemoteFilterChanged: (RemoteMediaFilter) -> Unit,
    val onRemoteSearchChanged: (String) -> Unit,
    val onClearRemoteFolder: () -> Unit,
    val onSelectRemoteFolder: (String) -> Unit,
    val onClearRemoteAlbum: () -> Unit,
    val onSelectRemoteAlbum: (RemoteAlbumDto) -> Unit,
    val onLoadMoreRemote: () -> Unit,
    val onCreateOrRenameRemoteAlbum: (name: String, albumId: Long?) -> Unit,
    val onInspectRemoteDetails: (MediaItem) -> Unit,
    val onClearRemoteExif: () -> Unit,
    val onDownloadRemoteOriginal: (MediaItem) -> Unit,
    val onRefreshPcOps: () -> Unit,
    val onCreatePcTask: (stage: String, scanScope: String, workerId: String?) -> Unit,
    val onPcTaskAction: (taskId: String, action: String) -> Unit,
    val onSendPcWol: (workerId: String) -> Unit,
    val onMoveRemoteToTrash: (List<Long>) -> Unit,
    val onRestoreRemoteTrash: (List<Long>) -> Unit,
    val onOpenV2p: (RemoteMediaItem?) -> Unit,
    val onCloseV2p: () -> Unit,
    val onPreviewV2pFrame: (Double) -> Unit,
    val onStartV2pExtract: (
        mode: String,
        intervalSec: Double?,
        everyNthFrame: Int?,
        fixedCount: Int?,
        startSec: Double?,
        endSec: Double?,
        sceneThreshold: Double?,
        targetPerson: String?,
        outputFormat: String,
        quality: Int,
    ) -> Unit,
    val onRefreshV2pTasks: () -> Unit,
    val onCancelV2pTask: (String) -> Unit,
    val onDownloadV2pFrame: (taskId: String, filename: String) -> Unit,
    val onMoveRemoteToFolder: (mediaIds: List<Long>, targetFolder: String) -> Unit,
    val onMutatePcAlbumItems: (albumId: Long, action: String, mediaIds: List<Long>) -> Unit,
    val onSetOnlineTaskManagerEnabled: (Boolean) -> Unit,
    val onProbeOnlineTaskManager: (String?) -> Unit,
    val onUploadEditedCopyToPc: (originalMediaId: Long?, filename: String, bytes: ByteArray) -> Unit,
    val onRunConnectionDiagnostics: () -> Unit,
    val onConsumePcMessages: () -> Unit,
)

@Immutable
data class SyncCallbacks(
    val onSetWifiOnlySync: (Boolean) -> Unit,
    val onSetAutoBackup: (Boolean) -> Unit,
    val onSetChargingOnlySync: (Boolean) -> Unit,
    val onSetConflictPolicy: (ConflictResolutionPolicy) -> Unit,
    val onSyncNow: () -> Unit,
    val onEnqueueBackgroundSync: () -> Unit,
    val onCreateSyncRule: (folderPath: String, direction: String, wifiOnly: Boolean) -> Unit,
    val onToggleSyncRule: (SyncRuleEntity, Boolean) -> Unit,
    val onPauseTransfer: (String) -> Unit,
    val onResumeTransfer: (TransferRecordEntity) -> Unit,
    val onCancelTransfer: (String) -> Unit,
    val onPreviewTransfer: (String) -> Unit,
    val onClearTransferPreview: () -> Unit,
    val onRefreshSyncHistory: () -> Unit,
    val onClearTombstone: (String) -> Unit,
    val onStageRelay: (Long, String?) -> Unit,
    val onDownloadRelay: (RelayItemDto) -> Unit,
    val onUploadSingleMediaToPc: (MediaItem) -> Unit,
    val onConsumeSyncMessages: () -> Unit,
)

@Immutable
data class PeopleCallbacks(
    val onRefreshPeople: () -> Unit,
    val onSelectPerson: (Long?) -> Unit,
    val onDecideReview: (reviewId: Long, decision: String) -> Unit,
    val onBulkReview: (action: String, reviewIds: List<Long>) -> Unit,
    val onAddExactReference: (personId: Long, mediaId: Long, faceIdx: Int) -> Unit,
    val onMutateReference: (personId: Long, referenceId: Long, action: String) -> Unit,
    val onVerifyProfile: (personId: Long) -> Unit,
    val onCreatePersonGroup: (name: String, personIds: List<Long>) -> Unit,
    val onTogglePersonSubscription: (personId: Long, autoDownload: Boolean) -> Unit,
    val onStartFaceScanTask: (scanScope: String, targetPath: String?) -> Unit,
    val onViewPersonPhotos: (PersonProfileDto) -> Unit,
    val onConsumePeopleMessages: () -> Unit,
)

@Immutable
data class VaultCallbacks(
    val onSetupVaultPin: (String) -> Unit,
    val onUnlockVaultPin: (String) -> Unit,
    val onChangeVaultPin: (String, String) -> Unit,
    val onSetVaultAutoLockSeconds: (Int) -> Unit,
    val onTriggerVaultBiometric: () -> Unit,
    val onLockVault: () -> Unit,
    val onLockItemsIntoVault: (List<MediaItem>, Boolean) -> Unit,
    val onOpenVaultItemPreview: (LocalVaultItem) -> Unit,
    val onCloseVaultItemPreview: () -> Unit,
    val onExportRestoreVaultItem: (LocalVaultItem) -> Unit,
    val onDeleteVaultItemPermanently: (LocalVaultItem) -> Unit,
    val onUnlockPcPrivate: (String?) -> Unit,
    val onConsumeVaultMessages: () -> Unit,
)

@Immutable
data class ExtrasCallbacks(
    val onCheckApkUpdates: () -> Unit,
    val onInstallApkRelease: (ApkChannelReleaseDto) -> Unit,
    val onPickPdfDocument: () -> Unit,
    val onClearSelectedPdf: () -> Unit,
    val onOpenCastSheet: (MediaItem) -> Unit,
    val onSelectCastRoute: (String) -> Unit,
    val onScanDlna: () -> Unit,
    val onSelectDlnaRenderer: (DlnaRenderer) -> Unit,
    val onToggleCastPlayPause: () -> Unit,
    val onStopCastDisconnect: () -> Unit,
    val onDismissCastSheet: () -> Unit,
)
