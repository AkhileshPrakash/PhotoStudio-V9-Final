# 05 — Native Android Application (RC3)

## Location & Modules (`android-reference/`)
- `app/` — Compose UI screens, ViewModels, WorkManager workers, `SyncEngine.kt`, `PhotoEditorScreen.kt`, `PcControllerScreen.kt`, `DesktopConnectionViewModel.kt`, Media3 Video-to-Picture & playback.
- `core/model/` — Shared Kotlin data models & API DTOs.
- `core/network/` — OkHttp TLS-pinned HTTPS client, controller discovery, contract endpoints.
- `core/security/` — Encrypted pairing persistence, SHA-256 cert pin verification, Keystore/Biometric helpers.
- `core/media/` — MediaStore access, EXIF/orientation, thumbnailing, local file utilities.

## Key RC3 Capabilities & Recent Fixes
- **Side-by-side Testing:** Supports `-Pphotostudio.appIdSuffix=.v9test` so RC3 installs alongside production RC2 without overwriting RC2 data.
- **Recent Fixes Included in This Export:**
  - `QA-032`: Extension-aware MIME inference in `SyncEngine.kt` and `DesktopConnectionViewModel.kt` so downloaded PNG/JPG/MP4 files keep exact filenames.
  - `QA-033`: Manual HTTPS pairing port hint updated to `8767` (`V9: 8767 · V7: 8765`) in `PcControllerScreen.kt`.
  - `REM-M51-04`: Rotation `Undo`/`Redo` & exported pixel orientation verified in `PhotoEditorScreen.kt`.
  - `QA-039` / `QA-040` / `QA-041`: Android sync upload/download response adaptation, enabled-rule download scoping, and SHA-256 content-hash duplicate download prevention.
  - `dde633c`: Controller honors sync rule direction (`two_way`, `phone_to_pc`, `pc_to_phone`) for Android transfers *(requires live M51 verification)*.
