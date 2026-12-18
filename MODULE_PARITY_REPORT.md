# PhotoStudio V9 — Customizable Modules Parity Report (23 Android RC2 Base Modules + Dedicated Video to Picture = 24 Modules)

## 1. Module Inventory & Safety Locks

All 23 base Android RC2 modules plus the dedicated **Video to Picture** module (**24 total modules**) are implemented in `/src/store/usePhotoStudioStore.ts` (`createDefaultModules()`) and verified by `src/tests/parity.test.ts`:

| # | Module ID (`NavSection`) | Display Label | Group | Default Enabled | Default Pinned | Core Safety Lock (`lockedCore`) |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: |
| 1 | `Home` | Home Bento | `LIBRARY` | `true` | `true` | **`true`** |
| 2 | `Photos` | Photos | `LIBRARY` | `true` | `true` | **`true`** |
| 3 | `Videos` | Videos | `LIBRARY` | `true` | `false` | `false` |
| 4 | `Timeline` | Timeline | `LIBRARY` | `true` | `false` | `false` |
| 5 | `Albums` | Albums | `LIBRARY` | `true` | `true` | `false` |
| 6 | `People` | People | `LIBRARY` | `true` | `true` | `false` |
| 7 | `Favourites` | Favourites | `LIBRARY` | `true` | `false` | `false` |
| 8 | `Folders` | Folders | `LIBRARY` | `true` | `false` | `false` |
| 9 | `AI Face` | AI Face Review | `AI & ECOSYSTEM` | `true` | `true` | `false` |
| 10 | `Task Manager` | Task Manager | `AI & ECOSYSTEM` | `true` | `false` | `false` |
| 11 | `Operations Center` | Operations Center | `AI & ECOSYSTEM` | `true` | `true` | **`true`** |
| 12 | `Connected Devices` | Windows Workers | `AI & ECOSYSTEM` | `true` | `false` | `false` |
| 13 | `Mobile Devices` | Android Sync | `AI & ECOSYSTEM` | `true` | `false` | `false` |
| 14 | `Online Task Manager` | Online Task Mgr | `AI & ECOSYSTEM` | `true` | `false` | `false` |
| 15 | **`Video to Picture`** | **Video to Picture** | **`TOOLS`** | **`true`** | **`true`** | **`false`** |
| 16 | `Editor` | Photo & Video Editor | `TOOLS` | `true` | `false` | `false` |
| 17 | `Duplicates` | Duplicates | `TOOLS` | `true` | `false` | `false` |
| 18 | `Media Health` | Media Health | `TOOLS` | `true` | `false` | `false` |
| 19 | `Trash` | Trash | `TOOLS` | `true` | `false` | **`true`** |
| 20 | `Storage` | Storage & Drives | `MANAGEMENT` | `true` | `false` | `false` |
| 21 | `Private Album` | Private Vault | `MANAGEMENT` | `true` | `false` | **`true`** |
| 22 | `Sorting` | AI & Manual Sorting | `MANAGEMENT` | `true` | `false` | `false` |
| 23 | `Settings` | Settings | `MANAGEMENT` | `true` | `true` | **`true`** |
| 24 | `Help` | System & Parity | `MANAGEMENT` | `true` | `false` | `false` |

---

## 2. Customization & Safety Invariants Verified

1. **Core Safety Locks**: `Home`, `Photos`, `Operations Center`, `Trash`, `Private Album`, and `Settings` have `lockedCore: true` so users cannot accidentally lock themselves out of navigation, recovery, encrypted vault access, or settings.
2. **Enable / Disable / Pin / Reorder**: All non-locked modules (including `Video to Picture`) can be toggled, pinned to the top quick-access rail, reordered up/down, and reset to defaults in Settings -> Category 2 (`Module Customization`).
3. **11 Customizable Bento Dashboard Cards**: Verified in `createDefaultDashboardCards()` with show/hide and reorder support.
