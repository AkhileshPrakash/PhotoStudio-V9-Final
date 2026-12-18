package com.photostudio.core.media

import android.content.Context
import androidx.core.net.toUri
import androidx.exifinterface.media.ExifInterface
import com.photostudio.core.model.MediaExifMetadata
import com.photostudio.core.model.MediaItem
import com.photostudio.core.model.MediaType
import dagger.hilt.android.qualifiers.ApplicationContext
import java.util.Locale
import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

@Singleton
class ExifMetadataReader @Inject constructor(
    @param:ApplicationContext private val context: Context,
) {
    suspend fun read(item: MediaItem): MediaExifMetadata = withContext(Dispatchers.IO) {
        if (item.mediaType == MediaType.VIDEO) {
            return@withContext MediaExifMetadata(
                displayName = item.displayName,
                mimeType = item.mimeType,
                sizeBytes = item.sizeBytes,
                width = item.width,
                height = item.height,
                durationMs = item.durationMs,
                dateTakenMs = item.dateTakenMs,
                dateModifiedMs = item.dateModifiedMs,
                relativePath = item.relativePath,
            )
        }

        val parsed = runCatching {
            context.contentResolver.openInputStream(item.contentUri.toUri())?.use { stream ->
                val exif = ExifInterface(stream)
                val latLong = exif.latLong
                val fNumber = exif.getAttribute(ExifInterface.TAG_F_NUMBER)?.let { "f/$it" }
                val exposure = exif.getAttribute(ExifInterface.TAG_EXPOSURE_TIME)?.let { raw ->
                    val seconds = raw.toDoubleOrNull()
                    if (seconds != null && seconds > 0.0 && seconds < 1.0) {
                        "1/${(1.0 / seconds).toInt()}s"
                    } else {
                        "${raw}s"
                    }
                }
                val iso = exif.getAttribute(ExifInterface.TAG_PHOTOGRAPHIC_SENSITIVITY)?.let { "ISO $it" }
                val focal = exif.getAttributeDouble(ExifInterface.TAG_FOCAL_LENGTH, -1.0)
                    .takeIf { it > 0.0 }
                    ?.let { String.format(Locale.US, "%.1f mm", it) }

                val imgW = exif.getAttributeInt(ExifInterface.TAG_IMAGE_WIDTH, item.width).takeIf { it > 0 } ?: item.width
                val imgH = exif.getAttributeInt(ExifInterface.TAG_IMAGE_LENGTH, item.height).takeIf { it > 0 } ?: item.height

                MediaExifMetadata(
                    displayName = item.displayName,
                    mimeType = item.mimeType,
                    sizeBytes = item.sizeBytes,
                    width = imgW,
                    height = imgH,
                    durationMs = item.durationMs,
                    dateTakenMs = item.dateTakenMs,
                    dateModifiedMs = item.dateModifiedMs,
                    relativePath = item.relativePath,
                    cameraMake = exif.getAttribute(ExifInterface.TAG_MAKE)?.trim(),
                    cameraModel = exif.getAttribute(ExifInterface.TAG_MODEL)?.trim(),
                    aperture = fNumber,
                    exposureTime = exposure,
                    iso = iso,
                    focalLength = focal,
                    latitude = latLong?.getOrNull(0),
                    longitude = latLong?.getOrNull(1),
                )
            }
        }.getOrNull()

        parsed ?: MediaExifMetadata(
            displayName = item.displayName,
            mimeType = item.mimeType,
            sizeBytes = item.sizeBytes,
            width = item.width,
            height = item.height,
            durationMs = item.durationMs,
            dateTakenMs = item.dateTakenMs,
            dateModifiedMs = item.dateModifiedMs,
            relativePath = item.relativePath,
        )
    }
}
