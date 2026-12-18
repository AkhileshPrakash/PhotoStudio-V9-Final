package com.photostudio.gallery

import android.app.Application
import coil3.ImageLoader
import coil3.PlatformContext
import coil3.SingletonImageLoader
import coil3.disk.DiskCache
import coil3.gif.AnimatedImageDecoder
import coil3.memory.MemoryCache
import coil3.network.okhttp.OkHttpNetworkFetcherFactory
import coil3.request.crossfade
import coil3.video.VideoFrameDecoder
import com.photostudio.core.media.GalleryRepository
import com.photostudio.core.security.AppPreferencesRepository
import com.photostudio.core.security.PairedSessionStore
import com.photostudio.gallery.sync.BackupWorkScheduler
import dagger.hilt.android.HiltAndroidApp
import javax.inject.Inject
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.FlowPreview
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.flow.debounce
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.launch
import okhttp3.Call
import okio.Path.Companion.toOkioPath

@HiltAndroidApp
class PhotoStudioApp : Application(), SingletonImageLoader.Factory {

    @Inject
    lateinit var callFactory: Call.Factory

    @Inject
    lateinit var galleryRepository: GalleryRepository

    @Inject
    lateinit var preferencesRepository: AppPreferencesRepository

    @Inject
    lateinit var pairedSessionStore: PairedSessionStore

    private val appScope = CoroutineScope(SupervisorJob() + Dispatchers.Default)

    @OptIn(FlowPreview::class)
    override fun onCreate() {
        super.onCreate()
        NotificationChannels.ensureCreated(this)

        appScope.launch {
            galleryRepository.catalogUpdatedEvents
                .debounce(5_000L)
                .collect {
                    val prefs = preferencesRepository.preferences.first()
                    val session = pairedSessionStore.session.value
                    if (prefs.autoBackupEnabled && session != null && !session.manuallyDisconnected) {
                        BackupWorkScheduler.triggerSyncNow(this@PhotoStudioApp, prefs.wifiOnlySync)
                    }
                }
        }
    }

    override fun newImageLoader(context: PlatformContext): ImageLoader {
        return ImageLoader.Builder(context)
            .components {
                add(AnimatedImageDecoder.Factory())
                add(VideoFrameDecoder.Factory())
                add(OkHttpNetworkFetcherFactory(callFactory = { callFactory }))
            }
            .memoryCache {
                MemoryCache.Builder()
                    .maxSizePercent(context, 0.20)
                    .build()
            }
            .diskCache {
                DiskCache.Builder()
                    .directory(cacheDir.resolve("coil_media_cache").toOkioPath())
                    .maxSizeBytes(128L * 1024L * 1024L)
                    .build()
            }
            .crossfade(true)
            .build()
    }
}
