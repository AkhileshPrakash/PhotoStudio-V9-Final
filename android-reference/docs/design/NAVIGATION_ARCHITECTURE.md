# PhotoStudio — Expandable Floating & Adaptive Navigation Architecture

**Primary Source Files:**
- `app/src/main/java/com/photostudio/gallery/ui/NavigationComponents.kt`
- `app/src/main/java/com/photostudio/gallery/ui/PhotoStudioRootScreen.kt`
- `core/model/src/main/kotlin/com/photostudio/core/model/ThemeAndNavModels.kt`
- `core/security/src/main/kotlin/com/photostudio/core/security/AppPreferencesRepository.kt`

---

## 1. Destinations & Default Layout

PhotoStudio organizes top-level navigation across 7 `NavDestination` targets (`GALLERY`, `ALBUMS`, `PEOPLE`, `FOLDERS`, `PC_CONTROLLER`, `SYNC`, `MORE`).

**Default Bottom Navigation Bar (`DEFAULT_PINNED_TABS`):**
1. **Photos** (`NavDestination.GALLERY`)
2. **Albums** (`NavDestination.ALBUMS`)
3. **People** (`NavDestination.PEOPLE`)
4. **PC** (`NavDestination.PC_CONTROLLER`)
5. **More** (`NavDestination.MORE`)

Users can unpin, add (`FOLDERS`, `SYNC`), or reorder pinned destinations inside **Module & Navigation Customizer** (`ModuleCustomizerSheet`). Destinations hidden via `hiddenModules` are filtered from active tabs (except non-hideable `GALLERY` and `MORE`).

---

## 2. Expandable Floating Glass Capsule & Adaptive Chrome

- **Compact & Medium Width (`screenWidthDp < 840`):**
  - `PhotoStudioBottomNavigation` defaults to **`NavigationStyleOption.FLOATING`**:
    - Translucent dark-glass capsule anchored above `navigationBarsPadding()` (`RoundedCornerShape(999.dp)` with `glassContainerColor(isNav = true)` and `glassBorderStroke()`).
    - **Circular icon containers** for each pinned destination paired with a **Lime-Green `SelectionPill`** active indicator and crisp dark `#0B1304` foreground.
    - **Expandable Quick-Modules Drawer:** A circular expand/collapse chevron button on the floating pill opens an animated glass **Bento Quick-Modules panel** directly above the dock for one-tap access to quick modules (Favorites, Vault, Map, Photo Editor, Video Editor, PC Sync, Module Customizer) filtered by `hiddenModules`.
  - Also preserves **`STANDARD`** (M3 `NavigationBar`) and **`COMPACT`** (slender glass bottom strip) options in Settings / Customizer.
- **Expanded Width (`screenWidthDp >= 840.dp`, Tablets / Foldables / Landscape):**
  - Replaces bottom navigation with a glass **`PhotoStudioNavigationRail`** on the leading edge featuring circular icon wells and lime-green selected pill indicators.

---

## 3. Top Workspace Glass Toolbar & Global Search
`PhotoStudioTopBar` wraps Material 3 `TopAppBar` with translucent `glassContainerColor(isNav = true)` over `GlassBackdropCanvas` and provides:
- **Brand Title & Active PC Dot:** Pulsing lime/success dot when paired and connected to the Ubuntu controller.
- **Phone / PC Library Scope Switch:** Instant glass toggle between `LibraryScope.PHONE` and `LibraryScope.PC`.
- **Global Search Trigger:** Opens a `GlassPanel` / `SearchField` `GlobalSearchOverlay`, filtering across all 23 `AppModule`s, Photos, Albums, Folders, and People profiles.
- **Settings Button:** Opens the 19-category searchable `SettingsScreen`.

---

## 4. Motion, Back Navigation & Security Hygiene
- **Tab Transitions:** `AnimatedContent` adapts duration using `PhotoStudioDesign.tokens.motionDuration(...)` (respecting both `AnimationIntensityOption` and `VisualEffectsMode`).
- **System Back Handling:** `BackHandler` is wired on `SettingsScreen`, `GlobalSearchOverlay`, expanded floating drawer, album/people drill-downs, and sub-overlays (`PrivateVaultScreen`, `PhotoMapScreen`, `PdfViewerScreen`, `PhotoEditorScreen`, `VideoEditorScreen`).
- **Vault Security Reset:** `MainActivity.onStop()` enforces `PrivateVaultViewModel.onAppBackgrounded()` and `FLAG_SECURE` shields Vault and PC-Private states from screenshots and Recents previews.
