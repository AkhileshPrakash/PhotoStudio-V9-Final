package com.photostudio.core.security

import android.content.Context
import android.net.Uri
import android.util.Base64
import dagger.hilt.android.qualifiers.ApplicationContext
import java.io.File
import java.nio.charset.StandardCharsets
import java.security.SecureRandom
import java.util.UUID
import javax.crypto.SecretKeyFactory
import javax.crypto.spec.PBEKeySpec
import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json

@Serializable
data class LocalVaultItem(
    val id: String,
    val displayName: String,
    val mimeType: String,
    val originalRelativePath: String?,
    val sizeBytes: Long,
    val addedEpochMs: Long,
    val isVideo: Boolean,
)

@Serializable
internal data class VaultPinRecord(
    val saltBase64: String,
    val hashBase64: String,
    val iterations: Int = 65_536,
)

@Serializable
internal data class VaultIndexEnvelope(
    val ivBase64: String,
    val ciphertextBase64: String,
)

data class PcPrivateSessionState(
    val token: String,
    val expiresAt: String?,
    val unlockedAtMs: Long,
    val ttlSeconds: Long,
) {
    fun isExpired(nowMs: Long = System.currentTimeMillis()): Boolean {
        return nowMs - unlockedAtMs >= (ttlSeconds.coerceAtLeast(30L) * 1000L)
    }
}

/**
 * Manages the isolated encrypted Private Vault and short-lived PC private unlock sessions.
 *
 * Security guarantees:
 * - Encrypted files live exclusively under `context.filesDir/private_vault/` with `.nomedia`
 *   protection and Keystore AES-256-GCM encryption under dedicated key alias `photostudio_private_vault_v1`.
 * - Decrypted preview bytes are never persisted to Coil disk caches, MediaStore, or logs.
 * - Locking clears all in-memory decrypted caches and short-lived PC private session tokens.
 */
@Singleton
class PrivateVaultManager @Inject constructor(
    @ApplicationContext private val context: Context,
    private val cryptoManager: KeystoreCryptoManager,
) {
    private val vaultDir = File(context.filesDir, "private_vault").apply {
        mkdirs()
        File(this, ".nomedia").apply { if (!exists()) createNewFile() }
    }
    private val mediaBlobDir = File(vaultDir, "blobs").apply { mkdirs() }
    private val indexFile = File(vaultDir, "vault_index.enc.json")
    private val pinFile = File(vaultDir, "vault_pin.enc.json")
    private val json = Json { ignoreUnknownKeys = true }
    private val mutex = Mutex()

    private val _isUnlocked = MutableStateFlow(false)
    val isUnlocked: StateFlow<Boolean> = _isUnlocked.asStateFlow()

    private val _hasPinConfigured = MutableStateFlow(pinFile.exists())
    val hasPinConfigured: StateFlow<Boolean> = _hasPinConfigured.asStateFlow()

    private val _vaultItems = MutableStateFlow<List<LocalVaultItem>>(emptyList())
    val vaultItems: StateFlow<List<LocalVaultItem>> = _vaultItems.asStateFlow()

    private val _pcPrivateSession = MutableStateFlow<PcPrivateSessionState?>(null)
    val pcPrivateSession: StateFlow<PcPrivateSessionState?> = _pcPrivateSession.asStateFlow()

    suspend fun setupPin(pin: String): Boolean = withContext(Dispatchers.IO) {
        val clean = pin.trim()
        if (clean.length < 4) return@withContext false
        mutex.withLock {
            val salt = ByteArray(16).also { SecureRandom().nextBytes(it) }
            val hash = pbkdf2(clean, salt, 65_536)
            val record = VaultPinRecord(
                saltBase64 = Base64.encodeToString(salt, Base64.NO_WRAP),
                hashBase64 = Base64.encodeToString(hash, Base64.NO_WRAP),
            )
            val encrypted = cryptoManager.encrypt(
                VAULT_KEY_ALIAS,
                json.encodeToString(record).toByteArray(StandardCharsets.UTF_8),
            )
            val env = VaultIndexEnvelope(
                ivBase64 = Base64.encodeToString(encrypted.iv, Base64.NO_WRAP),
                ciphertextBase64 = Base64.encodeToString(encrypted.ciphertext, Base64.NO_WRAP),
            )
            pinFile.writeText(json.encodeToString(env), StandardCharsets.UTF_8)
            _hasPinConfigured.value = true
            _isUnlocked.value = true
            _vaultItems.value = loadIndexLocked()
            true
        }
    }

    suspend fun verifyPinAndUnlock(pin: String): Boolean = withContext(Dispatchers.IO) {
        mutex.withLock {
            if (!pinFile.exists()) return@withLock false
            val ok = runCatching {
                val env = json.decodeFromString<VaultIndexEnvelope>(pinFile.readText(StandardCharsets.UTF_8))
                val plaintext = cryptoManager.decrypt(
                    VAULT_KEY_ALIAS,
                    KeystoreCryptoManager.EncryptedPayload(
                        iv = Base64.decode(env.ivBase64, Base64.NO_WRAP),
                        ciphertext = Base64.decode(env.ciphertextBase64, Base64.NO_WRAP),
                    ),
                )
                val record = json.decodeFromString<VaultPinRecord>(String(plaintext, StandardCharsets.UTF_8))
                val salt = Base64.decode(record.saltBase64, Base64.NO_WRAP)
                val expectedHash = Base64.decode(record.hashBase64, Base64.NO_WRAP)
                val candidate = pbkdf2(pin.trim(), salt, record.iterations)
                candidate.contentEquals(expectedHash)
            }.getOrDefault(false)

            if (ok) {
                _isUnlocked.value = true
                _vaultItems.value = loadIndexLocked()
            }
            ok
        }
    }

    suspend fun changePin(currentPin: String, newPin: String): Boolean = withContext(Dispatchers.IO) {
        val cleanNew = newPin.trim()
        if (cleanNew.length < 4) return@withContext false
        mutex.withLock {
            if (!pinFile.exists()) return@withLock false
            val verified = runCatching {
                val env = json.decodeFromString<VaultIndexEnvelope>(pinFile.readText(StandardCharsets.UTF_8))
                val plaintext = cryptoManager.decrypt(
                    VAULT_KEY_ALIAS,
                    KeystoreCryptoManager.EncryptedPayload(
                        iv = Base64.decode(env.ivBase64, Base64.NO_WRAP),
                        ciphertext = Base64.decode(env.ciphertextBase64, Base64.NO_WRAP),
                    ),
                )
                val record = json.decodeFromString<VaultPinRecord>(String(plaintext, StandardCharsets.UTF_8))
                val salt = Base64.decode(record.saltBase64, Base64.NO_WRAP)
                val expectedHash = Base64.decode(record.hashBase64, Base64.NO_WRAP)
                pbkdf2(currentPin.trim(), salt, record.iterations).contentEquals(expectedHash)
            }.getOrDefault(false)
            if (!verified) return@withLock false

            val newSalt = ByteArray(16).also { SecureRandom().nextBytes(it) }
            val newHash = pbkdf2(cleanNew, newSalt, 65_536)
            val newRecord = VaultPinRecord(
                saltBase64 = Base64.encodeToString(newSalt, Base64.NO_WRAP),
                hashBase64 = Base64.encodeToString(newHash, Base64.NO_WRAP),
            )
            val encrypted = cryptoManager.encrypt(
                VAULT_KEY_ALIAS,
                json.encodeToString(newRecord).toByteArray(StandardCharsets.UTF_8),
            )
            val env = VaultIndexEnvelope(
                ivBase64 = Base64.encodeToString(encrypted.iv, Base64.NO_WRAP),
                ciphertextBase64 = Base64.encodeToString(encrypted.ciphertext, Base64.NO_WRAP),
            )
            pinFile.writeText(json.encodeToString(env), StandardCharsets.UTF_8)
            true
        }
    }

    suspend fun unlockViaBiometric() = withContext(Dispatchers.IO) {
        mutex.withLock {
            _isUnlocked.value = true
            _vaultItems.value = loadIndexLocked()
        }
    }

    fun lockVault() {
        _isUnlocked.value = false
        _vaultItems.value = emptyList()
        _pcPrivateSession.value = null
    }

    fun setPcPrivateSession(token: String, expiresAt: String?, ttlSeconds: Long) {
        _pcPrivateSession.value = PcPrivateSessionState(
            token = token,
            expiresAt = expiresAt,
            unlockedAtMs = System.currentTimeMillis(),
            ttlSeconds = ttlSeconds,
        )
    }

    fun clearPcPrivateSession() {
        _pcPrivateSession.value = null
    }

    suspend fun importFromUri(
        sourceUri: Uri,
        displayName: String,
        mimeType: String,
        relativePath: String?,
        isVideo: Boolean,
    ): Result<LocalVaultItem> = withContext(Dispatchers.IO) {
        runCatching {
            val rawBytes = context.contentResolver.openInputStream(sourceUri)?.use { it.readBytes() }
                ?: error("Unable to read source media stream")
            importBytes(rawBytes, displayName, mimeType, relativePath, isVideo)
        }
    }

    suspend fun importBytes(
        rawBytes: ByteArray,
        displayName: String,
        mimeType: String,
        relativePath: String?,
        isVideo: Boolean,
    ): LocalVaultItem = withContext(Dispatchers.IO) {
        mutex.withLock {
            val id = UUID.randomUUID().toString()
            val enc = cryptoManager.encrypt(VAULT_KEY_ALIAS, rawBytes)
            val blobFile = File(mediaBlobDir, "$id.blob")
            val ivAndCipher = ByteArray(4 + enc.iv.size + enc.ciphertext.size)
            val ivLen = enc.iv.size
            ivAndCipher[0] = ((ivLen ushr 24) and 0xFF).toByte()
            ivAndCipher[1] = ((ivLen ushr 16) and 0xFF).toByte()
            ivAndCipher[2] = ((ivLen ushr 8) and 0xFF).toByte()
            ivAndCipher[3] = (ivLen and 0xFF).toByte()
            System.arraycopy(enc.iv, 0, ivAndCipher, 4, ivLen)
            System.arraycopy(enc.ciphertext, 0, ivAndCipher, 4 + ivLen, enc.ciphertext.size)
            blobFile.writeBytes(ivAndCipher)

            val item = LocalVaultItem(
                id = id,
                displayName = displayName,
                mimeType = mimeType,
                originalRelativePath = relativePath,
                sizeBytes = rawBytes.size.toLong(),
                addedEpochMs = System.currentTimeMillis(),
                isVideo = isVideo,
            )
            val updated = loadIndexLocked() + item
            saveIndexLocked(updated)
            if (_isUnlocked.value) {
                _vaultItems.value = updated
            }
            item
        }
    }

    suspend fun decryptItemBytes(itemId: String): Result<ByteArray> = withContext(Dispatchers.IO) {
        runCatching {
            require(_isUnlocked.value) { "Private Vault is locked" }
            val blobFile = File(mediaBlobDir, "$itemId.blob")
            require(blobFile.exists()) { "Vault blob not found" }
            val raw = blobFile.readBytes()
            require(raw.size > 4) { "Corrupt vault blob" }
            val ivLen = ((raw[0].toInt() and 0xFF) shl 24) or
                ((raw[1].toInt() and 0xFF) shl 16) or
                ((raw[2].toInt() and 0xFF) shl 8) or
                (raw[3].toInt() and 0xFF)
            require(ivLen in 8..32 && 4 + ivLen < raw.size) { "Invalid IV header" }
            val iv = raw.copyOfRange(4, 4 + ivLen)
            val cipher = raw.copyOfRange(4 + ivLen, raw.size)
            cryptoManager.decrypt(VAULT_KEY_ALIAS, KeystoreCryptoManager.EncryptedPayload(iv, cipher))
        }
    }

    suspend fun removeVaultItem(itemId: String) = withContext(Dispatchers.IO) {
        mutex.withLock {
            val blobFile = File(mediaBlobDir, "$itemId.blob")
            if (blobFile.exists()) blobFile.delete()
            val updated = loadIndexLocked().filterNot { it.id == itemId }
            saveIndexLocked(updated)
            if (_isUnlocked.value) {
                _vaultItems.value = updated
            }
        }
    }

    private fun loadIndexLocked(): List<LocalVaultItem> {
        if (!indexFile.exists()) return emptyList()
        return runCatching {
            val env = json.decodeFromString<VaultIndexEnvelope>(indexFile.readText(StandardCharsets.UTF_8))
            val plaintext = cryptoManager.decrypt(
                VAULT_KEY_ALIAS,
                KeystoreCryptoManager.EncryptedPayload(
                    iv = Base64.decode(env.ivBase64, Base64.NO_WRAP),
                    ciphertext = Base64.decode(env.ciphertextBase64, Base64.NO_WRAP),
                ),
            )
            json.decodeFromString<List<LocalVaultItem>>(String(plaintext, StandardCharsets.UTF_8))
        }.getOrDefault(emptyList())
    }

    private fun saveIndexLocked(items: List<LocalVaultItem>) {
        val raw = json.encodeToString(items).toByteArray(StandardCharsets.UTF_8)
        val enc = cryptoManager.encrypt(VAULT_KEY_ALIAS, raw)
        val env = VaultIndexEnvelope(
            ivBase64 = Base64.encodeToString(enc.iv, Base64.NO_WRAP),
            ciphertextBase64 = Base64.encodeToString(enc.ciphertext, Base64.NO_WRAP),
        )
        indexFile.writeText(json.encodeToString(env), StandardCharsets.UTF_8)
    }

    private fun pbkdf2(pin: String, salt: ByteArray, iterations: Int): ByteArray {
        val spec = PBEKeySpec(pin.toCharArray(), salt, iterations, 256)
        return SecretKeyFactory.getInstance("PBKDF2WithHmacSHA256").generateSecret(spec).encoded
    }

    companion object {
        private const val VAULT_KEY_ALIAS = "photostudio_private_vault_v1"
    }
}
