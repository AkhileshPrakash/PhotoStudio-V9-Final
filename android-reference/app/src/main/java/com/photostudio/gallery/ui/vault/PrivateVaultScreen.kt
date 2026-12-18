package com.photostudio.gallery.ui.vault

import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.DeleteForever
import androidx.compose.material.icons.outlined.Fingerprint
import androidx.compose.material.icons.outlined.Key
import androidx.compose.material.icons.outlined.Lock
import androidx.compose.material.icons.outlined.LockOpen
import androidx.compose.material.icons.outlined.RestorePage
import androidx.compose.material.icons.outlined.Shield
import androidx.compose.material.icons.outlined.Visibility
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.unit.dp
import com.photostudio.core.security.LocalVaultItem
import com.photostudio.gallery.ui.designsystem.PhotoStudioCard
import com.photostudio.gallery.ui.designsystem.PhotoStudioEmptyState
import com.photostudio.gallery.ui.designsystem.PhotoStudioErrorBanner
import com.photostudio.gallery.ui.designsystem.PhotoStudioPrimaryButton
import com.photostudio.gallery.ui.designsystem.PhotoStudioSectionHeader
import com.photostudio.gallery.ui.designsystem.PhotoStudioStatusBadge
import com.photostudio.gallery.ui.theme.PhotoStudioDesign
import com.photostudio.gallery.ui.theme.PhotoStudioMonoStyle
import com.photostudio.gallery.ui.theme.PhotoStudioTheme

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun PrivateVaultScreen(
    uiState: PrivateVaultUiState,
    onSetupPin: (String) -> Unit,
    onUnlockPin: (String) -> Unit,
    onTriggerBiometric: () -> Unit,
    onLockVault: () -> Unit,
    onOpenItemPreview: (LocalVaultItem) -> Unit,
    onCloseItemPreview: () -> Unit,
    onExportRestoreItem: (LocalVaultItem) -> Unit,
    onUnlockPcPrivate: (String?) -> Unit,
    modifier: Modifier = Modifier,
    onChangePin: (currentPin: String, newPin: String) -> Unit = { _, _ -> },
    onSetAutoLockSeconds: (Int) -> Unit = {},
    onDeleteItemPermanently: (LocalVaultItem) -> Unit = {},
) {
    val tokens = PhotoStudioDesign.tokens
    var pinInput by remember { mutableStateOf("") }
    var showChangePinDialog by remember { mutableStateOf(false) }
    var pendingDeleteItem by remember { mutableStateOf<LocalVaultItem?>(null) }

    LazyColumn(
        modifier = modifier
            .fillMaxSize()
            .navigationBarsPadding(),
        contentPadding = PaddingValues(tokens.screenPadding),
        verticalArrangement = Arrangement.spacedBy(tokens.sectionGap),
    ) {
        item {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Column(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                    Text(
                        text = "Private Vault",
                        style = MaterialTheme.typography.headlineSmall,
                        fontWeight = FontWeight.SemiBold,
                        modifier = Modifier.semantics { heading() },
                    )
                    PhotoStudioStatusBadge(
                        label = if (uiState.isUnlocked) "Unlocked • AES-256-GCM" else "Locked • .nomedia Isolated",
                        color = if (uiState.isUnlocked) tokens.status.success else MaterialTheme.colorScheme.primary,
                        icon = if (uiState.isUnlocked) Icons.Outlined.LockOpen else Icons.Outlined.Lock,
                    )
                }
                if (uiState.isUnlocked) {
                    OutlinedButton(onClick = onLockVault) {
                        Icon(Icons.Outlined.Lock, contentDescription = null, modifier = Modifier.size(18.dp))
                        Spacer(Modifier.width(4.dp))
                        Text("Lock")
                    }
                }
            }
        }

        uiState.errorMessage?.let { err ->
            item { PhotoStudioErrorBanner(message = err) }
        }

        if (!uiState.isUnlocked) {
            item {
                PhotoStudioCard(modifier = Modifier.fillMaxWidth()) {
                    Row(
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(12.dp),
                    ) {
                        Box(
                            modifier = Modifier
                                .size(48.dp)
                                .clip(CircleShape)
                                .background(MaterialTheme.colorScheme.primaryContainer),
                            contentAlignment = Alignment.Center,
                        ) {
                            Icon(
                                imageVector = Icons.Outlined.Shield,
                                contentDescription = null,
                                tint = MaterialTheme.colorScheme.primary,
                            )
                        }
                        Text(
                            text = if (uiState.hasPinConfigured) {
                                "Unlock Private Vault with Biometric or PIN"
                            } else {
                                "Set a Vault PIN (min 4 chars) to initialize hardware-backed AES-256-GCM encryption"
                            },
                            style = MaterialTheme.typography.titleMedium,
                            modifier = Modifier.weight(1f),
                        )
                    }
                    OutlinedTextField(
                        value = pinInput,
                        onValueChange = { pinInput = it },
                        label = { Text("Vault PIN") },
                        visualTransformation = PasswordVisualTransformation(),
                        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.NumberPassword),
                        singleLine = true,
                        modifier = Modifier.fillMaxWidth(),
                    )
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        PhotoStudioPrimaryButton(
                            text = if (uiState.hasPinConfigured) "Unlock PIN" else "Create & Unlock",
                            icon = Icons.Outlined.LockOpen,
                            onClick = {
                                if (uiState.hasPinConfigured) onUnlockPin(pinInput) else onSetupPin(pinInput)
                                pinInput = ""
                            },
                        )
                        if (uiState.hasPinConfigured) {
                            OutlinedButton(onClick = onTriggerBiometric) {
                                Icon(Icons.Outlined.Fingerprint, contentDescription = null)
                                Spacer(Modifier.width(6.dp))
                                Text("Biometric")
                            }
                        }
                    }
                }
            }
        } else {
            // Security Controls
            item {
                PhotoStudioCard(modifier = Modifier.fillMaxWidth()) {
                    PhotoStudioSectionHeader(title = "Vault Security Controls")
                    FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        listOf(
                            0 to "Lock Immediately",
                            60 to "Auto-Lock 1 min",
                            300 to "Auto-Lock 5 min",
                        ).forEach { (secs, label) ->
                            FilterChip(
                                selected = uiState.vaultAutoLockSeconds == secs,
                                onClick = { onSetAutoLockSeconds(secs) },
                                label = { Text(label) },
                            )
                        }
                    }
                    if (uiState.hasPinConfigured) {
                        OutlinedButton(onClick = { showChangePinDialog = true }) {
                            Icon(Icons.Outlined.Key, contentDescription = null, modifier = Modifier.size(18.dp))
                            Spacer(Modifier.width(6.dp))
                            Text("Change Vault PIN")
                        }
                    }
                }
            }

            item {
                PhotoStudioSectionHeader(
                    title = "Encrypted Local Vault (${uiState.localItems.size})",
                    subtitle = "Protected by Android Keystore & FLAG_SECURE",
                )
            }

            if (uiState.localItems.isEmpty()) {
                item {
                    PhotoStudioCard(modifier = Modifier.fillMaxWidth()) {
                        PhotoStudioEmptyState(
                            icon = Icons.Outlined.Lock,
                            title = "Vault is Empty",
                            body = "Select items in Gallery or Viewer and choose 'Lock in Vault' to encrypt them out of public storage.",
                        )
                    }
                }
            } else {
                items(uiState.localItems, key = { it.id }) { item ->
                    PhotoStudioCard(
                        contentPadding = PaddingValues(12.dp),
                        modifier = Modifier.fillMaxWidth(),
                    ) {
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            Column(modifier = Modifier.weight(1f)) {
                                Text(item.displayName, fontWeight = FontWeight.Medium)
                                Text(
                                    text = "${item.mimeType} • ${item.sizeBytes / 1024} KB (AES-GCM)",
                                    style = PhotoStudioMonoStyle,
                                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                                )
                            }
                            Row {
                                IconButton(onClick = { onOpenItemPreview(item) }) {
                                    Icon(Icons.Outlined.Visibility, contentDescription = "Decrypt preview")
                                }
                                IconButton(onClick = { onExportRestoreItem(item) }) {
                                    Icon(Icons.Outlined.RestorePage, contentDescription = "Restore to gallery")
                                }
                                IconButton(onClick = { pendingDeleteItem = item }) {
                                    Icon(
                                        Icons.Outlined.DeleteForever,
                                        contentDescription = "Delete permanently",
                                        tint = MaterialTheme.colorScheme.error,
                                    )
                                }
                            }
                        }
                    }
                }
            }

            if (uiState.isPairedToPc) {
                item {
                    PhotoStudioCard(modifier = Modifier.fillMaxWidth()) {
                        PhotoStudioSectionHeader(
                            title = "PC Private Library",
                            subtitle = "Double-Gate Session Auth",
                        )
                        Text(
                            text = "Requires PC private_authorized=1, X-PhotoStudio-Private-Auth: 1, and short-lived X-PhotoStudio-Private-Session from /private/unlock.",
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                        )
                        if (uiState.isLoadingPcPrivate) {
                            LinearProgressIndicator(modifier = Modifier.fillMaxWidth())
                        }
                        PhotoStudioPrimaryButton(
                            text = "Unlock & Browse PC Private Library",
                            onClick = { onUnlockPcPrivate(pinInput.takeIf { it.isNotBlank() }) },
                        )
                        uiState.pcPrivateItems.forEach { remote ->
                            Text(
                                text = "• #${remote.id} ${remote.path} (${remote.size / 1024} KB)",
                                style = PhotoStudioMonoStyle,
                            )
                        }
                    }
                }
            }
        }

        item { Spacer(Modifier.height(16.dp)) }
    }

    val previewBitmap = uiState.activePreviewBitmap
    val previewItem = uiState.activePreviewItem
    if (previewBitmap != null && previewItem != null) {
        AlertDialog(
            onDismissRequest = onCloseItemPreview,
            title = { Text(previewItem.displayName) },
            text = {
                Image(
                    bitmap = previewBitmap,
                    contentDescription = previewItem.displayName,
                    contentScale = ContentScale.Fit,
                    modifier = Modifier
                        .fillMaxWidth()
                        .height(320.dp),
                )
            },
            confirmButton = {
                TextButton(onClick = onCloseItemPreview) { Text("Close") }
            },
        )
    }

    if (showChangePinDialog) {
        var currentPin by remember { mutableStateOf("") }
        var newPin by remember { mutableStateOf("") }
        AlertDialog(
            onDismissRequest = { showChangePinDialog = false },
            title = { Text("Change Vault PIN") },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedTextField(
                        value = currentPin,
                        onValueChange = { currentPin = it },
                        label = { Text("Current PIN") },
                        visualTransformation = PasswordVisualTransformation(),
                        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.NumberPassword),
                        singleLine = true,
                    )
                    OutlinedTextField(
                        value = newPin,
                        onValueChange = { newPin = it },
                        label = { Text("New PIN (min 4 chars)") },
                        visualTransformation = PasswordVisualTransformation(),
                        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.NumberPassword),
                        singleLine = true,
                    )
                }
            },
            confirmButton = {
                Button(
                    onClick = {
                        onChangePin(currentPin, newPin)
                        showChangePinDialog = false
                    },
                    enabled = currentPin.isNotBlank() && newPin.trim().length >= 4,
                ) { Text("Update PIN") }
            },
            dismissButton = {
                TextButton(onClick = { showChangePinDialog = false }) { Text("Cancel") }
            },
        )
    }

    pendingDeleteItem?.let { item ->
        AlertDialog(
            onDismissRequest = { pendingDeleteItem = null },
            title = { Text("Delete Permanently?") },
            text = { Text("Permanently shred encrypted '${item.displayName}' from Private Vault? This cannot be undone.") },
            confirmButton = {
                Button(
                    onClick = {
                        onDeleteItemPermanently(item)
                        pendingDeleteItem = null
                    },
                ) { Text("Delete Forever") }
            },
            dismissButton = {
                TextButton(onClick = { pendingDeleteItem = null }) { Text("Cancel") }
            },
        )
    }
}

@Preview(showBackground = true)
@Composable
private fun PrivateVaultPreview() {
    PhotoStudioTheme {
        PrivateVaultScreen(
            uiState = PrivateVaultUiState(
                isUnlocked = true,
                hasPinConfigured = true,
                isPairedToPc = true,
                localItems = listOf(
                    LocalVaultItem("v1", "PASSPORT_SCAN.jpg", "image/jpeg", "DCIM/Camera", 450_000L, 0L, false),
                ),
            ),
            onSetupPin = {},
            onUnlockPin = {},
            onTriggerBiometric = {},
            onLockVault = {},
            onOpenItemPreview = {},
            onCloseItemPreview = {},
            onExportRestoreItem = {},
            onUnlockPcPrivate = {},
        )
    }
}
