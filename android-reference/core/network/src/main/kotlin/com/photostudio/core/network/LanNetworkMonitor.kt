package com.photostudio.core.network

import android.content.Context
import android.net.ConnectivityManager
import android.net.LinkProperties
import android.net.Network
import android.net.NetworkCapabilities
import dagger.hilt.android.qualifiers.ApplicationContext
import java.net.Inet4Address
import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.channels.awaitClose
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.callbackFlow
import kotlinx.coroutines.flow.distinctUntilChanged

data class LanNetworkStatus(
    val isConnected: Boolean,
    val isWifiOrEthernet: Boolean,
    val isUnmetered: Boolean,
    val isCellularOnly: Boolean,
    val lanSignature: String? = null,
) {
    val isLanSyncEligible: Boolean
        get() = isConnected && isWifiOrEthernet && isUnmetered
}

@Singleton
class LanNetworkMonitor @Inject constructor(
    @ApplicationContext private val context: Context,
) {
    fun currentStatus(): LanNetworkStatus {
        val cm = context.getSystemService(Context.CONNECTIVITY_SERVICE) as? ConnectivityManager
            ?: return LanNetworkStatus(
                isConnected = false,
                isWifiOrEthernet = false,
                isUnmetered = false,
                isCellularOnly = false,
            )

        val activeNetwork = cm.activeNetwork
            ?: return LanNetworkStatus(
                isConnected = false,
                isWifiOrEthernet = false,
                isUnmetered = false,
                isCellularOnly = false,
            )
        return inspectNetwork(cm, activeNetwork)
    }

    fun observeLanStatus(): Flow<LanNetworkStatus> = callbackFlow {
        val cm = context.getSystemService(Context.CONNECTIVITY_SERVICE) as? ConnectivityManager
        trySend(currentStatus())
        if (cm == null) {
            close()
            return@callbackFlow
        }

        val callback = object : ConnectivityManager.NetworkCallback() {
            override fun onAvailable(network: Network) {
                trySend(currentStatus())
            }

            override fun onCapabilitiesChanged(network: Network, networkCapabilities: NetworkCapabilities) {
                trySend(currentStatus())
            }

            override fun onLinkPropertiesChanged(network: Network, linkProperties: LinkProperties) {
                trySend(currentStatus())
            }

            override fun onLost(network: Network) {
                trySend(currentStatus())
            }
        }

        val registered = runCatching {
            cm.registerDefaultNetworkCallback(callback)
            true
        }.getOrDefault(false)

        awaitClose {
            if (registered) {
                runCatching { cm.unregisterNetworkCallback(callback) }
            }
        }
    }.distinctUntilChanged()

    private fun inspectNetwork(cm: ConnectivityManager, network: Network): LanNetworkStatus {
        val caps = cm.getNetworkCapabilities(network)
            ?: return LanNetworkStatus(
                isConnected = false,
                isWifiOrEthernet = false,
                isUnmetered = false,
                isCellularOnly = false,
            )

        val hasWifi = caps.hasTransport(NetworkCapabilities.TRANSPORT_WIFI)
        val hasEthernet = caps.hasTransport(NetworkCapabilities.TRANSPORT_ETHERNET)
        val hasCellular = caps.hasTransport(NetworkCapabilities.TRANSPORT_CELLULAR)
        val isUnmetered = caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_NOT_METERED)

        val signature = if (hasWifi || hasEthernet) {
            extractLanSignature(cm.getLinkProperties(network))
        } else {
            null
        }

        return LanNetworkStatus(
            isConnected = true,
            isWifiOrEthernet = hasWifi || hasEthernet,
            isUnmetered = isUnmetered,
            isCellularOnly = hasCellular && !hasWifi && !hasEthernet,
            lanSignature = signature,
        )
    }

    private fun extractLanSignature(linkProperties: LinkProperties?): String? {
        if (linkProperties == null) return null
        val ipv4 = linkProperties.linkAddresses
            .mapNotNull { it.address as? Inet4Address }
            .firstOrNull { !it.isLoopbackAddress }
            ?: return null
        val bytes = ipv4.address
        if (bytes.size != 4) return null
        val prefix = "${bytes[0].toInt() and 0xFF}.${bytes[1].toInt() and 0xFF}.${bytes[2].toInt() and 0xFF}"
        val ifName = linkProperties.interfaceName ?: "lan"
        return "$ifName:$prefix"
    }
}
