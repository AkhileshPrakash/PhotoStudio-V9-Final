package com.photostudio.core.media

import android.app.RecoverableSecurityException
import android.content.ContentResolver
import android.content.ContentValues
import android.content.Context
import android.content.IntentSender
import android.net.Uri
import android.os.Build
import android.os.Environment
import android.provider.DocumentsContract
import android.provider.MediaStore
import androidx.core.net.toUri
import com.photostudio.core.media.db.LocalMediaDao
import com.photostudio.core.media.db.LocalMediaEntity
import dagger.hilt.android.qualifiers.ApplicationContext
import java.io.File
import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

enum class PendingMediaOperation {
    FAVORITE,
    UNFAVORITE,
    TRASH,
    RESTORE,
    DELETE_PERMANENTLY,
    RENAME,
}

sealed interface MediaMutationResult {
    data class Success(val affectedCount: Int) : MediaMutationResult
    data class NeedsUserConfirmation(
        val intentSender: IntentSender,
        val operation: PendingMediaOperation,
        val targetIds: List<Long>,
        val pendingNewName: String? = null,
    ) : MediaMutationResult
    data class Error(val message: String) : MediaMutationResult
}

@Singleton
class LocalMediaActions @Inject constructor(
    @param:ApplicationContext private val context: Context,
    private val localMediaDao: LocalMediaDao,
) {
    private val resolver: ContentResolver
        get() = context.contentResolver

    suspend fun setFavorite(
        items: List<LocalMediaEntity>,
        favorite: Boolean,
    ): MediaMutationResult = withContext(Dispatchers.IO) {
        if (items.isEmpty()) return@withContext MediaMutationResult.Success(0)

        val safItems = items.filter { it.isSafDocument }
        safItems.forEach { localMediaDao.updateFavorite(it.mediaStoreId, favorite) }

        val mediaStoreItems = items.filterNot { it.isSafDocument }
        if (mediaStoreItems.isEmpty()) {
            return@withContext MediaMutationResult.Success(safItems.size)
        }

        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            val uris = mediaStoreItems.map { it.contentUri.toUri() }
            val pendingIntent = runCatching {
                MediaStore.createFavoriteRequest(resolver, uris, favorite)
            }.getOrNull()
            if (pendingIntent != null) {
                return@withContext MediaMutationResult.NeedsUserConfirmation(
                    intentSender = pendingIntent.intentSender,
                    operation = if (favorite) PendingMediaOperation.FAVORITE else PendingMediaOperation.UNFAVORITE,
                    targetIds = mediaStoreItems.map { it.mediaStoreId },
                )
            }
        }

        mediaStoreItems.forEach { localMediaDao.updateFavorite(it.mediaStoreId, favorite) }
        MediaMutationResult.Success(items.size)
    }

    suspend fun moveToTrash(items: List<LocalMediaEntity>): MediaMutationResult = withContext(Dispatchers.IO) {
        if (items.isEmpty()) return@withContext MediaMutationResult.Success(0)
        val now = System.currentTimeMillis()

        val safItems = items.filter { it.isSafDocument }
        safItems.forEach { localMediaDao.updateTrashed(it.mediaStoreId, isTrashed = true, trashedEpochMs = now) }

        val mediaStoreItems = items.filterNot { it.isSafDocument }
        if (mediaStoreItems.isEmpty()) {
            return@withContext MediaMutationResult.Success(safItems.size)
        }

        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            val uris = mediaStoreItems.map { it.contentUri.toUri() }
            val pendingIntent = runCatching {
                MediaStore.createTrashRequest(resolver, uris, true)
            }.getOrNull()
            if (pendingIntent != null) {
                return@withContext MediaMutationResult.NeedsUserConfirmation(
                    intentSender = pendingIntent.intentSender,
                    operation = PendingMediaOperation.TRASH,
                    targetIds = mediaStoreItems.map { it.mediaStoreId },
                )
            }
        }

        mediaStoreItems.forEach { localMediaDao.updateTrashed(it.mediaStoreId, isTrashed = true, trashedEpochMs = now) }
        MediaMutationResult.Success(items.size)
    }

    suspend fun restoreFromTrash(items: List<LocalMediaEntity>): MediaMutationResult = withContext(Dispatchers.IO) {
        if (items.isEmpty()) return@withContext MediaMutationResult.Success(0)

        val safItems = items.filter { it.isSafDocument }
        safItems.forEach { localMediaDao.updateTrashed(it.mediaStoreId, isTrashed = false, trashedEpochMs = null) }

        val mediaStoreItems = items.filterNot { it.isSafDocument }
        if (mediaStoreItems.isEmpty()) {
            return@withContext MediaMutationResult.Success(safItems.size)
        }

        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            val uris = mediaStoreItems.map { it.contentUri.toUri() }
            val pendingIntent = runCatching {
                MediaStore.createTrashRequest(resolver, uris, false)
            }.getOrNull()
            if (pendingIntent != null) {
                return@withContext MediaMutationResult.NeedsUserConfirmation(
                    intentSender = pendingIntent.intentSender,
                    operation = PendingMediaOperation.RESTORE,
                    targetIds = mediaStoreItems.map { it.mediaStoreId },
                )
            }
        }

        mediaStoreItems.forEach { localMediaDao.updateTrashed(it.mediaStoreId, isTrashed = false, trashedEpochMs = null) }
        MediaMutationResult.Success(items.size)
    }

    suspend fun deletePermanently(items: List<LocalMediaEntity>): MediaMutationResult = withContext(Dispatchers.IO) {
        if (items.isEmpty()) return@withContext MediaMutationResult.Success(0)

        val safItems = items.filter { it.isSafDocument }
        val deletedSafIds = mutableListOf<Long>()
        safItems.forEach { saf ->
            val ok = runCatching { DocumentsContract.deleteDocument(resolver, saf.contentUri.toUri()) }.getOrDefault(false)
            if (ok) deletedSafIds.add(saf.mediaStoreId)
        }
        if (deletedSafIds.isNotEmpty()) {
            localMediaDao.deleteByIds(deletedSafIds)
        }

        val mediaStoreItems = items.filterNot { it.isSafDocument }
        if (mediaStoreItems.isEmpty()) {
            return@withContext MediaMutationResult.Success(deletedSafIds.size)
        }

        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            val uris = mediaStoreItems.map { it.contentUri.toUri() }
            val pendingIntent = runCatching {
                MediaStore.createDeleteRequest(resolver, uris)
            }.getOrNull()
            if (pendingIntent != null) {
                return@withContext MediaMutationResult.NeedsUserConfirmation(
                    intentSender = pendingIntent.intentSender,
                    operation = PendingMediaOperation.DELETE_PERMANENTLY,
                    targetIds = mediaStoreItems.map { it.mediaStoreId },
                )
            }
        }

        val deletedIds = mutableListOf<Long>()
        for (entity in mediaStoreItems) {
            try {
                val count = resolver.delete(entity.contentUri.toUri(), null, null)
                if (count > 0) deletedIds.add(entity.mediaStoreId)
            } catch (sec: SecurityException) {
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q && sec is RecoverableSecurityException) {
                    if (deletedIds.isNotEmpty()) {
                        localMediaDao.deleteByIds(deletedIds)
                    }
                    return@withContext MediaMutationResult.NeedsUserConfirmation(
                        intentSender = sec.userAction.actionIntent.intentSender,
                        operation = PendingMediaOperation.DELETE_PERMANENTLY,
                        targetIds = listOf(entity.mediaStoreId),
                    )
                }
                return@withContext MediaMutationResult.Error(sec.message ?: "Delete permission denied")
            }
        }
        if (deletedIds.isNotEmpty()) {
            localMediaDao.deleteByIds(deletedIds)
        }
        MediaMutationResult.Success(deletedSafIds.size + deletedIds.size)
    }

    suspend fun renameMedia(
        item: LocalMediaEntity,
        newDisplayName: String,
    ): MediaMutationResult = withContext(Dispatchers.IO) {
        val sanitized = newDisplayName.trim()
        if (sanitized.isBlank()) {
            return@withContext MediaMutationResult.Error("File name cannot be empty")
        }

        val uri = item.contentUri.toUri()
        if (item.isSafDocument) {
            val newUri = runCatching { DocumentsContract.renameDocument(resolver, uri, sanitized) }.getOrNull()
                ?: return@withContext MediaMutationResult.Error("SAF rename failed")
            localMediaDao.updateDisplayNameAndUri(
                mediaStoreId = item.mediaStoreId,
                displayName = sanitized,
                contentUri = newUri.toString(),
                dateModifiedMs = System.currentTimeMillis(),
            )
            return@withContext MediaMutationResult.Success(1)
        }

        val values = ContentValues().apply {
            put(MediaStore.MediaColumns.DISPLAY_NAME, sanitized)
        }
        return@withContext try {
            val updated = resolver.update(uri, values, null, null)
            if (updated > 0) {
                localMediaDao.updateDisplayNameAndUri(
                    mediaStoreId = item.mediaStoreId,
                    displayName = sanitized,
                    contentUri = item.contentUri,
                    dateModifiedMs = System.currentTimeMillis(),
                )
                MediaMutationResult.Success(1)
            } else {
                MediaMutationResult.Error("MediaStore declined rename")
            }
        } catch (sec: SecurityException) {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q && sec is RecoverableSecurityException) {
                MediaMutationResult.NeedsUserConfirmation(
                    intentSender = sec.userAction.actionIntent.intentSender,
                    operation = PendingMediaOperation.RENAME,
                    targetIds = listOf(item.mediaStoreId),
                    pendingNewName = sanitized,
                )
            } else {
                MediaMutationResult.Error(sec.message ?: "Rename denied")
            }
        }
    }

    suspend fun copyOrMoveToFolder(
        items: List<LocalMediaEntity>,
        targetRelativePath: String,
        move: Boolean,
    ): MediaMutationResult = withContext(Dispatchers.IO) {
        if (items.isEmpty()) return@withContext MediaMutationResult.Success(0)
        val normalizedRelPath = targetRelativePath.trim().trim('/') + "/"
        var copiedCount = 0
        val copiedSourceItems = mutableListOf<LocalMediaEntity>()

        for (item in items) {
            val isVideo = item.mimeType.startsWith("video/")
            val collection = if (isVideo) {
                MediaStore.Video.Media.EXTERNAL_CONTENT_URI
            } else {
                MediaStore.Images.Media.EXTERNAL_CONTENT_URI
            }

            val values = ContentValues().apply {
                put(MediaStore.MediaColumns.DISPLAY_NAME, item.displayName)
                put(MediaStore.MediaColumns.MIME_TYPE, item.mimeType)
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                    put(MediaStore.MediaColumns.RELATIVE_PATH, normalizedRelPath)
                    put(MediaStore.MediaColumns.IS_PENDING, 1)
                } else {
                    @Suppress("DEPRECATION")
                    val rootDir = Environment.getExternalStorageDirectory()
                    val destDir = File(rootDir, normalizedRelPath).apply { mkdirs() }
                    val destFile = resolveUniqueFile(destDir, item.displayName)
                    @Suppress("DEPRECATION")
                    put(MediaStore.MediaColumns.DATA, destFile.absolutePath)
                }
            }

            val destUri: Uri = resolver.insert(collection, values) ?: continue

            val copySuccess = runCatching {
                resolver.openInputStream(item.contentUri.toUri())?.use { input ->
                    resolver.openOutputStream(destUri)?.use { output ->
                        input.copyTo(output)
                    }
                } != null
            }.getOrDefault(false)

            if (copySuccess) {
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                    val finishValues = ContentValues().apply {
                        put(MediaStore.MediaColumns.IS_PENDING, 0)
                    }
                    resolver.update(destUri, finishValues, null, null)
                }
                copiedCount++
                copiedSourceItems.add(item)
            } else {
                runCatching { resolver.delete(destUri, null, null) }
            }
        }

        if (move && copiedSourceItems.isNotEmpty()) {
            return@withContext deletePermanently(copiedSourceItems)
        }
        MediaMutationResult.Success(copiedCount)
    }

    suspend fun applyConfirmedOperation(
        operation: PendingMediaOperation,
        targetIds: List<Long>,
        pendingNewName: String? = null,
    ) = withContext(Dispatchers.IO) {
        val now = System.currentTimeMillis()
        when (operation) {
            PendingMediaOperation.FAVORITE -> targetIds.forEach { localMediaDao.updateFavorite(it, true) }
            PendingMediaOperation.UNFAVORITE -> targetIds.forEach { localMediaDao.updateFavorite(it, false) }
            PendingMediaOperation.TRASH -> targetIds.forEach { localMediaDao.updateTrashed(it, true, now) }
            PendingMediaOperation.RESTORE -> targetIds.forEach { localMediaDao.updateTrashed(it, false, null) }
            PendingMediaOperation.DELETE_PERMANENTLY -> localMediaDao.deleteByIds(targetIds)
            PendingMediaOperation.RENAME -> {
                if (targetIds.size == 1 && !pendingNewName.isNullOrBlank()) {
                    val existing = localMediaDao.getById(targetIds.first())
                    if (existing != null) {
                        val values = ContentValues().apply {
                            put(MediaStore.MediaColumns.DISPLAY_NAME, pendingNewName)
                        }
                        runCatching {
                            resolver.update(existing.contentUri.toUri(), values, null, null)
                        }
                        localMediaDao.updateDisplayNameAndUri(
                            mediaStoreId = existing.mediaStoreId,
                            displayName = pendingNewName,
                            contentUri = existing.contentUri,
                            dateModifiedMs = now,
                        )
                    }
                }
            }
        }
    }

    private fun resolveUniqueFile(dir: File, displayName: String): File {
        var candidate = File(dir, displayName)
        if (!candidate.exists()) return candidate
        val base = displayName.substringBeforeLast('.')
        val ext = displayName.substringAfterLast('.', "")
        var counter = 1
        while (candidate.exists()) {
            val nextName = if (ext.isNotEmpty()) "${base}_$counter.$ext" else "${base}_$counter"
            candidate = File(dir, nextName)
            counter++
        }
        return candidate
    }
}
