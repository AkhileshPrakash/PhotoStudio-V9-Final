package com.photostudio.gallery.ui.gallery

import android.content.Context
import android.net.Uri
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import androidx.paging.PagingData
import androidx.paging.cachedIn
import androidx.paging.insertSeparators
import androidx.paging.map
import androidx.glance.appwidget.updateAll
import coil3.SingletonImageLoader
import com.photostudio.core.media.GalleryRepository
import com.photostudio.core.media.MediaMutationResult
import com.photostudio.core.media.MediaPermissionHelper
import com.photostudio.core.model.DuplicateMediaGroup
import com.photostudio.core.model.GallerySortOrder
import com.photostudio.core.model.LocalStorageSummary
import com.photostudio.core.model.LogicalAlbum
import com.photostudio.core.model.MediaExifMetadata
import com.photostudio.core.model.MediaFilterKind
import com.photostudio.core.model.MediaFolderSummary
import com.photostudio.core.model.MediaItem
import com.photostudio.core.model.SafRootFolder
import com.photostudio.core.model.SmartAlbumSummary
import com.photostudio.core.model.SmartAlbumType
import com.photostudio.core.model.TimelineGroupingMode
import com.photostudio.core.security.AppPreferences
import com.photostudio.core.security.AppPreferencesRepository
import com.photostudio.gallery.widget.PhotoStudioGlanceWidget
import dagger.hilt.android.lifecycle.HiltViewModel
import dagger.hilt.android.qualifiers.ApplicationContext
import java.time.Instant
import java.time.LocalDate
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.util.Locale
import javax.inject.Inject
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.flatMapLatest
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

sealed interface TimelineUiEntry {
    data class DateHeader(
        val key: String,
        val epochDay: Long,
        val dateTakenMs: Long,
    ) : TimelineUiEntry

    data class Media(val item: MediaItem) : TimelineUiEntry
}

data class GalleryFilterQuery(
    val filterKind: MediaFilterKind = MediaFilterKind.ALL,
    val sortOrder: GallerySortOrder = GallerySortOrder.DATE_TAKEN_DESC,
    val searchQuery: String = "",
    val bucketId: String? = null,
)

data class GalleryUiState(
    val filterQuery: GalleryFilterQuery = GalleryFilterQuery(),
    val activeBucketName: String? = null,
    val activeLogicalAlbum: LogicalAlbum? = null,
    val activeSmartAlbumType: SmartAlbumType? = null,
    val smartAlbums: List<SmartAlbumSummary> = emptyList(),
    val smartAlbumItems: List<MediaItem> = emptyList(),
    val locatedItems: List<Pair<MediaItem, Pair<Double, Double>>> = emptyList(),
    val storageSummary: LocalStorageSummary? = null,
    val duplicateGroups: List<DuplicateMediaGroup> = emptyList(),
    val isScanningDuplicates: Boolean = false,
    val selectedIds: Set<Long> = emptySet(),
    val isScanning: Boolean = false,
    val hasAnyMediaPermission: Boolean = false,
    val hasPartialAccessOnly: Boolean = false,
    val pendingConfirmation: MediaMutationResult.NeedsUserConfirmation? = null,
    val activeExifMetadata: MediaExifMetadata? = null,
    val snackbarMessage: String? = null,
)

@OptIn(ExperimentalCoroutinesApi::class)
@HiltViewModel
class GalleryViewModel @Inject constructor(
    @param:ApplicationContext private val context: Context,
    private val galleryRepository: GalleryRepository,
    private val preferencesRepository: AppPreferencesRepository,
) : ViewModel() {

    private val queryState = MutableStateFlow(GalleryFilterQuery())
    private val logicalAlbumIdState = MutableStateFlow<String?>(null)
    private val _uiState = MutableStateFlow(
        GalleryUiState(
            hasAnyMediaPermission = MediaPermissionHelper.hasAnyMediaReadAccess(context),
            hasPartialAccessOnly = MediaPermissionHelper.hasPartialMediaAccessOnly(context),
        ),
    )
    val uiState: StateFlow<GalleryUiState> = _uiState.asStateFlow()

    val preferences: StateFlow<AppPreferences> = preferencesRepository.preferences.stateIn(
        scope = viewModelScope,
        started = SharingStarted.WhileSubscribed(5_000),
        initialValue = AppPreferences(),
    )

    private val showHiddenFlow = preferencesRepository.preferences
        .map { it.showHiddenAlbums }
        .distinctUntilChanged()

    private val timelineGroupingFlow = preferencesRepository.preferences
        .map { it.timelineGrouping }
        .distinctUntilChanged()

    val pagedTimelineEntries: Flow<PagingData<TimelineUiEntry>> = combine(
        queryState,
        showHiddenFlow,
        timelineGroupingFlow,
    ) { query, includeHidden, grouping ->
        Triple(query, includeHidden, grouping)
    }
        .flatMapLatest { (query, includeHidden, grouping) ->
            galleryRepository.pagedMedia(
                filterKind = query.filterKind,
                sortOrder = query.sortOrder,
                searchQuery = query.searchQuery,
                bucketId = query.bucketId,
                includeHidden = includeHidden,
            ).map { pagingData ->
                val zone = ZoneId.systemDefault()
                pagingData
                    .map { item ->
                        val date = Instant.ofEpochMilli(item.dateTakenMs)
                            .atZone(zone)
                            .toLocalDate()
                        val epochDay = date.toEpochDay()
                        val groupBucket = when (grouping) {
                            TimelineGroupingMode.DAY -> epochDay
                            TimelineGroupingMode.MONTH -> date.year * 100L + date.monthValue
                            TimelineGroupingMode.YEAR -> date.year.toLong()
                        }
                        Triple(groupBucket, epochDay, item)
                    }
                    .insertSeparators { before, after ->
                        if (after == null) return@insertSeparators null
                        if (before == null || before.first != after.first) {
                            TimelineUiEntry.DateHeader(
                                key = "header_${grouping.name}_${after.first}_${after.third.id}",
                                epochDay = after.second,
                                dateTakenMs = after.third.dateTakenMs,
                            )
                        } else {
                            null
                        }
                    }
                    .map { entry ->
                        when (entry) {
                            is TimelineUiEntry.DateHeader -> entry
                            is Triple<*, *, *> -> TimelineUiEntry.Media(entry.third as MediaItem)
                            else -> error("Unexpected separator type")
                        }
                    }
            }
        }
        .cachedIn(viewModelScope)

    val pagedLogicalAlbumMedia: Flow<PagingData<MediaItem>> = logicalAlbumIdState
        .flatMapLatest { albumId ->
            if (albumId.isNullOrBlank()) {
                kotlinx.coroutines.flow.flowOf(PagingData.empty())
            } else {
                galleryRepository.pagedLogicalAlbumMedia(albumId)
            }
        }
        .cachedIn(viewModelScope)

    val viewerMediaList: StateFlow<List<MediaItem>> = combine(queryState, showHiddenFlow) { query, includeHidden ->
        query to includeHidden
    }
        .flatMapLatest { (query, includeHidden) ->
            galleryRepository.observeMediaList(
                filterKind = query.filterKind,
                sortOrder = query.sortOrder,
                searchQuery = query.searchQuery,
                bucketId = query.bucketId,
                includeHidden = includeHidden,
            )
        }
        .stateIn(
            scope = viewModelScope,
            started = SharingStarted.WhileSubscribed(5_000),
            initialValue = emptyList(),
        )

    val buckets: StateFlow<List<MediaFolderSummary>> = galleryRepository.observeBuckets()
        .stateIn(viewModelScope, SharingStarted.WhileSubscribed(5_000), emptyList())

    val logicalAlbums: StateFlow<List<LogicalAlbum>> = galleryRepository.observeLogicalAlbums()
        .stateIn(viewModelScope, SharingStarted.WhileSubscribed(5_000), emptyList())

    val safFolders: StateFlow<List<SafRootFolder>> = galleryRepository.observeSafFolders()
        .stateIn(viewModelScope, SharingStarted.WhileSubscribed(5_000), emptyList())

    val trashedItems: StateFlow<List<MediaItem>> = galleryRepository.observeTrashed()
        .stateIn(viewModelScope, SharingStarted.WhileSubscribed(5_000), emptyList())

    val activeCount: StateFlow<Int> = galleryRepository.observeActiveCount()
        .stateIn(viewModelScope, SharingStarted.WhileSubscribed(5_000), 0)

    val trashCount: StateFlow<Int> = galleryRepository.observeTrashCount()
        .stateIn(viewModelScope, SharingStarted.WhileSubscribed(5_000), 0)

    init {
        refreshPermissionsAndSync()
    }

    fun refreshPermissionsAndSync() {
        val hasAny = MediaPermissionHelper.hasAnyMediaReadAccess(context)
        val isPartial = MediaPermissionHelper.hasPartialMediaAccessOnly(context)
        _uiState.update {
            it.copy(
                hasAnyMediaPermission = hasAny,
                hasPartialAccessOnly = isPartial,
            )
        }
        if (hasAny) {
            refreshMediaCatalog()
        }
    }

    fun refreshMediaCatalog() {
        viewModelScope.launch {
            _uiState.update { it.copy(isScanning = true) }
            runCatching {
                galleryRepository.syncLocalCatalog()
                val includeHidden = preferences.value.showHiddenAlbums
                val smart = galleryRepository.getSmartAlbumSummaries(includeHidden = includeHidden)
                val storage = galleryRepository.getLocalStorageSummary(context.cacheDir.resolve("coil_media_cache"))
                _uiState.update { it.copy(smartAlbums = smart, storageSummary = storage) }
                runCatching { PhotoStudioGlanceWidget().updateAll(context) }
            }.onFailure { err ->
                _uiState.update { it.copy(snackbarMessage = err.message ?: "Scan failed") }
            }
            _uiState.update { it.copy(isScanning = false) }
        }
    }

    fun openSmartAlbum(type: SmartAlbumType) {
        viewModelScope.launch {
            val items = galleryRepository.getSmartAlbumItems(
                type = type,
                includeHidden = preferences.value.showHiddenAlbums,
            )
            _uiState.update {
                it.copy(
                    activeSmartAlbumType = type,
                    smartAlbumItems = items,
                    selectedIds = emptySet(),
                )
            }
        }
    }

    fun closeSmartAlbum() {
        _uiState.update {
            it.copy(
                activeSmartAlbumType = null,
                smartAlbumItems = emptyList(),
                selectedIds = emptySet(),
            )
        }
    }

    fun loadLocationTaggedItems() {
        viewModelScope.launch {
            val items = galleryRepository.getLocationTaggedItems()
            _uiState.update { it.copy(locatedItems = items) }
        }
    }

    fun setFilter(kind: MediaFilterKind) {
        queryState.update { it.copy(filterKind = kind) }
        _uiState.update { it.copy(filterQuery = queryState.value) }
    }

    fun setSortOrder(order: GallerySortOrder) {
        queryState.update { it.copy(sortOrder = order) }
        _uiState.update { it.copy(filterQuery = queryState.value) }
    }

    fun setSearchQuery(query: String) {
        queryState.update { it.copy(searchQuery = query) }
        _uiState.update { it.copy(filterQuery = queryState.value) }
    }

    fun openBucket(bucketId: String, bucketName: String) {
        queryState.update { it.copy(bucketId = bucketId) }
        _uiState.update {
            it.copy(
                filterQuery = queryState.value,
                activeBucketName = bucketName,
                selectedIds = emptySet(),
            )
        }
    }

    fun closeBucket() {
        queryState.update { it.copy(bucketId = null) }
        _uiState.update {
            it.copy(
                filterQuery = queryState.value,
                activeBucketName = null,
                selectedIds = emptySet(),
            )
        }
    }

    fun openLogicalAlbum(album: LogicalAlbum) {
        logicalAlbumIdState.value = album.id
        _uiState.update { it.copy(activeLogicalAlbum = album, selectedIds = emptySet()) }
    }

    fun closeLogicalAlbum() {
        logicalAlbumIdState.value = null
        _uiState.update { it.copy(activeLogicalAlbum = null, selectedIds = emptySet()) }
    }

    fun toggleSelection(mediaId: Long) {
        _uiState.update { state ->
            val updated = state.selectedIds.toMutableSet()
            if (!updated.add(mediaId)) {
                updated.remove(mediaId)
            }
            state.copy(selectedIds = updated)
        }
    }

    fun clearSelection() {
        _uiState.update { it.copy(selectedIds = emptySet()) }
    }

    fun selectAllVisible() {
        val visible = if (_uiState.value.activeSmartAlbumType != null) {
            _uiState.value.smartAlbumItems
        } else {
            viewerMediaList.value
        }
        val ids = visible.mapNotNull { it.id.toLongOrNull() }.toSet()
        _uiState.update { it.copy(selectedIds = ids) }
    }

    fun setShowHiddenAlbums(show: Boolean) {
        viewModelScope.launch {
            preferencesRepository.setShowHiddenAlbums(show)
            val smart = galleryRepository.getSmartAlbumSummaries(includeHidden = show)
            _uiState.update { it.copy(smartAlbums = smart) }
        }
    }

    fun toggleBucketHidden(bucket: MediaFolderSummary) {
        viewModelScope.launch {
            val nextHidden = !bucket.isHidden
            galleryRepository.setBucketHidden(bucket.bucketId, bucket.name, nextHidden)
            val smart = galleryRepository.getSmartAlbumSummaries(includeHidden = preferences.value.showHiddenAlbums)
            _uiState.update {
                it.copy(
                    smartAlbums = smart,
                    snackbarMessage = if (nextHidden) {
                        "Hidden folder \"${bucket.name}\""
                    } else {
                        "Unhidden folder \"${bucket.name}\""
                    },
                )
            }
        }
    }

    fun toggleLogicalAlbumHidden(album: LogicalAlbum) {
        viewModelScope.launch {
            val nextHidden = !album.isHidden
            galleryRepository.setLogicalAlbumHidden(album.id, nextHidden)
            _uiState.update {
                it.copy(
                    snackbarMessage = if (nextHidden) {
                        "Hidden album \"${album.name}\""
                    } else {
                        "Unhidden album \"${album.name}\""
                    },
                )
            }
        }
    }

    fun hideSelectedMedia() {
        val ids = _uiState.value.selectedIds.toList()
        if (ids.isEmpty()) return
        viewModelScope.launch {
            galleryRepository.setMediaHidden(ids, true)
            _uiState.update {
                it.copy(
                    selectedIds = emptySet(),
                    snackbarMessage = "Hidden ${ids.size} item(s). Enable \"Show Hidden\" in Albums to view.",
                )
            }
        }
    }

    fun refreshStorageSummary() {
        viewModelScope.launch {
            val summary = galleryRepository.getLocalStorageSummary(context.cacheDir.resolve("coil_media_cache"))
            _uiState.update { it.copy(storageSummary = summary) }
        }
    }

    fun scanLocalDuplicates() {
        viewModelScope.launch {
            _uiState.update { it.copy(isScanningDuplicates = true) }
            val groups = runCatching { galleryRepository.findLocalDuplicates() }.getOrDefault(emptyList())
            _uiState.update {
                it.copy(
                    duplicateGroups = groups,
                    isScanningDuplicates = false,
                    snackbarMessage = if (groups.isEmpty()) {
                        "No duplicate local media files found."
                    } else {
                        "Found ${groups.size} duplicate group(s)."
                    },
                )
            }
        }
    }

    fun clearThumbnailCache() {
        viewModelScope.launch {
            runCatching {
                val loader = SingletonImageLoader.get(context)
                loader.memoryCache?.clear()
                loader.diskCache?.clear()
            }
            val summary = galleryRepository.getLocalStorageSummary(context.cacheDir.resolve("coil_media_cache"))
            _uiState.update {
                it.copy(
                    storageSummary = summary,
                    snackbarMessage = "Thumbnail cache cleared.",
                )
            }
        }
    }

    fun setGridColumns(columns: Int) {
        viewModelScope.launch {
            preferencesRepository.setGalleryColumnCount(columns)
        }
    }

    fun setTrashRetentionDays(days: Int) {
        viewModelScope.launch {
            preferencesRepository.setTrashRetentionDays(days)
        }
    }

    fun purgeExpiredTrash() {
        viewModelScope.launch {
            val days = preferences.value.trashRetentionDays
            handleMutationResult(
                galleryRepository.purgeExpiredLocalTrash(days),
                successMessage = "Purged expired trash older than $days days",
            )
        }
    }

    fun addSafFolder(uri: Uri) {
        viewModelScope.launch {
            val added = galleryRepository.addSafFolder(uri)
            _uiState.update {
                it.copy(snackbarMessage = if (added) "Folder linked" else "Unable to read selected folder")
            }
        }
    }

    fun removeSafFolder(treeUri: String) {
        viewModelScope.launch {
            galleryRepository.removeSafFolder(treeUri)
            _uiState.update { it.copy(snackbarMessage = "Folder unlinked") }
        }
    }

    fun createLogicalAlbum(name: String) {
        if (name.isBlank()) return
        viewModelScope.launch {
            galleryRepository.createLogicalAlbum(name)
            _uiState.update { it.copy(snackbarMessage = "Album \"$name\" created") }
        }
    }

    fun togglePinAlbum(album: LogicalAlbum) {
        viewModelScope.launch {
            galleryRepository.togglePinLogicalAlbum(album.id, !album.isPinned)
        }
    }

    fun deleteLogicalAlbum(albumId: String) {
        viewModelScope.launch {
            galleryRepository.deleteLogicalAlbum(albumId)
            if (_uiState.value.activeLogicalAlbum?.id == albumId) {
                closeLogicalAlbum()
            }
        }
    }

    fun addItemsToLogicalAlbum(albumId: String, mediaIds: List<Long>) {
        viewModelScope.launch {
            galleryRepository.addItemsToLogicalAlbum(albumId, mediaIds)
            _uiState.update {
                it.copy(
                    selectedIds = emptySet(),
                    snackbarMessage = "Added ${mediaIds.size} item(s) to album",
                )
            }
        }
    }

    fun toggleFavorite(mediaIds: List<Long>, favorite: Boolean) {
        viewModelScope.launch {
            handleMutationResult(
                galleryRepository.toggleFavorite(mediaIds, favorite),
                successMessage = if (favorite) "Added to Favourites" else "Removed from Favourites",
            )
        }
    }

    fun moveToTrash(mediaIds: List<Long>) {
        viewModelScope.launch {
            handleMutationResult(
                galleryRepository.moveToTrash(mediaIds),
                successMessage = "Moved to Trash",
            )
        }
    }

    fun restoreFromTrash(mediaIds: List<Long>) {
        viewModelScope.launch {
            handleMutationResult(
                galleryRepository.restoreFromTrash(mediaIds),
                successMessage = "Restored from Trash",
            )
        }
    }

    fun deletePermanently(mediaIds: List<Long>) {
        viewModelScope.launch {
            handleMutationResult(
                galleryRepository.deletePermanently(mediaIds),
                successMessage = "Deleted permanently",
            )
        }
    }

    fun renameMedia(mediaId: Long, newName: String) {
        viewModelScope.launch {
            handleMutationResult(
                galleryRepository.renameMedia(mediaId, newName),
                successMessage = "Renamed to $newName",
            )
        }
    }

    fun copyOrMove(mediaIds: List<Long>, targetRelativePath: String, move: Boolean) {
        viewModelScope.launch {
            handleMutationResult(
                galleryRepository.copyOrMoveToFolder(mediaIds, targetRelativePath, move),
                successMessage = if (move) "Moved items" else "Copied items",
            )
            galleryRepository.syncLocalCatalog()
        }
    }

    fun loadExifMetadata(item: MediaItem) {
        viewModelScope.launch {
            val exif = galleryRepository.readExifMetadata(item)
            _uiState.update { it.copy(activeExifMetadata = exif) }
        }
    }

    fun clearExifMetadata() {
        _uiState.update { it.copy(activeExifMetadata = null) }
    }

    fun onConfirmationResult(approved: Boolean) {
        val pending = _uiState.value.pendingConfirmation ?: return
        _uiState.update { it.copy(pendingConfirmation = null) }
        if (!approved) return
        viewModelScope.launch {
            galleryRepository.confirmPendingOperation(
                operation = pending.operation,
                targetIds = pending.targetIds,
                pendingNewName = pending.pendingNewName,
            )
            _uiState.update { it.copy(selectedIds = emptySet(), snackbarMessage = "Updated") }
        }
    }

    fun consumeSnackbar() {
        _uiState.update { it.copy(snackbarMessage = null) }
    }

    private fun handleMutationResult(result: MediaMutationResult, successMessage: String) {
        when (result) {
            is MediaMutationResult.Success -> {
                _uiState.update {
                    it.copy(
                        selectedIds = emptySet(),
                        snackbarMessage = if (result.affectedCount > 0) successMessage else null,
                    )
                }
            }
            is MediaMutationResult.NeedsUserConfirmation -> {
                _uiState.update { it.copy(pendingConfirmation = result) }
            }
            is MediaMutationResult.Error -> {
                _uiState.update { it.copy(snackbarMessage = result.message) }
            }
        }
    }

    companion object {
        fun formatTimelineDateHeader(
            epochDay: Long,
            todayLabel: String,
            yesterdayLabel: String,
            groupingMode: TimelineGroupingMode = TimelineGroupingMode.DAY,
        ): String {
            val localDate = LocalDate.ofEpochDay(epochDay)
            return when (groupingMode) {
                TimelineGroupingMode.YEAR -> localDate.year.toString()
                TimelineGroupingMode.MONTH -> localDate.format(DateTimeFormatter.ofPattern("MMMM yyyy", Locale.getDefault()))
                TimelineGroupingMode.DAY -> {
                    val today = LocalDate.now().toEpochDay()
                    when (epochDay) {
                        today -> todayLabel
                        today - 1 -> yesterdayLabel
                        else -> localDate.format(DateTimeFormatter.ofPattern("EEE, d MMM yyyy", Locale.getDefault()))
                    }
                }
            }
        }
    }
}
