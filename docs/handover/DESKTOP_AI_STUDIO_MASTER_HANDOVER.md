# PhotoStudio Android — Desktop AI Studio Master Handover Specification

**Target Ecosystem:** Ubuntu & Windows Desktop Applications (Controller + Distributed AI Workers)  
**Authoritative Android Baseline:** `com.photostudio.gallery` • Version `0.2.0-rc2` (`versionCode = 3`) • `minSdk = 28` (Android 9) • `targetSdk = 37`  
**Mobile API Contract:** `1.1.1-ps7.0.0` (`/api/mobile/v1`, `56` Frozen OpenAPI Paths / `62` Operations)  
**Shared Design System:** Midnight Glassmorphism & Bento UI (`design-tokens.json` Schema `2.0.0`)

> **Important Scope Notice:** This handover package was generated directly from verified Android source files, Gradle build configurations, Room schemas (`v1`–`v4`), shared design tokens, and OpenAPI `1.1.1-ps7.0.0` contracts without modifying or rebuilding the signed/verified `0.2.0-rc2` Android application. All host addresses in integration examples use `<controller-lan-ip>` placeholders.

---

## 1. Handover Archive Contents & Workspace Map

This document lives inside `/exports/DESKTOP_AI_STUDIO_MASTER_HANDOVER.md` and at the root of `/exports/PhotoStudio-Android-Desktop-Handover.zip`.

| Workspace Directory | Purpose |
| :--- | :--- |
| `app/` | Native Kotlin + Jetpack Compose Android client (`MainActivity`, Material 3 Glassmorphism & Bento UI, ViewModels, `SyncEngine`, `BackupSyncWorker`, Media3/ExoPlayer, Photo/Video Editors, CameraX QR, MapLibre, PDF Viewer, Glance Widget, Quick Tile) |
| `core/model/` | Pure JVM models (`ThemeAndNavModels.kt`, `DesktopContractModels.kt`, `MediaModels.kt`, `GalleryDomainModels.kt`, `CapabilityModels.kt`) |
| `core/security/` | Android Keystore AES-256-GCM (`KeystoreCryptoManager`), `PairedSessionStore`, PBKDF2+Biometric `PrivateVaultManager`, `ProfileEnvironmentDetector` (`normal` vs `secure_folder`), DataStore `AppPreferencesRepository` |
| `core/media/` | Room `PhotoStudioDatabase` (`v4`, 12 entities, exported schemas `1.json`–`4.json`), Paging 3 catalog, MediaStore/SAF scanner, EXIF parser |
| `core/network/` | `UdpDiscoveryManager` (`8766`), `OkHttpClientFactory` & `PinnedOkHttpRegistry` (TLS 1.2/1.3 64-char SHA-256 pinning), `HttpDesktopApiClient` (`56` paths), `ContractMockDesktopApiClient`, `LiveEventsClient` (SSE + Poll), `OnlineTaskManagerPolicy` (`8770`), `LanNetworkMonitor` |
| `docs/design/` | `design-tokens.json` (`2.0.0`), `DESKTOP_UI_SPECIFICATION.md`, `DESKTOP_UI_AGENT_PROMPT.md`, `DESIGN_SYSTEM.md`, `THEME_SPECIFICATION.md`, `NAVIGATION_ARCHITECTURE.md`, `MODULE_CUSTOMIZATION.md`, `desktop_ui/photostudio_theme.py`, `desktop_ui/glass_widgets.py` |
| `docs/integration/` | `openapi.yaml` (`1.1.1-ps7.0.0`), `API_CONTRACT_MATRIX.md`, `ANDROID_CONNECTION_GUIDE.md`, `DESKTOP_INTEGRATION_GUIDE.md`, `CONNECTION_SEQUENCE_DIAGRAMS.md`, `DESKTOP_AGENT_PROMPT.md`, `DESKTOP_REQUIRED_CHANGES.md`, `MOCK_SERVER_GUIDE.md`, `NETWORK_TROUBLESHOOTING.md` |
| `docs/final-report/` | Build, test, security, performance, theme contrast, settings reorganization, and physical-device QA execution guides |
| `app/src/main/res/font/` | Bundled `.ttf` typography: `plus_jakarta_sans.ttf`, `inter.ttf`, `jetbrains_mono.ttf` |

**Privacy & Build Hygiene Exclusions:** `PhotoStudio-Android-Desktop-Handover.zip` strictly omits `.git/`, `.gradle/`, `build/`, `*/build/`, `.build-outputs/`, `.kotlin/`, `.idea/`, `.aistudio/`, `exports/`, `PROJECT_STATUS_REPORT/`, `*.keystore`, `*.jks`, `debug.keystore.base64`, `*.apk`, `*.aab`, `*.db`, `*.sqlite`, `local.properties`, and `.env`.

---

## 2. Application Architecture & Build Toolchain

- **Modules (`settings.gradle.kts`):** `:app`, `:core:model`, `:core:security`, `:core:media`, `:core:network`
- **Toolchain:** JDK `21` (Temurin `21.0.13.1`), Gradle `9.3.1`, AGP `9.1.1`, Kotlin `2.4.21`, KSP `2.3.14`
- **Core Libraries:** Compose BOM `2026.02.01`, Material 3, Hilt `2.60.1`, Room `2.8.5`, DataStore Preferences, WorkManager, Paging 3, Media3 `1.11.1` (ExoPlayer / Transformer / Cast / OkHttpDataSource), OkHttp `5.5.1`, Coil 3, Telephoto Zoomable, CameraX + ZXing Core, MapLibre Native, Biometric, Glance AppWidget, Android-Image-Cropper, PhotoEditor.

### Room Local Database Schema (`PhotoStudioDatabase` v4)
Schemas `1.json` through `4.json` are included under `core/media/schemas/com.photostudio.core.media.db.PhotoStudioDatabase/`. Version `4` (`identityHash = 2078dfdbf1182fd38e81e10df42d2f7b`) defines **12 tables**:
1. `local_media` (indexed by `dateTakenMs`, `bucketId`, `(isTrashed, dateTakenMs)`, `(isFavorite, dateTakenMs)`)
2. `logical_albums`
3. `logical_album_items` (composite PK `(albumId, mediaStoreId)`)
4. `hidden_buckets`
5. `saf_folders`
6. `sync_queue` (indexed by `(status, priority)`)
7. `paired_pcs` (`serverId`, `displayName`, `lastKnownHost`, `port`, `tlsFingerprintSha256`, `protocolVersion`, `lastConnectedEpochMs`)
8. `sync_rules` (`id`, `folderPath`, `bucketId`, `direction`, `wifiOnly`, `enabled`, `updatedEpochMs`)
9. `sync_tombstones` (`itemKey`, `sha256`, `reason`, `createdEpochMs`)
10. `transfer_records` (indexed by `(state, updatedEpochMs)`)
11. `sync_cursors` (`serverId`, `syncCursor`, `lastEventId`, `lastSyncEpochMs`)
12. `people_cache` (`personId`, `name`, `coverMediaId`, `photoCount`, `verifiedCount`, `groupName`, `isSubscribed`, `autoDownload`, `updatedEpochMs`)

---

## 3. Unified Glassmorphism & Bento Design System (Desktop Parity Spec)

Both Ubuntu desktop (`PySide6 / Qt 6`) and Windows worker/companion UIs should mirror Android's `docs/design/design-tokens.json` (`schemaVersion = "2.0.0"`) and reference Python modules (`docs/design/desktop_ui/photostudio_theme.py`, `glass_widgets.py`).

### 3.1 Default Identity: Midnight Glass + Lime Green
- **Window Canvas Gradient:** `#0A101A` -> `#0E1624` -> `#0A101A` (subtle top-right `status.info` orb and bottom-left `primary` ambient orb when `PREMIUM_GLASS`)
- **Primary Glass Surface:** `#152030` (`rgba(21, 32, 48, 0.78)` desktop token / `0.72f` dark alpha on Android `PREMIUM_GLASS`)
- **Secondary Glass Surface:** `#1C2A40` (`rgba(28, 42, 64, 0.70)` desktop / `0.56f` dark alpha on Android `PREMIUM_GLASS`)
- **Elevated Surface:** `#23344E`
- **Navigation Surface:** `#101927` (`rgba(16, 25, 39, 0.88)` desktop / `0.78f` dark alpha Android)
- **Glass Borders:** `rgba(143, 180, 232, 0.18)` (`MidnightBorderTint` `#8FB4E8` at `0.20f` alpha)
- **Primary Text / Secondary Text / Disabled:** `#EAF1FA` / `#9BAAC0` / `#5D6C82`
- **Selected Active Pill / CTA:** `#A3E635` (bright `#B7F34D`) with crisp dark foreground `#0B1304`
- **Container Dark:** `#223310` • **Hover / Pressed:** `rgba(163, 230, 53, 0.12)` / `rgba(163, 230, 53, 0.22)`
- **Semantic Status Colors (distinct from Lime-Green selection):**
  - Success: `#34D399` (dark) / `#15803D` (light)
  - Warning: `#F59E0B` (dark) / `#B45309` (light)
  - Error: `#F87171` (dark) / `#DC2626` (light)
  - Info / Download: `#38BDF8` (dark) / `#0369A1` (light)
  - Cooling: `#2DD4BF` (dark) / `#0F766E` (light)

### 3.2 All 12 Supported Theme Modes (`AppThemeMode`) & 7 Accents (`AccentColorOption`)

| Enum Key | Display Name | Polarity | Background | Surface | Surface Variant | On-Surface | Notes |
| :--- | :--- | :---: | :--- | :--- | :--- | :--- | :--- |
| `MIDNIGHT_GLASS` *(Default)* | Midnight Glass | Dark | `#0A101A` | `#152030` | `#1C2A40` | `#EAF1FA` | Primary `#A3E635` (`#0B1304`) |
| `GOLDEN_DARK` | Golden Dark | Dark | `#13110C` | `#1B1811` | `#27231A` | `#FDFBD4` | Primary `#D4AF37` |
| `GOLDEN_TAUPE` | Golden Taupe | Dark | `#1A1711` | `#231F16` | `#302B1F` | `#F7F2D9` | Primary `#D4AF37` |
| `GOLDEN_LIGHT` | Golden Light | Light | `#FDFCEF` | `#FFFFFF` | `#F3EED5` | `#1F1B10` | Primary `#8A6B12` (`#3E6B09` if Lime) |
| `AMOLED_BLACK` | AMOLED Black | Dark | `#000000` | `#090908` | `#151410` | `#FDFBD4` | True black OLED |
| `MINIMAL_WHITE` | Minimal White | Light | `#FAFAFB` | `#FFFFFF` | `#F0F1F4` | `#141518` | Neutral bright workspace |
| `GRAPHITE` | Graphite | Dark | `#141619` | `#1C1F24` | `#262A31` | `#F0F2F5` | Neutral studio dark gray |
| `OCEAN` | Ocean | Dark | `#0E1722` | `#152231` | `#1F3044` | `#EAF3FB` | Primary `#5BA4E6` |
| `SAGE` | Sage | Light | `#F4F7F3` | `#FFFFFF` | `#E4ECE3` | `#17221B` | Primary `#3E6F54` |
| `MATERIAL_DYNAMIC` | Material Dynamic | Auto | OS Dynamic | OS Dynamic | OS Dynamic | OS Dynamic | Android 12+ wallpaper / Desktop OS accent |
| `CUSTOM` | Custom | Dynamic | User ARGB | User ARGB | Derived `blendColor` | WCAG Auto | `customPrimaryArgb`, `customAccentArgb`, `customBackgroundArgb`, `customSurfaceArgb` |
| `FOLLOW_SYSTEM` | Follow System | Auto | `GOLDEN_LIGHT` / `MIDNIGHT_GLASS` | — | — | — | Follows OS dark/light |

**7 Accent Swatches (`AccentColorOption`):**
1. `LIME_GREEN` *(Default)* `#A3E635` (`#3E6B09` deep on light surfaces)
2. `GOLDEN_TAUPE` `#D4AF37` (`#8A6B12` deep on Golden Light)
3. `WARM_AMBER` `#DF963C`
4. `CHAMPAGNE_GOLD` `#BDB76B`
5. `SLATE_BLUE` `#6289B5`
6. `EMERALD_TEAL` `#3E9E82`
7. `CORAL_TERRACOTTA` `#D6735C`

### 3.3 Three-Tier Visual Effects (`VisualEffectsMode`)
- **`AUTOMATIC` *(Default)*:** Resolves to `PREMIUM_GLASS` on Android 12+ (`SDK >= 31`) normal RAM (or composited desktop GPUs), `BALANCED_GLASS` on older OS without hardware RenderEffect, and `PERFORMANCE` on low-RAM devices (`ActivityManager.isLowRamDevice` or headless/VM VNC desktop sessions).
- **`PREMIUM_GLASS`:** Translucent primary/secondary panels (`0.72f/0.56f` Android, `0.78/0.68` desktop), `18dp` (`16dp` token) blur, luminous `0.20f` glass border + top sheen highlight, `56dp` blurred radial background orbs, `1.0` motion scale.
- **`BALANCED_GLASS`:** Higher opacity (`0.84f/0.74f` Android, `0.88/0.82` desktop), `8dp` blur, lighter elevation, `0.65` motion scale, no background orb blur.
- **`PERFORMANCE`:** Solid opaque surfaces (`0.96f+` Android, `1.0` desktop), `0dp` blur, `0dp` drop shadow, instant/minimal transitions.

### 3.4 Surface, Typography, Navigation & Accessibility Tokens
- **Typography (`res/font/`):** `Plus Jakarta Sans` (Display/Headlines), `Inter` (Body/Labels), `JetBrains Mono` (`tnum` tabular numerals for IPs, SHA-256 prefixes, file sizes, CPU/RAM %, progress). Three `TextScaleOption` scales: `COMPACT` (`0.92f`), `DEFAULT` (`1.0f`), `COMFORTABLE` (`1.12f`).
- **Customization Enums:**
  - `CardStyleOption` (4): `TONAL`, `FLAT`, `OUTLINED`, `ELEVATED`
  - `CornerRadiusOption` (3): `SHARP` (`6dp/6dp`), `BALANCED` (`16dp/12dp`), `ROUNDED` (`24dp/20dp`)
  - `IconStyleOption` (2): `OUTLINED`, `FILLED`
  - `GridSpacingOption` (3): `EDGE_TO_EDGE` (`1dp/0dp`), `COMPACT` (`3dp/4dp`), `COMFORTABLE` (`6dp/10dp`)
  - `NavigationStyleOption` (3): `STANDARD` (docked bar), `COMPACT` (icon bar + pill underline), `FLOATING` (capsule pill bar + expandable Bento Quick-Modules drawer; maps cleanly to `ExpandableSidebar` `220px <-> 68px` on Desktop)
  - `AnimationIntensityOption` (3): `FULL`, `REDUCED`, `MINIMAL`
  - `GalleryLayoutMode` (3): `TIMELINE_GRID`, `COMPACT_GRID`, `MASONRY_STYLE`
  - `TimelineGroupingMode` (3): `DAY`, `MONTH`, `YEAR`
- **Adaptive `BentoGrid` Breakpoints:** `< 340dp` -> `1 col`, `340..599dp` -> `compactColumns (2)`, `600..899dp` -> `mediumColumns (3)`, `>= 900dp` -> `expandedColumns (4)`.
- **WCAG AA Contrast Engine (`Theme.kt` / `GlassSurfaceComponents.kt`):**
  - `compositeOver(fg, bg)` blends translucent glass colors over the effective background before measuring `wcagContrastRatio()`.
  - `accessibleForeground()`, `accessibleSecondaryForeground()`, and `accessibleAccentColor()` guarantee `>= 4.5:1` contrast across all `12 x 7` theme/accent combinations and arbitrary `CUSTOM` ARGB palettes.
  - System bar icons dynamically toggle via `enableEdgeToEdge(SystemBarStyle.dark/light)` in `MainActivity.kt`.
  - Overlay controls (media badges, album counts, slideshow bars, timeline floating date pill) enforce `0.68f–0.78f` scrims (`Color.Black.copy(alpha = ...)` + `Color.White`).

---

## 4. Complete 23 Modules (`AppModule`) & 17 Settings Categories (`SettingsCategory`)

### 4.1 23 Customizable Modules (`ThemeAndNavModels.kt`)
Hiding an optional module (`canHide = true`) removes only navigation shortcuts/hub tiles without deleting media, Vault blobs, sync rules, or pairings.

| Category | Module Enum | Title | Core (`!canHide`) | Primary Route / Host |
| :--- | :--- | :--- | :---: | :--- |
| `LIBRARY` | `PHOTOS` | Photos | **Yes** | `NavDestination.GALLERY` |
| `LIBRARY` | `ALBUMS` | Albums | No | `NavDestination.ALBUMS` |
| `LIBRARY` | `FOLDERS` | Folders | No | `NavDestination.FOLDERS` |
| `LIBRARY` | `PEOPLE` | People | No | `NavDestination.PEOPLE` |
| `LIBRARY` | `FAVORITES` | Favorites | No | Timeline filter |
| `LIBRARY` | `MEMORIES` | Memories | No | Recent 30 Days smart album |
| `LIBRARY` | `LOCATIONS` | Locations | No | `PhotoMapScreen` (MapLibre, OSM opt-in) |
| `LIBRARY` | `VIDEOS` | Videos | No | Timeline filter |
| `SECURITY` | `PRIVATE_VAULT` | Private Vault | No | `PrivateVaultScreen` |
| `ECOSYSTEM` | `PC_LIBRARY` | PC Library | No | `LibraryScope.PC` switcher |
| `ECOSYSTEM` | `PC_CONTROLLER` | PC Controller | No | `NavDestination.PC_CONTROLLER` |
| `ECOSYSTEM` | `BACKUP` | Backup | No | `NavDestination.SYNC` |
| `ECOSYSTEM` | `SYNCHRONIZATION` | Synchronization | No | `NavDestination.SYNC` |
| `ECOSYSTEM` | `AI_TASKS` | AI Tasks | No | `PcTaskWorkerScreen` |
| `ECOSYSTEM` | `WORKER_MANAGEMENT` | Worker Management | No | `PcTaskWorkerScreen` |
| `SYSTEM` | `STORAGE_ANALYSIS` | Storage Analysis | No | `MoreFoundationScreen` |
| `SYSTEM` | `DUPLICATE_MANAGEMENT` | Duplicate Management | No | `MoreFoundationScreen` |
| `SYSTEM` | `MEDIA_HEALTH` | Media Health | No | `PcTaskWorkerScreen` |
| `SYSTEM` | `PHOTO_EDITOR` | Photo Editor | No | `PhotoEditorScreen` |
| `SYSTEM` | `VIDEO_EDITOR` | Video Editor | No | `VideoEditorScreen` |
| `SYSTEM` | `APPLICATION_UPDATES` | Application Updates | No | `SelfUpdaterSheet` |
| `SYSTEM` | `NETWORK_DIAGNOSTICS` | Network Diagnostics | No | `Settings` / `PcControllerScreen` |
| `SYSTEM` | `SETTINGS` | Settings | **Yes** | `SettingsScreen` |

### 4.2 17 Settings Categories (`SettingsRegistry.kt`, `SettingsScreen.kt`)
Settings uses a two-level drill-down architecture (Level 1 scrollable category index with `19` instant-jump search entries + scroll restoration; Level 2 dedicated subpages with `BackHandler`).

1. **`THEME`** — Live Theme & Bento Preview card, **Reset to Midnight Glass Default** (confirmation dialog), 11 theme presets + `FOLLOW_SYSTEM`, 7 accent swatches, Custom Palette Studio (`CustomThemeColorEditor` ARGB + hue slider), `CardStyleOption`, `CornerRadiusOption`, `IconStyleOption`, `TextScaleOption`.
2. **`NAVIGATION`** — `NavigationStyleOption`, `startupTab`, link to `ModuleCustomizerSheet` (`pinnedNavDestinations` 2–5 tabs with `GALLERY` & `MORE` anchored, favorites, hide toggles).
3. **`GALLERY`** — `GalleryLayoutMode`, `TimelineGroupingMode`, grid columns (`2..6`), `GridSpacingOption`, `GallerySortOrder`, `showMediaBadges`, `showHiddenAlbums`, `trashRetentionDays` (`7, 15, 30, 60, 90`), quick links to Folders & Trash.
4. **`MEDIA_VIEWER`** — Fullscreen gesture info, Media3 ExoPlayer + Cast/DLNA status, transition motion indicator.
5. **`EDITORS`** — Non-destructive JPEG copy policy, Media3 Transformer video export engine, direct PC upload readiness.
6. **`CONNECTIONS`** — Controller status, `autoReconnectEnabled`, `onlineTaskManagerEnabled` (Port `8770`), quick link to PC Controller.
7. **`BACKUP_SYNC`** — `autoBackupEnabled`, `wifiOnlySync`, `chargingOnlyBackup`, `ConflictResolutionPolicy` (`KEEP_BOTH_AND_NOTIFY`, `PREFER_LOCAL`, `PREFER_REMOTE`, `ASK_USER`), link to Backup & Sync.
8. **`PEOPLE_AI`** — Synced profiles count, pending AI reviews count, active auto-download subscriptions count, link to People.
9. **`WORKERS`** — Registered worker count, online nodes, active queue tasks, link to Worker & Task Dashboard.
10. **`PRIVACY_SECURITY`** — `vaultAutoLockSeconds` (`0 = Immediate`, `30s`, `1m`, `3m`, `5m`), `osmTilesConsent` (OpenStreetMap opt-in, default `false`), link to Private Vault (PBKDF2 PIN + Biometrics).
11. **`STORAGE`** — `PhotoStudioStackedBarChart` (Photos / Videos / Trash), free/total bytes, disk cache bytes, Refresh, **Clear Cache** (confirmation dialog), Scan Duplicates.
12. **`PERFORMANCE`** — `VisualEffectsMode`, `PerformanceMode` (`AUTOMATIC`, `MAXIMUM`, `BALANCED`, `BATTERY_SAVER`, `ULTRA_BATTERY_SAVER`, `CUSTOM`), `AnimationIntensityOption`, `compactLayout`, `hapticsEnabled`.
13. **`NOTIFICATIONS`** — Android permission badge + deep link to Android Notification Channels (`photo_sync`, `app_updates`).
14. **`LANGUAGE`** — Active locale, bundled languages (`English`, `Tamil / தமிழ்`), deep link to `ACTION_APP_LOCALE_SETTINGS`.
15. **`UPDATES`** — Installed `versionName (versionCode)`, latest manifest release, launch `SelfUpdaterSheet`.
16. **`HELP_DIAGNOSTICS`** — Device model/SDK, storage/profile isolation mode, redacted `installationId` prefix (`8 chars + ***`), Run Connection Diagnostics probe, **Copy Diagnostic Report**, **Share Report** (`buildRedactedDiagnosticReport()` omits auth tokens, TLS pins, and Vault credentials).
17. **`ABOUT`** — App name, version, contract `1.1.1-ps7.0.0`, API `v1`, `installationType`, **Open-Source Licenses** dialog (`9` audited libraries).

---

## 5. Desktop Controller & Worker Network Protocol (`1.1.1-ps7.0.0`)

### 5.1 Ports, Discovery & Transport Security
| Channel | Port | Protocol | Security Invariant |
| :--- | :---: | :--- | :--- |
| Primary Mobile Controller API & SSE | `8765` | HTTPS (`TLSv1.3` / `TLSv1.2`) | Strict **64-char lowercase hex SHA-256 leaf fingerprint pinning** (`OkHttpClientFactory`, `PinnedOkHttpRegistry`). Non-loopback cleartext HTTP is rejected. |
| LAN Discovery Probe | `8766` | UDP Broadcast (`255.255.255.255` + active NIC broadcast) | Android sends `"PHOTOSTUDIO_DISCOVER_V1"`. PC responds with `{ip, port, name, version, protocol, cert_sha256}`. **Security rule:** Android treats UDP as untrusted host/port suggestion only and never auto-trusts UDP fingerprints. |
| Online Task Manager (Optional WAN/Tailscale) | `8770` | HTTPS only (`OnlineTaskManagerPolicy`) | **Blocked paths on port `8770`:** `/api/mobile/v1/private/*`, `/api/mobile/v1/media/download*`, `/api/mobile/v1/media/stream*`, `/private*`, `/vault*`. Allowed for `/health`, `/tasks`, `/workers`. |
| Offline Development Mock Server | `18765` | HTTP Loopback (`127.0.0.1`) | Strictly isolated (`isMockClient = true`, `X-PhotoStudio-Mock: true`), never usable on non-loopback IPs. |

### 5.2 QR Pairing, Manual Pairing & Session Pinning
- **QR JSON Schema (`QrPairingPayload`):**
  ```json
  {
    "service": "photostudio",
    "api_version": "v1",
    "host": "<controller-lan-ip>",
    "port": 8765,
    "code": "MOB-123456",
    "cert_sha256": "<64-char lowercase hex sha256 of leaf cert>",
    "cert_sha256_prefix": "<16..64 hex chars for legacy backward compatibility>"
  }
  ```
- **QR Bootstrap (`HttpDesktopApiClient.verifyQrAndCaptureFingerprint`):** Validates the QR `cert_sha256` or `cert_sha256_prefix` against `GET /health` leaf certificate, captures and persists the verified **full 64-character SHA-256** fingerprint in Keystore-encrypted `PairedSessionStore`, then calls `POST /pair`.
- **Manual Pairing:** Requires full 64-character SHA-256 fingerprint entered/verified by the user (`OkHttpClientFactory.createPinnedTlsClient`).
- **Profile Isolation (`ProfileEnvironmentDetector` + `PairRequest`):**
  - Sends unique `installation_id` (DataStore UUID) and `installation_type` (`"normal"` or `"secure_folder"`).
  - Desktop must create distinct device records and isolated backup folders per `(installation_id, installation_type)`.
- **Origin-Bound Header Injection (`PinnedOkHttpRegistry.newCall`):** Automatically attaches `X-PhotoStudio-Mobile-Device` and `X-PhotoStudio-Mobile-Token` for Coil thumbnails and Media3 streaming **only** when scheme + host + port strictly match the active session and TLS pinning succeeds.

### 5.3 Standard HTTP Headers & Status Semantics
- `X-PhotoStudio-Mobile-Device`: `<device_id>` (e.g. `mob_xxxxxxxxxxxx`)
- `X-PhotoStudio-Mobile-Token`: `<auth_token>`
- `X-PhotoStudio-Private-Auth`: `1` (Double-gate part 1)
- `X-PhotoStudio-Private-Session`: `<private_session>` short-TTL token (Double-gate part 2)
- `Last-Event-ID`: `<numeric_event_cursor>` for SSE resumption
- `X-PhotoStudio-Mock`: `true` (loopback fixture mode indicator only)
- **Expected Error Status Codes:**
  - `400 Bad Request`: Validation error (e.g., `POST /uploads/chunk` with `offset < 0`).
  - `401 Unauthorized`: Missing/invalid credentials, unapproved device, or revoked token -> UI prompts approval/re-pair.
  - `403 Forbidden`: Private vault double-gate failure or disabled opt-in capability (`/system/power`).
  - `404 Not Found`: Missing media/task/transfer/route.
  - `429 Too Many Requests`: Rate-limited (`Retry-After` backoff).

### 5.4 Chunked Resumable Uploads, 2-Way Sync, SSE & Self-Updater
- **Resumable Uploads (`SyncEngine`):**
  - Computes SHA-256 of local media stream, calls `POST /uploads/init` (`UploadInitRequest`).
  - If `deduplicated == true`, skips transfer cleanly.
  - Otherwise streams `application/octet-stream` chunks to `POST /uploads/chunk?upload_id=...&offset=...` using `chunk_size` (default `524_288` bytes, clamped `65_536..2_097_152`), persisting `transferredBytes` in Room `transfer_records` on each ACK.
  - Calls `POST /uploads/finalize` (`{upload_id, sha256}`) for server-side full SHA-256 verification. Never auto-deletes phone originals.
- **2-Way Sync & Tombstones:**
  - Fetches `/sync/rules`, submits local hashed inventory + local `sync_tombstones` to `POST /sync/diff`, applies remote tombstones non-destructively (updates local tracking without silent deletion), downloads missing remote items via `GET /media/download?id=...` with `Range: bytes=<offset>-`, and advances `sync_cursors` via `GET /sync/changes?cursor=<seq>`.
- **Live Events (`LiveEventsClient`):**
  - Connects to `GET /events/stream` (`Accept: text/event-stream`, read timeout `0ms`, `Last-Event-ID`).
  - Exponential backoff (`1.5s` up to `30s`) and automatic fallback after 2 consecutive stream failures to `GET /events/poll?cursor=<id>&limit=100` (`8s` cadence).
- **Double-Gated Private Vault (`PrivateVaultManager` + `/private/*`):**
  - Local Vault stores blobs in `context.filesDir/private_vault/blobs/` with `.nomedia`, Keystore AES-256-GCM (`photostudio_private_vault_v1`), PBKDF2-HMAC-SHA256 (`65_536` iterations) PIN, `BiometricPrompt`, and immediate lock on `onStop()` (or configured timer `0..300s`).
  - Remote PC vault requires desktop `private_authorized == true`, `POST /private/unlock` with `X-PhotoStudio-Private-Auth: 1` returning short-lived `private_session`, then `GET /private/library` with both headers.
- **Signed APK Self-Updater (`ApkUpdateManager`):**
  - Polls `GET /apk/manifest` (`internal` / `beta` / `stable`), downloads `GET /apk/download/{channel}` with `Range` resume, rejects downgrade (`versionCode < BuildConfig.VERSION_CODE`), verifies full file SHA-256 against manifest `sha256`, verifies `packageName == "com.photostudio.gallery"`, and verifies archive signing certificate SHA-256 matches installed signer (and manifest `signing_cert_sha256` if provided) before launching `FileProvider` install intent.

---

## 6. Complete Verified 56-Path OpenAPI Endpoint Matrix (`/api/mobile/v1`)

All **56 URL paths** (**62 HTTP operations**) below are defined verbatim in `docs/integration/openapi.yaml` and implemented in `core/network/DesktopApiClient.kt`:

| # | Method | Path | Auth Headers | Request / Query Parameters | Response DTO |
| :-: | :---: | :--- | :--- | :--- | :--- |
| 1 | `GET` | `/health` | None | — (also QR TLS bootstrap) | `HealthResponse` (`status`, `mock`, `api_version`, `controller_version`) |
| 2 | `GET` | `/openapi.json` | None | — | Live OpenAPI 3.0 JSON (`56` paths, `info.version`) |
| 3 | `POST` | `/pair` | `MOB-XXXXXX` code | `PairRequest` (`code`, `device_name`, `device_model`, `os_version`, `installation_id`, `installation_type`, `apk_version`) | `PairResponse` (`device_id`, `auth_token`, `backup_dest_dir`, `approval_status`, `permissions`, `controller_version`, `api_version`, `installation_type`) |
| 4 | `GET` | `/capabilities` | Device + Token | — | `CapabilitiesResponse` (`features`, `planned_features`, versions) |
| 5 | `POST` | `/auth/renew` | Device + Token | `{}` | `TokenRenewResponse` (`auth_token`, `device_id`, `renewed_at`) |
| 6 | `POST` | `/auth/revoke` | Device + Token | `{}` | `AuthRevokeResponse` (`status`, `revoked`) |
| 7 | `GET` | `/info` | Device + Token | — | `ControllerInfoResponse` (`hostname`, `library_root`, `total_media`, `total_favourites`, `private_authorized`, `storage_free_bytes`, `storage_total_bytes`) |
| 8 | `GET` | `/library` | Device + Token | `?limit=&offset=` | `RemoteLibraryPage` (`items: List<RemoteMediaItem>`, `limit`, `offset`, `total`) |
| 9 | `GET` | `/favourites` | Device + Token | `?limit=&offset=` | `RemoteLibraryPage` |
| 10 | `GET` | `/search` | Device + Token | `?q=&limit=&offset=` | `RemoteLibraryPage` |
| 11 | `GET` | `/media/{id}` | Device + Token | Path `id` | `RemoteMediaDetailResponse` (EXIF map, `person_tags`, `albums`) |
| 12 | `GET` | `/thumbnails/{id}` | Device + Token | Path `id` | JPEG / WebP image bytes |
| 13 | `GET` | `/media/stream/{id}` | Device + Token | Path `id`, optional `Range` | `206 Partial Content` media stream |
| 14 | `GET` | `/media/download` | Device + Token | `?id=`, optional `Range` | Original media file bytes (`200` / `206`) |
| 15 | `POST` | `/media/edited` | Device + Token | `multipart/form-data`: `original_media_id?`, `filename`, `file` | `EditedMediaUploadResponse` (`media_id`, `path`, `original_preserved`) |
| 16 | `GET` | `/folders` | Device + Token | — | `RemoteFoldersResponse` (`folders: List<RemoteFolderDto>`) |
| 17 | `GET` | `/albums` | Device + Token | — | `RemoteAlbumsResponse` (`albums: List<RemoteAlbumDto>`) |
| 18 | `POST` | `/albums` | Device + Token | `CreateOrRenameAlbumRequest` (`album_id?`, `name`) | `RemoteAlbumDto` |
| 19 | `POST` | `/albums/items` | Device + Token | `AlbumItemsMutationRequest` (`album_id`, `action: add\|remove`, `media_ids`) | `AlbumItemsMutationResponse` (`status`, `album_id`, `item_count`) |
| 20 | `POST` | `/media/move` | Device + Token | `MediaMoveRequest` (`media_ids`, `target_folder`) | `MediaMoveResponse` (`status`, `moved`, `target_folder`) |
| 21 | `GET` | `/people` | Device + Token | — | `PeopleListResponse` (`people: List<PersonProfileDto>`) |
| 22 | `GET` | `/people/groups` | Device + Token | — | `PersonGroupsResponse` (`groups: List<PersonGroupDto>`) |
| 23 | `POST` | `/people/groups` | Device + Token | `PersonGroupMutationRequest` (`action: create\|rename\|assign\|delete`, `group_id?`, `name?`, `person_ids`) | `PersonGroupDto` |
| 24 | `GET` | `/people/references` | Device + Token | `?person_id=` | `PersonReferencesResponse` (`references: List<PersonReferenceDto>`) |
| 25 | `POST` | `/people/references` | Device + Token | `PersonReferenceMutationRequest` (`person_id`, `action: add\|quarantine\|remove\|verify`, `media_id?`, `face_idx?`, `reference_id?`) | `PersonReferenceDto` |
| 26 | `POST` | `/people/profile/verify` | Device + Token | `PersonProfileVerifyRequest` (`person_id`, `action`) | `PersonProfileVerifyResponse` (`quarantined_count`, `rebuilt_embeddings`, `message`) |
| 27 | `GET` | `/people/subscriptions` | Device + Token | — | `PersonSubscriptionsResponse` (`subscriptions: List<PersonSubscriptionDto>`) |
| 28 | `POST` | `/people/subscriptions` | Device + Token | `UpdatePersonSubscriptionRequest` (`person_id`, `auto_download`, `wifi_only`) | `PersonSubscriptionDto` |
| 29 | `GET` | `/reviews/pending` | Device + Token | Optional `?person_id=` | `PendingReviewsResponse` (`reviews: List<PendingReviewDto>`, `total`) |
| 30 | `POST` | `/reviews/decide` | Device + Token | `ReviewDecisionRequest` (`review_id`, `decision: confirm\|reject\|undo`) | `ReviewDecisionResponse` |
| 31 | `POST` | `/reviews/bulk` | Device + Token | `BulkReviewRequest` (`action`, `review_ids`, `person_id?`, `album_id?`) | `BulkReviewResponse` (`status`, `affected`, `task_id?`) |
| 32 | `GET` | `/tasks` | Device + Token | — | `TasksListResponse` (`tasks: List<RemoteTaskDto>`) |
| 33 | `POST` | `/tasks` | Device + Token | `CreateTaskRequest` (`stage`, `scan_scope`, `target_path?`, `worker_id?`) | `RemoteTaskDto` |
| 34 | `POST` | `/tasks/{task_id}/action` | Device + Token | `TaskActionRequest` (`action: pause\|resume\|cancel\|retry`) | `RemoteTaskDto` |
| 35 | `GET` | `/workers` | Device + Token | — | `WorkersListResponse` (`workers: List<WorkerStatusDto>`) |
| 36 | `POST` | `/workers/wol` | Device + Token | `WolRequest` (`worker_id`, `mac_address?`) | `WolResponse` (`status`, `worker_id`) |
| 37 | `POST` | `/uploads/init` | Device + Token | `UploadInitRequest` (`filename`, `relative_path`, `total_size`, `sha256`, `mime_type?`, `date_taken_ms?`) | `UploadInitResponse` (`upload_id`, `deduplicated`, `existing_media_id?`, `received_bytes`, `chunk_size`) |
| 38 | `POST` | `/uploads/chunk` | Device + Token | `?upload_id=&offset=` (`>= 0`), binary `application/octet-stream` body | `UploadChunkResponse` (`upload_id`, `received_bytes`, `complete`) |
| 39 | `POST` | `/uploads/finalize` | Device + Token | `UploadFinalizeRequest` (`upload_id`, `sha256`) | `UploadFinalizeResponse` (`status`, `media_id?`, `path?`, `sha256?`) |
| 40 | `POST` | `/transfers/preview` | Device + Token | `TransferPreviewRequest` (`media_ids`, `person_id?`, `folder?`) | `TransferPreviewResponse` (`file_count`, `total_bytes`, `items`) |
| 41 | `GET` | `/transfers/history` | Device + Token | — | `TransferHistoryResponse` (`transfers: List<TransferHistoryItem>`) |
| 42 | `POST` | `/transfers/{transfer_id}/cancel` | Device + Token | Path `transfer_id`, body `{}` | `TransferCancelResponse` (`transfer_id`, `status`) |
| 43 | `POST` | `/sync/diff` | Device + Token | `SyncDiffRequest` (`cursor`, `local_items`, `tombstones`) | `SyncDiffResponse` (`cursor`, `to_upload`, `to_download`, `tombstones`, `conflicts`) |
| 44 | `GET` | `/sync/changes` | Device + Token | `?cursor=` | `SyncChangesResponse` (`cursor`, `next_cursor`, `has_more`, `changes`) |
| 45 | `GET` | `/sync/rules` | Device + Token | — | `SyncRulesResponse` (`rules: List<SyncRuleDto>`) |
| 46 | `POST` | `/sync/rules` | Device + Token | `CreateSyncRuleRequest` (`folder_path`, `direction`, `wifi_only`, `enabled`) | `SyncRuleDto` |
| 47 | `GET` | `/relay/pending` | Device + Token | — | `RelayPendingResponse` (`items: List<RelayItemDto>`) |
| 48 | `POST` | `/relay/stage` | Device + Token | `RelayStageRequest` (`media_id`, `target_device_id?`) | `RelayStageResponse` (`status`, `relay_id`) |
| 49 | `GET` | `/events/stream` | Device + Token | Optional `Last-Event-ID` header | `text/event-stream` (`LiveEventDto` JSON payloads) |
| 50 | `GET` | `/events/poll` | Device + Token | `?cursor=&limit=` | `EventsPollResponse` (`last_event_id`, `has_more`, `events`) |
| 51 | `POST` | `/private/unlock` | Device + Token + `X-PhotoStudio-Private-Auth: 1` | `PrivateUnlockRequest` (`pin?`, `reason`) | `PrivateUnlockResponse` (`private_session`, `expires_at?`, `ttl_seconds`) |
| 52 | `GET` | `/private/library` | Device + Token + `Private-Auth: 1` + `Private-Session` | `?limit=&offset=` | `RemoteLibraryPage` (`403` on double-gate failure) |
| 53 | `GET` | `/storage` | Device + Token | — | `StorageSummaryResponse` (`free_bytes`, `total_bytes`, `used_bytes`, `backup_used_bytes`, `library_path?`) |
| 54 | `GET` | `/media_health` | Device + Token | — | `MediaHealthResponse` (`total_files`, `healthy_files`, `corrupt_files`, `missing_thumbnails`, `duplicate_groups`) |
| 55 | `GET` | `/trash` | Device + Token | — | `TrashListResponse` (`items: List<RemoteMediaItem>`) |
| 56 | `POST` | `/trash/move` | Device + Token | `TrashMutationRequest` (`media_ids`) | `TrashMutationResponse` (`status`, `affected`) |
| 57 | `POST` | `/trash/restore` | Device + Token | `TrashMutationRequest` (`media_ids`) | `TrashMutationResponse` (`status`, `affected`) |
| 58 | `GET` | `/diagnostics` | Device + Token | — | `DiagnosticsResponse` (`controller_status`, `schema_version`, `uptime_seconds`, `watchdog_active`, `active_workers`, `pending_tasks`, `details`) |
| 59 | `GET` | `/reports/summary` | Device + Token | — | `ReportSummaryResponse` (`generated_at`, `total_media`, `total_people`, `total_albums`, `storage_used_bytes`, `summary_text`) |
| 60 | `GET` | `/apk/manifest` | Device + Token | — | `ApkManifestResponse` (`channel`, `latest`, `releases`) |
| 61 | `GET` | `/apk/download/{channel}` | Device + Token | Path `channel` (`internal\|beta\|stable`), optional `Range` | `application/vnd.android.package-archive` bytes |
| 62 | `POST` | `/apk/upload` | Device + Token | `ApkUploadRequest` (`channel`, `version_name`, `version_code`, `sha256`, `release_notes`) | `ApkManifestResponse` |

**Proposed Future Extension (Opt-in Only, Not in Frozen 56-Path Spec):**
- `POST /api/mobile/v1/system/power` (`{"action": "sleep"|"shutdown"}`) — Disabled (`403`) by default unless desktop security settings explicitly opt in, `permissions.allow_power_control == true`, `capabilities.system_power_control == true`, rate-limited (`429`), and audit-logged.

---

## 7. Compatibility & Integration Verification Matrix

This matrix strictly separates checks executed in the Android workspace from checks that require the live Ubuntu Controller and Windows Workers environment.

### 7.1 Executed & Verified in Android Build Workspace
| Verification Check | Scope & Outcome |
| :--- | :--- |
| Gradle Debug Build (`:app:assembleDebug`) | **PASSED** (`0.2.0-rc2`, `versionCode = 3`, Debug APK `150,340,170` bytes, SHA-256 `164365ebdd9d6a2216f3105483f52458fd5cbc87f92bf4250c5159c8ccf330f7`) |
| JVM Unit Test Suite (`:core:model`, `:core:security`, `:core:media`, `:core:network`, `:app`) | **49 / 49 PASSED** across 12 test classes (`ModelContractTest`, `AppPreferencesDefaultsTest`, `GalleryUnitTest`, `MediaCapabilityLogicTest`, `ContractMockDesktopApiClientTest`, `OnlineTaskManagerPolicyTest`, `ExampleUnitTest`, `Phase1To13FeatureUnitTest`, `SettingsReorganizationAndContrastTest`, `Step4FeatureSecurityUnitTest`, `SyncAndSecurityUnitTest`, `ThemeAndNavDesignSystemTest`) |
| Android Lint (`:app:lintDebug`) | **PASSED** (`0` errors, `0` actionable warnings) |
| Standalone Archive Build Check | **PASSED** (extracted clean source archive + temporary debug keystore rebuilt cleanly) |
| Desktop Design Script Check | `docs/design/design-tokens.json` validated (`2.0.0`); `photostudio_theme.py` & `glass_widgets.py` compiled via `python3 -m py_compile` |

### 7.2 Requires Live Ubuntu Controller & Windows Worker Integration Testing
When building/running the Ubuntu Controller and Windows Worker applications in your desktop AI Studio workspace, validate these end-to-end scenarios against the Android `0.2.0-rc2` client:

| Integration Scenario | Verification Target |
| :--- | :--- |
| UDP Discovery (`8766`) & QR Pairing (`8765`) | Ubuntu controller responds to `PHOTOSTUDIO_DISCOVER_V1`; QR includes `cert_sha256` (64-char) + `cert_sha256_prefix`; `/pair` creates isolated `normal` vs `secure_folder` records |
| Strict TLS Pinning & Mismatch Rejection | Manual pairing rejects non-64-char pins; rotated/mismatched server cert triggers `CertificateException` cleanly |
| Token Rotation & Device Revocation | `/auth/renew` updates Keystore token; `/auth/revoke` returns `401` on subsequent requests and triggers unpair prompt |
| Browsing, Thumbnails, EXIF & Media3 Streaming | `/library`, `/favourites`, `/search`, `/thumbnails/{id}` (Coil `Call.Factory`), `/media/{id}`, `/media/stream/{id}` (`206` Range playback in ExoPlayer) |
| Non-Destructive Edits & Organization | `/media/edited` multipart upload preserves original; `/albums`, `/albums/items`, `/media/move`, `/trash`, `/trash/restore` update SQLite cleanly |
| Resumable Chunked Upload & Range Download | `/uploads/init` SHA-256 deduplication; `/uploads/chunk` resume + negative offset `400`; `/uploads/finalize` hash check; `/media/download?id=` `206` resume |
| Two-Way Sync, Rules & Conflict Resolution | `/sync/rules`, `/sync/diff`, `/sync/changes`, `/transfers/preview`, `/transfers/history`, `/transfers/{id}/cancel`, `/relay/pending`, `/relay/stage` |
| People, Face References & AI Reviews | `/people`, `/people/groups`, `/people/references` (`face_idx`), `/people/profile/verify`, `/reviews/pending`, `/reviews/decide`, `/reviews/bulk`, `/people/subscriptions` |
| AI Tasks, Windows/Linux Workers & Live SSE | `/tasks` (`scan_scope`), `/tasks/{id}/action`, `/workers` telemetry (CPU/RAM/cooling), `/workers/wol` relay to Windows nodes, `/events/stream` (`Last-Event-ID`) & `/events/poll` |
| Private Vault Double-Gate | `/private/unlock` (`X-PhotoStudio-Private-Auth: 1`) + `/private/library` (`Private-Session` token) + `403` when either gate or desktop `private_authorized` fails |
| Online Task Manager (`8770`) | Allowed `/health`, `/tasks`, `/workers` over HTTPS `:8770`; strict block of `/private/*`, `/media/download*`, `/media/stream*` |
| Signed APK Self-Updater | `/apk/manifest` + `/apk/download/{channel}` verified against matching SHA-256 and signing certificate |
