package com.photostudio.core.media

import android.content.Context
import android.database.ContentObserver
import android.net.Uri
import android.os.Build
import android.os.Environment
import android.os.Handler
import android.os.Looper
import android.os.StatFs
import android.provider.DocumentsContract
import android.provider.MediaStore
import androidx.core.net.toUri
import androidx.paging.Pager
import androidx.paging.PagingConfig
import androidx.paging.PagingData
import androidx.paging.map
import com.photostudio.core.media.db.HiddenBucketDao
import com.photostudio.core.media.db.HiddenBucketEntity
import com.photostudio.core.media.db.LocalMediaDao
import com.photostudio.core.media.db.LogicalAlbumDao
import com.photostudio.core.media.db.LogicalAlbumEntity
import com.photostudio.core.media.db.LogicalAlbumItemEntity
import com.photostudio.core.media.db.SafFolderDao
import com.photostudio.core.media.db.SafFolderEntity
import com.photostudio.core.model.DuplicateMediaGroup
import com.photostudio.core.model.GallerySortOrder
import com.photostudio.core.model.LocalStorageSummary
import com.photostudio.core.model.LogicalAlbum
import com.photostudio.core.model.MediaExifMetadata
import com.photostudio.core.model.MediaFilterKind
import com.photostudio.core.model.MediaFolderSummary
import com.photostudio.core.model.MediaItem
import com.photostudio.core.model.MediaType
import com.photostudio.core.model.SafRootFolder
import com.photostudio.core.model.SmartAlbumSummary
import com.photostudio.core.model.SmartAlbumType
import dagger.hilt.android.qualifiers.ApplicationContext
import java.io.File
import java.security.MessageDigest
import java.util.UUID
import javax.inject.Inject
import javax.inject.Singleton
import kotlin.time.Duration.Companion.milliseconds
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.FlowPreview
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.MutableSharedFlow
import kotlinx.coroutines.flow.SharedFlow
import kotlinx.coroutines.flow.asSharedFlow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.debounce
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext

@OptIn(FlowPreview::class)
@Singleton
class GalleryRepository @Inject constructor(
    @param:ApplicationContext private val context: Context,
    private val scanner: MediaStoreScanner,
    private val localMediaDao: LocalMediaDao,
    private val logicalAlbumDao: LogicalAlbumDao,
    private val hiddenBucketDao: HiddenBucketDao,
    private val safFolderDao: SafFolderDao,
    private val exifReader: ExifMetadataReader,
    private val localMediaActions: LocalMediaActions,
) {
    private val repoScope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    private val syncMutex = Mutex()
    private val mediaChangeSignal = MutableSharedFlow<Unit>(extraBufferCapacity = 8)
    private val _catalogUpdatedEvents = MutableSharedFlow<Unit>(extraBufferCapacity = 8)
    val catalogUpdatedEvents: SharedFlow<Unit> = _catalogUpdatedEvents.asSharedFlow()

    private val contentObserver = object : ContentObserver(Handler(Looper.getMainLooper())) {
        override fun onChange(selfChange: Boolean) {
            mediaChangeSignal.tryEmit(Unit)
        }

        override fun onChange(selfChange: Boolean, uri: Uri?) {
            mediaChangeSignal.tryEmit(Unit)
        }
    }

    init {
        runCatching {
            context.contentResolver.registerContentObserver(
                MediaStore.Images.Media.EXTERNAL_CONTENT_URI,
                true,
                contentObserver,
            )
            context.contentResolver.registerContentObserver(
                MediaStore.Video.Media.EXTERNAL_CONTENT_URI,
                true,
                contentObserver,
            )
        }
        repoScope.launch {
            mediaChangeSignal
                .debounce(400.milliseconds)
                .collect {
                    syncLocalCatalog()
                    _catalogUpdatedEvents.tryEmit(Unit)
                }
        }
    }

    fun observeActiveCount(): Flow<Int> = localMediaDao.observeActiveCount()

    fun observeTrashCount(): Flow<Int> = localMediaDao.observeTrashCount()

    fun observeBuckets(): Flow<List<MediaFolderSummary>> =
        combine(localMediaDao.observeBuckets(), hiddenBucketDao.observeAll()) { rows, hidden ->
            val hiddenIds = hidden.map { it.bucketId }.toHashSet()
            rows.map { it.toDomain(hiddenIds) }
        }

    fun observeLogicalAlbums(): Flow<List<LogicalAlbum>> =
        logicalAlbumDao.observeAlbums().map { rows -> rows.map { it.toDomain() } }

    fun observeSafFolders(): Flow<List<SafRootFolder>> =
        safFolderDao.observeAll().map { rows -> rows.map { it.toDomain() } }

    fun observeTrashed(): Flow<List<MediaItem>> =
        localMediaDao.observeTrashed().map { rows -> rows.map { it.toDomain() } }

    fun pagedMedia(
        filterKind: MediaFilterKind,
        sortOrder: GallerySortOrder,
        searchQuery: String,
        bucketId: String?,
        includeHidden: Boolean = false,
    ): Flow<PagingData<MediaItem>> {
        val query = buildFilteredMediaQuery(
            filterKind = filterKind,
            sortOrder = sortOrder,
            searchQuery = searchQuery,
            bucketId = bucketId,
            includeHidden = includeHidden,
        )
        return Pager(
            config = PagingConfig(pageSize = 60, prefetchDistance = 24, enablePlaceholders = false),
            pagingSourceFactory = { localMediaDao.queryMediaPaged(query) },
        ).flow.map { pagingData -> pagingData.map { it.toDomain() } }
    }

    fun observeMediaList(
        filterKind: MediaFilterKind,
        sortOrder: GallerySortOrder,
        searchQuery: String,
        bucketId: String?,
        includeHidden: Boolean = false,
    ): Flow<List<MediaItem>> {
        val query = buildFilteredMediaQuery(
            filterKind = filterKind,
            sortOrder = sortOrder,
            searchQuery = searchQuery,
            bucketId = bucketId,
            includeHidden = includeHidden,
        )
        return localMediaDao.queryMediaList(query).map { list -> list.map { it.toDomain() } }
    }

    fun pagedLogicalAlbumMedia(albumId: String): Flow<PagingData<MediaItem>> {
        return Pager(
            config = PagingConfig(pageSize = 60, prefetchDistance = 24, enablePlaceholders = false),
            pagingSourceFactory = { localMediaDao.observeItemsInLogicalAlbum(albumId) },
        ).flow.map { pagingData -> pagingData.map { it.toDomain() } }
    }

    suspend fun getAllActiveSnapshot(): List<MediaItem> = withContext(Dispatchers.IO) {
        localMediaDao.getAllActiveSnapshot().map { it.toDomain() }
    }

    suspend fun getBucketSnapshot(bucketId: String): List<MediaItem> = withContext(Dispatchers.IO) {
        localMediaDao.getActiveByBucket(bucketId).map { it.toDomain() }
    }

    suspend fun computeAndCacheSha256(item: MediaItem): String? = withContext(Dispatchers.IO) {
        item.sha256?.takeIf { it.length == 64 }?.let { return@withContext it }
        val digest = runCatching {
            val md = MessageDigest.getInstance("SHA-256")
            context.contentResolver.openInputStream(item.contentUri.toUri())?.use { input ->
                val buf = ByteArray(64 * 1024)
                while (true) {
                    val read = input.read(buf)
                    if (read <= 0) break
                    md.update(buf, 0, read)
                }
            } ?: return@runCatching null
            md.digest().joinToString("") { "%02x".format(it) }
        }.getOrNull() ?: return@withContext null

        item.id.toLongOrNull()?.let { id ->
            localMediaDao.updateSha256(id, digest)
        }
        digest
    }

    suspend fun getSmartAlbumSummaries(includeHidden: Boolean = false): List<SmartAlbumSummary> = withContext(Dispatchers.IO) {
        val hiddenBuckets = if (includeHidden) emptySet() else hiddenBucketDao.getAllIds().toHashSet()
        val all = localMediaDao.getAllActiveSnapshot().filter { entity ->
            includeHidden || (!entity.isHidden && !hiddenBuckets.contains(entity.bucketId ?: "unknown"))
        }
        val thirtyDaysAgo = System.currentTimeMillis() - 30L * 86_400_000L
        listOf(
            SmartAlbumSummary(
                SmartAlbumType.RECENT_30_DAYS,
                all.count { it.dateTakenMs >= thirtyDaysAgo },
            ),
            SmartAlbumSummary(
                SmartAlbumType.SCREENSHOTS,
                all.count { (it.relativePath ?: "").contains("Screenshots", ignoreCase = true) || (it.bucketName ?: "").contains("Screenshots", ignoreCase = true) },
            ),
            SmartAlbumSummary(
                SmartAlbumType.CAMERA_VIDEOS,
                all.count { it.mediaType == MediaType.VIDEO.name },
            ),
            SmartAlbumSummary(
                SmartAlbumType.FAVOURITES,
                all.count { it.isFavorite },
            ),
            SmartAlbumSummary(
                SmartAlbumType.RAW_PRO,
                all.count { it.mediaType == MediaType.RAW.name },
            ),
            SmartAlbumSummary(
                SmartAlbumType.ANIMATED_GIFS,
                all.count { it.mediaType == MediaType.GIF.name },
            ),
            SmartAlbumSummary(
                SmartAlbumType.DOWNLOADS,
                all.count { (it.relativePath ?: "").contains("Download", ignoreCase = true) || (it.bucketName ?: "").contains("Download", ignoreCase = true) },
            ),
        )
    }

    suspend fun getSmartAlbumItems(type: SmartAlbumType, includeHidden: Boolean = false): List<MediaItem> = withContext(Dispatchers.IO) {
        val hiddenBuckets = if (includeHidden) emptySet() else hiddenBucketDao.getAllIds().toHashSet()
        val all = localMediaDao.getAllActiveSnapshot().filter { entity ->
            includeHidden || (!entity.isHidden && !hiddenBuckets.contains(entity.bucketId ?: "unknown"))
        }
        val thirtyDaysAgo = System.currentTimeMillis() - 30L * 86_400_000L
        val filtered = when (type) {
            SmartAlbumType.RECENT_30_DAYS -> all.filter { it.dateTakenMs >= thirtyDaysAgo }
            SmartAlbumType.SCREENSHOTS -> all.filter {
                (it.relativePath ?: "").contains("Screenshots", ignoreCase = true) ||
                    (it.bucketName ?: "").contains("Screenshots", ignoreCase = true)
            }
            SmartAlbumType.CAMERA_VIDEOS -> all.filter { it.mediaType == MediaType.VIDEO.name }
            SmartAlbumType.FAVOURITES -> all.filter { it.isFavorite }
            SmartAlbumType.RAW_PRO -> all.filter { it.mediaType == MediaType.RAW.name }
            SmartAlbumType.ANIMATED_GIFS -> all.filter { it.mediaType == MediaType.GIF.name }
            SmartAlbumType.DOWNLOADS -> all.filter {
                (it.relativePath ?: "").contains("Download", ignoreCase = true) ||
                    (it.bucketName ?: "").contains("Download", ignoreCase = true)
            }
        }
        filtered.map { it.toDomain() }
    }

    suspend fun getLocationTaggedItems(limit: Int = 250): List<Pair<MediaItem, Pair<Double, Double>>> =
        withContext(Dispatchers.IO) {
            val candidates = localMediaDao.getAllActiveSnapshot()
                .asSequence()
                .filter { it.mediaType != MediaType.VIDEO.name }
                .take(limit)
                .map { it.toDomain() }
                .toList()
            val located = ArrayList<Pair<MediaItem, Pair<Double, Double>>>()
            for (item in candidates) {
                val meta = exifReader.read(item)
                val lat = meta.latitude
                val lon = meta.longitude
                if (lat != null && lon != null && (lat != 0.0 || lon != 0.0)) {
                    located.add(item to (lat to lon))
                }
            }
            located
        }

    suspend fun syncLocalCatalog() = syncMutex.withLock {
        val mediaStoreItems = scanner.scanAllMediaStore()
        val supportsRColumns = Build.VERSION.SDK_INT >= Build.VERSION_CODES.R
        localMediaDao.replaceMediaStoreCatalogPreservingState(
            scannedItems = mediaStoreItems,
            platformSupportsTrashColumn = supportsRColumns,
            platformSupportsFavoriteColumn = supportsRColumns,
        )
        rescanRegisteredSafFoldersInternal()
    }

    suspend fun purgeExpiredLocalTrash(retentionDays: Int): MediaMutationResult {
        val cutoffEpochMs = System.currentTimeMillis() - (retentionDays.coerceAtLeast(1) * 86_400_000L)
        val expired = localMediaDao.observeTrashed().first().filter { entity ->
            val trashedAt = entity.trashedEpochMs ?: entity.dateModifiedMs
            trashedAt in 1 until cutoffEpochMs
        }
        return if (expired.isEmpty()) {
            MediaMutationResult.Success(0)
        } else {
            localMediaActions.deletePermanently(expired)
        }
    }

    suspend fun addSafFolder(treeUri: Uri): Boolean = syncMutex.withLock {
        val docId = runCatching { DocumentsContract.getTreeDocumentId(treeUri) }.getOrNull() ?: return@withLock false
        val name = docId.substringAfterLast(':').substringAfterLast('/').ifBlank { "External Folder" }
        safFolderDao.upsert(
            SafFolderEntity(
                treeUri = treeUri.toString(),
                displayName = name,
                addedEpochMs = System.currentTimeMillis(),
            ),
        )
        rescanSafFolder(treeUri.toString())
        true
    }

    suspend fun removeSafFolder(treeUri: String) = syncMutex.withLock {
        val bucketId = "saf:${treeUri.hashCode()}"
        localMediaDao.deleteSafItemsForBucket(bucketId)
        safFolderDao.deleteByUri(treeUri)
    }

    private suspend fun rescanRegisteredSafFoldersInternal() {
        val persistedUris = context.contentResolver.persistedUriPermissions
            .filter { it.isReadPermission }
            .map { it.uri.toString() }
            .toSet()

        for (treeUri in persistedUris) {
            rescanSafFolder(treeUri)
        }
    }

    private suspend fun rescanSafFolder(treeUri: String) {
        val bucketId = "saf:${treeUri.hashCode()}"
        val existingFavs = localMediaDao.getLocalFavoriteIds().toHashSet()
        val existingTrashed = localMediaDao.getLocalTrashedIds().toHashSet()
        val scanned = scanner.scanSafTree(treeUri).map { item ->
            item.copy(
                isFavorite = existingFavs.contains(item.mediaStoreId),
                isTrashed = existingTrashed.contains(item.mediaStoreId),
                trashedEpochMs = if (existingTrashed.contains(item.mediaStoreId)) System.currentTimeMillis() else null,
            )
        }
        localMediaDao.deleteSafItemsForBucket(bucketId)
        if (scanned.isNotEmpty()) {
            localMediaDao.upsertAll(scanned)
        }
    }

    suspend fun createLogicalAlbum(name: String): String {
        val id = UUID.randomUUID().toString()
        logicalAlbumDao.upsertAlbum(
            LogicalAlbumEntity(
                id = id,
                name = name.trim(),
                createdEpochMs = System.currentTimeMillis(),
                isPinned = false,
            ),
        )
        return id
    }

    suspend fun togglePinLogicalAlbum(albumId: String, pinned: Boolean) {
        logicalAlbumDao.setPinned(albumId, pinned)
    }

    suspend fun setLogicalAlbumHidden(albumId: String, hidden: Boolean) {
        logicalAlbumDao.setHidden(albumId, hidden)
    }

    suspend fun setBucketHidden(bucketId: String, bucketName: String, hidden: Boolean) {
        if (hidden) {
            hiddenBucketDao.upsert(
                HiddenBucketEntity(
                    bucketId = bucketId,
                    bucketName = bucketName,
                    hiddenEpochMs = System.currentTimeMillis(),
                ),
            )
        } else {
            hiddenBucketDao.deleteById(bucketId)
        }
    }

    suspend fun setMediaHidden(mediaIds: List<Long>, hidden: Boolean) {
        if (mediaIds.isEmpty()) return
        mediaIds.chunked(500).forEach { chunk ->
            localMediaDao.updateHiddenByIds(chunk, hidden)
        }
    }

    suspend fun getLocalStorageSummary(coilCacheDir: File? = null): LocalStorageSummary =
        withContext(Dispatchers.IO) {
            val stats = localMediaDao.getLocalStorageStats()
            val statFs = runCatching {
                StatFs(Environment.getExternalStorageDirectory().absolutePath)
            }.getOrNull()
            val deviceTotal = statFs?.totalBytes ?: 0L
            val deviceFree = statFs?.availableBytes ?: 0L
            val cacheBytes = coilCacheDir?.takeIf { it.exists() }?.let(::dirSizeBytes) ?: 0L
            LocalStorageSummary(
                deviceTotalBytes = deviceTotal,
                deviceFreeBytes = deviceFree,
                photosBytes = stats.photosBytes,
                photosCount = stats.photosCount,
                videosBytes = stats.videosBytes,
                videosCount = stats.videosCount,
                trashBytes = stats.trashBytes,
                trashCount = stats.trashCount,
                thumbnailCacheBytes = cacheBytes,
            )
        }

    suspend fun findLocalDuplicates(maxCandidates: Int = 500): List<DuplicateMediaGroup> =
        withContext(Dispatchers.IO) {
            val candidatesBySize = localMediaDao.getAllActiveSnapshot()
                .asSequence()
                .filter { it.sizeBytes > 0L && !it.isHidden }
                .groupBy { it.sizeBytes }
                .filterValues { it.size >= 2 }
                .values
                .flatten()
                .take(maxCandidates)
                .map { it.toDomain() }
                .toList()

            val byHash = LinkedHashMap<String, MutableList<MediaItem>>()
            for (item in candidatesBySize) {
                val sha = computeAndCacheSha256(item) ?: continue
                byHash.getOrPut(sha) { mutableListOf() }.add(item)
            }
            byHash.entries
                .filter { it.value.size >= 2 }
                .map { (sha, group) ->
                    DuplicateMediaGroup(
                        sha256 = sha,
                        sizeBytes = group.first().sizeBytes,
                        items = group.sortedByDescending { it.dateTakenMs },
                    )
                }
                .sortedByDescending { it.sizeBytes * it.items.size }
        }

    private fun dirSizeBytes(dir: File): Long {
        var total = 0L
        dir.walkTopDown().forEach { f ->
            if (f.isFile) total += f.length()
        }
        return total
    }

    suspend fun deleteLogicalAlbum(albumId: String) {
        logicalAlbumDao.clearAlbumItems(albumId)
        logicalAlbumDao.deleteAlbum(albumId)
    }

    suspend fun addItemsToLogicalAlbum(albumId: String, mediaIds: List<Long>) {
        val now = System.currentTimeMillis()
        val entries = mediaIds.map { id ->
            LogicalAlbumItemEntity(
                albumId = albumId,
                mediaStoreId = id,
                addedEpochMs = now,
            )
        }
        logicalAlbumDao.addItems(entries)
    }

    suspend fun removeItemFromLogicalAlbum(albumId: String, mediaId: Long) {
        logicalAlbumDao.removeItem(albumId, mediaId)
    }

    suspend fun readExifMetadata(item: MediaItem): MediaExifMetadata = exifReader.read(item)

    suspend fun toggleFavorite(mediaIds: List<Long>, favorite: Boolean): MediaMutationResult {
        val entities = localMediaDao.getByIds(mediaIds)
        return localMediaActions.setFavorite(entities, favorite)
    }

    suspend fun moveToTrash(mediaIds: List<Long>): MediaMutationResult {
        val entities = localMediaDao.getByIds(mediaIds)
        return localMediaActions.moveToTrash(entities)
    }

    suspend fun restoreFromTrash(mediaIds: List<Long>): MediaMutationResult {
        val entities = localMediaDao.getByIds(mediaIds)
        return localMediaActions.restoreFromTrash(entities)
    }

    suspend fun deletePermanently(mediaIds: List<Long>): MediaMutationResult {
        val entities = localMediaDao.getByIds(mediaIds)
        return localMediaActions.deletePermanently(entities)
    }

    suspend fun renameMedia(mediaId: Long, newName: String): MediaMutationResult {
        val entity = localMediaDao.getById(mediaId)
            ?: return MediaMutationResult.Error("Media item not found")
        return localMediaActions.renameMedia(entity, newName)
    }

    suspend fun copyOrMoveToFolder(
        mediaIds: List<Long>,
        targetRelativePath: String,
        move: Boolean,
    ): MediaMutationResult {
        val entities = localMediaDao.getByIds(mediaIds)
        return localMediaActions.copyOrMoveToFolder(entities, targetRelativePath, move)
    }

    suspend fun confirmPendingOperation(
        operation: PendingMediaOperation,
        targetIds: List<Long>,
        pendingNewName: String?,
    ) {
        localMediaActions.applyConfirmedOperation(operation, targetIds, pendingNewName)
        syncLocalCatalog()
    }
}
