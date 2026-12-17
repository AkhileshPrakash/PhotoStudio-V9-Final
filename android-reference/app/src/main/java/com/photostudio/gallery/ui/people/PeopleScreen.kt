package com.photostudio.gallery.ui.people

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.outlined.Undo
import androidx.compose.material.icons.outlined.Check
import androidx.compose.material.icons.outlined.Close
import androidx.compose.material.icons.outlined.People
import androidx.compose.material.icons.outlined.Person
import androidx.compose.material.icons.outlined.PhotoLibrary
import androidx.compose.material.icons.outlined.Refresh
import androidx.compose.material.icons.outlined.VerifiedUser
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.unit.dp
import coil3.compose.AsyncImage
import coil3.request.ImageRequest
import coil3.request.crossfade
import com.photostudio.core.model.PendingReviewDto
import com.photostudio.core.model.PersonProfileDto
import com.photostudio.core.network.ContractUrls
import com.photostudio.gallery.R
import com.photostudio.gallery.ui.designsystem.PhotoStudioCard
import com.photostudio.gallery.ui.designsystem.PhotoStudioEmptyState
import com.photostudio.gallery.ui.designsystem.PhotoStudioErrorBanner
import com.photostudio.gallery.ui.designsystem.PhotoStudioMetricTile
import com.photostudio.gallery.ui.designsystem.PhotoStudioPrimaryButton
import com.photostudio.gallery.ui.designsystem.PhotoStudioSectionHeader
import com.photostudio.gallery.ui.designsystem.PhotoStudioStatusBadge
import com.photostudio.gallery.ui.designsystem.PhotoStudioTonalButton
import com.photostudio.gallery.ui.designsystem.PhotoStudioUsageBar
import com.photostudio.gallery.ui.theme.PhotoStudioDesign
import com.photostudio.gallery.ui.theme.PhotoStudioTheme

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun PeopleScreen(
    uiState: PeopleUiState,
    onRefresh: () -> Unit,
    onSelectPerson: (Long?) -> Unit,
    onDecideReview: (reviewId: Long, decision: String) -> Unit,
    onBulkReview: (action: String, reviewIds: List<Long>) -> Unit,
    onAddExactReference: (personId: Long, mediaId: Long, faceIdx: Int) -> Unit,
    onMutateReference: (personId: Long, referenceId: Long, action: String) -> Unit,
    onVerifyProfile: (personId: Long) -> Unit,
    onCreateGroup: (name: String, personIds: List<Long>) -> Unit,
    onToggleSubscription: (personId: Long, autoDownload: Boolean) -> Unit,
    onStartScanTask: (scanScope: String, targetPath: String?) -> Unit,
    onNavigateToPairing: () -> Unit,
    modifier: Modifier = Modifier,
    onViewPersonPhotos: (PersonProfileDto) -> Unit = {},
) {
    var groupNameInput by remember { mutableStateOf("") }
    var refMediaIdInput by remember { mutableStateOf("") }
    var refFaceIdxInput by remember { mutableStateOf("0") }
    var scanScope by remember { mutableStateOf("unscanned") }
    var scanTargetPathInput by remember { mutableStateOf("") }

    val tokens = PhotoStudioDesign.tokens
    val displayedPeople = if (uiState.people.isNotEmpty()) {
        uiState.people
    } else {
        uiState.cachedPeople.map {
            PersonProfileDto(
                id = it.personId,
                name = it.name,
                coverMediaId = it.coverMediaId,
                photoCount = it.photoCount,
                verifiedCount = it.verifiedCount,
                groupName = it.groupName,
                isSubscribed = it.autoDownload,
            )
        }
    }

    LazyColumn(
        modifier = modifier.fillMaxSize(),
        contentPadding = PaddingValues(tokens.screenPadding),
        verticalArrangement = Arrangement.spacedBy(tokens.sectionGap),
    ) {
        item {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Column {
                    Text(
                        text = stringResource(R.string.nav_people),
                        style = MaterialTheme.typography.headlineSmall,
                        fontWeight = FontWeight.Bold,
                    )
                    Text(
                        text = "${displayedPeople.size} profiles • ${uiState.pendingReviews.size} pending reviews",
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
                IconButton(onClick = onRefresh, enabled = uiState.isPaired) {
                    Icon(Icons.Outlined.Refresh, contentDescription = "Refresh people")
                }
            }
        }

        if (!uiState.isPaired) {
            item {
                PhotoStudioEmptyState(
                    icon = Icons.Outlined.People,
                    title = "People AI Sync Offline",
                    body = "Pair with your PhotoStudio Ubuntu controller to manage face profiles, reference embeddings, and AI review queues.",
                    actionLabel = stringResource(R.string.pc_go_to_pairing),
                    onAction = onNavigateToPairing,
                )
            }
        } else {
            item {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(10.dp),
                ) {
                    PhotoStudioMetricTile(
                        label = "Recognized",
                        value = "${displayedPeople.size}",
                        sublabel = "${displayedPeople.sumOf { it.verifiedCount }} verified",
                        modifier = Modifier.weight(1f),
                    )
                    PhotoStudioMetricTile(
                        label = "AI Review Queue",
                        value = "${uiState.pendingReviews.size}",
                        sublabel = if (uiState.pendingReviews.isEmpty()) "All clear" else "Needs review",
                        accentColor = if (uiState.pendingReviews.isNotEmpty()) tokens.status.warning else tokens.status.success,
                        modifier = Modifier.weight(1f),
                    )
                }
            }
        }

        if (uiState.isLoading) {
            item { LinearProgressIndicator(modifier = Modifier.fillMaxWidth()) }
        }

        uiState.errorMessage?.let { err ->
            item { PhotoStudioErrorBanner(message = err) }
        }

        // Photo-first circular profile carousel
        if (displayedPeople.isNotEmpty()) {
            item {
                LazyRow(
                    horizontalArrangement = Arrangement.spacedBy(12.dp),
                ) {
                    items(displayedPeople, key = { "avatar_${it.id}" }) { person ->
                        val isSelected = uiState.selectedPersonId == person.id
                        Column(
                            horizontalAlignment = Alignment.CenterHorizontally,
                            modifier = Modifier
                                .width(72.dp)
                                .clickable { onSelectPerson(if (isSelected) null else person.id) },
                        ) {
                            Box(
                                modifier = Modifier
                                    .size(64.dp)
                                    .clip(CircleShape)
                                    .border(
                                        width = if (isSelected) 2.5.dp else 1.dp,
                                        color = if (isSelected) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.outlineVariant,
                                        shape = CircleShape,
                                    ),
                            ) {
                                RemoteFaceThumbnail(
                                    baseUrl = uiState.activeBaseUrl,
                                    mediaId = person.coverMediaId,
                                    contentDescription = person.name,
                                    isCircular = true,
                                    modifier = Modifier.fillMaxSize(),
                                )
                            }
                            Spacer(modifier = Modifier.height(4.dp))
                            Text(
                                text = person.name,
                                style = MaterialTheme.typography.labelMedium,
                                fontWeight = if (isSelected) FontWeight.Bold else FontWeight.Medium,
                                maxLines = 1,
                                overflow = TextOverflow.Ellipsis,
                            )
                        }
                    }
                }
            }
        }

        // Scan scope launcher
        if (uiState.isPaired) {
            item {
                PhotoStudioCard(modifier = Modifier.fillMaxWidth()) {
                    PhotoStudioSectionHeader(title = "AI Face Scan Launcher")
                    FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        listOf("unscanned", "pending_only", "all_library", "failed_only").forEach { scope ->
                            FilterChip(
                                selected = scanScope == scope,
                                onClick = { scanScope = scope },
                                label = { Text(scope.replace('_', ' ')) },
                            )
                        }
                    }
                    OutlinedTextField(
                        value = scanTargetPathInput,
                        onValueChange = { scanTargetPathInput = it },
                        label = { Text("Target album / folder path (optional)") },
                        singleLine = true,
                        modifier = Modifier.fillMaxWidth(),
                    )
                    PhotoStudioPrimaryButton(
                        text = "Launch Face Scan ($scanScope)",
                        onClick = { onStartScanTask(scanScope, scanTargetPathInput.trim().ifBlank { null }) },
                    )
                }
            }
        }

        // People Profiles (live + offline cached fallback)
        item {
            PhotoStudioSectionHeader(title = "People Directory", subtitle = "Tap a person to inspect references & photos")
        }

        if (displayedPeople.isEmpty()) {
            item {
                PhotoStudioEmptyState(
                    icon = Icons.Outlined.Person,
                    title = "No person profiles yet",
                    body = "Run an AI face scan from a connected PC controller to recognize people.",
                )
            }
        } else {
            items(displayedPeople, key = { it.id }) { person ->
                val selected = uiState.selectedPersonId == person.id
                PhotoStudioCard(
                    onClick = { onSelectPerson(if (selected) null else person.id) },
                    containerColor = if (selected) MaterialTheme.colorScheme.primaryContainer.copy(alpha = 0.5f) else null,
                    contentPadding = PaddingValues(12.dp),
                    modifier = Modifier.fillMaxWidth(),
                ) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Row(
                            modifier = Modifier.weight(1f),
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            RemoteFaceThumbnail(
                                baseUrl = uiState.activeBaseUrl,
                                mediaId = person.coverMediaId,
                                contentDescription = person.name,
                                isCircular = true,
                                modifier = Modifier.size(52.dp),
                            )
                            Spacer(Modifier.width(12.dp))
                            Column(modifier = Modifier.weight(1f)) {
                                Row(
                                    verticalAlignment = Alignment.CenterVertically,
                                    horizontalArrangement = Arrangement.spacedBy(6.dp),
                                ) {
                                    Text(
                                        text = person.name,
                                        style = MaterialTheme.typography.titleMedium,
                                        fontWeight = FontWeight.SemiBold,
                                        maxLines = 1,
                                        overflow = TextOverflow.Ellipsis,
                                    )
                                    if (person.verifiedCount > 0) {
                                        PhotoStudioStatusBadge(
                                            label = "Verified",
                                            color = tokens.status.success,
                                            showDot = false,
                                        )
                                    }
                                }
                                Text(
                                    text = "${person.photoCount} photos • ${person.verifiedCount} refs" +
                                        (person.groupName?.let { " • $it" } ?: ""),
                                    style = MaterialTheme.typography.bodySmall,
                                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                                )
                            }
                        }
                        Column(horizontalAlignment = Alignment.End) {
                            Text("Auto-Sync", style = MaterialTheme.typography.labelSmall)
                            Switch(
                                checked = person.isSubscribed,
                                onCheckedChange = { onToggleSubscription(person.id, it) },
                                enabled = uiState.isPaired,
                            )
                        }
                    }

                    if (selected && uiState.isPaired) {
                        FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            PhotoStudioTonalButton(
                                text = "View Photos",
                                icon = Icons.Outlined.PhotoLibrary,
                                onClick = { onViewPersonPhotos(person) },
                            )
                            PhotoStudioTonalButton(
                                text = "Audit & Rebuild",
                                icon = Icons.Outlined.VerifiedUser,
                                onClick = { onVerifyProfile(person.id) },
                            )
                        }
                    }
                }
            }
        }

        // Exact Reference Face Picker (when a person is selected)
        uiState.selectedPersonId?.let { personId ->
            if (uiState.isPaired) {
                item {
                    PhotoStudioCard(modifier = Modifier.fillMaxWidth()) {
                        PhotoStudioSectionHeader(title = "Reference Faces (Person #$personId)")
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            OutlinedTextField(
                                value = refMediaIdInput,
                                onValueChange = { refMediaIdInput = it },
                                label = { Text("Media ID") },
                                modifier = Modifier.weight(1f),
                                singleLine = true,
                            )
                            OutlinedTextField(
                                value = refFaceIdxInput,
                                onValueChange = { refFaceIdxInput = it },
                                label = { Text("face_idx") },
                                modifier = Modifier.weight(1f),
                                singleLine = true,
                            )
                        }
                        PhotoStudioPrimaryButton(
                            text = "Add Verified Reference",
                            onClick = {
                                val mId = refMediaIdInput.toLongOrNull() ?: return@PhotoStudioPrimaryButton
                                val fIdx = refFaceIdxInput.toIntOrNull() ?: 0
                                onAddExactReference(personId, mId, fIdx)
                            },
                        )

                        uiState.selectedPersonReferences.forEach { ref ->
                            Row(
                                modifier = Modifier.fillMaxWidth(),
                                horizontalArrangement = Arrangement.SpaceBetween,
                                verticalAlignment = Alignment.CenterVertically,
                            ) {
                                Row(
                                    modifier = Modifier.weight(1f),
                                    verticalAlignment = Alignment.CenterVertically,
                                ) {
                                    RemoteFaceThumbnail(
                                        baseUrl = uiState.activeBaseUrl,
                                        mediaId = ref.mediaId,
                                        contentDescription = "Ref #${ref.referenceId}",
                                        isCircular = false,
                                        modifier = Modifier.size(42.dp),
                                    )
                                    Spacer(Modifier.width(8.dp))
                                    Text(
                                        "Ref #${ref.referenceId} • media=${ref.mediaId} face_idx=${ref.faceIdx} • ${if (ref.quarantined) "QUARANTINED" else if (ref.verified) "Verified" else "Unverified"}",
                                        style = MaterialTheme.typography.bodySmall,
                                    )
                                }
                                Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                                    PhotoStudioTonalButton(text = "Verify", onClick = { onMutateReference(personId, ref.referenceId, "verify") })
                                    PhotoStudioTonalButton(text = "Quarantine", onClick = { onMutateReference(personId, ref.referenceId, "quarantine") })
                                }
                            }
                        }
                    }
                }
            }
        }

        // Person Groups
        if (uiState.isPaired) {
            item {
                PhotoStudioCard(modifier = Modifier.fillMaxWidth()) {
                    PhotoStudioSectionHeader(title = "Person Groups & Sub-Albums (${uiState.groups.size})")
                    OutlinedTextField(
                        value = groupNameInput,
                        onValueChange = { groupNameInput = it },
                        label = { Text("New group name") },
                        singleLine = true,
                        modifier = Modifier.fillMaxWidth(),
                    )
                    PhotoStudioPrimaryButton(
                        text = "Create Person Group",
                        onClick = {
                            val ids = uiState.selectedPersonId?.let { listOf(it) } ?: emptyList()
                            onCreateGroup(groupNameInput, ids)
                            groupNameInput = ""
                        },
                    )
                    uiState.groups.forEach { grp ->
                        Text("• ${grp.name} (${grp.personIds.size} people, ${grp.subAlbumCount} sub-albums)", style = MaterialTheme.typography.bodySmall)
                    }
                }
            }
        }

        // Pending AI Reviews & Bulk Actions
        item {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Text("Pending Face Reviews (${uiState.pendingReviews.size})", style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold)
                uiState.lastUndoReviewId?.let { lastId ->
                    PhotoStudioTonalButton(
                        text = "Undo",
                        icon = Icons.AutoMirrored.Outlined.Undo,
                        onClick = { onDecideReview(lastId, "undo") },
                    )
                }
            }
        }

        if (uiState.pendingReviews.isNotEmpty()) {
            item {
                val allIds = uiState.pendingReviews.map { it.reviewId }
                FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    PhotoStudioPrimaryButton(text = "Confirm All", onClick = { onBulkReview("confirm", allIds) })
                    PhotoStudioTonalButton(text = "Reject All", onClick = { onBulkReview("reject_all", allIds) })
                    PhotoStudioTonalButton(text = "Recheck", onClick = { onBulkReview("recheck", allIds) })
                    PhotoStudioTonalButton(text = "Undo Batch", onClick = { onBulkReview("undo", allIds) })
                }
            }
            items(uiState.pendingReviews, key = { it.reviewId }) { rev ->
                ReviewCardRow(
                    review = rev,
                    baseUrl = uiState.activeBaseUrl,
                    onConfirm = { onDecideReview(rev.reviewId, "confirm") },
                    onReject = { onDecideReview(rev.reviewId, "reject") },
                )
            }
        }

        item { Spacer(Modifier.height(24.dp)) }
    }
}

@Composable
private fun RemoteFaceThumbnail(
    baseUrl: String?,
    mediaId: Long?,
    contentDescription: String,
    isCircular: Boolean,
    modifier: Modifier = Modifier,
) {
    val shape = if (isCircular) CircleShape else RoundedCornerShape(PhotoStudioDesign.tokens.chipCornerRadius)
    if (!baseUrl.isNullOrBlank() && mediaId != null && mediaId > 0L) {
        val context = LocalContext.current
        AsyncImage(
            model = ImageRequest.Builder(context)
                .data(ContractUrls.thumbnailUrl(baseUrl, mediaId))
                .crossfade(true)
                .build(),
            contentDescription = contentDescription,
            contentScale = ContentScale.Crop,
            modifier = modifier.clip(shape),
        )
    } else {
        Box(
            modifier = modifier
                .clip(shape)
                .background(MaterialTheme.colorScheme.secondaryContainer),
            contentAlignment = Alignment.Center,
        ) {
            Icon(
                imageVector = Icons.Outlined.Person,
                contentDescription = contentDescription,
                tint = MaterialTheme.colorScheme.onSecondaryContainer,
            )
        }
    }
}

@Composable
private fun ReviewCardRow(
    review: PendingReviewDto,
    baseUrl: String?,
    onConfirm: () -> Unit,
    onReject: () -> Unit,
) {
    val tokens = PhotoStudioDesign.tokens
    val confidencePct = (review.confidence * 100f).toInt().coerceIn(0, 100)
    PhotoStudioCard(
        contentPadding = PaddingValues(12.dp),
        modifier = Modifier.fillMaxWidth(),
    ) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Row(
                modifier = Modifier.weight(1f),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                RemoteFaceThumbnail(
                    baseUrl = baseUrl,
                    mediaId = review.mediaId,
                    contentDescription = review.personName,
                    isCircular = false,
                    modifier = Modifier.size(56.dp),
                )
                Spacer(Modifier.width(12.dp))
                Column(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                    Text("${review.personName} • media #${review.mediaId} (face #${review.faceIdx})", fontWeight = FontWeight.SemiBold)
                    PhotoStudioUsageBar(
                        label = "AI Match Confidence",
                        fraction = review.confidence.coerceIn(0f, 1f),
                        valueText = "$confidencePct%",
                        barColor = if (review.confidence >= 0.8f) tokens.status.success else tokens.status.warning,
                    )
                }
            }
            Row {
                IconButton(onClick = onConfirm) { Icon(Icons.Outlined.Check, contentDescription = "Confirm", tint = tokens.status.success) }
                IconButton(onClick = onReject) { Icon(Icons.Outlined.Close, contentDescription = "Reject", tint = tokens.status.error) }
            }
        }
    }
}

@Preview(showBackground = true)
@Composable
private fun PeopleScreenPreview() {
    PhotoStudioTheme {
        PeopleScreen(
            uiState = PeopleUiState(
                isPaired = true,
                people = listOf(
                    PersonProfileDto(1L, "Akhilesh", 10L, 420, 12, "Family", isSubscribed = true),
                    PersonProfileDto(2L, "Ananya", 12L, 185, 8, "Family", isSubscribed = false),
                ),
                pendingReviews = listOf(
                    PendingReviewDto(101L, 1L, "Akhilesh", 55L, 0, 0.91f),
                ),
            ),
            onRefresh = {},
            onSelectPerson = {},
            onDecideReview = { _, _ -> },
            onBulkReview = { _, _ -> },
            onAddExactReference = { _, _, _ -> },
            onMutateReference = { _, _, _ -> },
            onVerifyProfile = {},
            onCreateGroup = { _, _ -> },
            onToggleSubscription = { _, _ -> },
            onStartScanTask = { _, _ -> },
            onNavigateToPairing = {},
        )
    }
}
