package com.photostudio.core.media.db

import android.content.Context
import androidx.room.Room
import dagger.Module
import dagger.Provides
import dagger.hilt.InstallIn
import dagger.hilt.android.qualifiers.ApplicationContext
import dagger.hilt.components.SingletonComponent
import javax.inject.Singleton

@Module
@InstallIn(SingletonComponent::class)
object MediaDatabaseModule {

    private const val DATABASE_NAME = "photostudio_catalog.db"

    @Provides
    @Singleton
    fun provideDatabase(
        @ApplicationContext context: Context,
    ): PhotoStudioDatabase {
        return Room.databaseBuilder(
            context,
            PhotoStudioDatabase::class.java,
            DATABASE_NAME,
        )
            .addMigrations(
                PhotoStudioDatabase.MIGRATION_1_2,
                PhotoStudioDatabase.MIGRATION_2_3,
                PhotoStudioDatabase.MIGRATION_3_4,
            )
            .build()
    }

    @Provides
    fun provideLocalMediaDao(db: PhotoStudioDatabase): LocalMediaDao = db.localMediaDao()

    @Provides
    fun provideLogicalAlbumDao(db: PhotoStudioDatabase): LogicalAlbumDao = db.logicalAlbumDao()

    @Provides
    fun provideHiddenBucketDao(db: PhotoStudioDatabase): HiddenBucketDao = db.hiddenBucketDao()

    @Provides
    fun provideSafFolderDao(db: PhotoStudioDatabase): SafFolderDao = db.safFolderDao()

    @Provides
    fun provideSyncQueueDao(db: PhotoStudioDatabase): SyncQueueDao = db.syncQueueDao()

    @Provides
    fun providePairedPcDao(db: PhotoStudioDatabase): PairedPcDao = db.pairedPcDao()

    @Provides
    fun provideSyncRuleDao(db: PhotoStudioDatabase): SyncRuleDao = db.syncRuleDao()

    @Provides
    fun provideSyncTombstoneDao(db: PhotoStudioDatabase): SyncTombstoneDao = db.syncTombstoneDao()

    @Provides
    fun provideTransferRecordDao(db: PhotoStudioDatabase): TransferRecordDao = db.transferRecordDao()

    @Provides
    fun provideSyncCursorDao(db: PhotoStudioDatabase): SyncCursorDao = db.syncCursorDao()

    @Provides
    fun providePeopleCacheDao(db: PhotoStudioDatabase): PeopleCacheDao = db.peopleCacheDao()
}
