package com.photostudio.gallery.cast

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Cast
import androidx.compose.material.icons.outlined.CastConnected
import androidx.compose.material.icons.outlined.Close
import androidx.compose.material.icons.outlined.Pause
import androidx.compose.material.icons.outlined.PlayArrow
import androidx.compose.material.icons.outlined.Refresh
import androidx.compose.material.icons.outlined.Stop
import androidx.compose.material.icons.outlined.Tv
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.photostudio.core.model.MediaItem
import com.photostudio.core.model.MediaSourceType
import com.photostudio.gallery.ui.designsystem.GlassBottomSheet
import com.photostudio.gallery.ui.designsystem.GlassCard
import com.photostudio.gallery.ui.designsystem.resolvedGlassContentColor

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun CastAndDlnaSheet(
    item: MediaItem,
    uiState: CastUiState,
    onSelectCastRoute: (String) -> Unit,
    onScanDlna: () -> Unit,
    onSelectDlnaRenderer: (DlnaRenderer) -> Unit,
    onTogglePlayPause: () -> Unit,
    onStopDisconnect: () -> Unit,
    onDismiss: () -> Unit,
) {
    val isRemoteRestricted = item.sourceType == MediaSourceType.REMOTE

    GlassBottomSheet(onDismissRequest = onDismiss) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 20.dp)
                .padding(bottom = 24.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    Icon(
                        imageVector = if (uiState.activeProtocol == ActiveCastProtocol.NONE) {
                            Icons.Outlined.Cast
                        } else {
                            Icons.Outlined.CastConnected
                        },
                        contentDescription = null,
                    )
                    Text(
                        text = "Cast & DLNA Playback",
                        style = MaterialTheme.typography.titleLarge,
                        fontWeight = FontWeight.SemiBold,
                    )
                }
                IconButton(onClick = onDismiss) {
                    Icon(Icons.Outlined.Close, contentDescription = "Close cast sheet")
                }
            }

            if (isRemoteRestricted) {
                val warnContainer = MaterialTheme.colorScheme.errorContainer.copy(alpha = 0.85f)
                val warnFg = resolvedGlassContentColor(warnContainer, MaterialTheme.colorScheme.onErrorContainer)
                GlassCard(
                    containerColor = warnContainer,
                    contentPadding = PaddingValues(12.dp),
                    modifier = Modifier.fillMaxWidth(),
                ) {
                    Text(
                        text = "This PC-hosted item cannot be sent directly to external receivers because controller authentication credentials are never exposed. Download Original to your phone first to cast securely.",
                        style = MaterialTheme.typography.bodySmall,
                        color = warnFg,
                    )
                }
            }

            uiState.errorMessage?.let { err ->
                Text(err, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.error)
            }
            uiState.statusMessage?.let { msg ->
                Text(msg, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.primary)
            }

            // Active Playback Banner
            if (uiState.activeProtocol != ActiveCastProtocol.NONE) {
                GlassCard(
                    selected = true,
                    contentPadding = PaddingValues(12.dp),
                    modifier = Modifier.fillMaxWidth(),
                ) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Column(modifier = Modifier.weight(1f)) {
                            Text(
                                text = uiState.activeDeviceName ?: "Remote Receiver",
                                fontWeight = FontWeight.SemiBold,
                            )
                            Text(
                                text = "${uiState.activeProtocol.name} • ${uiState.activeMediaTitle ?: item.displayName}",
                                style = MaterialTheme.typography.bodySmall,
                            )
                        }
                        IconButton(onClick = onTogglePlayPause) {
                            Icon(
                                imageVector = if (uiState.isPlaying) Icons.Outlined.Pause else Icons.Outlined.PlayArrow,
                                contentDescription = if (uiState.isPlaying) "Pause remote playback" else "Play remote playback",
                            )
                        }
                        IconButton(onClick = onStopDisconnect) {
                            Icon(Icons.Outlined.Stop, contentDescription = "Stop and return to local playback")
                        }
                    }
                }
            }

            HorizontalDivider()

            // Section 1: Google Cast (Media3)
            Text("Google Cast (Media3)", style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold)
            if (!uiState.castSupported) {
                Text(
                    text = uiState.castUnavailableReason ?: "No Google Cast framework detected on this device.",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            } else if (uiState.castRoutes.isEmpty()) {
                Text(
                    text = "Searching for Chromecast / Google Cast displays on Wi-Fi…",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            } else {
                uiState.castRoutes.forEach { route ->
                    GlassCard(
                        onClick = { if (!isRemoteRestricted) onSelectCastRoute(route.id) },
                        selected = route.isSelected,
                        isSecondary = true,
                        contentPadding = PaddingValues(12.dp),
                        modifier = Modifier.fillMaxWidth(),
                    ) {
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.SpaceBetween,
                        ) {
                            Column(modifier = Modifier.weight(1f)) {
                                Text(route.name, fontWeight = FontWeight.Medium)
                                if (route.description.isNotBlank()) {
                                    Text(route.description, style = MaterialTheme.typography.bodySmall)
                                }
                            }
                            if (route.isSelected) {
                                Text("Connected", color = MaterialTheme.colorScheme.primary, style = MaterialTheme.typography.labelMedium)
                            }
                        }
                    }
                }
            }

            HorizontalDivider()

            // Section 2: Separate DLNA / UPnP Media Renderers
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Text("DLNA / UPnP TVs & Renderers", style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold)
                OutlinedButton(
                    onClick = onScanDlna,
                    enabled = !uiState.isScanningDlna,
                ) {
                    if (uiState.isScanningDlna) {
                        CircularProgressIndicator(modifier = Modifier.size(16.dp), strokeWidth = 2.dp)
                        Spacer(Modifier.width(6.dp))
                    } else {
                        Icon(Icons.Outlined.Refresh, contentDescription = null, modifier = Modifier.size(16.dp))
                        Spacer(Modifier.width(6.dp))
                    }
                    Text("Scan DLNA")
                }
            }

            if (uiState.dlnaRenderers.isEmpty()) {
                Text(
                    text = if (uiState.isScanningDlna) {
                        "Scanning local Wi-Fi via SSDP (UDP 1900)…"
                    } else {
                        "No DLNA / UPnP renderers found yet. Ensure your TV and phone are on the same Wi-Fi."
                    },
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            } else {
                uiState.dlnaRenderers.forEach { renderer ->
                    GlassCard(
                        onClick = { if (!isRemoteRestricted) onSelectDlnaRenderer(renderer) },
                        isSecondary = true,
                        contentPadding = PaddingValues(12.dp),
                        modifier = Modifier.fillMaxWidth(),
                    ) {
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.spacedBy(10.dp),
                        ) {
                            Icon(Icons.Outlined.Tv, contentDescription = null, tint = MaterialTheme.colorScheme.primary)
                            Column(modifier = Modifier.weight(1f)) {
                                Text(renderer.friendlyName, fontWeight = FontWeight.Medium)
                                Text(renderer.locationUrl, style = MaterialTheme.typography.bodySmall)
                            }
                            Button(
                                onClick = { onSelectDlnaRenderer(renderer) },
                                enabled = !isRemoteRestricted,
                            ) {
                                Text("Send")
                            }
                        }
                    }
                }
            }
        }
    }
}
