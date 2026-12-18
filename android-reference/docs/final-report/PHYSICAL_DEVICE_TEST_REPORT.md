# PhotoStudio Android — Physical Device Test Status & Execution Plan

## 1. Execution Honesty Statement
This workspace runs inside a headless Linux build container with **no Android Emulator, no ADB daemon/bridge, no USB/Wi-Fi physical devices (no Samsung Galaxy M51 or Samsung Galaxy S23 FE), no Samsung Secure Folder runtime, and no reachable Ubuntu PC controller**.

Accordingly:
- **Executed in this container:** Gradle JVM compilation (`:app:assembleDebug`), multi-module JVM unit tests (`49/49` passing across `:core:model`, `:core:security`, `:core:media`, `:core:network`, and `:app`), Android Lint (`:app:lintDebug`, `0` errors, `0` actionable warnings), and standalone extraction verification of `PhotoStudio-Android-source.zip`.
- **Not executed in this container:** On-device runtime launches, touchscreen UI interaction, camera QR scanning, MediaStore/SAF storage prompts, Secure Folder dual-installation testing, or live LAN desktop pairing. **Zero runtime device results or screenshots have been fabricated.**

## 2. Executable Android Studio Physical-Device Test Plan
Run the following checklist after installing `exports/PhotoStudio-debug.apk` (v`0.2.0-rc2`, `versionCode = 3`) onto your physical devices from Android Studio or local `adb`:

### A. Device Matrix
| Device | Target OS / Environment | Specific Verification Scope |
| :--- | :--- | :--- |
| **Samsung Galaxy S23 FE** | Android 14/15 (`API 34/35`), One UI, Normal Profile + Secure Folder | `PREMIUM_GLASS` blur/sheen, `enableEdgeToEdge` dark/light system bars, biometric Vault, dual-profile (`normal` + `secure_folder`) isolation, Media3 4K trim/export |
| **Samsung Galaxy M51** | Android 12 (`API 31`), One UI Core | `AUTOMATIC` / `BALANCED_GLASS` / `PERFORMANCE` thermal switching, MediaStore paging smoothness, Wi-Fi LAN UDP discovery & chunked backup sync |

### B. Readability & Contrast Walkthrough (All 12 Themes × 7 Accents)
1. Open **More -> Settings -> Theme**, confirm Live Theme Preview + **Reset to Midnight Glass Default** dialog.
2. Verify crisp `>= 4.5:1` readability in **Midnight Glass + Lime Green** (default), **AMOLED Black**, **Graphite**, **Ocean**, **Golden Dark**, **Golden Taupe**, **Golden Light**, **Minimal White**, **Sage**, **Material Dynamic**, and **Custom (light & dark canvases)**.
3. Verify status bar & navigation bar icons remain legible after toggling between dark (`Midnight Glass`) and light (`Minimal White` / `Golden Light`) themes (`enableEdgeToEdge` dynamic style sync).
4. Inspect photo overlays (video durations, `RAW`/`GIF` badges, album card item counts, slideshow bar chrome, `FloatingTimelineDatePill`), `TopAppBar`s (Root, Vault, Photo/Video Editors, Map, PDF Viewer, Compare, Settings), dialogs, and bottom sheets (`CastAndDlnaSheet`, `TrashManagementSheet`).

### C. Settings 17-Category & Search Walkthrough
1. Open **Settings** Level 1 Overview and verify **17 clean category rows** (`Theme` .. `About`) with zero inline toggles.
2. Search `"wi-fi"`, `"color"`, `"backup"`, `"password"`, `"storage"`, `"notifications"`, tap a result, verify direct jump to the Level 2 subpage, and press Android **Back** to verify scroll position is preserved on Level 1.
3. Verify **Storage -> Clear Cache** shows a confirmation dialog; **Theme -> Reset to Midnight Glass Default** shows a confirmation dialog; **Help & diagnostics -> Copy / Share Report** omits PINs/tokens; **About -> Open-Source Licenses** opens the license dialog.

### D. Desktop Integration & Vault Check
1. Pair with local Ubuntu controller (`HTTPS :8765`, `64-char SHA-256` pin via QR or manual form).
2. Confirm LAN Wi-Fi gate banner readability when Wi-Fi is connected vs disabled.
3. Lock media into Private Vault (`PBKDF2` PIN + `BiometricPrompt`), verify `FLAG_SECURE` screenshot block and immediate lock on `onStop()`.
4. Run Android instrumented tests locally once a device is attached:
   ```bash
   gradle :core:media:connectedDebugAndroidTest :app:connectedDebugAndroidTest --console=plain
   ```
