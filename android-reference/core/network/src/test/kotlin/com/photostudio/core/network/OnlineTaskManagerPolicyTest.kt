package com.photostudio.core.network

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class OnlineTaskManagerPolicyTest {

    @Test
    fun `resolveBaseUrl requires HTTPS and preserves explicitly selected ports`() {
        val httpsResolved = OnlineTaskManagerPolicy.resolveBaseUrl("", "192.168.1.8").getOrThrow()
        assertEquals("https://192.168.1.8:8772", httpsResolved)

        val tailscaleHost = OnlineTaskManagerPolicy.resolveBaseUrl("photostudio.tailnet.ts.net", null).getOrThrow()
        assertEquals("https://photostudio.tailnet.ts.net:8772", tailscaleHost)
        assertEquals("https://192.168.1.8:8770", OnlineTaskManagerPolicy.resolveBaseUrl("192.168.1.8:8770", null).getOrThrow())
        assertEquals("https://192.168.1.8:8772", OnlineTaskManagerPolicy.resolveBaseUrl("https://192.168.1.8:8772", null).getOrThrow())
        assertTrue(OnlineTaskManagerPolicy.resolveBaseUrl("https://192.168.1.8:70000", null).isFailure)
        assertTrue(OnlineTaskManagerPolicy.resolveBaseUrl("https://user@192.168.1.8", null).isFailure)

        val cleartextWan = OnlineTaskManagerPolicy.resolveBaseUrl("http://192.168.1.8:8770", null)
        assertTrue(cleartextWan.isFailure)
        assertTrue(cleartextWan.exceptionOrNull() is SecurityException)

        val loopbackHttp = OnlineTaskManagerPolicy.resolveBaseUrl("http://127.0.0.1:8770", null)
        assertTrue(loopbackHttp.isSuccess)
    }

    @Test
    fun `buildSafeEndpoint allows task and health endpoints and blocks private vault and bulk media on WAN`() {
        val base = "https://photostudio.tailnet.ts.net:8770"

        assertTrue(OnlineTaskManagerPolicy.isPathAllowedOnWan("/api/mobile/v1/health"))
        assertTrue(OnlineTaskManagerPolicy.isPathAllowedOnWan("/api/mobile/v1/tasks"))
        assertTrue(OnlineTaskManagerPolicy.isPathAllowedOnWan("/api/mobile/v1/workers"))

        assertFalse(OnlineTaskManagerPolicy.isPathAllowedOnWan("/api/mobile/v1/private/unlock"))
        assertFalse(OnlineTaskManagerPolicy.isPathAllowedOnWan("/api/mobile/v1/private/library"))
        assertFalse(OnlineTaskManagerPolicy.isPathAllowedOnWan("/api/mobile/v1/media/download?id=1"))
        assertFalse(OnlineTaskManagerPolicy.isPathAllowedOnWan("/api/mobile/v1/media/stream/42"))
        assertFalse(OnlineTaskManagerPolicy.isPathAllowedOnWan("/vault/items"))

        val allowed = OnlineTaskManagerPolicy.buildSafeEndpoint(base, "/api/mobile/v1/tasks")
        assertEquals("$base/api/mobile/v1/tasks", allowed.getOrThrow())

        val blocked = OnlineTaskManagerPolicy.buildSafeEndpoint(base, "/api/mobile/v1/private/library")
        assertTrue(blocked.isFailure)
        assertTrue(blocked.exceptionOrNull() is SecurityException)
    }
}
