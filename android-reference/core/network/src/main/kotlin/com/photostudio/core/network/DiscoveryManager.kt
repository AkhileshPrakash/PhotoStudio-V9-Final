package com.photostudio.core.network

import com.photostudio.core.model.ContractVersion
import com.photostudio.core.model.UdpDiscoveryResponse
import java.net.DatagramPacket
import java.net.DatagramSocket
import java.net.InetAddress
import java.net.InterfaceAddress
import java.net.NetworkInterface
import java.net.SocketTimeoutException
import java.nio.charset.StandardCharsets
import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.Json

interface DiscoveryManager {
    val discoveredServers: Flow<List<UdpDiscoveryResponse>>
    val isDiscovering: Flow<Boolean>
    fun startManualDiscovery()
    fun stopDiscovery()
    suspend fun discoverOnce(timeoutMs: Long = 2_400L): List<UdpDiscoveryResponse>
}

/**
 * UDP LAN discovery aligned with PhotoStudio V7.0.0 contract:
 * Sends `"PHOTOSTUDIO_DISCOVER_V1"` to broadcast UDP port `8766` and collects
 * `{ip, port, name, version}` responses as unverified LAN endpoint suggestions.
 *
 * Never executes continuous background discovery loops; only runs on manual scan or
 * bounded single-shot IP-change recovery for an already-approved controller.
 */
@Singleton
class UdpDiscoveryManager @Inject constructor() : DiscoveryManager {

    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    private val json = Json { ignoreUnknownKeys = true }

    private val _discoveredServers = MutableStateFlow<List<UdpDiscoveryResponse>>(emptyList())
    override val discoveredServers: Flow<List<UdpDiscoveryResponse>> = _discoveredServers.asStateFlow()

    private val _isDiscovering = MutableStateFlow(false)
    override val isDiscovering: Flow<Boolean> = _isDiscovering.asStateFlow()

    private var discoveryJob: Job? = null

    override fun startManualDiscovery() {
        if (discoveryJob?.isActive == true) return
        discoveryJob = scope.launch {
            _isDiscovering.value = true
            try {
                discoverOnceInternal(TOTAL_LISTEN_WINDOW_MS) { list ->
                    _discoveredServers.value = list
                }
            } finally {
                _isDiscovering.value = false
            }
        }
    }

    override suspend fun discoverOnce(timeoutMs: Long): List<UdpDiscoveryResponse> =
        withContext(Dispatchers.IO) {
            discoverOnceInternal(timeoutMs) { list ->
                if (list.isNotEmpty()) {
                    _discoveredServers.value = list
                }
            }
        }

    override fun stopDiscovery() {
        discoveryJob?.cancel()
        discoveryJob = null
        _isDiscovering.value = false
    }

    private fun discoverOnceInternal(
        timeoutMs: Long,
        onProgress: (List<UdpDiscoveryResponse>) -> Unit,
    ): List<UdpDiscoveryResponse> {
        val foundByKey = LinkedHashMap<String, UdpDiscoveryResponse>()
        runCatching {
            DatagramSocket().use { socket ->
                socket.broadcast = true
                socket.soTimeout = RECEIVE_WINDOW_MS

                val probeBytes = ContractVersion.UDP_DISCOVERY_PROBE.toByteArray(StandardCharsets.UTF_8)
                val targets = collectBroadcastAddresses()
                for (address in targets) {
                    runCatching {
                        val packet = DatagramPacket(
                            probeBytes,
                            probeBytes.size,
                            address,
                            ContractVersion.UDP_DISCOVERY_PORT,
                        )
                        socket.send(packet)
                    }
                }

                val deadline = System.currentTimeMillis() + timeoutMs.coerceIn(500L, 5_000L)
                val buffer = ByteArray(4096)
                while (System.currentTimeMillis() < deadline) {
                    val incoming = DatagramPacket(buffer, buffer.size)
                    try {
                        socket.receive(incoming)
                        val payload = String(
                            incoming.data,
                            incoming.offset,
                            incoming.length,
                            StandardCharsets.UTF_8,
                        ).trim()
                        val parsed = runCatching {
                            json.decodeFromString<UdpDiscoveryResponse>(payload)
                        }.getOrNull()
                        if (parsed != null && parsed.ip.isNotBlank()) {
                            foundByKey["${parsed.ip}:${parsed.port}"] = parsed
                            onProgress(foundByKey.values.toList())
                        }
                    } catch (_: SocketTimeoutException) {
                        // Continue until listen window expires.
                    }
                }
            }
        }
        return foundByKey.values.toList()
    }

    private fun collectBroadcastAddresses(): List<InetAddress> {
        val result = LinkedHashSet<InetAddress>()
        runCatching {
            val interfaces = NetworkInterface.getNetworkInterfaces()
            while (interfaces.hasMoreElements()) {
                val nif = interfaces.nextElement()
                if (!nif.isUp || nif.isLoopback) continue
                for (ifAddr: InterfaceAddress in nif.interfaceAddresses) {
                    ifAddr.broadcast?.let { result.add(it) }
                }
            }
        }
        runCatching { result.add(InetAddress.getByName("255.255.255.255")) }
        return result.toList()
    }

    companion object {
        private const val RECEIVE_WINDOW_MS = 800
        private const val TOTAL_LISTEN_WINDOW_MS = 2_400L
    }
}
