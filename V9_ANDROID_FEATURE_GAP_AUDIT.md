# PhotoStudio V9 — Android RC2 vs Desktop Feature Gap Audit

**Date:** 2026-12-09 (IST)  
**Desktop Baseline:** `v9.0.0-desktop-accepted` (`281cf04`) + `v9/cross-device-integration` (`V9_ANDROID_FEATURE_GAP_AUDIT`)  
**Android Inspected Baseline:** `android-reference/` (`com.photostudio.gallery`, `0.2.0-rc2`, `versionCode=3`)  
**Mobile API Contract:** `1.2.0-ps7.0.0` (`62` paths / `68` operations; backward-compatible extension over frozen `1.1.1-ps7.0.0` `56` paths / `62` ops)

---

## 1. Confirmed Contract, Wire & UI Bugs Found During Live M51 Audit

| # | Area / Feature | Exact Location in `android-reference/` | Observed Root Cause | Resolution Status |
| :---: | :--- | :--- | :--- | :--- |
| 1 | **Video to Picture (Missing Contract & UI)** | Absent across `DesktopApiClient.kt`, `DesktopContractModels.kt`, and `ui/` (`VideoEditorScreen.kt` is local-only trim/mute) | `1.1.1-ps7.0.0` omitted Video-to-Picture routes completely | **Desktop Backend Implemented & Verified** (`1.2.0-ps7.0.0`, 6 `/api/mobile/v1/v2p/*` routes + `ai_tasks` persistence); **Android UI consolidated into `V9_ANDROID_AI_STUDIO_PATCH_PROMPT.md`** |
| 2 | **Remote Album Filtering Uses Text Search** | `ui/pc/DesktopConnectionViewModel.kt:968` | Selecting a remote album calls `client.searchLibrary(session, albumName, PAGE_SIZE, offset)` instead of querying `album_id` | **Desktop Hotfix Applied** (`/api/mobile/v1/search` now includes logical `albums.name` matches); **Android direct `album_id` query included in consolidated prompt** |
| 3 | **People Groups DTO Type Alignment** | `core/model/DesktopContractModels.kt:487` (`PersonGroupDto`) | Android expects numeric `id: Long`, `personIds: List<Long>`, `subAlbumCount: Int`; `/people` and `/people/groups` previously omitted numeric `id`/`person_ids` | **Fixed on Desktop** (`mobile_list_person_groups()` wired into both `/api/mobile/v1/people` and `/api/mobile/v1/people/groups` + tested) |
| 4 | **Pending Review Undo Support** | `ui/people/PeopleViewModel.kt:157` (`decideReview`) | Sends `ReviewDecisionRequest(reviewId, "undo")` to `/api/mobile/v1/reviews/decide`, which rejected `"undo"` previously | **Fixed on Desktop** (`controller_server.py` `/reviews/decide` atomically restores `'pending_review'` on `"undo"`, tested) |
| 5 | **Remote Trash Actions Unwired in UI** | `ui/pc/DesktopConnectionViewModel.kt:817,833` | `moveRemoteMediaToTrash()` & `restoreRemoteFromTrash()` exist in ViewModel and `remoteTrashItems` is fetched (`:756`), but zero Compose UI buttons invoke them | **Documented in Consolidated AI Studio Prompt** (`PcGalleryBrowserScreen` + `PcTaskWorkerScreen`) |
| 6 | **Hardcoded Online TM Port `8770`** | `ui/pc/PcTaskWorkerScreen.kt:204,218`, `core/network/OnlineTaskManagerPolicy.kt:8` | Hardcodes port `8770`, whereas isolated Ubuntu V9 runs Online Task Manager on `8772` (`PHOTOSTUDIO_ONLINE_TM_PORT=8772`) | **Documented in Consolidated AI Studio Prompt** (`8772`/`8770` configurable port allow-list) |

---

## 2. Module-by-Module Parity Matrix (V9 Desktop vs Android `0.2.0-rc2`)

| Module / Capability | V9 Desktop (`src/` + `photostudio/`) | Android `0.2.0-rc2` (`android-reference/`) | Status |
| :--- | :--- | :--- | :--- |
| **Pairing, QR & UDP Discovery** | TLS LAN `8767`, UDP `8766`, ISO-18004 SVG QR + 64-char `cert_sha256`, Normal/Secure Folder split | `QrScannerSheet`, `UdpControllerDiscovery`, 64-char TLS pinning | **PARITY VERIFIED (Live M51 Registered)** |
| **Home Bento / Dashboard & Themes** | 12 themes, 7 accents, 3 visual modes, customizable sidebar/modules | `Color.kt`, `Theme.kt`, `ThemeStudioComponents.kt`, `ModuleCustomizerSheet.kt`, Bento dashboard | **PARITY IMPLEMENTED** |
| **Remote Gallery / Folders / Albums** | Virtualized grid, albums, folders, search, favorites, metadata | `PcGalleryBrowserScreen.kt`, `DesktopConnectionViewModel.kt` (`/library`, `/albums`, `/folders`, `/favourites`) | **VERIFIED** (Album filter uses desktop `/search` hotfix until Android update) |
| **Photo & Video Viewer (Streaming)** | Full-res photo viewer, Range HTTP `206` HTML5 video player, EXIF | `GalleryMediaViewerScreen.kt` (Zoom/pan + Media3 ExoPlayer + Range `/media/stream/{id}` + Cast/DLNA scaffolding) | **VERIFIED (Local Cast Hardware Pending)** |
| **Video to Picture** | 9 modes (`manual`, `time_interval`, `frame_interval`, `fixed_count`, `range`, `scene_change`, `best_picture`, `smart`, `people`), persistent `ai_tasks`, FFmpeg/OpenCV | **Backend APIs added (`1.2.0-ps7.0.0`, 6 endpoints)**; **Android UI pending consolidated AI Studio update** | **CONTRACT READY / ANDROID UI PENDING** |
| **Photo & Video Editors** | Crop/Rotate/Flip/Resize/Filters/Text/Draw + FFmpeg Trim/Mute/Export (non-destructive) | `PhotoEditorScreen.kt` (Filters/Crop/Rotate/Edited Copy Upload `/media/edited`), `VideoEditorScreen.kt` (Local Trim/Mute/Resolution) | **IMPLEMENTED** |
| **People & AI Face Reviews** | YuNet+SFace local inference, groups, refs, Confirm/Reject/Skip/Undo, person scans | `PeopleScreen.kt`, `PeopleViewModel.kt` (`/people*`, `/reviews/*`, `/tasks` person scans) | **PARITY (Controller keeps authoritative DB)** |
| **Bidirectional Sync & Backups** | Chunked uploads, SHA-256 dedup, sync cursors, tombstones, SSE events | `SyncScreen.kt`, `SyncViewModel.kt`, `DesktopApiClient.kt` | **PARITY IMPLEMENTED** |
| **Persistent Task Manager & Workers** | Priority scheduler, pause/resume/cancel/retry, distributed Windows workers, WoL | `PcTaskWorkerScreen.kt` (Live tasks, workers, WoL, media health, diagnostics) | **IMPLEMENTED** (`moveRemoteTrash`/`restoreRemoteTrash` buttons + `8772` port pending UI patch) |
| **Duplicate Detection & Sorting** | Exact SHA-256 + perceptual dHash, non-destructive Keep-Best, AI sorting drafts | Report summary telemetry (`reportSummary`) + local device storage management; PC duplicate clustering not exposed interactively on mobile | **PARTIAL (Intentionally PC-Authoritative)** |
| **Private Vault** | AES-GCM double-gate isolated vault (locked by default) | `PrivateVaultScreen.kt` (`AES-256-GCM` local vault + `/private/unlock` session gate) | **IMPLEMENTED** |
| **OTA APK Self-Update** | `/api/mobile/v1/apk/{manifest,download/{ch},upload}` | `ApkUpdateManager.kt`, `ApkUpdateSheet.kt` | **IMPLEMENTED** |
