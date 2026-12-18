# PhotoStudio Android — Performance & Resource Report

## 1. Physical Device Benchmarks (`SM-S711B`, Android 16 / API 36, Release R8 Build `0.2.0-rc1`)

| Metric | Measured Result | Evidence Source |
| :--- | :---: | :--- |
| **Cold Launch (`am start -S -W`, unlocked)** | **627 ms** (`WaitTime: 632 ms`) | Physical `SM-S711B` (`RZCX50805DZ`) |
| **Warm Launch (`am start -W`)** | **8–33 ms** | Physical `SM-S711B` (`RZCX50805DZ`) |
| **Frame Timing (`dumpsys gfxinfo`, 1,510 frames)** | **3.97% jank** (`60 / 1,510`), **50th = 8 ms**, **90th = 10 ms**, **95th = 16 ms**, **99th = 69 ms** | [`logs/device_gfxinfo_sm_s711b.txt`](logs/device_gfxinfo_sm_s711b.txt) |
| **GPU Timing (`dumpsys gfxinfo`)** | **50th = 2 ms**, **90th = 6 ms**, **95th = 7 ms**, **99th = 8 ms** | [`logs/device_gfxinfo_sm_s711b.txt`](logs/device_gfxinfo_sm_s711b.txt) |
| **Idle Memory (`dumpsys meminfo`, cold launch)** | **65,253 KB** (`~63.7 MB` Total PSS; Java Heap `7.6 MB`, Native Heap `19.4 MB`) | Physical `SM-S711B` (`pid 6843`) |
| **Active Multi-Screen Peak Memory** | **180,972 KB** (`~176.7 MB` Total PSS after 3,093-item gallery + MapLibre GL + Viewer + Cast + Editor) | [`logs/device_meminfo_sm_s711b.txt`](logs/device_meminfo_sm_s711b.txt) |
| **Local MediaStore Scan (Real Device)** | **3,093 items** scanned & populated on initial permission grant | `SM-S711B` Gallery Timeline |
| **100k Entity -> Domain Mapping Benchmark** | **170 ms** (threshold `< 1,500 ms`) | `GalleryUnitTest` XML |
| **Release APK Size Reduction (R8 + Resource Shrink)** | **143.1 MB -> 57.7 MB (-59.7%)** (`150,069,900` -> `60,466,373` bytes) | `app-debug.apk` vs `app-release.apk` |
| **Device Logcat Stability (`pid 22861`)** | **0 Fatal Exceptions / 0 Crashes** | [`logs/device_logcat_sm_s711b.txt`](logs/device_logcat_sm_s711b.txt) |

---

## 2. Architecture Safeguards & Pending Hardware Tests

- **Zero Bundled On-Device AI / OCR:** No TensorFlow Lite, ONNX, or OCR models inside the APK.
- **Network-Aware Background Sync:** `BackupSyncWorker` enforces `NetworkType.UNMETERED` + battery checks via WorkManager `dataSync` foreground service; `LanNetworkMonitor` blocks cellular transfers.
- **No Startup Broadcast Polling:** UDP discovery (`8766`) fires only when initiated by the user on `PcControllerScreen`.
- **Vault Auto-Lock:** `MainActivity.onStop()` locks the local vault immediately on backgrounding.
- **Pending Additional Hardware Checks:** Galaxy M51 (Android 12) + external SD card SAF scan, 24-hour WorkManager battery drain, and live Media3 `Transformer` 4K/1080p hardware transcode timing.
