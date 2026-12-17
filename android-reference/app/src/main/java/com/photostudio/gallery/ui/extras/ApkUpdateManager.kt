package com.photostudio.gallery.ui.extras

import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import androidx.core.content.FileProvider
import androidx.core.content.pm.PackageInfoCompat
import com.photostudio.core.model.ApkChannelReleaseDto
import com.photostudio.core.model.ApkManifestResponse
import com.photostudio.core.network.MobileAuthSession
import com.photostudio.core.security.PairedSessionStore
import com.photostudio.gallery.BuildConfig
import com.photostudio.gallery.sync.HttpDesktopApiClientAdapter
import dagger.hilt.android.qualifiers.ApplicationContext
import java.io.File
import java.io.FileOutputStream
import java.security.MessageDigest
import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

sealed interface ApkVerificationResult {
    data class Verified(val apkFile: File, val versionName: String, val versionCode: Long) : ApkVerificationResult
    data class Rejected(val reason: String) : ApkVerificationResult
}

data class ApkArchiveMetadata(
    val packageName: String,
    val versionCode: Long,
    val versionName: String?,
    val signingCertSha256s: Set<String>,
)

interface ApkPackageMetadataInspector {
    val expectedPackageName: String
    val currentVersionCode: Long
    fun inspectArchive(apkFile: File): ApkArchiveMetadata?
    fun installedSigningCertSha256s(): Set<String>
}

class AndroidApkPackageMetadataInspector(
    private val context: Context,
) : ApkPackageMetadataInspector {
    override val expectedPackageName: String
        get() = context.packageName

    override val currentVersionCode: Long
        get() = BuildConfig.VERSION_CODE.toLong()

    override fun inspectArchive(apkFile: File): ApkArchiveMetadata? {
        val pm = context.packageManager
        val flags = PackageManager.GET_SIGNING_CERTIFICATES
        val archiveInfo = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            pm.getPackageArchiveInfo(apkFile.absolutePath, PackageManager.PackageInfoFlags.of(flags.toLong()))
        } else {
            @Suppress("DEPRECATION")
            pm.getPackageArchiveInfo(apkFile.absolutePath, flags)
        } ?: return null

        val signers = archiveInfo.signingInfo?.apkContentsSigners?.map { sig ->
            ApkUpdateManager.sha256Hex(sig.toByteArray())
        }?.toSet().orEmpty()

        return ApkArchiveMetadata(
            packageName = archiveInfo.packageName,
            versionCode = PackageInfoCompat.getLongVersionCode(archiveInfo),
            versionName = archiveInfo.versionName,
            signingCertSha256s = signers,
        )
    }

    override fun installedSigningCertSha256s(): Set<String> {
        val pm = context.packageManager
        val info = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            pm.getPackageInfo(
                context.packageName,
                PackageManager.PackageInfoFlags.of(PackageManager.GET_SIGNING_CERTIFICATES.toLong()),
            )
        } else {
            @Suppress("DEPRECATION")
            pm.getPackageInfo(context.packageName, PackageManager.GET_SIGNING_CERTIFICATES)
        }
        return info.signingInfo?.apkContentsSigners?.map { ApkUpdateManager.sha256Hex(it.toByteArray()) }?.toSet()
            ?: emptySet()
    }
}

@Singleton
class ApkUpdateManager @Inject constructor(
    @param:ApplicationContext private val context: Context,
    private val sessionStore: PairedSessionStore,
    private val apiAdapter: HttpDesktopApiClientAdapter,
) {
    suspend fun fetchManifest(): Result<ApkManifestResponse> = withContext(Dispatchers.IO) {
        runCatching {
            val persisted = sessionStore.session.value ?: error("Pair with PhotoStudio controller first.")
            val session = MobileAuthSession(
                baseUrl = persisted.baseUrl,
                deviceId = persisted.deviceId,
                authToken = persisted.authToken,
                certSha256Prefix = persisted.normalizedCertPin,
                installationType = persisted.installationType,
            )
            apiAdapter.clientFor(persisted).fetchApkManifest(session).getOrThrow()
        }
    }

    suspend fun downloadAndVerifyRelease(
        release: ApkChannelReleaseDto,
        onProgress: (Long, Long) -> Unit = { _, _ -> },
    ): ApkVerificationResult = withContext(Dispatchers.IO) {
        val persisted = sessionStore.session.value
            ?: return@withContext ApkVerificationResult.Rejected("Not paired with controller.")
        val session = MobileAuthSession(
            baseUrl = persisted.baseUrl,
            deviceId = persisted.deviceId,
            authToken = persisted.authToken,
            certSha256Prefix = persisted.normalizedCertPin,
            installationType = persisted.installationType,
        )
        val updatesDir = File(context.filesDir, "apk_updates").apply { mkdirs() }
        val targetApk = File(updatesDir, "photostudio_${release.channel}_${release.versionCode}.apk")
        val existingLen = if (targetApk.exists()) targetApk.length() else 0L

        val downloadRes = runCatching {
            FileOutputStream(targetApk, existingLen > 0L && existingLen < release.sizeBytes).use { out ->
                apiAdapter.clientFor(persisted).downloadApkBinary(
                    session = session,
                    channel = release.channel,
                    outputStream = out,
                    resumeOffsetBytes = if (existingLen > 0L && existingLen < release.sizeBytes) existingLen else 0L,
                    onProgress = onProgress,
                ).getOrThrow()
            }
        }
        if (downloadRes.isFailure) {
            return@withContext ApkVerificationResult.Rejected(
                "APK download failed: ${downloadRes.exceptionOrNull()?.message}",
            )
        }

        verifyDownloadedApkFile(targetApk, release.sha256, release.signingCertSha256)
    }

    fun verifyDownloadedApkFile(
        apkFile: File,
        expectedSha256: String,
        expectedSigningCertSha256: String?,
        inspector: ApkPackageMetadataInspector = AndroidApkPackageMetadataInspector(context),
    ): ApkVerificationResult {
        return verifyApkFileWithInspector(
            apkFile = apkFile,
            expectedSha256 = expectedSha256,
            expectedSigningCertSha256 = expectedSigningCertSha256,
            inspector = inspector,
        )
    }

    fun buildInstallIntent(apkFile: File): Intent {
        val uri = FileProvider.getUriForFile(context, "${context.packageName}.fileprovider", apkFile)
        return Intent(Intent.ACTION_VIEW).apply {
            setDataAndType(uri, "application/vnd.android.package-archive")
            addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
            addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        }
    }

    companion object {
        fun verifyApkFileWithInspector(
            apkFile: File,
            expectedSha256: String,
            expectedSigningCertSha256: String?,
            inspector: ApkPackageMetadataInspector,
        ): ApkVerificationResult {
            if (!apkFile.exists()) return ApkVerificationResult.Rejected("APK file does not exist.")

            val actualSha256 = sha256Hex(apkFile.readBytes())
            if (!actualSha256.equals(expectedSha256.trim(), ignoreCase = true)) {
                apkFile.delete()
                return ApkVerificationResult.Rejected("APK SHA-256 mismatch.")
            }

            val archiveInfo = inspector.inspectArchive(apkFile)
            if (archiveInfo == null) {
                apkFile.delete()
                return ApkVerificationResult.Rejected("Unable to parse APK package archive.")
            }

            if (archiveInfo.packageName != inspector.expectedPackageName) {
                apkFile.delete()
                return ApkVerificationResult.Rejected("Package ID mismatch (${archiveInfo.packageName}).")
            }

            if (archiveInfo.versionCode < inspector.currentVersionCode) {
                apkFile.delete()
                return ApkVerificationResult.Rejected(
                    "Downgrade blocked (archive ${archiveInfo.versionCode} < ${inspector.currentVersionCode}).",
                )
            }

            val installedCertDigests = inspector.installedSigningCertSha256s().map { it.lowercase() }.toSet()
            val archiveCertDigests = archiveInfo.signingCertSha256s.map { it.lowercase() }.toSet()
            if (archiveCertDigests.isEmpty()) {
                apkFile.delete()
                return ApkVerificationResult.Rejected("APK archive has no signing certificates.")
            }

            val signerMatchesInstalled = archiveCertDigests.any { it in installedCertDigests }
            if (installedCertDigests.isNotEmpty() && !signerMatchesInstalled) {
                apkFile.delete()
                return ApkVerificationResult.Rejected("APK signing certificate does not match installed PhotoStudio certificate.")
            }

            if (!expectedSigningCertSha256.isNullOrBlank()) {
                val normalizedExpected = expectedSigningCertSha256.replace(":", "").trim().lowercase()
                if (archiveCertDigests.none { it == normalizedExpected }) {
                    apkFile.delete()
                    return ApkVerificationResult.Rejected("APK signer mismatch with manifest signing_cert_sha256.")
                }
            }

            return ApkVerificationResult.Verified(
                apkFile = apkFile,
                versionName = archiveInfo.versionName ?: "unknown",
                versionCode = archiveInfo.versionCode,
            )
        }

        fun sha256Hex(bytes: ByteArray): String {
            return MessageDigest.getInstance("SHA-256")
                .digest(bytes)
                .joinToString("") { "%02x".format(it) }
        }
    }
}
