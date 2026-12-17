# PhotoStudio — Module Customization Specification

**Source Files:**
- `core/model/src/main/kotlin/com/photostudio/core/model/ThemeAndNavModels.kt` (`AppModule`, `ModuleCategory`)
- `core/security/src/main/kotlin/com/photostudio/core/security/AppPreferencesRepository.kt`
- `app/src/main/java/com/photostudio/gallery/ui/ModuleCustomizerSheet.kt`
- `app/src/main/java/com/photostudio/gallery/ui/MoreFoundationScreen.kt`

---

## 1. Non-Destructive Visibility Guarantee
Hiding any module adds its `AppModule` key to `hiddenModules` in DataStore preferences:
- **Zero Data Loss:** Hiding a module strictly hides its UI entry points (Hub shortcuts, optional tabs, quick launch chips). Local photos/videos, Room albums, SAF permissions, encrypted `.nomedia` Vault items, Sync rules, and PC pairings remain completely intact and immediately reappear if re-enabled.
- **Core Invariants (`canHide == false`):** `PHOTOS` (`GALLERY`) and `SETTINGS` cannot be hidden so the user is never locked out of their media or configuration.

---

## 2. Complete 23-Module Registry (`AppModule`)

### Library & Curated (`ModuleCategory.LIBRARY`)
1. `PHOTOS` — Core Timeline Grid *(non-hideable, pinned to `GALLERY`)*
2. `ALBUMS` — Logical, Device & Smart Albums (`ALBUMS`)
3. `FOLDERS` — Storage Buckets & SAF / SD Trees (`FOLDERS`)
4. `PEOPLE` — Face Clusters & AI Verification (`PEOPLE`)
5. `FAVORITES` — Quick filter shortcut on Timeline
6. `MEMORIES` — Recent 30 Days Smart Album shortcut
7. `LOCATIONS` — Photo Locations Map (`PhotoMapScreen`)
8. `VIDEOS` — Video filter shortcut on Timeline

### Privacy & Vault (`ModuleCategory.SECURITY`)
9. `PRIVATE_VAULT` — AES-256-GCM Local Vault & PC Double-Gate Session

### PC & AI Operations (`ModuleCategory.ECOSYSTEM`)
10. `PC_LIBRARY` — Remote PC Library Mode Switch
11. `PC_CONTROLLER` — LAN Pairing, TLS Pinning & Controller Dashboard (`PC_CONTROLLER`)
12. `BACKUP` — Auto-Backup Policies (`SYNC`)
13. `SYNCHRONIZATION` — Rules, Transfers & LAN Relay (`SYNC`)
14. `AI_TASKS` — Face Scan Tasks Launch & Monitor (`PC_CONTROLLER` Ops)
15. `WORKER_MANAGEMENT` — Distributed Worker CPU/RAM/Cooling & WoL (`PC_CONTROLLER` Ops)

### Tools & System (`ModuleCategory.SYSTEM`)
16. `STORAGE_ANALYSIS` — Storage Stacked Chart & Breakdown (`MORE` Hub)
17. `DUPLICATE_MANAGEMENT` — Local Duplicate SHA-256 Scan (`MORE` Hub)
18. `MEDIA_HEALTH` — Remote Controller Media Integrity Summary (`PC_CONTROLLER` Ops)
19. `PHOTO_EDITOR` — Crop, Markup, Filter, Color Adjust & Export
20. `VIDEO_EDITOR` — Media3 Trim, Audio Mute, Rotate & Export
21. `APPLICATION_UPDATES` — Signed APK Self-Updater (`SelfUpdaterSheet`)
22. `NETWORK_DIAGNOSTICS` — Capability & Controller Network Probes (`MORE` Hub / Settings)
23. `SETTINGS` — 19-Category Searchable Preferences *(non-hideable)*

---

## 3. Customizer Actions (`ModuleCustomizerSheet` via `GlassBottomSheet`)
1. **Show / Hide Modules:** Per-module Switch for the 21 optional modules (automatically filters both the More Bento Hub and the Floating Capsule Bento Quick-Modules drawer).
2. **Pin Favorite Modules to More Hub & Floating Drawer:** Star toggle updates `favoriteModules` rendered as `ExpandableNavigationItem` cards in `MoreFoundationScreen` and quick shortcuts in the expandable floating dock.
3. **Customize Bottom Navigation / Rail:** Pin or unpin `NavDestination` items (`2`–`6` recommended) and reorder them via Move Up / Move Down controls.
4. **Startup Tab & Compact Layout:** Choose initial launch destination (`startupTab`) and toggle condensed spacing (`compactLayout`).
