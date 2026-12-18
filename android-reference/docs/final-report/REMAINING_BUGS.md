# PhotoStudio Android — Remaining Bugs & External Dependencies

## 1. Known Open Items (External or Physical Hardware Dependent)
| Item | Category | Status / Impact | Required Action |
| :--- | :--- | :--- | :--- |
| Physical Samsung Galaxy S23 FE & M51 runtime QA | Physical Hardware | Not yet executed in cloud container (no ADB/emulator) | Install `PhotoStudio-debug.apk` (`0.2.0-rc2`) and execute `PHYSICAL_DEVICE_TEST_REPORT.md` checklist |
| Samsung Secure Folder (`secure_folder` profile) dual-install test | Physical Hardware | Implemented & unit-tested (`ProfileEnvironmentDetector`), unverified on live One UI Secure Folder | Install APK inside Secure Folder alongside main profile and confirm separate pairing & vault storage |
| Live Ubuntu controller (`1.1.1-ps7.0.0`) E2E LAN pairing & sync | External Desktop | Client verified against `ContractMockDesktopApiClient` (`7/7` tests) | Run live pairing, chunked sync, and SSE stream against local Ubuntu host over Wi-Fi |
| Remote album item add/remove persistence (`POST /api/mobile/v1/albums/items`) | Desktop Contract | Android call wired; desktop handler still planned on Ubuntu side | Implement SQLite album-item mutation handler in Ubuntu desktop repo |
| Remote host power endpoint (`POST /api/mobile/v1/system/power`) | Proposed Desktop Feature | Documented in `DESKTOP_REQUIRED_CHANGES.md`; intentionally omitted from client UI to avoid dead controls | Implement desktop opt-in endpoint first if desired later |
| Production release APK signing (`assembleRelease`) | Release Keystore | `photostudioRelease` signing config isolated cleanly; release keystore excluded from repo | Set `PHOTOSTUDIO_SIGNING_FILE` externally when cutting signed production builds |

## 2. Resolved in `0.2.0-rc2` (`versionCode = 3`)
- Fixed dark/black text appearing on dark or translucent glass canvases (`LocalContentColor` + `resolvedGlassContentColor` compositing).
- Fixed contrast in all 12 themes × 7 accents, status badges, Wi-Fi/TLS banners, Cast/DLNA banner, `FloatingTimelineDatePill`, `TopAppBar`s, and `CUSTOM` extreme bright/dark palettes.
- Synced `enableEdgeToEdge` status & navigation bar icon contrast dynamically with active theme darkness.
- Reorganized Settings into 17 non-duplicated Samsung/Android System Settings categories with direct-jump Search, preserved scroll state, `Clear Cache` & `Reset Theme` confirmation dialogs, redacted diagnostic copy/share, and Open-Source Licenses viewer.
- Resolved all 17 actionable Android Lint warnings (`2` `ModifierParameter` + `15` `UnusedResources`).
