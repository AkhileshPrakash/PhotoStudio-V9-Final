package com.photostudio.gallery.ui.vault

import android.content.ContentValues
import android.content.Context
import android.graphics.BitmapFactory
import android.os.Build
import android.os.Environment
import android.provider.MediaStore
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.asImageBitmap
import androidx.core.net.toUri
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.photostudio.core.media.GalleryRepository
import com.photostudio.core.media.MediaMutationResult
import com.photostudio.core.model.MediaItem
import com.photostudio.core.model.MediaType
import com.photostudio.core.model.PrivateUnlockRequest
import com.photostudio.core.model.RemoteMediaItem
import com.photostudio.core.network.MobileAuthSession
import com.photostudio.core.security.AppPreferences
import com.photostudio.core.security.AppPreferencesRepository
import com.photostudio.core.security.LocalVaultItem
import com.photostudio.core.security.PairedSessionStore
import com.photostudio.core.security.PcPrivateSessionState
import com.photostudio.core.security.PrivateVaultManager
import com.photostudio.gallery.sync.HttpDesktopApiClientAdapter
import dagger.hilt.android.lifecycle.HiltViewModel
import dagger.hilt.android.qualifiers.ApplicationContext
import java.io.File
import java.io.FileOutputStream
import javax.inject.Inject
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

data class PrivateVaultUiState(
    val isUnlocked: Boolean = false,
    val hasPinConfigured: Boolean = false,
    val isPairedToPc: Boolean = false,
    val vaultAutoLockSeconds: Int = 0,
    val localItems: List<LocalVaultItem> = emptyList(),
    val pcPrivateSession: PcPrivateSessionState? = null,
    val pcPrivateItems: List<RemoteMediaItem> = emptyList(),
    val activePreviewItem: LocalVaultItem? = null,
    val activePreviewBitmap: ImageBitmap? = null,
    val isLoadingPcPrivate: Boolean = false,
    val pendingConfirmation: MediaMutationResult.NeedsUserConfirmation? = null,
    val statusMessage: String? = null,
    val errorMessage: String? = null,
)

@HiltViewModel
class PrivateVaultViewModel @Inject constructor(
    @param:ApplicationContext private val context: Context,
    private val vaultManager: PrivateVaultManager,
    private val galleryRepository: GalleryRepository,
    private val sessionStore: PairedSessionStore,
    private val preferencesRepository: AppPreferencesRepository,
    private val apiAdapter: HttpDesktopApiClientAdapter,
) : ViewModel() {

    private val localState = MutableStateFlow(PrivateVaultUiState())

    val uiState: StateFlow<PrivateVaultUiState> = combine(
        localState,
        vaultManager.isUnlocked,
        vaultManager.hasPinConfigured,
        vaultManager.vaultItems,
        vaultManager.pcPrivateSession,
        sessionStore.session,
        preferencesRepository.preferences,
    ) { values ->
        val base = values[0] as PrivateVaultUiState
        val unlocked = values[1] as Boolean
        val hasPin = values[2] as Boolean
        @Suppress("UNCHECKED_CAST")
        val items = values[3] as List<LocalVaultItem>
        val pcSess = values[4] as PcPrivateSessionState?
        val paired = values[5]
        val prefs = values[6] as AppPreferences
        base.copy(
            isUnlocked = unlocked,
            hasPinConfigured = hasPin,
            localItems = items,
            pcPrivateSession = pcSess,
            isPairedToPc = paired != null,
            vaultAutoLockSeconds = prefs.vaultAutoLockSeconds,
        )
    }.stateIn(
        scope = viewModelScope,
        started = SharingStarted.WhileSubscribed(5_000),
        initialValue = PrivateVaultUiState(),
    )

    fun setupPin(pin: String) {
        viewModelScope.launch {
            if (vaultManager.setupPin(pin)) {
                localState.update { it.copy(statusMessage = "Private Vault PIN configured & unlocked.", errorMessage = null) }
            } else {
                localState.update { it.copy(errorMessage = "PIN must be at least 4 characters.") }
            }
        }
    }

    fun unlockWithPin(pin: String) {
        viewModelScope.launch {
            if (vaultManager.verifyPinAndUnlock(pin)) {
                localState.update { it.copy(statusMessage = "Vault unlocked.", errorMessage = null) }
            } else {
                localState.update { it.copy(errorMessage = "Incorrect Vault PIN.") }
            }
        }
    }

    fun changePin(currentPin: String, newPin: String) {
        viewModelScope.launch {
            if (vaultManager.changePin(currentPin, newPin)) {
                localState.update { it.copy(statusMessage = "Vault PIN updated successfully.", errorMessage = null) }
            } else {
                localState.update { it.copy(errorMessage = "Current PIN is wrong or new PIN is under 4 characters.") }
            }
        }
    }

    fun deleteVaultItemPermanently(item: LocalVaultItem) {
        viewModelScope.launch {
            vaultManager.removeVaultItem(item.id)
            localState.update {
                it.copy(
                    activePreviewItem = if (it.activePreviewItem?.id == item.id) null else it.activePreviewItem,
                    activePreviewBitmap = if (it.activePreviewItem?.id == item.id) null else it.activePreviewBitmap,
                    statusMessage = "Permanently deleted ${item.displayName} from Private Vault.",
                )
            }
        }
    }

    fun onBiometricSuccess() {
        viewModelScope.launch {
            vaultManager.unlockViaBiometric()
            localState.update { it.copy(statusMessage = "Unlocked via Biometric authentication.", errorMessage = null) }
        }
    }

    fun lockVault() {
        vaultManager.lockVault()
        localState.update {
            it.copy(
                activePreviewItem = null,
                activePreviewBitmap = null,
                pcPrivateItems = emptyList(),
                statusMessage = "Private Vault locked & memory cleared.",
            )
        }
    }

    fun lockItemsIntoVault(items: List<MediaItem>, removeOriginal: Boolean) {
        if (items.isEmpty()) return
        viewModelScope.launch {
            var imported = 0
            val deleteIds = mutableListOf<Long>()
            for (item in items) {
                val res = vaultManager.importFromUri(
                    sourceUri = item.contentUri.toUri(),
                    displayName = item.displayName,
                    mimeType = item.mimeType,
                    relativePath = item.relativePath,
                    isVideo = item.mediaType == MediaType.VIDEO,
                )
                if (res.isSuccess) {
                    imported++
                    item.id.toLongOrNull()?.let { deleteIds.add(it) }
                }
            }
            if (removeOriginal && deleteIds.isNotEmpty()) {
                when (val trashResult = galleryRepository.moveToTrash(deleteIds)) {
                    is MediaMutationResult.NeedsUserConfirmation -> {
                        localState.update {
                            it.copy(
                                pendingConfirmation = trashResult,
                                statusMessage = "Encrypted $imported item(s). Confirm moving original(s) to Trash.",
                            )
                        }
                        return@launch
                    }
                    is MediaMutationResult.Error -> {
                        localState.update {
                            it.copy(
                                statusMessage = "Encrypted $imported item(s); could not trash original(s): ${trashResult.message}",
                            )
                        }
                        return@launch
                    }
                    is MediaMutationResult.Success -> Unit
                }
            }
            localState.update {
                it.copy(
                    statusMessage = "Encrypted $imported item(s) into isolated Private Vault.",
                )
            }
        }
    }

    fun onConfirmationResult(approved: Boolean) {
        val pending = localState.value.pendingConfirmation ?: return
        localState.update { it.copy(pendingConfirmation = null) }
        if (!approved) return
        viewModelScope.launch {
            galleryRepository.confirmPendingOperation(
                operation = pending.operation,
                targetIds = pending.targetIds,
                pendingNewName = pending.pendingNewName,
            )
            localState.update {
                it.copy(statusMessage = "Moved original item(s) to Trash after vault encryption.")
            }
        }
    }

    fun openDecryptedPreview(item: LocalVaultItem) {
        if (item.isVideo) {
            localState.update { it.copy(statusMessage = "Export video temporarily to play or decrypt inside vault.") }
            return
        }
        viewModelScope.launch {
            vaultManager.decryptItemBytes(item.id)
                .onSuccess { bytes ->
                    val bmp = withContext(Dispatchers.Default) {
                        BitmapFactory.decodeByteArray(bytes, 0, bytes.size)?.asImageBitmap()
                    }
                    localState.update {
                        it.copy(
                            activePreviewItem = item,
                            activePreviewBitmap = bmp,
                        )
                    }
                }
                .onFailure { err ->
                    localState.update { it.copy(errorMessage = "Decrypt failed: ${err.message}") }
                }
        }
    }

    fun closeDecryptedPreview() {
        localState.update { it.copy(activePreviewItem = null, activePreviewBitmap = null) }
    }

    fun exportAndRemoveFromVault(item: LocalVaultItem) {
        viewModelScope.launch {
            val bytesResult = vaultManager.decryptItemBytes(item.id)
            bytesResult.onSuccess { bytes ->
                withContext(Dispatchers.IO) {
                    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                        val collection = if (item.isVideo) {
                            MediaStore.Video.Media.getContentUri(MediaStore.VOLUME_EXTERNAL_PRIMARY)
                        } else {
                            MediaStore.Images.Media.getContentUri(MediaStore.VOLUME_EXTERNAL_PRIMARY)
                        }
                        val values = ContentValues().apply {
                            put(MediaStore.MediaColumns.DISPLAY_NAME, item.displayName)
                            put(MediaStore.MediaColumns.MIME_TYPE, item.mimeType)
                            put(
                                MediaStore.MediaColumns.RELATIVE_PATH,
                                if (item.isVideo) "${Environment.DIRECTORY_MOVIES}/Restored" else "${Environment.DIRECTORY_PICTURES}/Restored",
                            )
                        }
                        val uri = context.contentResolver.insert(collection, values)
                        if (uri != null) {
                            context.contentResolver.openOutputStream(uri)?.use { it.write(bytes) }
                        }
                    } else {
                        val dir = File(
                            Environment.getExternalStoragePublicDirectory(
                                if (item.isVideo) Environment.DIRECTORY_MOVIES else Environment.DIRECTORY_PICTURES,
                            ),
                            "Restored",
                        ).apply { mkdirs() }
                        FileOutputStream(File(dir, item.displayName)).use { it.write(bytes) }
                    }
                }
                vaultManager.removeVaultItem(item.id)
                localState.update { it.copy(statusMessage = "Restored ${item.displayName} back to device gallery.") }
            }.onFailure { err ->
                localState.update { it.copy(errorMessage = err.message) }
            }
        }
    }

    fun unlockAndLoadPcPrivateLibrary(pin: String?) {
        val persisted = sessionStore.session.value ?: return
        val client = apiAdapter.clientFor(persisted)
        val session = MobileAuthSession(
            baseUrl = persisted.baseUrl,
            deviceId = persisted.deviceId,
            authToken = persisted.authToken,
            certSha256Prefix = persisted.normalizedCertPin,
            installationType = persisted.installationType,
        )
        viewModelScope.launch {
            localState.update { it.copy(isLoadingPcPrivate = true, errorMessage = null) }
            val unlockRes = client.unlockPrivateSession(
                session = session,
                request = PrivateUnlockRequest(pin = pin?.takeIf { it.isNotBlank() }),
                privateAuthorizedHeader = true,
            )
            unlockRes.onSuccess { unlock ->
                vaultManager.setPcPrivateSession(unlock.privateSession, unlock.expiresAt, unlock.ttlSeconds)
                val libRes = client.fetchPrivateLibrary(
                    session = session,
                    privateAuthorizedHeader = true,
                    privateSessionToken = unlock.privateSession,
                    limit = 50,
                    offset = 0,
                )
                libRes.onSuccess { page ->
                    localState.update {
                        it.copy(
                            isLoadingPcPrivate = false,
                            pcPrivateItems = page.items,
                            statusMessage = "PC Private Session active (${page.items.size} items, TTL ${unlock.ttlSeconds}s).",
                        )
                    }
                }.onFailure { err ->
                    localState.update {
                        it.copy(
                            isLoadingPcPrivate = false,
                            errorMessage = "PC Private Library blocked: ${err.message}",
                        )
                    }
                }
            }.onFailure { err ->
                localState.update {
                    it.copy(
                        isLoadingPcPrivate = false,
                        errorMessage = "PC Private Unlock denied (requires PC private_authorized=1): ${err.message}",
                    )
                }
            }
        }
    }

    fun consumeMessages() {
        localState.update { it.copy(statusMessage = null, errorMessage = null) }
    }
}
