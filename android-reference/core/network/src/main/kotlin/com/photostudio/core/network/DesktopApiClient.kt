package com.photostudio.core.network

import com.photostudio.core.model.AlbumItemsMutationRequest
import com.photostudio.core.model.AlbumItemsMutationResponse
import com.photostudio.core.model.ApkManifestResponse
import com.photostudio.core.model.ApkUploadRequest
import com.photostudio.core.model.AuthRevokeResponse
import com.photostudio.core.model.BulkReviewRequest
import com.photostudio.core.model.BulkReviewResponse
import com.photostudio.core.model.CapabilitiesResponse
import com.photostudio.core.model.ContractVersion
import com.photostudio.core.model.ControllerInfoResponse
import com.photostudio.core.model.CreateOrRenameAlbumRequest
import com.photostudio.core.model.CreateSyncRuleRequest
import com.photostudio.core.model.CreateTaskRequest
import com.photostudio.core.model.DiagnosticsResponse
import com.photostudio.core.model.EditedMediaUploadResponse
import com.photostudio.core.model.EventsPollResponse
import com.photostudio.core.model.HealthResponse
import com.photostudio.core.model.InstallationType
import com.photostudio.core.model.MediaHealthResponse
import com.photostudio.core.model.MediaMoveRequest
import com.photostudio.core.model.MediaMoveResponse
import com.photostudio.core.model.PairRequest
import com.photostudio.core.model.PairResponse
import com.photostudio.core.model.PendingReviewsResponse
import com.photostudio.core.model.PersonGroupDto
import com.photostudio.core.model.PersonGroupMutationRequest
import com.photostudio.core.model.PersonGroupsResponse
import com.photostudio.core.model.PersonProfileDto
import com.photostudio.core.model.PersonProfileVerifyRequest
import com.photostudio.core.model.PersonProfileVerifyResponse
import com.photostudio.core.model.PersonReferenceDto
import com.photostudio.core.model.PersonReferenceMutationRequest
import com.photostudio.core.model.PersonReferencesResponse
import com.photostudio.core.model.PersonSubscriptionDto
import com.photostudio.core.model.PersonSubscriptionsResponse
import com.photostudio.core.model.PeopleListResponse
import com.photostudio.core.model.PrivateUnlockRequest
import com.photostudio.core.model.PrivateUnlockResponse
import com.photostudio.core.model.RelayPendingResponse
import com.photostudio.core.model.RelayStageRequest
import com.photostudio.core.model.RelayStageResponse
import com.photostudio.core.model.RemoteAlbumDto
import com.photostudio.core.model.RemoteAlbumsResponse
import com.photostudio.core.model.RemoteFoldersResponse
import com.photostudio.core.model.RemoteLibraryPage
import com.photostudio.core.model.RemoteMediaDetailResponse
import com.photostudio.core.model.RemoteMediaItem
import com.photostudio.core.model.RemoteTaskDto
import com.photostudio.core.model.ReportSummaryResponse
import com.photostudio.core.model.ReviewDecisionRequest
import com.photostudio.core.model.ReviewDecisionResponse
import com.photostudio.core.model.StorageSummaryResponse
import com.photostudio.core.model.SyncChangesResponse
import com.photostudio.core.model.SyncDiffRequest
import com.photostudio.core.model.SyncDiffResponse
import com.photostudio.core.model.SyncRuleDto
import com.photostudio.core.model.SyncRulesResponse
import com.photostudio.core.model.TaskActionRequest
import com.photostudio.core.model.TasksListResponse
import com.photostudio.core.model.TokenRenewResponse
import com.photostudio.core.model.TransferCancelResponse
import com.photostudio.core.model.TransferHistoryResponse
import com.photostudio.core.model.TransferPreviewRequest
import com.photostudio.core.model.V2pCancelResponse
import com.photostudio.core.model.V2pExtractRequest
import com.photostudio.core.model.V2pFramePreviewRequest
import com.photostudio.core.model.V2pFramePreviewResponse
import com.photostudio.core.model.V2pInspectRequest
import com.photostudio.core.model.V2pInspectResponse
import com.photostudio.core.model.V2pTaskDto
import com.photostudio.core.model.V2pTaskListResponse
import com.photostudio.core.model.TransferPreviewResponse
import com.photostudio.core.model.TrashListResponse
import com.photostudio.core.model.TrashMutationRequest
import com.photostudio.core.model.TrashMutationResponse
import com.photostudio.core.model.UpdatePersonSubscriptionRequest
import com.photostudio.core.model.UploadChunkResponse
import com.photostudio.core.model.UploadFinalizeRequest
import com.photostudio.core.model.UploadFinalizeResponse
import com.photostudio.core.model.UploadInitRequest
import com.photostudio.core.model.UploadInitResponse
import com.photostudio.core.model.WolRequest
import com.photostudio.core.model.WolResponse
import com.photostudio.core.model.WorkerStatusDto
import com.photostudio.core.model.WorkersListResponse
import java.io.IOException
import java.io.OutputStream
import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.Json
import okhttp3.HttpUrl.Companion.toHttpUrl
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.MultipartBody
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody

data class MobileAuthSession(
    val baseUrl: String,
    val deviceId: String,
    val authToken: String,
    val certSha256Prefix: String,
    val installationType: InstallationType,
)

class DesktopApiException(
    val statusCode: Int,
    override val message: String,
) : IOException(message) {
    val isRateLimited: Boolean get() = statusCode == 429
    val isUnauthorizedOrRevoked: Boolean get() = statusCode == 401
    val isForbidden: Boolean get() = statusCode == 403
}

object ContractUrls {
    fun thumbnailUrl(baseUrl: String, mediaId: Long): String {
        return "${baseUrl.trimEnd('/')}${ContractVersion.API_BASE_PATH}/thumbnails/$mediaId"
    }

    fun streamUrl(baseUrl: String, mediaId: Long): String {
        return "${baseUrl.trimEnd('/')}${ContractVersion.API_BASE_PATH}/media/stream/$mediaId"
    }

    fun downloadUrl(baseUrl: String, mediaId: Long): String {
        return "${baseUrl.trimEnd('/')}${ContractVersion.API_BASE_PATH}/media/download?id=$mediaId"
    }

    fun eventsStreamUrl(baseUrl: String): String {
        return "${baseUrl.trimEnd('/')}${ContractVersion.API_BASE_PATH}/events/stream"
    }

    fun apkDownloadUrl(baseUrl: String, channel: String): String {
        return "${baseUrl.trimEnd('/')}${ContractVersion.API_BASE_PATH}/apk/download/$channel"
    }
}

/**
 * Authoritative V7.0.0 Mobile API client boundary covering all 56 OpenAPI paths under `/api/mobile/v1/`.
 */
interface DesktopApiClient {
    val contractVersion: String
    val apiVersion: String
    val isMockClient: Boolean

    // Discovery, Health, Spec, Pairing & Auth
    suspend fun checkHealth(baseUrl: String, certSha256Prefix: String? = null): Result<HealthResponse>
    suspend fun fetchOpenApiJson(baseUrl: String, certSha256Prefix: String? = null): Result<String>
    suspend fun pair(
        baseUrl: String,
        request: PairRequest,
        certSha256Prefix: String? = null,
    ): Result<PairResponse>

    suspend fun fetchCapabilities(session: MobileAuthSession): Result<CapabilitiesResponse>
    suspend fun renewToken(session: MobileAuthSession): Result<TokenRenewResponse>
    suspend fun revokeSession(session: MobileAuthSession): Result<AuthRevokeResponse>
    suspend fun fetchControllerInfo(session: MobileAuthSession): Result<ControllerInfoResponse>
    suspend fun fetchStorage(session: MobileAuthSession): Result<StorageSummaryResponse>

    // Library, Folders, Albums, Move & Edited Uploads
    suspend fun fetchLibrary(
        session: MobileAuthSession,
        limit: Int = 50,
        offset: Int = 0,
        albumId: Long? = null,
        folder: String? = null,
    ): Result<RemoteLibraryPage>
    suspend fun fetchFavourites(session: MobileAuthSession, limit: Int = 50, offset: Int = 0): Result<RemoteLibraryPage>
    suspend fun searchLibrary(
        session: MobileAuthSession,
        query: String,
        limit: Int = 50,
        offset: Int = 0,
    ): Result<RemoteLibraryPage>

    suspend fun fetchMediaDetail(session: MobileAuthSession, mediaId: Long): Result<RemoteMediaDetailResponse>
    suspend fun fetchThumbnailBytes(session: MobileAuthSession, mediaId: Long): Result<ByteArray>
    suspend fun downloadOriginal(
        session: MobileAuthSession,
        mediaId: Long,
        outputStream: OutputStream,
        resumeOffsetBytes: Long = 0L,
        onProgress: (bytesDownloaded: Long, totalBytes: Long) -> Unit = { _, _ -> },
    ): Result<Long>

    suspend fun uploadEditedCopy(
        session: MobileAuthSession,
        originalMediaId: Long?,
        filename: String,
        mimeType: String,
        bytes: ByteArray,
    ): Result<EditedMediaUploadResponse>

    suspend fun fetchFolders(session: MobileAuthSession): Result<RemoteFoldersResponse>
    suspend fun fetchAlbums(session: MobileAuthSession): Result<RemoteAlbumsResponse>
    suspend fun createOrRenameAlbum(
        session: MobileAuthSession,
        request: CreateOrRenameAlbumRequest,
    ): Result<RemoteAlbumDto>

    suspend fun mutateAlbumItems(
        session: MobileAuthSession,
        request: AlbumItemsMutationRequest,
    ): Result<AlbumItemsMutationResponse>

    suspend fun moveRemoteMedia(
        session: MobileAuthSession,
        request: MediaMoveRequest,
    ): Result<MediaMoveResponse>

    // People, Groups, References, Verify, Subscriptions & Reviews
    suspend fun fetchPeople(session: MobileAuthSession): Result<PeopleListResponse>
    suspend fun fetchPersonGroups(session: MobileAuthSession): Result<PersonGroupsResponse>
    suspend fun mutatePersonGroup(
        session: MobileAuthSession,
        request: PersonGroupMutationRequest,
    ): Result<PersonGroupDto>

    suspend fun fetchPersonReferences(session: MobileAuthSession, personId: Long): Result<PersonReferencesResponse>
    suspend fun mutatePersonReference(
        session: MobileAuthSession,
        request: PersonReferenceMutationRequest,
    ): Result<PersonReferenceDto>

    suspend fun verifyPersonProfile(
        session: MobileAuthSession,
        request: PersonProfileVerifyRequest,
    ): Result<PersonProfileVerifyResponse>

    suspend fun fetchPersonSubscriptions(session: MobileAuthSession): Result<PersonSubscriptionsResponse>
    suspend fun updatePersonSubscription(
        session: MobileAuthSession,
        request: UpdatePersonSubscriptionRequest,
    ): Result<PersonSubscriptionDto>

    suspend fun fetchPendingReviews(
        session: MobileAuthSession,
        personId: Long? = null,
    ): Result<PendingReviewsResponse>

    suspend fun decideReview(
        session: MobileAuthSession,
        request: ReviewDecisionRequest,
    ): Result<ReviewDecisionResponse>

    suspend fun bulkReviews(
        session: MobileAuthSession,
        request: BulkReviewRequest,
    ): Result<BulkReviewResponse>

    // Tasks & Workers
    suspend fun fetchTasks(session: MobileAuthSession): Result<TasksListResponse>
    suspend fun createTask(session: MobileAuthSession, request: CreateTaskRequest): Result<RemoteTaskDto>
    suspend fun performTaskAction(
        session: MobileAuthSession,
        taskId: String,
        request: TaskActionRequest,
    ): Result<RemoteTaskDto>

    suspend fun fetchWorkers(session: MobileAuthSession): Result<WorkersListResponse>
    suspend fun sendWorkerWol(session: MobileAuthSession, request: WolRequest): Result<WolResponse>

    // Resumable Uploads, Transfers, Sync & Relay
    suspend fun initUpload(session: MobileAuthSession, request: UploadInitRequest): Result<UploadInitResponse>
    suspend fun uploadChunk(
        session: MobileAuthSession,
        uploadId: String,
        offset: Long,
        chunkBytes: ByteArray,
    ): Result<UploadChunkResponse>

    suspend fun finalizeUpload(
        session: MobileAuthSession,
        request: UploadFinalizeRequest,
    ): Result<UploadFinalizeResponse>

    suspend fun previewTransfer(
        session: MobileAuthSession,
        request: TransferPreviewRequest,
    ): Result<TransferPreviewResponse>

    suspend fun fetchTransferHistory(session: MobileAuthSession): Result<TransferHistoryResponse>
    suspend fun cancelTransfer(session: MobileAuthSession, transferId: String): Result<TransferCancelResponse>

    suspend fun computeSyncDiff(session: MobileAuthSession, request: SyncDiffRequest): Result<SyncDiffResponse>
    suspend fun fetchSyncChanges(session: MobileAuthSession, cursor: Long): Result<SyncChangesResponse>
    suspend fun fetchSyncRules(session: MobileAuthSession): Result<SyncRulesResponse>
    suspend fun createSyncRule(session: MobileAuthSession, request: CreateSyncRuleRequest): Result<SyncRuleDto>

    suspend fun fetchPendingRelays(session: MobileAuthSession): Result<RelayPendingResponse>
    suspend fun stageRelayItem(session: MobileAuthSession, request: RelayStageRequest): Result<RelayStageResponse>

    // Live Event Polling (fallback for SSE /events/stream)
    suspend fun pollEvents(
        session: MobileAuthSession,
        cursor: Long,
        limit: Int = 100,
    ): Result<EventsPollResponse>

    // Private Library Double-Gate
    suspend fun unlockPrivateSession(
        session: MobileAuthSession,
        request: PrivateUnlockRequest,
        privateAuthorizedHeader: Boolean,
    ): Result<PrivateUnlockResponse>

    suspend fun fetchPrivateLibrary(
        session: MobileAuthSession,
        privateAuthorizedHeader: Boolean,
        privateSessionToken: String?,
        limit: Int = 50,
        offset: Int = 0,
    ): Result<RemoteLibraryPage>

    // Diagnostics, Media Health, Trash, Reports & APK Updater
    suspend fun fetchDiagnostics(session: MobileAuthSession): Result<DiagnosticsResponse>
    suspend fun fetchMediaHealth(session: MobileAuthSession): Result<MediaHealthResponse>
    suspend fun fetchRemoteTrash(session: MobileAuthSession): Result<TrashListResponse>
    suspend fun moveRemoteToTrash(
        session: MobileAuthSession,
        request: TrashMutationRequest,
    ): Result<TrashMutationResponse>

    suspend fun restoreRemoteFromTrash(
        session: MobileAuthSession,
        request: TrashMutationRequest,
    ): Result<TrashMutationResponse>

    suspend fun fetchReportSummary(session: MobileAuthSession): Result<ReportSummaryResponse>
    suspend fun fetchApkManifest(session: MobileAuthSession): Result<ApkManifestResponse>
    suspend fun downloadApkBinary(
        session: MobileAuthSession,
        channel: String,
        outputStream: OutputStream,
        resumeOffsetBytes: Long = 0L,
        onProgress: (bytesDownloaded: Long, totalBytes: Long) -> Unit = { _, _ -> },
    ): Result<Long>

    suspend fun registerApkRelease(
        session: MobileAuthSession,
        request: ApkUploadRequest,
    ): Result<ApkManifestResponse>

    // Video to Picture (1.2.0-ps7.0.0)
    suspend fun inspectVideoForV2p(
        session: MobileAuthSession,
        request: V2pInspectRequest,
    ): Result<V2pInspectResponse>

    suspend fun previewVideoFrameForV2p(
        session: MobileAuthSession,
        request: V2pFramePreviewRequest,
    ): Result<V2pFramePreviewResponse>

    suspend fun extractVideoFramesV2p(
        session: MobileAuthSession,
        request: V2pExtractRequest,
    ): Result<V2pTaskDto>

    suspend fun fetchV2pTasks(session: MobileAuthSession): Result<V2pTaskListResponse>

    suspend fun cancelV2pTask(
        session: MobileAuthSession,
        taskId: String,
    ): Result<V2pCancelResponse>

    suspend fun downloadV2pFrame(
        session: MobileAuthSession,
        taskId: String,
        filename: String,
        outputStream: OutputStream,
        onProgress: (bytesDownloaded: Long, totalBytes: Long) -> Unit = { _, _ -> },
    ): Result<Long>
}

@Singleton
class HttpDesktopApiClient private constructor(
    private val directClient: OkHttpClient?,
    private val registry: PinnedOkHttpRegistry?,
    private val json: Json,
) : DesktopApiClient {

    @Inject
    constructor(registry: PinnedOkHttpRegistry) : this(
        directClient = null,
        registry = registry,
        json = Json {
            ignoreUnknownKeys = true
            encodeDefaults = true
        },
    )

    constructor(
        httpClient: OkHttpClient,
        json: Json = Json {
            ignoreUnknownKeys = true
            encodeDefaults = true
        },
    ) : this(
        directClient = httpClient,
        registry = null,
        json = json,
    )

    override val contractVersion: String = ContractVersion.CONTRACT_VERSION
    override val apiVersion: String = ContractVersion.API_VERSION
    override val isMockClient: Boolean = false

    override suspend fun checkHealth(baseUrl: String, certSha256Prefix: String?): Result<HealthResponse> =
        withContext(Dispatchers.IO) {
            runCatching {
                val req = Request.Builder().url(apiUrl(baseUrl, "/health")).get().build()
                executeJson(resolveClient(baseUrl, certSha256Prefix), req)
            }
        }

    /**
     * Used exclusively during initial QR pairing to verify a QR prefix/pin against `/health`
     * and return the verified full 64-character SHA-256 certificate fingerprint.
     */
    suspend fun verifyQrAndCaptureFingerprint(
        baseUrl: String,
        qrPinOrPrefix: String?,
    ): Result<String> = withContext(Dispatchers.IO) {
        runCatching {
            val trimmedBase = baseUrl.trimEnd('/')
            val parsed = trimmedBase.toHttpUrl()
            if (PinnedOkHttpRegistry.isLoopbackHost(parsed.host) && parsed.scheme.equals("http", ignoreCase = true)) {
                checkHealth(trimmedBase, null).getOrThrow()
                return@runCatching ""
            }
            val direct = directClient
            if (direct != null) {
                val req = Request.Builder().url(apiUrl(trimmedBase, "/health")).get().build()
                executeJson<HealthResponse>(direct, req)
                return@runCatching OkHttpClientFactory.normalizeFingerprint(qrPinOrPrefix.orEmpty())
            }
            var capturedSha256: String? = null
            val client = registry!!.bootstrapPairClient(trimmedBase, qrPinOrPrefix) { fullHex ->
                capturedSha256 = fullHex
            }
            val req = Request.Builder().url(apiUrl(trimmedBase, "/health")).get().build()
            executeJson<HealthResponse>(client, req)
            val verified = capturedSha256
                ?: OkHttpClientFactory.normalizeFingerprint(qrPinOrPrefix.orEmpty())
            require(OkHttpClientFactory.isValidFullSha256(verified)) {
                "Failed to establish verified 64-character SHA-256 certificate fingerprint"
            }
            verified
        }
    }

    override suspend fun fetchOpenApiJson(baseUrl: String, certSha256Prefix: String?): Result<String> =
        withContext(Dispatchers.IO) {
            runCatching {
                val req = Request.Builder().url(apiUrl(baseUrl, "/openapi.json")).get().build()
                resolveClient(baseUrl, certSha256Prefix).newCall(req).execute().use { resp ->
                    val body = resp.body.string()
                    if (!resp.isSuccessful) throw DesktopApiException(resp.code, "HTTP ${resp.code}: $body")
                    body
                }
            }
        }

    override suspend fun pair(
        baseUrl: String,
        request: PairRequest,
        certSha256Prefix: String?,
    ): Result<PairResponse> = withContext(Dispatchers.IO) {
        runCatching {
            val body = json.encodeToString(request).toRequestBody(JSON_MEDIA_TYPE)
            val req = Request.Builder().url(apiUrl(baseUrl, "/pair")).post(body).build()
            executeJson(resolveClient(baseUrl, certSha256Prefix), req)
        }
    }

    override suspend fun fetchCapabilities(session: MobileAuthSession): Result<CapabilitiesResponse> =
        getAuthed(session, "/capabilities")

    override suspend fun renewToken(session: MobileAuthSession): Result<TokenRenewResponse> =
        postEmptyAuthed(session, "/auth/renew")

    override suspend fun revokeSession(session: MobileAuthSession): Result<AuthRevokeResponse> =
        postEmptyAuthed(session, "/auth/revoke")

    override suspend fun fetchControllerInfo(session: MobileAuthSession): Result<ControllerInfoResponse> =
        getAuthed(session, "/info")

    override suspend fun fetchStorage(session: MobileAuthSession): Result<StorageSummaryResponse> =
        getAuthed(session, "/storage")

    override suspend fun fetchLibrary(
        session: MobileAuthSession,
        limit: Int,
        offset: Int,
        albumId: Long?,
        folder: String?,
    ): Result<RemoteLibraryPage> = withContext(Dispatchers.IO) {
        runCatching {
            val builder = apiUrl(session.baseUrl, "/library").toHttpUrl().newBuilder()
                .addQueryParameter("limit", limit.toString())
                .addQueryParameter("offset", offset.toString())
            if (albumId != null) {
                builder.addQueryParameter("album_id", albumId.toString())
            }
            if (!folder.isNullOrBlank()) {
                builder.addQueryParameter("folder", folder)
            }
            executeJson(resolveClient(session), authenticatedBuilder(builder.build().toString(), session).get().build())
        }
    }

    override suspend fun fetchFavourites(
        session: MobileAuthSession,
        limit: Int,
        offset: Int,
    ): Result<RemoteLibraryPage> = withContext(Dispatchers.IO) {
        runCatching {
            val url = apiUrl(session.baseUrl, "/favourites").toHttpUrl().newBuilder()
                .addQueryParameter("limit", limit.toString())
                .addQueryParameter("offset", offset.toString())
                .build()
            executeJson(resolveClient(session), authenticatedBuilder(url.toString(), session).get().build())
        }
    }

    override suspend fun searchLibrary(
        session: MobileAuthSession,
        query: String,
        limit: Int,
        offset: Int,
    ): Result<RemoteLibraryPage> = withContext(Dispatchers.IO) {
        runCatching {
            val url = apiUrl(session.baseUrl, "/search").toHttpUrl().newBuilder()
                .addQueryParameter("q", query)
                .addQueryParameter("limit", limit.toString())
                .addQueryParameter("offset", offset.toString())
                .build()
            executeJson(resolveClient(session), authenticatedBuilder(url.toString(), session).get().build())
        }
    }

    override suspend fun fetchMediaDetail(
        session: MobileAuthSession,
        mediaId: Long,
    ): Result<RemoteMediaDetailResponse> = getAuthed(session, "/media/$mediaId")

    override suspend fun fetchThumbnailBytes(session: MobileAuthSession, mediaId: Long): Result<ByteArray> =
        withContext(Dispatchers.IO) {
            runCatching {
                val req = authenticatedBuilder(ContractUrls.thumbnailUrl(session.baseUrl, mediaId), session).get().build()
                resolveClient(session).newCall(req).execute().use { resp ->
                    if (!resp.isSuccessful) throw DesktopApiException(resp.code, "HTTP ${resp.code}")
                    resp.body.bytes()
                }
            }
        }

    override suspend fun downloadOriginal(
        session: MobileAuthSession,
        mediaId: Long,
        outputStream: OutputStream,
        resumeOffsetBytes: Long,
        onProgress: (bytesDownloaded: Long, totalBytes: Long) -> Unit,
    ): Result<Long> = streamDownload(
        session = session,
        url = ContractUrls.downloadUrl(session.baseUrl, mediaId),
        outputStream = outputStream,
        resumeOffsetBytes = resumeOffsetBytes,
        onProgress = onProgress,
    )

    override suspend fun uploadEditedCopy(
        session: MobileAuthSession,
        originalMediaId: Long?,
        filename: String,
        mimeType: String,
        bytes: ByteArray,
    ): Result<EditedMediaUploadResponse> = withContext(Dispatchers.IO) {
        runCatching {
            val multipart = MultipartBody.Builder()
                .setType(MultipartBody.FORM)
                .apply {
                    if (originalMediaId != null) {
                        addFormDataPart("original_media_id", originalMediaId.toString())
                    }
                    addFormDataPart("filename", filename)
                    addFormDataPart(
                        "file",
                        filename,
                        bytes.toRequestBody(mimeType.toMediaType()),
                    )
                }
                .build()
            val req = authenticatedBuilder(apiUrl(session.baseUrl, "/media/edited"), session)
                .post(multipart)
                .build()
            executeJson(resolveClient(session), req)
        }
    }

    override suspend fun fetchFolders(session: MobileAuthSession): Result<RemoteFoldersResponse> =
        getAuthed(session, "/folders")

    override suspend fun fetchAlbums(session: MobileAuthSession): Result<RemoteAlbumsResponse> =
        getAuthed(session, "/albums")

    override suspend fun createOrRenameAlbum(
        session: MobileAuthSession,
        request: CreateOrRenameAlbumRequest,
    ): Result<RemoteAlbumDto> = postJsonAuthed(session, "/albums", request)

    override suspend fun mutateAlbumItems(
        session: MobileAuthSession,
        request: AlbumItemsMutationRequest,
    ): Result<AlbumItemsMutationResponse> = postJsonAuthed(session, "/albums/items", request)

    override suspend fun moveRemoteMedia(
        session: MobileAuthSession,
        request: MediaMoveRequest,
    ): Result<MediaMoveResponse> = postJsonAuthed(session, "/media/move", request)

    override suspend fun fetchPeople(session: MobileAuthSession): Result<PeopleListResponse> =
        getAuthed(session, "/people")

    override suspend fun fetchPersonGroups(session: MobileAuthSession): Result<PersonGroupsResponse> =
        getAuthed(session, "/people/groups")

    override suspend fun mutatePersonGroup(
        session: MobileAuthSession,
        request: PersonGroupMutationRequest,
    ): Result<PersonGroupDto> = postJsonAuthed(session, "/people/groups", request)

    override suspend fun fetchPersonReferences(
        session: MobileAuthSession,
        personId: Long,
    ): Result<PersonReferencesResponse> = withContext(Dispatchers.IO) {
        runCatching {
            val url = apiUrl(session.baseUrl, "/people/references").toHttpUrl().newBuilder()
                .addQueryParameter("person_id", personId.toString())
                .build()
            executeJson(resolveClient(session), authenticatedBuilder(url.toString(), session).get().build())
        }
    }

    override suspend fun mutatePersonReference(
        session: MobileAuthSession,
        request: PersonReferenceMutationRequest,
    ): Result<PersonReferenceDto> = postJsonAuthed(session, "/people/references", request)

    override suspend fun verifyPersonProfile(
        session: MobileAuthSession,
        request: PersonProfileVerifyRequest,
    ): Result<PersonProfileVerifyResponse> = postJsonAuthed(session, "/people/profile/verify", request)

    override suspend fun fetchPersonSubscriptions(session: MobileAuthSession): Result<PersonSubscriptionsResponse> =
        getAuthed(session, "/people/subscriptions")

    override suspend fun updatePersonSubscription(
        session: MobileAuthSession,
        request: UpdatePersonSubscriptionRequest,
    ): Result<PersonSubscriptionDto> = postJsonAuthed(session, "/people/subscriptions", request)

    override suspend fun fetchPendingReviews(
        session: MobileAuthSession,
        personId: Long?,
    ): Result<PendingReviewsResponse> = withContext(Dispatchers.IO) {
        runCatching {
            val builder = apiUrl(session.baseUrl, "/reviews/pending").toHttpUrl().newBuilder()
            if (personId != null) builder.addQueryParameter("person_id", personId.toString())
            executeJson(resolveClient(session), authenticatedBuilder(builder.build().toString(), session).get().build())
        }
    }

    override suspend fun decideReview(
        session: MobileAuthSession,
        request: ReviewDecisionRequest,
    ): Result<ReviewDecisionResponse> = postJsonAuthed(session, "/reviews/decide", request)

    override suspend fun bulkReviews(
        session: MobileAuthSession,
        request: BulkReviewRequest,
    ): Result<BulkReviewResponse> = postJsonAuthed(session, "/reviews/bulk", request)

    override suspend fun fetchTasks(session: MobileAuthSession): Result<TasksListResponse> =
        getAuthed(session, "/tasks")

    override suspend fun createTask(
        session: MobileAuthSession,
        request: CreateTaskRequest,
    ): Result<RemoteTaskDto> = postJsonAuthed(session, "/tasks", request)

    override suspend fun performTaskAction(
        session: MobileAuthSession,
        taskId: String,
        request: TaskActionRequest,
    ): Result<RemoteTaskDto> = postJsonAuthed(session, "/tasks/$taskId/action", request)

    override suspend fun fetchWorkers(session: MobileAuthSession): Result<WorkersListResponse> =
        getAuthed(session, "/workers")

    override suspend fun sendWorkerWol(session: MobileAuthSession, request: WolRequest): Result<WolResponse> =
        postJsonAuthed(session, "/workers/wol", request)

    override suspend fun initUpload(
        session: MobileAuthSession,
        request: UploadInitRequest,
    ): Result<UploadInitResponse> = postJsonAuthed(session, "/uploads/init", request)

    override suspend fun uploadChunk(
        session: MobileAuthSession,
        uploadId: String,
        offset: Long,
        chunkBytes: ByteArray,
    ): Result<UploadChunkResponse> = withContext(Dispatchers.IO) {
        runCatching {
            if (offset < 0L) {
                throw DesktopApiException(400, "Negative upload offset is not allowed")
            }
            val url = apiUrl(session.baseUrl, "/uploads/chunk").toHttpUrl().newBuilder()
                .addQueryParameter("upload_id", uploadId)
                .addQueryParameter("offset", offset.toString())
                .build()
            val req = authenticatedBuilder(url.toString(), session)
                .post(chunkBytes.toRequestBody(OCTET_STREAM_TYPE))
                .build()
            executeJson(resolveClient(session), req)
        }
    }

    override suspend fun finalizeUpload(
        session: MobileAuthSession,
        request: UploadFinalizeRequest,
    ): Result<UploadFinalizeResponse> = postJsonAuthed(session, "/uploads/finalize", request)

    override suspend fun previewTransfer(
        session: MobileAuthSession,
        request: TransferPreviewRequest,
    ): Result<TransferPreviewResponse> = postJsonAuthed(session, "/transfers/preview", request)

    override suspend fun fetchTransferHistory(session: MobileAuthSession): Result<TransferHistoryResponse> =
        getAuthed(session, "/transfers/history")

    override suspend fun cancelTransfer(
        session: MobileAuthSession,
        transferId: String,
    ): Result<TransferCancelResponse> = postEmptyAuthed(session, "/transfers/$transferId/cancel")

    override suspend fun computeSyncDiff(
        session: MobileAuthSession,
        request: SyncDiffRequest,
    ): Result<SyncDiffResponse> = postJsonAuthed(session, "/sync/diff", request)

    override suspend fun fetchSyncChanges(
        session: MobileAuthSession,
        cursor: Long,
    ): Result<SyncChangesResponse> = withContext(Dispatchers.IO) {
        runCatching {
            val url = apiUrl(session.baseUrl, "/sync/changes").toHttpUrl().newBuilder()
                .addQueryParameter("cursor", cursor.toString())
                .build()
            executeJson(resolveClient(session), authenticatedBuilder(url.toString(), session).get().build())
        }
    }

    override suspend fun fetchSyncRules(session: MobileAuthSession): Result<SyncRulesResponse> =
        getAuthed(session, "/sync/rules")

    override suspend fun createSyncRule(
        session: MobileAuthSession,
        request: CreateSyncRuleRequest,
    ): Result<SyncRuleDto> = postJsonAuthed(session, "/sync/rules", request)

    override suspend fun fetchPendingRelays(session: MobileAuthSession): Result<RelayPendingResponse> =
        getAuthed(session, "/relay/pending")

    override suspend fun stageRelayItem(
        session: MobileAuthSession,
        request: RelayStageRequest,
    ): Result<RelayStageResponse> = postJsonAuthed(session, "/relay/stage", request)

    override suspend fun pollEvents(
        session: MobileAuthSession,
        cursor: Long,
        limit: Int,
    ): Result<EventsPollResponse> = withContext(Dispatchers.IO) {
        runCatching {
            val url = apiUrl(session.baseUrl, "/events/poll").toHttpUrl().newBuilder()
                .addQueryParameter("cursor", cursor.toString())
                .addQueryParameter("limit", limit.toString())
                .build()
            executeJson(resolveClient(session), authenticatedBuilder(url.toString(), session).get().build())
        }
    }

    override suspend fun unlockPrivateSession(
        session: MobileAuthSession,
        request: PrivateUnlockRequest,
        privateAuthorizedHeader: Boolean,
    ): Result<PrivateUnlockResponse> = withContext(Dispatchers.IO) {
        runCatching {
            val body = json.encodeToString(request).toRequestBody(JSON_MEDIA_TYPE)
            val builder = authenticatedBuilder(apiUrl(session.baseUrl, "/private/unlock"), session).post(body)
            if (privateAuthorizedHeader) {
                builder.header(ContractVersion.HEADER_PRIVATE_AUTH, "1")
            }
            executeJson(resolveClient(session), builder.build())
        }
    }

    override suspend fun fetchPrivateLibrary(
        session: MobileAuthSession,
        privateAuthorizedHeader: Boolean,
        privateSessionToken: String?,
        limit: Int,
        offset: Int,
    ): Result<RemoteLibraryPage> = withContext(Dispatchers.IO) {
        runCatching {
            val url = apiUrl(session.baseUrl, "/private/library").toHttpUrl().newBuilder()
                .addQueryParameter("limit", limit.toString())
                .addQueryParameter("offset", offset.toString())
                .build()
            val builder = authenticatedBuilder(url.toString(), session).get()
            if (privateAuthorizedHeader) {
                builder.header(ContractVersion.HEADER_PRIVATE_AUTH, "1")
            }
            if (!privateSessionToken.isNullOrBlank()) {
                builder.header(ContractVersion.HEADER_PRIVATE_SESSION, privateSessionToken)
            }
            executeJson(resolveClient(session), builder.build())
        }
    }

    override suspend fun fetchDiagnostics(session: MobileAuthSession): Result<DiagnosticsResponse> =
        getAuthed(session, "/diagnostics")

    override suspend fun fetchMediaHealth(session: MobileAuthSession): Result<MediaHealthResponse> =
        getAuthed(session, "/media_health")

    override suspend fun fetchRemoteTrash(session: MobileAuthSession): Result<TrashListResponse> =
        getAuthed(session, "/trash")

    override suspend fun moveRemoteToTrash(
        session: MobileAuthSession,
        request: TrashMutationRequest,
    ): Result<TrashMutationResponse> = postJsonAuthed(session, "/trash/move", request)

    override suspend fun restoreRemoteFromTrash(
        session: MobileAuthSession,
        request: TrashMutationRequest,
    ): Result<TrashMutationResponse> = postJsonAuthed(session, "/trash/restore", request)

    override suspend fun fetchReportSummary(session: MobileAuthSession): Result<ReportSummaryResponse> =
        getAuthed(session, "/reports/summary")

    override suspend fun fetchApkManifest(session: MobileAuthSession): Result<ApkManifestResponse> =
        getAuthed(session, "/apk/manifest")

    override suspend fun downloadApkBinary(
        session: MobileAuthSession,
        channel: String,
        outputStream: OutputStream,
        resumeOffsetBytes: Long,
        onProgress: (bytesDownloaded: Long, totalBytes: Long) -> Unit,
    ): Result<Long> = streamDownload(
        session = session,
        url = ContractUrls.apkDownloadUrl(session.baseUrl, channel),
        outputStream = outputStream,
        resumeOffsetBytes = resumeOffsetBytes,
        onProgress = onProgress,
    )

    override suspend fun registerApkRelease(
        session: MobileAuthSession,
        request: ApkUploadRequest,
    ): Result<ApkManifestResponse> = postJsonAuthed(session, "/apk/upload", request)

    private suspend inline fun <reified T> getAuthed(
        session: MobileAuthSession,
        path: String,
    ): Result<T> = withContext(Dispatchers.IO) {
        runCatching {
            val req = authenticatedBuilder(apiUrl(session.baseUrl, path), session).get().build()
            executeJson(resolveClient(session), req)
        }
    }

    private suspend inline fun <reified Req, reified Resp> postJsonAuthed(
        session: MobileAuthSession,
        path: String,
        payload: Req,
    ): Result<Resp> = withContext(Dispatchers.IO) {
        runCatching {
            val body = json.encodeToString(payload).toRequestBody(JSON_MEDIA_TYPE)
            val req = authenticatedBuilder(apiUrl(session.baseUrl, path), session).post(body).build()
            executeJson(resolveClient(session), req)
        }
    }

    private suspend inline fun <reified Resp> postEmptyAuthed(
        session: MobileAuthSession,
        path: String,
    ): Result<Resp> = withContext(Dispatchers.IO) {
        runCatching {
            val req = authenticatedBuilder(apiUrl(session.baseUrl, path), session)
                .post("{}".toRequestBody(JSON_MEDIA_TYPE))
                .build()
            executeJson(resolveClient(session), req)
        }
    }

    private suspend fun streamDownload(
        session: MobileAuthSession,
        url: String,
        outputStream: OutputStream,
        resumeOffsetBytes: Long,
        onProgress: (bytesDownloaded: Long, totalBytes: Long) -> Unit,
    ): Result<Long> = withContext(Dispatchers.IO) {
        runCatching {
            val builder = authenticatedBuilder(url, session).get()
            if (resumeOffsetBytes > 0L) {
                builder.header("Range", "bytes=$resumeOffsetBytes-")
            }
            resolveClient(session).newCall(builder.build()).execute().use { response ->
                if (!response.isSuccessful) {
                    val errText = response.body.string()
                    throw DesktopApiException(response.code, "HTTP ${response.code}: $errText")
                }
                val body = response.body
                val totalBytes = body.contentLength().let { if (it > 0) it + resumeOffsetBytes else it }
                val buffer = ByteArray(DEFAULT_BUFFER_SIZE)
                var copied = resumeOffsetBytes
                body.byteStream().use { input ->
                    while (true) {
                        val read = input.read(buffer)
                        if (read < 0) break
                        outputStream.write(buffer, 0, read)
                        copied += read
                        onProgress(copied, totalBytes)
                    }
                    outputStream.flush()
                }
                copied
            }
        }
    }

    override suspend fun inspectVideoForV2p(
        session: MobileAuthSession,
        request: V2pInspectRequest,
    ): Result<V2pInspectResponse> = postJsonAuthed(session, "/v2p/inspect", request)

    override suspend fun previewVideoFrameForV2p(
        session: MobileAuthSession,
        request: V2pFramePreviewRequest,
    ): Result<V2pFramePreviewResponse> = postJsonAuthed(session, "/v2p/frame_preview", request)

    override suspend fun extractVideoFramesV2p(
        session: MobileAuthSession,
        request: V2pExtractRequest,
    ): Result<V2pTaskDto> = postJsonAuthed(session, "/v2p/extract", request)

    override suspend fun fetchV2pTasks(session: MobileAuthSession): Result<V2pTaskListResponse> =
        getAuthed(session, "/v2p/tasks")

    override suspend fun cancelV2pTask(
        session: MobileAuthSession,
        taskId: String,
    ): Result<V2pCancelResponse> = postJsonAuthed(session, "/v2p/tasks/$taskId/cancel", emptyMap<String, String>())

    override suspend fun downloadV2pFrame(
        session: MobileAuthSession,
        taskId: String,
        filename: String,
        outputStream: OutputStream,
        onProgress: (bytesDownloaded: Long, totalBytes: Long) -> Unit,
    ): Result<Long> = withContext(Dispatchers.IO) {
        runCatching {
            val url = apiUrl(session.baseUrl, "/v2p/download").toHttpUrl().newBuilder()
                .addQueryParameter("task_id", taskId)
                .addQueryParameter("file", filename)
                .build()
            val req = authenticatedBuilder(url.toString(), session).get().build()
            resolveClient(session).newCall(req).execute().use { response ->
                if (!response.isSuccessful) {
                    throw DesktopApiException(
                        statusCode = response.code,
                        message = "HTTP ${response.code}: ${response.body.string()}",
                    )
                }
                val totalBytes = response.body.contentLength().coerceAtLeast(0L)
                var copied = 0L
                response.body.byteStream().use { input ->
                    val buffer = ByteArray(16 * 1024)
                    while (true) {
                        val read = input.read(buffer)
                        if (read <= 0) break
                        outputStream.write(buffer, 0, read)
                        copied += read
                        onProgress(copied, totalBytes)
                    }
                    outputStream.flush()
                }
                copied
            }
        }
    }

    private fun apiUrl(baseUrl: String, path: String): String {
        return "${baseUrl.trimEnd('/')}${ContractVersion.API_BASE_PATH}$path"
    }

    private fun resolveClient(baseUrl: String, certSha256Prefix: String?): OkHttpClient {
        directClient?.let { return it }
        return registry!!.clientFor(baseUrl, certSha256Prefix)
    }

    private fun resolveClient(session: MobileAuthSession): OkHttpClient {
        directClient?.let { return it }
        return registry!!.clientForSession(session)
    }

    private fun authenticatedBuilder(url: String, session: MobileAuthSession): Request.Builder {
        return Request.Builder()
            .url(url)
            .header(ContractVersion.HEADER_DEVICE_ID, session.deviceId)
            .header(ContractVersion.HEADER_AUTH_TOKEN, session.authToken)
    }

    private inline fun <reified T> executeJson(client: OkHttpClient, request: Request): T {
        client.newCall(request).execute().use { response ->
            val raw = response.body.string()
            if (!response.isSuccessful) {
                throw DesktopApiException(
                    statusCode = response.code,
                    message = "HTTP ${response.code}: $raw",
                )
            }
            return json.decodeFromString(raw)
        }
    }

    companion object {
        private val JSON_MEDIA_TYPE = "application/json; charset=utf-8".toMediaType()
        private val OCTET_STREAM_TYPE = "application/octet-stream".toMediaType()
    }
}

/**
 * Development mock strictly for offline UI previewing. Explicitly reports `isMockClient = true`
 * and `mock = true`, never posing as a real Ubuntu controller.
 */
@Singleton
class ContractMockDesktopApiClient @Inject constructor() : DesktopApiClient {

    override val contractVersion: String = ContractVersion.CONTRACT_VERSION
    override val apiVersion: String = ContractVersion.API_VERSION
    override val isMockClient: Boolean = true

    override suspend fun checkHealth(baseUrl: String, certSha256Prefix: String?): Result<HealthResponse> =
        Result.success(HealthResponse(status = "ok", mock = true, apiVersion = ContractVersion.API_VERSION, controllerVersion = "mock-only"))

    override suspend fun fetchOpenApiJson(baseUrl: String, certSha256Prefix: String?): Result<String> =
        Result.success("""{"openapi":"3.0.3","info":{"version":"mock-only"},"paths":{}}""")

    override suspend fun pair(baseUrl: String, request: PairRequest, certSha256Prefix: String?): Result<PairResponse> {
        if (request.code.isBlank()) return Result.failure(DesktopApiException(400, "Pairing code is required"))
        return Result.success(
            PairResponse(
                deviceId = "mob_mock001",
                authToken = "mock_token_xyz",
                backupDestDir = "Mobile_Backups/Mock_${request.installationType}",
                approvalStatus = "approved",
                permissions = mapOf("browse_library" to true, "upload_media" to true, "manage_albums" to true),
                controllerVersion = "mock-only",
                apiVersion = ContractVersion.API_VERSION,
                installationType = request.installationType,
            ),
        )
    }

    override suspend fun fetchCapabilities(session: MobileAuthSession): Result<CapabilitiesResponse> =
        Result.success(
            CapabilitiesResponse(
                apiVersion = ContractVersion.API_VERSION,
                controllerVersion = "mock-only",
                contractVersion = ContractVersion.CONTRACT_VERSION,
                features = mapOf(
                    "lan_discovery_udp_8766" to true,
                    "qr_pairing" to true,
                    "private_library_isolation" to true,
                ),
                plannedFeatures = mapOf(
                    "album_item_mutation" to false,
                    "mobile_face_ref_management" to false,
                    "apk_binary_download" to false,
                    "push_event_stream" to false,
                ),
            ),
        )

    override suspend fun renewToken(session: MobileAuthSession): Result<TokenRenewResponse> =
        Result.success(TokenRenewResponse(authToken = "mock_token_renewed", deviceId = session.deviceId, renewedAt = "2026-12-01T00:00:00Z"))

    override suspend fun revokeSession(session: MobileAuthSession): Result<AuthRevokeResponse> =
        Result.success(AuthRevokeResponse(status = "revoked", revoked = true))

    override suspend fun fetchControllerInfo(session: MobileAuthSession): Result<ControllerInfoResponse> =
        Result.success(ControllerInfoResponse(controllerVersion = "mock-only", hostname = "mock-controller", libraryRoot = "/mock/PhotoStudio", totalMedia = 1))

    override suspend fun fetchStorage(session: MobileAuthSession): Result<StorageSummaryResponse> =
        Result.success(StorageSummaryResponse(freeBytes = 500_000_000_000L, totalBytes = 1_000_000_000_000L, usedBytes = 500_000_000_000L, backupUsedBytes = 10_000_000L))

    override suspend fun fetchLibrary(
        session: MobileAuthSession,
        limit: Int,
        offset: Int,
        albumId: Long?,
        folder: String?,
    ): Result<RemoteLibraryPage> =
        Result.success(
            RemoteLibraryPage(
                items = listOf(RemoteMediaItem(id = 1L, path = "DCIM/Camera/MOCK_001.jpg", kind = "photo", date = "2026-12-01", size = 102_400L)),
                limit = limit,
                offset = offset,
                total = 1,
            ),
        )

    override suspend fun fetchFavourites(session: MobileAuthSession, limit: Int, offset: Int): Result<RemoteLibraryPage> =
        Result.success(RemoteLibraryPage(items = emptyList(), limit = limit, offset = offset, total = 0))

    override suspend fun searchLibrary(session: MobileAuthSession, query: String, limit: Int, offset: Int): Result<RemoteLibraryPage> =
        fetchLibrary(session, limit, offset)

    override suspend fun fetchMediaDetail(session: MobileAuthSession, mediaId: Long): Result<RemoteMediaDetailResponse> =
        Result.success(RemoteMediaDetailResponse(id = mediaId, path = "DCIM/Camera/MOCK_001.jpg", kind = "photo", date = "2026-12-01", size = 102_400L))

    override suspend fun fetchThumbnailBytes(session: MobileAuthSession, mediaId: Long): Result<ByteArray> =
        Result.failure(DesktopApiException(404, "Not mocked in mock_server.py"))

    override suspend fun downloadOriginal(
        session: MobileAuthSession,
        mediaId: Long,
        outputStream: OutputStream,
        resumeOffsetBytes: Long,
        onProgress: (bytesDownloaded: Long, totalBytes: Long) -> Unit,
    ): Result<Long> = Result.failure(DesktopApiException(404, "Not mocked in mock_server.py"))

    override suspend fun uploadEditedCopy(
        session: MobileAuthSession,
        originalMediaId: Long?,
        filename: String,
        mimeType: String,
        bytes: ByteArray,
    ): Result<EditedMediaUploadResponse> =
        Result.success(EditedMediaUploadResponse(status = "ok", mediaId = 999L, path = "Edited/$filename", originalPreserved = true))

    override suspend fun fetchFolders(session: MobileAuthSession): Result<RemoteFoldersResponse> =
        Result.success(RemoteFoldersResponse())

    override suspend fun fetchAlbums(session: MobileAuthSession): Result<RemoteAlbumsResponse> =
        Result.success(RemoteAlbumsResponse())

    override suspend fun createOrRenameAlbum(session: MobileAuthSession, request: CreateOrRenameAlbumRequest): Result<RemoteAlbumDto> =
        Result.success(RemoteAlbumDto(id = request.albumId ?: 101L, name = request.name, itemCount = 0))

    override suspend fun mutateAlbumItems(session: MobileAuthSession, request: AlbumItemsMutationRequest): Result<AlbumItemsMutationResponse> =
        Result.success(AlbumItemsMutationResponse(albumId = request.albumId, itemCount = request.mediaIds.size))

    override suspend fun moveRemoteMedia(session: MobileAuthSession, request: MediaMoveRequest): Result<MediaMoveResponse> =
        Result.success(MediaMoveResponse(moved = request.mediaIds.size, targetFolder = request.targetFolder))

    override suspend fun fetchPeople(session: MobileAuthSession): Result<PeopleListResponse> =
        Result.success(
            PeopleListResponse(
                people = listOf(
                    PersonProfileDto(id = 1L, name = "Aarav (Mock)", photoCount = 12, verifiedCount = 4, groupName = "Family", isSubscribed = true),
                ),
            ),
        )

    override suspend fun fetchPersonGroups(session: MobileAuthSession): Result<PersonGroupsResponse> =
        Result.success(
            PersonGroupsResponse(
                groups = listOf(PersonGroupDto(id = 1L, name = "Family", personIds = listOf(1L), subAlbumCount = 2)),
            ),
        )

    override suspend fun mutatePersonGroup(session: MobileAuthSession, request: PersonGroupMutationRequest): Result<PersonGroupDto> =
        Result.success(PersonGroupDto(id = request.groupId ?: 1L, name = request.name ?: "Group", personIds = request.personIds))

    override suspend fun fetchPersonReferences(session: MobileAuthSession, personId: Long): Result<PersonReferencesResponse> =
        Result.success(PersonReferencesResponse())

    override suspend fun mutatePersonReference(session: MobileAuthSession, request: PersonReferenceMutationRequest): Result<PersonReferenceDto> =
        Result.success(PersonReferenceDto(referenceId = request.referenceId ?: 1L, personId = request.personId, mediaId = request.mediaId ?: 1L, faceIdx = request.faceIdx ?: 0, verified = true))

    override suspend fun verifyPersonProfile(session: MobileAuthSession, request: PersonProfileVerifyRequest): Result<PersonProfileVerifyResponse> =
        Result.success(PersonProfileVerifyResponse(personId = request.personId, status = "ok"))

    override suspend fun fetchPersonSubscriptions(session: MobileAuthSession): Result<PersonSubscriptionsResponse> =
        Result.success(PersonSubscriptionsResponse())

    override suspend fun updatePersonSubscription(session: MobileAuthSession, request: UpdatePersonSubscriptionRequest): Result<PersonSubscriptionDto> =
        Result.success(PersonSubscriptionDto(personId = request.personId, autoDownload = request.autoDownload, wifiOnly = request.wifiOnly))

    override suspend fun fetchPendingReviews(session: MobileAuthSession, personId: Long?): Result<PendingReviewsResponse> =
        Result.success(PendingReviewsResponse())

    override suspend fun decideReview(session: MobileAuthSession, request: ReviewDecisionRequest): Result<ReviewDecisionResponse> =
        Result.success(ReviewDecisionResponse(reviewId = request.reviewId, decision = request.decision))

    override suspend fun bulkReviews(session: MobileAuthSession, request: BulkReviewRequest): Result<BulkReviewResponse> =
        Result.success(BulkReviewResponse(affected = request.reviewIds.size))

    override suspend fun fetchTasks(session: MobileAuthSession): Result<TasksListResponse> =
        Result.success(
            TasksListResponse(
                tasks = listOf(
                    RemoteTaskDto(
                        taskId = "mock_task_1",
                        stage = "face_scan",
                        state = "completed",
                        totalFiles = 10,
                        processedFiles = 10,
                        scanScope = "unscanned",
                    ),
                ),
            ),
        )

    override suspend fun createTask(session: MobileAuthSession, request: CreateTaskRequest): Result<RemoteTaskDto> =
        Result.success(RemoteTaskDto(taskId = "mock_task_1", stage = request.stage, state = "queued", scanScope = request.scanScope))

    override suspend fun performTaskAction(session: MobileAuthSession, taskId: String, request: TaskActionRequest): Result<RemoteTaskDto> =
        Result.success(RemoteTaskDto(taskId = taskId, stage = "face_scan", state = request.action))

    override suspend fun fetchWorkers(session: MobileAuthSession): Result<WorkersListResponse> =
        Result.success(
            WorkersListResponse(
                workers = listOf(
                    WorkerStatusDto(
                        workerId = "mock_worker_1",
                        hostname = "mock-gpu-worker",
                        osName = "Ubuntu 24.04",
                        version = "7.0.0",
                        isOnline = true,
                        cpuLoadPercent = 18.5f,
                        ramUsedPercent = 42.0f,
                    ),
                ),
            ),
        )

    override suspend fun sendWorkerWol(session: MobileAuthSession, request: WolRequest): Result<WolResponse> =
        Result.success(WolResponse(workerId = request.workerId))

    override suspend fun initUpload(session: MobileAuthSession, request: UploadInitRequest): Result<UploadInitResponse> =
        Result.success(UploadInitResponse(uploadId = "mock_up_1", deduplicated = false))

    override suspend fun uploadChunk(session: MobileAuthSession, uploadId: String, offset: Long, chunkBytes: ByteArray): Result<UploadChunkResponse> {
        if (offset < 0L) return Result.failure(DesktopApiException(400, "Negative upload offset rejected"))
        return Result.success(UploadChunkResponse(uploadId = uploadId, receivedBytes = offset + chunkBytes.size, complete = false))
    }

    override suspend fun finalizeUpload(session: MobileAuthSession, request: UploadFinalizeRequest): Result<UploadFinalizeResponse> =
        Result.success(UploadFinalizeResponse(mediaId = 200L, sha256 = request.sha256))

    override suspend fun previewTransfer(session: MobileAuthSession, request: TransferPreviewRequest): Result<TransferPreviewResponse> =
        Result.success(TransferPreviewResponse())

    override suspend fun fetchTransferHistory(session: MobileAuthSession): Result<TransferHistoryResponse> =
        Result.success(TransferHistoryResponse())

    override suspend fun cancelTransfer(session: MobileAuthSession, transferId: String): Result<TransferCancelResponse> =
        Result.success(TransferCancelResponse(transferId = transferId))

    override suspend fun computeSyncDiff(session: MobileAuthSession, request: SyncDiffRequest): Result<SyncDiffResponse> =
        Result.success(
            SyncDiffResponse(
                cursor = maxOf(1L, request.cursor + 1L),
                toUpload = request.localItems.map { it.path },
            ),
        )

    override suspend fun fetchSyncChanges(session: MobileAuthSession, cursor: Long): Result<SyncChangesResponse> =
        Result.success(SyncChangesResponse(cursor = cursor, nextCursor = cursor))

    override suspend fun fetchSyncRules(session: MobileAuthSession): Result<SyncRulesResponse> =
        Result.success(SyncRulesResponse())

    override suspend fun createSyncRule(session: MobileAuthSession, request: CreateSyncRuleRequest): Result<SyncRuleDto> =
        Result.success(SyncRuleDto(id = "mock_rule_1", folderPath = request.folderPath, direction = request.direction, wifiOnly = request.wifiOnly, enabled = request.enabled))

    override suspend fun fetchPendingRelays(session: MobileAuthSession): Result<RelayPendingResponse> =
        Result.success(
            RelayPendingResponse(
                items = listOf(
                    com.photostudio.core.model.RelayItemDto(
                        relayId = "mock_relay_1",
                        mediaId = 42L,
                        path = "DCIM/Camera/MOCK_001.jpg",
                        status = "pending",
                    ),
                ),
            ),
        )

    override suspend fun stageRelayItem(session: MobileAuthSession, request: RelayStageRequest): Result<RelayStageResponse> =
        Result.success(RelayStageResponse(relayId = "mock_relay_1"))

    override suspend fun pollEvents(session: MobileAuthSession, cursor: Long, limit: Int): Result<EventsPollResponse> =
        Result.success(EventsPollResponse(lastEventId = cursor, hasMore = false))

    override suspend fun unlockPrivateSession(
        session: MobileAuthSession,
        request: PrivateUnlockRequest,
        privateAuthorizedHeader: Boolean,
    ): Result<PrivateUnlockResponse> {
        return if (!privateAuthorizedHeader) {
            Result.failure(DesktopApiException(403, "Private unlock requires X-PhotoStudio-Private-Auth: 1"))
        } else {
            Result.success(PrivateUnlockResponse(privateSession = "mock_psess_1", ttlSeconds = 300L))
        }
    }

    override suspend fun fetchPrivateLibrary(
        session: MobileAuthSession,
        privateAuthorizedHeader: Boolean,
        privateSessionToken: String?,
        limit: Int,
        offset: Int,
    ): Result<RemoteLibraryPage> {
        return if (!privateAuthorizedHeader || privateSessionToken.isNullOrBlank()) {
            Result.failure(DesktopApiException(403, "Private library requires X-PhotoStudio-Private-Auth: 1 and X-PhotoStudio-Private-Session"))
        } else {
            Result.success(
                RemoteLibraryPage(
                    items = listOf(
                        RemoteMediaItem(
                            id = 9001L,
                            path = "Private/MOCK_PRIVATE_001.jpg",
                            kind = "photo",
                            date = "2026-12-01",
                            size = 204_800L,
                        ),
                    ),
                    limit = limit,
                    offset = offset,
                    total = 1,
                ),
            )
        }
    }

    override suspend fun fetchDiagnostics(session: MobileAuthSession): Result<DiagnosticsResponse> =
        Result.success(DiagnosticsResponse(controllerStatus = "mock"))

    override suspend fun fetchMediaHealth(session: MobileAuthSession): Result<MediaHealthResponse> =
        Result.success(MediaHealthResponse())

    override suspend fun fetchRemoteTrash(session: MobileAuthSession): Result<TrashListResponse> =
        Result.success(TrashListResponse())

    override suspend fun moveRemoteToTrash(session: MobileAuthSession, request: TrashMutationRequest): Result<TrashMutationResponse> =
        Result.success(TrashMutationResponse(affected = request.mediaIds.size))

    override suspend fun restoreRemoteFromTrash(session: MobileAuthSession, request: TrashMutationRequest): Result<TrashMutationResponse> =
        Result.success(TrashMutationResponse(affected = request.mediaIds.size))

    override suspend fun fetchReportSummary(session: MobileAuthSession): Result<ReportSummaryResponse> =
        Result.success(ReportSummaryResponse(summaryText = "Mock controller summary"))

    override suspend fun fetchApkManifest(session: MobileAuthSession): Result<ApkManifestResponse> =
        Result.success(ApkManifestResponse())

    override suspend fun downloadApkBinary(
        session: MobileAuthSession,
        channel: String,
        outputStream: OutputStream,
        resumeOffsetBytes: Long,
        onProgress: (bytesDownloaded: Long, totalBytes: Long) -> Unit,
    ): Result<Long> = Result.failure(DesktopApiException(404, "Not mocked in mock_server.py"))

    override suspend fun registerApkRelease(session: MobileAuthSession, request: ApkUploadRequest): Result<ApkManifestResponse> =
        Result.success(ApkManifestResponse(channel = request.channel))

    override suspend fun inspectVideoForV2p(session: MobileAuthSession, request: V2pInspectRequest): Result<V2pInspectResponse> =
        Result.success(
            V2pInspectResponse(
                videoRelPath = request.videoPath ?: "DCIM/Camera/MOCK_VIDEO.mp4",
                durationSec = 12.5,
                width = 1920,
                height = 1080,
                fps = 30.0,
                codecName = "h264",
                supportedModes = listOf("time_interval", "frame_interval", "fixed_count", "range", "scene_change", "best_picture", "people"),
            ),
        )

    override suspend fun previewVideoFrameForV2p(session: MobileAuthSession, request: V2pFramePreviewRequest): Result<V2pFramePreviewResponse> =
        Result.success(
            V2pFramePreviewResponse(
                videoRelPath = request.videoPath ?: "DCIM/Camera/MOCK_VIDEO.mp4",
                timestampSec = request.timestampSec,
                frameNumber = (request.timestampSec * 30).toInt(),
                outputFormat = request.outputFormat,
                outputSizeBytes = 0,
            ),
        )

    override suspend fun extractVideoFramesV2p(session: MobileAuthSession, request: V2pExtractRequest): Result<V2pTaskDto> =
        Result.success(
            V2pTaskDto(
                taskId = "v2p_mock_01",
                videoPath = request.videoPath ?: "DCIM/Camera/MOCK_VIDEO.mp4",
                mode = request.mode,
                status = "Queued",
                totalWork = 1,
                completedWork = 0,
            ),
        )

    override suspend fun fetchV2pTasks(session: MobileAuthSession): Result<V2pTaskListResponse> =
        Result.success(V2pTaskListResponse())

    override suspend fun cancelV2pTask(session: MobileAuthSession, taskId: String): Result<V2pCancelResponse> =
        Result.success(V2pCancelResponse(ok = true, taskId = taskId, status = "Cancelled"))

    override suspend fun downloadV2pFrame(
        session: MobileAuthSession,
        taskId: String,
        filename: String,
        outputStream: OutputStream,
        onProgress: (bytesDownloaded: Long, totalBytes: Long) -> Unit,
    ): Result<Long> = Result.failure(DesktopApiException(404, "Not mocked in mock_server.py"))
}
