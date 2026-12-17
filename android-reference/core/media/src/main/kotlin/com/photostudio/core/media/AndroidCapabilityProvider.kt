package com.photostudio.core.media

import android.os.Build
import com.photostudio.core.model.DeviceCapabilities
import com.photostudio.core.model.ProfileIsolationMode
import com.photostudio.core.model.StoragePermissionMode
import javax.inject.Inject
import javax.inject.Singleton

@Singleton
class AndroidCapabilityProvider @Inject constructor() {

    fun inspect(
        profileIsolationMode: ProfileIsolationMode,
        sdkInt: Int = Build.VERSION.SDK_INT,
    ): DeviceCapabilities {
        val storageMode = storageModeForApi(sdkInt)
        return DeviceCapabilities(
            sdkInt = sdkInt,
            androidRelease = Build.VERSION.RELEASE.orEmpty(),
            deviceManufacturer = Build.MANUFACTURER.orEmpty(),
            deviceModel = Build.MODEL.orEmpty(),
            storagePermissionMode = storageMode,
            hasMediaStoreTrash = sdkInt >= Build.VERSION_CODES.R,
            hasGranularMediaPermissions = sdkInt >= Build.VERSION_CODES.TIRAMISU,
            hasPartialMediaAccess = sdkInt >= Build.VERSION_CODES.UPSIDE_DOWN_CAKE,
            hasLocalNetworkPermissionGate = sdkInt >= 37,
            hasHardwareRenderEffect = sdkInt >= Build.VERSION_CODES.S,
            hasBiometricPrompt = sdkInt >= Build.VERSION_CODES.P,
            hasForegroundDataSyncType = sdkInt >= Build.VERSION_CODES.UPSIDE_DOWN_CAKE,
            profileIsolationMode = profileIsolationMode,
            isIsolatedProfile = profileIsolationMode != ProfileIsolationMode.PERSONAL_PROFILE,
        )
    }

    companion object {
        fun storageModeForApi(sdkInt: Int): StoragePermissionMode = when {
            sdkInt >= Build.VERSION_CODES.UPSIDE_DOWN_CAKE -> StoragePermissionMode.PARTIAL_ACCESS_CAPABLE_API34_PLUS
            sdkInt >= Build.VERSION_CODES.TIRAMISU -> StoragePermissionMode.GRANULAR_MEDIA_API33
            sdkInt >= Build.VERSION_CODES.R -> StoragePermissionMode.MEDIA_STORE_REQUESTS_API30_32
            sdkInt >= Build.VERSION_CODES.Q -> StoragePermissionMode.SCOPED_STORAGE_API29
            else -> StoragePermissionMode.LEGACY_READ_WRITE_API28
        }
    }
}
