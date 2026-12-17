package com.photostudio.core.media

import androidx.sqlite.db.SimpleSQLiteQuery
import com.photostudio.core.media.db.FolderSummaryRow
import com.photostudio.core.media.db.LocalMediaEntity
import com.photostudio.core.media.db.LogicalAlbumRow
import com.photostudio.core.media.db.SafFolderEntity
import com.photostudio.core.model.GallerySortOrder
import com.photostudio.core.model.LogicalAlbum
import com.photostudio.core.model.MediaFilterKind
import com.photostudio.core.model.MediaFolderSummary
import com.photostudio.core.model.MediaItem
import com.photostudio.core.model.MediaSourceType
import com.photostudio.core.model.MediaType
import com.photostudio.core.model.SafRootFolder
import java.util.Locale

private val RAW_EXTENSIONS = setOf(
    "dng", "nef", "cr2", "cr3", "arw", "raf", "orf", "rw2", "pef", "srw",
)

fun classifyMediaType(mimeType: String, displayName: String): MediaType {
    val lowerMime = mimeType.lowercase(Locale.ROOT)
    val ext = displayName.substringAfterLast('.', "").lowercase(Locale.ROOT)
    return when {
        lowerMime.startsWith("video/") -> MediaType.VIDEO
        lowerMime == "image/gif" || ext == "gif" -> MediaType.GIF
        lowerMime == "image/x-adobe-dng" || ext in RAW_EXTENSIONS -> MediaType.RAW
        displayName.contains(".MP.", ignoreCase = false) ||
            displayName.startsWith("MVIMG_", ignoreCase = true) -> MediaType.MOTION_PHOTO
        else -> MediaType.IMAGE
    }
}

fun LocalMediaEntity.toDomain(): MediaItem = MediaItem(
    id = mediaStoreId.toString(),
    contentUri = contentUri,
    displayName = displayName,
    mimeType = mimeType,
    mediaType = runCatching { MediaType.valueOf(mediaType) }.getOrDefault(MediaType.IMAGE),
    sourceType = runCatching { MediaSourceType.valueOf(sourceType) }.getOrDefault(MediaSourceType.LOCAL),
    dateTakenMs = dateTakenMs,
    dateModifiedMs = dateModifiedMs,
    sizeBytes = sizeBytes,
    width = width,
    height = height,
    durationMs = durationMs,
    bucketId = bucketId,
    bucketName = bucketName,
    relativePath = relativePath,
    isFavorite = isFavorite,
    isTrashed = isTrashed,
    isHidden = isHidden,
    sha256 = sha256,
    remoteId = remoteId,
)

fun FolderSummaryRow.toDomain(hiddenBucketIds: Set<String> = emptySet()): MediaFolderSummary = MediaFolderSummary(
    bucketId = bucketId,
    name = bucketName,
    relativePath = relativePath,
    itemCount = itemCount,
    coverUri = coverUri,
    totalBytes = totalBytes,
    isHidden = hiddenBucketIds.contains(bucketId),
)

fun LogicalAlbumRow.toDomain(): LogicalAlbum = LogicalAlbum(
    id = id,
    name = name,
    itemCount = itemCount,
    coverUri = coverUri,
    createdEpochMs = createdEpochMs,
    isPinned = isPinned,
    isHidden = isHidden,
)

fun SafFolderEntity.toDomain(): SafRootFolder = SafRootFolder(
    treeUri = treeUri,
    displayName = displayName,
    addedEpochMs = addedEpochMs,
)

fun buildFilteredMediaQuery(
    filterKind: MediaFilterKind,
    sortOrder: GallerySortOrder,
    searchQuery: String,
    bucketId: String?,
    includeHidden: Boolean = false,
): SimpleSQLiteQuery {
    val whereClauses = mutableListOf("isTrashed = 0")
    val args = mutableListOf<Any>()

    if (!includeHidden && bucketId.isNullOrBlank()) {
        whereClauses.add("isHidden = 0")
        whereClauses.add("COALESCE(bucketId, 'unknown') NOT IN (SELECT bucketId FROM hidden_buckets)")
    } else if (!includeHidden) {
        whereClauses.add("isHidden = 0")
    }

    when (filterKind) {
        MediaFilterKind.ALL -> Unit
        MediaFilterKind.PHOTOS -> whereClauses.add("mediaType != 'VIDEO'")
        MediaFilterKind.VIDEOS -> whereClauses.add("mediaType = 'VIDEO'")
        MediaFilterKind.FAVORITES -> whereClauses.add("isFavorite = 1")
        MediaFilterKind.RAW -> whereClauses.add("mediaType = 'RAW'")
        MediaFilterKind.GIFS -> whereClauses.add("mediaType = 'GIF'")
    }

    if (!bucketId.isNullOrBlank()) {
        whereClauses.add("COALESCE(bucketId, 'unknown') = ?")
        args.add(bucketId)
    }

    val trimmedQuery = searchQuery.trim()
    if (trimmedQuery.isNotEmpty()) {
        val pattern = "%$trimmedQuery%"
        whereClauses.add("(displayName LIKE ? OR COALESCE(bucketName, '') LIKE ? OR COALESCE(relativePath, '') LIKE ?)")
        args.add(pattern)
        args.add(pattern)
        args.add(pattern)
    }

    val orderByClause = when (sortOrder) {
        GallerySortOrder.DATE_TAKEN_DESC -> "dateTakenMs DESC, mediaStoreId DESC"
        GallerySortOrder.DATE_TAKEN_ASC -> "dateTakenMs ASC, mediaStoreId ASC"
        GallerySortOrder.DATE_MODIFIED_DESC -> "dateModifiedMs DESC, mediaStoreId DESC"
        GallerySortOrder.NAME_ASC -> "displayName COLLATE NOCASE ASC, mediaStoreId DESC"
        GallerySortOrder.SIZE_DESC -> "sizeBytes DESC, mediaStoreId DESC"
    }

    val sql = "SELECT * FROM local_media WHERE ${whereClauses.joinToString(" AND ")} ORDER BY $orderByClause"
    return SimpleSQLiteQuery(sql, args.toTypedArray())
}
