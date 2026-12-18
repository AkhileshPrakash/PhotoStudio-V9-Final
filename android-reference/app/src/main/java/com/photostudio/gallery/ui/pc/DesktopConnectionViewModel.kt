package com.photostudio.gallery.ui.pc

import android.content.ContentValues
import android.content.Context
import android.media.MediaScannerConnection
import android.os.Build
import android.os.Environment
import android.provider.MediaStore
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.photostudio.core.media.AndroidCapabilityProvider
import com.photostudio.core.model.AlbumItemsMutationRequest
import com.photostudio.core.model.CapabilitiesResponse
import com.photostudio.core.model.ContractVersion
import com.photostudio.core.model.ControllerInfoResponse
import com.photostudio.core.model.CreateOrRenameAlbumRequest
import com.photostudio.core.model.CreateTaskRequest
import com.photostudio.core.model.DiagnosticsResponse
import com.photostudio.core.model.HealthResponse
import com.photostudio.core.model.InstallationType
import com.photostudio.core.model.MediaExifMetadata
import com.photostudio.core.model.MediaHealthResponse
import com.photostudio.core.model.MediaItem
import com.photostudio.core.model.MediaMoveRequest
import com.photostudio.core.model.MediaSourceType
import com.photostudio.core.model.MediaType
import com.photostudio.core.model.PairRequest
import com.photostudio.core.model.RemoteAlbumDto
import com.photostudio.core.model.RemoteFolderDto
import com.photostudio.core.model.RemoteMediaItem
import com.photostudio.core.model.RemoteTaskDto
import com.photostudio.core.model.ReportSummaryResponse
import com.photostudio.core.model.StorageSummaryResponse
import com.photostudio.core.model.TaskActionRequest
import com.photostudio.core.model.TrashMutationRequest
import com.photostudio.core.model.UdpDiscoveryResponse
import com.photostudio.core.model.V2pExtractRequest
import com.photostudio.core.model.V2pFramePreviewRequest
import com.photostudio.core.model.V2pFramePreviewResponse
import com.photostudio.core.model.V2pInspectRequest
import com.photostudio.core.model.V2pInspectResponse
import com.photostudio.core.model.V2pTaskDto
import com.photostudio.core.model.WolRequest
import com.photostudio.core.model.WorkerStatusDto
import com.photostudio.core.network.ContractMockDesktopApiClient
import com.photostudio.core.network.ContractUrls
import com.photostudio.core.network.DesktopApiClient
import com.photostudio.core.network.DiscoveryManager
import com.photostudio.core.network.HttpDesktopApiClient
import com.photostudio.core.network.LanNetworkMonitor
import com.photostudio.core.network.LanNetworkStatus
import com.photostudio.core.network.MobileAuthSession
import com.photostudio.core.network.OkHttpClientFactory
import com.photostudio.core.network.PinnedOkHttpRegistry
import com.photostudio.core.security.AppPreferencesRepository
import com.photostudio.core.security.PairedSessionStore
import com.photostudio.core.security.PersistedMobileSession
import com.photostudio.core.security.ProfileEnvironmentDetector
import com.photostudio.gallery.BuildConfig
import com.photostudio.gallery.sync.LiveEventCoordinator
import dagger.hilt.android.lifecycle.HiltViewModel
import dagger.hilt.android.qualifiers.ApplicationContext
import java.io.File
import java.io.FileOutputStream
import java.security.cert.CertificateException
import javax.inject.Inject
import javax.net.ssl.SSLHandshakeException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import okhttp3.Call

enum class RemoteMediaFilter {
    ALL,
    PHOTOS,
    VIDEOS,
    FAVOURITES,
}

data class DesktopConnectionUiState(
    val pairedSession: PersistedMobileSession? = null,
    val rememberedControllers: List<PersistedMobileSession> = emptyList(),
    val autoReconnectEnabled: Boolean = true,
    val isConnected: Boolean = false,
    val isMockMode: Boolean = false,
    val isPairing: Boolean = false,
    val isRefreshing: Boolean = false,
    val isDiscovering: Boolean = false,
    val isReconnecting: Boolean = false,
    val lanStatus: LanNetworkStatus = LanNetworkStatus(
        isConnected = false,
        isWifiOrEthernet = false,
        isUnmetered = false,
        isCellularOnly = false,
    ),
    val discoveredServers: List<UdpDiscoveryResponse> = emptyList(),
    val health: HealthResponse? = null,
    val capabilities: CapabilitiesResponse? = null,
    val controllerInfo: ControllerInfoResponse? = null,
    val storageSummary: StorageSummaryResponse? = null,
    val remoteMediaItems: List<RemoteMediaItem> = emptyList(),
    val rawRemoteFetchedCount: Int = 0,
    val remoteTotalCount: Int = 0,
    val hasMoreRemoteMedia: Boolean = false,
    val isLoadingRemoteMedia: Boolean = false,
    val remoteFilter: RemoteMediaFilter = RemoteMediaFilter.ALL,
    val remoteSearchQuery: String = "",
    val selectedRemoteFolderPath: String? = null,
    val selectedRemoteAlbumId: Long? = null,
    val selectedRemoteAlbumName: String? = null,
    val remoteFolders: List<RemoteFolderDto> = emptyList(),
    val remoteAlbums: List<RemoteAlbumDto> = emptyList(),
    val tasks: List<RemoteTaskDto> = emptyList(),
    val workers: List<WorkerStatusDto> = emptyList(),
    val diagnostics: DiagnosticsResponse? = null,
    val mediaHealth: MediaHealthResponse? = null,
    val reportSummary: ReportSummaryResponse? = null,
    val remoteTrashItems: List<RemoteMediaItem> = emptyList(),
    val activeDownloadLabel: String? = null,
    val remoteExifMetadata: MediaExifMetadata? = null,
    val isRunningConnectionDiagnostics: Boolean = false,
    val connectionDiagnosticsReport: String? = null,
    val onlineTaskManagerEnabled: Boolean = false,
    val onlineTaskManagerUrl: String = "",
    val isProbingOnlineTaskManager: Boolean = false,
    val onlineTaskManagerStatus: String? = null,
    val v2pSheetOpen: Boolean = false,
    val v2pTargetItem: RemoteMediaItem? = null,
    val v2pInspect: V2pInspectResponse? = null,
    val v2pPreview: V2pFramePreviewResponse? = null,
    val v2pTasks: List<V2pTaskDto> = emptyList(),
    val isV2pBusy: Boolean = false,
    val statusMessage: String? = null,
    val errorMessage: String? = null,
) {
    val activeBaseUrl: String?
        get() = pairedSession?.baseUrl

    val isLegacyPinMigrationRequired: Boolean
        get() = pairedSession?.requiresLegacyPinMigration == true

    val isManuallyDisconnected: Boolean
        get() = pairedSession?.manuallyDisconnected == true
}

@HiltViewModel
class DesktopConnectionViewModel @Inject constructor(
    @param:ApplicationContext private val context: Context,
    private val sessionStore: PairedSessionStore,
    private val preferencesRepository: AppPreferencesRepository,
    private val discoveryManager: DiscoveryManager,
    private val httpClient: HttpDesktopApiClient,
    private val mockClient: ContractMockDesktopApiClient,
    private val pinnedRegistry: PinnedOkHttpRegistry,
    private val okHttpClientFactory: OkHttpClientFactory,
    private val lanNetworkMonitor: LanNetworkMonitor,
    private val liveEventCoordinator: LiveEventCoordinator,
    profileDetector: ProfileEnvironmentDetector,
    capabilityProvider: AndroidCapabilityProvider,
) : ViewModel() {

    private val deviceCaps = capabilityProvider.inspect(profileDetector.detectIsolationMode())
    private val installationType = if (deviceCaps.isIsolatedProfile) {
        InstallationType.SECURE_FOLDER
    } else {
        InstallationType.NORMAL
    }

    val callFactory: Call.Factory = pinnedRegistry

    private val localState = MutableStateFlow(
        DesktopConnectionUiState(lanStatus = lanNetworkMonitor.currentStatus()),
    )
    private var autoReconnectJob: Job? = null

    val uiState: StateFlow<DesktopConnectionUiState> = combine(
        localState,
        sessionStore.session,
        sessionStore.rememberedControllers,
        preferencesRepository.preferences,
        discoveryManager.discoveredServers,
        discoveryManager.isDiscovering,
    ) { values ->
        val state = values[0] as DesktopConnectionUiState
        val persistedSession = values[1] as PersistedMobileSession?
        @Suppress("UNCHECKED_CAST")
        val remembered = values[2] as List<PersistedMobileSession>
        val prefs = values[3] as com.photostudio.core.security.AppPreferences
        @Suppress("UNCHECKED_CAST")
        val discovered = values[4] as List<UdpDiscoveryResponse>
        val isDiscovering = values[5] as Boolean

        state.copy(
            pairedSession = persistedSession,
            rememberedControllers = remembered,
            autoReconnectEnabled = prefs.autoReconnectEnabled,
            isMockMode = persistedSession?.isMockSession == true || prefs.contractMockModeEnabled,
            discoveredServers = discovered,
            isDiscovering = isDiscovering,
            onlineTaskManagerEnabled = prefs.onlineTaskManagerEnabled,
            onlineTaskManagerUrl = prefs.onlineTaskManagerUrl,
        )
    }.stateIn(
        scope = viewModelScope,
        started = SharingStarted.WhileSubscribed(5_000),
        initialValue = localState.value,
    )

    init {
        viewModelScope.launch {
            sessionStore.session.collect { persisted ->
                pinnedRegistry.activeSession = persisted
                    ?.takeIf { it.isMockSession || it.hasVerifiedFullSha256Pin }
                    ?.toAuthSession()
                if (
                    persisted != null &&
                    !persisted.isMockSession &&
                    !persisted.manuallyDisconnected &&
                    persisted.hasVerifiedFullSha256Pin
                ) {
                    liveEventCoordinator.startIfEligible()
                    val lan = lanNetworkMonitor.currentStatus()
                    localState.update { it.copy(lanStatus = lan) }
                    if (lan.isWifiOrEthernet) {
                        maybeTriggerAutoReconnect(lan)
                    }
                } else {
                    liveEventCoordinator.stop()
                }
            }
        }
        viewModelScope.launch {
            liveEventCoordinator.events.collect { event ->
                if (event.eventType.contains("task") || event.eventType.contains("worker")) {
                    refreshOperationsTelemetry()
                } else if (event.eventType.contains("library") || event.eventType.contains("album")) {
                    loadRemoteLibrary(reset = true)
                }
            }
        }
        viewModelScope.launch {
            lanNetworkMonitor.observeLanStatus()
                .distinctUntilChanged()
                .collect { lan ->
                    localState.update { it.copy(lanStatus = lan) }
                    if (lan.isWifiOrEthernet) {
                        maybeTriggerAutoReconnect(lan)
                    } else {
                        autoReconnectJob?.cancel()
                        liveEventCoordinator.stop()
                        localState.update { it.copy(isConnected = false, isReconnecting = false) }
                    }
                }
        }
    }

    fun refreshLanStatus() {
        val lan = lanNetworkMonitor.currentStatus()
        localState.update { it.copy(lanStatus = lan) }
        if (lan.isWifiOrEthernet) {
            maybeTriggerAutoReconnect(lan)
        }
    }

    private fun maybeTriggerAutoReconnect(lan: LanNetworkStatus) {
        viewModelScope.launch {
            val prefs = preferencesRepository.preferences.first()
            val existing = sessionStore.session.value ?: return@launch
            if (!prefs.autoReconnectEnabled || existing.manuallyDisconnected) return@launch
            if (!existing.isMockSession && !existing.hasVerifiedFullSha256Pin) {
                localState.update {
                    it.copy(
                        isConnected = false,
                        errorMessage = "Security upgrade required: verify the full 64-character SHA-256 fingerprint or re-pair.",
                    )
                }
                return@launch
            }
            if (existing.isMockSession) {
                reconnectAndRefresh()
                return@launch
            }
            if (
                existing.approvedLanSignature != null &&
                lan.lanSignature != null &&
                existing.approvedLanSignature != lan.lanSignature
            ) {
                localState.update {
                    it.copy(
                        isConnected = false,
                        statusMessage = "On a different Wi-Fi network; auto-reconnect paused for safety. Tap Reconnect if trusted.",
                    )
                }
                return@launch
            }
            if (!localState.value.isConnected && autoReconnectJob?.isActive != true) {
                startBoundedAutoReconnect(existing, lan)
            }
        }
    }

    private fun startBoundedAutoReconnect(
        persisted: PersistedMobileSession,
        lan: LanNetworkStatus,
    ) {
        autoReconnectJob?.cancel()
        autoReconnectJob = viewModelScope.launch {
            localState.update { it.copy(isReconnecting = true, errorMessage = null) }
            try {
                for (backoffMs in RECONNECT_BACKOFF_MS) {
                    val latestSession = sessionStore.session.value ?: return@launch
                    if (latestSession.manuallyDisconnected || !lanNetworkMonitor.currentStatus().isWifiOrEthernet) {
                        return@launch
                    }
                    if (reconnectSessionOnce(latestSession, allowIpDiscovery = false, lanSignature = lan.lanSignature)) {
                        return@launch
                    }
                    delay(backoffMs)
                }
                val latestSession = sessionStore.session.value ?: return@launch
                if (!latestSession.manuallyDisconnected && lanNetworkMonitor.currentStatus().isWifiOrEthernet) {
                    reconnectSessionOnce(latestSession, allowIpDiscovery = true, lanSignature = lan.lanSignature)
                }
            } finally {
                localState.update { it.copy(isReconnecting = false) }
            }
        }
    }

    fun startManualDiscovery() {
        val lan = lanNetworkMonitor.currentStatus()
        localState.update { it.copy(lanStatus = lan, errorMessage = null) }
        if (!lan.isWifiOrEthernet) {
            localState.update {
                it.copy(errorMessage = "Connect to local Wi-Fi before scanning LAN for PhotoStudio desktop.")
            }
            return
        }
        discoveryManager.startManualDiscovery()
    }

    fun setAutoReconnect(enabled: Boolean) {
        viewModelScope.launch {
            preferencesRepository.setAutoReconnectEnabled(enabled)
        }
    }

    fun pairFromQrPayload(rawQrText: String) {
        val parsed = pinnedRegistry.parseQrPairingPayload(rawQrText)
        parsed.onSuccess { payload ->
            val cleanHost = payload.host.trim()
            val cleanCode = payload.code.trim()
            val isLoopback = PinnedOkHttpRegistry.isLoopbackHost(cleanHost)
            val scheme = if (isLoopback) "http" else "https"
            val baseUrl = "$scheme://$cleanHost:${payload.port}"
            val qrPin = OkHttpClientFactory.normalizeFingerprint(payload.effectiveCertPin())

            viewModelScope.launch {
                localState.update { it.copy(isPairing = true, errorMessage = null, statusMessage = null) }
                val verifiedFullSha256 = httpClient.verifyQrAndCaptureFingerprint(baseUrl, qrPin.ifBlank { null })
                verifiedFullSha256.onSuccess { fullSha256 ->
                    completePairingWithVerifiedPin(
                        host = cleanHost,
                        port = payload.port,
                        code = cleanCode,
                        fullSha256 = fullSha256,
                        serverName = payload.service.ifBlank { cleanHost },
                        useLoopbackHttp = isLoopback,
                    )
                }.onFailure { err ->
                    localState.update {
                        it.copy(
                            isPairing = false,
                            errorMessage = "QR TLS verification failed for $baseUrl: ${err.message}",
                        )
                    }
                }
            }
        }.onFailure { err ->
            localState.update {
                it.copy(errorMessage = "Invalid PhotoStudio QR payload: ${err.message}")
            }
        }
    }

    fun pairWithController(
        host: String,
        port: Int,
        code: String,
        certSha256: String,
        serverName: String = host,
        useLoopbackHttp: Boolean = false,
    ) {
        val cleanHost = host.trim()
        val cleanCode = code.trim()
        val cleanPin = OkHttpClientFactory.normalizeFingerprint(certSha256)
        if (cleanHost.isBlank() || cleanCode.isBlank()) {
            localState.update { it.copy(errorMessage = "Host IP and pairing code are required.") }
            return
        }
        if (!useLoopbackHttp && !OkHttpClientFactory.isValidFullSha256(cleanPin)) {
            localState.update {
                it.copy(errorMessage = "Full 64-character SHA-256 certificate fingerprint is required (not a short prefix or discovery value).")
            }
            return
        }

        viewModelScope.launch {
            localState.update { it.copy(isPairing = true, errorMessage = null, statusMessage = null) }
            completePairingWithVerifiedPin(
                host = cleanHost,
                port = port,
                code = cleanCode,
                fullSha256 = cleanPin,
                serverName = serverName,
                useLoopbackHttp = useLoopbackHttp,
            )
        }
    }

    private suspend fun completePairingWithVerifiedPin(
        host: String,
        port: Int,
        code: String,
        fullSha256: String,
        serverName: String,
        useLoopbackHttp: Boolean,
    ) {
        val scheme = if (useLoopbackHttp && PinnedOkHttpRegistry.isLoopbackHost(host)) "http" else "https"
        val baseUrl = "$scheme://$host:$port"
        val installId = preferencesRepository.ensureInstallationId()
        val healthResult = httpClient.checkHealth(baseUrl, fullSha256.ifBlank { null })
        if (healthResult.isFailure) {
            localState.update {
                it.copy(
                    isPairing = false,
                    errorMessage = "TLS/Health check failed for $baseUrl: ${healthResult.exceptionOrNull()?.message}",
                )
            }
            return
        }

        val req = PairRequest(
            code = code,
            deviceName = "${deviceCaps.deviceManufacturer} ${deviceCaps.deviceModel}".trim(),
            deviceModel = deviceCaps.deviceModel,
            osVersion = "Android ${deviceCaps.androidRelease}",
            installationId = installId,
            installationType = installationType.wireValue,
            apkVersion = BuildConfig.VERSION_NAME,
        )

        val pairResult = httpClient.pair(baseUrl, req, fullSha256.ifBlank { null })
        pairResult.onSuccess { resp ->
            val lanSignature = lanNetworkMonitor.currentStatus().lanSignature
            val now = System.currentTimeMillis()
            val persisted = PersistedMobileSession(
                baseUrl = baseUrl,
                host = host,
                port = port,
                serverName = serverName.ifBlank { host },
                deviceId = resp.deviceId,
                authToken = resp.authToken,
                certSha256Prefix = fullSha256,
                installationId = installId,
                installationType = installationType,
                backupDestDir = resp.backupDestDir,
                approvalStatus = resp.approvalStatus,
                permissions = resp.permissions,
                controllerVersion = resp.controllerVersion,
                pairedEpochMs = now,
                isMockSession = false,
                manuallyDisconnected = false,
                approvedLanSignature = lanSignature,
                lastSuccessfulEpochMs = now,
            )
            preferencesRepository.setContractMockModeEnabled(false)
            sessionStore.saveSession(persisted)
            pinnedRegistry.activeSession = persisted.toAuthSession()
            localState.update {
                it.copy(
                    isPairing = false,
                    isConnected = true,
                    health = healthResult.getOrNull(),
                    statusMessage = "Paired (${resp.approvalStatus}) with verified 64-char SHA-256 pin.",
                )
            }
            reconnectAndRefresh()
        }.onFailure { err ->
            localState.update {
                it.copy(
                    isPairing = false,
                    errorMessage = "Pairing rejected: ${err.message}",
                )
            }
        }
    }

    fun upgradeLegacySessionPin(fullSha256Input: String) {
        val persisted = sessionStore.session.value ?: return
        val normalized = OkHttpClientFactory.normalizeFingerprint(fullSha256Input)
        if (!OkHttpClientFactory.isValidFullSha256(normalized)) {
            localState.update {
                it.copy(errorMessage = "Enter the complete 64-character hexadecimal SHA-256 fingerprint.")
            }
            return
        }
        val legacyPrefix = persisted.normalizedCertPin
        if (legacyPrefix.isNotBlank() && !normalized.startsWith(legacyPrefix)) {
            localState.update {
                it.copy(errorMessage = "64-character SHA-256 does not match existing legacy prefix ($legacyPrefix). Re-pair instead.")
            }
            return
        }

        viewModelScope.launch {
            localState.update { it.copy(isRefreshing = true, errorMessage = null) }
            val health = httpClient.checkHealth(persisted.baseUrl, normalized)
            if (health.isFailure && isCertificateMismatch(health.exceptionOrNull())) {
                localState.update {
                    it.copy(
                        isRefreshing = false,
                        errorMessage = "Fingerprint rejected by controller TLS handshake. Re-pair with updated controller QR.",
                    )
                }
                return@launch
            }
            val upgraded = sessionStore.upgradeSessionCertFingerprint(normalized)
            if (upgraded) {
                localState.update {
                    it.copy(
                        isRefreshing = false,
                        statusMessage = "Upgraded controller trust to full 64-character SHA-256 fingerprint.",
                    )
                }
                reconnectAndRefresh()
            } else {
                localState.update {
                    it.copy(isRefreshing = false, errorMessage = "Unable to upgrade certificate pin.")
                }
            }
        }
    }

    fun disconnectManually() {
        autoReconnectJob?.cancel()
        liveEventCoordinator.stop()
        viewModelScope.launch {
            sessionStore.setManuallyDisconnected(true)
            localState.update {
                it.copy(
                    isConnected = false,
                    isReconnecting = false,
                    statusMessage = "Disconnected from controller. Auto-reconnect paused until you tap Reconnect.",
                )
            }
        }
    }

    fun switchRememberedController(deviceId: String) {
        viewModelScope.launch {
            if (sessionStore.switchActiveController(deviceId)) {
                localState.update { it.copy(statusMessage = "Switched controller; reconnecting…", errorMessage = null) }
                reconnectAndRefresh()
            }
        }
    }

    fun forgetRememberedController(deviceId: String) {
        viewModelScope.launch {
            sessionStore.forgetRememberedController(deviceId)
            localState.update { it.copy(statusMessage = "Removed remembered controller.") }
        }
    }

    fun activateContractMockMode() {
        viewModelScope.launch {
            localState.update { it.copy(isPairing = true, errorMessage = null) }
            val installId = preferencesRepository.ensureInstallationId()
            val req = PairRequest(
                code = "MOB-123456",
                deviceName = "${deviceCaps.deviceManufacturer} ${deviceCaps.deviceModel}".trim(),
                deviceModel = deviceCaps.deviceModel,
                osVersion = "Android ${deviceCaps.androidRelease}",
                installationId = installId,
                installationType = installationType.wireValue,
                apkVersion = BuildConfig.VERSION_NAME,
            )
            val pairResp = mockClient.pair(ContractVersion.MOCK_SERVER_URL, req).getOrThrow()
            val persisted = PersistedMobileSession(
                baseUrl = ContractVersion.MOCK_SERVER_URL,
                host = "127.0.0.1",
                port = 18765,
                serverName = "Contract Mock Fixtures",
                deviceId = pairResp.deviceId,
                authToken = pairResp.authToken,
                certSha256Prefix = "0".repeat(64),
                installationId = installId,
                installationType = installationType,
                backupDestDir = pairResp.backupDestDir,
                approvalStatus = pairResp.approvalStatus,
                permissions = pairResp.permissions,
                controllerVersion = "mock-only",
                pairedEpochMs = System.currentTimeMillis(),
                isMockSession = true,
            )
            preferencesRepository.setContractMockModeEnabled(true)
            sessionStore.saveSession(persisted)
            pinnedRegistry.activeSession = persisted.toAuthSession()
            localState.update {
                it.copy(
                    isPairing = false,
                    isConnected = true,
                    statusMessage = "Developer Mock Mode active (fixtures only — not live PC).",
                )
            }
            reconnectAndRefresh()
        }
    }

    fun reconnectAndRefresh() {
        val persisted = sessionStore.session.value ?: return
        viewModelScope.launch {
            val lan = lanNetworkMonitor.currentStatus()
            localState.update {
                it.copy(
                    isRefreshing = true,
                    errorMessage = null,
                    lanStatus = lan,
                )
            }
            if (!persisted.isMockSession && !persisted.hasVerifiedFullSha256Pin) {
                localState.update {
                    it.copy(
                        isRefreshing = false,
                        isConnected = false,
                        errorMessage = "Legacy prefix-only trust blocked. Upgrade to full 64-character SHA-256 fingerprint or re-pair.",
                    )
                }
                return@launch
            }
            sessionStore.setManuallyDisconnected(false, lanSignature = lan.lanSignature)
            val refreshed = sessionStore.session.value ?: persisted
            val ok = reconnectSessionOnce(refreshed, allowIpDiscovery = !refreshed.isMockSession, lanSignature = lan.lanSignature)
            if (ok) {
                liveEventCoordinator.startIfEligible()
            }
            localState.update { it.copy(isRefreshing = false) }
        }
    }

    private suspend fun reconnectSessionOnce(
        persisted: PersistedMobileSession,
        allowIpDiscovery: Boolean,
        lanSignature: String?,
    ): Boolean {
        val client = clientFor(persisted)
        var targetSession = persisted
        var healthRes = client.checkHealth(targetSession.baseUrl, targetSession.normalizedCertPin.ifBlank { null })

        if (healthRes.isFailure) {
            val firstError = healthRes.exceptionOrNull()
            if (isCertificateMismatch(firstError)) {
                localState.update {
                    it.copy(
                        isConnected = false,
                        errorMessage = "Controller TLS certificate mismatch against pinned 64-char SHA-256. Possible certificate rotation — verify or re-pair.",
                    )
                }
                return false
            }

            if (allowIpDiscovery && !persisted.isMockSession && lanNetworkMonitor.currentStatus().isWifiOrEthernet) {
                val discovered = discoveryManager.discoverOnce(2_200L)
                var recoveredSession: PersistedMobileSession? = null
                var rejectedChangedCert = false
                for (candidate in discovered) {
                    val candidateUrl = "https://${candidate.ip}:${candidate.port}"
                    val probe = httpClient.checkHealth(candidateUrl, persisted.normalizedCertPin)
                    if (probe.isSuccess) {
                        sessionStore.updateHostAndPort(
                            newHost = candidate.ip,
                            newPort = candidate.port,
                            newBaseUrl = candidateUrl,
                            lanSignature = lanSignature,
                        )
                        recoveredSession = sessionStore.session.value
                        healthRes = probe
                        break
                    } else if (isCertificateMismatch(probe.exceptionOrNull())) {
                        rejectedChangedCert = true
                    }
                }
                if (recoveredSession != null) {
                    targetSession = recoveredSession
                    localState.update {
                        it.copy(statusMessage = "Controller IP updated to ${targetSession.host}:${targetSession.port} (verified pinned cert).")
                    }
                } else {
                    localState.update {
                        it.copy(
                            isConnected = false,
                            errorMessage = when {
                                rejectedChangedCert ->
                                    "Discovered controller rejected: TLS certificate did not match pinned 64-char SHA-256 fingerprint."
                                targetSession.host == "127.0.0.1" || targetSession.host.equals("localhost", ignoreCase = true) ->
                                    "Saved controller (${targetSession.host}:${targetSession.port}) is loopback-only. Unpair and pair over Wi-Fi using Scan LAN (UDP 8766) or QR."
                                else ->
                                    "Controller unreachable at ${targetSession.host}:${targetSession.port}: ${firstError?.message}"
                            },
                        )
                    }
                    return false
                }
            } else {
                localState.update {
                    it.copy(
                        isConnected = false,
                        errorMessage = if (targetSession.host == "127.0.0.1" || targetSession.host.equals("localhost", ignoreCase = true)) {
                            "Saved controller (${targetSession.host}:${targetSession.port}) is loopback-only. Unpair and pair over Wi-Fi using Scan LAN (UDP 8766) or QR."
                        } else {
                            "Controller unreachable at ${targetSession.host}:${targetSession.port}: ${firstError?.message}"
                        },
                    )
                }
                return false
            }
        }

        val authSession = targetSession.toAuthSession()
        val capsRes = client.fetchCapabilities(authSession)
        val infoRes = client.fetchControllerInfo(authSession)
        val storageRes = client.fetchStorage(authSession)
        val foldersRes = client.fetchFolders(authSession)
        val albumsRes = client.fetchAlbums(authSession)

        localState.update {
            it.copy(
                isConnected = true,
                health = healthRes.getOrNull(),
                capabilities = capsRes.getOrNull(),
                controllerInfo = infoRes.getOrNull(),
                storageSummary = storageRes.getOrNull(),
                remoteFolders = foldersRes.getOrNull()?.folders.orEmpty(),
                remoteAlbums = albumsRes.getOrNull()?.albums.orEmpty(),
            )
        }
        refreshOperationsTelemetry()
        loadRemoteLibrary(reset = true)
        return true
    }

    private fun isCertificateMismatch(throwable: Throwable?): Boolean {
        var cur: Throwable? = throwable
        while (cur != null) {
            if (cur is CertificateException || cur is SSLHandshakeException) return true
            if (cur.message?.contains("SHA-256", ignoreCase = true) == true) return true
            cur = cur.cause
        }
        return false
    }

    fun refreshOperationsTelemetry() {
        val persisted = sessionStore.session.value ?: return
        val session = persisted.toAuthSession()
        val client = clientFor(persisted)
        viewModelScope.launch {
            val tasksRes = client.fetchTasks(session)
            val workersRes = client.fetchWorkers(session)
            val diagRes = client.fetchDiagnostics(session)
            val healthRes = client.fetchMediaHealth(session)
            val trashRes = client.fetchRemoteTrash(session)
            val reportRes = client.fetchReportSummary(session)

            localState.update {
                it.copy(
                    tasks = tasksRes.getOrNull()?.tasks.orEmpty(),
                    workers = workersRes.getOrNull()?.workers.orEmpty(),
                    diagnostics = diagRes.getOrNull(),
                    mediaHealth = healthRes.getOrNull(),
                    remoteTrashItems = trashRes.getOrNull()?.items.orEmpty(),
                    reportSummary = reportRes.getOrNull(),
                )
            }
        }
    }

    fun createAiTask(stage: String, scanScope: String, workerId: String?) {
        val persisted = sessionStore.session.value ?: return
        val client = clientFor(persisted)
        viewModelScope.launch {
            client.createTask(
                persisted.toAuthSession(),
                CreateTaskRequest(stage = stage, scanScope = scanScope, workerId = workerId),
            ).onSuccess { task ->
                localState.update { it.copy(statusMessage = "Started task ${task.taskId} (${task.state}).") }
                refreshOperationsTelemetry()
            }.onFailure { err ->
                localState.update { it.copy(errorMessage = "Task start failed: ${err.message}") }
            }
        }
    }

    fun performTaskAction(taskId: String, action: String) {
        val persisted = sessionStore.session.value ?: return
        val client = clientFor(persisted)
        viewModelScope.launch {
            client.performTaskAction(persisted.toAuthSession(), taskId, TaskActionRequest(action))
                .onSuccess {
                    localState.update { it.copy(statusMessage = "Task $taskId -> $action") }
                    refreshOperationsTelemetry()
                }
                .onFailure { err ->
                    localState.update { it.copy(errorMessage = err.message) }
                }
        }
    }

    fun sendWorkerWol(workerId: String) {
        val persisted = sessionStore.session.value ?: return
        val client = clientFor(persisted)
        viewModelScope.launch {
            client.sendWorkerWol(persisted.toAuthSession(), WolRequest(workerId = workerId))
                .onSuccess {
                    localState.update { it.copy(statusMessage = "Wake-on-LAN packet sent to $workerId.") }
                }
                .onFailure { err ->
                    localState.update { it.copy(errorMessage = "WoL failed: ${err.message}") }
                }
        }
    }

    fun moveRemoteMediaToTrash(mediaIds: List<Long>) {
        val persisted = sessionStore.session.value ?: return
        val client = clientFor(persisted)
        viewModelScope.launch {
            client.moveRemoteToTrash(persisted.toAuthSession(), TrashMutationRequest(mediaIds))
                .onSuccess {
                    localState.update { it.copy(statusMessage = "Moved ${mediaIds.size} PC items to Trash.") }
                    refreshOperationsTelemetry()
                    loadRemoteLibrary(reset = true)
                }
                .onFailure { err ->
                    localState.update { it.copy(errorMessage = err.message) }
                }
        }
    }

    fun restoreRemoteFromTrash(mediaIds: List<Long>) {
        val persisted = sessionStore.session.value ?: return
        val client = clientFor(persisted)
        viewModelScope.launch {
            client.restoreRemoteFromTrash(persisted.toAuthSession(), TrashMutationRequest(mediaIds))
                .onSuccess {
                    localState.update { it.copy(statusMessage = "Restored ${mediaIds.size} PC items from Trash.") }
                    refreshOperationsTelemetry()
                    loadRemoteLibrary(reset = true)
                }
                .onFailure { err ->
                    localState.update { it.copy(errorMessage = err.message) }
                }
        }
    }

    fun mutateRemoteAlbumItems(albumId: Long, action: String, mediaIds: List<Long>) {
        val persisted = sessionStore.session.value ?: return
        val client = clientFor(persisted)
        viewModelScope.launch {
            client.mutateAlbumItems(
                persisted.toAuthSession(),
                AlbumItemsMutationRequest(albumId = albumId, action = action, mediaIds = mediaIds),
            ).onSuccess { resp ->
                localState.update { it.copy(statusMessage = "Album #${resp.albumId} updated (${resp.itemCount} items).") }
                reconnectAndRefresh()
            }.onFailure { err ->
                localState.update { it.copy(errorMessage = err.message) }
            }
        }
    }

    fun moveRemoteMediaToFolder(mediaIds: List<Long>, targetFolder: String) {
        val persisted = sessionStore.session.value ?: return
        val client = clientFor(persisted)
        viewModelScope.launch {
            client.moveRemoteMedia(
                persisted.toAuthSession(),
                MediaMoveRequest(mediaIds = mediaIds, targetFolder = targetFolder),
            ).onSuccess { resp ->
                localState.update { it.copy(statusMessage = "Moved ${resp.moved} items to ${resp.targetFolder}.") }
                loadRemoteLibrary(reset = true)
            }.onFailure { err ->
                localState.update { it.copy(errorMessage = err.message) }
            }
        }
    }

    fun renewAuthToken() {
        val persisted = sessionStore.session.value ?: return
        val client = clientFor(persisted)
        viewModelScope.launch {
            localState.update { it.copy(isRefreshing = true, errorMessage = null) }
            client.renewToken(persisted.toAuthSession())
                .onSuccess { renewed ->
                    sessionStore.updateToken(renewed.authToken)
                    localState.update {
                        it.copy(isRefreshing = false, statusMessage = "Session token rotated cleanly.")
                    }
                }
                .onFailure { err ->
                    localState.update {
                        it.copy(isRefreshing = false, errorMessage = "Token rotation failed: ${err.message}")
                    }
                }
        }
    }

    fun revokeAndUnpair() {
        val persisted = sessionStore.session.value ?: return
        val client = clientFor(persisted)
        viewModelScope.launch {
            autoReconnectJob?.cancel()
            runCatching { client.revokeSession(persisted.toAuthSession()) }
            liveEventCoordinator.stop()
            preferencesRepository.setContractMockModeEnabled(false)
            sessionStore.clearSession()
            pinnedRegistry.activeSession = null
            localState.update {
                DesktopConnectionUiState(
                    lanStatus = lanNetworkMonitor.currentStatus(),
                    statusMessage = "Unpaired from ${persisted.serverName}.",
                )
            }
        }
    }

    fun setRemoteFilter(filter: RemoteMediaFilter) {
        localState.update { it.copy(remoteFilter = filter) }
        loadRemoteLibrary(reset = true)
    }

    fun setRemoteSearchQuery(query: String) {
        localState.update { it.copy(remoteSearchQuery = query) }
        loadRemoteLibrary(reset = true)
    }

    fun selectRemoteFolder(folderPath: String?) {
        localState.update {
            it.copy(
                selectedRemoteFolderPath = folderPath,
                selectedRemoteAlbumId = null,
                selectedRemoteAlbumName = null,
            )
        }
        loadRemoteLibrary(reset = true)
    }

    fun selectRemoteAlbum(album: RemoteAlbumDto?) {
        localState.update {
            it.copy(
                selectedRemoteAlbumId = album?.id,
                selectedRemoteAlbumName = album?.name,
                selectedRemoteFolderPath = null,
            )
        }
        loadRemoteLibrary(reset = true)
    }

    fun loadRemoteLibrary(reset: Boolean) {
        val persisted = sessionStore.session.value ?: return
        val state = localState.value
        var offset = if (reset) 0 else state.rawRemoteFetchedCount
        val client = clientFor(persisted)
        val session = persisted.toAuthSession()

        viewModelScope.launch {
            localState.update { it.copy(isLoadingRemoteMedia = true, errorMessage = null) }
            val queryText = state.remoteSearchQuery.trim()
            val folderPrefix = state.selectedRemoteFolderPath
            val albumId = state.selectedRemoteAlbumId

            var accumulatedFiltered = if (reset) emptyList() else state.remoteMediaItems
            var totalFetchedRaw = offset
            var totalCount: Int? = null
            var hasMore = false
            var failureErr: Throwable? = null
            val maxPagesPerCall = if (state.remoteFilter == RemoteMediaFilter.PHOTOS || state.remoteFilter == RemoteMediaFilter.VIDEOS) 5 else 1

            for (attempt in 0 until maxPagesPerCall) {
                val pageResult = when {
                    queryText.isNotEmpty() -> client.searchLibrary(session, queryText, PAGE_SIZE, offset)
                    !folderPrefix.isNullOrBlank() -> client.fetchLibrary(session, PAGE_SIZE, offset, folder = folderPrefix)
                    albumId != null -> client.fetchLibrary(session, PAGE_SIZE, offset, albumId = albumId)
                    state.remoteFilter == RemoteMediaFilter.FAVOURITES ->
                        client.fetchFavourites(session, PAGE_SIZE, offset)
                    else -> client.fetchLibrary(session, PAGE_SIZE, offset)
                }

                val page = pageResult.getOrElse { err ->
                    failureErr = err
                    break
                }
                totalCount = page.total
                totalFetchedRaw += page.items.size
                offset = totalFetchedRaw
                val pageFiltered = when (state.remoteFilter) {
                    RemoteMediaFilter.PHOTOS -> page.items.filter { !it.kind.equals("video", ignoreCase = true) }
                    RemoteMediaFilter.VIDEOS -> page.items.filter { it.kind.equals("video", ignoreCase = true) }
                    else -> page.items
                }
                accumulatedFiltered = accumulatedFiltered + pageFiltered
                hasMore = page.items.size >= PAGE_SIZE && (totalCount == null || totalFetchedRaw < totalCount)
                if (!hasMore || pageFiltered.isNotEmpty()) {
                    break
                }
            }

            if (failureErr != null && accumulatedFiltered.isEmpty()) {
                localState.update {
                    it.copy(
                        isLoadingRemoteMedia = false,
                        errorMessage = "Remote browse failed: ${failureErr?.message}",
                    )
                }
            } else {
                localState.update {
                    it.copy(
                        isLoadingRemoteMedia = false,
                        remoteMediaItems = accumulatedFiltered,
                        rawRemoteFetchedCount = totalFetchedRaw,
                        remoteTotalCount = if (state.remoteFilter == RemoteMediaFilter.PHOTOS || state.remoteFilter == RemoteMediaFilter.VIDEOS) {
                            accumulatedFiltered.size
                        } else {
                            totalCount ?: accumulatedFiltered.size
                        },
                        hasMoreRemoteMedia = hasMore,
                    )
                }
            }
        }
    }

    fun runConnectionDiagnostics() {
        viewModelScope.launch {
            localState.update { it.copy(isRunningConnectionDiagnostics = true) }
            val prefs = preferencesRepository.preferences.first()
            val lan = lanNetworkMonitor.currentStatus()
            val persisted = sessionStore.session.value
            val discovered = runCatching { discoveryManager.discoverOnce(timeoutMs = 1_500L) }
                .getOrDefault(emptyList())

            val healthReport = if (persisted == null) {
                "Not paired"
            } else {
                val start = System.currentTimeMillis()
                val res = clientFor(persisted).checkHealth(persisted.baseUrl, persisted.normalizedCertPin)
                val elapsed = System.currentTimeMillis() - start
                res.fold(
                    onSuccess = { h ->
                        "OK (${elapsed}ms) • ${h.status} • controller=${h.controllerVersion ?: "?"} • pin=${persisted.normalizedCertPin.take(8)}…"
                    },
                    onFailure = { err ->
                        "FAILED (${elapsed}ms): ${err.message}"
                    },
                )
            }

            val tmHost = runCatching {
                val custom = prefs.onlineTaskManagerUrl.trim()
                if (custom.isNotEmpty()) {
                    java.net.URI(custom).host ?: custom
                } else {
                    persisted?.host
                }
            }.getOrNull()

            val tmPortReport = if (tmHost.isNullOrBlank()) {
                "No host configured"
            } else {
                withContext(Dispatchers.IO) {
                    runCatching {
                        java.net.Socket().use { sock ->
                            sock.connect(java.net.InetSocketAddress(tmHost, ContractVersion.ONLINE_TASK_MANAGER_PORT), 1_200)
                        }
                        "Reachable ($tmHost:${ContractVersion.ONLINE_TASK_MANAGER_PORT})"
                    }.getOrElse { err ->
                        "Refused/Closed ($tmHost:${ContractVersion.ONLINE_TASK_MANAGER_PORT}: ${err.javaClass.simpleName})"
                    }
                }
            }

            val report = buildString {
                appendLine("Wi-Fi / LAN: ${if (lan.isWifiOrEthernet) "Connected (Unmetered=${lan.isUnmetered})" else "Offline / Cellular"}")
                appendLine("UDP 8766 Discovery: ${if (discovered.isEmpty()) "0 servers replied" else discovered.joinToString { "${it.name}@${it.ip}:${it.port}" }}")
                appendLine("TLS Controller (8765): $healthReport")
                append("Online Task Manager (8770): $tmPortReport")
            }

            localState.update {
                it.copy(
                    isRunningConnectionDiagnostics = false,
                    lanStatus = lan,
                    connectionDiagnosticsReport = report,
                )
            }
        }
    }

    fun probeOnlineTaskManager(customUrl: String? = null) {
        viewModelScope.launch {
            localState.update { it.copy(isProbingOnlineTaskManager = true, onlineTaskManagerStatus = null) }
            val prefs = preferencesRepository.preferences.first()
            val persisted = sessionStore.session.value
            val effectiveUrl = customUrl?.trim() ?: prefs.onlineTaskManagerUrl
            if (customUrl != null) {
                preferencesRepository.setOnlineTaskManagerUrl(effectiveUrl)
            }

            val baseRes = com.photostudio.core.network.OnlineTaskManagerPolicy.resolveBaseUrl(
                customUrl = effectiveUrl,
                pairedHost = persisted?.host,
            )
            if (baseRes.isFailure) {
                localState.update {
                    it.copy(
                        isProbingOnlineTaskManager = false,
                        onlineTaskManagerStatus = "Policy rejected: ${baseRes.exceptionOrNull()?.message}",
                    )
                }
                return@launch
            }
            val baseUrl = baseRes.getOrThrow()
            val healthEndpoint = com.photostudio.core.network.OnlineTaskManagerPolicy
                .buildSafeEndpoint(baseUrl, "${ContractVersion.API_BASE_PATH}/health")
                .getOrThrow()

            val probeText = withContext(Dispatchers.IO) {
                runCatching {
                    val client = okHttpClientFactory.createBaseClient()
                    val req = okhttp3.Request.Builder().url(healthEndpoint).get().build()
                    client.newCall(req).execute().use { resp ->
                        if (resp.isSuccessful) {
                            "Online Task Manager reachable (HTTP ${resp.code}) at $baseUrl"
                        } else {
                            "Online Task Manager responded HTTP ${resp.code} at $baseUrl"
                        }
                    }
                }.getOrElse { err ->
                    "Online Task Manager unreachable at $baseUrl (${err.javaClass.simpleName}: ${err.message})"
                }
            }
            localState.update {
                it.copy(
                    isProbingOnlineTaskManager = false,
                    onlineTaskManagerStatus = probeText,
                )
            }
        }
    }

    fun createOrRenameRemoteAlbum(name: String, albumId: Long? = null) {
        val trimmed = name.trim()
        if (trimmed.isEmpty()) return
        val persisted = sessionStore.session.value ?: return
        val client = clientFor(persisted)
        val session = persisted.toAuthSession()

        viewModelScope.launch {
            client.createOrRenameAlbum(session, CreateOrRenameAlbumRequest(albumId = albumId, name = trimmed))
                .onSuccess {
                    val albums = client.fetchAlbums(session).getOrNull()?.albums.orEmpty()
                    localState.update {
                        it.copy(
                            remoteAlbums = albums,
                            statusMessage = if (albumId == null) "Created PC album \"$trimmed\"." else "Renamed PC album to \"$trimmed\".",
                        )
                    }
                }
                .onFailure { err ->
                    localState.update {
                        it.copy(errorMessage = "PC album update failed: ${err.message}")
                    }
                }
        }
    }

    fun inspectRemoteMediaDetails(item: MediaItem) {
        val mediaId = item.remoteId?.toLongOrNull() ?: return
        val persisted = sessionStore.session.value ?: return
        val client = clientFor(persisted)
        viewModelScope.launch {
            val detail = client.fetchMediaDetail(persisted.toAuthSession(), mediaId).getOrNull()
            val fileName = item.displayName
            val meta = MediaExifMetadata(
                displayName = fileName,
                mimeType = detail?.mimeType ?: item.mimeType,
                sizeBytes = detail?.size ?: item.sizeBytes,
                width = detail?.width ?: item.width,
                height = detail?.height ?: item.height,
                durationMs = detail?.durationMs ?: item.durationMs,
                dateTakenMs = item.dateTakenMs,
                dateModifiedMs = item.dateModifiedMs,
                relativePath = detail?.path ?: item.relativePath,
                cameraMake = detail?.exif?.get("Make"),
                cameraModel = detail?.exif?.get("Model"),
                aperture = detail?.exif?.get("FNumber"),
                exposureTime = detail?.exif?.get("ExposureTime"),
                iso = detail?.exif?.get("ISOSpeedRatings"),
                focalLength = detail?.exif?.get("FocalLength"),
                latitude = null,
                longitude = null,
            )
            localState.update { it.copy(remoteExifMetadata = meta) }
        }
    }

    fun clearRemoteExifMetadata() {
        localState.update { it.copy(remoteExifMetadata = null) }
    }

    fun downloadOriginalToPhone(item: MediaItem) {
        val mediaId = item.remoteId?.toLongOrNull() ?: return
        val persisted = sessionStore.session.value ?: return
        val lan = lanNetworkMonitor.currentStatus()
        if (!lan.isWifiOrEthernet && !persisted.isMockSession) {
            localState.update {
                it.copy(errorMessage = "Local Wi-Fi is required to download originals from PC.")
            }
            return
        }

        val client = clientFor(persisted)
        viewModelScope.launch {
            localState.update { it.copy(activeDownloadLabel = "Downloading ${item.displayName}...", errorMessage = null) }
            val result = saveRemoteOriginalToMediaStore(
                client = client,
                session = persisted.toAuthSession(),
                mediaId = mediaId,
                item = item,
            )
            result.onSuccess { bytes ->
                localState.update {
                    it.copy(
                        activeDownloadLabel = null,
                        statusMessage = "Downloaded ${item.displayName} (${bytes / 1024} KB) to Phone.",
                    )
                }
            }.onFailure { err ->
                localState.update {
                    it.copy(
                        activeDownloadLabel = null,
                        errorMessage = "Download failed: ${err.message}",
                    )
                }
            }
        }
    }

    private suspend fun saveRemoteOriginalToMediaStore(
        client: DesktopApiClient,
        session: MobileAuthSession,
        mediaId: Long,
        item: MediaItem,
    ): Result<Long> = withContext(Dispatchers.IO) {
        runCatching {
            val isVideo = item.mediaType == MediaType.VIDEO
            val displayName = item.displayName.ifBlank { "photostudio_$mediaId" }
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                val collection = if (isVideo) {
                    MediaStore.Video.Media.getContentUri(MediaStore.VOLUME_EXTERNAL_PRIMARY)
                } else {
                    MediaStore.Images.Media.getContentUri(MediaStore.VOLUME_EXTERNAL_PRIMARY)
                }
                val relativeFolder = if (isVideo) "${Environment.DIRECTORY_MOVIES}/PhotoStudio" else "${Environment.DIRECTORY_PICTURES}/PhotoStudio"
                val ext = displayName.substringAfterLast('.', "").lowercase()
                val resolvedMime = when (ext) {
                    "png" -> "image/png"
                    "webp" -> "image/webp"
                    "gif" -> "image/gif"
                    "bmp" -> "image/bmp"
                    "heic", "heif" -> "image/heif"
                    "jpg", "jpeg" -> "image/jpeg"
                    "mp4", "m4v" -> "video/mp4"
                    "mkv" -> "video/x-matroska"
                    "mov" -> "video/quicktime"
                    "webm" -> "video/webm"
                    else -> item.mimeType.ifBlank { if (isVideo) "video/mp4" else "image/jpeg" }
                }
                val values = ContentValues().apply {
                    put(MediaStore.MediaColumns.DISPLAY_NAME, displayName)
                    put(MediaStore.MediaColumns.MIME_TYPE, resolvedMime)
                    put(MediaStore.MediaColumns.RELATIVE_PATH, relativeFolder)
                    put(MediaStore.MediaColumns.IS_PENDING, 1)
                }
                val uri = context.contentResolver.insert(collection, values)
                    ?: error("Failed to create MediaStore destination for $displayName")
                try {
                    val bytes = context.contentResolver.openOutputStream(uri)?.use { out ->
                        client.downloadOriginal(session, mediaId, out).getOrThrow()
                    } ?: error("Cannot open destination stream")
                    val publish = ContentValues().apply { put(MediaStore.MediaColumns.IS_PENDING, 0) }
                    context.contentResolver.update(uri, publish, null, null)
                    bytes
                } catch (t: Throwable) {
                    context.contentResolver.delete(uri, null, null)
                    throw t
                }
            } else {
                val dir = File(
                    Environment.getExternalStoragePublicDirectory(
                        if (isVideo) Environment.DIRECTORY_MOVIES else Environment.DIRECTORY_PICTURES,
                    ),
                    "PhotoStudio",
                ).apply { mkdirs() }
                val outFile = File(dir, displayName)
                FileOutputStream(outFile).use { out ->
                    client.downloadOriginal(session, mediaId, out).getOrThrow()
                }
            }
        }
    }

    fun toGalleryMediaItems(items: List<RemoteMediaItem>, baseUrl: String): List<MediaItem> {
        return items.map { remote ->
            val fileName = remote.path.substringAfterLast('/').ifBlank { "Media_${remote.id}" }
            val isVideo = remote.kind.equals("video", ignoreCase = true)
            val mime = remote.mimeType ?: if (isVideo) "video/mp4" else "image/jpeg"
            MediaItem(
                id = "pc_${remote.id}",
                contentUri = ContractUrls.streamUrl(baseUrl, remote.id),
                displayName = fileName,
                mimeType = mime,
                mediaType = if (isVideo) MediaType.VIDEO else MediaType.IMAGE,
                sourceType = MediaSourceType.REMOTE,
                dateTakenMs = 0L,
                dateModifiedMs = 0L,
                sizeBytes = remote.size,
                width = remote.width,
                height = remote.height,
                durationMs = remote.durationMs,
                bucketId = remote.folder,
                bucketName = remote.folder ?: remote.path.substringBeforeLast('/', "PC"),
                relativePath = remote.path,
                isFavorite = remote.isFavorite,
                isTrashed = false,
                sha256 = remote.sha256,
                remoteId = remote.id.toString(),
            )
        }
    }

    fun uploadEditedCopy(originalMediaId: Long?, filename: String, bytes: ByteArray) {
        val persisted = sessionStore.session.value ?: return
        val client = clientFor(persisted)
        viewModelScope.launch {
            client.uploadEditedCopy(
                session = persisted.toAuthSession(),
                originalMediaId = originalMediaId,
                filename = filename,
                mimeType = "image/jpeg",
                bytes = bytes,
            ).onSuccess { resp ->
                localState.update {
                    it.copy(statusMessage = "Uploaded edited copy ${resp.path} (original preserved).")
                }
                loadRemoteLibrary(reset = true)
            }.onFailure { err ->
                localState.update { it.copy(errorMessage = "Edited upload failed: ${err.message}") }
            }
        }
    }

    fun openV2pSheet(item: RemoteMediaItem?) {
        localState.update {
            it.copy(
                v2pSheetOpen = true,
                v2pTargetItem = item,
                v2pInspect = null,
                v2pPreview = null,
            )
        }
        refreshV2pTasks()
        if (item != null) {
            inspectV2pVideo(mediaId = item.id, videoPath = item.path)
        }
    }

    fun closeV2pSheet() {
        localState.update { it.copy(v2pSheetOpen = false) }
    }

    fun inspectV2pVideo(mediaId: Long? = null, videoPath: String? = null) {
        val persisted = sessionStore.session.value ?: return
        val client = clientFor(persisted)
        viewModelScope.launch {
            localState.update { it.copy(isV2pBusy = true, errorMessage = null) }
            client.inspectVideoForV2p(persisted.toAuthSession(), V2pInspectRequest(mediaId = mediaId, videoPath = videoPath))
                .onSuccess { info ->
                    localState.update { it.copy(isV2pBusy = false, v2pInspect = info) }
                    previewV2pFrame(0.0)
                }
                .onFailure { err ->
                    localState.update { it.copy(isV2pBusy = false, errorMessage = "V2P inspect failed: ${err.message}") }
                }
        }
    }

    fun previewV2pFrame(timestampSec: Double) {
        val persisted = sessionStore.session.value ?: return
        val target = localState.value.v2pTargetItem ?: return
        val client = clientFor(persisted)
        viewModelScope.launch {
            client.previewVideoFrameForV2p(
                persisted.toAuthSession(),
                V2pFramePreviewRequest(mediaId = target.id, videoPath = target.path, timestampSec = timestampSec),
            ).onSuccess { preview ->
                localState.update { it.copy(v2pPreview = preview) }
            }.onFailure { err ->
                localState.update { it.copy(errorMessage = "Frame preview failed: ${err.message}") }
            }
        }
    }

    fun startV2pExtraction(
        mode: String,
        intervalSec: Double? = null,
        everyNthFrame: Int? = null,
        fixedCount: Int? = null,
        startSec: Double? = null,
        endSec: Double? = null,
        sceneThreshold: Double? = null,
        targetPerson: String? = null,
        outputFormat: String = "jpg",
        quality: Int = 92,
    ) {
        val persisted = sessionStore.session.value ?: return
        val target = localState.value.v2pTargetItem ?: return
        val client = clientFor(persisted)
        viewModelScope.launch {
            localState.update { it.copy(isV2pBusy = true, errorMessage = null) }
            client.extractVideoFramesV2p(
                persisted.toAuthSession(),
                V2pExtractRequest(
                    mediaId = target.id,
                    videoPath = target.path,
                    mode = mode,
                    intervalSec = intervalSec,
                    everyNthFrame = everyNthFrame,
                    fixedCount = fixedCount,
                    startSec = startSec,
                    endSec = endSec,
                    sceneThreshold = sceneThreshold,
                    targetPerson = targetPerson,
                    outputFormat = outputFormat,
                    quality = quality,
                    async = true,
                ),
            ).onSuccess { task ->
                localState.update {
                    it.copy(
                        isV2pBusy = false,
                        statusMessage = "Queued V2P task ${task.taskId} (${task.mode}).",
                    )
                }
                refreshV2pTasks()
            }.onFailure { err ->
                localState.update { it.copy(isV2pBusy = false, errorMessage = "V2P extract failed: ${err.message}") }
            }
        }
    }

    fun refreshV2pTasks() {
        val persisted = sessionStore.session.value ?: return
        val client = clientFor(persisted)
        viewModelScope.launch {
            client.fetchV2pTasks(persisted.toAuthSession())
                .onSuccess { resp ->
                    localState.update { it.copy(v2pTasks = resp.tasks) }
                }
        }
    }

    fun cancelV2pTask(taskId: String) {
        val persisted = sessionStore.session.value ?: return
        val client = clientFor(persisted)
        viewModelScope.launch {
            client.cancelV2pTask(persisted.toAuthSession(), taskId)
                .onSuccess {
                    localState.update { it.copy(statusMessage = "Cancelled V2P task $taskId.") }
                    refreshV2pTasks()
                }
                .onFailure { err ->
                    localState.update { it.copy(errorMessage = "Cancel V2P task failed: ${err.message}") }
                }
        }
    }

    fun downloadV2pFrameToPhone(taskId: String, filename: String) {
        val persisted = sessionStore.session.value ?: return
        val client = clientFor(persisted)
        viewModelScope.launch {
            localState.update { it.copy(activeDownloadLabel = filename) }
            val extDir = File(context.getExternalFilesDir(Environment.DIRECTORY_PICTURES), "PhotoStudioV2P").apply { mkdirs() }
            val targetFile = File(extDir, filename.substringAfterLast('/').substringAfterLast('\\'))
            val res = runCatching {
                targetFile.outputStream().use { out ->
                    client.downloadV2pFrame(persisted.toAuthSession(), taskId, filename, out).getOrThrow()
                }
            }
            res.onSuccess { bytes ->
                MediaScannerConnection.scanFile(context, arrayOf(targetFile.absolutePath), null, null)
                localState.update {
                    it.copy(
                        activeDownloadLabel = null,
                        statusMessage = "Saved $filename (${bytes / 1024} KB) to phone Pictures/PhotoStudioV2P.",
                    )
                }
            }.onFailure { err ->
                localState.update {
                    it.copy(
                        activeDownloadLabel = null,
                        errorMessage = "V2P download failed: ${err.message}",
                    )
                }
            }
        }
    }

    fun consumeMessages() {
        localState.update { it.copy(statusMessage = null, errorMessage = null) }
    }

    private fun clientFor(session: PersistedMobileSession): DesktopApiClient {
        return if (session.isMockSession) mockClient else httpClient
    }

    private fun PersistedMobileSession.toAuthSession(): MobileAuthSession {
        return MobileAuthSession(
            baseUrl = baseUrl,
            deviceId = deviceId,
            authToken = authToken,
            certSha256Prefix = normalizedCertPin,
            installationType = installationType,
        )
    }

    companion object {
        private const val PAGE_SIZE = 50
        private val RECONNECT_BACKOFF_MS = longArrayOf(1_000L, 2_500L, 5_000L)
    }
}
