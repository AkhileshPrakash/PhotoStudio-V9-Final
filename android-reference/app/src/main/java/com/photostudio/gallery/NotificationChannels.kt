package com.photostudio.gallery

import android.app.NotificationChannel
import android.app.NotificationManager
import android.content.Context

object NotificationChannels {
    const val SYNC_CHANNEL_ID = "photostudio_sync"
    const val UPDATES_CHANNEL_ID = "photostudio_updates"
    const val SYNC_NOTIFICATION_ID = 4101

    fun ensureCreated(context: Context) {
        val nm = context.getSystemService(Context.NOTIFICATION_SERVICE) as? NotificationManager ?: return

        val syncChannel = NotificationChannel(
            SYNC_CHANNEL_ID,
            context.getString(R.string.notif_channel_sync_name),
            NotificationManager.IMPORTANCE_LOW,
        ).apply {
            description = context.getString(R.string.notif_channel_sync_desc)
            setShowBadge(false)
        }

        val updateChannel = NotificationChannel(
            UPDATES_CHANNEL_ID,
            context.getString(R.string.notif_channel_updates_name),
            NotificationManager.IMPORTANCE_DEFAULT,
        ).apply {
            description = context.getString(R.string.notif_channel_updates_desc)
        }

        nm.createNotificationChannels(listOf(syncChannel, updateChannel))
    }
}
