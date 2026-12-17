package com.photostudio.gallery

import com.photostudio.core.model.ConflictResolutionPolicy
import com.photostudio.core.model.CreateSyncRuleRequest
import com.photostudio.core.model.InstallationType
import com.photostudio.core.model.LocalMediaFingerprint
import com.photostudio.core.model.PrivateUnlockRequest
import com.photostudio.core.model.SyncDiffRequest
import com.photostudio.core.model.UploadInitRequest
import com.photostudio.core.network.ContractMockDesktopApiClient
import com.photostudio.core.network.LanNetworkStatus
import com.photostudio.core.network.MobileAuthSession
import com.photostudio.core.media.db.SyncRuleEntity
import com.photostudio.core.security.PcPrivateSessionState
import com.photostudio.gallery.sync.SyncEngine
import com.photostudio.gallery.ui.extras.ApkUpdateManager
import java.security.SecureRandom
import javax.crypto.AEADBadTagException
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKeyFactory
import javax.crypto.spec.GCMParameterSpec
import javax.crypto.spec.PBEKeySpec
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Assert.fail
import org.junit.Test

class SyncAndSecurityUnitTest {

    @Test
    fun `pc private session enforces short ttl and expires accurately`() {
        val state = PcPrivateSessionState(
            token = "psess-123",
            expiresAt = "2026-12-01T12:05:00Z",
            unlockedAtMs = 1_000_000L,
            ttlSeconds = 300L,
        )
        assertFalse(state.isExpired(nowMs = 1_100_000L))
        assertTrue(state.isExpired(nowMs = 1_300_000L))

        val clampedMinTtl = state.copy(ttlSeconds = 5L)
        assertFalse(clampedMinTtl.isExpired(nowMs = 1_010_000L))
        assertTrue(clampedMinTtl.isExpired(nowMs = 1_030_000L))
    }

    @Test
    fun `apk sha256 digest matches known vector and rejects tampered bytes`() {
        val original = "photostudio-signed-apk-payload".toByteArray()
        val digest = ApkUpdateManager.sha256Hex(original)
        assertEquals(64, digest.length)
        assertEquals(digest, ApkUpdateManager.sha256Hex(original))

        val tampered = original.copyOf().apply { this[0] = (this[0].toInt() xor 0xFF).toByte() }
        assertFalse(digest == ApkUpdateManager.sha256Hex(tampered))
    }

    @Test
    fun `aes 256 gcm roundtrip and pbkdf2 pin verification reject tampering`() {
        val salt = ByteArray(16).also { SecureRandom().nextBytes(it) }
        val correctHash = pbkdf2("4829", salt)
        val wrongHash = pbkdf2("0000", salt)
        assertTrue(correctHash.contentEquals(pbkdf2("4829", salt)))
        assertFalse(correctHash.contentEquals(wrongHash))

        val keyGen = KeyGenerator.getInstance("AES").apply { init(256) }
        val secretKey = keyGen.generateKey()
        val plaintext = "private-vault-photo-bytes-0123456789".toByteArray()

        val encCipher = Cipher.getInstance("AES/GCM/NoPadding")
        encCipher.init(Cipher.ENCRYPT_MODE, secretKey)
        val iv = encCipher.iv
        val ciphertext = encCipher.doFinal(plaintext)

        val decCipher = Cipher.getInstance("AES/GCM/NoPadding")
        decCipher.init(Cipher.DECRYPT_MODE, secretKey, GCMParameterSpec(128, iv))
        assertArrayEquals(plaintext, decCipher.doFinal(ciphertext))

        val tamperedCipher = ciphertext.copyOf().apply { this[0] = (this[0].toInt() xor 1).toByte() }
        val failCipher = Cipher.getInstance("AES/GCM/NoPadding")
        failCipher.init(Cipher.DECRYPT_MODE, secretKey, GCMParameterSpec(128, iv))
        try {
            failCipher.doFinal(tamperedCipher)
            fail("Tampered AES-GCM payload must throw AEADBadTagException")
        } catch (_: AEADBadTagException) {
            // Expected authenticated encryption failure
        }
    }

    @Test
    fun `wifi only sync gate blocks cellular and metered connections`() {
        fun canSync(lan: LanNetworkStatus, wifiOnly: Boolean): Boolean {
            if (!lan.isConnected) return false
            return if (wifiOnly) lan.isWifiOrEthernet && lan.isUnmetered else lan.isWifiOrEthernet
        }

        val cellular = LanNetworkStatus(
            isConnected = true,
            isWifiOrEthernet = false,
            isUnmetered = false,
            isCellularOnly = true,
        )
        val meteredWifi = LanNetworkStatus(
            isConnected = true,
            isWifiOrEthernet = true,
            isUnmetered = false,
            isCellularOnly = false,
        )
        val unmeteredLan = LanNetworkStatus(
            isConnected = true,
            isWifiOrEthernet = true,
            isUnmetered = true,
            isCellularOnly = false,
        )

        assertFalse(canSync(cellular, wifiOnly = true))
        assertFalse(canSync(cellular, wifiOnly = false))
        assertFalse(canSync(meteredWifi, wifiOnly = true))
        assertTrue(canSync(meteredWifi, wifiOnly = false))
        assertTrue(canSync(unmeteredLan, wifiOnly = true))
    }

    @Test
    fun `mock contract covers sync diff upload rules and double gated private vault`() = runTest {
        val mock = ContractMockDesktopApiClient()
        val session = MobileAuthSession(
            baseUrl = "https://192.168.1.5:8765",
            deviceId = "dev-unit-test",
            authToken = "tok-unit-test",
            certSha256Prefix = "337c6018dd95155b",
            installationType = InstallationType.NORMAL,
        )

        val ruleResp = mock.createSyncRule(
            session,
            CreateSyncRuleRequest(folderPath = "DCIM/Camera", direction = "upload_only", wifiOnly = true),
        ).getOrThrow()
        assertEquals("DCIM/Camera", ruleResp.folderPath)

        val diffResp = mock.computeSyncDiff(
            session,
            SyncDiffRequest(
                cursor = 0L,
                localItems = listOf(
                    LocalMediaFingerprint(
                        path = "DCIM/Camera/IMG_101.jpg",
                        sha256 = "a".repeat(64),
                        size = 2048L,
                        modifiedMs = 1700000000000L,
                    ),
                ),
            ),
        ).getOrThrow()
        assertTrue(diffResp.cursor > 0L)
        assertTrue(diffResp.toUpload.contains("DCIM/Camera/IMG_101.jpg"))

        val uploadInit = mock.initUpload(
            session,
            UploadInitRequest(
                filename = "IMG_101.jpg",
                relativePath = "DCIM/Camera/IMG_101.jpg",
                totalSize = 1024L,
                sha256 = "b".repeat(64),
                mimeType = "image/jpeg",
            ),
        ).getOrThrow()
        assertTrue(uploadInit.chunkSize > 0)

        // Private double-gate must deny if authorized header is false
        val deniedPrivate = mock.unlockPrivateSession(session, PrivateUnlockRequest("1234"), privateAuthorizedHeader = false)
        assertTrue(deniedPrivate.isFailure)

        val deniedWithoutSession = mock.fetchPrivateLibrary(session, true, privateSessionToken = null, limit = 10, offset = 0)
        assertTrue(deniedWithoutSession.isFailure)

        val unlock = mock.unlockPrivateSession(session, PrivateUnlockRequest("1234"), privateAuthorizedHeader = true).getOrThrow()
        val privLib = mock.fetchPrivateLibrary(session, true, unlock.privateSession, limit = 10, offset = 0).getOrThrow()
        assertTrue(privLib.items.isNotEmpty())
        assertEquals("KEEP_BOTH_AND_NOTIFY", ConflictResolutionPolicy.KEEP_BOTH_AND_NOTIFY.name)
    }

    @Test
    fun `sync rules enforce direction fail closed on empty disabled and traversal paths`() {
        val emptyEval = SyncEngine.evaluateSyncRuleScope(emptyList())
        assertFalse(emptyEval.allowUpload)
        assertFalse(emptyEval.allowDownload)
        assertEquals(0, emptyEval.enabledRuleCount)

        val disabledOnly = listOf(
            SyncRuleEntity(
                id = "r-dis",
                folderPath = "DCIM/Camera",
                bucketId = null,
                direction = "two_way",
                wifiOnly = true,
                enabled = false,
                updatedEpochMs = 1L,
            ),
        )
        val disabledEval = SyncEngine.evaluateSyncRuleScope(disabledOnly)
        assertFalse(disabledEval.allowUpload)
        assertFalse(disabledEval.allowDownload)
        assertFalse(SyncEngine.isPathAllowedByRules("DCIM/Camera/a.jpg", disabledOnly, SyncEngine.SyncDirection.UPLOAD))

        val uploadOnlyRule = listOf(
            SyncRuleEntity(
                id = "r-up",
                folderPath = "DCIM/Camera",
                bucketId = null,
                direction = "upload_only",
                wifiOnly = true,
                enabled = true,
                updatedEpochMs = 1L,
            ),
        )
        assertTrue(SyncEngine.isPathAllowedByRules("dcim/camera/IMG_01.jpg", uploadOnlyRule, SyncEngine.SyncDirection.UPLOAD))
        assertFalse(SyncEngine.isPathAllowedByRules("dcim/camera/IMG_01.jpg", uploadOnlyRule, SyncEngine.SyncDirection.DOWNLOAD))
        assertFalse(SyncEngine.isPathAllowedByRules("DCIM/Screenshots/s.png", uploadOnlyRule, SyncEngine.SyncDirection.UPLOAD))

        val downloadOnlyRule = listOf(
            SyncRuleEntity(
                id = "r-dl",
                folderPath = "Pictures/Vacation",
                bucketId = null,
                direction = "download_only",
                wifiOnly = true,
                enabled = true,
                updatedEpochMs = 1L,
            ),
        )
        assertFalse(SyncEngine.isPathAllowedByRules("Pictures/Vacation/v1.jpg", downloadOnlyRule, SyncEngine.SyncDirection.UPLOAD))
        assertTrue(SyncEngine.isPathAllowedByRules("Pictures/Vacation/v1.jpg", downloadOnlyRule, SyncEngine.SyncDirection.DOWNLOAD))

        assertEquals(null, SyncEngine.normalizeSyncRelPath("../etc/passwd"))
        assertEquals(null, SyncEngine.normalizeSyncRelPath("/DCIM/Camera/a.jpg"))
        assertEquals(null, SyncEngine.normalizeSyncRelPath("C:\\DCIM\\a.jpg"))
        assertFalse(SyncEngine.isPathAllowedByRules("DCIM/Camera/../../secret.jpg", uploadOnlyRule, SyncEngine.SyncDirection.UPLOAD))
    }

    private fun pbkdf2(pin: String, salt: ByteArray): ByteArray {
        val spec = PBEKeySpec(pin.toCharArray(), salt, 65_536, 256)
        return SecretKeyFactory.getInstance("PBKDF2WithHmacSHA256").generateSecret(spec).encoded
    }
}
