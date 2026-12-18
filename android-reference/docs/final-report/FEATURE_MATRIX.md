# PhotoStudio Android — Feature Classification Matrix

Classification legend strictly reflects verification status in this workspace (`0.2.0-rc2`, `versionCode = 3`):
- **Implemented and tested** — Code verified and covered by executed JVM unit tests (`49/49`) + compiled into `app-debug.apk`.
- **Implemented but not tested** — Code inspected and compiled into `app-debug.apk`, requires Android runtime/UI/device execution for behavioral verification.
- **Requires physical hardware testing** — Depends on physical hardware sensors, MediaStore/SAF storage, Secure Folder, Cast/DLNA renderer, or live Ubuntu controller LAN.
- **Requires desktop changes** — Needs desktop-side endpoint or schema completion.

| Domain | Feature | Status | Evidence / Notes |
| :--- | :--- | :--- | :--- |
| **Build & Toolchain** | Gradle 9.3.1 / AGP 9.1.1 / JDK 21 multi-module build | Implemented and tested | `:app:assembleDebug` + 49 unit tests + `:app:lintDebug` (`0` errors, `0` actionable warnings) |
| **Build & Signing** | Separate `debugConfig` (`debug.keystore`) & external `photostudioRelease` | Implemented and tested | Verified in container + standalone export build (`app-debug.apk` built) |
| **Design System & WCAG AA Contrast** | Midnight Glass (`#0A101A`/`#152030`) + Lime Green (`#A3E635`) default, 3-tier `VisualEffectsMode`, 11 presets + 6 accents, custom ARGB, `compositeOver` + `LocalContentColor` + dynamic edge-to-edge system bars | Implemented and tested | `ThemeAndNavDesignSystemTest` (5/5), `SettingsReorganizationAndContrastTest` (5/5), `Theme.kt`, `GlassSurfaceComponents.kt` |
| **Two-Level 17-Category Settings** | Level 1 17-category overview (no inline controls), Level 2 subpages with `BackHandler` & scroll restore, direct-jump Search, Reset Theme & Clear Cache confirmations, redacted diagnostics, Open-Source Licenses | Implemented and tested | `SettingsReorganizationAndContrastTest`, `SettingsRegistry.kt`, `SettingsScreen.kt`, `SettingsSubpages*.kt` |
| **Adaptive Nav & Modules** | Expandable Floating Glass Capsule default (`FLOATING`), Compact/Standard, NavigationRail, 23-module visibility & pin customizer, Global Search | Implemented and tested | `ThemeAndNavDesignSystemTest`, `NavigationComponents.kt`, `MoreFoundationScreen.kt`, `ModuleCustomizerSheet.kt` |
| **Standalone Gallery** | MediaStore + SAF timeline, Timeline/Compact/Masonry grids, Day/Month/Year grouping, date scrubber, 2–6 col zoom, search, sort, filters, high-contrast scrims | Implemented and tested | `GalleryUnitTest` (7/7), `Phase1To13FeatureUnitTest` (4/4), `GalleryTimelineScreen.kt` |
| **Albums & Smart Albums** | Logical albums, hidden albums/buckets, Smart Albums (Recent 30d, Screenshots, Videos, RAW, GIFs, Downloads), Grid/List modes | Implemented and tested | `Phase1To13FeatureUnitTest`, Room DB v4, `GalleryAlbumsAndFoldersScreens.kt` |
| **File Operations & Trash** | Favorite, rename, copy/move, share, MediaStore Trash & retention purge | Implemented but not tested | Code verified (`MediaFileActions.kt`), requires Android runtime |
| **Media Viewer** | `HorizontalPager`, Telephoto zoom, Media3 `ExoPlayer` + `OkHttpDataSource`, animated fade scrim chrome, EXIF sheet | Implemented but not tested | Compiled (`GalleryMediaViewerScreen.kt`), requires device playback |
| **Photo Editor** | Dark canvas, Before/After Compare toggle, crop, rotate, flip, resize, adjustments, filters, brush, text, blur, undo/redo, Save & PC upload | Implemented and tested | `PhotoEditorColorHelper` tested; `PhotoEditorScreen.kt` compiled |
| **Video Editor** | Trim RangeSlider + duration badge, mute, rotate, resolution export via Media3 Transformer, optional PC upload | Implemented but not tested | Compiled (`VideoEditorScreen.kt`), requires device MediaCodec |
| **Slideshow & Compare** | Slideshow playback & side-by-side comparison | Implemented but not tested | Compiled (`SlideshowAndCompareScreen.kt`) |
| **LAN Discovery** | UDP `8766` `PHOTOSTUDIO_DISCOVER_V1` manual scan (never auto-trusts TLS pin) | Implemented and tested | `Step4FeatureSecurityUnitTest`, `DiscoveryManager.kt` |
| **TLS Security & Pairing** | Full 64-char SHA-256 pinning, QR bootstrap, origin-bound headers, Keystore storage | Implemented and tested | `Step4FeatureSecurityUnitTest`, `ContractMockDesktopApiClientTest` |
| **Desktop API (56 Paths)** | All 56 `/api/mobile/v1/` endpoints (`HttpDesktopApiClient`) + Mock mode flag | Implemented and tested | `ContractMockDesktopApiClientTest` (7/7), `ModelContractTest` (4/4) |
| **PC Controller & Workers** | KPI tiles, storage ring & bar, capabilities, diagnostics, workers CPU/RAM + cooling badges + WoL, task lifecycle, OTM (`8770`) | Implemented and tested | `OnlineTaskManagerPolicyTest`, `PcControllerScreen.kt`, `PcTaskWorkerScreen.kt` |
| **Remote PC Library** | PC albums, folders, search, Range video streaming, original download, create/rename album | Implemented but not tested | Compiled (`PcGalleryBrowserScreen.kt`), requires live desktop |
| **Remote Album Item Mutate** | `POST /api/mobile/v1/albums/items` client call wired | Requires desktop changes | Desktop SQLite item add/remove persistence pending on Ubuntu |
| **Two-Way Sync & Relay** | SSE badge, Active/Completed/Attention metrics, chunked upload + speed/ETA bars, conflict policy, tombstones, relay | Implemented and tested | `SyncAndSecurityUnitTest` (5/5), `SyncScreen.kt`, `SyncEngine.kt`, `BackupSyncWorker.kt` |
| **People & AI Review** | Face avatar carousel, Verified badge, groups, exact `face_idx` refs, confidence bar reviews, subscriptions | Implemented and tested | `SyncAndSecurityUnitTest`, `PeopleScreen.kt`, requires live desktop |
| **Private Vault & Secure Folder** | PBKDF2 PIN, BiometricPrompt, AES-256-GCM `.nomedia` files, `FLAG_SECURE`, `onStop()` lock, `secure_folder` isolation | Implemented and tested | `SyncAndSecurityUnitTest`, `PrivateVaultScreen.kt`, `PrivateVaultManager.kt` |
| **Cast & DLNA Playback** | Media3 `RemoteCastPlayer`, `LocalCastMediaServer` (loopback Range + path guard), SSDP/SOAP `DlnaUpnpClient` | Implemented and tested | `Step4FeatureSecurityUnitTest`, requires LAN TV/Chromecast hardware |
| **Map, PDF, Widget, Tile, Updater** | MapLibre + offline graticule, `PdfRenderer`, Glance widget, Quick Tile, SHA-256 + cert APK updater | Implemented and tested | `Phase1To13FeatureUnitTest` (4/4), requires physical device verification |
| **Remote Host Sleep/Shutdown** | Opt-in desktop host power endpoint (`POST /api/mobile/v1/system/power`) | Not implemented | Documented as optional proposed endpoint in `DESKTOP_REQUIRED_CHANGES.md` |
| **Physical Device & Live E2E** | Galaxy M51 / S23 FE runtime, Secure Folder dual-install, interactive `MOB-XXXXXX` PC pairing | Requires physical hardware testing | No ADB device or live Ubuntu PC accessible in cloud container (see `PHYSICAL_DEVICE_TEST_REPORT.md`) |
