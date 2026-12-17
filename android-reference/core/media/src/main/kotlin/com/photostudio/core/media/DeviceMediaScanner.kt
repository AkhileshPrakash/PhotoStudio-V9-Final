package com.photostudio.core.media

import android.annotation.SuppressLint
import android.content.ContentResolver
import android.content.ContentUris
import android.content.Context
import android.database.Cursor
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.Environment
import android.provider.DocumentsContract
import android.provider.MediaStore
import androidx.core.net.toUri
import com.photostudio.core.media.db.LocalMediaEntity
import com.photostudio.core.model.MediaSourceType
import dagger.hilt.android.qualifiers.ApplicationContext
import java.io.File
import java.security.MessageDigest
import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

@Singleton
class MediaStoreScanner @Inject constructor(
    @param:ApplicationContext private val context: Context,
) {
    private val contentResolver: ContentResolver
        get() = context.contentResolver

    suspend fun scanAllMediaStore(): List<LocalMediaEntity> = withContext(Dispatchers.IO) {
        if (!MediaPermissionHelper.hasAnyMediaReadAccess(context)) {
            return@withContext emptyList()
        }
        val images = scanCollection(
            collectionUri = MediaStore.Images.Media.EXTERNAL_CONTENT_URI,
            isVideoCollection = false,
        )
        val videos = scanCollection(
            collectionUri = MediaStore.Video.Media.EXTERNAL_CONTENT_URI,
            isVideoCollection = true,
        )
        (images + videos).sortedByDescending { it.dateTakenMs }
    }

    suspend fun scanSafTree(treeUriString: String): List<LocalMediaEntity> = withContext(Dispatchers.IO) {
        val treeUri = treeUriString.toUri()
        val rootDocId = runCatching { DocumentsContract.getTreeDocumentId(treeUri) }.getOrNull()
            ?: return@withContext emptyList()

        val rootName = rootDocId.substringAfterLast(':').substringAfterLast('/').ifBlank { "SAF Folder" }
        val results = mutableListOf<LocalMediaEntity>()
        val queue = ArrayDeque<Pair<String, String>>()
        queue.add(rootDocId to rootName)

        while (queue.isNotEmpty()) {
            val (parentDocId, currentRelativePath) = queue.removeFirst()
            val childrenUri = DocumentsContract.buildChildDocumentsUriUsingTree(treeUri, parentDocId)
            val projection = arrayOf(
                DocumentsContract.Document.COLUMN_DOCUMENT_ID,
                DocumentsContract.Document.COLUMN_DISPLAY_NAME,
                DocumentsContract.Document.COLUMN_MIME_TYPE,
                DocumentsContract.Document.COLUMN_LAST_MODIFIED,
                DocumentsContract.Document.COLUMN_SIZE,
            )

            runCatching {
                contentResolver.query(childrenUri, projection, null, null, null)?.use { cursor ->
                    val idIdx = cursor.getColumnIndex(DocumentsContract.Document.COLUMN_DOCUMENT_ID)
                    val nameIdx = cursor.getColumnIndex(DocumentsContract.Document.COLUMN_DISPLAY_NAME)
                    val mimeIdx = cursor.getColumnIndex(DocumentsContract.Document.COLUMN_MIME_TYPE)
                    val modIdx = cursor.getColumnIndex(DocumentsContract.Document.COLUMN_LAST_MODIFIED)
                    val sizeIdx = cursor.getColumnIndex(DocumentsContract.Document.COLUMN_SIZE)

                    while (cursor.moveToNext()) {
                        val docId = if (idIdx >= 0) cursor.getString(idIdx) else continue
                        val displayName = if (nameIdx >= 0) cursor.getString(nameIdx) ?: "file" else "file"
                        val mimeType = if (mimeIdx >= 0) cursor.getString(mimeIdx) ?: "*/*" else "*/*"
                        val modifiedMs = if (modIdx >= 0) cursor.getLong(modIdx) else System.currentTimeMillis()
                        val sizeBytes = if (sizeIdx >= 0) cursor.getLong(sizeIdx) else 0L

                        if (mimeType == DocumentsContract.Document.MIME_TYPE_DIR) {
                            queue.add(docId to "$currentRelativePath/$displayName")
                        } else if (mimeType.startsWith("image/") || mimeType.startsWith("video/")) {
                            val docUri = DocumentsContract.buildDocumentUriUsingTree(treeUri, docId)
                            val mediaType = classifyMediaType(mimeType, displayName)
                            results.add(
                                LocalMediaEntity(
                                    mediaStoreId = stableNegativeSafId(docUri.toString()),
                                    contentUri = docUri.toString(),
                                    displayName = displayName,
                                    mimeType = mimeType,
                                    mediaType = mediaType.name,
                                    sourceType = MediaSourceType.LOCAL.name,
                                    dateTakenMs = modifiedMs,
                                    dateModifiedMs = modifiedMs,
                                    sizeBytes = sizeBytes,
                                    width = 0,
                                    height = 0,
                                    durationMs = 0L,
                                    bucketId = "saf:${treeUriString.hashCode()}",
                                    bucketName = rootName,
                                    relativePath = currentRelativePath,
                                    isFavorite = false,
                                    isTrashed = false,
                                    sha256 = null,
                                    remoteId = null,
                                    isSafDocument = true,
                                    trashedEpochMs = null,
                                ),
                            )
                        }
                    }
                }
            }
        }
        results
    }

    @SuppressLint("InlinedApi")
    private fun scanCollection(
        collectionUri: Uri,
        isVideoCollection: Boolean,
    ): List<LocalMediaEntity> {
        val sdkInt = Build.VERSION.SDK_INT
        val projection = buildList {
            add(MediaStore.MediaColumns._ID)
            add(MediaStore.MediaColumns.DISPLAY_NAME)
            add(MediaStore.MediaColumns.MIME_TYPE)
            add(MediaStore.MediaColumns.DATE_TAKEN)
            add(MediaStore.MediaColumns.DATE_ADDED)
            add(MediaStore.MediaColumns.DATE_MODIFIED)
            add(MediaStore.MediaColumns.SIZE)
            add(MediaStore.MediaColumns.WIDTH)
            add(MediaStore.MediaColumns.HEIGHT)
            add(MediaStore.MediaColumns.BUCKET_ID)
            add(MediaStore.MediaColumns.BUCKET_DISPLAY_NAME)
            if (isVideoCollection) {
                add(MediaStore.Video.VideoColumns.DURATION)
            }
            if (sdkInt >= Build.VERSION_CODES.Q) {
                add(MediaStore.MediaColumns.RELATIVE_PATH)
                add(MediaStore.MediaColumns.IS_PENDING)
            } else {
                @Suppress("DEPRECATION")
                add(MediaStore.MediaColumns.DATA)
            }
            if (sdkInt >= Build.VERSION_CODES.R) {
                add(MediaStore.MediaColumns.IS_FAVORITE)
                add(MediaStore.MediaColumns.IS_TRASHED)
            }
        }.toTypedArray()

        val cursor = queryWithTrashSupport(collectionUri, projection, sdkInt) ?: return emptyList()
        val items = mutableListOf<LocalMediaEntity>()

        cursor.use { c ->
            val idCol = c.getColumnIndexOrThrow(MediaStore.MediaColumns._ID)
            val nameCol = c.getColumnIndex(MediaStore.MediaColumns.DISPLAY_NAME)
            val mimeCol = c.getColumnIndex(MediaStore.MediaColumns.MIME_TYPE)
            val takenCol = c.getColumnIndex(MediaStore.MediaColumns.DATE_TAKEN)
            val addedCol = c.getColumnIndex(MediaStore.MediaColumns.DATE_ADDED)
            val modCol = c.getColumnIndex(MediaStore.MediaColumns.DATE_MODIFIED)
            val sizeCol = c.getColumnIndex(MediaStore.MediaColumns.SIZE)
            val widthCol = c.getColumnIndex(MediaStore.MediaColumns.WIDTH)
            val heightCol = c.getColumnIndex(MediaStore.MediaColumns.HEIGHT)
            val bucketIdCol = c.getColumnIndex(MediaStore.MediaColumns.BUCKET_ID)
            val bucketNameCol = c.getColumnIndex(MediaStore.MediaColumns.BUCKET_DISPLAY_NAME)
            val durationCol = if (isVideoCollection) c.getColumnIndex(MediaStore.Video.VideoColumns.DURATION) else -1
            val relPathCol = if (sdkInt >= Build.VERSION_CODES.Q) c.getColumnIndex(MediaStore.MediaColumns.RELATIVE_PATH) else -1
            val pendingCol = if (sdkInt >= Build.VERSION_CODES.Q) c.getColumnIndex(MediaStore.MediaColumns.IS_PENDING) else -1
            @Suppress("DEPRECATION")
            val dataCol = if (sdkInt < Build.VERSION_CODES.Q) c.getColumnIndex(MediaStore.MediaColumns.DATA) else -1
            val favCol = if (sdkInt >= Build.VERSION_CODES.R) c.getColumnIndex(MediaStore.MediaColumns.IS_FAVORITE) else -1
            val trashCol = if (sdkInt >= Build.VERSION_CODES.R) c.getColumnIndex(MediaStore.MediaColumns.IS_TRASHED) else -1

            @Suppress("DEPRECATION")
            val externalRootPrefix = Environment.getExternalStorageDirectory().absolutePath.trimEnd('/') + "/"

            while (c.moveToNext()) {
                if (pendingCol >= 0 && c.getInt(pendingCol) == 1) {
                    continue
                }
                val id = c.getLong(idCol)
                val contentUri = ContentUris.withAppendedId(collectionUri, id).toString()
                val displayName = if (nameCol >= 0) c.getString(nameCol) ?: "media_$id" else "media_$id"
                val mimeType = if (mimeCol >= 0) {
                    c.getString(mimeCol) ?: if (isVideoCollection) "video/*" else "image/*"
                } else {
                    if (isVideoCollection) "video/*" else "image/*"
                }
                val dateAddedMs = if (addedCol >= 0) c.getLong(addedCol) * 1000L else 0L
                val dateModMs = if (modCol >= 0) c.getLong(modCol) * 1000L else dateAddedMs
                val rawDateTaken = if (takenCol >= 0) c.getLong(takenCol) else 0L
                val dateTakenMs = when {
                    rawDateTaken > 0L -> rawDateTaken
                    dateModMs > 0L -> dateModMs
                    else -> dateAddedMs
                }
                val sizeBytes = if (sizeCol >= 0) c.getLong(sizeCol) else 0L
                val width = if (widthCol >= 0) c.getInt(widthCol) else 0
                val height = if (heightCol >= 0) c.getInt(heightCol) else 0
                val durationMs = if (durationCol >= 0) c.getLong(durationCol) else 0L

                val legacyPath = if (dataCol >= 0) c.getString(dataCol) else null
                val relativePath = when {
                    relPathCol >= 0 -> c.getString(relPathCol)
                    !legacyPath.isNullOrBlank() -> {
                        val parent = File(legacyPath).parent.orEmpty()
                        if (parent.startsWith(externalRootPrefix)) {
                            parent.removePrefix(externalRootPrefix)
                        } else {
                            parent
                        }
                    }
                    else -> null
                }

                val bucketId = if (bucketIdCol >= 0) c.getString(bucketIdCol) else null
                val bucketName = if (bucketNameCol >= 0) {
                    c.getString(bucketNameCol)
                } else {
                    relativePath?.trimEnd('/')?.substringAfterLast('/')
                }

                val isFavorite = favCol >= 0 && c.getInt(favCol) == 1
                val isTrashed = trashCol >= 0 && c.getInt(trashCol) == 1
                val mediaType = classifyMediaType(mimeType, displayName)

                items.add(
                    LocalMediaEntity(
                        mediaStoreId = id,
                        contentUri = contentUri,
                        displayName = displayName,
                        mimeType = mimeType,
                        mediaType = mediaType.name,
                        sourceType = MediaSourceType.LOCAL.name,
                        dateTakenMs = dateTakenMs,
                        dateModifiedMs = dateModMs,
                        sizeBytes = sizeBytes,
                        width = width,
                        height = height,
                        durationMs = durationMs,
                        bucketId = bucketId,
                        bucketName = bucketName,
                        relativePath = relativePath,
                        isFavorite = isFavorite,
                        isTrashed = isTrashed,
                        sha256 = null,
                        remoteId = null,
                        isSafDocument = false,
                        trashedEpochMs = if (isTrashed) dateModMs else null,
                    ),
                )
            }
        }
        return items
    }

    @SuppressLint("InlinedApi")
    private fun queryWithTrashSupport(
        collectionUri: Uri,
        projection: Array<String>,
        sdkInt: Int,
    ): Cursor? {
        if (sdkInt >= Build.VERSION_CODES.R) {
            val args = Bundle().apply {
                putInt(MediaStore.QUERY_ARG_MATCH_TRASHED, MediaStore.MATCH_INCLUDE)
                putStringArray(
                    ContentResolver.QUERY_ARG_SORT_COLUMNS,
                    arrayOf(MediaStore.MediaColumns.DATE_MODIFIED),
                )
                putInt(
                    ContentResolver.QUERY_ARG_SORT_DIRECTION,
                    ContentResolver.QUERY_SORT_DIRECTION_DESCENDING,
                )
            }
            val cursor = runCatching {
                contentResolver.query(collectionUri, projection, args, null)
            }.getOrNull()
            if (cursor != null) return cursor
        }
        return runCatching {
            contentResolver.query(
                collectionUri,
                projection,
                null,
                null,
                "${MediaStore.MediaColumns.DATE_MODIFIED} DESC",
            )
        }.getOrNull()
    }

    companion object {
        fun stableNegativeSafId(uriString: String): Long {
            val digest = MessageDigest.getInstance("SHA-256").digest(uriString.toByteArray())
            var value = 0L
            for (i in 0 until 7) {
                value = (value shl 8) or (digest[i].toLong() and 0xFFL)
            }
            return -(value + 1_000_000L)
        }
    }
}
