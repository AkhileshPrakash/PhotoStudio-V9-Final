# PhotoStudio V9 — Video to Picture Implementation Report

## 1. Executive Summary

The **Video to Picture** module has been implemented as a first-class, local-first, offline-capable feature across both the native Python FFmpeg/FFprobe extraction service (`/photostudio/services/video_to_picture_service.py`) and the desktop workspace (`/src/components/VideoToPictureView.tsx`), integrated across all 9 required navigation and contextual entry points.

All frame decoding, stream inspection, quality scoring, dHash near-duplicate filtering, and People matching operate locally without paid APIs, external cloud services, or mandatory environment variables.

---

## 2. Implemented Capabilities & Entry Points

### 2.1 Nine Integrated Entry Points
1. **Main Navigation Sidebar** (`/src/components/Sidebar.tsx`): Dedicated `"Video to Picture"` navigation item (`Film` icon) in the `TOOLS` group, supporting enable/disable, pin, and reorder in Settings -> Module Customization.
2. **Home Dashboard Quick Actions** (`/src/components/HomeDashboard.tsx`): One-click `"Video to Picture"` action button in the Bento Quick Actions card.
3. **Gallery Video Context Menu** (`/src/components/GalleryGrid.tsx`): Right-click context menu on any video item provides `"Video to Picture"`; right-click on any extracted picture with video provenance provides `"Open Video @ timestamp"`.
4. **Video Viewer Toolbar** (`/src/components/MediaViewerModal.tsx`): Top toolbar button `"Video to Picture"` when viewing a video, and `"Open Video @ timestamp"` when viewing an extracted picture.
5. **Quick Editor (Video Tab)** (`/src/components/QuickEditorView.tsx`): `"Open in Video to Picture Extractor"` button in the Video non-destructive trim/frame workspace.
6. **Selected Media Actions** (`/src/components/GalleryGrid.tsx`): Floating contextual selection bar includes `"Video to Picture (N)"` whenever one or more selected items are videos, passing the full multi-video selection into batch queue mode.
7. **Album Actions** (`/src/components/LibraryViews.tsx` — `AlbumsView`): Album header button `"Video to Picture (N)"` queues all videos inside the selected album.
8. **Folder Actions** (`/src/components/LibraryViews.tsx` — `FoldersView`): Folder header button `"Extract Pictures from Folder Videos (N)"` queues all videos inside the selected folder.
9. **Task Manager** (`/src/components/AIAndTasksViews.tsx` — `TaskManagerView`): Dedicated `"Video to Picture Jobs"` launcher and task type badges (`v2p_manual`, `v2p_interval`, `v2p_scene`, `v2p_smart`, `v2p_people`, `v2p_batch`).

---

## 3. Manual & Automatic Extraction Modes

| Mode ID | Mode Name | Implementation Details |
| :--- | :--- | :--- |
| `manual` | Manual Frame Capture | Frame-accurate timeline scrubbing, `-10f` / `-1f` / `+1f` / `+10f` step buttons, `Set In` / `Set Out` range markers, timeline thumbnail strip, zoomable (`100%`–`300%`) and fullscreen pure decoded frame preview (never captures player controls or black UI padding), keyboard shortcuts (`Space`, `[`, `]`, `Shift+[`, `Shift+]`, `I`, `O`, `C`). |
| `time_interval` | Time Interval | Preset buttons (`0.5s`, `1s`, `2s`, `5s`, `10s`, `30s`, `60s`) plus custom interval input. |
| `frame_interval` | Frame Interval | Every `1st`, `2nd`, `5th`, `10th`, `30th`, or custom `N`th frame. Displays live estimated picture count and storage warning before high-volume extraction. |
| `fixed_count` | Fixed Picture Count | Evenly distributes `5`, `10`, `25`, `50`, `100`, or custom `N` pictures across the video or selected timestamp range. |
| `range` | Selected Video Range | Restricts any extraction mode to `[rangeStartSec, rangeEndSec]` with `Set In` / `Set Out` markers. |
| `scene_change` | Scene Change Detection | Evaluates 64-bit difference hash (`dHash`) Hamming distance and luminance transitions with adjustable sensitivity (`Low`, `Medium`, `High`, or custom slider). |
| `best_picture` | Best Picture Extraction | Ranks candidate frames by composite quality estimate (`0.62 * sharpness + 0.38 * contrast - exposure_penalty`) while suppressing near-identical frames within the minimum time gap. Clearly labeled as an automated quality estimate. |
| `smart` | Smart Quality Filter | Automatically skips black frames (`mean_luma < 8`), dark frames (`mean_luma < 24`), overexposed frames (`mean_luma > 240`), blurry frames (`sharpness < 14`), and near-identical frames (`dHash distance < 5`). |
| `people` | AI People-Based Extraction | Uses local YuNet face detection + SFace embedding similarity against existing People profiles (`>= 0.90` confirmed match; `0.70–0.89` flagged as `pending_review` requiring manual confirmation; never auto-merges profiles). |

---

## 4. Output Formats, Naming, Provenance & Destinations

- **Output Formats**: `JPG`/`JPEG` (quality 1–100), `PNG` (lossless), `WebP` (quality 1–100 or lossless), `TIFF`, and `BMP`.
- **Resolution Modes**: Original video resolution (`Original`), `4K (3840×2160)`, `1080p (1920×1080)`, `720p (1280×720)`, or custom max width/height with aspect ratio lock and **no artificial upscaling** (`min(source, target)`).
- **Filename Pattern Builder**: Supports `{video}`, `{timestamp}`, `{frame}`, `{seq}`, `{date}`, `{person}`, and `{ext}` tokens with strict path sanitization (`sanitize_filename_component`) and non-colliding `resolve_non_colliding_path` (`_001`, `_002`, ...) so existing files are never overwritten.
- **Destinations**:
  1. `video_subfolder` (`<VideoFolder>/Extracted_Pictures/<VideoName>/`)
  2. `same_folder` (alongside source video)
  3. `custom_folder` (user-defined folder with per-video/date/person grouping)
  4. `existing_album` / `new_album`
  5. `gallery_only`
  6. `person_draft` (routes extracted pictures into Sorting Drafts and creates Pending Face Reviews for borderline matches)
  7. `private_vault` (encrypts extracted pictures directly into the AES-256-GCM Private Vault without leaking unencrypted thumbnails to the normal gallery)
- **Provenance Metadata**: Every committed picture stores `sourceVideoId`, `sourceVideoPath`, `sourceVideoName`, `sourceTimestampSec`, `sourceFrameNumber`, `extractionMode`, and `qualityScore`, enabling one-click **"Open Video @ timestamp"** from the Gallery and Media Viewer.

---

## 5. Native Production Dispatch & Local HTTP Bridge (Zero Synthetic Fallback)

- **`photostudio/services/v2p_http_server.py`**: Standalone, stdlib-only local HTTP bridge bound strictly to `127.0.0.1:8769` by default, exposing `GET /api/mobile/v1/health`, `GET /api/desktop/v1/v2p/tasks`, `POST /api/desktop/v1/v2p/inspect`, `POST /api/desktop/v1/v2p/frame_preview`, and `POST /api/desktop/v1/v2p/extract`.
- **Strict Native Mode Enforcement (`src/components/VideoToPictureView.tsx`)**: When `runtimeMode === 'native'`, both `handleCaptureCurrentFrame` and `handleRunExtraction` dispatch live HTTP requests via `PhotoStudioApiClient` (`captureVideoFramePreview` and `startVideoToPictureExtraction`). If the Python extraction service is unreachable or returns an error, the UI enters an explicit error state and **never** silently falls back to synthetic preview artwork.
- **Verified End-to-End**: `test_08_local_http_bridge_end_to_end` in `photostudio/tests/test_video_to_picture.py` spins up `v2p_http_server.py` on loopback and verifies real HTTP `health`, `inspect`, `frame_preview` (real base64 JPEG from FFmpeg), `extract` (real files on disk + verified SHA-256), and `tasks` (`8/8 PASS` in `14.301s`).
