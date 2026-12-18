# PhotoStudio Android — Executive Project Status

**Application ID:** `com.photostudio.gallery` | **Version:** `0.2.0-rc1` (`versionCode = 2`)  
**SDK Matrix:** `minSdk = 28` (Android 9) -> `compileSdk = 37` / `targetSdk = 37` (Android 17)  
**Toolchain:** AGP `9.5.3` • Kotlin `2.4.21` • Jetpack Compose BOM `2026.02.01` • Room `2.8.5` (DB v3) • Hilt `2.60.1` • OkHttp `5.5.1` • Media3 `1.11.1`  
**Audit Date:** 2026-12-01 (Step 4 Security, Feature Closure & Physical SM-S711B Verification)  

---

## 1. Executive Summary (Strict Evidence-Based Accounting)

| Metric | Result | Notes |
| :--- | :---: | :--- |
| **Feature Code Implementation (Phases 1–9)** | **100.0%** (`56 / 56`) | All 9 implementation phases complete, including **Cast / DLNA Playback** (`DefaultCastOptionsProvider`, `RemoteCastPlayer`, `DlnaUpnpClient`, `LocalCastMediaServer`) |
| **Overall Project & Release Gate (Phases 1–10)** | **96.8%** (`60 / 62`) | 2 remaining gates require interactive user/hardware input: live `MOB-XXXXXX` PC pairing E2E & Samsung Secure Folder (`user 151`) / Galaxy M51 parity |
| **Authoritative Contract Sync (`1.1.1-ps7.0.0`)** | **56 / 56 Paths (0 Diffs)** | `PhotoStudio-Contracts.zip` (`10,211` B, SHA-256 `570891776DD924538C505F9B1302233411EC84F076DF65A1EF41D72A241FA82F`) matches live `https://192.168.1.5:8765/api/mobile/v1/openapi.json` |
| **JVM Unit Tests (`:core:*` + `:app`)** | **32 / 32 Passed** | 8 test suites, 0 failed, 0 skipped, including 64-char TLS pin tests, Cast/DLNA guards, MapLibre graticule/MBTiles caps, Updater validation, & 100k mapper (`170 ms`) |
| **Physical Device Instrumented Tests (`SM-S711B`)** | **6 / 6 Passed** | `:core:media:connectedDebugAndroidTest` (`RoomMigration1To2Test`, `RoomMigration2To3Test`) + `:app:connectedDebugAndroidTest` (`Phase1FoundationInstrumentedTest`, `ExampleInstrumentedTest`) |
| **Android Lint (`:app:lintDebug`)** | **0 Errors** | 21 minor non-blocking warnings |
| **Signed APKs (`debug`, `internal`, `release`)** | **3 / 3 Verified** | Rebuilt & V3-signed with `CN=PhotoStudio Internal` (`f1f95a606e71672044d65400b6ceb5467338ea23f1294d78251875842b1b5d91`); `app-release.apk` is `60,466,373` B (`57.7 MB`) |
| **Physical Device Walkthrough (`SM-S711B`, Android 16)** | **PASSED** | Cold start `627 ms`, Warm `8–33 ms`, `3.97%` janky frames (`1,510` frames, `8 ms` 50th pct, `2 ms` 50th GPU), `0` logcat crashes, `13` screenshots captured, `3,093` real MediaStore items scanned |
| **Live Ubuntu Controller (`192.168.1.5:8765`)** | **Non-Auth Verified** | Device UDP `8766` discovery (`akhilesh` v7.0.0), host TLS 1.3 pin accept/reject, `/health` (`200`), `/openapi.json` (`0` diffs), & `401` auth gates verified |
| **Auth-Paired PC E2E & Secure Folder (`user 151`)** | **Pending User Gate** | `POST /pair` requires interactive `MOB-XXXXXX` code from Ubuntu UI; Android user `151` (Secure Folder) is shell-restricted (`SecurityException`) |

---

## 2. Step 4 Security Hardening, Bug Fixes & Feature Closure

1. **Full 64-Char TLS Fingerprint Enforcement (`PcControllerScreen.kt`, `PinnedOkHttpRegistry.kt`, `OkHttpClientFactory.kt`, `SyncEngine.kt`, `PeopleViewModel.kt`, `PrivateVaultViewModel.kt`):**
   - Removed UDP discovery auto-fill of TLS fingerprint prefixes; tapping an unverified UDP `8766` server chip fills only `Host` and `Port` while keeping `certPinInput` blank (`0 / 64 hex characters required`) until entered manually or scanned via CameraX QR.
   - Switched all runtime network clients to full 64-character SHA-256 `normalizedCertPin` and verified `newCall()` never downgrades TLS or leaks auth headers.
2. **Cast & DLNA Playback (`cast/CastAndDlnaManager.kt`, `cast/LocalCastMediaServer.kt`, `cast/DlnaUpnpClient.kt`, `cast/DefaultCastOptionsProvider.kt`, `GalleryMediaViewerScreen.kt`):**
   - Implemented Media3 `RemoteCastPlayer` / `MediaRouter` integration, loopback `LocalCastMediaServer` with path-traversal and HTTP `Range` guards, RFC-1918 SSDP + AVTransport SOAP `DlnaUpnpClient`, and interactive `CastAndDlnaSheet`.
3. **Offline MapLibre Graticule & Recomposition Fix (`GeoJsonMapHelper.kt`, `PhotoMapScreen.kt`):**
   - Added offline coordinate grid GeoJSON layer (`"offline-graticule-layer"`), fixed `AndroidView` style/listener reset on Compose recomposition, added `.mbtiles` 64 MB cap + OSM consent toggle.
4. **Private Vault Trash Consent & Sync Resume/Download (`PrivateVaultViewModel.kt`, `MainActivity.kt`, `SyncEngine.kt`, `SyncScreen.kt`):**
   - Wired `MediaMutationResult.NeedsUserConfirmation` -> `vaultIntentSenderLauncher` so original MediaStore items cleanly move to Trash after vault locking on Android 11–16.
   - Preserved `lastAckedOffset` on `PAUSED` uploads, added `resumePausedTransfer` UI control, implemented safe `two_way`/`download_only` download, and added `targetDeviceId` + `downloadRelayItem` on pending relays.
5. **R8 Release Crash Fix (`app/proguard-rules.pro`, `app/build.gradle.kts`):**
   - Fixed `IllegalAccessError: Class kotlin.text.k extended by class hr4 is inaccessible` caused by AGP `optimization { packageScope }`; migrated to `isMinifyEnabled = true`, `isShrinkResources = true`, and explicit ProGuard rules (`DefaultCastOptionsProvider`, Kotlinx Serialization, Startup, `CoroutineWorker`).
6. **Physical `SM-S711B` Instrumented Test Fixes (`core/media/build.gradle.kts`, `Phase1FoundationInstrumentedTest.kt`):**
   - Added `androidx.espresso:espresso-core` to `:core:media` `androidTestImplementation` (fixing `ClassNotFoundException: AndroidJUnitRunner`) and `.performScrollTo()` for `"Foundation Diagnostics"` below the fold.

See [PHASE_PROGRESS.md](PHASE_PROGRESS.md), [FEATURE_MATRIX.md](FEATURE_MATRIX.md), [BUILD_TEST_REPORT.md](BUILD_TEST_REPORT.md), and [PROJECT_STATUS.html](PROJECT_STATUS.html).
