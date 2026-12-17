package com.photostudio.core.model

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

/**
 * Authoritative PhotoStudio V7.0 Mobile Integration Contract metadata.
 * Verified against live controller OpenAPI 3.0 spec (56 paths, api_version v1, controller 7.0.0,
 * mobile contract v1.1.1, schema 15).
 */
object ContractVersion {
    const val CONTRACT_VERSION: String = "1.2.0-ps7.0.0"
    const val CHANGELOG_VERSION: String = "1.2.0"
    const val API_VERSION: String = "v1"
    const val API_BASE_PATH: String = "/api/mobile/v1"
    const val DEFAULT_HTTPS_PORT: Int = 8765
    const val UDP_DISCOVERY_PORT: Int = 8766
    const val ONLINE_TASK_MANAGER_PORT: Int = 8772
    const val UDP_DISCOVERY_PROBE: String = "PHOTOSTUDIO_DISCOVER_V1"
    const val MOCK_SERVER_URL: String = "http://127.0.0.1:18765"
    const val EXPECTED_OPENAPI_PATH_COUNT: Int = 62

    const val HEADER_DEVICE_ID: String = "X-PhotoStudio-Mobile-Device"
    const val HEADER_AUTH_TOKEN: String = "X-PhotoStudio-Mobile-Token"
    const val HEADER_PRIVATE_AUTH: String = "X-PhotoStudio-Private-Auth"
    const val HEADER_PRIVATE_SESSION: String = "X-PhotoStudio-Private-Session"
    const val HEADER_LAST_EVENT_ID: String = "Last-Event-ID"
    const val HEADER_MOCK_RESPONSE: String = "X-PhotoStudio-Mock"

    const val IS_SPEC_FROZEN: Boolean = true
}

@Serializable
enum class InstallationType(val wireValue: String) {
    @SerialName("normal")
    NORMAL("normal"),

    @SerialName("secure_folder")
    SECURE_FOLDER("secure_folder"),
}

@Serializable
enum class ConflictResolutionPolicy {
    KEEP_BOTH_AND_NOTIFY,
    PREFER_LOCAL,
    PREFER_REMOTE,
    ASK_USER,
}

@Serializable
enum class DeletionPolicy {
    ASK_EVERY_TIME,
    TRASH_BOTH,
    LOCAL_ONLY,
}

@Serializable
data class UdpDiscoveryResponse(
    val ip: String,
    val port: Int = ContractVersion.DEFAULT_HTTPS_PORT,
    val name: String,
    val version: String,
    val protocol: String? = null,
    @SerialName("cert_sha256") val certSha256: String? = null,
)

@Serializable
data class QrPairingPayload(
    val service: String = "photostudio",
    @SerialName("api_version") val apiVersion: String = ContractVersion.API_VERSION,
    val host: String,
    val port: Int = ContractVersion.DEFAULT_HTTPS_PORT,
    val code: String,
    @SerialName("cert_sha256_prefix") val certSha256Prefix: String = "",
    @SerialName("cert_sha256") val certSha256: String? = null,
) {
    fun effectiveCertPin(): String = certSha256?.takeIf { it.isNotBlank() } ?: certSha256Prefix
}

@Serializable
data class PairRequest(
    val code: String,
    @SerialName("device_name") val deviceName: String,
    @SerialName("device_model") val deviceModel: String,
    @SerialName("os_version") val osVersion: String,
    @SerialName("installation_id") val installationId: String,
    @SerialName("installation_type") val installationType: String,
    @SerialName("apk_version") val apkVersion: String,
)

@Serializable
data class PairResponse(
    @SerialName("device_id") val deviceId: String,
    @SerialName("auth_token") val authToken: String,
    @SerialName("backup_dest_dir") val backupDestDir: String? = null,
    @SerialName("approval_status") val approvalStatus: String,
    val permissions: Map<String, Boolean> = emptyMap(),
    @SerialName("controller_version") val controllerVersion: String? = null,
    @SerialName("api_version") val apiVersion: String = ContractVersion.API_VERSION,
    @SerialName("installation_type") val installationType: String = InstallationType.NORMAL.wireValue,
)

@Serializable
data class HealthResponse(
    val status: String,
    val mock: Boolean = false,
    @SerialName("api_version") val apiVersion: String = ContractVersion.API_VERSION,
    @SerialName("controller_version") val controllerVersion: String? = null,
)

@Serializable
data class CapabilitiesResponse(
    @SerialName("api_version") val apiVersion: String = ContractVersion.API_VERSION,
    @SerialName("controller_version") val controllerVersion: String? = null,
    @SerialName("contract_version") val contractVersion: String? = null,
    @SerialName("base_contract_version") val baseContractVersion: String? = null,
    val features: Map<String, Boolean> = emptyMap(),
    @SerialName("planned_features") val plannedFeatures: Map<String, Boolean> = emptyMap(),
) {
    val supportsVideoToPicture: Boolean
        get() = features["video_to_picture"] == true

    fun supports(featureKey: String): Boolean =
        features[featureKey] == true || plannedFeatures[featureKey] == true
}

@Serializable
data class RemoteMediaItem(
    val id: Long,
    val path: String,
    val kind: String,
    val date: String = "",
    val size: Long = 0L,
    val sha256: String? = null,
    val width: Int = 0,
    val height: Int = 0,
    @SerialName("duration_ms") val durationMs: Long = 0L,
    val folder: String? = null,
    @SerialName("is_favorite") val isFavorite: Boolean = false,
    @SerialName("mime_type") val mimeType: String? = null,
    @SerialName("thumbnail_url") val thumbnailUrl: String? = null,
    @SerialName("trashed_at") val trashedAt: String? = null,
)

@Serializable
data class RemoteLibraryPage(
    val items: List<RemoteMediaItem> = emptyList(),
    val limit: Int = 50,
    val offset: Int = 0,
    val total: Int? = null,
)

@Serializable
data class RemoteMediaDetailResponse(
    val id: Long,
    val path: String,
    val kind: String,
    val date: String = "",
    val size: Long = 0L,
    val sha256: String? = null,
    val width: Int = 0,
    val height: Int = 0,
    @SerialName("duration_ms") val durationMs: Long = 0L,
    val folder: String? = null,
    @SerialName("is_favorite") val isFavorite: Boolean = false,
    @SerialName("mime_type") val mimeType: String? = null,
    val exif: Map<String, String> = emptyMap(),
    @SerialName("person_tags") val personTags: List<String> = emptyList(),
    val albums: List<String> = emptyList(),
)

@Serializable
data class ControllerInfoResponse(
    @SerialName("controller_version") val controllerVersion: String? = null,
    @SerialName("api_version") val apiVersion: String = ContractVersion.API_VERSION,
    val hostname: String? = null,
    @SerialName("library_root") val libraryRoot: String? = null,
    @SerialName("total_media") val totalMedia: Int = 0,
    @SerialName("total_favourites") val totalFavourites: Int = 0,
    @SerialName("private_authorized") val privateAuthorized: Boolean = false,
    @SerialName("storage_free_bytes") val storageFreeBytes: Long? = null,
    @SerialName("storage_total_bytes") val storageTotalBytes: Long? = null,
)

@Serializable
data class StorageSummaryResponse(
    @SerialName("free_bytes") val freeBytes: Long = 0L,
    @SerialName("total_bytes") val totalBytes: Long = 0L,
    @SerialName("used_bytes") val usedBytes: Long = 0L,
    @SerialName("backup_used_bytes") val backupUsedBytes: Long = 0L,
    @SerialName("library_path") val libraryPath: String? = null,
)

@Serializable
data class TokenRenewResponse(
    @SerialName("auth_token") val authToken: String,
    @SerialName("device_id") val deviceId: String? = null,
    @SerialName("renewed_at") val renewedAt: String? = null,
)

@Serializable
data class AuthRevokeResponse(
    val status: String = "revoked",
    val revoked: Boolean = true,
)

@Serializable
data class RemoteFolderDto(
    val path: String,
    val name: String,
    @SerialName("item_count") val itemCount: Int = 0,
    @SerialName("cover_media_id") val coverMediaId: Long? = null,
)

@Serializable
data class RemoteFoldersResponse(
    val folders: List<RemoteFolderDto> = emptyList(),
)

@Serializable
data class RemoteAlbumDto(
    val id: Long,
    val name: String,
    @SerialName("item_count") val itemCount: Int = 0,
    @SerialName("cover_media_id") val coverMediaId: Long? = null,
    @SerialName("created_at") val createdAt: String? = null,
    @SerialName("updated_at") val updatedAt: String? = null,
)

@Serializable
data class RemoteAlbumsResponse(
    val albums: List<RemoteAlbumDto> = emptyList(),
)

@Serializable
data class CreateOrRenameAlbumRequest(
    @SerialName("album_id") val albumId: Long? = null,
    val name: String,
)

@Serializable
data class AlbumItemsMutationRequest(
    @SerialName("album_id") val albumId: Long,
    val action: String, // "add" | "remove"
    @SerialName("media_ids") val mediaIds: List<Long>,
)

@Serializable
data class AlbumItemsMutationResponse(
    val status: String = "ok",
    @SerialName("album_id") val albumId: Long,
    @SerialName("item_count") val itemCount: Int = 0,
)

@Serializable
data class MediaMoveRequest(
    @SerialName("media_ids") val mediaIds: List<Long>,
    @SerialName("target_folder") val targetFolder: String,
)

@Serializable
data class MediaMoveResponse(
    val status: String = "ok",
    val moved: Int = 0,
    @SerialName("target_folder") val targetFolder: String = "",
)

@Serializable
data class EditedMediaUploadResponse(
    val status: String = "ok",
    @SerialName("media_id") val mediaId: Long? = null,
    val path: String? = null,
    @SerialName("original_preserved") val originalPreserved: Boolean = true,
)

// ==================== Sync, Resumable Uploads, Transfers & Relay (Phase 4) ====================

@Serializable
data class UploadInitRequest(
    val filename: String,
    @SerialName("relative_path") val relativePath: String,
    @SerialName("total_size") val totalSize: Long,
    val sha256: String,
    @SerialName("mime_type") val mimeType: String? = null,
    @SerialName("date_taken_ms") val dateTakenMs: Long? = null,
)

@Serializable
data class UploadInitResponse(
    @SerialName("upload_id") val uploadId: String,
    val deduplicated: Boolean = false,
    @SerialName("existing_media_id") val existingMediaId: Long? = null,
    @SerialName("received_bytes") val receivedBytes: Long = 0L,
    @SerialName("chunk_size") val chunkSize: Int = 524_288,
)

@Serializable
data class UploadChunkResponse(
    @SerialName("upload_id") val uploadId: String,
    @SerialName("received_bytes") val receivedBytes: Long,
    val complete: Boolean = false,
)

@Serializable
data class UploadFinalizeRequest(
    @SerialName("upload_id") val uploadId: String,
    val sha256: String,
)

@Serializable
data class UploadFinalizeResponse(
    val status: String = "ok",
    @SerialName("media_id") val mediaId: Long? = null,
    val path: String? = null,
    val sha256: String? = null,
)

@Serializable
data class TransferPreviewRequest(
    @SerialName("media_ids") val mediaIds: List<Long> = emptyList(),
    @SerialName("person_id") val personId: Long? = null,
    val folder: String? = null,
)

@Serializable
data class TransferPreviewResponse(
    @SerialName("file_count") val fileCount: Int = 0,
    @SerialName("total_bytes") val totalBytes: Long = 0L,
    val items: List<RemoteMediaItem> = emptyList(),
)

@Serializable
data class TransferHistoryItem(
    @SerialName("transfer_id") val transferId: String,
    val direction: String,
    val path: String,
    val status: String,
    @SerialName("total_bytes") val totalBytes: Long = 0L,
    @SerialName("transferred_bytes") val transferredBytes: Long = 0L,
    @SerialName("updated_at") val updatedAt: String? = null,
)

@Serializable
data class TransferHistoryResponse(
    val transfers: List<TransferHistoryItem> = emptyList(),
)

@Serializable
data class TransferCancelResponse(
    @SerialName("transfer_id") val transferId: String,
    val status: String = "cancelled",
)

@Serializable
data class LocalMediaFingerprint(
    val path: String,
    val sha256: String,
    val size: Long,
    @SerialName("modified_ms") val modifiedMs: Long,
)

@Serializable
data class SyncDiffRequest(
    val cursor: Long = 0L,
    @SerialName("local_items") val localItems: List<LocalMediaFingerprint> = emptyList(),
    val tombstones: List<String> = emptyList(),
)

@Serializable
data class SyncConflictDto(
    val path: String,
    @SerialName("local_sha256") val localSha256: String? = null,
    @SerialName("remote_sha256") val remoteSha256: String? = null,
    @SerialName("remote_media_id") val remoteMediaId: Long? = null,
    val reason: String = "sha256_mismatch",
)

@Serializable
data class SyncDiffResponse(
    val cursor: Long = 0L,
    @SerialName("to_upload") val toUpload: List<String> = emptyList(),
    @SerialName("to_download") val toDownload: List<RemoteMediaItem> = emptyList(),
    val tombstones: List<String> = emptyList(),
    val conflicts: List<SyncConflictDto> = emptyList(),
)

@Serializable
data class SyncChangeEntry(
    val seq: Long,
    val action: String,
    @SerialName("media_id") val mediaId: Long? = null,
    val path: String? = null,
    val sha256: String? = null,
    val timestamp: String? = null,
)

@Serializable
data class SyncChangesResponse(
    val cursor: Long = 0L,
    @SerialName("next_cursor") val nextCursor: Long = 0L,
    @SerialName("has_more") val hasMore: Boolean = false,
    val changes: List<SyncChangeEntry> = emptyList(),
)

@Serializable
data class SyncRuleDto(
    val id: String = "",
    @SerialName("folder_path") val folderPath: String,
    val direction: String = "upload_only",
    @SerialName("wifi_only") val wifiOnly: Boolean = true,
    val enabled: Boolean = true,
)

@Serializable
data class SyncRulesResponse(
    val rules: List<SyncRuleDto> = emptyList(),
)

@Serializable
data class CreateSyncRuleRequest(
    @SerialName("folder_path") val folderPath: String,
    val direction: String = "upload_only",
    @SerialName("wifi_only") val wifiOnly: Boolean = true,
    val enabled: Boolean = true,
)

@Serializable
data class RelayItemDto(
    @SerialName("relay_id") val relayId: String,
    @SerialName("media_id") val mediaId: Long? = null,
    val path: String,
    @SerialName("target_device_id") val targetDeviceId: String? = null,
    val status: String = "pending",
    val size: Long = 0L,
)

@Serializable
data class RelayPendingResponse(
    val items: List<RelayItemDto> = emptyList(),
)

@Serializable
data class RelayStageRequest(
    @SerialName("media_id") val mediaId: Long,
    @SerialName("target_device_id") val targetDeviceId: String? = null,
)

@Serializable
data class RelayStageResponse(
    val status: String = "staged",
    @SerialName("relay_id") val relayId: String,
)

// ==================== Live Events SSE & Poll ====================

@Serializable
data class LiveEventDto(
    val id: Long = 0L,
    @SerialName("event_type") val eventType: String = "sync_change",
    val payload: Map<String, String> = emptyMap(),
    val timestamp: String? = null,
)

@Serializable
data class EventsPollResponse(
    @SerialName("last_event_id") val lastEventId: Long = 0L,
    @SerialName("has_more") val hasMore: Boolean = false,
    val events: List<LiveEventDto> = emptyList(),
)

// ==================== People & AI Review (Phase 5) ====================

@Serializable
data class PersonProfileDto(
    val id: Long,
    val name: String,
    @SerialName("cover_media_id") val coverMediaId: Long? = null,
    @SerialName("photo_count") val photoCount: Int = 0,
    @SerialName("verified_count") val verifiedCount: Int = 0,
    @SerialName("group_name") val groupName: String? = null,
    @SerialName("is_subscribed") val isSubscribed: Boolean = false,
    @SerialName("health_score") val healthScore: Float? = null,
)

@Serializable
data class PeopleListResponse(
    val people: List<PersonProfileDto> = emptyList(),
)

@Serializable
data class PersonGroupDto(
    val id: Long,
    val name: String,
    @SerialName("person_ids") val personIds: List<Long> = emptyList(),
    @SerialName("sub_album_count") val subAlbumCount: Int = 0,
)

@Serializable
data class PersonGroupsResponse(
    val groups: List<PersonGroupDto> = emptyList(),
)

@Serializable
data class PersonGroupMutationRequest(
    val action: String, // "create" | "rename" | "assign" | "delete"
    @SerialName("group_id") val groupId: Long? = null,
    val name: String? = null,
    @SerialName("person_ids") val personIds: List<Long> = emptyList(),
)

@Serializable
data class PersonReferenceDto(
    @SerialName("reference_id") val referenceId: Long,
    @SerialName("person_id") val personId: Long,
    @SerialName("media_id") val mediaId: Long,
    @SerialName("face_idx") val faceIdx: Int,
    val verified: Boolean = false,
    val quarantined: Boolean = false,
    val confidence: Float = 0f,
)

@Serializable
data class PersonReferencesResponse(
    val references: List<PersonReferenceDto> = emptyList(),
)

@Serializable
data class PersonReferenceMutationRequest(
    @SerialName("person_id") val personId: Long,
    val action: String, // "add" | "quarantine" | "remove" | "verify"
    @SerialName("media_id") val mediaId: Long? = null,
    @SerialName("face_idx") val faceIdx: Int? = null,
    @SerialName("reference_id") val referenceId: Long? = null,
)

@Serializable
data class PersonProfileVerifyRequest(
    @SerialName("person_id") val personId: Long,
    val action: String = "audit_and_rebuild", // "audit" | "quarantine_outliers" | "audit_and_rebuild"
)

@Serializable
data class PersonProfileVerifyResponse(
    @SerialName("person_id") val personId: Long,
    val status: String = "ok",
    @SerialName("quarantined_count") val quarantinedCount: Int = 0,
    @SerialName("rebuilt_embeddings") val rebuiltEmbeddings: Int = 0,
    val message: String? = null,
)

@Serializable
data class PersonSubscriptionDto(
    @SerialName("person_id") val personId: Long,
    @SerialName("person_name") val personName: String = "",
    @SerialName("auto_download") val autoDownload: Boolean = false,
    @SerialName("wifi_only") val wifiOnly: Boolean = true,
)

@Serializable
data class PersonSubscriptionsResponse(
    val subscriptions: List<PersonSubscriptionDto> = emptyList(),
)

@Serializable
data class UpdatePersonSubscriptionRequest(
    @SerialName("person_id") val personId: Long,
    @SerialName("auto_download") val autoDownload: Boolean,
    @SerialName("wifi_only") val wifiOnly: Boolean = true,
)

@Serializable
data class PendingReviewDto(
    @SerialName("review_id") val reviewId: Long,
    @SerialName("person_id") val personId: Long,
    @SerialName("person_name") val personName: String = "",
    @SerialName("media_id") val mediaId: Long,
    @SerialName("face_idx") val faceIdx: Int = 0,
    val confidence: Float = 0f,
    val status: String = "pending",
)

@Serializable
data class PendingReviewsResponse(
    val reviews: List<PendingReviewDto> = emptyList(),
    val total: Int = 0,
)

@Serializable
data class ReviewDecisionRequest(
    @SerialName("review_id") val reviewId: Long,
    val decision: String, // "confirm" | "reject" | "undo"
)

@Serializable
data class ReviewDecisionResponse(
    val status: String = "ok",
    @SerialName("review_id") val reviewId: Long,
    val decision: String,
)

@Serializable
data class BulkReviewRequest(
    val action: String, // "confirm" | "reject" | "reject_all" | "recheck" | "undo"
    @SerialName("review_ids") val reviewIds: List<Long> = emptyList(),
    @SerialName("person_id") val personId: Long? = null,
    @SerialName("album_id") val albumId: Long? = null,
)

@Serializable
data class BulkReviewResponse(
    val status: String = "ok",
    val affected: Int = 0,
    @SerialName("task_id") val taskId: String? = null,
)

// ==================== Tasks, Workers, Diagnostics, Trash & APK Updates (Phase 6-9) ====================

@Serializable
data class WorkerStatusDto(
    @SerialName("worker_id") val workerId: String,
    val hostname: String,
    @SerialName("os_name") val osName: String = "",
    val version: String = "",
    @SerialName("is_online") val isOnline: Boolean = false,
    @SerialName("private_authorized") val privateAuthorized: Boolean = false,
    @SerialName("cpu_percent") val cpuLoadPercent: Float = 0f,
    @SerialName("ram_percent") val ramUsedPercent: Float = 0f,
    @SerialName("assigned_person") val assignedPerson: String? = null,
    @SerialName("cooling_break") val coolingBreak: Boolean = false,
    @SerialName("last_heartbeat_ms") val lastHeartbeatEpochMs: Long = 0L,
)

@Serializable
data class WorkersListResponse(
    val workers: List<WorkerStatusDto> = emptyList(),
)

@Serializable
data class WolRequest(
    @SerialName("worker_id") val workerId: String,
    @SerialName("mac_address") val macAddress: String? = null,
)

@Serializable
data class WolResponse(
    val status: String = "sent",
    @SerialName("worker_id") val workerId: String,
)

@Serializable
data class RemoteTaskDto(
    @SerialName("task_id") val taskId: String,
    val stage: String,
    @SerialName("worker_id") val assignedWorkerId: String? = null,
    @SerialName("total_files") val totalFiles: Int = 0,
    @SerialName("processed_files") val processedFiles: Int = 0,
    @SerialName("failed_files") val failedFiles: Int = 0,
    val state: String,
    @SerialName("scan_scope") val scanScope: String? = null,
    @SerialName("updated_ms") val updatedEpochMs: Long = 0L,
)

@Serializable
data class TasksListResponse(
    val tasks: List<RemoteTaskDto> = emptyList(),
)

@Serializable
data class CreateTaskRequest(
    val stage: String = "face_scan",
    @SerialName("scan_scope") val scanScope: String = "unscanned",
    @SerialName("target_path") val targetPath: String? = null,
    @SerialName("worker_id") val workerId: String? = null,
)

@Serializable
data class TaskActionRequest(
    val action: String, // "pause" | "resume" | "cancel" | "retry"
)

@Serializable
data class PrivateUnlockRequest(
    val pin: String? = null,
    val reason: String = "mobile_vault",
)

@Serializable
data class PrivateUnlockResponse(
    @SerialName("private_session") val privateSession: String,
    @SerialName("expires_at") val expiresAt: String? = null,
    @SerialName("ttl_seconds") val ttlSeconds: Long = 300L,
)

@Serializable
data class DiagnosticsResponse(
    @SerialName("controller_status") val controllerStatus: String = "unknown",
    @SerialName("schema_version") val schemaVersion: Int = 0,
    @SerialName("uptime_seconds") val uptimeSeconds: Long = 0L,
    @SerialName("watchdog_active") val watchdogActive: Boolean = false,
    @SerialName("active_workers") val activeWorkers: Int = 0,
    @SerialName("pending_tasks") val pendingTasks: Int = 0,
    val details: Map<String, String> = emptyMap(),
)

@Serializable
data class MediaHealthResponse(
    @SerialName("total_files") val totalFiles: Int = 0,
    @SerialName("healthy_files") val healthyFiles: Int = 0,
    @SerialName("corrupt_files") val corruptFiles: Int = 0,
    @SerialName("missing_thumbnails") val missingThumbnails: Int = 0,
    @SerialName("duplicate_groups") val duplicateGroups: Int = 0,
)

@Serializable
data class TrashListResponse(
    val items: List<RemoteMediaItem> = emptyList(),
)

@Serializable
data class TrashMutationRequest(
    @SerialName("media_ids") val mediaIds: List<Long>,
)

@Serializable
data class TrashMutationResponse(
    val status: String = "ok",
    val affected: Int = 0,
)

@Serializable
data class ReportSummaryResponse(
    @SerialName("generated_at") val generatedAt: String = "",
    @SerialName("total_media") val totalMedia: Int = 0,
    @SerialName("total_people") val totalPeople: Int = 0,
    @SerialName("total_albums") val totalAlbums: Int = 0,
    @SerialName("storage_used_bytes") val storageUsedBytes: Long = 0L,
    @SerialName("summary_text") val summaryText: String = "",
)

@Serializable
data class ApkChannelReleaseDto(
    val channel: String = "stable",
    @SerialName("version_name") val versionName: String,
    @SerialName("version_code") val versionCode: Long,
    val sha256: String,
    @SerialName("size_bytes") val sizeBytes: Long = 0L,
    @SerialName("signing_cert_sha256") val signingCertSha256: String? = null,
    @SerialName("release_notes") val releaseNotes: String? = null,
    @SerialName("published_at") val publishedAt: String? = null,
)

@Serializable
data class ApkManifestResponse(
    val channel: String = "stable",
    val latest: ApkChannelReleaseDto? = null,
    val releases: List<ApkChannelReleaseDto> = emptyList(),
)

@Serializable
data class ApkUploadRequest(
    val channel: String,
    @SerialName("version_name") val versionName: String,
    @SerialName("version_code") val versionCode: Long,
    val sha256: String,
    @SerialName("release_notes") val releaseNotes: String = "",
)

@Serializable
data class V2pInspectRequest(
    @SerialName("media_id") val mediaId: Long? = null,
    @SerialName("video_path") val videoPath: String? = null,
)

@Serializable
data class V2pInspectResponse(
    @SerialName("video_rel_path") val videoRelPath: String = "",
    @SerialName("duration_sec") val durationSec: Double = 0.0,
    val width: Int = 0,
    val height: Int = 0,
    val fps: Double = 0.0,
    @SerialName("codec_name") val codecName: String = "",
    val rotation: Int = 0,
    @SerialName("is_vfr") val isVfr: Boolean = false,
    @SerialName("supported_modes") val supportedModes: List<String> = emptyList(),
)

@Serializable
data class V2pFramePreviewRequest(
    @SerialName("media_id") val mediaId: Long? = null,
    @SerialName("video_path") val videoPath: String? = null,
    @SerialName("timestamp_sec") val timestampSec: Double,
    @SerialName("output_format") val outputFormat: String = "jpg",
    @SerialName("jpeg_quality") val jpegQuality: Int = 85,
)

@Serializable
data class V2pFramePreviewResponse(
    @SerialName("video_rel_path") val videoRelPath: String = "",
    @SerialName("timestamp_sec") val timestampSec: Double = 0.0,
    @SerialName("frame_number") val frameNumber: Int = 0,
    @SerialName("output_format") val outputFormat: String = "jpg",
    @SerialName("output_size_bytes") val outputSizeBytes: Int = 0,
    @SerialName("preview_b64") val previewB64: String = "",
    @SerialName("preview_data_url") val previewDataUrl: String = "",
)

@Serializable
data class V2pExtractRequest(
    @SerialName("media_id") val mediaId: Long? = null,
    @SerialName("video_path") val videoPath: String? = null,
    val mode: String,
    @SerialName("interval_sec") val intervalSec: Double? = null,
    @SerialName("every_nth_frame") val everyNthFrame: Int? = null,
    @SerialName("fixed_count") val fixedCount: Int? = null,
    @SerialName("start_sec") val startSec: Double? = null,
    @SerialName("end_sec") val endSec: Double? = null,
    @SerialName("scene_threshold") val sceneThreshold: Double? = null,
    @SerialName("target_person") val targetPerson: String? = null,
    @SerialName("output_format") val outputFormat: String = "jpg",
    val quality: Int = 92,
    val async: Boolean = true,
)

@Serializable
data class V2pResultItemDto(
    val filename: String,
    @SerialName("rel_path") val relPath: String = "",
    @SerialName("media_id") val mediaId: Long? = null,
    @SerialName("timestamp_sec") val timestampSec: Double? = null,
    @SerialName("frame_number") val frameNumber: Int? = null,
    @SerialName("size_bytes") val sizeBytes: Int = 0,
    val width: Int = 0,
    val height: Int = 0,
    @SerialName("download_url") val downloadUrl: String = "",
)

@Serializable
data class V2pTaskDto(
    @SerialName("task_id") val taskId: String,
    @SerialName("video_path") val videoPath: String = "",
    val mode: String = "time_interval",
    val status: String = "Queued",
    @SerialName("total_work") val totalWork: Int = 0,
    @SerialName("completed_work") val completedWork: Int = 0,
    val error: String? = null,
    @SerialName("created_at") val createdAt: String? = null,
    @SerialName("completed_at") val completedAt: String? = null,
    val results: List<V2pResultItemDto> = emptyList(),
)

@Serializable
data class V2pTaskListResponse(
    val tasks: List<V2pTaskDto> = emptyList(),
)

@Serializable
data class V2pCancelResponse(
    val ok: Boolean = true,
    @SerialName("task_id") val taskId: String,
    val status: String = "Cancelled",
)
