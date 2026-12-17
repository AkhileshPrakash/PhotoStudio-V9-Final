package com.photostudio.core.model

import kotlinx.serialization.Serializable

@Serializable
enum class GallerySortOrder {
    DATE_TAKEN_DESC,
    DATE_TAKEN_ASC,
    DATE_MODIFIED_DESC,
    NAME_ASC,
    SIZE_DESC,
}

@Serializable
enum class MediaFilterKind {
    ALL,
    PHOTOS,
    VIDEOS,
    FAVORITES,
    RAW,
    GIFS,
}

@Serializable
enum class SmartAlbumType {
    RECENT_30_DAYS,
    SCREENSHOTS,
    CAMERA_VIDEOS,
    FAVOURITES,
    RAW_PRO,
    ANIMATED_GIFS,
    DOWNLOADS,
}

@Serializable
data class SmartAlbumSummary(
    val type: SmartAlbumType,
    val count: Int,
)

@Serializable
data class MediaFolderSummary(
    val bucketId: String,
    val name: String,
    val relativePath: String?,
    val itemCount: Int,
    val coverUri: String?,
    val totalBytes: Long,
    val isHidden: Boolean = false,
)

@Serializable
data class LogicalAlbum(
    val id: String,
    val name: String,
    val itemCount: Int,
    val coverUri: String?,
    val createdEpochMs: Long,
    val isPinned: Boolean,
    val isHidden: Boolean = false,
)

@Serializable
data class SafRootFolder(
    val treeUri: String,
    val displayName: String,
    val addedEpochMs: Long,
)

@Serializable
data class LocalStorageSummary(
    val deviceTotalBytes: Long,
    val deviceFreeBytes: Long,
    val photosBytes: Long,
    val photosCount: Int,
    val videosBytes: Long,
    val videosCount: Int,
    val trashBytes: Long,
    val trashCount: Int,
    val thumbnailCacheBytes: Long,
)

@Serializable
data class DuplicateMediaGroup(
    val sha256: String,
    val sizeBytes: Long,
    val items: List<MediaItem>,
)

@Serializable
data class MediaExifMetadata(
    val displayName: String,
    val mimeType: String,
    val sizeBytes: Long,
    val width: Int,
    val height: Int,
    val durationMs: Long,
    val dateTakenMs: Long,
    val dateModifiedMs: Long,
    val relativePath: String?,
    val cameraMake: String? = null,
    val cameraModel: String? = null,
    val aperture: String? = null,
    val exposureTime: String? = null,
    val iso: String? = null,
    val focalLength: String? = null,
    val latitude: Double? = null,
    val longitude: Double? = null,
)
