package com.photostudio.gallery.ui.people

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.photostudio.core.media.db.PeopleCacheDao
import com.photostudio.core.media.db.PeopleCacheEntity
import com.photostudio.core.model.BulkReviewRequest
import com.photostudio.core.model.CreateTaskRequest
import com.photostudio.core.model.PendingReviewDto
import com.photostudio.core.model.PersonGroupDto
import com.photostudio.core.model.PersonGroupMutationRequest
import com.photostudio.core.model.PersonProfileDto
import com.photostudio.core.model.PersonProfileVerifyRequest
import com.photostudio.core.model.PersonReferenceDto
import com.photostudio.core.model.PersonReferenceMutationRequest
import com.photostudio.core.model.PersonSubscriptionDto
import com.photostudio.core.model.ReviewDecisionRequest
import com.photostudio.core.model.UpdatePersonSubscriptionRequest
import com.photostudio.core.network.MobileAuthSession
import com.photostudio.core.security.PairedSessionStore
import com.photostudio.core.security.PersistedMobileSession
import com.photostudio.gallery.sync.HttpDesktopApiClientAdapter
import com.photostudio.gallery.sync.LiveEventCoordinator
import dagger.hilt.android.lifecycle.HiltViewModel
import javax.inject.Inject
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

data class PeopleUiState(
    val isPaired: Boolean = false,
    val isLoading: Boolean = false,
    val activeBaseUrl: String? = null,
    val people: List<PersonProfileDto> = emptyList(),
    val cachedPeople: List<PeopleCacheEntity> = emptyList(),
    val groups: List<PersonGroupDto> = emptyList(),
    val subscriptions: List<PersonSubscriptionDto> = emptyList(),
    val pendingReviews: List<PendingReviewDto> = emptyList(),
    val selectedPersonId: Long? = null,
    val selectedPersonReferences: List<PersonReferenceDto> = emptyList(),
    val lastUndoReviewId: Long? = null,
    val statusMessage: String? = null,
    val errorMessage: String? = null,
)

@HiltViewModel
class PeopleViewModel @Inject constructor(
    private val sessionStore: PairedSessionStore,
    private val peopleCacheDao: PeopleCacheDao,
    private val apiAdapter: HttpDesktopApiClientAdapter,
    private val liveEventCoordinator: LiveEventCoordinator,
) : ViewModel() {

    private val localState = MutableStateFlow(PeopleUiState())

    val uiState: StateFlow<PeopleUiState> = combine(
        localState,
        sessionStore.session,
        peopleCacheDao.observeAll(),
    ) { state, session, cached ->
        state.copy(
            isPaired = session != null,
            activeBaseUrl = session?.baseUrl,
            cachedPeople = cached,
        )
    }.stateIn(
        scope = viewModelScope,
        started = SharingStarted.WhileSubscribed(5_000),
        initialValue = PeopleUiState(),
    )

    init {
        viewModelScope.launch {
            liveEventCoordinator.events.collect { event ->
                if (event.eventType.contains("people") || event.eventType.contains("review")) {
                    refreshAll()
                }
            }
        }
    }

    fun refreshAll() {
        val persisted = sessionStore.session.value ?: return
        val client = apiAdapter.clientFor(persisted)
        val session = persisted.toAuthSession()

        viewModelScope.launch {
            localState.update { it.copy(isLoading = true, errorMessage = null) }
            val peopleRes = client.fetchPeople(session)
            val groupsRes = client.fetchPersonGroups(session)
            val subsRes = client.fetchPersonSubscriptions(session)
            val reviewsRes = client.fetchPendingReviews(session, localState.value.selectedPersonId)

            val peopleList = peopleRes.getOrNull()?.people.orEmpty()
            val subsMap = subsRes.getOrNull()?.subscriptions.orEmpty().associateBy { it.personId }
            if (peopleList.isNotEmpty()) {
                val now = System.currentTimeMillis()
                peopleCacheDao.upsertAll(
                    peopleList.map { p ->
                        PeopleCacheEntity(
                            personId = p.id,
                            name = p.name,
                            coverMediaId = p.coverMediaId,
                            photoCount = p.photoCount,
                            verifiedCount = p.verifiedCount,
                            groupName = p.groupName,
                            isSubscribed = p.isSubscribed || (subsMap[p.id]?.autoDownload == true),
                            autoDownload = subsMap[p.id]?.autoDownload ?: p.isSubscribed,
                            updatedEpochMs = now,
                        )
                    },
                )
            }

            localState.update {
                it.copy(
                    isLoading = false,
                    people = peopleList,
                    groups = groupsRes.getOrNull()?.groups.orEmpty(),
                    subscriptions = subsRes.getOrNull()?.subscriptions.orEmpty(),
                    pendingReviews = reviewsRes.getOrNull()?.reviews.orEmpty(),
                    errorMessage = peopleRes.exceptionOrNull()?.message,
                )
            }
        }
    }

    fun selectPerson(personId: Long?) {
        localState.update { it.copy(selectedPersonId = personId) }
        val persisted = sessionStore.session.value ?: return
        val client = apiAdapter.clientFor(persisted)
        val session = persisted.toAuthSession()
        viewModelScope.launch {
            val refs = if (personId != null) {
                client.fetchPersonReferences(session, personId).getOrNull()?.references.orEmpty()
            } else {
                emptyList()
            }
            val reviews = client.fetchPendingReviews(session, personId).getOrNull()?.reviews.orEmpty()
            localState.update {
                it.copy(
                    selectedPersonReferences = refs,
                    pendingReviews = reviews,
                )
            }
        }
    }

    fun decideReview(reviewId: Long, decision: String) {
        val persisted = sessionStore.session.value ?: return
        val client = apiAdapter.clientFor(persisted)
        viewModelScope.launch {
            client.decideReview(persisted.toAuthSession(), ReviewDecisionRequest(reviewId, decision))
                .onSuccess {
                    localState.update {
                        it.copy(
                            lastUndoReviewId = if (decision != "undo") reviewId else null,
                            statusMessage = "Review #$reviewId -> $decision",
                        )
                    }
                    refreshAll()
                }
                .onFailure { err ->
                    localState.update { it.copy(errorMessage = err.message) }
                }
        }
    }

    fun bulkReviewAction(action: String, reviewIds: List<Long>) {
        val persisted = sessionStore.session.value ?: return
        val client = apiAdapter.clientFor(persisted)
        viewModelScope.launch {
            client.bulkReviews(
                persisted.toAuthSession(),
                BulkReviewRequest(
                    action = action,
                    reviewIds = reviewIds,
                    personId = localState.value.selectedPersonId,
                ),
            ).onSuccess { resp ->
                localState.update {
                    it.copy(statusMessage = "Bulk review ($action): ${resp.affected} affected.")
                }
                refreshAll()
            }.onFailure { err ->
                localState.update { it.copy(errorMessage = err.message) }
            }
        }
    }

    fun addExactFaceReference(personId: Long, mediaId: Long, faceIdx: Int) {
        val persisted = sessionStore.session.value ?: return
        val client = apiAdapter.clientFor(persisted)
        viewModelScope.launch {
            client.mutatePersonReference(
                persisted.toAuthSession(),
                PersonReferenceMutationRequest(
                    personId = personId,
                    action = "add",
                    mediaId = mediaId,
                    faceIdx = faceIdx,
                ),
            ).onSuccess {
                localState.update { it.copy(statusMessage = "Added exact face_idx=$faceIdx reference.") }
                selectPerson(personId)
            }.onFailure { err ->
                localState.update { it.copy(errorMessage = err.message) }
            }
        }
    }

    fun mutateReference(personId: Long, referenceId: Long, action: String) {
        val persisted = sessionStore.session.value ?: return
        val client = apiAdapter.clientFor(persisted)
        viewModelScope.launch {
            client.mutatePersonReference(
                persisted.toAuthSession(),
                PersonReferenceMutationRequest(
                    personId = personId,
                    action = action,
                    referenceId = referenceId,
                ),
            ).onSuccess {
                localState.update { it.copy(statusMessage = "Reference #$referenceId -> $action") }
                selectPerson(personId)
            }.onFailure { err ->
                localState.update { it.copy(errorMessage = err.message) }
            }
        }
    }

    fun verifyAndRebuildProfile(personId: Long) {
        val persisted = sessionStore.session.value ?: return
        val client = apiAdapter.clientFor(persisted)
        viewModelScope.launch {
            client.verifyPersonProfile(
                persisted.toAuthSession(),
                PersonProfileVerifyRequest(personId = personId, action = "audit_and_rebuild"),
            ).onSuccess { resp ->
                localState.update {
                    it.copy(
                        statusMessage = "Profile audited: ${resp.quarantinedCount} quarantined, ${resp.rebuiltEmbeddings} rebuilt.",
                    )
                }
                refreshAll()
            }.onFailure { err ->
                localState.update { it.copy(errorMessage = err.message) }
            }
        }
    }

    fun createPersonGroup(name: String, personIds: List<Long>) {
        val clean = name.trim()
        if (clean.isEmpty()) return
        val persisted = sessionStore.session.value ?: return
        val client = apiAdapter.clientFor(persisted)
        viewModelScope.launch {
            client.mutatePersonGroup(
                persisted.toAuthSession(),
                PersonGroupMutationRequest(action = "create", name = clean, personIds = personIds),
            ).onSuccess {
                localState.update { it.copy(statusMessage = "Created person group \"$clean\".") }
                refreshAll()
            }.onFailure { err ->
                localState.update { it.copy(errorMessage = err.message) }
            }
        }
    }

    fun togglePersonSubscription(personId: Long, autoDownload: Boolean) {
        val persisted = sessionStore.session.value ?: return
        val client = apiAdapter.clientFor(persisted)
        viewModelScope.launch {
            client.updatePersonSubscription(
                persisted.toAuthSession(),
                UpdatePersonSubscriptionRequest(personId = personId, autoDownload = autoDownload, wifiOnly = true),
            ).onSuccess {
                peopleCacheDao.updateSubscription(personId, autoDownload)
                refreshAll()
            }.onFailure { err ->
                localState.update { it.copy(errorMessage = err.message) }
            }
        }
    }

    fun startScanTask(scanScope: String, targetPath: String? = null) {
        val persisted = sessionStore.session.value ?: return
        val client = apiAdapter.clientFor(persisted)
        viewModelScope.launch {
            client.createTask(
                persisted.toAuthSession(),
                CreateTaskRequest(
                    stage = "face_scan",
                    scanScope = scanScope,
                    targetPath = targetPath?.trim()?.takeIf { it.isNotEmpty() },
                ),
            ).onSuccess { task ->
                localState.update { it.copy(statusMessage = "Started AI task ${task.taskId} ($scanScope).") }
            }.onFailure { err ->
                localState.update { it.copy(errorMessage = err.message) }
            }
        }
    }

    fun consumeMessages() {
        localState.update { it.copy(statusMessage = null, errorMessage = null) }
    }

    private fun PersistedMobileSession.toAuthSession(): MobileAuthSession {
        return MobileAuthSession(
            baseUrl = baseUrl,
            deviceId = deviceId,
            authToken = authToken,
            certSha256Prefix = normalizedCertPin,
            installationType = installationType,
        )
    }
}
