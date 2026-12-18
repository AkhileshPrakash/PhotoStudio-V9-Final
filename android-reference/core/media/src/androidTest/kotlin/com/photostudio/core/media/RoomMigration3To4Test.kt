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
class RoomMigration3To4Test {

    @get:Rule
    val helper: MigrationTestHelper = MigrationTestHelper(
        InstrumentationRegistry.getInstrumentation(),
        PhotoStudioDatabase::class.java,
    )

    @Test
    fun migrate3To4_addsHiddenColumnsAndHiddenBucketsWithoutDataLoss() {
        val dbName = "migration-3-to-4-db"
        helper.createDatabase(dbName, 3).apply {
            execSQL(
                """
                INSERT INTO local_media (
                    mediaStoreId, contentUri, displayName, mimeType, mediaType, sourceType,
                    dateTakenMs, dateModifiedMs, sizeBytes, width, height, durationMs,
                    bucketId, bucketName, relativePath, isFavorite, isTrashed, sha256, remoteId,
                    isSafDocument, trashedEpochMs
                ) VALUES (
                    303, 'content://media/external/images/media/303', 'IMG_303.jpg', 'image/jpeg', 'IMAGE', 'LOCAL',
                    1700000000000, 1700000000000, 4096, 4000, 3000, 0,
                    '1', 'Camera', 'DCIM/Camera/', 0, 0, NULL, NULL, 0, NULL
                )
                """.trimIndent(),
            )
            execSQL(
                "INSERT INTO logical_albums (id, name, createdEpochMs, isPinned) VALUES ('alb_1', 'Trips', 1700000000000, 1)",
            )
            close()
        }

        val migrated = helper.runMigrationsAndValidate(
            dbName,
            4,
            true,
            PhotoStudioDatabase.MIGRATION_3_4,
        )

        migrated.query("SELECT mediaStoreId, displayName, isHidden FROM local_media WHERE mediaStoreId = 303").use { c ->
            assertEquals(true, c.moveToFirst())
            assertEquals("IMG_303.jpg", c.getString(1))
            assertEquals(0, c.getInt(2))
        }
        migrated.query("SELECT id, name, isHidden FROM logical_albums WHERE id = 'alb_1'").use { c ->
            assertEquals(true, c.moveToFirst())
            assertEquals("Trips", c.getString(1))
            assertEquals(0, c.getInt(2))
        }
        migrated.execSQL(
            "INSERT INTO hidden_buckets (bucketId, bucketName, hiddenEpochMs) VALUES ('999', 'Secret', 1700000000000)",
        )
        migrated.query("SELECT bucketName FROM hidden_buckets WHERE bucketId = '999'").use { c ->
            assertEquals(true, c.moveToFirst())
            assertEquals("Secret", c.getString(0))
        }
        migrated.close()
    }
}
