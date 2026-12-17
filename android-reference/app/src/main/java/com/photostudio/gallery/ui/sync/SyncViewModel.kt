package com.photostudio.gallery.ui.sync

import android.content.Context
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.photostudio.core.media.GalleryRepository
import com.photostudio.core.media.db.SyncRuleDao
import com.photostudio.core.media.db.SyncRuleEntity
import com.photostudio.core.media.db.SyncTombstoneDao
import com.photostudio.core.media.db.SyncTombstoneEntity
import com.photostudio.core.media.db.TransferRecordDao
import com.photostudio.core.media.db.TransferRecordEntity
import com.photostudio.core.model.ConflictResolutionPolicy
import com.photostudio.core.model.LiveEventDto
import com.photostudio.core.model.MediaFolderSummary
import com.photostudio.core.model.MediaItem
import com.photostudio.core.model.PersonProfileDto
import com.photostudio.core.model.RelayItemDto
import com.photostudio.core.model.RemoteAlbumDto
import com.photostudio.core.model.RemoteFolderDto
import com.photostudio.core.model.SyncConflictDto
import com.photostudio.core.model.TransferHistoryItem
import com.photostudio.core.model.TransferPreviewResponse
import com.photostudio.core.network.MobileAuthSession
import com.photostudio.core.security.AppPreferences
import com.photostudio.core.security.AppPreferencesRepository
import com.photostudio.core.security.PairedSessionStore
import com.photostudio.gallery.sync.BackupWorkScheduler
import com.photostudio.gallery.sync.HttpDesktopApiClientAdapter
import com.photostudio.gallery.sync.LiveEventCoordinator
import com.photostudio.gallery.sync.SyncEngine
import com.photostudio.gallery.sync.TransferLiveProgress
import dagger.hilt.android.lifecycle.HiltViewModel
import dagger.hilt.android.qualifiers.ApplicationContext
import javax.inject.Inject
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

data class SyncUiState(
    val isPaired: Boolean = false,
    val wifiOnlySync: Boolean = true,
    val autoBackupEnabled: Boolean = false,
    val chargingOnlyBackup: Boolean = false,
    val isSyncingNow: Boolean = false,
    val isSseConnected: Boolean = false,
    val lastLiveEvent: LiveEventDto? = null,
    val conflictPolicy: ConflictResolutionPolicy = ConflictResolutionPolicy.KEEP_BOTH_AND_NOTIFY,
    val rules: List<SyncRuleEntity> = emptyList(),
    val localTransfers: List<TransferRecordEntity> = emptyList(),
    val liveProgressMap: Map<String, TransferLiveProgress> = emptyMap(),
    val availableBuckets: List<MediaFolderSummary> = emptyList(),
    val remoteFolders: List<RemoteFolderDto> = emptyList(),
    val remoteAlbums: List<RemoteAlbumDto> = emptyList(),
    val people: List<PersonProfileDto> = emptyList(),
    val remoteTransferHistory: List<TransferHistoryItem> = emptyList(),
    val tombstones: List<SyncTombstoneEntity> = emptyList(),
    val pendingRelays: List<RelayItemDto> = emptyList(),
    val lastConflicts: List<SyncConflictDto> = emptyList(),
    val transferPreview: TransferPreviewResponse? = null,
    val statusMessage: String? = null,
    val errorMessage: String? = null,
)

@HiltViewModel
class SyncViewModel @Inject constructor(
    @param:ApplicationContext private val context: Context,
    private val syncEngine: SyncEngine,
    private val galleryRepository: GalleryRepository,
    private val syncRuleDao: SyncRuleDao,
    private val syncTombstoneDao: SyncTombstoneDao,
    private val transferRecordDao: TransferRecordDao,
    private val sessionStore: PairedSessionStore,
    private val preferencesRepository: AppPreferencesRepository,
    private val apiAdapter: HttpDesktopApiClientAdapter,
    private val liveEventCoordinator: LiveEventCoordinator,
) : ViewModel() {

    private val localState = MutableStateFlow(SyncUiState())

    val uiState: StateFlow<SyncUiState> = combine(
        localState,
        preferencesRepository.preferences,
        syncRuleDao.observeAll(),
        transferRecordDao.observeRecent(),
        syncTombstoneDao.observeAll(),
        sessionStore.session,
        liveEventCoordinator.isStreamActive,
        liveEventCoordinator.lastReceivedEvent,
        syncEngine.activeProgress,
        galleryRepository.observeBuckets(),
    ) { values ->
        val base = values[0] as SyncUiState
        val prefs = values[1] as AppPreferences
        @Suppress("UNCHECKED_CAST")
        val rules = values[2] as List<SyncRuleEntity>
        @Suppress("UNCHECKED_CAST")
        val transfers = values[3] as List<TransferRecordEntity>
        @Suppress("UNCHECKED_CAST")
        val tombstones = values[4] as List<SyncTombstoneEntity>
        val session = values[5]
        val sseActive = values[6] as Boolean
        val lastEvent = values[7] as LiveEventDto?
        @Suppress("UNCHECKED_CAST")
        val liveProgress = values[8] as Map<String, TransferLiveProgress>
        @Suppress("UNCHECKED_CAST")
        val buckets = values[9] as List<MediaFolderSummary>

        base.copy(
            isPaired = session != null,
            wifiOnlySync = prefs.wifiOnlySync,
            autoBackupEnabled = prefs.autoBackupEnabled,
            chargingOnlyBackup = prefs.chargingOnlyBackup,
            rules = rules,
            localTransfers = transfers,
            tombstones = tombstones,
            isSseConnected = sseActive,
            lastLiveEvent = lastEvent,
            liveProgressMap = liveProgress,
            availableBuckets = buckets,
        )
    }.stateIn(
        scope = viewModelScope,
        started = SharingStarted.WhileSubscribed(5_000),
        initialValue = SyncUiState(),
    )

    init {
        viewModelScope.launch {
            liveEventCoordinator.events.collect { event ->
                if (event.eventType.contains("sync") || event.eventType.contains("transfer")) {
                    refreshRemoteSyncMetadata()
                }
            }
        }
    }

    fun setWifiOnly(enabled: Boolean) {
        viewModelScope.launch {
            preferencesRepository.setWifiOnlySync(enabled)
            val prefs = preferencesRepository.preferences.first()
            BackupWorkScheduler.updatePeriodicBackup(
                context = context,
                enabled = prefs.autoBackupEnabled,
                wifiOnly = enabled,
                requiresCharging = prefs.chargingOnlyBackup,
            )
        }
    }

    fun setAutoBackup(enabled: Boolean) {
        viewModelScope.launch {
            preferencesRepository.setAutoBackupEnabled(enabled)
            val prefs = preferencesRepository.preferences.first()
            BackupWorkScheduler.updatePeriodicBackup(
                context = context,
                enabled = enabled,
                wifiOnly = prefs.wifiOnlySync,
                requiresCharging = prefs.chargingOnlyBackup,
            )
        }
    }

    fun setChargingOnly(enabled: Boolean) {
        viewModelScope.launch {
            preferencesRepository.setChargingOnlyBackup(enabled)
            val prefs = preferencesRepository.preferences.first()
            BackupWorkScheduler.updatePeriodicBackup(
                context = context,
                enabled = prefs.autoBackupEnabled,
                wifiOnly = prefs.wifiOnlySync,
                requiresCharging = enabled,
            )
        }
    }

    fun setConflictPolicy(policy: ConflictResolutionPolicy) {
        localState.update { it.copy(conflictPolicy = policy) }
    }

    fun syncNow() {
        viewModelScope.launch {
            localState.update { it.copy(isSyncingNow = true, errorMessage = null, statusMessage = null) }
            val result = syncEngine.runDifferentialSync(localState.value.conflictPolicy)
            result.onSuccess { summary ->
                localState.update {
                    it.copy(
                        isSyncingNow = false,
                        lastConflicts = summary.conflictsDetected,
                        statusMessage = "Sync complete: ${summary.uploadedCount} uploaded, ${summary.downloadedCount} downloaded, ${summary.deduplicatedCount} deduplicated, cursor=${summary.newCursor}.",
                    )
                }
                refreshRemoteSyncMetadata()
            }.onFailure { err ->
                localState.update {
                    it.copy(
                        isSyncingNow = false,
                        errorMessage = "Sync failed: ${err.message}",
                    )
                }
            }
        }
    }

    fun enqueueBackgroundWork() {
        viewModelScope.launch {
            val wifiOnly = preferencesRepository.preferences.first().wifiOnlySync
            BackupWorkScheduler.triggerSyncNow(context, wifiOnly)
            localState.update { it.copy(statusMessage = "Queued background WorkManager sync (dataSync).") }
        }
    }

    fun uploadBucketNow(bucketId: String) {
        viewModelScope.launch {
            localState.update { it.copy(isSyncingNow = true, errorMessage = null) }
            val items = galleryRepository.getBucketSnapshot(bucketId).take(50)
            syncEngine.uploadBatch(items)
                .onSuccess { sum ->
                    localState.update {
                        it.copy(
                            isSyncingNow = false,
                            statusMessage = "Bucket upload: ${sum.uploadedCount} sent, ${sum.deduplicatedCount} dedup, ${sum.failedCount} failed.",
                        )
                    }
                }
                .onFailure { err ->
                    localState.update {
                        it.copy(
                            isSyncingNow = false,
                            errorMessage = "Bucket upload failed: ${err.message}",
                        )
                    }
                }
        }
    }

    fun uploadBatch(items: List<MediaItem>) {
        if (items.isEmpty()) return
        viewModelScope.launch {
            localState.update { it.copy(isSyncingNow = true, errorMessage = null) }
            syncEngine.uploadBatch(items)
                .onSuccess { sum ->
                    localState.update {
                        it.copy(
                            isSyncingNow = false,
                            statusMessage = "Uploaded ${sum.uploadedCount} item(s), ${sum.deduplicatedCount} deduplicated, ${sum.failedCount} failed.",
                        )
                    }
                }
                .onFailure { err ->
                    localState.update {
                        it.copy(
                            isSyncingNow = false,
                            errorMessage = "Batch upload failed: ${err.message}",
                        )
                    }
                }
        }
    }

    fun uploadMediaItem(item: MediaItem) {
        viewModelScope.launch {
            syncEngine.uploadSingleItemResumable(item)
                .onSuccess { wasDedup ->
                    localState.update {
                        it.copy(
                            statusMessage = if (wasDedup) {
                                "${item.displayName} deduplicated on PC (SHA-256 matched)."
                            } else {
                                "Uploaded ${item.displayName} to PC."
                            },
                        )
                    }
                }
                .onFailure { err ->
                    localState.update { it.copy(errorMessage = "Upload failed: ${err.message}") }
                }
        }
    }

    fun createSyncRule(folderPath: String, direction: String, wifiOnly: Boolean) {
        val clean = folderPath.trim()
        if (clean.isEmpty()) return
        viewModelScope.launch {
            syncEngine.createRule(clean, direction, wifiOnly)
                .onSuccess {
                    localState.update { it.copy(statusMessage = "Saved sync rule for $clean.") }
                }
                .onFailure { err ->
                    localState.update { it.copy(errorMessage = err.message) }
                }
        }
    }

    fun toggleRule(rule: SyncRuleEntity, enabled: Boolean) {
        viewModelScope.launch {
            syncEngine.toggleRuleEnabled(rule, enabled)
        }
    }

    fun pauseTransfer(transferId: String) {
        viewModelScope.launch {
            syncEngine.pauseActiveTransfer(transferId)
            localState.update { it.copy(statusMessage = "Transfer paused.") }
        }
    }

    fun cancelTransfer(transferId: String) {
        viewModelScope.launch {
            syncEngine.cancelActiveTransfer(transferId)
        }
    }

    fun resumePausedTransfer(transfer: TransferRecordEntity) {
        viewModelScope.launch {
            val allLocal = galleryRepository.getAllActiveSnapshot()
            val match = allLocal.firstOrNull { it.contentUri == transfer.localUri }
                ?: allLocal.firstOrNull { it.displayName == transfer.displayName && it.sizeBytes == transfer.totalBytes }
            if (match == null) {
                localState.update { it.copy(errorMessage = "Original local file for ${transfer.displayName} is no longer available.") }
                return@launch
            }
            syncEngine.uploadSingleItemResumable(match, existingTransferId = transfer.transferId)
                .onSuccess { wasDedup ->
                    localState.update {
                        it.copy(
                            statusMessage = if (wasDedup) {
                                "${match.displayName} deduplicated on PC."
                            } else {
                                "Resumed & completed upload of ${match.displayName}."
                            },
                        )
                    }
                }
                .onFailure { err ->
                    if (err.message?.contains("paused", ignoreCase = true) != true) {
                        localState.update { it.copy(errorMessage = "Resume failed: ${err.message}") }
                    }
                }
        }
    }

    fun previewTransfer(folderPath: String) {
        viewModelScope.launch {
            syncEngine.previewFolderTransfer(folderPath)
                .onSuccess { preview ->
                    localState.update { it.copy(transferPreview = preview) }
                }
                .onFailure { err ->
                    localState.update { it.copy(errorMessage = err.message) }
                }
        }
    }

    fun clearPreview() {
        localState.update { it.copy(transferPreview = null) }
    }

    fun refreshRemoteSyncMetadata() {
        val persisted = sessionStore.session.value ?: return
        val client = apiAdapter.clientFor(persisted)
        val session = MobileAuthSession(
            baseUrl = persisted.baseUrl,
            deviceId = persisted.deviceId,
            authToken = persisted.authToken,
            certSha256Prefix = persisted.normalizedCertPin,
            installationType = persisted.installationType,
        )
        viewModelScope.launch {
            val history = client.fetchTransferHistory(session).getOrNull()?.transfers.orEmpty()
            val relays = client.fetchPendingRelays(session).getOrNull()?.items.orEmpty()
            val folders = client.fetchFolders(session).getOrNull()?.folders.orEmpty()
            val albums = client.fetchAlbums(session).getOrNull()?.albums.orEmpty()
            val people = client.fetchPeople(session).getOrNull()?.people.orEmpty()
            localState.update {
                it.copy(
                    remoteTransferHistory = history,
                    pendingRelays = relays,
                    remoteFolders = folders,
                    remoteAlbums = albums,
                    people = people,
                )
            }
        }
    }

    fun stageRelay(mediaId: Long, targetDeviceId: String? = null) {
        viewModelScope.launch {
            syncEngine.stageRelay(mediaId, targetDeviceId)
                .onSuccess { staged ->
                    localState.update { it.copy(statusMessage = "Staged media #$mediaId for phone relay (${staged.relayId}).") }
                    refreshRemoteSyncMetadata()
                }
                .onFailure { err ->
                    localState.update { it.copy(errorMessage = "Relay stage failed: ${err.message}") }
                }
        }
    }

    fun downloadRelayItem(relay: RelayItemDto) {
        viewModelScope.launch {
            syncEngine.downloadRelayItem(relay)
                .onSuccess { bytes ->
                    localState.update {
                        it.copy(statusMessage = "Downloaded relayed item ${relay.path.substringAfterLast('/')} (${bytes / 1024} KB).")
                    }
                    refreshRemoteSyncMetadata()
                }
                .onFailure { err ->
                    localState.update { it.copy(errorMessage = "Relay download failed: ${err.message}") }
                }
        }
    }

    fun clearTombstone(key: String) {
        viewModelScope.launch {
            syncTombstoneDao.deleteByKey(key)
        }
    }

    fun consumeMessages() {
        localState.update { it.copy(statusMessage = null, errorMessage = null) }
    }
}
