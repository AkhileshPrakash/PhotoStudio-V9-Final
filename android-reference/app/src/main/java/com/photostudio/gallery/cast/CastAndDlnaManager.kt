package com.photostudio.gallery.cast

import android.content.Context
import androidx.annotation.OptIn
import androidx.core.net.toUri
import androidx.media3.cast.DefaultCastOptionsProvider
import androidx.media3.cast.RemoteCastPlayer
import androidx.media3.cast.SessionAvailabilityListener
import androidx.media3.common.MediaItem as Media3Item
import androidx.media3.common.MediaMetadata
import androidx.media3.common.Player
import androidx.media3.common.util.UnstableApi
import androidx.mediarouter.media.MediaRouteSelector
import androidx.mediarouter.media.MediaRouter
import com.google.android.gms.cast.CastMediaControlIntent
import com.google.android.gms.common.ConnectionResult
import com.google.android.gms.common.GoogleApiAvailability
import com.photostudio.core.model.MediaItem
import com.photostudio.core.model.MediaType
import dagger.hilt.android.qualifiers.ApplicationContext
import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

enum class ActiveCastProtocol {
    NONE,
    GOOGLE_CAST,
    DLNA_UPNP,
}

data class CastRouteInfo(
    val id: String,
    val name: String,
    val description: String,
    val isSelected: Boolean,
)

data class CastUiState(
    val activeProtocol: ActiveCastProtocol = ActiveCastProtocol.NONE,
    val activeDeviceName: String? = null,
    val activeMediaTitle: String? = null,
    val isPlaying: Boolean = false,
    val castSupported: Boolean = false,
    val castUnavailableReason: String? = null,
    val castRoutes: List<CastRouteInfo> = emptyList(),
    val dlnaRenderers: List<DlnaRenderer> = emptyList(),
    val isScanningDlna: Boolean = false,
    val statusMessage: String? = null,
    val errorMessage: String? = null,
)

@OptIn(UnstableApi::class)
@Singleton
class CastAndDlnaManager @Inject constructor(
    @param:ApplicationContext private val context: Context,
    private val localServer: LocalCastMediaServer,
    private val dlnaClient: DlnaUpnpClient,
) {
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)
    private val _uiState = MutableStateFlow(CastUiState())
    val uiState: StateFlow<CastUiState> = _uiState.asStateFlow()

    private var mediaRouter: MediaRouter? = null
    private var routeSelector: MediaRouteSelector? = null
    private var remoteCastPlayer: RemoteCastPlayer? = null
    private var activeDlnaRenderer: DlnaRenderer? = null
    private var pendingCastItem: MediaItem? = null
    private var isDiscoveryRegistered = false

    private val routerCallback = object : MediaRouter.Callback() {
        override fun onRouteAdded(router: MediaRouter, route: MediaRouter.RouteInfo) = refreshRoutes(router)
        override fun onRouteRemoved(router: MediaRouter, route: MediaRouter.RouteInfo) = refreshRoutes(router)
        override fun onRouteChanged(router: MediaRouter, route: MediaRouter.RouteInfo) = refreshRoutes(router)
        override fun onRouteSelected(router: MediaRouter, route: MediaRouter.RouteInfo, reason: Int) {
            refreshRoutes(router)
            _uiState.update {
                it.copy(
                    activeProtocol = ActiveCastProtocol.GOOGLE_CAST,
                    activeDeviceName = route.name,
                    statusMessage = "Connecting to Cast device ${route.name}…",
                )
            }
        }

        override fun onRouteUnselected(router: MediaRouter, route: MediaRouter.RouteInfo, reason: Int) {
            refreshRoutes(router)
            if (_uiState.value.activeProtocol == ActiveCastProtocol.GOOGLE_CAST) {
                localServer.stop()
                _uiState.update {
                    it.copy(
                        activeProtocol = ActiveCastProtocol.NONE,
                        activeDeviceName = null,
                        activeMediaTitle = null,
                        isPlaying = false,
                        statusMessage = "Cast disconnected; returned to local playback.",
                    )
                }
            }
        }
    }

    fun startDiscovery(itemToStageOnConnect: MediaItem? = null) {
        if (itemToStageOnConnect != null) {
            pendingCastItem = itemToStageOnConnect
        }
        initGoogleCastIfSupported()
        scanDlnaRenderers()
    }

    fun stopDiscovery() {
        if (isDiscoveryRegistered) {
            runCatching { mediaRouter?.removeCallback(routerCallback) }
            isDiscoveryRegistered = false
        }
    }

    private fun initGoogleCastIfSupported() {
        val playStatus = runCatching {
            GoogleApiAvailability.getInstance().isGooglePlayServicesAvailable(context)
        }.getOrElse { ConnectionResult.SERVICE_MISSING }

        if (playStatus != ConnectionResult.SUCCESS) {
            _uiState.update {
                it.copy(
                    castSupported = false,
                    castUnavailableReason = "Google Play Services unavailable in this environment/profile; DLNA/UPnP remains active.",
                )
            }
            return
        }

        val initialized = runCatching {
            val router = mediaRouter ?: MediaRouter.getInstance(context).also { mediaRouter = it }
            val selector = routeSelector ?: MediaRouteSelector.Builder()
                .addControlCategory(
                    CastMediaControlIntent.categoryForCast(
                        DefaultCastOptionsProvider.APP_ID_DEFAULT_RECEIVER_WITH_DRM,
                    ),
                )
                .build()
                .also { routeSelector = it }

            if (remoteCastPlayer == null) {
                remoteCastPlayer = RemoteCastPlayer.Builder(context).build().apply {
                    setSessionAvailabilityListener(
                        object : SessionAvailabilityListener {
                            override fun onCastSessionAvailable() {
                                val pending = pendingCastItem
                                if (pending != null) {
                                    castItemToGoogleCast(pending)
                                }
                            }

                            override fun onCastSessionUnavailable() {
                                localServer.stop()
                                _uiState.update {
                                    it.copy(
                                        activeProtocol = ActiveCastProtocol.NONE,
                                        activeDeviceName = null,
                                        activeMediaTitle = null,
                                        isPlaying = false,
                                        statusMessage = "Cast session ended; local playback active.",
                                    )
                                }
                            }
                        },
                    )
                    addListener(
                        object : Player.Listener {
                            override fun onIsPlayingChanged(isPlaying: Boolean) {
                                if (_uiState.value.activeProtocol == ActiveCastProtocol.GOOGLE_CAST) {
                                    _uiState.update { it.copy(isPlaying = isPlaying) }
                                }
                            }
                        },
                    )
                }
            }

            if (!isDiscoveryRegistered) {
                router.addCallback(
                    selector,
                    routerCallback,
                    MediaRouter.CALLBACK_FLAG_REQUEST_DISCOVERY or MediaRouter.CALLBACK_FLAG_PERFORM_ACTIVE_SCAN,
                )
                isDiscoveryRegistered = true
            }
            refreshRoutes(router)
            true
        }

        initialized.onFailure { err ->
            _uiState.update {
                it.copy(
                    castSupported = false,
                    castUnavailableReason = "Google Cast disabled (${err.message ?: "missing receiver framework"}). DLNA/UPnP remains available.",
                )
            }
        }
    }

    private fun refreshRoutes(router: MediaRouter) {
        val sel = routeSelector ?: return
        val selectedId = router.selectedRoute.id
        val routes = router.routes
            .filter { !it.isDefault && it.matchesSelector(sel) && it.isEnabled }
            .map { route ->
                CastRouteInfo(
                    id = route.id,
                    name = route.name,
                    description = route.description.orEmpty(),
                    isSelected = route.id == selectedId,
                )
            }
        _uiState.update {
            it.copy(
                castSupported = true,
                castUnavailableReason = null,
                castRoutes = routes,
            )
        }
    }

    fun selectCastRouteAndCast(routeId: String, item: MediaItem, isVaultOrPrivate: Boolean = false) {
        if (isVaultOrPrivate) {
            _uiState.update { it.copy(errorMessage = "Private Vault media cannot be cast.") }
            return
        }
        val router = mediaRouter ?: return
        val route = router.routes.firstOrNull { it.id == routeId } ?: return
        pendingCastItem = item
        if (router.selectedRoute.id == routeId && remoteCastPlayer?.isCastSessionAvailable == true) {
            castItemToGoogleCast(item)
        } else {
            router.selectRoute(route)
        }
    }

    private fun castItemToGoogleCast(item: MediaItem) {
        val staged = localServer.stageMedia(item, isVaultOrPrivate = false)
        staged.onFailure { err ->
            _uiState.update { it.copy(errorMessage = err.message) }
            return
        }
        val media = staged.getOrThrow()
        val player = remoteCastPlayer ?: return
        val media3Item = Media3Item.Builder()
            .setUri(media.url.toUri())
            .setMimeType(media.mimeType)
            .setMediaMetadata(
                MediaMetadata.Builder()
                    .setTitle(media.title)
                    .build(),
            )
            .build()
        player.setMediaItem(media3Item)
        player.prepare()
        if (item.mediaType == MediaType.VIDEO) {
            player.play()
        }
        _uiState.update {
            it.copy(
                activeProtocol = ActiveCastProtocol.GOOGLE_CAST,
                activeMediaTitle = item.displayName,
                isPlaying = item.mediaType == MediaType.VIDEO,
                errorMessage = null,
                statusMessage = "Casting ${item.displayName} via Media3 Cast",
            )
        }
    }

    fun scanDlnaRenderers() {
        scope.launch(Dispatchers.Main) {
            _uiState.update { it.copy(isScanningDlna = true, errorMessage = null) }
            val renderers = dlnaClient.discoverRenderers()
            _uiState.update {
                it.copy(
                    isScanningDlna = false,
                    dlnaRenderers = renderers,
                )
            }
        }
    }

    fun castToDlnaRenderer(renderer: DlnaRenderer, item: MediaItem, isVaultOrPrivate: Boolean = false) {
        scope.launch {
            val staged = localServer.stageMedia(item, isVaultOrPrivate = isVaultOrPrivate)
            staged.onFailure { err ->
                _uiState.update { it.copy(errorMessage = err.message) }
                return@launch
            }
            val media = staged.getOrThrow()
            dlnaClient.playMedia(
                renderer = renderer,
                mediaUrl = media.url,
                title = media.title,
                mimeType = media.mimeType,
                isVideo = media.isVideo,
            ).onSuccess {
                activeDlnaRenderer = renderer
                _uiState.update {
                    it.copy(
                        activeProtocol = ActiveCastProtocol.DLNA_UPNP,
                        activeDeviceName = renderer.friendlyName,
                        activeMediaTitle = item.displayName,
                        isPlaying = true,
                        errorMessage = null,
                        statusMessage = "Playing on ${renderer.friendlyName} (DLNA)",
                    )
                }
            }.onFailure { err ->
                localServer.stop()
                _uiState.update {
                    it.copy(errorMessage = "DLNA playback failed: ${err.message}")
                }
            }
        }
    }

    fun togglePlayPause() {
        when (_uiState.value.activeProtocol) {
            ActiveCastProtocol.GOOGLE_CAST -> {
                val p = remoteCastPlayer ?: return
                if (p.isPlaying) p.pause() else p.play()
            }
            ActiveCastProtocol.DLNA_UPNP -> {
                val r = activeDlnaRenderer ?: return
                scope.launch {
                    val currentlyPlaying = _uiState.value.isPlaying
                    val res = if (currentlyPlaying) dlnaClient.pause(r) else dlnaClient.resume(r)
                    res.onSuccess {
                        _uiState.update { it.copy(isPlaying = !currentlyPlaying) }
                    }.onFailure { err ->
                        _uiState.update { it.copy(errorMessage = err.message) }
                    }
                }
            }
            ActiveCastProtocol.NONE -> Unit
        }
    }

    fun stopAndDisconnect() {
        when (_uiState.value.activeProtocol) {
            ActiveCastProtocol.GOOGLE_CAST -> {
                runCatching { remoteCastPlayer?.stop() }
                runCatching { mediaRouter?.unselect(MediaRouter.UNSELECT_REASON_DISCONNECTED) }
            }
            ActiveCastProtocol.DLNA_UPNP -> {
                val r = activeDlnaRenderer
                activeDlnaRenderer = null
                if (r != null) {
                    scope.launch { runCatching { dlnaClient.stop(r) } }
                }
            }
            ActiveCastProtocol.NONE -> Unit
        }
        pendingCastItem = null
        localServer.stop()
        _uiState.update {
            it.copy(
                activeProtocol = ActiveCastProtocol.NONE,
                activeDeviceName = null,
                activeMediaTitle = null,
                isPlaying = false,
                statusMessage = "Stopped remote playback; local playback ready.",
            )
        }
    }

    fun consumeMessages() {
        _uiState.update { it.copy(statusMessage = null, errorMessage = null) }
    }
}
