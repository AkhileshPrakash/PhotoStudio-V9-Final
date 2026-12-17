package com.photostudio.core.model

import kotlinx.serialization.Serializable

@Serializable
enum class MediaType {
    IMAGE,
    VIDEO,
    RAW,
    GIF,
    MOTION_PHOTO,
}

@Serializable
enum class MediaSourceType {
    LOCAL,
    REMOTE,
    SYNCED,
    PENDING_UPLOAD,
    DOWNLOADED,
    PRIVATE_VAULT,
}

@Serializable
data class MediaItem(
    val id: String,
    val contentUri: String,
    val displayName: String,
    val mimeType: String,
    val mediaType: MediaType,
    val sourceType: MediaSourceType,
    val dateTakenMs: Long,
    val dateModifiedMs: Long,
    val sizeBytes: Long,
    val width: Int = 0,
    val height: Int = 0,
    val durationMs: Long = 0L,
    val bucketId: String? = null,
    val bucketName: String? = null,
    val relativePath: String? = null,
    val isFavorite: Boolean = false,
    val isTrashed: Boolean = false,
    val isHidden: Boolean = false,
    val sha256: String? = null,
    val remoteId: String? = null,
)

@Serializable
data class Album(
    val id: String,
    val name: String,
    val coverUri: String? = null,
    val itemCount: Int = 0,
    val isLogical: Boolean = false,
    val isPinned: Boolean = false,
    val isHidden: Boolean = false,
    val relativePath: String? = null,
)
