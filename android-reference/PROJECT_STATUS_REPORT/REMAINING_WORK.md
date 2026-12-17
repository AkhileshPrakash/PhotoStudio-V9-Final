# PhotoStudio Android — Remaining User-Gated Validation & Optional Polish

All 56 audited code features across Phases 1–9 are **100% implemented**, R8 release crashes are resolved, **32/32 JVM unit tests**, **6/6 physical `SM-S711B` instrumented tests**, **0 lint errors**, **3 signed APKs**, and **13 physical device UI/metric verifications** are complete.

## 1. User-Gated Live PC & Multi-Device Tests Pending

1. **Authenticated Live Ubuntu Desktop Controller E2E (`https://192.168.1.5:8765`):**
   - Generate a fresh 5-minute `MOB-XXXXXX` pairing code in the Ubuntu Desktop UI and approve `SM-S711B` (`approval_status='approved'`).
   - Run authenticated E2E verification across: differential sync (`/sync/diff`, `/uploads/chunk`, two-way download, resume), SSE push events (`/events/stream`), Phone-to-Phone Relay (`/relay/stage`, `/relay/pending`), People face references/reviews, Task launch & Worker WoL, edited copy upload (`/media/edited`), double-gated PC Private Library (`/private/unlock`), and `/apk/download/release`.
2. **Samsung Secure Folder Dual-Installation Isolation (`user 151` on `SM-S711B`):**
   - Shell installation to user `151` throws `SecurityException`; user must add PhotoStudio inside Secure Folder via device UI to verify independent `installation_id`, Keystore keys, `.nomedia` vault storage, and separate PC pairing approval.
3. **Additional Hardware Parity (Optional):**
   - Samsung Galaxy M51 (Android 12 / API 31) + physical external SD card SAF scan, live Chromecast/DLNA TV playback onto a hardware renderer, and 24-hour background WorkManager battery profiling.

## 2. Optional Code Polish (Non-Blocking)

- Clean up the 21 non-blocking `:app:lintDebug` informational warnings (`UnusedResources` template colors/legacy strings, `PluralsCandidate`, `ConstantLocale`, widget `targetCellWidth`).
- Desktop controller `openapi.yaml` still carries `info.version: 1.0.0-ps7.0.0` and empty `components.schemas` despite matching all 56 paths (desktop-side item, not Android).
