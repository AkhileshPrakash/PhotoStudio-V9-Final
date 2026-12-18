package com.photostudio.core.security

import android.content.Context
import com.photostudio.core.model.InstallationType
import dagger.hilt.android.qualifiers.ApplicationContext
import java.io.File
import java.nio.charset.StandardCharsets
import java.util.Base64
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
data class PersistedMobileSession(
    val baseUrl: String,
    val host: String,
    val port: Int,
    val serverName: String,
    val deviceId: String,
    val authToken: String,
    val certSha256Prefix: String,
    val installationId: String,
    val installationType: InstallationType,
    val backupDestDir: String? = null,
    val approvalStatus: String = "approved",
    val permissions: Map<String, Boolean> = emptyMap(),
    val controllerVersion: String? = null,
    val pairedEpochMs: Long = 0L,
    val isMockSession: Boolean = false,
    val manuallyDisconnected: Boolean = false,
    val approvedLanSignature: String? = null,
    val lastSuccessfulEpochMs: Long = 0L,
) {
    val normalizedCertPin: String
        get() = certSha256Prefix.replace(":", "").replace(" ", "").trim().lowercase()

    val hasVerifiedFullSha256Pin: Boolean
        get() = !isMockSession && isFullSha256Hex(normalizedCertPin)

    val requiresLegacyPinMigration: Boolean
        get() = !isMockSession &&
            !baseUrl.startsWith("http://127.0.0.1", ignoreCase = true) &&
            !baseUrl.startsWith("http://localhost", ignoreCase = true) &&
            !isFullSha256Hex(normalizedCertPin)

    companion object {
        fun isFullSha256Hex(normalized: String): Boolean {
            return normalized.length == 64 && normalized.all { ch ->
                ch in '0'..'9' || ch in 'a'..'f'
            }
        }
    }
}

@Serializable
internal data class EncryptedSessionEnvelope(
    val ivBase64: String,
    val ciphertextBase64: String,
)

@Serializable
internal data class RememberedControllersPayload(
    val controllers: List<PersistedMobileSession> = emptyList(),
)

/**
 * Stores the active paired desktop controller session and remembered approved controllers
 * encrypted via Android Keystore AES-256-GCM inside the app-private directory for the active
 * OS user profile (Personal vs Samsung Secure Folder).
 */
@Singleton
class PairedSessionStore @Inject constructor(
    @ApplicationContext context: Context,
    private val cryptoManager: KeystoreCryptoManager,
) {
    private val securityDir = File(context.filesDir, "security")
    private val sessionFile = File(securityDir, SESSION_FILE_NAME)
    private val rememberedFile = File(securityDir, REMEMBERED_FILE_NAME)
    private val json = Json { ignoreUnknownKeys = true }
    private val mutex = Mutex()

    private val _session = MutableStateFlow<PersistedMobileSession?>(loadSessionFromDiskSafely())
    val session: StateFlow<PersistedMobileSession?> = _session.asStateFlow()

    private val _rememberedControllers = MutableStateFlow<List<PersistedMobileSession>>(
        loadRememberedFromDiskSafely().ifEmpty { listOfNotNull(_session.value).filter { !it.isMockSession } },
    )
    val rememberedControllers: StateFlow<List<PersistedMobileSession>> = _rememberedControllers.asStateFlow()

    suspend fun saveSession(newSession: PersistedMobileSession) {
        withContext(Dispatchers.IO) {
            mutex.withLock {
                writeEncrypted(sessionFile, SESSION_KEY_ALIAS, json.encodeToString(newSession))
                _session.value = newSession
                if (!newSession.isMockSession) {
                    upsertRememberedLocked(newSession)
                }
            }
        }
    }

    suspend fun updateToken(newToken: String) {
        withContext(Dispatchers.IO) {
            mutex.withLock {
                val current = _session.value ?: return@withLock
                val updated = current.copy(
                    authToken = newToken,
                    lastSuccessfulEpochMs = System.currentTimeMillis(),
                )
                writeEncrypted(sessionFile, SESSION_KEY_ALIAS, json.encodeToString(updated))
                _session.value = updated
                if (!updated.isMockSession) {
                    upsertRememberedLocked(updated)
                }
            }
        }
    }

    suspend fun updateApprovalAndPermissions(
        approvalStatus: String,
        permissions: Map<String, Boolean>,
        backupDestDir: String?,
        controllerVersion: String?,
    ) {
        withContext(Dispatchers.IO) {
            mutex.withLock {
                val current = _session.value ?: return@withLock
                val updated = current.copy(
                    approvalStatus = approvalStatus,
                    permissions = permissions.ifEmpty { current.permissions },
                    backupDestDir = backupDestDir ?: current.backupDestDir,
                    controllerVersion = controllerVersion ?: current.controllerVersion,
                    lastSuccessfulEpochMs = System.currentTimeMillis(),
                )
                writeEncrypted(sessionFile, SESSION_KEY_ALIAS, json.encodeToString(updated))
                _session.value = updated
                if (!updated.isMockSession) {
                    upsertRememberedLocked(updated)
                }
            }
        }
    }

    /**
     * Upgrades a legacy prefix-only session to a full 64-character SHA-256 fingerprint ONLY if
     * the supplied 64-char fingerprint matches the legacy prefix (or if no prior prefix existed).
     */
    suspend fun upgradeSessionCertFingerprint(fullSha256Hex: String): Boolean {
        val normalized = fullSha256Hex.replace(":", "").replace(" ", "").trim().lowercase()
        if (!PersistedMobileSession.isFullSha256Hex(normalized)) return false
        return withContext(Dispatchers.IO) {
            mutex.withLock {
                val current = _session.value ?: return@withLock false
                val existingPrefix = current.normalizedCertPin
                if (existingPrefix.isNotBlank() && !normalized.startsWith(existingPrefix)) {
                    return@withLock false
                }
                val updated = current.copy(
                    certSha256Prefix = normalized,
                    manuallyDisconnected = false,
                )
                writeEncrypted(sessionFile, SESSION_KEY_ALIAS, json.encodeToString(updated))
                _session.value = updated
                if (!updated.isMockSession) {
                    upsertRememberedLocked(updated)
                }
                true
            }
        }
    }

    /**
     * Updates host/port/baseUrl when an already-approved controller changes LAN IP, strictly
     * preserving the existing pinned 64-character SHA-256 fingerprint and credentials.
     */
    suspend fun updateHostAndPort(
        newHost: String,
        newPort: Int,
        newBaseUrl: String,
        lanSignature: String? = null,
    ) {
        withContext(Dispatchers.IO) {
            mutex.withLock {
                val current = _session.value ?: return@withLock
                val updated = current.copy(
                    host = newHost,
                    port = newPort,
                    baseUrl = newBaseUrl,
                    approvedLanSignature = lanSignature ?: current.approvedLanSignature,
                    lastSuccessfulEpochMs = System.currentTimeMillis(),
                )
                writeEncrypted(sessionFile, SESSION_KEY_ALIAS, json.encodeToString(updated))
                _session.value = updated
                if (!updated.isMockSession) {
                    upsertRememberedLocked(updated)
                }
            }
        }
    }

    suspend fun setManuallyDisconnected(disconnected: Boolean, lanSignature: String? = null) {
        withContext(Dispatchers.IO) {
            mutex.withLock {
                val current = _session.value ?: return@withLock
                val updated = current.copy(
                    manuallyDisconnected = disconnected,
                    approvedLanSignature = lanSignature ?: current.approvedLanSignature,
                    lastSuccessfulEpochMs = if (!disconnected) System.currentTimeMillis() else current.lastSuccessfulEpochMs,
                )
                writeEncrypted(sessionFile, SESSION_KEY_ALIAS, json.encodeToString(updated))
                _session.value = updated
                if (!updated.isMockSession) {
                    upsertRememberedLocked(updated)
                }
            }
        }
    }

    suspend fun switchActiveController(deviceId: String): Boolean {
        return withContext(Dispatchers.IO) {
            mutex.withLock {
                val target = _rememberedControllers.value.firstOrNull { it.deviceId == deviceId }
                    ?: return@withLock false
                val activated = target.copy(manuallyDisconnected = false)
                writeEncrypted(sessionFile, SESSION_KEY_ALIAS, json.encodeToString(activated))
                _session.value = activated
                upsertRememberedLocked(activated)
                true
            }
        }
    }

    suspend fun forgetRememberedController(deviceId: String) {
        withContext(Dispatchers.IO) {
            mutex.withLock {
                val filtered = _rememberedControllers.value.filterNot { it.deviceId == deviceId }
                writeEncrypted(
                    rememberedFile,
                    SESSION_KEY_ALIAS,
                    json.encodeToString(RememberedControllersPayload(filtered)),
                )
                _rememberedControllers.value = filtered
                if (_session.value?.deviceId == deviceId) {
                    if (sessionFile.exists()) sessionFile.delete()
                    _session.value = null
                }
            }
        }
    }

    suspend fun clearSession() {
        withContext(Dispatchers.IO) {
            mutex.withLock {
                val activeId = _session.value?.deviceId
                if (sessionFile.exists()) {
                    sessionFile.delete()
                }
                _session.value = null
                if (activeId != null) {
                    val filtered = _rememberedControllers.value.filterNot { it.deviceId == activeId }
                    writeEncrypted(
                        rememberedFile,
                        SESSION_KEY_ALIAS,
                        json.encodeToString(RememberedControllersPayload(filtered)),
                    )
                    _rememberedControllers.value = filtered
                }
            }
        }
    }

    private fun upsertRememberedLocked(session: PersistedMobileSession) {
        val current = _rememberedControllers.value.toMutableList()
        current.removeAll { it.deviceId == session.deviceId }
        current.add(0, session)
        val trimmed = current.take(8)
        writeEncrypted(
            rememberedFile,
            SESSION_KEY_ALIAS,
            json.encodeToString(RememberedControllersPayload(trimmed)),
        )
        _rememberedControllers.value = trimmed
    }

    private fun writeEncrypted(targetFile: File, keyAlias: String, plaintextJson: String) {
        securityDir.mkdirs()
        val plaintext = plaintextJson.toByteArray(StandardCharsets.UTF_8)
        val payload = cryptoManager.encrypt(keyAlias, plaintext)
        val encoder = Base64.getEncoder()
        val envelope = EncryptedSessionEnvelope(
            ivBase64 = encoder.encodeToString(payload.iv),
            ciphertextBase64 = encoder.encodeToString(payload.ciphertext),
        )
        val tmpFile = File(securityDir, "${targetFile.name}.tmp")
        tmpFile.writeText(json.encodeToString(envelope), StandardCharsets.UTF_8)
        if (!tmpFile.renameTo(targetFile)) {
            targetFile.writeText(json.encodeToString(envelope), StandardCharsets.UTF_8)
            tmpFile.delete()
        }
    }

    private fun loadSessionFromDiskSafely(): PersistedMobileSession? {
        if (!sessionFile.exists()) return null
        return runCatching {
            val plaintext = decryptFile(sessionFile)
            json.decodeFromString<PersistedMobileSession>(plaintext)
        }.getOrNull()
    }

    private fun loadRememberedFromDiskSafely(): List<PersistedMobileSession> {
        if (!rememberedFile.exists()) return emptyList()
        return runCatching {
            val plaintext = decryptFile(rememberedFile)
            json.decodeFromString<RememberedControllersPayload>(plaintext).controllers
        }.getOrDefault(emptyList())
    }

    private fun decryptFile(file: File): String {
        val raw = file.readText(StandardCharsets.UTF_8)
        val envelope = json.decodeFromString<EncryptedSessionEnvelope>(raw)
        val decoder = Base64.getDecoder()
        val payload = KeystoreCryptoManager.EncryptedPayload(
            iv = decoder.decode(envelope.ivBase64),
            ciphertext = decoder.decode(envelope.ciphertextBase64),
        )
        val plaintext = cryptoManager.decrypt(SESSION_KEY_ALIAS, payload)
        return String(plaintext, StandardCharsets.UTF_8)
    }

    companion object {
        private const val SESSION_KEY_ALIAS = "photostudio_paired_session_v1"
        private const val SESSION_FILE_NAME = "paired_session.enc.json"
        private const val REMEMBERED_FILE_NAME = "remembered_controllers.enc.json"
    }
}
