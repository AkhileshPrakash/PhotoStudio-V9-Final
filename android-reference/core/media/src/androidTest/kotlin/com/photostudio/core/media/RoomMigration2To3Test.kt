package com.photostudio.core.media

import androidx.room.testing.MigrationTestHelper
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import com.photostudio.core.media.db.PhotoStudioDatabase
import org.junit.Assert.assertEquals
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class RoomMigration2To3Test {

    @get:Rule
    val helper: MigrationTestHelper = MigrationTestHelper(
        InstrumentationRegistry.getInstrumentation(),
        PhotoStudioDatabase::class.java,
    )

    @Test
    fun migrate2To3_createsSyncAndPeopleTablesWithoutDataLoss() {
        val dbName = "migration-2-to-3-db"
        helper.createDatabase(dbName, 2).apply {
            execSQL(
                """
                INSERT INTO local_media (
                    mediaStoreId, contentUri, displayName, mimeType, mediaType, sourceType,
                    dateTakenMs, dateModifiedMs, sizeBytes, width, height, durationMs,
                    bucketId, bucketName, relativePath, isFavorite, isTrashed, sha256, remoteId,
                    isSafDocument, trashedEpochMs
                ) VALUES (
                    202, 'content://media/external/images/media/202', 'IMG_202.jpg', 'image/jpeg', 'IMAGE', 'LOCAL',
                    1700000000000, 1700000000000, 8192, 4000, 3000, 0,
                    '1', 'Camera', 'DCIM/Camera/', 1, 0, NULL, NULL, 0, NULL
                )
                """.trimIndent(),
            )
            close()
        }

        val migrated = helper.runMigrationsAndValidate(
            dbName,
            3,
            true,
            PhotoStudioDatabase.MIGRATION_2_3,
        )

        migrated.query("SELECT mediaStoreId, displayName FROM local_media WHERE mediaStoreId = 202").use { c ->
            assertEquals(true, c.moveToFirst())
            assertEquals("IMG_202.jpg", c.getString(1))
        }
        migrated.execSQL(
            "INSERT INTO sync_cursors (serverId, syncCursor, lastEventId, lastSyncEpochMs) VALUES ('srv1', 42, 99, 1700000000000)",
        )
        migrated.query("SELECT syncCursor, lastEventId FROM sync_cursors WHERE serverId = 'srv1'").use { c ->
            assertEquals(true, c.moveToFirst())
            assertEquals(42L, c.getLong(0))
            assertEquals(99L, c.getLong(1))
        }
        migrated.close()
    }
}
