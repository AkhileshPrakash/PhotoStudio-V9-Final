package com.photostudio.gallery.sync

import android.content.ContentValues
import android.content.Context
import android.media.MediaScannerConnection
import android.os.Build
import android.os.Environment
import android.os.StatFs
import android.provider.MediaStore
import androidx.core.net.toUri
import androidx.glance.appwidget.updateAll
import com.photostudio.core.media.GalleryRepository
import com.photostudio.core.media.db.SyncCursorDao
import com.photostudio.core.media.db.SyncCursorEntity
import com.photostudio.core.media.db.SyncRuleDao
import com.photostudio.core.media.db.SyncRuleEntity
import com.photostudio.core.media.db.SyncTombstoneDao
import com.photostudio.core.media.db.SyncTombstoneEntity
import com.photostudio.core.media.db.TransferRecordDao
import com.photostudio.core.media.db.TransferRecordEntity
import com.photostudio.core.model.ConflictResolutionPolicy
import com.photostudio.core.model.CreateSyncRuleRequest
import com.photostudio.core.model.LocalMediaFingerprint
import com.photostudio.core.model.MediaItem
import com.photostudio.core.model.RelayItemDto
import com.photostudio.core.model.RelayStageRequest
import com.photostudio.core.model.RemoteMediaItem
import com.photostudio.core.model.SyncConflictDto
import com.photostudio.core.model.SyncDiffRequest
import com.photostudio.core.model.TransferPreviewRequest
import com.photostudio.core.model.UploadFinalizeRequest
import com.photostudio.core.model.UploadInitRequest
import com.photostudio.core.network.ContractMockDesktopApiClient
import com.photostudio.core.network.DesktopApiClient
import com.photostudio.core.network.LanNetworkMonitor
import com.photostudio.core.network.MobileAuthSession
import com.photostudio.core.security.AppPreferencesRepository
import com.photostudio.core.security.PairedSessionStore
import com.photostudio.core.security.PersistedMobileSession
import com.photostudio.gallery.widget.PhotoStudioGlanceWidget
import dagger.hilt.android.qualifiers.ApplicationContext
import java.io.File
import java.io.FileOutputStream
import java.io.FilterOutputStream
import java.io.InputStream
import java.io.OutputStream
import java.security.DigestOutputStream
import java.security.MessageDigest
import java.util.UUID
import java.util.concurrent.ConcurrentHashMap
import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.withContext

data class SyncRunSummary(
    val uploadedCount: Int,
    val deduplicatedCount: Int,
    val conflictsDetected: List<SyncConflictDto>,
    val changesApplied: Int,
    val newCursor: Long,
    val downloadedCount: Int = 0,
)

data class BatchUploadSummary(
    val uploadedCount: Int,
    val deduplicatedCount: Int,
    val failedCount: Int,
)

data class TransferLiveProgress(
    val transferId: String,
    val bytesTransferred: Long,
    val totalBytes: Long,
    val bytesPerSec: Long,
    val etaSeconds: Long,
)

private class TransferPausedException : Exception("Transfer paused by user")

@Singleton
class SyncEngine @Inject constructor(
    @param:ApplicationContext private val context: Context,
    private val galleryRepository: GalleryRepository,
    private val syncRuleDao: SyncRuleDao,
    private val syncTombstoneDao: SyncTombstoneDao,
    private val transferRecordDao: TransferRecordDao,
    private val syncCursorDao: SyncCursorDao,
    private val sessionStore: PairedSessionStore,
    private val preferencesRepository: AppPreferencesRepository,
    private val httpClient: HttpDesktopApiClientAdapter,
    private val lanNetworkMonitor: LanNetworkMonitor,
) {
    private val _activeProgress = MutableStateFlow<Map<String, TransferLiveProgress>>(emptyMap())
    val activeProgress: StateFlow<Map<String, TransferLiveProgress>> = _activeProgress.asStateFlow()

    private val pauseRequests = ConcurrentHashMap.newKeySet<String>()

    /**
     * Evaluates whether background sync is permitted under user Wi-Fi preferences.
     */
    fun canSyncNow(persisted: PersistedMobileSession, wifiOnly: Boolean): Boolean {
        if (persisted.isMockSession) return true
        val lan = lanNetworkMonitor.currentStatus()
        if (!lan.isConnected) return false
        return if (wifiOnly) lan.isWifiOrEthernet && lan.isUnmetered else lan.isWifiOrEthernet
    }

    fun hasEnoughLocalStorage(
        requiredBytes: Long,
        targetDir: File = context.filesDir,
    ): Boolean {
        val available = runCatching { StatFs(targetDir.absolutePath).availableBytes }.getOrDefault(Long.MAX_VALUE)
        return hasEnoughStorageBytes(availableBytes = available, requiredBytes = requiredBytes)
    }

    suspend fun uploadBatch(items: List<MediaItem>): Result<BatchUploadSummary> = withContext(Dispatchers.IO) {
        runCatching {
            val persisted = sessionStore.session.value ?: error("No paired PhotoStudio controller")
            val prefs = preferencesRepository.preferences.first()
            require(canSyncNow(persisted, prefs.wifiOnlySync)) {
                "Unmetered local Wi-Fi is required for uploads"
            }
            val client = httpClient.clientFor(persisted)
            val session = persisted.toAuthSession()
            var uploaded = 0
            var dedup = 0
            var failed = 0
            for (item in items) {
                runCatching { uploadItemInternal(client, session, item, null) }
                    .onSuccess { wasDedup -> if (wasDedup) dedup++ else uploaded++ }
                    .onFailure { failed++ }
            }
            BatchUploadSummary(uploadedCount = uploaded, deduplicatedCount = dedup, failedCount = failed)
        }
    }

    suspend fun uploadSingleItemResumable(
        item: MediaItem,
        existingTransferId: String? = null,
    ): Result<Boolean> = withContext(Dispatchers.IO) {
        runCatching {
            val persisted = sessionStore.session.value ?: error("No paired PhotoStudio controller")
            val prefs = preferencesRepository.preferences.first()
            require(canSyncNow(persisted, prefs.wifiOnlySync)) {
                "Unmetered local Wi-Fi is required for uploads"
            }
            val client = httpClient.clientFor(persisted)
            val session = persisted.toAuthSession()
            uploadItemInternal(client, session, item, existingTransferId)
        }
    }

    suspend fun runDifferentialSync(
        conflictPolicy: ConflictResolutionPolicy = ConflictResolutionPolicy.KEEP_BOTH_AND_NOTIFY,
    ): Result<SyncRunSummary> = withContext(Dispatchers.IO) {
        runCatching {
            val persisted = sessionStore.session.value ?: error("No paired PhotoStudio controller")
            val prefs = preferencesRepository.preferences.first()
            require(canSyncNow(persisted, prefs.wifiOnlySync)) {
                "Local Wi-Fi is required for differential sync"
            }

            val client = httpClient.clientFor(persisted)
            val session = persisted.toAuthSession()
            val serverId = "${persisted.host}:${persisted.port}"
            val currentCursor = syncCursorDao.get(serverId) ?: SyncCursorEntity(
                serverId = serverId,
                syncCursor = 0L,
                lastEventId = 0L,
                lastSyncEpochMs = 0L,
            )

            // Sync rules from controller -> local Room cache
            client.fetchSyncRules(session).getOrNull()?.let { remoteRules ->
                val entities = remoteRules.rules.map {
                    SyncRuleEntity(
                        id = it.id,
                        folderPath = it.folderPath,
                        bucketId = null,
                        direction = it.direction,
                        wifiOnly = it.wifiOnly,
                        enabled = it.enabled,
                        updatedEpochMs = System.currentTimeMillis(),
                    )
                }
                syncRuleDao.upsertAll(entities)
            }

            val allRules = syncRuleDao.getAll()
            val ruleScope = evaluateSyncRuleScope(allRules)
            val allLocal = galleryRepository.getAllActiveSnapshot()
            val hasUploadRule = ruleScope.allowUpload
            val hasDownloadRule = ruleScope.allowDownload

            val scopedLocal = if (!hasUploadRule) {
                emptyList()
            } else {
                allLocal.filter { item ->
                    val rel = item.relativePath?.trimEnd('/')?.let { "$it/${item.displayName}" } ?: item.displayName
                    isPathAllowedByRules(rel, allRules, direction = SyncDirection.UPLOAD)
                }.take(100)
            }

            val fingerprints = scopedLocal.mapNotNull { item ->
                val sha = galleryRepository.computeAndCacheSha256(item) ?: return@mapNotNull null
                LocalMediaFingerprint(
                    path = item.relativePath?.trimEnd('/')?.let { "$it/${item.displayName}" } ?: item.displayName,
                    sha256 = sha,
                    size = item.sizeBytes,
                    modifiedMs = item.dateModifiedMs,
                )
            }

            val tombstones = syncTombstoneDao.getAllKeys()
            val diffResp = client.computeSyncDiff(
                session,
                SyncDiffRequest(
                    cursor = currentCursor.syncCursor,
                    localItems = fingerprints,
                    tombstones = tombstones,
                ),
            ).getOrThrow()

            // Record remote tombstones locally (non-destructive: we never silently delete local originals)
            val now = System.currentTimeMillis()
            for (tomb in diffResp.tombstones) {
                syncTombstoneDao.upsert(
                    SyncTombstoneEntity(
                        itemKey = tomb,
                        sha256 = null,
                        reason = "remote_tombstone",
                        createdEpochMs = now,
                    ),
                )
            }

            // Upload missing items unless blocked by conflict policy or download_only rules
            val conflictPaths = diffResp.conflicts.map { it.path }.toSet()
            var uploadedCount = 0
            var dedupCount = 0

            if (hasUploadRule) {
                val uploadSet = diffResp.toUpload.toSet()
                for (item in scopedLocal) {
                    val fullRel = item.relativePath?.trimEnd('/')?.let { "$it/${item.displayName}" } ?: item.displayName
                    val shouldUpload = uploadSet.contains(fullRel) || uploadSet.contains(item.displayName)
                    val isConflicted = conflictPaths.contains(fullRel)
                    if (!shouldUpload) continue
                    if (isConflicted && conflictPolicy == ConflictResolutionPolicy.PREFER_REMOTE) continue
                    if (isConflicted && conflictPolicy == ConflictResolutionPolicy.ASK_USER) continue

                    val wasDedup = uploadItemInternal(client, session, item, null)
                    if (wasDedup) dedupCount++ else uploadedCount++
                }
            }

            // Download remote additions only when permitted by active rule scope and non-conflicting
            var downloadedCount = 0
            if (hasDownloadRule && diffResp.toDownload.isNotEmpty()) {
                val localShas = allLocal.mapNotNull { it.sha256?.lowercase() }.toHashSet()
                val tombstoneSet = tombstones.toHashSet()
                for (remote in diffResp.toDownload.take(25)) {
                    if (!isPathAllowedByRules(remote.path, allRules, direction = SyncDirection.DOWNLOAD)) {
                        continue
                    }
                    val remoteSha = remote.sha256?.lowercase()
                    if (remoteSha != null && localShas.contains(remoteSha)) continue
                    // Previously downloaded items may not have a cached catalog hash yet.
                    // Compare actual content before skipping; name or size alone is unsafe.
                    if (remoteSha != null && remoteSha.length == 64) {
                        val filename = remote.path.substringAfterLast('/')
                        val alreadyPresent = allLocal.any { item ->
                            item.displayName == filename && item.sizeBytes == remote.size &&
                                (item.sha256 ?: galleryRepository.computeAndCacheSha256(item))?.equals(remoteSha, ignoreCase = true) == true
                        }
                        if (alreadyPresent) continue
                    }
                    if (tombstoneSet.contains(remote.path)) continue
                    val isConflicted = conflictPaths.contains(remote.path)
                    if (isConflicted && (conflictPolicy == ConflictResolutionPolicy.PREFER_LOCAL || conflictPolicy == ConflictResolutionPolicy.ASK_USER)) {
                        continue
                    }
                    val dlRes = downloadRemoteItemInternal(client, session, remote, transferLabel = "SYNC_DOWNLOAD")
                    if (dlRes.isSuccess) {
                        downloadedCount++
                    }
                }
                if (downloadedCount > 0) {
                    galleryRepository.syncLocalCatalog()
                }
            }

            // Pull incremental change cursor
            var nextCursor = diffResp.cursor.coerceAtLeast(currentCursor.syncCursor)
            var changesApplied = 0
            val changesResp = client.fetchSyncChanges(session, nextCursor).getOrNull()
            if (changesResp != null) {
                nextCursor = changesResp.nextCursor.coerceAtLeast(nextCursor)
                changesApplied = changesResp.changes.size
            }

            syncCursorDao.upsert(
                currentCursor.copy(
                    syncCursor = nextCursor,
                    lastSyncEpochMs = System.currentTimeMillis(),
                ),
            )
            runCatching { PhotoStudioGlanceWidget().updateAll(context) }

            SyncRunSummary(
                uploadedCount = uploadedCount,
                deduplicatedCount = dedupCount,
                conflictsDetected = diffResp.conflicts,
                changesApplied = changesApplied,
                newCursor = nextCursor,
                downloadedCount = downloadedCount,
            )
        }
    }

    suspend fun createRule(folderPath: String, direction: String, wifiOnly: Boolean): Result<SyncRuleEntity> =
        withContext(Dispatchers.IO) {
            runCatching {
                val persisted = sessionStore.session.value
                val remote = if (persisted != null) {
                    httpClient.clientFor(persisted).createSyncRule(
                        persisted.toAuthSession(),
                        CreateSyncRuleRequest(
                            folderPath = folderPath,
                            direction = direction,
                            wifiOnly = wifiOnly,
                            enabled = true,
                        ),
                    ).getOrNull()
                } else {
                    null
                }
                val entity = SyncRuleEntity(
                    id = remote?.id?.ifBlank { UUID.randomUUID().toString() } ?: UUID.randomUUID().toString(),
                    folderPath = folderPath,
                    bucketId = null,
                    direction = direction,
                    wifiOnly = wifiOnly,
                    enabled = true,
                    updatedEpochMs = System.currentTimeMillis(),
                )
                syncRuleDao.upsert(entity)
                entity
            }
        }

    suspend fun toggleRuleEnabled(rule: SyncRuleEntity, enabled: Boolean) = withContext(Dispatchers.IO) {
        syncRuleDao.upsert(rule.copy(enabled = enabled, updatedEpochMs = System.currentTimeMillis()))
    }

    suspend fun recordLocalDeletionTombstone(itemKey: String, sha256: String?) = withContext(Dispatchers.IO) {
        syncTombstoneDao.upsert(
            SyncTombstoneEntity(
                itemKey = itemKey,
                sha256 = sha256,
                reason = "local_delete",
                createdEpochMs = System.currentTimeMillis(),
            ),
        )
    }

    suspend fun previewFolderTransfer(folderPath: String): Result<com.photostudio.core.model.TransferPreviewResponse> =
        withContext(Dispatchers.IO) {
            runCatching {
                val persisted = sessionStore.session.value ?: error("Not paired")
                httpClient.clientFor(persisted).previewTransfer(
                    persisted.toAuthSession(),
                    TransferPreviewRequest(folder = folderPath),
                ).getOrThrow()
            }
        }

    suspend fun pauseActiveTransfer(transferId: String) = withContext(Dispatchers.IO) {
        pauseRequests.add(transferId)
        val existing = transferRecordDao.getActiveOrResumable().firstOrNull { it.transferId == transferId }
        if (existing != null) {
            transferRecordDao.updateState(
                transferId = transferId,
                state = "PAUSED",
                transferredBytes = existing.transferredBytes,
                errorMessage = null,
                updatedEpochMs = System.currentTimeMillis(),
            )
        }
        _activeProgress.update { it - transferId }
    }

    suspend fun cancelActiveTransfer(transferId: String): Result<Unit> = withContext(Dispatchers.IO) {
        runCatching {
            pauseRequests.remove(transferId)
            val persisted = sessionStore.session.value
            if (persisted != null) {
                httpClient.clientFor(persisted).cancelTransfer(persisted.toAuthSession(), transferId)
            }
            transferRecordDao.updateState(
                transferId = transferId,
                state = "CANCELLED",
                transferredBytes = 0L,
                errorMessage = null,
                updatedEpochMs = System.currentTimeMillis(),
            )
            _activeProgress.update { it - transferId }
        }
    }

    suspend fun stageRelay(mediaId: Long, targetDeviceId: String? = null) = withContext(Dispatchers.IO) {
        val persisted = sessionStore.session.value ?: return@withContext Result.failure(IllegalStateException("Not paired"))
        httpClient.clientFor(persisted).stageRelayItem(
            persisted.toAuthSession(),
            RelayStageRequest(mediaId = mediaId, targetDeviceId = targetDeviceId?.takeIf { it.isNotBlank() }),
        )
    }

    suspend fun downloadRelayItem(relay: RelayItemDto): Result<Long> = withContext(Dispatchers.IO) {
        val mediaId = relay.mediaId ?: return@withContext Result.failure(
            IllegalArgumentException("Relay ${relay.relayId} has no mediaId"),
        )
        val persisted = sessionStore.session.value ?: return@withContext Result.failure(
            IllegalStateException("No paired PhotoStudio controller"),
        )
        val prefs = preferencesRepository.preferences.first()
        if (!canSyncNow(persisted, prefs.wifiOnlySync)) {
            return@withContext Result.failure(IllegalStateException("Local Wi-Fi is required for relay downloads"))
        }
        val remote = RemoteMediaItem(
            id = mediaId,
            path = relay.path,
            kind = if (relay.path.endsWith(".mp4", ignoreCase = true) || relay.path.endsWith(".mov", ignoreCase = true)) {
                "video"
            } else {
                "photo"
            },
            size = relay.size,
        )
        downloadRemoteItemInternal(
            client = httpClient.clientFor(persisted),
            session = persisted.toAuthSession(),
            remote = remote,
            transferLabel = "RELAY_DOWNLOAD",
        ).also { res ->
            if (res.isSuccess) {
                galleryRepository.syncLocalCatalog()
            }
        }
    }

    private suspend fun downloadRemoteItemInternal(
        client: DesktopApiClient,
        session: MobileAuthSession,
        remote: RemoteMediaItem,
        transferLabel: String,
    ): Result<Long> = runCatching {
        val transferId = UUID.randomUUID().toString()
        val displayName = remote.path.substringAfterLast('/').ifBlank { "photostudio_${remote.id}.jpg" }
        val isVideo = remote.kind.equals("video", ignoreCase = true)
        val ext = displayName.substringAfterLast('.', "").lowercase()
        val inferredMime = when (ext) {
            "png" -> "image/png"
            "webp" -> "image/webp"
            "gif" -> "image/gif"
            "bmp" -> "image/bmp"
            "heic", "heif" -> "image/heif"
            "jpg", "jpeg" -> "image/jpeg"
            "mp4", "m4v" -> "video/mp4"
            "mkv" -> "video/x-matroska"
            "mov" -> "video/quicktime"
            "webm" -> "video/webm"
            else -> if (isVideo) "video/mp4" else "image/jpeg"
        }
        val mime = remote.mimeType?.takeIf { it.isNotBlank() } ?: inferredMime

        require(hasEnoughLocalStorage(remote.size)) {
            "Insufficient free storage for ${remote.size / (1024 * 1024)} MB download"
        }

        transferRecordDao.upsert(
            TransferRecordEntity(
                transferId = transferId,
                direction = transferLabel,
                displayName = displayName,
                localUri = null,
                remoteMediaId = remote.id,
                uploadSessionId = null,
                sha256 = remote.sha256,
                totalBytes = remote.size,
                transferredBytes = 0L,
                state = "RUNNING",
                errorMessage = null,
                updatedEpochMs = System.currentTimeMillis(),
            ),
        )

        val startTimeMs = System.currentTimeMillis()
        var copiedBytes = 0L
        val expectedSha = remote.sha256?.trim()?.lowercase()?.takeIf { it.length == 64 && it.all { ch -> ch in '0'..'9' || ch in 'a'..'f' } }
        val md = if (expectedSha != null) MessageDigest.getInstance("SHA-256") else null
        fun progressStream(delegate: OutputStream): OutputStream = object : FilterOutputStream(
            if (md != null) DigestOutputStream(delegate, md) else delegate
        ) {
            override fun write(b: ByteArray, off: Int, len: Int) {
                if (pauseRequests.remove(transferId)) throw TransferPausedException()
                out.write(b, off, len)
                copiedBytes += len
                val prog = computeTransferProgress(
                    transferId = transferId,
                    transferredBytes = copiedBytes,
                    totalBytes = remote.size,
                    startTimeMs = startTimeMs,
                    initialOffsetBytes = 0L,
                )
                _activeProgress.update { it + (transferId to prog) }
            }

            override fun write(b: Int) {
                if (pauseRequests.remove(transferId)) throw TransferPausedException()
                out.write(b)
                copiedBytes += 1
            }
        }

        fun verifyDownloadedDigestOrThrow() {
            if (md != null && expectedSha != null) {
                val actualHex = md.digest().joinToString("") { "%02x".format(it) }
                if (!actualHex.equals(expectedSha, ignoreCase = true)) {
                    error("Downloaded SHA-256 mismatch for $displayName (expected ${expectedSha.take(12)}, got ${actualHex.take(12)})")
                }
            }
        }

        try {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                val collection = if (isVideo) {
                    MediaStore.Video.Media.getContentUri(MediaStore.VOLUME_EXTERNAL_PRIMARY)
                } else {
                    MediaStore.Images.Media.getContentUri(MediaStore.VOLUME_EXTERNAL_PRIMARY)
                }
                val relativeFolder = if (isVideo) "${Environment.DIRECTORY_MOVIES}/PhotoStudio" else "${Environment.DIRECTORY_PICTURES}/PhotoStudio"
                val values = ContentValues().apply {
                    put(MediaStore.MediaColumns.DISPLAY_NAME, displayName)
                    put(MediaStore.MediaColumns.MIME_TYPE, mime)
                    put(MediaStore.MediaColumns.RELATIVE_PATH, relativeFolder)
                    put(MediaStore.MediaColumns.IS_PENDING, 1)
                }
                val uri = context.contentResolver.insert(collection, values)
                    ?: error("Failed to allocate MediaStore row for $displayName")
                try {
                    copiedBytes = context.contentResolver.openOutputStream(uri)?.use { out ->
                        client.downloadOriginal(session, remote.id, progressStream(out)).getOrThrow()
                    } ?: error("Cannot open MediaStore output stream")
                    verifyDownloadedDigestOrThrow()
                    val publish = ContentValues().apply { put(MediaStore.MediaColumns.IS_PENDING, 0) }
                    context.contentResolver.update(uri, publish, null, null)
                } catch (t: Throwable) {
                    context.contentResolver.delete(uri, null, null)
                    throw t
                }
            } else {
                val dir = File(
                    Environment.getExternalStoragePublicDirectory(
                        if (isVideo) Environment.DIRECTORY_MOVIES else Environment.DIRECTORY_PICTURES,
                    ),
                    "PhotoStudio",
                ).apply { mkdirs() }
                val outFile = File(dir, displayName)
                try {
                    copiedBytes = FileOutputStream(outFile).use { out ->
                        client.downloadOriginal(session, remote.id, progressStream(out)).getOrThrow()
                    }
                    verifyDownloadedDigestOrThrow()
                } catch (t: Throwable) {
                    outFile.delete()
                    throw t
                }
                MediaScannerConnection.scanFile(context, arrayOf(outFile.absolutePath), arrayOf(mime), null)
            }

            transferRecordDao.updateState(
                transferId = transferId,
                state = "COMPLETED",
                transferredBytes = copiedBytes,
                errorMessage = null,
                updatedEpochMs = System.currentTimeMillis(),
            )
            copiedBytes
        } catch (paused: TransferPausedException) {
            transferRecordDao.updateState(
                transferId = transferId,
                state = "PAUSED",
                transferredBytes = copiedBytes,
                errorMessage = null,
                updatedEpochMs = System.currentTimeMillis(),
            )
            throw paused
        } catch (t: Throwable) {
            transferRecordDao.updateState(
                transferId = transferId,
                state = "PAUSED",
                transferredBytes = copiedBytes,
                errorMessage = t.message,
                updatedEpochMs = System.currentTimeMillis(),
            )
            throw t
        } finally {
            _activeProgress.update { it - transferId }
        }
    }

    private suspend fun uploadItemInternal(
        client: DesktopApiClient,
        session: MobileAuthSession,
        item: MediaItem,
        existingTransferId: String?,
    ): Boolean {
        val sha256 = galleryRepository.computeAndCacheSha256(item)
            ?: error("Unable to read stream for SHA-256: ${item.displayName}")
        val transferId = existingTransferId ?: UUID.randomUUID().toString()
        val relPath = item.relativePath?.trimEnd('/')?.let { "$it/${item.displayName}" } ?: item.displayName
        val priorBytes = if (existingTransferId != null) {
            transferRecordDao.getActiveOrResumable()
                .firstOrNull { it.transferId == existingTransferId }
                ?.transferredBytes
                ?.coerceAtLeast(0L)
                ?: 0L
        } else {
            0L
        }

        var lastAckedOffset = priorBytes
        val startTimeMs = System.currentTimeMillis()
        transferRecordDao.upsert(
            TransferRecordEntity(
                transferId = transferId,
                direction = "UPLOAD",
                displayName = item.displayName,
                localUri = item.contentUri,
                remoteMediaId = null,
                uploadSessionId = null,
                sha256 = sha256,
                totalBytes = item.sizeBytes,
                transferredBytes = lastAckedOffset,
                state = "RUNNING",
                errorMessage = null,
                updatedEpochMs = System.currentTimeMillis(),
            ),
        )

        return try {
            val initResp = client.initUpload(
                session,
                UploadInitRequest(
                    filename = item.displayName,
                    relativePath = relPath,
                    totalSize = item.sizeBytes,
                    sha256 = sha256,
                    mimeType = item.mimeType,
                    dateTakenMs = item.dateTakenMs,
                ),
            ).getOrThrow()

            if (initResp.deduplicated) {
                transferRecordDao.updateState(
                    transferId = transferId,
                    state = "DEDUPLICATED",
                    transferredBytes = item.sizeBytes,
                    errorMessage = null,
                    updatedEpochMs = System.currentTimeMillis(),
                )
                return true
            }

            val chunkSize = initResp.chunkSize.coerceIn(65_536, 2_097_152)
            var offset = initResp.receivedBytes.coerceAtLeast(0L)
            val initialOffset = offset
            lastAckedOffset = offset
            context.contentResolver.openInputStream(item.contentUri.toUri())?.use { stream ->
                skipExact(stream, offset)
                val buf = ByteArray(chunkSize)
                while (offset < item.sizeBytes) {
                    if (pauseRequests.remove(transferId)) {
                        throw TransferPausedException()
                    }
                    val read = stream.read(buf)
                    if (read <= 0) break
                    val slice = if (read == buf.size) buf else buf.copyOf(read)
                    val chunkResp = client.uploadChunk(session, initResp.uploadId, offset, slice).getOrThrow()
                    offset = chunkResp.receivedBytes.coerceAtLeast(offset + read)
                    lastAckedOffset = offset
                    val prog = computeTransferProgress(
                        transferId = transferId,
                        transferredBytes = offset,
                        totalBytes = item.sizeBytes,
                        startTimeMs = startTimeMs,
                        initialOffsetBytes = initialOffset,
                    )
                    _activeProgress.update { it + (transferId to prog) }
                    transferRecordDao.updateState(
                        transferId = transferId,
                        state = "RUNNING",
                        transferredBytes = offset,
                        errorMessage = null,
                        updatedEpochMs = System.currentTimeMillis(),
                    )
                }
            } ?: error("Cannot open contentUri ${item.contentUri}")

            val finalized = client.finalizeUpload(
                session,
                UploadFinalizeRequest(uploadId = initResp.uploadId, sha256 = sha256),
            ).getOrThrow()

            transferRecordDao.upsert(
                TransferRecordEntity(
                    transferId = transferId,
                    direction = "UPLOAD",
                    displayName = item.displayName,
                    localUri = item.contentUri,
                    remoteMediaId = finalized.mediaId,
                    uploadSessionId = initResp.uploadId,
                    sha256 = sha256,
                    totalBytes = item.sizeBytes,
                    transferredBytes = item.sizeBytes,
                    state = "COMPLETED",
                    errorMessage = null,
                    updatedEpochMs = System.currentTimeMillis(),
                ),
            )
            false
        } catch (paused: TransferPausedException) {
            transferRecordDao.updateState(
                transferId = transferId,
                state = "PAUSED",
                transferredBytes = lastAckedOffset,
                errorMessage = null,
                updatedEpochMs = System.currentTimeMillis(),
            )
            throw paused
        } catch (t: Throwable) {
            transferRecordDao.updateState(
                transferId = transferId,
                state = "PAUSED",
                transferredBytes = lastAckedOffset,
                errorMessage = t.message,
                updatedEpochMs = System.currentTimeMillis(),
            )
            throw t
        } finally {
            _activeProgress.update { it - transferId }
        }
    }

    enum class SyncDirection { UPLOAD, DOWNLOAD }

    data class SyncRuleScopeEvaluation(
        val allowUpload: Boolean,
        val allowDownload: Boolean,
        val enabledRuleCount: Int,
    )

    companion object {
        private const val MIN_FREE_HEADROOM_BYTES = 16L * 1024L * 1024L
        private val UPLOAD_MODES = setOf("upload_only", "phone_to_pc", "two_way", "two_way_additive")
        private val DOWNLOAD_MODES = setOf("download_only", "pc_to_phone", "two_way", "two_way_additive")

        fun normalizeSyncRelPath(raw: String): String? {
            val cleaned = raw.trim().replace('\\', '/')
            if (cleaned.isEmpty() || cleaned.contains('\u0000')) return null
            if (cleaned.startsWith('/')) return null
            val parts = cleaned.split('/').filter { it.isNotEmpty() }
            if (parts.isEmpty()) return null
            if (':' in parts[0]) return null
            if (parts.any { it == "." || it == ".." }) return null
            return parts.joinToString("/")
        }

        fun evaluateSyncRuleScope(rules: List<SyncRuleEntity>): SyncRuleScopeEvaluation {
            val enabled = rules.filter { it.enabled }
            if (enabled.isEmpty()) {
                // Fail-closed: empty or all-disabled rules never transfer media implicitly.
                return SyncRuleScopeEvaluation(allowUpload = false, allowDownload = false, enabledRuleCount = 0)
            }
            val allowUpload = enabled.any { it.direction.trim().lowercase() in UPLOAD_MODES }
            val allowDownload = enabled.any { it.direction.trim().lowercase() in DOWNLOAD_MODES }
            return SyncRuleScopeEvaluation(
                allowUpload = allowUpload,
                allowDownload = allowDownload,
                enabledRuleCount = enabled.size,
            )
        }

        fun isPathAllowedByRules(
            rawPath: String,
            rules: List<SyncRuleEntity>,
            direction: SyncDirection,
        ): Boolean {
            val normPath = normalizeSyncRelPath(rawPath)?.lowercase() ?: return false
            val enabled = rules.filter { it.enabled }
            if (enabled.isEmpty()) return false
            val allowedDirs = if (direction == SyncDirection.UPLOAD) UPLOAD_MODES else DOWNLOAD_MODES
            return enabled.any { rule ->
                val mode = rule.direction.trim().lowercase()
                if (mode !in allowedDirs) return@any false
                val folder = normalizeSyncRelPath(rule.folderPath)?.lowercase() ?: return@any false
                normPath == folder || normPath.startsWith("$folder/")
            }
        }

        fun hasEnoughStorageBytes(availableBytes: Long, requiredBytes: Long): Boolean {
            return availableBytes >= requiredBytes.coerceAtLeast(0L) + MIN_FREE_HEADROOM_BYTES
        }

        fun computeTransferProgress(
            transferId: String,
            transferredBytes: Long,
            totalBytes: Long,
            startTimeMs: Long,
            initialOffsetBytes: Long,
            nowMs: Long = System.currentTimeMillis(),
        ): TransferLiveProgress {
            val elapsedMs = (nowMs - startTimeMs).coerceAtLeast(100L)
            val deltaBytes = (transferredBytes - initialOffsetBytes).coerceAtLeast(0L)
            val bytesPerSec = (deltaBytes * 1000L) / elapsedMs
            val remainingBytes = (totalBytes - transferredBytes).coerceAtLeast(0L)
            val etaSeconds = if (bytesPerSec > 0L) remainingBytes / bytesPerSec else 0L
            return TransferLiveProgress(
                transferId = transferId,
                bytesTransferred = transferredBytes,
                totalBytes = totalBytes,
                bytesPerSec = bytesPerSec,
                etaSeconds = etaSeconds,
            )
        }
    }

    private fun skipExact(stream: InputStream, bytesToSkip: Long) {
        var remaining = bytesToSkip
        val discard = ByteArray(16_384)
        while (remaining > 0) {
            val skipped = stream.read(discard, 0, minOf(discard.size.toLong(), remaining).toInt())
            if (skipped <= 0) break
            remaining -= skipped
        }
    }

    private fun PersistedMobileSession.toAuthSession(): MobileAuthSession {
        return MobileAuthSession(
            baseUrl = baseUrl,
            deviceId = deviceId,
            authToken = authToken,
            certSha256Prefix = normalizedCertPin,
            installationType = installationType,
        )
    }
}

@Singleton
class HttpDesktopApiClientAdapter @Inject constructor(
    val httpClient: com.photostudio.core.network.HttpDesktopApiClient,
    val mockClient: ContractMockDesktopApiClient,
) {
    fun clientFor(session: PersistedMobileSession): DesktopApiClient {
        return if (session.isMockSession) mockClient else httpClient
    }
}
