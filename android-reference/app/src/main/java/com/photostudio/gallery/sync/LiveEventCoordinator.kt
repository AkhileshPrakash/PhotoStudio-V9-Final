package com.photostudio.gallery.sync

import com.photostudio.core.media.db.SyncCursorDao
import com.photostudio.core.media.db.SyncCursorEntity
import com.photostudio.core.model.LiveEventDto
import com.photostudio.core.network.LanNetworkMonitor
import com.photostudio.core.network.LiveEventsClient
import com.photostudio.core.network.MobileAuthSession
import com.photostudio.core.security.PairedSessionStore
import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.flow.MutableSharedFlow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharedFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asSharedFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch

@Singleton
class LiveEventCoordinator @Inject constructor(
    private val sessionStore: PairedSessionStore,
    private val syncCursorDao: SyncCursorDao,
    private val liveEventsClient: LiveEventsClient,
    private val lanNetworkMonitor: LanNetworkMonitor,
) {
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    private var collectorJob: Job? = null

    private val _events = MutableSharedFlow<LiveEventDto>(extraBufferCapacity = 64)
    val events: SharedFlow<LiveEventDto> = _events.asSharedFlow()

    private val _isStreamActive = MutableStateFlow(false)
    val isStreamActive: StateFlow<Boolean> = _isStreamActive.asStateFlow()

    private val _lastReceivedEvent = MutableStateFlow<LiveEventDto?>(null)
    val lastReceivedEvent: StateFlow<LiveEventDto?> = _lastReceivedEvent.asStateFlow()

    fun startIfEligible() {
        val persisted = sessionStore.session.value
        val lan = lanNetworkMonitor.currentStatus()
        if (
            persisted == null ||
            persisted.isMockSession ||
            persisted.manuallyDisconnected ||
            persisted.requiresLegacyPinMigration ||
            !persisted.hasVerifiedFullSha256Pin ||
            !lan.isWifiOrEthernet
        ) {
            stop()
            return
        }
        if (collectorJob?.isActive == true) return

        val serverId = "${persisted.host}:${persisted.port}"
        val session = MobileAuthSession(
            baseUrl = persisted.baseUrl,
            deviceId = persisted.deviceId,
            authToken = persisted.authToken,
            certSha256Prefix = persisted.normalizedCertPin,
            installationType = persisted.installationType,
        )

        collectorJob = scope.launch {
            _isStreamActive.value = true
            val initialCursor = syncCursorDao.get(serverId)?.lastEventId ?: 0L
            try {
                liveEventsClient.observeEvents(session, initialLastEventId = initialCursor).collect { event ->
                    _lastReceivedEvent.value = event
                    _events.emit(event)
                    val existing = syncCursorDao.get(serverId)
                    syncCursorDao.upsert(
                        SyncCursorEntity(
                            serverId = serverId,
                            syncCursor = existing?.syncCursor ?: 0L,
                            lastEventId = maxOf(existing?.lastEventId ?: 0L, event.id),
                            lastSyncEpochMs = existing?.lastSyncEpochMs ?: System.currentTimeMillis(),
                        ),
                    )
                }
            } finally {
                _isStreamActive.value = false
            }
        }
    }

    fun stop() {
        collectorJob?.cancel()
        collectorJob = null
        _isStreamActive.value = false
    }
}
