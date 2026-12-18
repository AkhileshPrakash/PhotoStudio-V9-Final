package com.photostudio.core.network

import android.annotation.SuppressLint
import java.security.MessageDigest
import java.security.SecureRandom
import java.security.cert.CertificateException
import java.security.cert.X509Certificate
import java.util.concurrent.TimeUnit
import javax.inject.Inject
import javax.inject.Singleton
import javax.net.ssl.SSLContext
import javax.net.ssl.TrustManager
import javax.net.ssl.X509TrustManager
import okhttp3.ConnectionSpec
import okhttp3.OkHttpClient
import okhttp3.TlsVersion

@Singleton
class OkHttpClientFactory @Inject constructor() {

    fun createBaseClient(): OkHttpClient {
        return OkHttpClient.Builder()
            .connectTimeout(10, TimeUnit.SECONDS)
            .readTimeout(30, TimeUnit.SECONDS)
            .writeTimeout(30, TimeUnit.SECONDS)
            .retryOnConnectionFailure(true)
            .build()
    }

    /**
     * Creates an HTTPS [OkHttpClient] strictly pinned to the desktop controller's full
     * 64-character SHA-256 certificate fingerprint using TLS 1.2+.
     */
    fun createPinnedTlsClient(
        expectedHost: String,
        certSha256: String,
    ): OkHttpClient {
        val normalized = normalizeFingerprint(certSha256)
        require(isValidFullSha256(normalized)) {
            "cert_sha256 must be a valid $FULL_SHA256_HEX_LENGTH-character hexadecimal SHA-256 fingerprint"
        }

        @SuppressLint("CustomX509TrustManager")
        val pinTrustManager = object : X509TrustManager {
            override fun checkClientTrusted(chain: Array<out X509Certificate>?, authType: String?) {
                throw CertificateException("Client certificate authentication is not supported")
            }

            override fun checkServerTrusted(chain: Array<out X509Certificate>?, authType: String?) {
                val leaf = chain?.firstOrNull()
                    ?: throw CertificateException("Empty server certificate chain")
                leaf.checkValidity()
                val leafHex = computeCertSha256Hex(leaf)
                if (!leafHex.equals(normalized, ignoreCase = true)) {
                    throw CertificateException(
                        "Server certificate SHA-256 mismatch (expected=$normalized, actual=$leafHex)",
                    )
                }
            }

            override fun getAcceptedIssuers(): Array<X509Certificate> = emptyArray()
        }

        return buildPinnedClient(expectedHost, pinTrustManager)
    }

    /**
     * Bootstrap-only TLS client used exclusively during QR pairing when the QR payload supplies
     * a 16..63-character `cert_sha256_prefix`. Verifies the prefix and captures the full
     * 64-character leaf certificate SHA-256 fingerprint so it can be permanently pinned.
     */
    fun createQrBootstrapTlsClient(
        expectedHost: String,
        certSha256OrPrefix: String,
        onLeafVerifiedSha256: (String) -> Unit,
    ): OkHttpClient {
        val normalized = normalizeFingerprint(certSha256OrPrefix)
        require(isValidPrefixOrFull(normalized)) {
            "QR cert_sha256_prefix must be $LEGACY_PIN_PREFIX_HEX_LENGTH..$FULL_SHA256_HEX_LENGTH hex characters"
        }

        @SuppressLint("CustomX509TrustManager")
        val bootstrapTrustManager = object : X509TrustManager {
            override fun checkClientTrusted(chain: Array<out X509Certificate>?, authType: String?) {
                throw CertificateException("Client certificate authentication is not supported")
            }

            override fun checkServerTrusted(chain: Array<out X509Certificate>?, authType: String?) {
                val leaf = chain?.firstOrNull()
                    ?: throw CertificateException("Empty server certificate chain")
                leaf.checkValidity()
                val leafHex = computeCertSha256Hex(leaf)
                val matches = if (normalized.length == FULL_SHA256_HEX_LENGTH) {
                    leafHex.equals(normalized, ignoreCase = true)
                } else {
                    leafHex.startsWith(normalized, ignoreCase = true)
                }
                if (!matches) {
                    throw CertificateException(
                        "QR bootstrap certificate SHA-256 mismatch (expected=$normalized, actual=$leafHex)",
                    )
                }
                onLeafVerifiedSha256(leafHex)
            }

            override fun getAcceptedIssuers(): Array<X509Certificate> = emptyArray()
        }

        return buildPinnedClient(expectedHost, bootstrapTrustManager)
    }

    private fun buildPinnedClient(
        expectedHost: String,
        trustManager: X509TrustManager,
    ): OkHttpClient {
        val sslContext = SSLContext.getInstance("TLS").apply {
            init(null, arrayOf<TrustManager>(trustManager), SecureRandom())
        }

        val modernTlsSpec = ConnectionSpec.Builder(ConnectionSpec.MODERN_TLS)
            .tlsVersions(TlsVersion.TLS_1_3, TlsVersion.TLS_1_2)
            .build()

        return OkHttpClient.Builder()
            .sslSocketFactory(sslContext.socketFactory, trustManager)
            .hostnameVerifier { hostname, session ->
                hostname.equals(expectedHost, ignoreCase = true) && session.isValid
            }
            .connectionSpecs(listOf(modernTlsSpec))
            .connectTimeout(10, TimeUnit.SECONDS)
            .readTimeout(30, TimeUnit.SECONDS)
            .writeTimeout(30, TimeUnit.SECONDS)
            .retryOnConnectionFailure(true)
            .build()
    }

    fun computeCertSha256Hex(certificate: X509Certificate): String {
        val digest = MessageDigest.getInstance("SHA-256").digest(certificate.encoded)
        return digest.joinToString("") { byte -> "%02x".format(byte) }
    }

    fun computeCertSha256Fingerprint(certificate: X509Certificate): String {
        val digest = MessageDigest.getInstance("SHA-256").digest(certificate.encoded)
        return digest.joinToString(":") { byte -> "%02X".format(byte) }
    }

    companion object {
        const val FULL_SHA256_HEX_LENGTH = 64
        const val LEGACY_PIN_PREFIX_HEX_LENGTH = 16
        const val MIN_PIN_PREFIX_HEX_LENGTH = LEGACY_PIN_PREFIX_HEX_LENGTH

        fun normalizeFingerprint(raw: String): String {
            return raw.replace(":", "").replace(" ", "").trim().lowercase()
        }

        fun isValidFullSha256(raw: String): Boolean {
            val normalized = normalizeFingerprint(raw)
            return normalized.length == FULL_SHA256_HEX_LENGTH && normalized.all(::isHexChar)
        }

        fun isValidPrefixOrFull(raw: String): Boolean {
            val normalized = normalizeFingerprint(raw)
            return normalized.length in LEGACY_PIN_PREFIX_HEX_LENGTH..FULL_SHA256_HEX_LENGTH &&
                normalized.all(::isHexChar)
        }

        private fun isHexChar(ch: Char): Boolean {
            return ch in '0'..'9' || ch in 'a'..'f' || ch in 'A'..'F'
        }
    }
}
