package com.photostudio.core.media.db

import androidx.room.Entity
import androidx.room.Index
import androidx.room.PrimaryKey

@Entity(
    tableName = "local_media",
    indices = [
        Index(value = ["dateTakenMs"]),
        Index(value = ["bucketId"]),
        Index(value = ["isTrashed", "dateTakenMs"]),
        Index(value = ["isFavorite", "dateTakenMs"]),
    ],
)
data class LocalMediaEntity(
    @PrimaryKey val mediaStoreId: Long,
    val contentUri: String,
    val displayName: String,
    val mimeType: String,
    val mediaType: String,
    val sourceType: String,
    val dateTakenMs: Long,
    val dateModifiedMs: Long,
    val sizeBytes: Long,
    val width: Int,
    val height: Int,
    val durationMs: Long,
    val bucketId: String?,
    val bucketName: String?,
    val relativePath: String?,
    val isFavorite: Boolean,
    val isTrashed: Boolean,
    val sha256: String?,
    val remoteId: String?,
    val isSafDocument: Boolean = false,
    val trashedEpochMs: Long? = null,
    val isHidden: Boolean = false,
)

@Entity(tableName = "logical_albums")
data class LogicalAlbumEntity(
    @PrimaryKey val id: String,
    val name: String,
    val createdEpochMs: Long,
    val isPinned: Boolean = false,
    val isHidden: Boolean = false,
)

@Entity(tableName = "hidden_buckets")
data class HiddenBucketEntity(
    @PrimaryKey val bucketId: String,
    val bucketName: String,
    val hiddenEpochMs: Long,
)

@Entity(
    tableName = "logical_album_items",
    primaryKeys = ["albumId", "mediaStoreId"],
    indices = [
        Index(value = ["albumId"]),
        Index(value = ["mediaStoreId"]),
    ],
)
data class LogicalAlbumItemEntity(
    val albumId: String,
    val mediaStoreId: Long,
    val addedEpochMs: Long,
)

@Entity(tableName = "saf_folders")
data class SafFolderEntity(
    @PrimaryKey val treeUri: String,
    val displayName: String,
    val addedEpochMs: Long,
)

@Entity(
    tableName = "sync_queue",
    indices = [
        Index(value = ["status", "priority"]),
    ],
)
data class SyncQueueEntity(
    @PrimaryKey(autoGenerate = true) val id: Long = 0L,
    val localUri: String,
    val direction: String,
    val targetServerId: String,
    val sha256: String?,
    val totalBytes: Long,
    val transferredBytes: Long,
    val priority: Int,
    val status: String,
    val updatedEpochMs: Long,
)

@Entity(tableName = "paired_pcs")
data class PairedPcEntity(
    @PrimaryKey val serverId: String,
    val displayName: String,
    val lastKnownHost: String,
    val port: Int,
    val tlsFingerprintSha256: String,
    val protocolVersion: String,
    val lastConnectedEpochMs: Long,
)

@Entity(tableName = "sync_rules")
data class SyncRuleEntity(
    @PrimaryKey val id: String,
    val folderPath: String,
    val bucketId: String?,
    val direction: String,
    val wifiOnly: Boolean,
    val enabled: Boolean,
    val updatedEpochMs: Long,
)

@Entity(tableName = "sync_tombstones")
data class SyncTombstoneEntity(
    @PrimaryKey val itemKey: String,
    val sha256: String?,
    val reason: String,
    val createdEpochMs: Long,
)

@Entity(
    tableName = "transfer_records",
    indices = [Index(value = ["state", "updatedEpochMs"])],
)
data class TransferRecordEntity(
    @PrimaryKey val transferId: String,
    val direction: String,
    val displayName: String,
    val localUri: String?,
    val remoteMediaId: Long?,
    val uploadSessionId: String?,
    val sha256: String?,
    val totalBytes: Long,
    val transferredBytes: Long,
    val state: String,
    val errorMessage: String?,
    val updatedEpochMs: Long,
)

@Entity(tableName = "sync_cursors")
data class SyncCursorEntity(
    @PrimaryKey val serverId: String,
    val syncCursor: Long,
    val lastEventId: Long,
    val lastSyncEpochMs: Long,
)

@Entity(tableName = "people_cache")
data class PeopleCacheEntity(
    @PrimaryKey val personId: Long,
    val name: String,
    val coverMediaId: Long?,
    val photoCount: Int,
    val verifiedCount: Int,
    val groupName: String?,
    val isSubscribed: Boolean,
    val autoDownload: Boolean,
    val updatedEpochMs: Long,
)
