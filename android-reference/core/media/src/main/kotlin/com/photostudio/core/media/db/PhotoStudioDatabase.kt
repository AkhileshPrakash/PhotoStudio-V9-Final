package com.photostudio.core.media.db

import androidx.room.Database
import androidx.room.RoomDatabase
import androidx.room.migration.Migration
import androidx.sqlite.db.SupportSQLiteDatabase

@Database(
    entities = [
        LocalMediaEntity::class,
        LogicalAlbumEntity::class,
        LogicalAlbumItemEntity::class,
        HiddenBucketEntity::class,
        SafFolderEntity::class,
        SyncQueueEntity::class,
        PairedPcEntity::class,
        SyncRuleEntity::class,
        SyncTombstoneEntity::class,
        TransferRecordEntity::class,
        SyncCursorEntity::class,
        PeopleCacheEntity::class,
    ],
    version = 4,
    exportSchema = true,
)
abstract class PhotoStudioDatabase : RoomDatabase() {
    abstract fun localMediaDao(): LocalMediaDao
    abstract fun logicalAlbumDao(): LogicalAlbumDao
    abstract fun hiddenBucketDao(): HiddenBucketDao
    abstract fun safFolderDao(): SafFolderDao
    abstract fun syncQueueDao(): SyncQueueDao
    abstract fun pairedPcDao(): PairedPcDao
    abstract fun syncRuleDao(): SyncRuleDao
    abstract fun syncTombstoneDao(): SyncTombstoneDao
    abstract fun transferRecordDao(): TransferRecordDao
    abstract fun syncCursorDao(): SyncCursorDao
    abstract fun peopleCacheDao(): PeopleCacheDao

    companion object {
        val MIGRATION_1_2 = object : Migration(1, 2) {
            override fun migrate(db: SupportSQLiteDatabase) {
                db.execSQL(
                    "ALTER TABLE local_media ADD COLUMN isSafDocument INTEGER NOT NULL DEFAULT 0",
                )
                db.execSQL(
                    "ALTER TABLE local_media ADD COLUMN trashedEpochMs INTEGER",
                )
                db.execSQL(
                    """
                    CREATE TABLE IF NOT EXISTS `logical_albums` (
                        `id` TEXT NOT NULL,
                        `name` TEXT NOT NULL,
                        `createdEpochMs` INTEGER NOT NULL,
                        `isPinned` INTEGER NOT NULL,
                        PRIMARY KEY(`id`)
                    )
                    """.trimIndent(),
                )
                db.execSQL(
                    """
                    CREATE TABLE IF NOT EXISTS `logical_album_items` (
                        `albumId` TEXT NOT NULL,
                        `mediaStoreId` INTEGER NOT NULL,
                        `addedEpochMs` INTEGER NOT NULL,
                        PRIMARY KEY(`albumId`, `mediaStoreId`)
                    )
                    """.trimIndent(),
                )
                db.execSQL(
                    "CREATE INDEX IF NOT EXISTS `index_logical_album_items_albumId` ON `logical_album_items` (`albumId`)",
                )
                db.execSQL(
                    "CREATE INDEX IF NOT EXISTS `index_logical_album_items_mediaStoreId` ON `logical_album_items` (`mediaStoreId`)",
                )
                db.execSQL(
                    """
                    CREATE TABLE IF NOT EXISTS `saf_folders` (
                        `treeUri` TEXT NOT NULL,
                        `displayName` TEXT NOT NULL,
                        `addedEpochMs` INTEGER NOT NULL,
                        PRIMARY KEY(`treeUri`)
                    )
                    """.trimIndent(),
                )
            }
        }

        val MIGRATION_2_3 = object : Migration(2, 3) {
            override fun migrate(db: SupportSQLiteDatabase) {
                db.execSQL(
                    """
                    CREATE TABLE IF NOT EXISTS `sync_rules` (
                        `id` TEXT NOT NULL,
                        `folderPath` TEXT NOT NULL,
                        `bucketId` TEXT,
                        `direction` TEXT NOT NULL,
                        `wifiOnly` INTEGER NOT NULL,
                        `enabled` INTEGER NOT NULL,
                        `updatedEpochMs` INTEGER NOT NULL,
                        PRIMARY KEY(`id`)
                    )
                    """.trimIndent(),
                )
                db.execSQL(
                    """
                    CREATE TABLE IF NOT EXISTS `sync_tombstones` (
                        `itemKey` TEXT NOT NULL,
                        `sha256` TEXT,
                        `reason` TEXT NOT NULL,
                        `createdEpochMs` INTEGER NOT NULL,
                        PRIMARY KEY(`itemKey`)
                    )
                    """.trimIndent(),
                )
                db.execSQL(
                    """
                    CREATE TABLE IF NOT EXISTS `transfer_records` (
                        `transferId` TEXT NOT NULL,
                        `direction` TEXT NOT NULL,
                        `displayName` TEXT NOT NULL,
                        `localUri` TEXT,
                        `remoteMediaId` INTEGER,
                        `uploadSessionId` TEXT,
                        `sha256` TEXT,
                        `totalBytes` INTEGER NOT NULL,
                        `transferredBytes` INTEGER NOT NULL,
                        `state` TEXT NOT NULL,
                        `errorMessage` TEXT,
                        `updatedEpochMs` INTEGER NOT NULL,
                        PRIMARY KEY(`transferId`)
                    )
                    """.trimIndent(),
                )
                db.execSQL(
                    "CREATE INDEX IF NOT EXISTS `index_transfer_records_state_updatedEpochMs` ON `transfer_records` (`state`, `updatedEpochMs`)",
                )
                db.execSQL(
                    """
                    CREATE TABLE IF NOT EXISTS `sync_cursors` (
                        `serverId` TEXT NOT NULL,
                        `syncCursor` INTEGER NOT NULL,
                        `lastEventId` INTEGER NOT NULL,
                        `lastSyncEpochMs` INTEGER NOT NULL,
                        PRIMARY KEY(`serverId`)
                    )
                    """.trimIndent(),
                )
                db.execSQL(
                    """
                    CREATE TABLE IF NOT EXISTS `people_cache` (
                        `personId` INTEGER NOT NULL,
                        `name` TEXT NOT NULL,
                        `coverMediaId` INTEGER,
                        `photoCount` INTEGER NOT NULL,
                        `verifiedCount` INTEGER NOT NULL,
                        `groupName` TEXT,
                        `isSubscribed` INTEGER NOT NULL,
                        `autoDownload` INTEGER NOT NULL,
                        `updatedEpochMs` INTEGER NOT NULL,
                        PRIMARY KEY(`personId`)
                    )
                    """.trimIndent(),
                )
            }
        }

        val MIGRATION_3_4 = object : Migration(3, 4) {
            override fun migrate(db: SupportSQLiteDatabase) {
                db.execSQL(
                    "ALTER TABLE local_media ADD COLUMN isHidden INTEGER NOT NULL DEFAULT 0",
                )
                db.execSQL(
                    "ALTER TABLE logical_albums ADD COLUMN isHidden INTEGER NOT NULL DEFAULT 0",
                )
                db.execSQL(
                    """
                    CREATE TABLE IF NOT EXISTS `hidden_buckets` (
                        `bucketId` TEXT NOT NULL,
                        `bucketName` TEXT NOT NULL,
                        `hiddenEpochMs` INTEGER NOT NULL,
                        PRIMARY KEY(`bucketId`)
                    )
                    """.trimIndent(),
                )
            }
        }
    }
}
