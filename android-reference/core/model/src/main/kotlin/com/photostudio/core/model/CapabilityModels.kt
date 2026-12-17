package com.photostudio.core.model

enum class StoragePermissionMode {
    LEGACY_READ_WRITE_API28,
    SCOPED_STORAGE_API29,
    MEDIA_STORE_REQUESTS_API30_32,
    GRANULAR_MEDIA_API33,
    PARTIAL_ACCESS_CAPABLE_API34_PLUS,
}

enum class ProfileIsolationMode {
    PERSONAL_PROFILE,
    MANAGED_OR_WORK_PROFILE,
    PRIVATE_SPACE_PROFILE,
}

data class DeviceCapabilities(
    val sdkInt: Int,
    val androidRelease: String,
    val deviceManufacturer: String,
    val deviceModel: String,
    val storagePermissionMode: StoragePermissionMode,
    val hasMediaStoreTrash: Boolean,
    val hasGranularMediaPermissions: Boolean,
    val hasPartialMediaAccess: Boolean,
    val hasLocalNetworkPermissionGate: Boolean,
    val hasHardwareRenderEffect: Boolean,
    val hasBiometricPrompt: Boolean,
    val hasForegroundDataSyncType: Boolean,
    val profileIsolationMode: ProfileIsolationMode,
    val isIsolatedProfile: Boolean,
)
