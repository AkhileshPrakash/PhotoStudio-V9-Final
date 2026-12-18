package com.photostudio.gallery.cast

import android.content.Context
import android.net.Uri
import androidx.core.net.toUri
import com.photostudio.core.model.MediaItem
import com.photostudio.core.model.MediaSourceType
import com.photostudio.core.model.MediaType
import dagger.hilt.android.qualifiers.ApplicationContext
import java.io.BufferedInputStream
import java.io.BufferedOutputStream
import java.io.File
import java.io.FileInputStream
import java.io.InputStream
import java.net.Inet4Address
import java.net.NetworkInterface
import java.net.ServerSocket
import java.net.Socket
import java.nio.charset.StandardCharsets
import java.util.UUID
import java.util.concurrent.ExecutorService
import java.util.concurrent.Executors
import javax.inject.Inject
import javax.inject.Singleton

data class StagedCastMedia(
    val url: String,
    val token: String,
    val mimeType: String,
    val title: String,
    val isVideo: Boolean,
)

/**
 * Ephemeral single-item LAN HTTP media server for Cast and DLNA receivers.
 *
 * Security invariants:
 * - Serves ONLY a single staged non-private local item at a time under `/cast/<random-uuid>/<name>`.
 * - Explicitly rejects Private Vault items, app-private files, and remote PC controller URLs
 *   so controller credentials (`X-PhotoStudio-Mobile-*`) are never leaked to external renderers.
 * - Immediately invalidates tokens and closes sockets on [stop].
 */
@Singleton
class LocalCastMediaServer @Inject constructor(
    @param:ApplicationContext private val context: Context,
) {
    private val lock = Any()
    private var serverSocket: ServerSocket? = null
    private var acceptThread: Thread? = null
    private var workerPool: ExecutorService? = null

    @Volatile
    private var activeItem: ActiveStagedItem? = null

    private data class ActiveStagedItem(
        val token: String,
        val safeFileName: String,
        val uri: Uri,
        val mimeType: String,
        val sizeBytes: Long,
    )

    fun stageMedia(
        item: MediaItem,
        isVaultOrPrivate: Boolean = false,
        allowLoopbackFallback: Boolean = false,
    ): Result<StagedCastMedia> = runCatching {
        require(!isVaultOrPrivate) {
            "Private Vault media cannot be cast over the local network."
        }
        require(item.sourceType == MediaSourceType.LOCAL) {
            "Download PC media to your phone before casting so controller credentials are never exposed."
        }
        val uriString = item.contentUri.trim()
        require(
            !uriString.startsWith("http://", ignoreCase = true) &&
                !uriString.startsWith("https://", ignoreCase = true),
        ) {
            "Credentialed HTTP/HTTPS streams cannot be relayed to external Cast/DLNA devices."
        }
        require(!isPrivateInternalUri(uriString)) {
            "App-private vault or update files cannot be exposed to external devices."
        }

        val hostIp = findLanIpv4Address()
            ?: if (allowLoopbackFallback) "127.0.0.1" else error("Connect to Wi-Fi before casting to a LAN device.")

        val port = ensureServerStarted()
        val token = UUID.randomUUID().toString().replace("-", "")
        val safeName = item.displayName
            .replace(Regex("[^A-Za-z0-9._-]"), "_")
            .ifBlank { if (item.mediaType == MediaType.VIDEO) "video.mp4" else "photo.jpg" }

        activeItem = ActiveStagedItem(
            token = token,
            safeFileName = safeName,
            uri = uriString.toUri(),
            mimeType = item.mimeType.ifBlank {
                if (item.mediaType == MediaType.VIDEO) "video/mp4" else "image/jpeg"
            },
            sizeBytes = item.sizeBytes,
        )

        StagedCastMedia(
            url = "http://$hostIp:$port/cast/$token/$safeName",
            token = token,
            mimeType = activeItem!!.mimeType,
            title = item.displayName,
            isVideo = item.mediaType == MediaType.VIDEO,
        )
    }

    fun isTokenActive(token: String): Boolean = activeItem?.token == token

    fun stop() {
        activeItem = null
        synchronized(lock) {
            runCatching { serverSocket?.close() }
            serverSocket = null
            acceptThread?.interrupt()
            acceptThread = null
            workerPool?.shutdownNow()
            workerPool = null
        }
    }

    private fun ensureServerStarted(): Int {
        synchronized(lock) {
            val existing = serverSocket
            if (existing != null && !existing.isClosed) {
                return existing.localPort
            }
            val ss = ServerSocket(0)
            serverSocket = ss
            val pool = Executors.newCachedThreadPool()
            workerPool = pool
            acceptThread = Thread {
                while (!ss.isClosed && !Thread.currentThread().isInterrupted) {
                    val client = runCatching { ss.accept() }.getOrNull() ?: break
                    pool.execute { handleConnection(client) }
                }
            }.apply {
                name = "photostudio-cast-http"
                isDaemon = true
                start()
            }
            return ss.localPort
        }
    }

    private fun handleConnection(socket: Socket) {
        socket.use { sock ->
            runCatching {
                sock.soTimeout = 15_000
                val reader = BufferedInputStream(sock.getInputStream())
                val headerBytes = readHeaderBlock(reader)
                val headerText = String(headerBytes, StandardCharsets.US_ASCII)
                val lines = headerText.split("\r\n")
                val requestLine = lines.firstOrNull().orEmpty().split(' ')
                if (requestLine.size < 2) {
                    writeStatus(sock, 400, "Bad Request")
                    return
                }
                val method = requestLine[0].uppercase()
                val rawPath = requestLine[1].substringBefore('?')
                if (method != "GET" && method != "HEAD") {
                    writeStatus(sock, 405, "Method Not Allowed")
                    return
                }
                if (rawPath.contains("..")) {
                    writeStatus(sock, 403, "Forbidden")
                    return
                }

                val staged = activeItem
                if (staged == null) {
                    writeStatus(sock, 404, "Not Found")
                    return
                }
                val expectedPrefix = "/cast/${staged.token}/"
                if (!rawPath.startsWith(expectedPrefix)) {
                    writeStatus(sock, 403, "Forbidden")
                    return
                }

                val totalLength = resolveContentLength(staged)
                val rangeHeader = lines.firstOrNull { it.startsWith("Range:", ignoreCase = true) }
                    ?.substringAfter(':')
                    ?.trim()
                val parsedRange = parseByteRange(rangeHeader, totalLength)

                val out = BufferedOutputStream(sock.getOutputStream())
                if (parsedRange != null && totalLength > 0L) {
                    val (start, end) = parsedRange
                    val contentLen = (end - start + 1L).coerceAtLeast(0L)
                    val headers = buildString {
                        append("HTTP/1.1 206 Partial Content\r\n")
                        append("Content-Type: ${staged.mimeType}\r\n")
                        append("Accept-Ranges: bytes\r\n")
                        append("Content-Range: bytes $start-$end/$totalLength\r\n")
                        append("Content-Length: $contentLen\r\n")
                        append("Connection: close\r\n\r\n")
                    }
                    out.write(headers.toByteArray(StandardCharsets.US_ASCII))
                    if (method == "GET") {
                        streamSlice(staged.uri, start, contentLen, out)
                    }
                    out.flush()
                } else {
                    val headers = buildString {
                        append("HTTP/1.1 200 OK\r\n")
                        append("Content-Type: ${staged.mimeType}\r\n")
                        append("Accept-Ranges: bytes\r\n")
                        if (totalLength > 0L) {
                            append("Content-Length: $totalLength\r\n")
                        }
                        append("Connection: close\r\n\r\n")
                    }
                    out.write(headers.toByteArray(StandardCharsets.US_ASCII))
                    if (method == "GET") {
                        streamSlice(staged.uri, 0L, if (totalLength > 0L) totalLength else Long.MAX_VALUE, out)
                    }
                    out.flush()
                }
            }
        }
    }

    private fun resolveContentLength(staged: ActiveStagedItem): Long {
        if (staged.uri.scheme == "file") {
            val f = staged.uri.path?.let { File(it) }
            if (f != null && f.exists()) return f.length()
        }
        val afdLen = runCatching {
            context.contentResolver.openAssetFileDescriptor(staged.uri, "r")?.use { it.length }
        }.getOrNull() ?: -1L
        if (afdLen > 0L) return afdLen
        return staged.sizeBytes
    }

    private fun streamSlice(uri: Uri, startOffset: Long, bytesToWrite: Long, out: BufferedOutputStream) {
        openStreamForUri(uri)?.use { stream ->
            skipExact(stream, startOffset)
            var remaining = bytesToWrite
            val buf = ByteArray(32 * 1024)
            while (remaining > 0L) {
                val maxRead = minOf(buf.size.toLong(), remaining).toInt()
                val read = stream.read(buf, 0, maxRead)
                if (read <= 0) break
                out.write(buf, 0, read)
                remaining -= read
            }
        }
    }

    private fun openStreamForUri(uri: Uri): InputStream? {
        if (uri.scheme == "file") {
            val path = uri.path ?: return null
            return FileInputStream(File(path))
        }
        return context.contentResolver.openInputStream(uri)
    }

    private fun skipExact(stream: InputStream, offset: Long) {
        var remaining = offset
        val discard = ByteArray(16 * 1024)
        while (remaining > 0L) {
            val read = stream.read(discard, 0, minOf(discard.size.toLong(), remaining).toInt())
            if (read <= 0) break
            remaining -= read
        }
    }

    private fun readHeaderBlock(input: InputStream): ByteArray {
        val out = ArrayList<Byte>(512)
        var state = 0
        while (out.size < 16_384) {
            val b = input.read()
            if (b < 0) break
            out.add(b.toByte())
            state = when {
                state == 0 && b == '\r'.code -> 1
                state == 1 && b == '\n'.code -> 2
                state == 2 && b == '\r'.code -> 3
                state == 3 && b == '\n'.code -> break
                else -> 0
            }
        }
        return out.toByteArray()
    }

    private fun writeStatus(sock: Socket, code: Int, text: String) {
        val resp = "HTTP/1.1 $code $text\r\nContent-Length: 0\r\nConnection: close\r\n\r\n"
        sock.getOutputStream().write(resp.toByteArray(StandardCharsets.US_ASCII))
        sock.getOutputStream().flush()
    }

    companion object {
        fun isPrivateInternalUri(uriString: String): Boolean {
            val lower = uriString.lowercase()
            return lower.contains("/vault") ||
                lower.contains("private_vault") ||
                lower.contains("apk_updates") ||
                lower.contains("photostudio_private")
        }

        fun parseByteRange(rangeHeader: String?, totalLength: Long): Pair<Long, Long>? {
            if (rangeHeader.isNullOrBlank() || totalLength <= 0L) return null
            if (!rangeHeader.startsWith("bytes=", ignoreCase = true)) return null
            val spec = rangeHeader.substringAfter('=').substringBefore(',').trim()
            val startStr = spec.substringBefore('-')
            val endStr = spec.substringAfter('-', "")
            val start = startStr.toLongOrNull() ?: return null
            val end = endStr.toLongOrNull()?.coerceAtMost(totalLength - 1) ?: (totalLength - 1)
            if (start < 0 || start > end) return null
            return start to end
        }

        fun findLanIpv4Address(): String? {
            return runCatching {
                val nifs = NetworkInterface.getNetworkInterfaces()
                while (nifs.hasMoreElements()) {
                    val nif = nifs.nextElement()
                    if (!nif.isUp || nif.isLoopback) continue
                    val addrs = nif.inetAddresses
                    while (addrs.hasMoreElements()) {
                        val addr = addrs.nextElement()
                        if (addr is Inet4Address && !addr.isLoopbackAddress && addr.isSiteLocalAddress) {
                            return addr.hostAddress
                        }
                    }
                }
                null
            }.getOrNull()
        }
    }
}
