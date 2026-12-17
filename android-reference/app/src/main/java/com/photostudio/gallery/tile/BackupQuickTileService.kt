package com.photostudio.gallery.tile

import android.service.quicksettings.Tile
import android.service.quicksettings.TileService
import com.photostudio.gallery.sync.BackupWorkScheduler

class BackupQuickTileService : TileService() {

    override fun onStartListening() {
        super.onStartListening()
        qsTile?.apply {
            state = Tile.STATE_INACTIVE
            label = "PhotoStudio Sync"
            updateTile()
        }
    }

    override fun onClick() {
        super.onClick()
        BackupWorkScheduler.triggerSyncNow(applicationContext, wifiOnly = true)
        qsTile?.apply {
            state = Tile.STATE_ACTIVE
            label = "Sync Queued"
            updateTile()
        }
    }
}
