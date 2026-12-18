package com.photostudio.core.network

import com.photostudio.core.model.AlbumItemsMutationRequest
import com.photostudio.core.model.ApkUploadRequest
import com.photostudio.core.model.BulkReviewRequest
import com.photostudio.core.model.ContractVersion
import com.photostudio.core.model.CreateOrRenameAlbumRequest
import com.photostudio.core.model.CreateSyncRuleRequest
import com.photostudio.core.model.CreateTaskRequest
import com.photostudio.core.model.InstallationType
import com.photostudio.core.model.LocalMediaFingerprint
import com.photostudio.core.model.MediaMoveRequest
import com.photostudio.core.model.PairRequest
import com.photostudio.core.model.PersonGroupMutationRequest
import com.photostudio.core.model.PersonProfileVerifyRequest
import com.photostudio.core.model.PersonReferenceMutationRequest
import com.photostudio.core.model.PrivateUnlockRequest
import com.photostudio.core.model.RelayStageRequest
import com.photostudio.core.model.ReviewDecisionRequest
import com.photostudio.core.model.SyncDiffRequest
import com.photostudio.core.model.TaskActionRequest
import com.photostudio.core.model.TransferPreviewRequest
import com.photostudio.core.model.TrashMutationRequest
import com.photostudio.core.model.UpdatePersonSubscriptionRequest
import com.photostudio.core.model.UploadFinalizeRequest
import com.photostudio.core.model.UploadInitRequest
import com.photostudio.core.model.V2pExtractRequest
import com.photostudio.core.model.V2pFramePreviewRequest
import com.photostudio.core.model.V2pInspectRequest
import com.photostudio.core.model.WolRequest
import java.io.ByteArrayOutputStream
import kotlinx.coroutines.flow.take
import kotlinx.coroutines.flow.toList
import kotlinx.coroutines.test.runTest
import mockwebserver3.MockResponse
import mockwebserver3.MockWebServer
import okhttp3.Request
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class ContractMockDesktopApiClientTest {

    private val mockClient = ContractMockDesktopApiClient()

    @Test
    fun `mock client clearly flags mock mode and matches fixtures`() = runTest {
        assertTrue(mockClient.isMockClient)
        assertEquals(ContractVersion.CONTRACT_VERSION, mockClient.contractVersion)

        val health = mockClient.checkHealth(ContractVersion.MOCK_SERVER_URL).getOrThrow()
        assertTrue(health.mock)
        assertEquals("ok", health.status)

        val pair = mockClient.pair(
            ContractVersion.MOCK_SERVER_URL,
            PairRequest(
                code = "MOB-123456",
                deviceName = "Samsung M51",
                deviceModel = "SM-M515F",
                osVersion = "Android 12",
                installationId = "inst_normal_01",
                installationType = InstallationType.NORMAL.wireValue,
                apkVersion = "0.1.0",
            ),
        ).getOrThrow()
        assertEquals("mob_mock001", pair.deviceId)
        assertEquals("approved", pair.approvalStatus)
    }

    @Test
    fun `http client covers all 56 endpoints including sync, people, tasks, private double gate, and apk`() = runTest {
        val server = MockWebServer()
        server.start()
        try {
            fun enqueueJson(body: String, code: Int = 200) {
                server.enqueue(MockResponse.Builder().code(code).body(body).build())
            }

            enqueueJson("""{"device_id":"mob_live01","auth_token":"tok_initial","approval_status":"approved","permissions":{"browse_library":true}}""")
            enqueueJson("""{"openapi":"3.0.3","paths":{"/api/mobile/v1/health":{}}}""")
            enqueueJson("""{"api_version":"v1","controller_version":"7.0.0","features":{"qr_pairing":true}}""")
            enqueueJson("""{"items":[{"id":42,"path":"DCIM/Camera/IMG_042.jpg","kind":"photo","size":2048}],"limit":50,"offset":0,"total":1}""")
            enqueueJson("""{"items":[],"limit":50,"offset":0,"total":0}""")
            enqueueJson("""{"items":[{"id":42,"path":"DCIM/Camera/IMG_042.jpg","kind":"photo","size":2048}],"limit":50,"offset":0,"total":1}""")
            enqueueJson("""{"id":42,"path":"DCIM/Camera/IMG_042.jpg","kind":"photo","size":2048}""")
            enqueueJson("""{"folders":[{"path":"DCIM/Camera","name":"Camera","item_count":12}]}""")
            enqueueJson("""{"albums":[{"id":7,"name":"Trips","item_count":5}]}""")
            enqueueJson("""{"id":8,"name":"Family","item_count":0}""")
            enqueueJson("""{"status":"ok","album_id":8,"item_count":1}""")
            enqueueJson("""{"status":"ok","moved":1,"target_folder":"Pictures/Edited"}""")
            enqueueJson("""{"status":"ok","media_id":99,"path":"Pictures/Edited/IMG_042_edit.jpg","original_preserved":true}""")
            enqueueJson("""{"people":[{"id":10,"name":"Akhil","photo_count":40,"verified_count":5}]}""")
            enqueueJson("""{"groups":[{"id":1,"name":"Family","person_ids":[10],"sub_album_count":1}]}""")
            enqueueJson("""{"id":2,"name":"Friends","person_ids":[10],"sub_album_count":0}""")
            enqueueJson("""{"references":[{"reference_id":5,"person_id":10,"media_id":42,"face_idx":1,"verified":true}]}""")
            enqueueJson("""{"reference_id":6,"person_id":10,"media_id":43,"face_idx":2,"verified":true}""")
            enqueueJson("""{"person_id":10,"status":"ok","quarantined_count":1,"rebuilt_embeddings":4}""")
            enqueueJson("""{"subscriptions":[{"person_id":10,"person_name":"Akhil","auto_download":true,"wifi_only":true}]}""")
            enqueueJson("""{"person_id":10,"person_name":"Akhil","auto_download":false,"wifi_only":true}""")
            enqueueJson("""{"reviews":[{"review_id":77,"person_id":10,"person_name":"Akhil","media_id":42,"face_idx":0,"confidence":0.88}],"total":1}""")
            enqueueJson("""{"status":"ok","review_id":77,"decision":"confirm"}""")
            enqueueJson("""{"status":"ok","affected":2,"task_id":"tsk_bulk"}""")
            enqueueJson("""{"tasks":[{"task_id":"tsk_1","stage":"face_scan","state":"running","total_files":100,"processed_files":50}]}""")
            enqueueJson("""{"task_id":"tsk_2","stage":"face_scan","state":"queued","scan_scope":"unscanned","worker_id":"wrk_1"}""")
            enqueueJson("""{"task_id":"tsk_2","stage":"face_scan","state":"paused"}""")
            enqueueJson("""{"workers":[{"worker_id":"wrk_1","hostname":"ubuntu-ai","is_online":true,"cpu_percent":35.5,"ram_percent":48.0,"assigned_person":"Akhil","cooling_break":false}]}""")
            enqueueJson("""{"status":"sent","worker_id":"wrk_1"}""")
            enqueueJson("""{"upload_id":"up_1","deduplicated":false,"received_bytes":0,"chunk_size":524288}""")
            enqueueJson("""{"upload_id":"up_1","received_bytes":5,"complete":true}""")
            enqueueJson("""{"status":"ok","media_id":123,"path":"Mobile_Backups/IMG.jpg","sha256":"abc"}""")
            enqueueJson("""{"file_count":1,"total_bytes":2048,"items":[]}""")
            enqueueJson("""{"transfers":[{"transfer_id":"tr_1","direction":"upload","path":"IMG.jpg","status":"completed"}]}""")
            enqueueJson("""{"transfer_id":"tr_1","status":"cancelled"}""")
            enqueueJson("""{"cursor":15,"to_upload":["DCIM/NEW.jpg"],"to_download":[],"tombstones":[],"conflicts":[]}""")
            enqueueJson("""{"cursor":15,"next_cursor":16,"has_more":false,"changes":[{"seq":16,"action":"upsert","media_id":123}]}""")
            enqueueJson("""{"rules":[{"id":"r1","folder_path":"DCIM/Camera","direction":"upload_only","wifi_only":true,"enabled":true}]}""")
            enqueueJson("""{"id":"r2","folder_path":"Pictures/Screenshots","direction":"upload_only","wifi_only":true,"enabled":true}""")
            enqueueJson("""{"items":[{"relay_id":"rel_1","media_id":42,"path":"DCIM/Camera/IMG_042.jpg","status":"pending"}]}""")
            enqueueJson("""{"status":"staged","relay_id":"rel_2"}""")
            enqueueJson("""{"private_session":"psess_xyz","ttl_seconds":300}""")
            enqueueJson("""{"error":"Missing private headers"}""", code = 403)
            enqueueJson("""{"items":[{"id":900,"path":"Private/SECRET.jpg","kind":"photo","size":1024}],"limit":50,"offset":0,"total":1}""")
            enqueueJson("""{"controller_status":"healthy","schema_version":15,"watchdog_active":true,"active_workers":1}""")
            enqueueJson("""{"total_files":500,"healthy_files":499,"corrupt_files":1,"missing_thumbnails":0,"duplicate_groups":2}""")
            enqueueJson("""{"free_bytes":100000,"total_bytes":200000,"used_bytes":100000}""")
            enqueueJson("""{"items":[{"id":55,"path":"DCIM/TRASH.jpg","kind":"photo","size":100}]}""")
            enqueueJson("""{"status":"ok","affected":1}""")
            enqueueJson("""{"status":"ok","affected":1}""")
            enqueueJson("""{"generated_at":"2026-12-01","total_media":500,"total_people":10,"summary_text":"OK"}""")
            enqueueJson("""{"channel":"stable","latest":{"channel":"stable","version_name":"0.2.0","version_code":2,"sha256":"abc"}}""")
            enqueueJson("APKBYTES")
            enqueueJson("""{"channel":"internal"}""")
            enqueueJson("""{"auth_token":"tok_rotated","device_id":"mob_live01"}""")
            enqueueJson("""{"status":"revoked","revoked":true}""")

            val api = HttpDesktopApiClient(OkHttpClientFactory().createBaseClient())
            val baseUrl = server.url("/").toString().trimEnd('/')

            val paired = api.pair(
                baseUrl,
                PairRequest("MOB-999888", "Galaxy S23 FE", "SM-S711B", "Android 14", "inst_1", InstallationType.SECURE_FOLDER.wireValue, "0.1.0"),
            ).getOrThrow()
            server.takeRequest()
            val session = MobileAuthSession(baseUrl, paired.deviceId, paired.authToken, "f1f95a606e716720", InstallationType.SECURE_FOLDER)

            assertTrue(api.fetchOpenApiJson(baseUrl).getOrThrow().contains("3.0.3")); server.takeRequest()
            assertEquals("7.0.0", api.fetchCapabilities(session).getOrThrow().controllerVersion); server.takeRequest()
            assertEquals(1, api.fetchLibrary(session).getOrThrow().items.size); server.takeRequest()
            assertEquals(0, api.fetchFavourites(session).getOrThrow().items.size); server.takeRequest()
            assertEquals(1, api.searchLibrary(session, "IMG").getOrThrow().items.size); server.takeRequest()
            assertEquals(42L, api.fetchMediaDetail(session, 42L).getOrThrow().id); server.takeRequest()
            assertEquals("Camera", api.fetchFolders(session).getOrThrow().folders.single().name); server.takeRequest()
            assertEquals("Trips", api.fetchAlbums(session).getOrThrow().albums.single().name); server.takeRequest()
            assertEquals(8L, api.createOrRenameAlbum(session, CreateOrRenameAlbumRequest(name = "Family")).getOrThrow().id); server.takeRequest()
            assertEquals(1, api.mutateAlbumItems(session, AlbumItemsMutationRequest(8L, "add", listOf(42L))).getOrThrow().itemCount); server.takeRequest()
            assertEquals(1, api.moveRemoteMedia(session, MediaMoveRequest(listOf(42L), "Pictures/Edited")).getOrThrow().moved); server.takeRequest()
            assertTrue(api.uploadEditedCopy(session, 42L, "IMG_042_edit.jpg", "image/jpeg", byteArrayOf(1, 2, 3)).getOrThrow().originalPreserved); server.takeRequest()

            assertEquals("Akhil", api.fetchPeople(session).getOrThrow().people.single().name); server.takeRequest()
            assertEquals(1, api.fetchPersonGroups(session).getOrThrow().groups.size); server.takeRequest()
            assertEquals("Friends", api.mutatePersonGroup(session, PersonGroupMutationRequest("create", name = "Friends", personIds = listOf(10L))).getOrThrow().name); server.takeRequest()
            assertEquals(1, api.fetchPersonReferences(session, 10L).getOrThrow().references.single().faceIdx); server.takeRequest()
            assertEquals(2, api.mutatePersonReference(session, PersonReferenceMutationRequest(10L, "add", 43L, faceIdx = 2)).getOrThrow().faceIdx); server.takeRequest()
            assertEquals(1, api.verifyPersonProfile(session, PersonProfileVerifyRequest(10L)).getOrThrow().quarantinedCount); server.takeRequest()
            assertTrue(api.fetchPersonSubscriptions(session).getOrThrow().subscriptions.single().autoDownload); server.takeRequest()
            assertFalse(api.updatePersonSubscription(session, UpdatePersonSubscriptionRequest(10L, false)).getOrThrow().autoDownload); server.takeRequest()
            assertEquals(1, api.fetchPendingReviews(session).getOrThrow().total); server.takeRequest()
            assertEquals("confirm", api.decideReview(session, ReviewDecisionRequest(77L, "confirm")).getOrThrow().decision); server.takeRequest()
            assertEquals(2, api.bulkReviews(session, BulkReviewRequest("confirm", listOf(1L, 2L))).getOrThrow().affected); server.takeRequest()

            assertEquals("tsk_1", api.fetchTasks(session).getOrThrow().tasks.single().taskId); server.takeRequest()
            assertEquals("unscanned", api.createTask(session, CreateTaskRequest(scanScope = "unscanned", workerId = "wrk_1")).getOrThrow().scanScope); server.takeRequest()
            assertEquals("paused", api.performTaskAction(session, "tsk_2", TaskActionRequest("pause")).getOrThrow().state); server.takeRequest()
            assertEquals("Akhil", api.fetchWorkers(session).getOrThrow().workers.single().assignedPerson); server.takeRequest()
            assertEquals("sent", api.sendWorkerWol(session, WolRequest("wrk_1")).getOrThrow().status); server.takeRequest()

            assertEquals("up_1", api.initUpload(session, UploadInitRequest("IMG.jpg", "DCIM/IMG.jpg", 5L, "abc")).getOrThrow().uploadId); server.takeRequest()
            assertTrue(api.uploadChunk(session, "up_1", 0L, byteArrayOf(1, 2, 3, 4, 5)).getOrThrow().complete); server.takeRequest()
            assertEquals(123L, api.finalizeUpload(session, UploadFinalizeRequest("up_1", "abc")).getOrThrow().mediaId); server.takeRequest()
            assertEquals(1, api.previewTransfer(session, TransferPreviewRequest(listOf(42L))).getOrThrow().fileCount); server.takeRequest()
            assertEquals("tr_1", api.fetchTransferHistory(session).getOrThrow().transfers.single().transferId); server.takeRequest()
            assertEquals("cancelled", api.cancelTransfer(session, "tr_1").getOrThrow().status); server.takeRequest()
            assertEquals(listOf("DCIM/NEW.jpg"), api.computeSyncDiff(session, SyncDiffRequest(10L, listOf(LocalMediaFingerprint("a", "b", 1, 2)))).getOrThrow().toUpload); server.takeRequest()
            assertEquals(16L, api.fetchSyncChanges(session, 15L).getOrThrow().nextCursor); server.takeRequest()
            assertEquals(1, api.fetchSyncRules(session).getOrThrow().rules.size); server.takeRequest()
            assertEquals("r2", api.createSyncRule(session, CreateSyncRuleRequest("Pictures/Screenshots")).getOrThrow().id); server.takeRequest()
            assertEquals("rel_1", api.fetchPendingRelays(session).getOrThrow().items.single().relayId); server.takeRequest()
            assertEquals("rel_2", api.stageRelayItem(session, RelayStageRequest(42L)).getOrThrow().relayId); server.takeRequest()

            val unlock = api.unlockPrivateSession(session, PrivateUnlockRequest(pin = "1234"), privateAuthorizedHeader = true).getOrThrow()
            val unlockReq = server.takeRequest()
            assertEquals("1", unlockReq.headers[ContractVersion.HEADER_PRIVATE_AUTH])

            // Double-gate enforcement test: missing session token returns 403
            val blockedPriv = api.fetchPrivateLibrary(session, privateAuthorizedHeader = true, privateSessionToken = null)
            assertTrue(blockedPriv.isFailure)
            server.takeRequest()

            val allowedPriv = api.fetchPrivateLibrary(session, privateAuthorizedHeader = true, privateSessionToken = unlock.privateSession).getOrThrow()
            val privReq = server.takeRequest()
            assertEquals("1", privReq.headers[ContractVersion.HEADER_PRIVATE_AUTH])
            assertEquals(unlock.privateSession, privReq.headers[ContractVersion.HEADER_PRIVATE_SESSION])
            assertEquals(900L, allowedPriv.items.single().id)

            assertEquals(15, api.fetchDiagnostics(session).getOrThrow().schemaVersion); server.takeRequest()
            assertEquals(500, api.fetchMediaHealth(session).getOrThrow().totalFiles); server.takeRequest()
            assertEquals(100000L, api.fetchStorage(session).getOrThrow().freeBytes); server.takeRequest()
            assertEquals(55L, api.fetchRemoteTrash(session).getOrThrow().items.single().id); server.takeRequest()
            assertEquals(1, api.moveRemoteToTrash(session, TrashMutationRequest(listOf(42L))).getOrThrow().affected); server.takeRequest()
            assertEquals(1, api.restoreRemoteFromTrash(session, TrashMutationRequest(listOf(55L))).getOrThrow().affected); server.takeRequest()
            assertEquals(500, api.fetchReportSummary(session).getOrThrow().totalMedia); server.takeRequest()
            assertEquals("0.2.0", api.fetchApkManifest(session).getOrThrow().latest?.versionName); server.takeRequest()

            val apkOut = ByteArrayOutputStream()
            assertEquals(8L, api.downloadApkBinary(session, "stable", apkOut).getOrThrow())
            assertEquals("APKBYTES", apkOut.toString("UTF-8"))
            server.takeRequest()

            assertEquals("internal", api.registerApkRelease(session, ApkUploadRequest("internal", "0.2.0", 2L, "abc")).getOrThrow().channel); server.takeRequest()
            assertEquals("tok_rotated", api.renewToken(session).getOrThrow().authToken); server.takeRequest()
            assertTrue(api.revokeSession(session).getOrThrow().revoked); server.takeRequest()

            server.enqueue(MockResponse.Builder().code(200).body("""{"video_rel_path":"vid.mp4","duration_sec":10.0,"width":1920,"height":1080,"fps":30.0,"codec_name":"h264","supported_modes":["time_interval"]}""").build())
            server.enqueue(MockResponse.Builder().code(200).body("""{"video_rel_path":"vid.mp4","timestamp_sec":1.5,"frame_number":45,"output_format":"jpg","output_size_bytes":123,"preview_b64":"AAAA","preview_data_url":"data:image/jpeg;base64,AAAA"}""").build())
            server.enqueue(MockResponse.Builder().code(200).body("""{"task_id":"v2p_1","video_path":"vid.mp4","mode":"time_interval","status":"Queued"}""").build())
            server.enqueue(MockResponse.Builder().code(200).body("""{"tasks":[{"task_id":"v2p_1","video_path":"vid.mp4","mode":"time_interval","status":"Completed"}]}""").build())
            server.enqueue(MockResponse.Builder().code(200).body("""{"ok":true,"task_id":"v2p_1","status":"Cancelled"}""").build())
            server.enqueue(MockResponse.Builder().code(200).body("FRAMEBYTES").build())

            assertEquals("vid.mp4", api.inspectVideoForV2p(session, V2pInspectRequest(mediaId = 1L)).getOrThrow().videoRelPath); server.takeRequest()
            assertEquals(45, api.previewVideoFrameForV2p(session, V2pFramePreviewRequest(mediaId = 1L, timestampSec = 1.5)).getOrThrow().frameNumber); server.takeRequest()
            assertEquals("v2p_1", api.extractVideoFramesV2p(session, V2pExtractRequest(mediaId = 1L, mode = "time_interval", intervalSec = 2.0)).getOrThrow().taskId); server.takeRequest()
            assertEquals(1, api.fetchV2pTasks(session).getOrThrow().tasks.size); server.takeRequest()
            assertEquals("Cancelled", api.cancelV2pTask(session, "v2p_1").getOrThrow().status); server.takeRequest()
            val frameOut = ByteArrayOutputStream()
            assertEquals(10L, api.downloadV2pFrame(session, "v2p_1", "frame_001.jpg", frameOut).getOrThrow())
            assertEquals("FRAMEBYTES", frameOut.toString("UTF-8"))
            server.takeRequest()
        } finally {
            server.close()
        }
    }

    @Test
    fun `live events client parses SSE stream, reconnects with Last-Event-ID, and falls back to poll`() = runTest {
        val server = MockWebServer()
        server.start()
        try {
            // Stream 1 drops after 1 event
            server.enqueue(
                MockResponse.Builder()
                    .code(200)
                    .setHeader("Content-Type", "text/event-stream")
                    .body("id: 10\nevent: sync_change\ndata: {\"id\":10,\"event_type\":\"sync_change\",\"payload\":{\"media_id\":\"42\"}}\n\n")
                    .build(),
            )
            // Stream 2 fails 503 twice to trigger /events/poll fallback
            server.enqueue(MockResponse.Builder().code(503).body("unavailable").build())
            server.enqueue(MockResponse.Builder().code(503).body("unavailable").build())
            // Poll fallback response
            server.enqueue(
                MockResponse.Builder()
                    .code(200)
                    .body("""{"last_event_id":11,"has_more":false,"events":[{"id":11,"event_type":"task_update","payload":{"task_id":"t1"}}]}""")
                    .build(),
            )

            val okHttp = OkHttpClientFactory().createBaseClient()
            val api = HttpDesktopApiClient(okHttp)
            val sseClient = LiveEventsClient(okHttp, api)
            val session = MobileAuthSession(
                baseUrl = server.url("/").toString().trimEnd('/'),
                deviceId = "mob_1",
                authToken = "tok_1",
                certSha256Prefix = "0123456789abcdef",
                installationType = InstallationType.NORMAL,
            )

            val received = sseClient.observeEvents(
                session = session,
                initialLastEventId = 5L,
                initialBackoffMs = 20L,
                pollFallbackIntervalMs = 20L,
            )
                .take(2)
                .toList()

            assertEquals(2, received.size)
            assertEquals(10L, received[0].id)
            assertEquals("sync_change", received[0].eventType)
            assertEquals(11L, received[1].id)
            assertEquals("task_update", received[1].eventType)

            val firstReq = server.takeRequest()
            assertEquals("5", firstReq.headers[ContractVersion.HEADER_LAST_EVENT_ID])
            val secondReq = server.takeRequest()
            assertEquals("10", secondReq.headers[ContractVersion.HEADER_LAST_EVENT_ID])
            val thirdReq = server.takeRequest()
            assertEquals("10", thirdReq.headers[ContractVersion.HEADER_LAST_EVENT_ID])
            val pollReq = server.takeRequest()
            assertEquals("/api/mobile/v1/events/poll?cursor=10&limit=100", pollReq.target)
        } finally {
            server.close()
        }
    }

    @Test
    fun `pinned tls registry enforces 64-char sha256 and never downgrades or leaks headers on invalid pin`() {
        val registry = PinnedOkHttpRegistry(OkHttpClientFactory())

        // Rejects non-loopback HTTP
        var rejectedHttp = false
        try {
            registry.clientFor("http://192.168.1.50:8765", "a".repeat(64))
        } catch (_: IllegalArgumentException) {
            rejectedHttp = true
        }
        assertTrue(rejectedHttp)

        // Rejects legacy 16-char prefix for HTTPS runtime calls (must be full 64-char SHA-256)
        var rejectedPrefix = false
        try {
            registry.clientFor("https://192.168.1.50:8765", "0123456789abcdef")
        } catch (_: IllegalArgumentException) {
            rejectedPrefix = true
        }
        assertTrue(rejectedPrefix)

        // Accepts full 64-char SHA-256 (even with colons/uppercase)
        registry.clientFor(
            "https://192.168.1.50:8765",
            "337C:6018:DD95:155B:973B:2588:0B5F:52F5:9F00:026E:047B:8963:EB61:6837:6FDA:D9BD",
        )

        // If activeSession has legacy 16-char pin for HTTPS, newCall() MUST NOT fall back to baseClient or attach auth headers
        registry.activeSession = MobileAuthSession(
            baseUrl = "https://192.168.1.50:8765",
            deviceId = "mob_legacy",
            authToken = "tok_secret_should_not_leak",
            certSha256Prefix = "0123456789abcdef",
            installationType = InstallationType.NORMAL,
        )
        val blockedCall = registry.newCall(
            Request.Builder().url("https://192.168.1.50:8765/api/mobile/v1/thumbnails/1").build(),
        )
        assertNull(blockedCall.request().header(ContractVersion.HEADER_DEVICE_ID))
        assertNull(blockedCall.request().header(ContractVersion.HEADER_AUTH_TOKEN))
        var threwIo = false
        try {
            blockedCall.execute()
        } catch (_: java.io.IOException) {
            threwIo = true
        }
        assertTrue(threwIo)

        // Loopback HTTP still works for local mock test server
        registry.activeSession = MobileAuthSession(
            baseUrl = "http://127.0.0.1:18765",
            deviceId = "mob_local",
            authToken = "tok_local",
            certSha256Prefix = "a".repeat(64),
            installationType = InstallationType.NORMAL,
        )

        val matchingCall = registry.newCall(
            Request.Builder().url("http://127.0.0.1:18765/api/mobile/v1/thumbnails/1").build(),
        )
        assertEquals("mob_local", matchingCall.request().header(ContractVersion.HEADER_DEVICE_ID))
        assertEquals("tok_local", matchingCall.request().header(ContractVersion.HEADER_AUTH_TOKEN))

        val foreignCall = registry.newCall(
            Request.Builder().url("https://example.com/image.jpg").build(),
        )
        assertNull(foreignCall.request().header(ContractVersion.HEADER_DEVICE_ID))
        assertNull(foreignCall.request().header(ContractVersion.HEADER_AUTH_TOKEN))
    }

    @Test
    fun `qr payload parser validates full cert_sha256 and legacy cert_sha256_prefix`() {
        val registry = PinnedOkHttpRegistry(OkHttpClientFactory())
        val fullPin = "337c6018dd95155b973b25880b5f52f59f00026e047b8963eb6168376fdad9bd"
        val fullQrJson = """{"service":"photostudio","api_version":"v1","host":"192.168.1.5","port":8765,"code":"MOB-A1B2C3","cert_sha256":"$fullPin","cert_sha256_prefix":"337c6018dd95155b"}"""
        val fullParsed = registry.parseQrPairingPayload(fullQrJson).getOrThrow()
        assertEquals(fullPin, fullParsed.effectiveCertPin())

        val validLegacyJson = """{"service":"photostudio","api_version":"v1","host":"192.168.1.22","port":8765,"code":"MOB-A1B2C3","cert_sha256_prefix":"0123456789abcdef"}"""
        val parsed = registry.parseQrPairingPayload(validLegacyJson).getOrThrow()
        assertEquals("192.168.1.22", parsed.host)
        assertEquals(8765, parsed.port)
        assertEquals("MOB-A1B2C3", parsed.code)
        assertEquals("0123456789abcdef", parsed.effectiveCertPin())

        val shortPinJson = """{"service":"photostudio","host":"192.168.1.22","port":8765,"code":"MOB-A1B2C3","cert_sha256_prefix":"abcd"}"""
        assertTrue(registry.parseQrPairingPayload(shortPinJson).isFailure)
    }

    @Test
    fun `pinned tls client rejects non-64-char cert sha256 pin`() {
        val factory = OkHttpClientFactory()
        for (badPin in listOf("abcd", "0123456789abcdef", "z".repeat(64))) {
            var threw = false
            try {
                factory.createPinnedTlsClient("192.168.1.50", badPin)
            } catch (_: IllegalArgumentException) {
                threw = true
            }
            assertTrue("Expected rejection for pin '$badPin'", threw)
        }
    }

    @Test
    fun `v1_1_1 negative upload offset rejection and 429 rate limit semantics match contract`() = runTest {
        val server = MockWebServer()
        server.start()
        try {
            server.enqueue(MockResponse.Builder().code(429).body("""{"error":"Rate limit exceeded"}""").build())
            val api = HttpDesktopApiClient(OkHttpClientFactory().createBaseClient())
            val session = MobileAuthSession(
                baseUrl = server.url("/").toString().trimEnd('/'),
                deviceId = "mob_1",
                authToken = "tok_1",
                certSha256Prefix = "337c6018dd95155b",
                installationType = InstallationType.NORMAL,
            )

            // Client validates negative offset cleanly before network dispatch
            val negResult = api.uploadChunk(session, "up_1", -1L, byteArrayOf(1, 2))
            assertTrue(negResult.isFailure)
            assertEquals(400, (negResult.exceptionOrNull() as DesktopApiException).statusCode)

            // 429 rate limit response exposes isRateLimited = true
            val rateLimited = api.fetchLibrary(session)
            assertTrue(rateLimited.isFailure)
            val err = rateLimited.exceptionOrNull() as DesktopApiException
            assertTrue(err.isRateLimited)
            server.takeRequest()
        } finally {
            server.close()
        }
    }
}
