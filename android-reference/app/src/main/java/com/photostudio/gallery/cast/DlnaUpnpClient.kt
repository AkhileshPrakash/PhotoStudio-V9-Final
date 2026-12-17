package com.photostudio.gallery.cast

import java.io.ByteArrayOutputStream
import java.io.StringReader
import java.net.DatagramPacket
import java.net.DatagramSocket
import java.net.InetAddress
import java.net.InetSocketAddress
import java.net.Socket
import java.net.SocketTimeoutException
import java.net.URI
import java.nio.charset.StandardCharsets
import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.xmlpull.v1.XmlPullParser
import org.xmlpull.v1.XmlPullParserFactory

data class DlnaRenderer(
    val udn: String,
    val friendlyName: String,
    val locationUrl: String,
    val controlUrl: String,
    val serviceType: String = DlnaUpnpClient.AV_TRANSPORT_SERVICE_TYPE,
)

/**
 * Pure-Kotlin DLNA / UPnP SSDP discovery and SOAP AVTransport controller.
 *
 * Security & network policy:
 * - Strictly restricted to RFC-1918 / link-local LAN endpoints (`isPrivateLanHttpUrl`) so
 *   SSDP responses cannot trigger SSRF against public or loopback targets.
 * - Uses direct [Socket] HTTP/1.1 on validated private LAN IPs so `network_security_config.xml`
 *   remains strictly HTTPS-only globally.
 */
@Singleton
class DlnaUpnpClient @Inject constructor() {

    suspend fun discoverRenderers(timeoutMs: Long = 2_200L): List<DlnaRenderer> = withContext(Dispatchers.IO) {
        val locations = LinkedHashSet<String>()
        runCatching {
            DatagramSocket().use { socket ->
                socket.soTimeout = 700
                val group = InetAddress.getByName(SSDP_MULTICAST_ADDR)
                for (st in listOf(MEDIA_RENDERER_TARGET, AV_TRANSPORT_SERVICE_TYPE)) {
                    val mSearch = buildString {
                        append("M-SEARCH * HTTP/1.1\r\n")
                        append("HOST: $SSDP_MULTICAST_ADDR:$SSDP_PORT\r\n")
                        append("MAN: \"ssdp:discover\"\r\n")
                        append("MX: 2\r\n")
                        append("ST: $st\r\n\r\n")
                    }.toByteArray(StandardCharsets.UTF_8)
                    val packet = DatagramPacket(mSearch, mSearch.size, group, SSDP_PORT)
                    runCatching { socket.send(packet) }
                }

                val deadline = System.currentTimeMillis() + timeoutMs.coerceIn(500L, 5_000L)
                val buf = ByteArray(4096)
                while (System.currentTimeMillis() < deadline) {
                    val incoming = DatagramPacket(buf, buf.size)
                    try {
                        socket.receive(incoming)
                        val text = String(incoming.data, incoming.offset, incoming.length, StandardCharsets.UTF_8)
                        val loc = parseSsdpLocation(text)
                        if (loc != null && isPrivateLanHttpUrl(loc)) {
                            locations.add(loc)
                        }
                    } catch (_: SocketTimeoutException) {
                        // Continue until deadline
                    }
                }
            }
        }

        val renderers = LinkedHashMap<String, DlnaRenderer>()
        for (location in locations) {
            val xml = runCatching { fetchLanHttpText(location) }.getOrNull() ?: continue
            val parsed = parseDeviceDescriptionXml(xml, location) ?: continue
            if (isPrivateLanHttpUrl(parsed.controlUrl)) {
                renderers[parsed.udn] = parsed
            }
        }
        renderers.values.toList()
    }

    suspend fun playMedia(
        renderer: DlnaRenderer,
        mediaUrl: String,
        title: String,
        mimeType: String,
        isVideo: Boolean,
    ): Result<Unit> = withContext(Dispatchers.IO) {
        runCatching {
            require(isPrivateLanHttpUrl(renderer.controlUrl)) {
                "Blocked non-LAN DLNA control URL"
            }
            val setUriSoap = buildSetAvTransportUriSoap(
                serviceType = renderer.serviceType,
                mediaUrl = mediaUrl,
                title = title,
                mimeType = mimeType,
                isVideo = isVideo,
            )
            sendSoapAction(
                controlUrl = renderer.controlUrl,
                serviceType = renderer.serviceType,
                action = "SetAVTransportURI",
                soapBody = setUriSoap,
            )
            val playSoap = buildSimpleControlSoap(
                serviceType = renderer.serviceType,
                action = "Play",
                includeSpeed = true,
            )
            sendSoapAction(
                controlUrl = renderer.controlUrl,
                serviceType = renderer.serviceType,
                action = "Play",
                soapBody = playSoap,
            )
        }
    }

    suspend fun pause(renderer: DlnaRenderer): Result<Unit> = withContext(Dispatchers.IO) {
        runCatching {
            require(isPrivateLanHttpUrl(renderer.controlUrl)) { "Blocked non-LAN DLNA control URL" }
            sendSoapAction(
                controlUrl = renderer.controlUrl,
                serviceType = renderer.serviceType,
                action = "Pause",
                soapBody = buildSimpleControlSoap(renderer.serviceType, "Pause"),
            )
        }
    }

    suspend fun resume(renderer: DlnaRenderer): Result<Unit> = withContext(Dispatchers.IO) {
        runCatching {
            require(isPrivateLanHttpUrl(renderer.controlUrl)) { "Blocked non-LAN DLNA control URL" }
            sendSoapAction(
                controlUrl = renderer.controlUrl,
                serviceType = renderer.serviceType,
                action = "Play",
                soapBody = buildSimpleControlSoap(renderer.serviceType, "Play", includeSpeed = true),
            )
        }
    }

    suspend fun stop(renderer: DlnaRenderer): Result<Unit> = withContext(Dispatchers.IO) {
        runCatching {
            require(isPrivateLanHttpUrl(renderer.controlUrl)) { "Blocked non-LAN DLNA control URL" }
            sendSoapAction(
                controlUrl = renderer.controlUrl,
                serviceType = renderer.serviceType,
                action = "Stop",
                soapBody = buildSimpleControlSoap(renderer.serviceType, "Stop"),
            )
        }
    }

    private fun fetchLanHttpText(url: String): String {
        val uri = URI(url)
        val host = uri.host ?: error("Missing host")
        require(isPrivateLanHost(host)) { "Refusing non-LAN host $host" }
        val port = if (uri.port > 0) uri.port else 80
        val path = buildString {
            append(uri.rawPath?.takeIf { it.isNotEmpty() } ?: "/")
            uri.rawQuery?.let { append("?$it") }
        }
        Socket().use { sock ->
            sock.connect(InetSocketAddress(host, port), 3_000)
            sock.soTimeout = 4_000
            val req = "GET $path HTTP/1.1\r\nHost: $host:$port\r\nConnection: close\r\n\r\n"
            sock.getOutputStream().write(req.toByteArray(StandardCharsets.US_ASCII))
            sock.getOutputStream().flush()
            val bytes = ByteArrayOutputStream()
            val buf = ByteArray(4096)
            val input = sock.getInputStream()
            while (true) {
                val read = input.read(buf)
                if (read <= 0) break
                bytes.write(buf, 0, read)
            }
            val raw = bytes.toString(StandardCharsets.UTF_8.name())
            return raw.substringAfter("\r\n\r\n", raw)
        }
    }

    private fun sendSoapAction(
        controlUrl: String,
        serviceType: String,
        action: String,
        soapBody: String,
    ) {
        val uri = URI(controlUrl)
        val host = uri.host ?: error("Missing control host")
        require(isPrivateLanHost(host)) { "Refusing non-LAN SOAP target $host" }
        val port = if (uri.port > 0) uri.port else 80
        val path = buildString {
            append(uri.rawPath?.takeIf { it.isNotEmpty() } ?: "/")
            uri.rawQuery?.let { append("?$it") }
        }
        val payloadBytes = soapBody.toByteArray(StandardCharsets.UTF_8)
        val reqHeaders = buildString {
            append("POST $path HTTP/1.1\r\n")
            append("Host: $host:$port\r\n")
            append("Content-Type: text/xml; charset=\"utf-8\"\r\n")
            append("SOAPACTION: \"$serviceType#$action\"\r\n")
            append("Content-Length: ${payloadBytes.size}\r\n")
            append("Connection: close\r\n\r\n")
        }
        Socket().use { sock ->
            sock.connect(InetSocketAddress(host, port), 3_500)
            sock.soTimeout = 5_000
            sock.getOutputStream().write(reqHeaders.toByteArray(StandardCharsets.US_ASCII))
            sock.getOutputStream().write(payloadBytes)
            sock.getOutputStream().flush()
            val statusLine = sock.getInputStream().bufferedReader(StandardCharsets.US_ASCII).readLine().orEmpty()
            val statusCode = statusLine.split(' ').getOrNull(1)?.toIntOrNull() ?: 500
            if (statusCode !in 200..299) {
                error("DLNA $action rejected ($statusLine)")
            }
        }
    }

    companion object {
        const val SSDP_MULTICAST_ADDR = "239.255.255.250"
        const val SSDP_PORT = 1900
        const val MEDIA_RENDERER_TARGET = "urn:schemas-upnp-org:device:MediaRenderer:1"
        const val AV_TRANSPORT_SERVICE_TYPE = "urn:schemas-upnp-org:service:AVTransport:1"

        fun isPrivateLanHost(host: String): Boolean {
            val parts = host.trim().split('.')
            if (parts.size != 4) return false
            val octets = parts.map { it.toIntOrNull() ?: return false }
            if (octets.any { it !in 0..255 }) return false
            val a = octets[0]
            val b = octets[1]
            return a == 10 ||
                (a == 172 && b in 16..31) ||
                (a == 192 && b == 168) ||
                (a == 169 && b == 254)
        }

        fun isPrivateLanHttpUrl(url: String): Boolean {
            val uri = runCatching { URI(url) }.getOrNull() ?: return false
            if (!uri.scheme.equals("http", ignoreCase = true)) return false
            val host = uri.host ?: return false
            return isPrivateLanHost(host)
        }

        fun parseSsdpLocation(rawResponse: String): String? {
            return rawResponse.lineSequence()
                .firstOrNull { it.startsWith("LOCATION:", ignoreCase = true) }
                ?.substringAfter(':')
                ?.trim()
                ?.takeIf { it.isNotBlank() }
        }

        fun parseDeviceDescriptionXml(xml: String, locationUrl: String): DlnaRenderer? {
            return runCatching {
                val factory = XmlPullParserFactory.newInstance().apply { isNamespaceAware = false }
                val parser = factory.newPullParser()
                parser.setInput(StringReader(xml))

                var friendlyName: String? = null
                var udn: String? = null
                var urlBase: String? = null
                var inService = false
                var currentServiceType: String? = null
                var currentControlUrl: String? = null
                var avControlUrl: String? = null
                var avServiceType = AV_TRANSPORT_SERVICE_TYPE

                var event = parser.eventType
                var currentTag: String? = null
                while (event != XmlPullParser.END_DOCUMENT) {
                    when (event) {
                        XmlPullParser.START_TAG -> {
                            currentTag = parser.name
                            if (currentTag.equals("service", ignoreCase = true)) {
                                inService = true
                                currentServiceType = null
                                currentControlUrl = null
                            }
                        }
                        XmlPullParser.TEXT -> {
                            val text = parser.text?.trim().orEmpty()
                            if (text.isNotEmpty()) {
                                when {
                                    currentTag.equals("friendlyName", ignoreCase = true) && friendlyName == null ->
                                        friendlyName = text
                                    currentTag.equals("UDN", ignoreCase = true) && udn == null ->
                                        udn = text
                                    currentTag.equals("URLBase", ignoreCase = true) && urlBase == null ->
                                        urlBase = text
                                    inService && currentTag.equals("serviceType", ignoreCase = true) ->
                                        currentServiceType = text
                                    inService && currentTag.equals("controlURL", ignoreCase = true) ->
                                        currentControlUrl = text
                                }
                            }
                        }
                        XmlPullParser.END_TAG -> {
                            if (parser.name.equals("service", ignoreCase = true)) {
                                if (currentServiceType?.contains("AVTransport", ignoreCase = true) == true &&
                                    !currentControlUrl.isNullOrBlank()
                                ) {
                                    avControlUrl = currentControlUrl
                                    avServiceType = currentServiceType
                                }
                                inService = false
                            }
                            currentTag = null
                        }
                    }
                    event = parser.next()
                }

                val control = avControlUrl ?: return@runCatching null
                val resolvedControl = resolveControlUrl(urlBase ?: locationUrl, control)
                DlnaRenderer(
                    udn = udn ?: resolvedControl,
                    friendlyName = friendlyName ?: URI(locationUrl).host ?: "DLNA Renderer",
                    locationUrl = locationUrl,
                    controlUrl = resolvedControl,
                    serviceType = avServiceType,
                )
            }.getOrNull()
        }

        fun resolveControlUrl(baseUrl: String, controlPath: String): String {
            if (controlPath.startsWith("http://", ignoreCase = true)) return controlPath
            val base = URI(baseUrl)
            return base.resolve(controlPath).toString()
        }

        fun buildSetAvTransportUriSoap(
            serviceType: String,
            mediaUrl: String,
            title: String,
            mimeType: String,
            isVideo: Boolean,
        ): String {
            val upnpClass = if (isVideo) {
                "object.item.videoItem"
            } else {
                "object.item.imageItem.photo"
            }
            val didl = """<DIDL-Lite xmlns="urn:schemas-upnp-org:metadata-1-0/DIDL-Lite/" xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:upnp="urn:schemas-upnp-org:metadata-1-0/upnp/"><item id="0" parentID="-1" restricted="1"><dc:title>${escapeXml(title)}</dc:title><upnp:class>$upnpClass</upnp:class><res protocolInfo="http-get:*:${escapeXml(mimeType)}:*">${escapeXml(mediaUrl)}</res></item></DIDL-Lite>"""
            return """<?xml version="1.0" encoding="utf-8"?><s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" s:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/"><s:Body><u:SetAVTransportURI xmlns:u="${escapeXml(serviceType)}"><InstanceID>0</InstanceID><CurrentURI>${escapeXml(mediaUrl)}</CurrentURI><CurrentURIMetaData>${escapeXml(didl)}</CurrentURIMetaData></u:SetAVTransportURI></s:Body></s:Envelope>"""
        }

        fun buildSimpleControlSoap(
            serviceType: String,
            action: String,
            includeSpeed: Boolean = false,
        ): String {
            val speedTag = if (includeSpeed) "<Speed>1</Speed>" else ""
            return """<?xml version="1.0" encoding="utf-8"?><s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" s:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/"><s:Body><u:${escapeXml(action)} xmlns:u="${escapeXml(serviceType)}"><InstanceID>0</InstanceID>$speedTag</u:${escapeXml(action)}></s:Body></s:Envelope>"""
        }

        fun escapeXml(raw: String): String {
            return raw
                .replace("&", "&amp;")
                .replace("<", "&lt;")
                .replace(">", "&gt;")
                .replace("\"", "&quot;")
                .replace("'", "&apos;")
        }
    }
}
