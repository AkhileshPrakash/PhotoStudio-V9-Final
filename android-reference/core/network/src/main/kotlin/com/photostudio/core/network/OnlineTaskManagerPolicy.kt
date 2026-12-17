package com.photostudio.core.network

import java.net.URI
import java.util.Locale

/**
 * Security policy and endpoint builder for the Online Task Manager (WAN / Tailscale).
 *
 * Enforces strict invariants:
 * - Cleartext HTTP is rejected for WAN hosts (HTTPS required; loopback allowed only for tests).
 * - Private Vault routes (`/private`) and bulk media endpoints (`/media/download`, `/media/stream`)
 *   are strictly blocked over the WAN Task Manager channel.
 */
object OnlineTaskManagerPolicy {
    private const val DEFAULT_PORT = 8772

    private val BLOCKED_WAN_PATH_PREFIXES = listOf(
        "/api/mobile/v1/private",
        "/api/mobile/v1/media/download",
        "/api/mobile/v1/media/stream",
        "/private",
        "/vault",
    )

    fun resolveBaseUrl(customUrl: String, pairedHost: String?): Result<String> {
        val trimmed = customUrl.trim()
        val candidate = if (trimmed.isNotEmpty()) {
            if (trimmed.contains("://")) trimmed else "https://$trimmed"
        } else {
            val host = pairedHost?.trim().orEmpty()
            if (host.isEmpty()) {
                return Result.failure(IllegalArgumentException("No controller host or Online Task Manager URL configured."))
            }
            "https://$host"
        }

        val uri = runCatching { URI(candidate) }.getOrElse {
            return Result.failure(IllegalArgumentException("Invalid Online Task Manager URL: $candidate"))
        }

        val scheme = uri.scheme?.lowercase(Locale.US).orEmpty()
        val host = uri.host?.lowercase(Locale.US).orEmpty()
        if (host.isBlank()) {
            return Result.failure(IllegalArgumentException("Online Task Manager URL has no valid host."))
        }
        val isLoopback = host == "127.0.0.1" || host == "localhost" || host.trim('[', ']') == "::1"
        if (scheme != "https" && !(scheme == "http" && isLoopback)) {
            return Result.failure(
                SecurityException("Cleartext HTTP is blocked for WAN Online Task Manager; HTTPS is required."),
            )
        }

        if (uri.userInfo != null || (uri.rawPath != null && uri.rawPath.isNotEmpty() && uri.rawPath != "/") ||
            uri.rawQuery != null || uri.rawFragment != null || uri.port == 0 || uri.port > 65535) {
            return Result.failure(IllegalArgumentException("Enter a host and optional port only."))
        }
        val port = if (uri.port > 0) uri.port else DEFAULT_PORT
        val authorityHost = if (host.contains(':') && !host.startsWith("[")) "[$host]" else host
        return Result.success("$scheme://$authorityHost:$port")
    }

    fun isPathAllowedOnWan(path: String): Boolean {
        val normalized = path.trim().lowercase(Locale.US)
        return BLOCKED_WAN_PATH_PREFIXES.none { prefix ->
            normalized == prefix || normalized.startsWith("$prefix/") || normalized.startsWith("$prefix?")
        }
    }

    fun buildSafeEndpoint(baseUrl: String, relativeApiPath: String): Result<String> {
        val cleanPath = if (relativeApiPath.startsWith("/")) relativeApiPath else "/$relativeApiPath"
        if (!isPathAllowedOnWan(cleanPath)) {
            return Result.failure(
                SecurityException("Route '$cleanPath' is blocked over the Online Task Manager WAN channel."),
            )
        }
        return Result.success("${baseUrl.trimEnd('/')}$cleanPath")
    }
}
