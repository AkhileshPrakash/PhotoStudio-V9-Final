package com.photostudio.gallery.ui.pc

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.CheckCircle
import androidx.compose.material.icons.outlined.Computer
import androidx.compose.material.icons.outlined.DeleteOutline
import androidx.compose.material.icons.outlined.FavoriteBorder
import androidx.compose.material.icons.outlined.Key
import androidx.compose.material.icons.outlined.LinkOff
import androidx.compose.material.icons.outlined.Memory
import androidx.compose.material.icons.outlined.PhotoLibrary
import androidx.compose.material.icons.outlined.PowerOff
import androidx.compose.material.icons.outlined.QrCodeScanner
import androidx.compose.material.icons.outlined.Refresh
import androidx.compose.material.icons.outlined.Security
import androidx.compose.material.icons.outlined.TaskAlt
import androidx.compose.material.icons.outlined.WarningAmber
import androidx.compose.material.icons.outlined.Wifi
import androidx.compose.material.icons.outlined.WifiFind
import androidx.compose.material.icons.outlined.WifiOff
import androidx.compose.material3.AssistChip
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import com.photostudio.core.model.ContractVersion
import com.photostudio.core.model.InstallationType
import com.photostudio.core.network.OkHttpClientFactory
import com.photostudio.core.security.PersistedMobileSession
import com.photostudio.gallery.R
import com.photostudio.gallery.ui.designsystem.BentoGrid
import com.photostudio.gallery.ui.designsystem.ConnectionCard
import com.photostudio.gallery.ui.designsystem.MetricCard
import com.photostudio.gallery.ui.designsystem.PhotoStudioCard
import com.photostudio.gallery.ui.designsystem.PhotoStudioErrorBanner
import com.photostudio.gallery.ui.designsystem.PhotoStudioKeyValueRow
import com.photostudio.gallery.ui.designsystem.PhotoStudioPrimaryButton
import com.photostudio.gallery.ui.designsystem.PhotoStudioRingGauge
import com.photostudio.gallery.ui.designsystem.PhotoStudioSectionHeader
import com.photostudio.gallery.ui.designsystem.PhotoStudioStatusBadge
import com.photostudio.gallery.ui.designsystem.PhotoStudioUsageBar
import com.photostudio.gallery.ui.designsystem.resolvedGlassContentColor
import com.photostudio.gallery.ui.theme.PhotoStudioDesign
import com.photostudio.gallery.ui.theme.PhotoStudioMonoStyle
import com.photostudio.gallery.ui.theme.accessibleAccentColor
import com.photostudio.gallery.ui.theme.compositeOver
import java.util.Locale

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun PcControllerScreen(
    uiState: DesktopConnectionUiState,
    installationType: InstallationType,
    onStartDiscovery: () -> Unit,
    onPairManual: (host: String, port: Int, code: String, certPin: String) -> Unit,
    onPairQr: (String) -> Unit,
    onActivateMockMode: () -> Unit,
    onReconnect: () -> Unit,
    onDisconnect: () -> Unit,
    onUpgradeLegacyPin: (String) -> Unit,
    onSwitchRememberedController: (String) -> Unit,
    onForgetRememberedController: (String) -> Unit,
    onRenewToken: () -> Unit,
    onUnpair: () -> Unit,
    onAutoReconnectChanged: (Boolean) -> Unit,
    modifier: Modifier = Modifier,
    onRefreshOps: () -> Unit = {},
    onCreateTask: (stage: String, scanScope: String, workerId: String?) -> Unit = { _, _, _ -> },
    onTaskAction: (taskId: String, action: String) -> Unit = { _, _ -> },
    onSendWol: (workerId: String) -> Unit = {},
    onRestoreRemoteTrash: (List<Long>) -> Unit = {},
    onMoveRemoteToFolder: (mediaIds: List<Long>, targetFolder: String) -> Unit = { _, _ -> },
    onMutateAlbumItems: (albumId: Long, action: String, mediaIds: List<Long>) -> Unit = { _, _, _ -> },
    onSetOnlineTaskManagerEnabled: (Boolean) -> Unit = {},
    onProbeOnlineTaskManager: (String?) -> Unit = {},
) {
    val tokens = PhotoStudioDesign.tokens
    var showQrSheet by rememberSaveable { mutableStateOf(false) }
    var hostInput by rememberSaveable { mutableStateOf("") }
    // Default to isolated V9 controller port 8767 while keeping ContractVersion.DEFAULT_HTTPS_PORT (8765) for legacy V7 compatibility (QA-033).
    var portInput by rememberSaveable { mutableStateOf("8767") }
    var codeInput by rememberSaveable { mutableStateOf("") }
    var certPinInput by rememberSaveable { mutableStateOf("") }
    var discoveryWarningHost by rememberSaveable { mutableStateOf<String?>(null) }
    var upgradePinInput by rememberSaveable { mutableStateOf("") }

    val normalizedManualPin = OkHttpClientFactory.normalizeFingerprint(certPinInput)
    val isManualPinValid = OkHttpClientFactory.isValidFullSha256(normalizedManualPin)

    Column(
        modifier = modifier
            .verticalScroll(rememberScrollState())
            .padding(tokens.screenPadding)
            .navigationBarsPadding(),
        verticalArrangement = Arrangement.spacedBy(tokens.sectionGap),
    ) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Text(
                text = stringResource(R.string.nav_pc_controller),
                style = MaterialTheme.typography.headlineSmall,
                fontWeight = FontWeight.SemiBold,
                modifier = Modifier.semantics { heading() },
            )
            PhotoStudioStatusBadge(
                label = when {
                    uiState.pairedSession?.isMockSession == true -> "Mock"
                    uiState.isConnected -> "Connected"
                    uiState.isReconnecting -> "Reconnecting"
                    uiState.pairedSession != null -> "Standby"
                    else -> "Unpaired"
                },
                color = when {
                    uiState.pairedSession?.isMockSession == true -> tokens.status.warning
                    uiState.isConnected -> tokens.status.success
                    uiState.isReconnecting -> tokens.status.info
                    else -> MaterialTheme.colorScheme.onSurfaceVariant
                },
            )
        }

        // LAN Wi-Fi Gate Status Banner
        val wifiBannerColor = if (uiState.lanStatus.isWifiOrEthernet) {
            MaterialTheme.colorScheme.secondaryContainer.copy(alpha = 0.72f)
        } else {
            MaterialTheme.colorScheme.errorContainer
        }
        val wifiBannerBg = compositeOver(wifiBannerColor, MaterialTheme.colorScheme.background)
        val wifiBannerTextColor = resolvedGlassContentColor(
            containerColor = wifiBannerColor,
            preferredColor = if (uiState.lanStatus.isWifiOrEthernet) {
                MaterialTheme.colorScheme.onSecondaryContainer
            } else {
                MaterialTheme.colorScheme.onErrorContainer
            },
        )
        val wifiIconColor = if (uiState.lanStatus.isWifiOrEthernet) {
            accessibleAccentColor(tokens.status.success, wifiBannerBg, minRatio = 4.5f)
        } else {
            wifiBannerTextColor
        }
        PhotoStudioCard(
            containerColor = wifiBannerColor,
            contentPadding = PaddingValues(12.dp),
            modifier = Modifier.fillMaxWidth(),
        ) {
            Row(
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(10.dp),
            ) {
                Icon(
                    imageVector = if (uiState.lanStatus.isWifiOrEthernet) Icons.Outlined.Wifi else Icons.Outlined.WifiOff,
                    contentDescription = null,
                    tint = wifiIconColor,
                )
                Text(
                    text = if (uiState.lanStatus.isWifiOrEthernet) {
                        stringResource(R.string.pc_wifi_connected)
                    } else {
                        stringResource(R.string.pc_wifi_warning)
                    },
                    style = MaterialTheme.typography.bodyMedium,
                    color = wifiBannerTextColor,
                )
            }
        }

        uiState.errorMessage?.let { err ->
            PhotoStudioErrorBanner(message = err)
        }

        val session = uiState.pairedSession
        if (session == null) {
            // 1. Discovery & QR Pairing
            PhotoStudioCard(modifier = Modifier.fillMaxWidth()) {
                PhotoStudioSectionHeader(
                    title = "1. Discover & Pair",
                    subtitle = "Profile: ${installationType.wireValue}",
                )
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    OutlinedButton(
                        onClick = onStartDiscovery,
                        enabled = !uiState.isDiscovering,
                        modifier = Modifier.weight(1f),
                    ) {
                        if (uiState.isDiscovering) {
                            CircularProgressIndicator(modifier = Modifier.size(16.dp), strokeWidth = 2.dp)
                            Spacer(modifier = Modifier.width(6.dp))
                            Text(stringResource(R.string.pc_scanning_lan), maxLines = 1)
                        } else {
                            Icon(Icons.Outlined.WifiFind, contentDescription = null, modifier = Modifier.size(18.dp))
                            Spacer(modifier = Modifier.width(6.dp))
                            Text(stringResource(R.string.pc_scan_lan), maxLines = 1)
                        }
                    }

                    PhotoStudioPrimaryButton(
                        text = stringResource(R.string.pc_scan_qr),
                        icon = Icons.Outlined.QrCodeScanner,
                        onClick = { showQrSheet = true },
                        modifier = Modifier.weight(1f),
                    )
                }

                if (uiState.discoveredServers.isNotEmpty()) {
                    Text(
                        text = "Unverified LAN Suggestions (UDP 8766 — never auto-trusted):",
                        style = MaterialTheme.typography.labelLarge,
                    )
                    FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        uiState.discoveredServers.forEach { server ->
                            AssistChip(
                                onClick = {
                                    // Security rule: UDP discovery fills ONLY host/port, NEVER TLS certificate pins.
                                    hostInput = server.ip
                                    portInput = server.port.toString()
                                    discoveryWarningHost = "${server.ip}:${server.port}"
                                },
                                leadingIcon = { Icon(Icons.Outlined.Computer, contentDescription = null) },
                                label = { Text("${server.name} • ${server.ip}:${server.port} (v${server.version})") },
                            )
                        }
                    }
                    discoveryWarningHost?.let { suggested ->
                        Text(
                            text = "Filled unverified host $suggested from LAN broadcast. Enter the full 64-character SHA-256 fingerprint from Ubuntu or scan QR.",
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.primary,
                        )
                    }
                }
            }

            // 2. Manual Pairing Card (Full 64-char SHA-256 required)
            PhotoStudioCard(modifier = Modifier.fillMaxWidth()) {
                PhotoStudioSectionHeader(
                    title = "2. Manual HTTPS Pairing",
                    subtitle = "Requires verified 64-char TLS SHA-256 fingerprint",
                )
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedTextField(
                        value = hostInput,
                        onValueChange = { hostInput = it },
                        label = { Text(stringResource(R.string.pc_host_label)) },
                        singleLine = true,
                        modifier = Modifier.weight(2f),
                    )
                    OutlinedTextField(
                        value = portInput,
                        onValueChange = { portInput = it.filter(Char::isDigit) },
                        label = { Text(stringResource(R.string.pc_port_label)) },
                        supportingText = { Text("V9: 8767 · V7: 8765") },
                        singleLine = true,
                        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number),
                        modifier = Modifier.weight(1f),
                    )
                }
                OutlinedTextField(
                    value = codeInput,
                    onValueChange = { codeInput = it.uppercase() },
                    label = { Text(stringResource(R.string.pc_code_label)) },
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth(),
                )
                OutlinedTextField(
                    value = certPinInput,
                    onValueChange = { certPinInput = it },
                    label = { Text(stringResource(R.string.pc_cert_pin_label)) },
                    supportingText = {
                        Text("${normalizedManualPin.length} / 64 hex characters required", style = PhotoStudioMonoStyle)
                    },
                    isError = normalizedManualPin.isNotEmpty() && !isManualPinValid,
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth(),
                )
                PhotoStudioPrimaryButton(
                    text = stringResource(R.string.pc_pair_button),
                    enabled = !uiState.isPairing && isManualPinValid && hostInput.isNotBlank() && codeInput.isNotBlank(),
                    onClick = {
                        val parsedPort = portInput.toIntOrNull() ?: ContractVersion.DEFAULT_HTTPS_PORT
                        onPairManual(hostInput, parsedPort, codeInput, certPinInput)
                    },
                    modifier = Modifier.fillMaxWidth(),
                )
            }

            if (uiState.rememberedControllers.isNotEmpty()) {
                RememberedControllersCard(
                    controllers = uiState.rememberedControllers,
                    activeDeviceId = null,
                    onSelect = onSwitchRememberedController,
                    onForget = onForgetRememberedController,
                )
            }

            // 3. Explicit Developer Mock Mode Card
            PhotoStudioCard(modifier = Modifier.fillMaxWidth()) {
                PhotoStudioSectionHeader(
                    title = stringResource(R.string.pc_mock_mode_title),
                    subtitle = "Contract inspection mode",
                )
                Text(
                    text = stringResource(R.string.pc_mock_mode_body),
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
                OutlinedButton(onClick = onActivateMockMode) {
                    Text(stringResource(R.string.pc_mock_mode_enable))
                }
            }
        } else {
            if (uiState.isLegacyPinMigrationRequired) {
                val upgradeContainer = MaterialTheme.colorScheme.errorContainer
                val upgradeFg = resolvedGlassContentColor(upgradeContainer, MaterialTheme.colorScheme.onErrorContainer)
                PhotoStudioCard(
                    containerColor = upgradeContainer,
                    modifier = Modifier.fillMaxWidth(),
                ) {
                    Row(
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                    ) {
                        Icon(Icons.Outlined.WarningAmber, contentDescription = null, tint = upgradeFg)
                        Text(
                            text = "TLS Security Upgrade Required",
                            style = MaterialTheme.typography.titleMedium,
                            fontWeight = FontWeight.Bold,
                            color = upgradeFg,
                        )
                    }
                    Text(
                        text = "This paired session only stores a legacy ${session.normalizedCertPin.length}-char prefix (${session.normalizedCertPin}). Verify the full 64-character SHA-256 fingerprint or re-pair.",
                        style = MaterialTheme.typography.bodySmall,
                        color = upgradeFg,
                    )
                    OutlinedTextField(
                        value = upgradePinInput,
                        onValueChange = { upgradePinInput = it },
                        label = { Text("Full 64-char SHA-256 Fingerprint") },
                        singleLine = true,
                        modifier = Modifier.fillMaxWidth(),
                    )
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        Button(
                            onClick = { onUpgradeLegacyPin(upgradePinInput) },
                            enabled = OkHttpClientFactory.isValidFullSha256(upgradePinInput),
                        ) {
                            Text("Verify & Upgrade")
                        }
                        OutlinedButton(onClick = onUnpair) {
                            Text("Re-pair Controller")
                        }
                    }
                }
            }

            // Adaptive Bento Metric Grid (Strictly real desktop API counts)
            val onlineWorkers = uiState.workers.count { it.isOnline }
            val activeTasks = uiState.tasks.count { it.state.equals("running", ignoreCase = true) }
            BentoGrid(
                compactColumns = 2,
                mediumColumns = 2,
                expandedColumns = 4,
                spacing = tokens.spacingSm,
                items = listOf(
                    {
                        MetricCard(
                            label = "PC Media",
                            value = uiState.controllerInfo?.totalMedia?.toString() ?: "—",
                            sublabel = "Library items",
                            icon = Icons.Outlined.PhotoLibrary,
                        )
                    },
                    {
                        MetricCard(
                            label = "Favourites",
                            value = uiState.controllerInfo?.totalFavourites?.toString() ?: "—",
                            sublabel = if (uiState.controllerInfo?.privateAuthorized == true) "Vault auth" else "Vault locked",
                            icon = Icons.Outlined.FavoriteBorder,
                        )
                    },
                    {
                        MetricCard(
                            label = "AI Workers",
                            value = "$onlineWorkers/${uiState.workers.size}",
                            sublabel = "Online nodes",
                            icon = Icons.Outlined.Memory,
                            accentColor = if (onlineWorkers > 0) tokens.status.success else MaterialTheme.colorScheme.onSurfaceVariant,
                            progressFraction = if (uiState.workers.isNotEmpty()) onlineWorkers.toFloat() / uiState.workers.size.toFloat() else null,
                        )
                    },
                    {
                        MetricCard(
                            label = "AI Tasks",
                            value = uiState.tasks.size.toString(),
                            sublabel = "$activeTasks running",
                            icon = Icons.Outlined.TaskAlt,
                            accentColor = if (activeTasks > 0) tokens.status.info else MaterialTheme.colorScheme.primary,
                            selected = activeTasks > 0,
                        )
                    },
                ),
            )

            // Storage Gauge Card (Strict real storageSummary)
            uiState.storageSummary?.let { storage ->
                val totalBytes = storage.totalBytes.coerceAtLeast(1L)
                val usedBytes = (totalBytes - storage.freeBytes).coerceAtLeast(0L)
                val usedFraction = (usedBytes.toFloat() / totalBytes.toFloat()).coerceIn(0f, 1f)
                val freeGb = storage.freeBytes / (1024f * 1024f * 1024f)
                val totalGb = totalBytes / (1024f * 1024f * 1024f)
                val usedGb = usedBytes / (1024f * 1024f * 1024f)

                PhotoStudioCard(modifier = Modifier.fillMaxWidth()) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.spacedBy(16.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        PhotoStudioRingGauge(
                            fraction = usedFraction,
                            centerLabel = "${(usedFraction * 100).toInt()}%",
                            caption = "Used",
                        )
                        Column(
                            modifier = Modifier.weight(1f),
                            verticalArrangement = Arrangement.spacedBy(6.dp),
                        ) {
                            Text(
                                text = "Ubuntu Controller Storage",
                                style = MaterialTheme.typography.titleMedium,
                                fontWeight = FontWeight.SemiBold,
                            )
                            PhotoStudioUsageBar(
                                label = String.format(Locale.US, "%.1f GB used", usedGb),
                                fraction = usedFraction,
                                valueText = String.format(Locale.US, "%.1f GB total", totalGb),
                            )
                            Text(
                                text = String.format(Locale.US, "%.1f GB available for mobile backups", freeGb),
                                style = MaterialTheme.typography.bodySmall,
                                color = MaterialTheme.colorScheme.onSurfaceVariant,
                            )
                        }
                    }
                }
            }

            // Paired Session Status Card
            ConnectionCard(
                title = session.serverName,
                endpoint = session.baseUrl,
                statusLabel = when {
                    session.isMockSession -> "Mock"
                    uiState.isConnected -> "Connected"
                    uiState.isReconnecting -> "Reconnecting"
                    else -> "Standby"
                },
                connected = uiState.isConnected,
                contractBadge = uiState.controllerInfo?.controllerVersion ?: session.controllerVersion,
            )
            PhotoStudioCard(modifier = Modifier.fillMaxWidth()) {
                if (session.isMockSession) {
                    PhotoStudioStatusBadge(
                        label = "MOCK FIXTURES MODE — NOT LIVE UBUNTU CONTROLLER",
                        color = tokens.status.error,
                    )
                } else if (uiState.isManuallyDisconnected) {
                    PhotoStudioStatusBadge(
                        label = "MANUALLY DISCONNECTED — AUTO-RECONNECT PAUSED",
                        color = tokens.status.warning,
                    )
                }

                PhotoStudioKeyValueRow("Device ID", session.deviceId, monospaceValue = true)
                PhotoStudioKeyValueRow("Installation", "${session.installationType.wireValue} (${session.approvalStatus})")
                PhotoStudioKeyValueRow("Backup Target", session.backupDestDir ?: "Mobile_Backups")
                PhotoStudioKeyValueRow(
                    "TLS Pin",
                    if (session.hasVerifiedFullSha256Pin) {
                        "${session.normalizedCertPin.take(12)}…${session.normalizedCertPin.takeLast(8)} (64-char)"
                    } else {
                        "${session.normalizedCertPin} (legacy prefix)"
                    },
                    monospaceValue = true,
                )
                PhotoStudioKeyValueRow(
                    "Controller Version",
                    uiState.controllerInfo?.controllerVersion ?: session.controllerVersion ?: "Unknown",
                    monospaceValue = true,
                )

                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Text(
                        text = stringResource(R.string.pc_auto_reconnect),
                        style = MaterialTheme.typography.bodyMedium,
                    )
                    Switch(
                        checked = uiState.autoReconnectEnabled,
                        onCheckedChange = onAutoReconnectChanged,
                    )
                }

                FlowRow(
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                    verticalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    Button(
                        onClick = onReconnect,
                        enabled = !uiState.isRefreshing && !uiState.isLegacyPinMigrationRequired,
                    ) {
                        Icon(Icons.Outlined.Refresh, contentDescription = null, modifier = Modifier.size(18.dp))
                        Spacer(modifier = Modifier.width(6.dp))
                        Text(stringResource(R.string.pc_reconnect))
                    }

                    if (uiState.isConnected || !uiState.isManuallyDisconnected) {
                        OutlinedButton(onClick = onDisconnect) {
                            Icon(Icons.Outlined.PowerOff, contentDescription = null, modifier = Modifier.size(18.dp))
                            Spacer(modifier = Modifier.width(6.dp))
                            Text(stringResource(R.string.pc_disconnect))
                        }
                    }

                    if (!session.isMockSession && !uiState.isLegacyPinMigrationRequired) {
                        OutlinedButton(
                            onClick = onRenewToken,
                            enabled = !uiState.isRefreshing,
                        ) {
                            Icon(Icons.Outlined.Key, contentDescription = null, modifier = Modifier.size(18.dp))
                            Spacer(modifier = Modifier.width(6.dp))
                            Text(stringResource(R.string.pc_renew_token))
                        }
                    }

                    OutlinedButton(
                        onClick = onUnpair,
                        colors = ButtonDefaults.outlinedButtonColors(contentColor = MaterialTheme.colorScheme.error),
                    ) {
                        Icon(Icons.Outlined.LinkOff, contentDescription = null, modifier = Modifier.size(18.dp))
                        Spacer(modifier = Modifier.width(6.dp))
                        Text(stringResource(R.string.pc_unpair))
                    }
                }
            }

            if (uiState.rememberedControllers.size > 1) {
                RememberedControllersCard(
                    controllers = uiState.rememberedControllers,
                    activeDeviceId = session.deviceId,
                    onSelect = onSwitchRememberedController,
                    onForget = onForgetRememberedController,
                )
            }

            uiState.capabilities?.let { caps ->
                PhotoStudioCard(modifier = Modifier.fillMaxWidth()) {
                    PhotoStudioSectionHeader(title = stringResource(R.string.pc_capabilities_title))
                    caps.features.forEach { (key, enabled) ->
                        PhotoStudioKeyValueRow(key, if (enabled) "Enabled" else "Disabled")
                    }
                    caps.plannedFeatures.forEach { (key, enabled) ->
                        PhotoStudioKeyValueRow(key, if (enabled) "Available" else "Planned (Server-Gated)")
                    }
                }
            }

            PcOperationsSection(
                uiState = uiState,
                onRefreshOps = onRefreshOps,
                onCreateTask = onCreateTask,
                onTaskAction = onTaskAction,
                onSendWol = onSendWol,
                onRestoreRemoteTrash = onRestoreRemoteTrash,
                onMoveRemoteToFolder = onMoveRemoteToFolder,
                onMutateAlbumItems = onMutateAlbumItems,
                onSetOnlineTaskManagerEnabled = onSetOnlineTaskManagerEnabled,
                onProbeOnlineTaskManager = onProbeOnlineTaskManager,
            )
        }

        Spacer(modifier = Modifier.height(12.dp))
    }

    if (showQrSheet) {
        QrScannerSheet(
            onQrDecoded = onPairQr,
            onDismiss = { showQrSheet = false },
        )
    }
}

@Composable
private fun RememberedControllersCard(
    controllers: List<PersistedMobileSession>,
    activeDeviceId: String?,
    onSelect: (String) -> Unit,
    onForget: (String) -> Unit,
) {
    PhotoStudioCard(modifier = Modifier.fillMaxWidth()) {
        PhotoStudioSectionHeader(title = "Remembered Controllers (${controllers.size})")
        controllers.forEach { entry ->
            val isActive = entry.deviceId == activeDeviceId
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Column(modifier = Modifier.weight(1f)) {
                    Text(
                        text = "${entry.serverName}${if (isActive) " (Active)" else ""}",
                        style = MaterialTheme.typography.bodyMedium,
                        fontWeight = FontWeight.Medium,
                    )
                    Text(
                        text = "${entry.host}:${entry.port} • ${if (entry.hasVerifiedFullSha256Pin) "64-char pin" else "legacy prefix"}",
                        style = PhotoStudioMonoStyle,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
                if (!isActive) {
                    OutlinedButton(onClick = { onSelect(entry.deviceId) }) {
                        Text("Use")
                    }
                }
                IconButton(onClick = { onForget(entry.deviceId) }) {
                    Icon(Icons.Outlined.DeleteOutline, contentDescription = "Forget controller")
                }
            }
        }
    }
}
