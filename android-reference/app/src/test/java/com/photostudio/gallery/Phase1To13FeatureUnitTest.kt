package com.photostudio.gallery

import androidx.compose.ui.graphics.Color
import com.photostudio.core.model.ContractVersion
import com.photostudio.gallery.sync.SyncEngine
import com.photostudio.gallery.ui.editor.PhotoEditorColorHelper
import com.photostudio.gallery.ui.gallery.GalleryViewModel
import com.photostudio.gallery.ui.theme.BrandGolden
import com.photostudio.gallery.ui.theme.BrandIvory
import com.photostudio.gallery.ui.theme.BrandLimeGreen
import com.photostudio.gallery.ui.theme.BrandTaupe
import com.photostudio.gallery.ui.theme.MidnightBgDeep
import com.photostudio.gallery.ui.theme.MidnightSurfacePrimary
import java.time.LocalDate
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class Phase1To13FeatureUnitTest {

    @Test
    fun `golden taupe and midnight glass design tokens match exact required hex constants`() {
        assertEquals(Color(0xFFA3E635), BrandLimeGreen)
        assertEquals(Color(0xFF0A101A), MidnightBgDeep)
        assertEquals(Color(0xFF152030), MidnightSurfacePrimary)
        assertEquals(Color(0xFFD4AF37), BrandGolden)
        assertEquals(Color(0xFFBDB76B), BrandTaupe)
        assertEquals(Color(0xFFFDFBD4), BrandIvory)
        assertEquals(8772, ContractVersion.ONLINE_TASK_MANAGER_PORT)
    }

    @Test
    fun `photo editor resize and color matrix math behave deterministically`() {
        assertEquals(4000 to 3000, PhotoEditorColorHelper.computeScaledDimensions(4000, 3000, 0))
        assertEquals(1280 to 960, PhotoEditorColorHelper.computeScaledDimensions(4000, 3000, 1280))
        assertEquals(600 to 800, PhotoEditorColorHelper.computeScaledDimensions(3000, 4000, 800))

        val identity = PhotoEditorColorHelper.buildColorMatrixValues(
            brightness = 0f,
            contrast = 1f,
            saturation = 1f,
        )
        assertEquals(20, identity.size)
        assertEquals(1f, identity[0], 0.001f)
        assertEquals(1f, identity[6], 0.001f)
        assertEquals(1f, identity[12], 0.001f)
        assertEquals(0f, identity[4], 0.001f)

        val brightened = PhotoEditorColorHelper.buildColorMatrixValues(
            brightness = 0.2f,
            contrast = 1.2f,
            saturation = 1.5f,
        )
        assertTrue(brightened[4] > 0f)
    }

    @Test
    fun `sync engine live progress and storage guard compute accurate throughput and headroom`() {
        val progress = SyncEngine.computeTransferProgress(
            transferId = "tr_1",
            transferredBytes = 6L * 1024L * 1024L,
            totalBytes = 10L * 1024L * 1024L,
            startTimeMs = 1_000L,
            initialOffsetBytes = 1L * 1024L * 1024L,
            nowMs = 6_000L, // 5 seconds elapsed -> 1 MB/s, 4s remaining
        )
        assertEquals(1024L * 1024L, progress.bytesPerSec)
        assertEquals(4L, progress.etaSeconds)

        assertTrue(SyncEngine.hasEnoughStorageBytes(availableBytes = 100L * 1024L * 1024L, requiredBytes = 50L * 1024L * 1024L))
        assertFalse(SyncEngine.hasEnoughStorageBytes(availableBytes = 20L * 1024L * 1024L, requiredBytes = 10L * 1024L * 1024L))
    }

    @Test
    fun `timeline date header formats today, yesterday, and past dates cleanly`() {
        val today = LocalDate.now().toEpochDay()
        assertEquals("Today", GalleryViewModel.formatTimelineDateHeader(today, "Today", "Yesterday"))
        assertEquals("Yesterday", GalleryViewModel.formatTimelineDateHeader(today - 1, "Today", "Yesterday"))
        val older = GalleryViewModel.formatTimelineDateHeader(today - 10, "Today", "Yesterday")
        assertTrue(older.isNotBlank() && older != "Today" && older != "Yesterday")
    }
}
