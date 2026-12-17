package com.photostudio.core.network

import com.photostudio.core.model.ContractVersion
import com.photostudio.core.model.QrPairingPayload
import java.io.IOException
import java.util.concurrent.ConcurrentHashMap
import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.serialization.json.Json
import okhttp3.Call
import okhttp3.HttpUrl
import okhttp3.HttpUrl.Companion.toHttpUrl
import okhttp3.HttpUrl.Companion.toHttpUrlOrNull
import okhttp3.OkHttpClient
import okhttp3.Request

/**
 * Manages TLS-pinned [OkHttpClient] instances per paired desktop controller and implements
 * [Call.Factory] for Coil 3 thumbnails and Media3 ExoPlayer video streaming.
 *
 * Security invariants:
 * - Non-loopback connections MUST use HTTPS with full 64-character SHA-256 certificate pinning.
 * - Cleartext HTTP is rejected for LAN/WAN hosts and permitted only for loopback mock testing.
 * - `X-PhotoStudio-Mobile-*` headers are injected ONLY when the target scheme/host/port match
 *   the active paired session AND TLS pinning resolves cleanly (never silently downgrading to
 *   an unpinned client).
 */
@Singleton
class PinnedOkHttpRegistry @Inject constructor(
    private val factory: OkHttpClientFactory,
) : Call.Factory {

    private val baseClient: OkHttpClient = factory.createBaseClient()
    private val pinnedClients = ConcurrentHashMap<String, OkHttpClient>()
    private val json = Json { ignoreUnknownKeys = true }

    @Volatile
    var activeSession: MobileAuthSession? = null

    fun clientFor(baseUrl: String, certSha256: String?): OkHttpClient {
        val parsed = baseUrl.trimEnd('/').toHttpUrl()
        if (parsed.scheme.equals("http", ignoreCase = true)) {
            require(isLoopbackHost(parsed.host)) {
                "Non-loopback controller URLs must use HTTPS with full 64-character SHA-256 certificate pinning"
            }
            return baseClient
        }
        require(parsed.scheme.equals("https", ignoreCase = true)) {
            "Unsupported controller URL scheme: ${parsed.scheme}"
        }
        val rawPin = certSha256?.takeIf { it.isNotBlank() }
            ?: throw IllegalArgumentException("HTTPS controller requires full 64-character SHA-256 fingerprint")
        val normalized = OkHttpClientFactory.normalizeFingerprint(rawPin)
        require(OkHttpClientFactory.isValidFullSha256(normalized)) {
            "HTTPS controller requires full 64-character SHA-256 fingerprint (got ${normalized.length} chars)"
        }
        val cacheKey = "${parsed.host.lowercase()}:${parsed.port}|$normalized"
        return pinnedClients.getOrPut(cacheKey) {
            factory.createPinnedTlsClient(parsed.host, normalized)
        }
    }

    /**
     * Creates a single-use bootstrap TLS client for QR pairing when the QR payload carries a
     * 16..63-char prefix, invoking [onLeafVerifiedSha256] with the verified full 64-char SHA-256.
     */
    fun bootstrapPairClient(
        baseUrl: String,
        certSha256OrPrefix: String?,
        onLeafVerifiedSha256: (String) -> Unit,
    ): OkHttpClient {
        val parsed = baseUrl.trimEnd('/').toHttpUrl()
        if (parsed.scheme.equals("http", ignoreCase = true)) {
            require(isLoopbackHost(parsed.host)) {
                "Non-loopback controller URLs must use HTTPS with SHA-256 certificate pinning"
            }
            return baseClient
        }
        require(parsed.scheme.equals("https", ignoreCase = true)) {
            "Unsupported controller URL scheme: ${parsed.scheme}"
        }
        val rawPin = certSha256OrPrefix?.takeIf { it.isNotBlank() }
            ?: throw IllegalArgumentException("HTTPS QR bootstrap requires cert_sha256 or cert_sha256_prefix")
        return factory.createQrBootstrapTlsClient(parsed.host, rawPin, onLeafVerifiedSha256)
    }

    fun clientForSession(session: MobileAuthSession): OkHttpClient {
        return clientFor(session.baseUrl, session.certSha256Prefix)
    }

    override fun newCall(request: Request): Call {
        val session = activeSession
        if (session != null && matchesSessionOrigin(request.url, session.baseUrl)) {
            val client = try {
                clientForSession(session)
            } catch (err: Throwable) {
                return failingClient("Blocked unpinned controller request: ${err.message}", err).newCall(request)
            }
            val authedRequest = request.newBuilder().apply {
                if (request.header(ContractVersion.HEADER_DEVICE_ID) == null) {
                    header(ContractVersion.HEADER_DEVICE_ID, session.deviceId)
                }
                if (request.header(ContractVersion.HEADER_AUTH_TOKEN) == null) {
                    header(ContractVersion.HEADER_AUTH_TOKEN, session.authToken)
                }
            }.build()
            return client.newCall(authedRequest)
        }
        return baseClient.newCall(request)
    }

    fun parseQrPairingPayload(rawText: String): Result<QrPairingPayload> {
        return runCatching {
            val trimmed = rawText.trim()
            val payload = json.decodeFromString<QrPairingPayload>(trimmed)
            require(payload.host.isNotBlank()) { "QR payload missing host" }
            require(payload.code.isNotBlank()) { "QR payload missing pairing code" }
            require(payload.port in 1..65535) { "QR payload port out of range" }
            val effectivePin = payload.effectiveCertPin()
            require(OkHttpClientFactory.isValidPrefixOrFull(effectivePin)) {
                "QR payload certificate pin must be ${OkHttpClientFactory.LEGACY_PIN_PREFIX_HEX_LENGTH}..${OkHttpClientFactory.FULL_SHA256_HEX_LENGTH} hex chars"
            }
            payload
        }
    }

    private fun failingClient(message: String, cause: Throwable): OkHttpClient {
        return baseClient.newBuilder()
            .addInterceptor { throw IOException(message, cause) }
            .build()
    }

    private fun matchesSessionOrigin(url: HttpUrl, baseUrl: String): Boolean {
        val base = baseUrl.trimEnd('/').toHttpUrlOrNull() ?: return false
        return url.scheme.equals(base.scheme, ignoreCase = true) &&
            url.host.equals(base.host, ignoreCase = true) &&
            url.port == base.port
    }

    companion object {
        fun isLoopbackHost(host: String): Boolean {
            return host == "127.0.0.1" || host.equals("localhost", ignoreCase = true) || host == "::1"
        }
    }
}
