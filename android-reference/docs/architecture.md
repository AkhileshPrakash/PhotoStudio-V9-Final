# PhotoStudio Android — Architecture Specification (Phases 1–10)

## 1. Selected Foundation & Approach
PhotoStudio uses a **native Kotlin + Jetpack Compose** 5-module architecture built on AGP `9.5.3` / Kotlin `2.4.21` / Material 3 (`compileSdk = 37`, `targetSdk = 37`, `minSdk = 28`):
- **Whole-app forks rejected** (`ReFra`/`GrapheneOS` requires API 30+, `Fossify` uses XML + GPL-3.0, `Aves` is Flutter, `Syncthing` is archived MPL-2.0 with incompatible protocol).

## 2. Modular Structure (5-Module Layout)
1. **`:core:model`** (Pure JVM Kotlin)
   - Domain models (`MediaItem`, `Album`, `DeviceCapabilities`, `GalleryFilterState`), theme/nav enums, and V7.0.0 contract DTOs (`ContractVersion = 1.1.1-ps7.0.0`, 56 OpenAPI endpoints).
2. **`:core:security`** (Android Library)
   - `KeystoreCryptoManager`: Android Keystore AES-256-GCM authenticated encryption (API 28+).
   - `ProfileEnvironmentDetector`: Separates personal profile from isolated profiles (Samsung Secure Folder) with distinct installation IDs, device tokens, DataStore preferences, Room DB, and `.nomedia` vault storage.
   - `PrivateVaultManager`: PBKDF2-HMAC-SHA256 PIN verification + AES-256-GCM encrypted vault files + decrypted in-memory bitmap preview (`auto-locked on onStop()`).
   - `PairedSessionStore` & `AppPreferencesRepository`: DataStore Preferences + Keystore-wrapped credentials + short-TTL PC private session state.
3. **`:core:media`** (Android Library)
   - `AndroidCapabilityProvider` & `MediaPermissionHelper`: API 28–37+ capability flags & scoped media permissions (`READ_MEDIA_VISUAL_USER_SELECTED`, API 28 `WRITE_EXTERNAL_STORAGE`).
   - `PhotoStudioDatabase`: Room DB (`version = 3`, non-destructive `MIGRATION_1_2` & `MIGRATION_2_3`, exported schemas in `core/media/schemas/`) for `local_media`, `logical_albums`, `saf_folders`, `paired_pcs`, `sync_queue`, `sync_rules`, `sync_cursors`, `sync_tombstones`, `transfer_records`, and `people_cache`.
   - `DeviceMediaScanner`, `ExifReader`, `MediaFileActions`, `LocalGalleryRepository`: Paging 3 + `@RawQuery` catalog, SAF trees, EXIF GPS parsing, and API 28–37+ mutations.
4. **`:core:network`** (Android Library)
   - `UdpDiscoveryManager`: Manual-triggered UDP `8766` LAN discovery (`PHOTOSTUDIO_DISCOVER_V1`, zero startup polling).
   - `OkHttpClientFactory` & `PinnedOkHttpRegistry`: TLS 1.2+ SHA-256 certificate prefix pinning + per-origin auth header injection.
   - `DesktopApiClient`, `HttpDesktopApiClient`, `ContractMockDesktopApiClient`, `LiveEventsClient`, `LanNetworkMonitor`: All 56 OpenAPI endpoints, chunked resumable upload, HTTP Range download/streaming, SSE (`Last-Event-ID`) with bounded `/events/poll` fallback, and unmetered Wi-Fi LAN gating.
5. **`:app`** (Android Application)
   - `PhotoStudioApp` (`@HiltAndroidApp`, `NotificationChannels`, Coil 3 `SingletonImageLoader`).
   - `MainActivity` (`FragmentActivity` for `BiometricPrompt`, `onStop()` vault lock, `OpenDocument` PDF picker, APK installer).
   - `sync/` (`SyncEngine`, `BackupSyncWorker`, `LiveEventCoordinator`, `HttpDesktopApiClientAdapter`).
   - `ui/` (`Gallery`, `Albums`, `People`, `Folders`, `PC Controller`, `Sync`, `Private Vault`, `PhotoEditor`, `VideoEditor`, `Slideshow/Compare`, `PhotoMap`, `DocumentViewer`, `ApkUpdateSheet`, `More`).
   - `widget/` (`PhotoStudioGlanceWidget` / `PhotoStudioWidgetReceiver`) & `tile/` (`BackupQuickTileService`).

## 3. Source of Truth & Processing Boundaries
- **Phone Authority:** Local `MediaStore`, SAF folders, local Trash, local encrypted vault, and per-installation preferences.
- **PC / Worker Authority:** PC media library, People groups/profiles, face detection/embeddings/recognition, AI task scheduling, and worker telemetry.
- **Zero On-Device Face AI / OCR:** No face ML or OCR models are bundled in the Android APK.
