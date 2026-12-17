package com.photostudio.gallery.ui.extras

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Button
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.photostudio.core.model.ApkChannelReleaseDto
import com.photostudio.core.model.ApkManifestResponse
import com.photostudio.gallery.BuildConfig
import com.photostudio.gallery.ui.designsystem.GlassBottomSheet
import com.photostudio.gallery.ui.designsystem.GlassCard

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun ApkUpdateSheet(
    manifest: ApkManifestResponse?,
    isChecking: Boolean,
    isDownloading: Boolean,
    statusMessage: String?,
    onCheckUpdates: () -> Unit,
    onInstallRelease: (ApkChannelReleaseDto) -> Unit,
    onDismiss: () -> Unit,
    downloadProgressFraction: Float? = null,
) {
    GlassBottomSheet(onDismissRequest = onDismiss) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 20.dp, vertical = 12.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            Text(
                text = "PhotoStudio Signed Self-Updater",
                style = MaterialTheme.typography.titleLarge,
                fontWeight = FontWeight.SemiBold,
            )
            Text(
                text = "Current Version: ${BuildConfig.VERSION_NAME} (code ${BuildConfig.VERSION_CODE})",
                style = MaterialTheme.typography.bodyMedium,
            )
            if (isChecking) {
                LinearProgressIndicator(modifier = Modifier.fillMaxWidth())
            } else if (isDownloading) {
                val frac = downloadProgressFraction
                if (frac != null) {
                    Text(
                        text = "Downloading APK: ${(frac * 100f).toInt().coerceIn(0, 100)}%",
                        style = MaterialTheme.typography.labelMedium,
                    )
                    LinearProgressIndicator(
                        progress = { frac.coerceIn(0f, 1f) },
                        modifier = Modifier.fillMaxWidth(),
                    )
                } else {
                    LinearProgressIndicator(modifier = Modifier.fillMaxWidth())
                }
            }
            statusMessage?.let {
                Text(it, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.primary)
            }
            Button(
                onClick = onCheckUpdates,
                enabled = !isChecking && !isDownloading,
                modifier = Modifier.fillMaxWidth(),
            ) {
                Text("Check PC Controller Update Manifest")
            }

            val latest = manifest?.latest
            if (latest != null) {
                GlassCard(
                    isSecondary = true,
                    contentPadding = PaddingValues(14.dp),
                    verticalArrangement = Arrangement.spacedBy(6.dp),
                    modifier = Modifier.fillMaxWidth(),
                ) {
                    Text(
                        text = "Latest (${latest.channel}): v${latest.versionName} (${latest.versionCode})",
                        fontWeight = FontWeight.Medium,
                    )
                    Text("SHA-256: ${latest.sha256.take(24)}...", style = MaterialTheme.typography.bodySmall)
                    latest.releaseNotes?.let {
                        Text(it, style = MaterialTheme.typography.bodySmall)
                    }
                    if (latest.versionCode > BuildConfig.VERSION_CODE.toLong()) {
                        Button(
                            onClick = { onInstallRelease(latest) },
                            enabled = !isDownloading,
                        ) {
                            Text("Download, Verify Signature & Install")
                        }
                    } else {
                        OutlinedButton(
                            onClick = { onInstallRelease(latest) },
                            enabled = !isDownloading,
                        ) {
                            Text("Re-verify & Install")
                        }
                    }
                }
            }
        }
    }
}
