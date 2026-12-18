package com.photostudio.gallery.sync

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import androidx.work.Constraints
import androidx.work.CoroutineWorker
import androidx.work.ExistingWorkPolicy
import androidx.work.NetworkType
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import com.photostudio.core.network.DiscoveryManager
import com.photostudio.core.network.HttpDesktopApiClient
import com.photostudio.core.network.LanNetworkMonitor
import com.photostudio.core.network.MobileAuthSession
import com.photostudio.core.security.AppPreferencesRepository
import com.photostudio.core.security.PairedSessionStore
import dagger.hilt.EntryPoint
import dagger.hilt.InstallIn
import dagger.hilt.android.EntryPointAccessors
import dagger.hilt.components.SingletonComponent
import kotlinx.coroutines.flow.first

@EntryPoint
@InstallIn(SingletonComponent::class)
interface ReconnectWorkerEntryPoint {
    fun pairedSessionStore(): PairedSessionStore
    fun preferencesRepository(): AppPreferencesRepository
    fun lanNetworkMonitor(): LanNetworkMonitor
    fun httpDesktopApiClient(): HttpDesktopApiClient
    fun discoveryManager(): DiscoveryManager
}

/**
 * After phone restart (`BOOT_COMPLETED`), enqueues a single Wi-Fi-constrained [ReconnectCheckWorker]
 * instead of running background polling loops. Respects manual disconnect, legacy pin guards,
 * and approved LAN signature.
 */
class BootReconnectReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent?) {
        if (intent?.action != Intent.ACTION_BOOT_COMPLETED) return
        val constraints = Constraints.Builder()
            .setRequiredNetworkType(NetworkType.UNMETERED)
            .build()
        val request = OneTimeWorkRequestBuilder<ReconnectCheckWorker>()
            .setConstraints(constraints)
            .build()
        WorkManager.getInstance(context.applicationContext).enqueueUniqueWork(
            BOOT_RECONNECT_WORK_NAME,
            ExistingWorkPolicy.KEEP,
            request,
        )
    }

    companion object {
        private const val BOOT_RECONNECT_WORK_NAME = "photostudio_boot_reconnect"
    }
}

class ReconnectCheckWorker(
    appContext: Context,
    workerParams: WorkerParameters,
) : CoroutineWorker(appContext, workerParams) {

    override suspend fun doWork(): Result {
        val ep = EntryPointAccessors.fromApplication(
            applicationContext,
            ReconnectWorkerEntryPoint::class.java,
        )
        val prefs = ep.preferencesRepository().preferences.first()
        val session = ep.pairedSessionStore().session.value ?: return Result.success()
        if (!prefs.autoReconnectEnabled || session.isMockSession || session.manuallyDisconnected) {
            return Result.success()
        }
        if (!session.hasVerifiedFullSha256Pin || session.requiresLegacyPinMigration) {
            return Result.success()
        }
        val lan = ep.lanNetworkMonitor().currentStatus()
        if (!lan.isWifiOrEthernet || lan.isCellularOnly) {
            return Result.retry()
        }
        if (
            session.approvedLanSignature != null &&
            lan.lanSignature != null &&
            session.approvedLanSignature != lan.lanSignature
        ) {
            return Result.success()
        }

        val http = ep.httpDesktopApiClient()
        val direct = http.checkHealth(session.baseUrl, session.normalizedCertPin)
        if (direct.isSuccess) {
            http.fetchCapabilities(
                MobileAuthSession(
                    baseUrl = session.baseUrl,
                    deviceId = session.deviceId,
                    authToken = session.authToken,
                    certSha256Prefix = session.normalizedCertPin,
                    installationType = session.installationType,
                ),
            )
            return Result.success()
        }

        // Single bounded UDP 8766 lookup strictly pinned to the stored 64-char SHA-256 certificate.
        val candidates = ep.discoveryManager().discoverOnce(2_000L)
        for (candidate in candidates) {
            val candidateUrl = "https://${candidate.ip}:${candidate.port}"
            if (http.checkHealth(candidateUrl, session.normalizedCertPin).isSuccess) {
                ep.pairedSessionStore().updateHostAndPort(
                    newHost = candidate.ip,
                    newPort = candidate.port,
                    newBaseUrl = candidateUrl,
                    lanSignature = lan.lanSignature,
                )
                return Result.success()
            }
        }
        return if (runAttemptCount < 2) Result.retry() else Result.success()
    }
}
