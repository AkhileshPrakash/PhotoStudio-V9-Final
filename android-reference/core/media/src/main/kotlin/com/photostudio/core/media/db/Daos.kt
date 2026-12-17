package com.photostudio.core.media.db

import androidx.paging.PagingSource
import androidx.room.Dao
import androidx.room.Insert
import androidx.room.OnConflictStrategy
import androidx.room.Query
import androidx.room.RawQuery
import androidx.room.Transaction
import androidx.sqlite.db.SupportSQLiteQuery
import kotlinx.coroutines.flow.Flow

data class FolderSummaryRow(
    val bucketId: String,
    val bucketName: String,
    val relativePath: String?,
    val itemCount: Int,
    val coverUri: String?,
    val totalBytes: Long,
)

data class LogicalAlbumRow(
    val id: String,
    val name: String,
    val createdEpochMs: Long,
    val isPinned: Boolean,
    val isHidden: Boolean,
    val itemCount: Int,
    val coverUri: String?,
)

data class LocalStorageStatsRow(
    val photosBytes: Long,
    val photosCount: Int,
    val videosBytes: Long,
    val videosCount: Int,
    val trashBytes: Long,
    val trashCount: Int,
)

@Dao
interface LocalMediaDao {
    @Query(
        """
        SELECT COUNT(*) FROM local_media
        WHERE isTrashed = 0 AND isHidden = 0
          AND COALESCE(bucketId, 'unknown') NOT IN (SELECT bucketId FROM hidden_buckets)
        """,
    )
    fun observeActiveCount(): Flow<Int>

    @Query("SELECT COUNT(*) FROM local_media WHERE isTrashed = 1")
    fun observeTrashCount(): Flow<Int>

    @Query(
        """
        SELECT
            COALESCE(SUM(CASE WHEN isTrashed = 0 AND mediaType != 'VIDEO' THEN sizeBytes ELSE 0 END), 0) AS photosBytes,
            COALESCE(SUM(CASE WHEN isTrashed = 0 AND mediaType != 'VIDEO' THEN 1 ELSE 0 END), 0) AS photosCount,
            COALESCE(SUM(CASE WHEN isTrashed = 0 AND mediaType = 'VIDEO' THEN sizeBytes ELSE 0 END), 0) AS videosBytes,
            COALESCE(SUM(CASE WHEN isTrashed = 0 AND mediaType = 'VIDEO' THEN 1 ELSE 0 END), 0) AS videosCount,
            COALESCE(SUM(CASE WHEN isTrashed = 1 THEN sizeBytes ELSE 0 END), 0) AS trashBytes,
            COALESCE(SUM(CASE WHEN isTrashed = 1 THEN 1 ELSE 0 END), 0) AS trashCount
        FROM local_media
        """,
    )
    suspend fun getLocalStorageStats(): LocalStorageStatsRow

    @RawQuery(observedEntities = [LocalMediaEntity::class])
    fun queryMediaPaged(query: SupportSQLiteQuery): PagingSource<Int, LocalMediaEntity>

    @RawQuery(observedEntities = [LocalMediaEntity::class])
    fun queryMediaList(query: SupportSQLiteQuery): Flow<List<LocalMediaEntity>>

    @Query("SELECT * FROM local_media WHERE isTrashed = 0 ORDER BY dateTakenMs DESC, mediaStoreId DESC")
    suspend fun getAllActiveSnapshot(): List<LocalMediaEntity>

    @Query("SELECT * FROM local_media WHERE isTrashed = 0 AND bucketId = :bucketId ORDER BY dateTakenMs DESC")
    suspend fun getActiveByBucket(bucketId: String): List<LocalMediaEntity>

    @Query(
        """
        SELECT m.* FROM local_media m
        INNER JOIN logical_album_items ai ON m.mediaStoreId = ai.mediaStoreId
        WHERE ai.albumId = :albumId AND m.isTrashed = 0
        ORDER BY m.dateTakenMs DESC, m.mediaStoreId DESC
        """,
    )
    fun observeItemsInLogicalAlbum(albumId: String): PagingSource<Int, LocalMediaEntity>

    @Query("SELECT * FROM local_media WHERE isTrashed = 1 ORDER BY COALESCE(trashedEpochMs, dateModifiedMs) DESC")
    fun observeTrashed(): Flow<List<LocalMediaEntity>>

    @Query(
        """
        SELECT
            COALESCE(bucketId, 'unknown') AS bucketId,
            COALESCE(bucketName, 'Storage') AS bucketName,
            MAX(relativePath) AS relativePath,
            COUNT(*) AS itemCount,
            (
                SELECT m2.contentUri FROM local_media m2
                WHERE COALESCE(m2.bucketId, 'unknown') = COALESCE(local_media.bucketId, 'unknown')
                  AND m2.isTrashed = 0
                ORDER BY m2.dateTakenMs DESC, m2.mediaStoreId DESC
                LIMIT 1
            ) AS coverUri,
            COALESCE(SUM(sizeBytes), 0) AS totalBytes
        FROM local_media
        WHERE isTrashed = 0
        GROUP BY COALESCE(bucketId, 'unknown'), COALESCE(bucketName, 'Storage')
        ORDER BY itemCount DESC, bucketName ASC
        """,
    )
    fun observeBuckets(): Flow<List<FolderSummaryRow>>

    @Query("SELECT * FROM local_media WHERE mediaStoreId = :mediaStoreId LIMIT 1")
    suspend fun getById(mediaStoreId: Long): LocalMediaEntity?

    @Query("SELECT * FROM local_media WHERE mediaStoreId IN (:ids)")
    suspend fun getByIds(ids: List<Long>): List<LocalMediaEntity>

    @Query("SELECT mediaStoreId FROM local_media WHERE isSafDocument = :isSaf")
    suspend fun getIdsBySafFlag(isSaf: Boolean): List<Long>

    @Query("SELECT mediaStoreId FROM local_media WHERE isFavorite = 1")
    suspend fun getLocalFavoriteIds(): List<Long>

    @Query("SELECT mediaStoreId FROM local_media WHERE isTrashed = 1")
    suspend fun getLocalTrashedIds(): List<Long>

    @Query("SELECT mediaStoreId FROM local_media WHERE isHidden = 1")
    suspend fun getLocalHiddenIds(): List<Long>

    @Query("UPDATE local_media SET isHidden = :isHidden WHERE mediaStoreId IN (:ids)")
    suspend fun updateHiddenByIds(ids: List<Long>, isHidden: Boolean)

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun upsertAll(items: List<LocalMediaEntity>)

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun upsert(item: LocalMediaEntity)

    @Query("UPDATE local_media SET sha256 = :sha256 WHERE mediaStoreId = :mediaStoreId")
    suspend fun updateSha256(mediaStoreId: Long, sha256: String)

    @Query("UPDATE local_media SET isFavorite = :isFavorite WHERE mediaStoreId = :mediaStoreId")
    suspend fun updateFavorite(mediaStoreId: Long, isFavorite: Boolean)

    @Query("UPDATE local_media SET isTrashed = :isTrashed, trashedEpochMs = :trashedEpochMs WHERE mediaStoreId = :mediaStoreId")
    suspend fun updateTrashed(mediaStoreId: Long, isTrashed: Boolean, trashedEpochMs: Long?)

    @Query(
        """
        UPDATE local_media
        SET displayName = :displayName, contentUri = :contentUri, dateModifiedMs = :dateModifiedMs
        WHERE mediaStoreId = :mediaStoreId
        """,
    )
    suspend fun updateDisplayNameAndUri(
        mediaStoreId: Long,
        displayName: String,
        contentUri: String,
        dateModifiedMs: Long,
    )

    @Query("DELETE FROM local_media WHERE mediaStoreId IN (:ids)")
    suspend fun deleteByIds(ids: List<Long>)

    @Query("DELETE FROM local_media WHERE isSafDocument = 1 AND bucketId = :bucketId")
    suspend fun deleteSafItemsForBucket(bucketId: String)

    @Query("DELETE FROM local_media")
    suspend fun clearAll()

    @Transaction
    suspend fun replaceMediaStoreCatalogPreservingState(
        scannedItems: List<LocalMediaEntity>,
        platformSupportsTrashColumn: Boolean,
        platformSupportsFavoriteColumn: Boolean,
    ) {
        val existingFavorites = if (!platformSupportsFavoriteColumn) getLocalFavoriteIds().toHashSet() else emptySet()
        val existingTrashed = if (!platformSupportsTrashColumn) getLocalTrashedIds().toHashSet() else emptySet()
        val existingHidden = getLocalHiddenIds().toHashSet()

        val mergedItems = scannedItems.map { item ->
            item.copy(
                isFavorite = if (platformSupportsFavoriteColumn) item.isFavorite else existingFavorites.contains(item.mediaStoreId),
                isTrashed = if (platformSupportsTrashColumn) item.isTrashed else existingTrashed.contains(item.mediaStoreId),
                isHidden = existingHidden.contains(item.mediaStoreId),
                trashedEpochMs = if (item.isTrashed || existingTrashed.contains(item.mediaStoreId)) {
                    item.trashedEpochMs ?: System.currentTimeMillis()
                } else {
                    null
                },
            )
        }

        val scannedIds = mergedItems.map { it.mediaStoreId }.toHashSet()
        val existingIds = getIdsBySafFlag(isSaf = false)
        val staleIds = existingIds.filterNot { scannedIds.contains(it) }

        staleIds.chunked(500).forEach { chunk ->
            deleteByIds(chunk)
        }
        mergedItems.chunked(500).forEach { chunk ->
            upsertAll(chunk)
        }
    }
}

@Dao
interface LogicalAlbumDao {
    @Query(
        """
        SELECT
            a.id,
            a.name,
            a.createdEpochMs,
            a.isPinned,
            a.isHidden,
            COUNT(m.mediaStoreId) AS itemCount,
            (
                SELECT m2.contentUri FROM local_media m2
                INNER JOIN logical_album_items ai2 ON m2.mediaStoreId = ai2.mediaStoreId
                WHERE ai2.albumId = a.id AND m2.isTrashed = 0
                ORDER BY m2.dateTakenMs DESC, m2.mediaStoreId DESC
                LIMIT 1
            ) AS coverUri
        FROM logical_albums a
        LEFT JOIN logical_album_items ai ON a.id = ai.albumId
        LEFT JOIN local_media m ON ai.mediaStoreId = m.mediaStoreId AND m.isTrashed = 0
        GROUP BY a.id
        ORDER BY a.isPinned DESC, a.createdEpochMs DESC
        """,
    )
    fun observeAlbums(): Flow<List<LogicalAlbumRow>>

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun upsertAlbum(album: LogicalAlbumEntity)

    @Query("UPDATE logical_albums SET isPinned = :isPinned WHERE id = :albumId")
    suspend fun setPinned(albumId: String, isPinned: Boolean)

    @Query("UPDATE logical_albums SET isHidden = :isHidden WHERE id = :albumId")
    suspend fun setHidden(albumId: String, isHidden: Boolean)

    @Query("DELETE FROM logical_album_items WHERE albumId = :albumId")
    suspend fun clearAlbumItems(albumId: String)

    @Query("DELETE FROM logical_albums WHERE id = :albumId")
    suspend fun deleteAlbum(albumId: String)

    @Insert(onConflict = OnConflictStrategy.IGNORE)
    suspend fun addItems(items: List<LogicalAlbumItemEntity>)

    @Query("DELETE FROM logical_album_items WHERE albumId = :albumId AND mediaStoreId = :mediaStoreId")
    suspend fun removeItem(albumId: String, mediaStoreId: Long)
}

@Dao
interface HiddenBucketDao {
    @Query("SELECT * FROM hidden_buckets ORDER BY hiddenEpochMs DESC")
    fun observeAll(): Flow<List<HiddenBucketEntity>>

    @Query("SELECT bucketId FROM hidden_buckets")
    suspend fun getAllIds(): List<String>

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun upsert(bucket: HiddenBucketEntity)

    @Query("DELETE FROM hidden_buckets WHERE bucketId = :bucketId")
    suspend fun deleteById(bucketId: String)
}

@Dao
interface SafFolderDao {
    @Query("SELECT * FROM saf_folders ORDER BY addedEpochMs DESC")
    fun observeAll(): Flow<List<SafFolderEntity>>

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun upsert(folder: SafFolderEntity)

    @Query("DELETE FROM saf_folders WHERE treeUri = :treeUri")
    suspend fun deleteByUri(treeUri: String)
}

@Dao
interface SyncQueueDao {
    @Query("SELECT COUNT(*) FROM sync_queue WHERE status != 'COMPLETED'")
    fun observePendingCount(): Flow<Int>

    @Query("SELECT * FROM sync_queue ORDER BY priority DESC, updatedEpochMs ASC")
    fun observeAll(): Flow<List<SyncQueueEntity>>

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun upsert(item: SyncQueueEntity)

    @Query("UPDATE sync_queue SET status = :status, transferredBytes = :transferredBytes, updatedEpochMs = :updatedEpochMs WHERE id = :id")
    suspend fun updateProgress(id: Long, status: String, transferredBytes: Long, updatedEpochMs: Long)

    @Query("DELETE FROM sync_queue WHERE status = 'COMPLETED'")
    suspend fun clearCompleted()
}

@Dao
interface PairedPcDao {
    @Query("SELECT * FROM paired_pcs ORDER BY lastConnectedEpochMs DESC")
    fun observeAll(): Flow<List<PairedPcEntity>>

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun upsert(pc: PairedPcEntity)
}

@Dao
interface SyncRuleDao {
    @Query("SELECT * FROM sync_rules ORDER BY folderPath ASC")
    fun observeAll(): Flow<List<SyncRuleEntity>>

    @Query("SELECT * FROM sync_rules ORDER BY folderPath ASC")
    suspend fun getAll(): List<SyncRuleEntity>

    @Query("SELECT * FROM sync_rules WHERE enabled = 1")
    suspend fun getEnabled(): List<SyncRuleEntity>

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun upsertAll(rules: List<SyncRuleEntity>)

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun upsert(rule: SyncRuleEntity)

    @Query("DELETE FROM sync_rules WHERE id = :id")
    suspend fun deleteById(id: String)
}

@Dao
interface SyncTombstoneDao {
    @Query("SELECT * FROM sync_tombstones ORDER BY createdEpochMs DESC")
    fun observeAll(): Flow<List<SyncTombstoneEntity>>

    @Query("SELECT itemKey FROM sync_tombstones")
    suspend fun getAllKeys(): List<String>

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun upsert(tombstone: SyncTombstoneEntity)

    @Query("DELETE FROM sync_tombstones WHERE itemKey = :key")
    suspend fun deleteByKey(key: String)
}

@Dao
interface TransferRecordDao {
    @Query("SELECT * FROM transfer_records ORDER BY updatedEpochMs DESC LIMIT 200")
    fun observeRecent(): Flow<List<TransferRecordEntity>>

    @Query("SELECT * FROM transfer_records WHERE state IN ('PENDING', 'RUNNING', 'PAUSED') ORDER BY updatedEpochMs ASC")
    suspend fun getActiveOrResumable(): List<TransferRecordEntity>

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun upsert(record: TransferRecordEntity)

    @Query("UPDATE transfer_records SET state = :state, transferredBytes = :transferredBytes, errorMessage = :errorMessage, updatedEpochMs = :updatedEpochMs WHERE transferId = :transferId")
    suspend fun updateState(
        transferId: String,
        state: String,
        transferredBytes: Long,
        errorMessage: String?,
        updatedEpochMs: Long,
    )
}

@Dao
interface SyncCursorDao {
    @Query("SELECT * FROM sync_cursors WHERE serverId = :serverId LIMIT 1")
    suspend fun get(serverId: String): SyncCursorEntity?

    @Query("SELECT * FROM sync_cursors WHERE serverId = :serverId LIMIT 1")
    fun observe(serverId: String): Flow<SyncCursorEntity?>

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun upsert(cursor: SyncCursorEntity)
}

@Dao
interface PeopleCacheDao {
    @Query("SELECT * FROM people_cache ORDER BY photoCount DESC, name ASC")
    fun observeAll(): Flow<List<PeopleCacheEntity>>

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun upsertAll(people: List<PeopleCacheEntity>)

    @Query("UPDATE people_cache SET autoDownload = :autoDownload, isSubscribed = :autoDownload WHERE personId = :personId")
    suspend fun updateSubscription(personId: Long, autoDownload: Boolean)

    @Query("DELETE FROM people_cache")
    suspend fun clearAll()
}
