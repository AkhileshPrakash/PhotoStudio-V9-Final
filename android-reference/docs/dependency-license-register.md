# PhotoStudio Android — Dependency & License Register

Verified for **Android 9 (`minSdk = 28`)**, **AGP 9.5.3**, **Kotlin 2.4.21**, and **compileSdk / targetSdk 37**.

## 1. Selected Production Dependencies

| Library / Artifact | Version | `minSdk` | License | Purpose | Notes |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Kotlin / Compose BOM | `2.4.21` / `2026.02.01` | `21`/`23` | Apache-2.0 | UI & Language | Material 3 Golden Taupe theme |
| AndroidX Core / Lifecycle / Activity / Navigation | `1.19.1` / `2.11.1` / `1.13.0` / `2.10.2` | `21`/`23` | Apache-2.0 | AndroidX base & navigation | `FragmentActivity` for BiometricPrompt |
| Hilt + KSP | `2.60.1` / `2.3.14` | `23` | Apache-2.0 | Dependency injection | KSP2 (no `kapt`) |
| Room + Paging 3 | `2.8.5` / `3.5.3` | `21`/`23` | Apache-2.0 | Local catalog (`v3`) & 100k+ paging | Exported schemas (`v1`..`v3`) |
| WorkManager / DataStore / Biometric / ExifInterface | `2.12.0` / `1.3.0` / `1.1.0` / `1.4.2` | `21`/`23` | Apache-2.0 | Sync worker, prefs, vault lock, GPS EXIF | All active & wired |
| Coil 3 + Telephoto | `3.6.3` / `0.19.0` | `23` | Apache-2.0 | Thumbnails, GIF, Video frame, subsampling zoom | Bounded memory (20%) & disk (128 MB) |
| AndroidX Media3 (`exoplayer`, `ui-compose`, `datasource-okhttp`, `transformer`, `effect`) | `1.11.1` | `21` | Apache-2.0 | Playback, Range streaming, video trim/resize/mute | Wired in viewer & `VideoEditorScreen` |
| AndroidX Media3 Cast (`media3-cast`) | `1.11.1` | `21` | Apache-2.0 | Future Cast/DLNA playback | **Declared in Gradle only** (not yet wired in UI/Manifest) |
| CameraX + ZXing Core | `1.7.0` / `3.5.4` | `21` | Apache-2.0 | QR pairing (`QrScannerSheet`) | Active in `PcControllerScreen` |
| Jetpack Glance (`appwidget`, `material3`) | `1.2.0` | `21` | Apache-2.0 | Home widget (`PhotoStudioGlanceWidget`) | Registered in `AndroidManifest.xml` |
| CanHub Image Cropper + PhotoEditor | `4.7.0` / `3.1.1` | `21`/`21` | Apache-2.0 / MIT | Crop, rotate, draw, text, filters | `PhotoEditorScreen` non-destructive copy |
| MapLibre Android SDK | `13.8.0` | `21` | BSD-2-Clause | Geotagged photo locations map | `PhotoMapScreen` offline canvas + GPS list |
| OkHttp + MockWebServer | `5.5.1` | `21` | Apache-2.0 | TLS SHA-256 pinning, SSE, tests | Cleartext blocked outside loopback |
| Kotlinx Serialization / Coroutines | `1.13.0` / `1.11.0` | JVM | Apache-2.0 | JSON contract & async pipelines | `encodeDefaults = true` enforced |

## 2. Rejected / Deferred Libraries

| Candidate | Reason |
| :--- | :--- |
| `ReFra` / `GrapheneOS` / `Fossify` / `Aves` / `Syncthing` | `minSdk` incompatibility, XML+GPL-3.0, Flutter stack, or archived protocol |
| `Yalantis/uCrop` (`2.2.11`) | Unpatched CVEs (`CVE-2025-14516`, `CVE-2025-14517`) -> replaced by CanHub `4.7.0` |
| `journeyapps/zxing-android-embedded` | Dormant Camera1 wrapper -> replaced by CameraX `1.7.0` + `zxing-core:3.5.4` |
| `osmdroid` (`6.1.20`) | Archived upstream -> replaced by MapLibre `13.8.0` |
