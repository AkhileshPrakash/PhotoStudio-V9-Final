# Consolidated Google AI Studio Android Update Prompt (`com.photostudio.gallery`)

> **Important:** Test everything possible on the existing `0.2.0-rc2` APK first (it already connects cleanly to `1.2.0-ps7.0.0`). Use this **single consolidated prompt** in Google AI Studio so you only build **one** updated APK covering all confirmed gaps together. Preserve package ID `com.photostudio.gallery`, Room migration integrity, and existing debug/release signing keys.

---

```markdown
You are updating the existing PhotoStudio Android app (`com.photostudio.gallery`, current `0.2.0-rc2` / `versionCode 3`) to target Ubuntu V9 Contract `1.2.0-ps7.0.0` (100% backward-compatible with `1.1.1-ps7.0.0`) and fix all confirmed M51 physical integration gaps.

Keep existing architecture (Kotlin, Jetpack Compose, Room, Midnight Glassmorphism + Lime Green accents, all 12 themes, 23 modules), existing package identity `com.photostudio.gallery`, and existing Room migrations intact. Update unit/contract tests for every change below.

### 1. Contract Version & Capability Negotiation (`:core:model`, `:core:network`)
- In `DesktopContractModels.kt`:
  - Update `ContractVersion.CONTRACT_VERSION` to `"1.2.0-ps7.0.0"` (`CHANGELOG_VERSION = "1.2.0"`) while continuing to accept `"1.1.1-ps7.0.0"` controllers gracefully via capability flags.
  - Add `@Serializable` Video-to-Picture DTOs matching `V9_ANDROID_INTEGRATION_HANDOVER/openapi_live_1.2.0-ps7.0.0.json`:
    - `V2pInspectRequest(val mediaId: Long? = null, val videoPath: String? = null)`
    - `V2pInspectResponse(val videoRelPath: String, val durationSec: Double, val width: Int, val height: Int, val fps: Double, val codecName: String, val rotation: Int, val isVfr: Boolean, val supportedModes: List<String>)`
    - `V2pFramePreviewRequest(val mediaId: Long? = null, val videoPath: String? = null, val timestampSec: Double, val outputFormat: String = "jpg", val jpegQuality: Int = 85)`
    - `V2pFramePreviewResponse(val timestampSec: Double, val frameNumber: Int, val outputFormat: String, val outputSizeBytes: Int, val previewB64: String, val previewDataUrl: String)`
    - `V2pExtractRequest(val mediaId: Long? = null, val videoPath: String? = null, val mode: String, val intervalSec: Double? = null, val everyNthFrame: Int? = null, val fixedCount: Int? = null, val startSec: Double? = null, val endSec: Double? = null, val sceneThreshold: Double? = null, val targetPerson: String? = null, val outputFormat: String = "jpg", val quality: Int = 92, val async: Boolean = true)`
    - `V2pResultItemDto(val filename: String, val relPath: String, val mediaId: Long? = null, val timestampSec: Double? = null, val frameNumber: Int? = null, val sizeBytes: Int = 0, val width: Int = 0, val height: Int = 0, val downloadUrl: String)`
    - `V2pTaskDto(val taskId: String, val videoPath: String, val mode: String, val status: String, val totalWork: Int = 0, val completedWork: Int = 0, val error: String? = null, val createdAt: String? = null, val completedAt: String? = null, val results: List<V2pResultItemDto> = emptyList())`
    - `V2pTaskListResponse(val tasks: List<V2pTaskDto> = emptyList())`
    - Update `CapabilitiesResponse` to expose `val baseContractVersion: String? = null` and helper `val supportsVideoToPicture: Boolean get() = features["video_to_picture"] == true`.

### 2. Mobile Video-to-Picture Client & UI (`:core:network`, `:app`)
- In `DesktopApiClient.kt` (`HttpDesktopApiClient` + `ContractMockDesktopApiClient`):
  - `POST /api/mobile/v1/v2p/inspect`
  - `POST /api/mobile/v1/v2p/frame_preview`
  - `POST /api/mobile/v1/v2p/extract`
  - `GET /api/mobile/v1/v2p/tasks`
  - `POST /api/mobile/v1/v2p/tasks/{task_id}/cancel`
  - `GET /api/mobile/v1/v2p/download?task_id=...&file=...` (Range-capable streaming download to local gallery/selected folder using authenticated OkHttp + pinned TLS client; enforce local SHA-256/byte-size verification and handle `403` / `400` / `404` / `429` cleanly).
- Add a clean Remote Video-to-Picture bottom sheet / screen (`PcVideoToPictureScreen.kt`) accessible from:
  1. PC Gallery Browser / Remote Video Player toolbar ("Extract Frames / V2P" action when `capabilities.supportsVideoToPicture == true`), AND
  2. PC Controller / Tools hub.
- Support:
  - Video inspection metadata banner (resolution, FPS, duration, codec, VFR/rotation badge).
  - Scrubber slider + timestamp selector + live decoded JPEG frame preview (`previewB64`).
  - Extraction mode picker (`time_interval`, `frame_interval`, `fixed_count`, `range`, `scene_change`, `best_picture`, `people`) + format (`jpg`, `png`, `webp`) & quality slider.
  - Queuing extraction (`async = true`), viewing live progress in persistent Task Manager / V2P Tasks list, cancelling active jobs, previewing extracted frames, and saving chosen frames to the phone gallery safely. Never modify source videos.

### 3. Fix Remote Album Filtering (`DesktopConnectionViewModel.kt:968`)
- Replace `client.searchLibrary(session, albumName, PAGE_SIZE, offset)` when browsing a PC album with a dedicated album-items fetch or `album_id` query on `/api/mobile/v1/library` (add optional `albumId: Long? = null`, `folder: String? = null` query support on `fetchRemoteLibrary`), keeping search only for free-text `queryText`.

### 4. Wire Missing Remote Trash UI Actions (`DesktopConnectionViewModel.kt:817,833`)
- `moveRemoteMediaToTrash(mediaIds)` and `restoreRemoteFromTrash(mediaIds)` already exist in `DesktopConnectionViewModel`, and `uiState.remoteTrashItems` is populated.
- In `PcGalleryBrowserScreen.kt`, add a multi-select / detail-sheet "Move to PC Trash" button (gated by `permissions["manage_albums"] == true` and confirmation dialog noting non-destructive trash).
- In `PcTaskWorkerScreen.kt` (Operations / Remote Trash card), list `remoteTrashItems` with "Restore" buttons wired to `viewModel.restoreRemoteFromTrash(listOf(item.id))`.

### 5. Configurable Online Task Manager Port (`8772` / `8770`)
- Currently `OnlineTaskManagerPolicy.kt:8`, `PcTaskWorkerScreen.kt:204,218`, and `SettingsRegistry.kt` hardcode port `8770`.
- Update `OnlineTaskManagerPolicy.kt` default probe builder to respect user-entered port or saved setting (`8772` default for isolated V9, accepting `8770`, `8772`, or custom HTTPS port) instead of rejecting or rewriting `:8772`, and update `PcTaskWorkerScreen.kt` label/help text accordingly (`https://host:8772` / `8770`).

### 6. People Groups & Review Polish (`PeopleScreen.kt`, `PeopleViewModel.kt`)
- Ensure `PersonGroupDto` (`id: Long`, `personIds: List<Long>`, `subAlbumCount: Int`) renders group member chips and exposes Group Create / Rename actions via existing `mutatePersonGroup` API when connected with `manage_people`.
- Verify `decideReview(..., "undo")` displays clean feedback using the updated controller `ReviewDecisionResponse`.

### 7. Regression Verification
- Update `ModelContractTest.kt` (`1.2.0-ps7.0.0`), `ContractMockDesktopApiClientTest.kt` (62 endpoints including `/v2p/*`), `OnlineTaskManagerPolicyTest.kt` (`8772` + `8770`), and `DesktopConnectionViewModelTest.kt`.
- Run `./gradlew testDebugUnitTest assembleDebug` with zero warnings/errors on JDK 21 and verify package ID `com.photostudio.gallery` + bump `versionCode` to `4` (`versionName = "0.2.0-rc3"`).
```
