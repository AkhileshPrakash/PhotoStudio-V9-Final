package com.photostudio.core.model

import kotlinx.serialization.json.Json
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class ModelContractTest {

    private val json = Json {
        ignoreUnknownKeys = true
        encodeDefaults = true
    }

    @Test
    fun `V7_0_0 contract metadata matches live controller OpenAPI 62-path spec`() {
        assertEquals("1.2.0-ps7.0.0", ContractVersion.CONTRACT_VERSION)
        assertEquals("1.2.0", ContractVersion.CHANGELOG_VERSION)
        assertEquals("v1", ContractVersion.API_VERSION)
        assertEquals("/api/mobile/v1", ContractVersion.API_BASE_PATH)
        assertEquals(8765, ContractVersion.DEFAULT_HTTPS_PORT)
        assertEquals(8766, ContractVersion.UDP_DISCOVERY_PORT)
        assertEquals("PHOTOSTUDIO_DISCOVER_V1", ContractVersion.UDP_DISCOVERY_PROBE)
        assertEquals(62, ContractVersion.EXPECTED_OPENAPI_PATH_COUNT)
        assertEquals("X-PhotoStudio-Private-Session", ContractVersion.HEADER_PRIVATE_SESSION)
        assertEquals("Last-Event-ID", ContractVersion.HEADER_LAST_EVENT_ID)
        assertTrue(ContractVersion.IS_SPEC_FROZEN)
    }

    @Test
    fun `all 7 required navigation sections exist`() {
        val routes = NavDestination.entries.map { it.route }.toSet()
        assertEquals(
            setOf("gallery", "albums", "people", "folders", "pc_controller", "sync", "more"),
            routes,
        )
    }

    @Test
    fun `pair request and QR payload match V7 snake_case contract`() {
        val request = PairRequest(
            code = "MOB-123456",
            deviceName = "Samsung M51",
            deviceModel = "SM-M515F",
            osVersion = "Android 12",
            installationId = "inst_normal_01",
            installationType = InstallationType.NORMAL.wireValue,
            apkVersion = "0.1.0",
        )
        val encoded = json.encodeToString(request)
        assertTrue(encoded.contains("\"installation_id\":\"inst_normal_01\""))
        assertTrue(encoded.contains("\"installation_type\":\"normal\""))
        val decoded = json.decodeFromString<PairRequest>(encoded)
        assertEquals(request, decoded)
    }

    @Test
    fun `all V1_1_1 sync, people, task, private, and apk DTOs serialize cleanly`() {
        val uploadInit = UploadInitRequest(
            filename = "IMG_001.jpg",
            relativePath = "DCIM/Camera/IMG_001.jpg",
            totalSize = 1048576L,
            sha256 = "abcd".repeat(16),
            mimeType = "image/jpeg",
        )
        assertEquals(uploadInit, json.decodeFromString<UploadInitRequest>(json.encodeToString(uploadInit)))

        val refReq = PersonReferenceMutationRequest(
            personId = 10L,
            action = "add",
            mediaId = 42L,
            faceIdx = 2,
        )
        val encodedRef = json.encodeToString(refReq)
        assertTrue(encodedRef.contains("\"face_idx\":2"))
        assertEquals(refReq, json.decodeFromString<PersonReferenceMutationRequest>(encodedRef))

        val bulkReq = BulkReviewRequest(
            action = "reject_all",
            reviewIds = listOf(1L, 2L, 3L),
            personId = 10L,
        )
        assertEquals(bulkReq, json.decodeFromString<BulkReviewRequest>(json.encodeToString(bulkReq)))

        val taskReq = CreateTaskRequest(
            stage = "face_scan",
            scanScope = "unscanned",
            workerId = "worker-ubuntu-01",
        )
        val encodedTask = json.encodeToString(taskReq)
        assertTrue(encodedTask.contains("\"scan_scope\":\"unscanned\""))
        assertEquals(taskReq, json.decodeFromString<CreateTaskRequest>(encodedTask))

        val unlockResp = PrivateUnlockResponse(
            privateSession = "psess_abc123",
            expiresAt = "2026-12-01T18:00:00Z",
            ttlSeconds = 300L,
        )
        assertEquals(unlockResp, json.decodeFromString<PrivateUnlockResponse>(json.encodeToString(unlockResp)))

        val apkResp = ApkManifestResponse(
            channel = "stable",
            latest = ApkChannelReleaseDto(
                channel = "stable",
                versionName = "0.1.0",
                versionCode = 1L,
                sha256 = "ef".repeat(32),
                sizeBytes = 12_000_000L,
            ),
        )
        assertEquals(apkResp, json.decodeFromString<ApkManifestResponse>(json.encodeToString(apkResp)))
    }
}
