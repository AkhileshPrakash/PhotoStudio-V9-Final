# PhotoStudio Android — Changelog

## Release Candidate `0.2.0-rc2` (`versionCode = 3`)

### Final Usability Corrections, Readability Hardening & Settings Reorganization
- **WCAG AA Contrast & Glass Surface Readability (`Theme.kt`, `GlassSurfaceComponents.kt`, `GlassTelemetryAndCards.kt`, `PhotoStudioComponents.kt`):**
  - Added Porter-Duff alpha compositing (`compositeOver`), `wcagContrastRatio`, `accessibleForeground`, `accessibleSecondaryForeground`, and `accessibleAccentColor` helpers targeting `>= 4.5:1`.
  - Fixed Material 3 `LocalContentColor` defaulting to `Color.Black` inside `PhotoStudioTheme`, `GlassBackdropCanvas`, `GlassCard`, `GlassPanel`, `GlassBottomSheet`, `GlassContextMenu`, `SelectionPill`, `ExpandableNavigationItem`, `SearchField`, and `PhotoStudioStatusBadge`.
  - Populated complete `surfaceContainerLowest..Highest`, `error*`, `onSecondary`, `onPrimaryContainer`, and `onSecondaryContainer` tokens across all 12 `AppThemeMode`s (including extreme light/dark `CUSTOM` palettes) and enforced `>= 4.5:1` on `PhotoStudioStatusColors`.
- **System Bars, TopAppBars & Overlay Scrims (`MainActivity.kt`, Screen Composables):**
  - Dynamically synchronized `enableEdgeToEdge` dark/light system bar icon contrast to `PhotoStudioDesign.tokens.isDark`.
  - Added explicit high-contrast `TopAppBar` colors on `PhotoStudioRootScreen`, `SettingsScreen`, `VideoEditorScreen`, `PhotoMapScreen`, `ComparePhotosScreen`, `DocumentViewerScreen`, and `PhotoEditorScreen`.
  - Strengthened photo/album/slideshow/PC thumbnail scrims to `0.68f–0.78f` and resolved Wi-Fi, TLS upgrade, Cast/DLNA, and `FloatingTimelineDatePill` foregrounds against their composited containers.
- **System-Style Two-Level Settings (`SettingsRegistry.kt`, `SettingsScreen.kt`, `SettingsSubpages*.kt`, `ThemeStudioComponents.kt`):**
  - Reorganized Settings into 17 crisp Level 1 Overview categories (`Theme` through `About`) with zero inline controls, preserved `LazyListState` scroll, `BackHandler` return navigation, and direct-jump keyword search (`"wi-fi"`, `"color"`, `"backup"`, `"password"`, `"storage"`, `"notifications"`, etc.).
  - Deduplicated controls across categories (keeping `VisualEffectsMode` & motion in `Performance`, `NavigationStyle` in `Navigation`, `GridSpacing` in `Gallery`).
  - Added confirmation dialogs for `Storage -> Clear Thumbnail Cache` and `Theme -> Reset to Midnight Glass Default` (`AppPreferencesRepository.resetThemeDefaults()`).
  - Added redacted diagnostic report Copy/Share (`Help & diagnostics`) and an in-app Open-Source Licenses viewer (`About`).
- **Lint Cleanup, Version Bump & Tests (`49/49` Tests, `0` Actionable Lint Warnings):**
  - Bumped `versionCode = 3`, `versionName = "0.2.0-rc2"` (`app/build.gradle.kts`).
  - Fixed `ModifierParameter` signature order on `GallerySearchAndFilterBar` & `MoreFoundationScreen`, and removed 15 unused template strings from `values/strings.xml` and `values-ta/strings.xml`.
  - Added `SettingsReorganizationAndContrastTest` (5 tests) and expanded `ThemeAndNavDesignSystemTest`.

---

## Prior Baseline `0.2.0-rc1` (`versionCode = 2`)

### Midnight Glassmorphism, Bento UI & Visual Effects System
- Switched default theme to `MIDNIGHT_GLASS` + `LIME_GREEN`, preserved all 11 optional presets + 6 accents, implemented 3-tier `VisualEffectsMode`, Bento & Glass design system, expandable floating pill dock, `design-tokens.json` (`2.0.0`), PySide6 reference scripts, clean source archive without legacy screenshots/secrets, and Room v4 / AES-256-GCM / 56-endpoint desktop foundation.
