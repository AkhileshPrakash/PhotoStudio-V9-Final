package com.photostudio.gallery.widget

import android.content.Context
import androidx.compose.runtime.Composable
import androidx.compose.ui.unit.dp
import androidx.glance.GlanceId
import androidx.glance.GlanceModifier
import androidx.glance.GlanceTheme
import androidx.glance.action.ActionParameters
import androidx.glance.action.actionStartActivity
import androidx.glance.action.clickable
import androidx.glance.appwidget.GlanceAppWidget
import androidx.glance.appwidget.GlanceAppWidgetReceiver
import androidx.glance.appwidget.action.ActionCallback
import androidx.glance.appwidget.action.actionRunCallback
import androidx.glance.appwidget.provideContent
import androidx.glance.background
import androidx.glance.layout.Alignment
import androidx.glance.layout.Column
import androidx.glance.layout.Row
import androidx.glance.layout.Spacer
import androidx.glance.layout.fillMaxSize
import androidx.glance.layout.fillMaxWidth
import androidx.glance.layout.height
import androidx.glance.layout.padding
import androidx.glance.text.FontWeight
import androidx.glance.text.Text
import androidx.glance.text.TextStyle
import com.photostudio.core.media.db.LocalMediaDao
import com.photostudio.core.media.db.SyncQueueDao
import com.photostudio.core.security.PairedSessionStore
import com.photostudio.gallery.MainActivity
import com.photostudio.gallery.sync.BackupWorkScheduler
import dagger.hilt.EntryPoint
import dagger.hilt.InstallIn
import dagger.hilt.android.EntryPointAccessors
import dagger.hilt.components.SingletonComponent
import kotlinx.coroutines.flow.first

@EntryPoint
@InstallIn(SingletonComponent::class)
interface WidgetEntryPoint {
    fun localMediaDao(): LocalMediaDao
    fun syncQueueDao(): SyncQueueDao
    fun pairedSessionStore(): PairedSessionStore
}

class PhotoStudioGlanceWidget : GlanceAppWidget() {
    override suspend fun provideGlance(context: Context, id: GlanceId) {
        val ep = EntryPointAccessors.fromApplication(context.applicationContext, WidgetEntryPoint::class.java)
        val mediaCount = runCatching { ep.localMediaDao().observeActiveCount().first() }.getOrDefault(0)
        val pendingCount = runCatching { ep.syncQueueDao().observePendingCount().first() }.getOrDefault(0)
        val pcName = ep.pairedSessionStore().session.value?.serverName

        provideContent {
            GlanceTheme {
                WidgetContent(
                    mediaCount = mediaCount,
                    pendingCount = pendingCount,
                    pcName = pcName,
                )
            }
        }
    }
}

@Composable
private fun WidgetContent(
    mediaCount: Int,
    pendingCount: Int,
    pcName: String?,
) {
    Column(
        modifier = GlanceModifier
            .fillMaxSize()
            .background(GlanceTheme.colors.surface)
            .padding(12.dp)
            .clickable(actionStartActivity<MainActivity>()),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Text(
            text = "PhotoStudio",
            style = TextStyle(
                color = GlanceTheme.colors.primary,
                fontWeight = FontWeight.Bold,
            ),
        )
        Spacer(GlanceModifier.height(4.dp))
        Text(
            text = "$mediaCount local items • $pendingCount queued",
            style = TextStyle(color = GlanceTheme.colors.onSurface),
        )
        Text(
            text = pcName?.let { "PC: $it" } ?: "Standalone Offline",
            style = TextStyle(color = GlanceTheme.colors.onSurfaceVariant),
        )
        Spacer(GlanceModifier.height(8.dp))
        Row(modifier = GlanceModifier.fillMaxWidth(), horizontalAlignment = Alignment.End) {
            Text(
                text = "Sync Now",
                style = TextStyle(
                    color = GlanceTheme.colors.primary,
                    fontWeight = FontWeight.Medium,
                ),
                modifier = GlanceModifier
                    .padding(horizontal = 8.dp, vertical = 4.dp)
                    .clickable(actionRunCallback<SyncNowWidgetAction>()),
            )
        }
    }
}

class SyncNowWidgetAction : ActionCallback {
    override suspend fun onAction(
        context: Context,
        glanceId: GlanceId,
        parameters: ActionParameters,
    ) {
        BackupWorkScheduler.triggerSyncNow(context, wifiOnly = true)
    }
}

class PhotoStudioWidgetReceiver : GlanceAppWidgetReceiver() {
    override val glanceAppWidget: GlanceAppWidget = PhotoStudioGlanceWidget()
}
