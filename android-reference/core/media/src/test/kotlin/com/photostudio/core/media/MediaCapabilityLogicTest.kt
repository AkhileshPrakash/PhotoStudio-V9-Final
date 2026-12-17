package com.photostudio.core.media

import com.photostudio.core.model.ProfileIsolationMode
import com.photostudio.core.model.StoragePermissionMode
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class MediaCapabilityLogicTest {

    private val provider = AndroidCapabilityProvider()

    @Test
    fun `api 28 uses legacy read write permissions and disables android 11 trash`() {
        val caps = provider.inspect(ProfileIsolationMode.PERSONAL_PROFILE, sdkInt = 28)
        assertEquals(StoragePermissionMode.LEGACY_READ_WRITE_API28, caps.storagePermissionMode)
        assertFalse(caps.hasMediaStoreTrash)
        assertFalse(caps.hasGranularMediaPermissions)
        assertFalse(caps.hasPartialMediaAccess)
        assertFalse(caps.hasLocalNetworkPermissionGate)

        val perms = MediaPermissionHelper.requiredMediaPermissions(sdkInt = 28).toSet()
        assertEquals(
            setOf(
                android.Manifest.permission.READ_EXTERNAL_STORAGE,
                android.Manifest.permission.WRITE_EXTERNAL_STORAGE,
            ),
            perms,
        )
    }

    @Test
    fun `api 31 Galaxy M51 uses media store requests without granular permissions`() {
        val caps = provider.inspect(ProfileIsolationMode.PERSONAL_PROFILE, sdkInt = 31)
        assertEquals(StoragePermissionMode.MEDIA_STORE_REQUESTS_API30_32, caps.storagePermissionMode)
        assertTrue(caps.hasMediaStoreTrash)
        assertFalse(caps.hasGranularMediaPermissions)
        assertTrue(caps.hasHardwareRenderEffect)
    }

    @Test
    fun `api 34 and 37 enable partial access and local network gate flags`() {
        val caps34 = provider.inspect(ProfileIsolationMode.MANAGED_OR_WORK_PROFILE, sdkInt = 34)
        assertEquals(StoragePermissionMode.PARTIAL_ACCESS_CAPABLE_API34_PLUS, caps34.storagePermissionMode)
        assertTrue(caps34.hasPartialMediaAccess)
        assertTrue(caps34.isIsolatedProfile)
        assertFalse(caps34.hasLocalNetworkPermissionGate)

        val caps37 = provider.inspect(ProfileIsolationMode.PERSONAL_PROFILE, sdkInt = 37)
        assertTrue(caps37.hasLocalNetworkPermissionGate)
    }
}
