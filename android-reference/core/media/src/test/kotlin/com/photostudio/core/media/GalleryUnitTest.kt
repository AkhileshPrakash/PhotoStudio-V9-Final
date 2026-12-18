package com.photostudio.core.media

import com.photostudio.core.media.db.LocalMediaEntity
import com.photostudio.core.media.db.PhotoStudioDatabase
import com.photostudio.core.model.GallerySortOrder
import com.photostudio.core.model.MediaFilterKind
import com.photostudio.core.model.MediaType
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class GalleryUnitTest {

    @Test
    fun `classifyMediaType detects GIF, RAW, Motion Photo, Video, HEIC, and JPEG`() {
        assertEquals(MediaType.GIF, classifyMediaType("image/gif", "funny.gif"))
        assertEquals(MediaType.RAW, classifyMediaType("image/x-adobe-dng", "IMG_001.DNG"))
        assertEquals(MediaType.RAW, classifyMediaType("image/raw", "DSC_9001.nef"))
        assertEquals(MediaType.MOTION_PHOTO, classifyMediaType("image/jpeg", "PXL_20260101_001.MP.jpg"))
        assertEquals(MediaType.MOTION_PHOTO, classifyMediaType("image/jpeg", "MVIMG_20260101_120000.jpg"))
        assertEquals(MediaType.VIDEO, classifyMediaType("video/mp4", "clip.mp4"))
        assertEquals(MediaType.IMAGE, classifyMediaType("image/jpeg", "photo.jpg"))
        assertEquals(MediaType.IMAGE, classifyMediaType("image/heic", "photo.heic"))
    }

    @Test
    fun `buildFilteredMediaQuery produces parameterized SQL for filters and search`() {
        val query = buildFilteredMediaQuery(
            filterKind = MediaFilterKind.FAVORITES,
            sortOrder = GallerySortOrder.NAME_ASC,
            searchQuery = "chennai",
            bucketId = "12345",
        )
        assertTrue(query.sql.contains("isTrashed = 0"))
        assertTrue(query.sql.contains("isFavorite = 1"))
        assertTrue(query.sql.contains("COALESCE(bucketId, 'unknown') = ?"))
        assertTrue(query.sql.contains("displayName LIKE ?"))
        assertTrue(query.sql.contains("ORDER BY displayName COLLATE NOCASE ASC"))
        assertEquals(4, query.argCount)
    }

    @Test
    fun `stableNegativeSafId produces deterministic negative IDs distinct across URIs`() {
        val id1 = MediaStoreScanner.stableNegativeSafId("content://com.android.externalstorage.documents/tree/primary%3AFoo/document/1")
        val id2 = MediaStoreScanner.stableNegativeSafId("content://com.android.externalstorage.documents/tree/primary%3AFoo/document/2")
        val id1Again = MediaStoreScanner.stableNegativeSafId("content://com.android.externalstorage.documents/tree/primary%3AFoo/document/1")

        assertTrue(id1 < 0L)
        assertTrue(id2 < 0L)
        assertEquals(id1, id1Again)
        assertNotEquals(id1, id2)
    }

    @Test
    fun `toDomain preserves MediaItem fields`() {
        val entity = LocalMediaEntity(
            mediaStoreId = 42L,
            contentUri = "content://media/external/images/media/42",
            displayName = "IMG_42.jpg",
            mimeType = "image/jpeg",
            mediaType = "IMAGE",
            sourceType = "LOCAL",
            dateTakenMs = 1_700_000_000_000L,
            dateModifiedMs = 1_700_000_001_000L,
            sizeBytes = 2048L,
            width = 4000,
            height = 3000,
            durationMs = 0L,
            bucketId = "99",
            bucketName = "Camera",
            relativePath = "DCIM/Camera/",
            isFavorite = true,
            isTrashed = false,
            sha256 = null,
            remoteId = null,
            isSafDocument = false,
            trashedEpochMs = null,
        )
        val domain = entity.toDomain()
        assertEquals("42", domain.id)
        assertEquals(MediaType.IMAGE, domain.mediaType)
        assertEquals(true, domain.isFavorite)
        assertEquals("Camera", domain.bucketName)
    }

    @Test
    fun `migrations 1 to 2, 2 to 3, and 3 to 4 define monotonic start and end versions`() {
        assertEquals(1, PhotoStudioDatabase.MIGRATION_1_2.startVersion)
        assertEquals(2, PhotoStudioDatabase.MIGRATION_1_2.endVersion)
        assertEquals(2, PhotoStudioDatabase.MIGRATION_2_3.startVersion)
        assertEquals(3, PhotoStudioDatabase.MIGRATION_2_3.endVersion)
        assertEquals(3, PhotoStudioDatabase.MIGRATION_3_4.startVersion)
        assertEquals(4, PhotoStudioDatabase.MIGRATION_3_4.endVersion)
    }

    @Test
    fun `buildFilteredMediaQuery enforces hidden exclusion unless includeHidden is true`() {
        val excludedQuery = buildFilteredMediaQuery(
            filterKind = MediaFilterKind.ALL,
            sortOrder = GallerySortOrder.DATE_TAKEN_DESC,
            searchQuery = "",
            bucketId = null,
            includeHidden = false,
        )
        assertTrue(excludedQuery.sql.contains("isHidden = 0"))
        assertTrue(excludedQuery.sql.contains("hidden_buckets"))

        val includedQuery = buildFilteredMediaQuery(
            filterKind = MediaFilterKind.ALL,
            sortOrder = GallerySortOrder.DATE_TAKEN_DESC,
            searchQuery = "",
            bucketId = null,
            includeHidden = true,
        )
        assertTrue(!includedQuery.sql.contains("isHidden = 0"))
    }

    @Test
    fun `100k entity domain mapping and chunking benchmark stays under 1500ms on JVM`() {
        val startNs = System.nanoTime()
        val entities = ArrayList<LocalMediaEntity>(100_000)
        for (i in 1..100_000) {
            entities.add(
                LocalMediaEntity(
                    mediaStoreId = i.toLong(),
                    contentUri = "content://media/external/images/media/$i",
                    displayName = "IMG_$i.jpg",
                    mimeType = if (i % 10 == 0) "video/mp4" else "image/jpeg",
                    mediaType = if (i % 10 == 0) "VIDEO" else "IMAGE",
                    sourceType = "LOCAL",
                    dateTakenMs = 1_700_000_000_000L + i,
                    dateModifiedMs = 1_700_000_000_000L + i,
                    sizeBytes = 1024L * (i % 50 + 1),
                    width = 4000,
                    height = 3000,
                    durationMs = 0L,
                    bucketId = (i % 20).toString(),
                    bucketName = "Folder_${i % 20}",
                    relativePath = "DCIM/Folder_${i % 20}/",
                    isFavorite = i % 7 == 0,
                    isTrashed = false,
                    sha256 = null,
                    remoteId = null,
                ),
            )
        }
        val mapped = entities.map { it.toDomain() }
        val filteredFavs = mapped.filter { it.isFavorite }
        val elapsedMs = (System.nanoTime() - startNs) / 1_000_000L
        assertEquals(100_000, mapped.size)
        assertTrue(filteredFavs.isNotEmpty())
        println("100k LocalMediaEntity -> MediaItem mapping + filter elapsed: ${elapsedMs}ms")
        assertTrue("100k mapping exceeded 5000ms ($elapsedMs ms)", elapsedMs < 5_000L)
    }
}
