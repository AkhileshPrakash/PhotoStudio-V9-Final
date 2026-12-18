# PhotoStudio V9 — Cross-Device Settings Synchronization Protocol

## 1. Security & Privacy Boundary

Settings synchronization is **strictly opt-in** (`settings.settingsSync.enabled = false` by default) and requires an authenticated TLS session (`X-PhotoStudio-Mobile-Device` + `X-PhotoStudio-Mobile-Token` with certificate pinning).

### Allowed Safe Preferences (Syncable)
- `themeId` (e.g. `midnight_glass`)
- `accentId` (e.g. `lime_pulse`)
- `gallerySort` & `defaultTimeScope`
- `dashboardCards` visibility & order
- `modules` enabled/pinned/order (excluding core security locks)
- Logical album display & favourite preferences

### Explicitly Prohibited (NEVER Synchronized)
- Vault passwords, PBKDF2 salts, AES-GCM encryption keys, biometric/PIN state
- Device authentication tokens (`auth_token`, `private_session_token`)
- Hardware/OS-specific paths (`mediaRootPath`, `dbLocation`, `cacheLocation`, `modelDirPath`)
- Hardware limits (`cpuLimitPercent`, `ramLimitMb`, `maxWorkerThreads`, `cacheLimitMb`, `hardwareAcceleration`, `renderingMode`)
- Platform-specific permissions, autostart/tray toggles, and local bind hosts

## 2. Additive API Contract (`/api/mobile/v1/preferences/sync`)

Backward-compatible additive endpoint on the Ubuntu controller (advertised via `GET /api/mobile/v1/capabilities` under `features: ["preferences_sync_v1"]` so older Android RC2 builds continue connecting cleanly without errors):

```json
{
  "schema_version": 1,
  "device_id": "mob_m51_normal",
  "updated_at": "2026-12-07T08:30:00Z",
  "conflict_strategy": "newest_wins",
  "preferences": {
    "themeId": "midnight_glass",
    "accentId": "lime_pulse",
    "gallerySort": "date_desc",
    "defaultTimeScope": "all"
  }
}
```

## 3. Conflict Resolution & Per-Device Overrides
- Supported strategies: `newest_wins` (default), `desktop_wins` (Ubuntu authoritative), `ask_manual`.
- Each device retains local override toggles in `Settings → Category 15 (Cross-Device Settings Sync)` so users can opt out of individual preference groups (e.g., keep Compact density on a laptop while using Comfortable on Ubuntu desktop).
