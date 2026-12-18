# PhotoStudio V9 — Video to Picture Android & Ecosystem Handover

## 1. Backward Compatibility with Installed Android RC2 APK (`0.2.0-rc2`, Version Code `3`)

1. **Zero Breaking Changes to Frozen Mobile OpenAPI (`1.1.1-ps7.0.0`)**:
   - The 56 frozen mobile paths (62 operations) in `/PhotoStudio-Contracts/openapi.yaml` are completely untouched.
   - The physical Android RC2 APK (`com.photostudio.gallery`) already pairs with Ubuntu on port `8765` (or `8767` in isolated V9 test mode) and immediately benefits from Video-to-Picture outputs via existing endpoints:
     - Extracted pictures saved to the Library, Albums, or Folders automatically appear in Android's Remote PC Gallery (`/api/mobile/v1/library`, `/api/mobile/v1/albums`) and Two-Way Sync (`/api/mobile/v1/sync/diff`).
     - Extracted pictures routed to the Private Vault appear in `/api/mobile/v1/private/library` behind dual-gate authentication (`X-PhotoStudio-Private-Auth: 1` + `X-PhotoStudio-Private-Session`).
     - Extracted pictures with borderline YuNet+SFace face matches (`0.70–0.89`) appear in Android's Pending Face Review queue (`/api/mobile/v1/reviews/pending` and `/api/mobile/v1/reviews/decide`).
     - Active Video-to-Picture jobs appear in Android's Remote Task Control screen via `/api/mobile/v1/tasks`, `/api/mobile/v1/tasks/{task_id}/pause`, `/resume`, and `/cancel`.

---

## 2. Optional Android RC3 UI Extension Specification (For Antigravity)

When Antigravity prepares the next Android APK iteration (`0.2.1` / `RC3`), the following Jetpack Compose additions can expose dedicated remote Video-to-Picture controls on Samsung Galaxy M51 and Galaxy S23 FE:
1. **Remote Video Context Action**: In `RemoteVideoPlayerScreen.kt`, add a `"Video to Picture"` action button that calls `POST /api/desktop/v1/v2p/extract` on the paired Ubuntu controller.
2. **Local Android Frame Extraction**: Use Android's native `MediaMetadataRetriever.getFrameAtTime(timeUs, OPTION_CLOSEST)` for on-device offline video frame extraction while delegating batch/AI People extraction on PC videos to the Ubuntu controller.
3. **Provenance Badge**: Render the `From Video @ {timestamp}` chip on `MediaItem` cards when `sourceVideoName` and `sourceTimestampSec` are present in the synced metadata payload.
