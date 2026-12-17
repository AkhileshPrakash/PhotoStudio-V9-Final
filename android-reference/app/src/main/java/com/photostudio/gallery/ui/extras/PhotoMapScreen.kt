package com.photostudio.gallery.ui.extras

import android.content.Intent
import android.graphics.Color
import android.graphics.RectF
import android.net.Uri
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.outlined.OpenInNew
import androidx.compose.material.icons.outlined.Close
import androidx.compose.material.icons.outlined.DeleteSweep
import androidx.compose.material.icons.outlined.DownloadForOffline
import androidx.compose.material.icons.outlined.FolderOpen
import androidx.compose.material.icons.outlined.LocationOn
import androidx.compose.material.icons.outlined.Navigation
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.material3.AssistChip
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Surface
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color as ComposeColor
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.core.graphics.toColorInt
import androidx.core.net.toUri
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import com.photostudio.core.model.MediaItem
import com.photostudio.gallery.ui.designsystem.GlassBackdropCanvas
import com.photostudio.gallery.ui.designsystem.GlassCard
import com.photostudio.gallery.ui.designsystem.glassContainerColor
import com.photostudio.gallery.ui.designsystem.resolvedGlassContentColor
import java.io.File
import java.io.FileOutputStream
import java.util.Locale
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.maplibre.android.MapLibre
import org.maplibre.android.camera.CameraPosition
import org.maplibre.android.camera.CameraUpdateFactory
import org.maplibre.android.geometry.LatLng
import org.maplibre.android.geometry.LatLngBounds
import org.maplibre.android.maps.MapLibreMap
import org.maplibre.android.maps.MapView
import org.maplibre.android.maps.Style
import org.maplibre.android.offline.OfflineManager
import org.maplibre.android.offline.OfflineRegion
import org.maplibre.android.offline.OfflineRegionError
import org.maplibre.android.offline.OfflineRegionStatus
import org.maplibre.android.offline.OfflineTilePyramidRegionDefinition
import org.maplibre.android.style.expressions.Expression
import org.maplibre.android.style.layers.CircleLayer
import org.maplibre.android.style.layers.PropertyFactory
import org.maplibre.android.style.layers.SymbolLayer
import org.maplibre.android.style.sources.GeoJsonOptions
import org.maplibre.android.style.sources.GeoJsonSource

private const val PHOTO_GEOJSON_SOURCE_ID = "photostudio-geo-source"
private const val CLUSTER_LAYER_ID = "photostudio-clusters"
private const val CLUSTER_COUNT_LAYER_ID = "photostudio-cluster-count"
private const val MARKER_LAYER_ID = "photostudio-unclustered-markers"

@OptIn(ExperimentalMaterial3Api::class, ExperimentalLayoutApi::class)
@Composable
fun PhotoMapScreen(
    locatedItems: List<Pair<MediaItem, Pair<Double, Double>>>,
    osmTilesConsent: Boolean,
    onOsmTilesConsentChanged: (Boolean) -> Unit,
    onOpenMedia: (MediaItem) -> Unit,
    onDismiss: () -> Unit,
) {
    val context = LocalContext.current
    val density = LocalDensity.current.density
    val lifecycleOwner = LocalLifecycleOwner.current
    val scope = rememberCoroutineScope()

    val validLocatedItems = remember(locatedItems) {
        locatedItems.filter { (_, coords) ->
            GeoJsonMapHelper.isValidCoordinate(coords.first, coords.second)
        }
    }
    val geoJsonString = remember(validLocatedItems) {
        GeoJsonMapHelper.buildFeatureCollectionJson(validLocatedItems)
    }

    var selectedItemId by remember { mutableStateOf<String?>(validLocatedItems.firstOrNull()?.first?.id) }
    var mbtilesFilePath by remember {
        mutableStateOf(
            File(File(context.filesDir, "maps"), "offline.mbtiles")
                .takeIf { it.exists() }
                ?.absolutePath,
        )
    }
    var mapStatusMessage by remember { mutableStateOf<String?>(null) }
    var mapLibreRef by remember { mutableStateOf<MapLibreMap?>(null) }
    var loadedStyleRef by remember { mutableStateOf<Style?>(null) }
    var hasAttachedClickListener by remember { mutableStateOf(false) }
    var hasAutoCentered by remember { mutableStateOf(false) }
    var savedRegionCount by remember { mutableIntStateOf(0) }

    val latestGeoJson by rememberUpdatedState(geoJsonString)
    val onMarkerSelected by rememberUpdatedState { hitId: String, name: String ->
        selectedItemId = hitId
        mapStatusMessage = "Selected $name"
    }

    val offlineManager = remember {
        runCatching {
            MapLibre.getInstance(context.applicationContext)
            OfflineManager.getInstance(context.applicationContext).apply {
                setMaximumAmbientCacheSize(GeoJsonMapHelper.MAX_OFFLINE_CACHE_BYTES, null)
            }
        }.getOrNull()
    }

    LaunchedEffect(offlineManager) {
        offlineManager?.listOfflineRegions(
            object : OfflineManager.ListOfflineRegionsCallback {
                override fun onList(offlineRegions: Array<OfflineRegion>?) {
                    savedRegionCount = offlineRegions?.size ?: 0
                }

                override fun onError(error: String) = Unit
            },
        )
    }

    val mbtilesPickerLauncher = rememberLauncherForActivityResult(
        contract = ActivityResultContracts.OpenDocument(),
    ) { uri: Uri? ->
        if (uri == null) return@rememberLauncherForActivityResult
        scope.launch {
            val destFile = withContext(Dispatchers.IO) {
                val dir = File(context.filesDir, "maps").apply { mkdirs() }
                val target = File(dir, "offline.mbtiles")
                context.contentResolver.openInputStream(uri)?.use { input ->
                    FileOutputStream(target).use { output ->
                        input.copyTo(output)
                    }
                }
                target
            }
            if (destFile.exists() && destFile.length() > 0L) {
                mbtilesFilePath = destFile.absolutePath
                mapStatusMessage = "Loaded offline MBTiles (${destFile.length() / 1024} KB)."
            } else {
                mapStatusMessage = "Unable to read selected MBTiles archive."
            }
        }
    }

    val mapView = remember {
        runCatching {
            MapLibre.getInstance(context.applicationContext)
            MapView(context).apply { onCreate(null) }
        }.getOrNull()
    }

    DisposableEffect(lifecycleOwner, mapView) {
        if (mapView != null && lifecycleOwner.lifecycle.currentState.isAtLeast(Lifecycle.State.STARTED)) {
            mapView.onStart()
            if (lifecycleOwner.lifecycle.currentState.isAtLeast(Lifecycle.State.RESUMED)) {
                mapView.onResume()
            }
        }
        val observer = LifecycleEventObserver { _, event ->
            when (event) {
                Lifecycle.Event.ON_START -> mapView?.onStart()
                Lifecycle.Event.ON_RESUME -> mapView?.onResume()
                Lifecycle.Event.ON_PAUSE -> mapView?.onPause()
                Lifecycle.Event.ON_STOP -> mapView?.onStop()
                Lifecycle.Event.ON_DESTROY -> mapView?.onDestroy()
                else -> Unit
            }
        }
        lifecycleOwner.lifecycle.addObserver(observer)
        onDispose {
            lifecycleOwner.lifecycle.removeObserver(observer)
            runCatching { mapView?.onPause() }
            runCatching { mapView?.onStop() }
            runCatching { mapView?.onDestroy() }
        }
    }

    // Apply style ONLY when MapLibreMap is ready or style settings (OSM consent / MBTiles) change.
    LaunchedEffect(mapLibreRef, osmTilesConsent, mbtilesFilePath) {
        val map = mapLibreRef ?: return@LaunchedEffect
        loadedStyleRef = null
        val styleJson = GeoJsonMapHelper.buildMapStyleJson(
            enableOnlineOsmTiles = osmTilesConsent,
            mbtilesFilePath = mbtilesFilePath,
        )
        map.setStyle(Style.Builder().fromJson(styleJson)) { style ->
            attachClusteredPhotoLayers(style, latestGeoJson)
            loadedStyleRef = style
        }
    }

    // Update GeoJSON source in-place when async EXIF GPS coordinates finish loading.
    LaunchedEffect(loadedStyleRef, geoJsonString) {
        val style = loadedStyleRef ?: return@LaunchedEffect
        val existingSource = style.getSourceAs<GeoJsonSource>(PHOTO_GEOJSON_SOURCE_ID)
        if (existingSource != null) {
            existingSource.setGeoJson(geoJsonString)
        } else {
            attachClusteredPhotoLayers(style, geoJsonString)
        }
    }

    // Center camera once when locatedItems arrives.
    LaunchedEffect(mapLibreRef, validLocatedItems) {
        val map = mapLibreRef ?: return@LaunchedEffect
        if (hasAutoCentered || validLocatedItems.isEmpty()) return@LaunchedEffect
        if (selectedItemId == null) {
            selectedItemId = validLocatedItems.first().first.id
        }
        if (validLocatedItems.size == 1) {
            val (_, coords) = validLocatedItems.first()
            map.cameraPosition = CameraPosition.Builder()
                .target(LatLng(coords.first, coords.second))
                .zoom(11.0)
                .build()
        } else {
            val boundsBuilder = LatLngBounds.Builder()
            validLocatedItems.forEach { (_, coords) ->
                boundsBuilder.include(LatLng(coords.first, coords.second))
            }
            val bounds = boundsBuilder.build()
            if (bounds.latitudeSpan > 0.0005 || bounds.longitudeSpan > 0.0005) {
                map.moveCamera(CameraUpdateFactory.newLatLngBounds(bounds, 72))
            } else {
                val (_, coords) = validLocatedItems.first()
                map.cameraPosition = CameraPosition.Builder()
                    .target(LatLng(coords.first, coords.second))
                    .zoom(12.0)
                    .build()
            }
        }
        hasAutoCentered = true
    }

    GlassBackdropCanvas(modifier = Modifier.fillMaxSize()) {
        Scaffold(
            containerColor = ComposeColor.Transparent,
            topBar = {
                val topBarContainer = glassContainerColor(isNav = true)
                val topBarContent = resolvedGlassContentColor(topBarContainer)
                TopAppBar(
                    colors = TopAppBarDefaults.topAppBarColors(
                        containerColor = topBarContainer,
                        titleContentColor = topBarContent,
                        navigationIconContentColor = topBarContent,
                        actionIconContentColor = topBarContent,
                    ),
                    title = { Text("Photo Locations (${validLocatedItems.size})") },
                    navigationIcon = {
                        IconButton(onClick = onDismiss) {
                            Icon(Icons.Outlined.Close, contentDescription = "Close map")
                        }
                    },
                )
            },
        ) { padding ->
            Column(
                modifier = Modifier
                    .fillMaxSize()
                    .padding(padding),
            ) {
                // Privacy-first Online OSM Tile Consent & Offline Controls
                GlassCard(
                    contentPadding = PaddingValues(12.dp),
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(horizontal = 12.dp, vertical = 6.dp),
                ) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Column(modifier = Modifier.weight(1f)) {
                            Text(
                                text = "OpenStreetMap Online Tiles",
                                style = MaterialTheme.typography.labelLarge,
                                fontWeight = FontWeight.SemiBold,
                            )
                            Text(
                                text = if (osmTilesConsent) {
                                    "Online OSM tiles enabled (64 MB cache cap)"
                                } else {
                                    "Privacy default: offline coordinate grid + local pins"
                                },
                                style = MaterialTheme.typography.bodySmall,
                            )
                        }
                        Switch(
                            checked = osmTilesConsent,
                            onCheckedChange = onOsmTilesConsentChanged,
                        )
                    }

                    FlowRow(
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                        verticalArrangement = Arrangement.spacedBy(4.dp),
                    ) {
                        AssistChip(
                            onClick = { mbtilesPickerLauncher.launch(arrayOf("*/*")) },
                            label = { Text("Import .mbtiles") },
                            leadingIcon = { Icon(Icons.Outlined.FolderOpen, contentDescription = null) },
                        )
                        AssistChip(
                            onClick = {
                                val map = mapLibreRef ?: return@AssistChip
                                val mgr = offlineManager ?: return@AssistChip
                                if (!osmTilesConsent && mbtilesFilePath == null) {
                                    mapStatusMessage = "Enable OpenStreetMap Online Tiles first to cache a region."
                                    return@AssistChip
                                }
                                val bounds = map.projection.visibleRegion.latLngBounds
                                val zoom = map.cameraPosition.zoom.coerceIn(2.0, 14.0)
                                val def = OfflineTilePyramidRegionDefinition(
                                    map.style?.uri,
                                    bounds,
                                    zoom.coerceAtLeast(2.0),
                                    (zoom + 3.0).coerceAtMost(15.0),
                                    density,
                                )
                                mgr.createOfflineRegion(
                                    def,
                                    "PhotoStudio Offline".toByteArray(),
                                    object : OfflineManager.CreateOfflineRegionCallback {
                                        override fun onCreate(offlineRegion: OfflineRegion) {
                                            offlineRegion.setDownloadState(OfflineRegion.STATE_ACTIVE)
                                            offlineRegion.setObserver(
                                                object : OfflineRegion.OfflineRegionObserver {
                                                    override fun onStatusChanged(status: OfflineRegionStatus) {
                                                        if (status.isComplete) {
                                                            mapStatusMessage = "Cached visible map region offline."
                                                            savedRegionCount += 1
                                                        }
                                                    }

                                                    override fun onError(error: OfflineRegionError) {
                                                        mapStatusMessage = "Offline cache error: ${error.message}"
                                                    }

                                                    override fun mapboxTileCountLimitExceeded(limit: Long) {
                                                        mapStatusMessage = "Offline tile limit reached ($limit)."
                                                    }
                                                },
                                            )
                                        }

                                        override fun onError(error: String) {
                                            mapStatusMessage = "Unable to cache region: $error"
                                        }
                                    },
                                )
                            },
                            label = { Text("Cache Area ($savedRegionCount)") },
                            leadingIcon = { Icon(Icons.Outlined.DownloadForOffline, contentDescription = null) },
                        )
                        AssistChip(
                            onClick = {
                                offlineManager?.clearAmbientCache(
                                    object : OfflineManager.FileSourceCallback {
                                        override fun onSuccess() {
                                            mbtilesFilePath?.let { runCatching { File(it).delete() } }
                                            mbtilesFilePath = null
                                            mapStatusMessage = "Cleared map tile cache."
                                        }

                                        override fun onError(message: String) {
                                            mapStatusMessage = "Clear failed: $message"
                                        }
                                    },
                                )
                            },
                            label = { Text("Clear Cache") },
                            leadingIcon = { Icon(Icons.Outlined.DeleteSweep, contentDescription = null) },
                        )
                    }

                    mapStatusMessage?.let { msg ->
                        Text(msg, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.primary)
                    }
                }

            if (mapView != null) {
                Box(
                    modifier = Modifier
                        .fillMaxWidth()
                        .height(300.dp),
                ) {
                    AndroidView(
                        factory = { mapView },
                        update = { mv ->
                            if (mapLibreRef == null) {
                                mv.getMapAsync { map ->
                                    if (mapLibreRef == null) {
                                        mapLibreRef = map
                                    }
                                    if (!hasAttachedClickListener) {
                                        hasAttachedClickListener = true
                                        map.addOnMapClickListener { latLng ->
                                            val pt = map.projection.toScreenLocation(latLng)
                                            val tapBox = RectF(pt.x - 24f, pt.y - 24f, pt.x + 24f, pt.y + 24f)
                                            val clusterHit = map.queryRenderedFeatures(tapBox, CLUSTER_LAYER_ID).firstOrNull()
                                            if (clusterHit != null) {
                                                val nextZoom = (map.cameraPosition.zoom + 2.0).coerceAtMost(18.0)
                                                map.animateCamera(CameraUpdateFactory.newLatLngZoom(latLng, nextZoom))
                                                return@addOnMapClickListener true
                                            }
                                            val markerHit = map.queryRenderedFeatures(tapBox, MARKER_LAYER_ID).firstOrNull()
                                            if (markerHit != null) {
                                                val hitId = markerHit.getStringProperty("id")
                                                if (!hitId.isNullOrBlank()) {
                                                    onMarkerSelected(hitId, markerHit.getStringProperty("name").orEmpty())
                                                    return@addOnMapClickListener true
                                                }
                                            }
                                            false
                                        }
                                    }
                                }
                            }
                        },
                        modifier = Modifier.fillMaxSize(),
                    )

                    if (osmTilesConsent && mbtilesFilePath == null) {
                        Surface(
                            color = MaterialTheme.colorScheme.surface.copy(alpha = 0.85f),
                            shape = MaterialTheme.shapes.small,
                            modifier = Modifier
                                .align(Alignment.BottomEnd)
                                .padding(8.dp),
                        ) {
                            Text(
                                text = "© OpenStreetMap contributors • MapLibre",
                                style = MaterialTheme.typography.labelSmall,
                                modifier = Modifier.padding(horizontal = 8.dp, vertical = 4.dp),
                            )
                        }
                    }
                }
            } else {
                GlassCard(
                    contentPadding = PaddingValues(12.dp),
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(16.dp),
                ) {
                    Text(
                        text = "MapLibre offline canvas unavailable in preview/sandbox; GPS coordinates listed below.",
                        style = MaterialTheme.typography.bodySmall,
                    )
                }
            }

            LazyColumn(
                modifier = Modifier
                    .fillMaxSize()
                    .padding(12.dp),
                verticalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                if (validLocatedItems.isEmpty()) {
                    item {
                        Text(
                            text = "No geotagged photos found in your current library.",
                            style = MaterialTheme.typography.bodyMedium,
                        )
                    }
                } else {
                    items(validLocatedItems, key = { it.first.id }) { (item, coords) ->
                        val isSelected = item.id == selectedItemId
                        GlassCard(
                            onClick = {
                                selectedItemId = item.id
                                mapLibreRef?.animateCamera(
                                    CameraUpdateFactory.newLatLngZoom(
                                        LatLng(coords.first, coords.second),
                                        14.0,
                                    ),
                                )
                            },
                            selected = isSelected,
                            contentPadding = PaddingValues(12.dp),
                            modifier = Modifier.fillMaxWidth(),
                        ) {
                            Row(
                                modifier = Modifier.fillMaxWidth(),
                                verticalAlignment = Alignment.CenterVertically,
                                horizontalArrangement = Arrangement.spacedBy(8.dp),
                            ) {
                                Icon(Icons.Outlined.LocationOn, contentDescription = null, tint = MaterialTheme.colorScheme.primary)
                                Column(modifier = Modifier.weight(1f)) {
                                    Text(item.displayName, fontWeight = FontWeight.Medium)
                                    Text(
                                        String.format(Locale.US, "%.5f, %.5f", coords.first, coords.second),
                                        style = MaterialTheme.typography.bodySmall,
                                    )
                                }
                                OutlinedButton(onClick = { onOpenMedia(item) }) {
                                    Icon(Icons.AutoMirrored.Outlined.OpenInNew, contentDescription = null)
                                    Spacer(Modifier.width(4.dp))
                                    Text("Open")
                                }
                                IconButton(
                                    onClick = {
                                        val encodedLabel = Uri.encode(item.displayName)
                                        val geoUri = "geo:${coords.first},${coords.second}?q=${coords.first},${coords.second}($encodedLabel)".toUri()
                                        runCatching {
                                            context.startActivity(Intent(Intent.ACTION_VIEW, geoUri))
                                        }.onFailure {
                                            mapStatusMessage = "No maps app installed to open geo: navigation."
                                        }
                                    },
                                ) {
                                    Icon(Icons.Outlined.Navigation, contentDescription = "Navigate to photo location")
                                }
                            }
                        }
                    }
                }
            }
        }
    }
    }
}

private fun attachClusteredPhotoLayers(style: Style, geoJsonString: String) {
    runCatching { style.removeLayer(CLUSTER_COUNT_LAYER_ID) }
    runCatching { style.removeLayer(CLUSTER_LAYER_ID) }
    runCatching { style.removeLayer(MARKER_LAYER_ID) }
    runCatching { style.removeSource(PHOTO_GEOJSON_SOURCE_ID) }

    val options = GeoJsonOptions()
        .withCluster(true)
        .withClusterMaxZoom(14)
        .withClusterRadius(48)

    style.addSource(GeoJsonSource(PHOTO_GEOJSON_SOURCE_ID, geoJsonString, options))

    style.addLayer(
        CircleLayer(CLUSTER_LAYER_ID, PHOTO_GEOJSON_SOURCE_ID).withProperties(
            PropertyFactory.circleColor("#A3E635".toColorInt()),
            PropertyFactory.circleRadius(18f),
            PropertyFactory.circleStrokeWidth(2f),
            PropertyFactory.circleStrokeColor("#0E1624".toColorInt()),
        ).withFilter(Expression.has("point_count")),
    )

    style.addLayer(
        SymbolLayer(CLUSTER_COUNT_LAYER_ID, PHOTO_GEOJSON_SOURCE_ID).withProperties(
            PropertyFactory.textField(Expression.toString(Expression.get("point_count"))),
            PropertyFactory.textSize(12f),
            PropertyFactory.textColor("#0B1304".toColorInt()),
            PropertyFactory.textIgnorePlacement(true),
            PropertyFactory.textAllowOverlap(true),
        ).withFilter(Expression.has("point_count")),
    )

    style.addLayer(
        CircleLayer(MARKER_LAYER_ID, PHOTO_GEOJSON_SOURCE_ID).withProperties(
            PropertyFactory.circleColor("#A3E635".toColorInt()),
            PropertyFactory.circleRadius(8f),
            PropertyFactory.circleStrokeWidth(2f),
            PropertyFactory.circleStrokeColor("#0E1624".toColorInt()),
        ).withFilter(Expression.not(Expression.has("point_count"))),
    )
}
