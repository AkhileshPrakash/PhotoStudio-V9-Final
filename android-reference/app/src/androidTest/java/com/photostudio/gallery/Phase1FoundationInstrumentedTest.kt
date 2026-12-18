package com.photostudio.gallery

import android.content.Context
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.junit4.v2.createAndroidComposeRule
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performScrollTo
import androidx.room.Room
import androidx.test.core.app.ApplicationProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
import com.photostudio.core.media.AndroidCapabilityProvider
import com.photostudio.core.media.db.LocalMediaEntity
import com.photostudio.core.media.db.PhotoStudioDatabase
import com.photostudio.core.security.KeystoreCryptoManager
import com.photostudio.core.security.ProfileEnvironmentDetector
import java.nio.charset.StandardCharsets
import javax.crypto.AEADBadTagException
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertThrows
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class Phase1FoundationInstrumentedTest {

    @get:Rule
    val composeRule = createAndroidComposeRule<MainActivity>()

    @Test
    fun keystoreAesGcmRoundTripAndTamperRejection() {
        val crypto = KeystoreCryptoManager()
        val alias = "photostudio_test_key_v1"
        val secret = "photostudio-pairing-token-check".toByteArray(StandardCharsets.UTF_8)

        val encrypted = crypto.encrypt(alias, secret)
        val decrypted = crypto.decrypt(alias, encrypted)
        assertArrayEquals(secret, decrypted)

        val tampered = encrypted.copy(
            ciphertext = encrypted.ciphertext.clone().also { it[0] = (it[0].toInt() xor 0xFF).toByte() },
        )
        assertThrows(AEADBadTagException::class.java) {
            crypto.decrypt(alias, tampered)
        }
    }

    @Test
    fun roomInMemoryDatabaseAndCapabilityInspectionWorkOnDevice() = runBlocking {
        val context = ApplicationProvider.getApplicationContext<Context>()
        val detector = ProfileEnvironmentDetector(context)
        val caps = AndroidCapabilityProvider().inspect(detector.detectIsolationMode())
        assertEquals(android.os.Build.VERSION.SDK_INT, caps.sdkInt)

        val db = Room.inMemoryDatabaseBuilder(context, PhotoStudioDatabase::class.java)
            .allowMainThreadQueries()
            .build()
        try {
            db.localMediaDao().upsertAll(
                listOf(
                    LocalMediaEntity(
                        mediaStoreId = 1L,
                        contentUri = "content://media/external/images/media/1",
                        displayName = "IMG_TEST.jpg",
                        mimeType = "image/jpeg",
                        mediaType = "IMAGE",
                        sourceType = "LOCAL",
                        dateTakenMs = 1_700_000_000_000L,
                        dateModifiedMs = 1_700_000_000_000L,
                        sizeBytes = 1024L,
                        width = 4000,
                        height = 3000,
                        durationMs = 0L,
                        bucketId = "10",
                        bucketName = "Camera",
                        relativePath = "DCIM/Camera/",
                        isFavorite = false,
                        isTrashed = false,
                        sha256 = null,
                        remoteId = null,
                    ),
                ),
            )
            assertEquals(1, db.localMediaDao().observeActiveCount().first())
        } finally {
            db.close()
        }
    }

    @Test
    fun rootShellDisplaysPhonePcSwitchAndMoreDiagnostics() {
        composeRule.onNodeWithText("PhotoStudio").assertIsDisplayed()
        composeRule.onNodeWithText("Phone").assertIsDisplayed()
        composeRule.onNodeWithText("PC").assertIsDisplayed()
        composeRule.onNodeWithText("More").performClick()
        composeRule.onNodeWithText("Foundation Diagnostics").performScrollTo().assertIsDisplayed()
    }
}
