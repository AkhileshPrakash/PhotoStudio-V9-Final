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
class RoomMigration1To2Test {

    @get:Rule
    val helper: MigrationTestHelper = MigrationTestHelper(
        InstrumentationRegistry.getInstrumentation(),
        PhotoStudioDatabase::class.java,
    )

    @Test
    fun migrate1To2_preservesExistingLocalMediaRows() {
        val dbName = "migration-test-db"
        helper.createDatabase(dbName, 1).apply {
            execSQL(
                """
                INSERT INTO local_media (
                    mediaStoreId, contentUri, displayName, mimeType, mediaType, sourceType,
                    dateTakenMs, dateModifiedMs, sizeBytes, width, height, durationMs,
                    bucketId, bucketName, relativePath, isFavorite, isTrashed, sha256, remoteId
                ) VALUES (
                    101, 'content://media/external/images/media/101', 'IMG_101.jpg', 'image/jpeg', 'IMAGE', 'LOCAL',
                    1700000000000, 1700000000000, 4096, 1920, 1080, 0,
                    '1', 'Camera', 'DCIM/Camera/', 1, 0, NULL, NULL
                )
                """.trimIndent(),
            )
            close()
        }

        val migratedDb = helper.runMigrationsAndValidate(
            dbName,
            2,
            true,
            PhotoStudioDatabase.MIGRATION_1_2,
        )

        migratedDb.query("SELECT mediaStoreId, displayName, isFavorite, isSafDocument FROM local_media WHERE mediaStoreId = 101").use { cursor ->
            assertEquals(true, cursor.moveToFirst())
            assertEquals(101L, cursor.getLong(0))
            assertEquals("IMG_101.jpg", cursor.getString(1))
            assertEquals(1, cursor.getInt(2))
            assertEquals(0, cursor.getInt(3))
        }
        migratedDb.close()
    }
}
