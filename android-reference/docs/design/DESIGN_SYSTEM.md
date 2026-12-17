# PhotoStudio — Centralized Glassmorphism & Bento Design System

**Code Locations:**
- `app/src/main/java/com/photostudio/gallery/ui/theme/Color.kt`
- `app/src/main/java/com/photostudio/gallery/ui/theme/Type.kt`
- `app/src/main/java/com/photostudio/gallery/ui/theme/Theme.kt`
- `app/src/main/java/com/photostudio/gallery/ui/designsystem/GlassSurfaceComponents.kt`
- `app/src/main/java/com/photostudio/gallery/ui/designsystem/GlassTelemetryAndCards.kt`
- `app/src/main/java/com/photostudio/gallery/ui/designsystem/PhotoStudioComponents.kt`
- `app/src/main/java/com/photostudio/gallery/ui/designsystem/PhotoStudioChartsAndFeedback.kt`
- `core/model/src/main/kotlin/com/photostudio/core/model/ThemeAndNavModels.kt`
- `docs/design/design-tokens.json` (shared Android + PySide6 desktop token schema `2.0.0`)

---

## 1. Core Brand Identity (Midnight Blue-Grey & Lime-Green Default)

PhotoStudio uses an **iDraft-inspired Dark Glassmorphism & Adaptive Bento** visual identity across Android and Ubuntu Desktop:

| Token | Hex / Value | Purpose |
| :--- | :--- | :--- |
| `MidnightBgDeep` | `#0A101A` | Primary ambient window backdrop base |
| `MidnightBgElevated` | `#0E1624` | Secondary gradient depth (`GlassBackdropCanvas`) |
| `MidnightSurfacePrimary` | `#152030` | Glass card surface base (`78%`–`100%` alpha by mode) |
| `MidnightSurfaceSecondary` | `#1C2A40` | Nested panel & Bento sub-container surface |
| `MidnightSurfaceElevated` | `#23344E` | Elevated chips, dialog headers, active wells |
| `BrandLimeGreen` | `#A3E635` | Primary active selection pill, CTA accent, live telemetry highlight |
| `OnBrandLimeGreen` | `#0B1304` | High-contrast dark ink on Lime Green buttons/pills (`> 10:1` WCAG AAA) |
| `MidnightAccentCyan` | `#38BDF8` | Secondary accent (`info`, cooling/network telemetry) |
| `MidnightTextPrimary` | `#EAF1FA` | Primary high-legibility cool slate text |
| `MidnightTextSecondary` | `#9BAAC0` | Secondary metadata, EXIF captions, timestamps |

All previous Golden Taupe (`#D4AF37`), AMOLED, Minimal White, Graphite, Ocean, Sage, Material Dynamic, and Custom ARGB palettes are preserved as optional presets in `AppThemeMode` and `AccentColorOption`.

---

## 2. Three-Tier Visual Effects Modes (`VisualEffectsMode`)

`Theme.kt` exposes `resolveVisualEffectsMode(requested, sdkInt, isLowRamDevice)` returning `ResolvedVisualEffectsMode`:

| Mode | Default Auto Rule | Primary Alpha | Secondary Alpha | Border Alpha | Backdrop Blur | Shadow | Motion Scale |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `PREMIUM_GLASS` | Android 12+ (`SDK >= 31`) & normal RAM | `0.78f` | `0.68f` | `0.18f` | `16.dp` (background orbs `56.dp`) | `8.dp` | `1.0f` |
| `BALANCED_GLASS` | Android 9–11 (`SDK < 31`) | `0.88f` | `0.82f` | `0.14f` | `8.dp` | `3.dp` | `0.65f` |
| `PERFORMANCE` | `ActivityManager.isLowRamDevice` or user toggle | `1.0f` (opaque) | `1.0f` (opaque) | `0.10f` | `0.dp` | `0.dp` | `0.0f` |

**Android Rendering Safety Rule:** `Modifier.blur(...)` is applied exclusively to background ambient glow layers inside `GlassBackdropCanvas` on `API 31+` `PREMIUM_GLASS`—never onto foreground containers holding text, icons, or scrolling photo/video thumbnails.

---

## 3. Design Tokens (`PhotoStudioDesignTokens` via `LocalPhotoStudioTokens`)

| Token Group | Options & Defaults | Derived Values |
| :--- | :--- | :--- |
| `themeMode` | Default: `MIDNIGHT_GLASS` | 11 total options (`Midnight Glass`, `Golden Dark`, `Golden Taupe`, `Golden Light`, `AMOLED Black`, `Minimal White`, `Graphite`, `Ocean`, `Sage`, `Material Dynamic`, `Custom`, `Follow System`) |
| `accentColor` | Default: `LIME_GREEN` (`#A3E635`) | 7 total options (`Lime Green`, `Golden Taupe`, `Warm Amber`, `Champagne Gold`, `Slate Blue`, `Emerald Teal`, `Coral Terracotta`) |
| `visualEffectsMode` | Default: `AUTOMATIC` | `AUTOMATIC`, `PREMIUM_GLASS`, `BALANCED_GLASS`, `PERFORMANCE` |
| `navigationStyle` | Default: `FLOATING` | `FLOATING` (expandable floating glass pill), `COMPACT`, `STANDARD` |
| `cornerRadiusOption` | Default: `ROUNDED` | `SHARP` (`6.dp`), `BALANCED` (`16.dp`/`12.dp`), `ROUNDED` (`24.dp`/`20.dp`) |
| `cardStyle` | `TONAL`, `FLAT`, `OUTLINED`, `ELEVATED` | Translucent glass surface styling & `1.dp` border stroke |
| `gridSpacing` | `EDGE_TO_EDGE`, `COMPACT`, `COMFORTABLE` | `gridGap` & `gridTileRadius` across Timeline & Masonry grids |
| `animationIntensity` | `FULL`, `REDUCED`, `MINIMAL` | Deterministic `motionDuration(baseMs)` |
| `textScale` | `COMPACT` (`0.92f`), `DEFAULT` (`1.0f`), `COMFORTABLE` (`1.12f`) | Dynamic M3 Typography scaling |

### Semantic Status Palette (`PhotoStudioStatusColors`)
- `success`: `#34D399` (dark) / `#1D7E4B` (light)
- `warning`: `#F59E0B` (dark) / `#B46B00` (light)
- `error`: `#F87171` (dark) / `#C22B2B` (light)
- `info` / `download`: `#38BDF8` (dark) / `#1A6AB3` (light)
- `cooling`: `#2DD4BF` (dark) / `#0D7D72` (light)
- `upload`: Dynamically bound to `colorScheme.primary`

---

## 4. Bundled Local Typography (`res/font/` + `Type.kt`)
- **Display & Headlines (`Plus Jakarta Sans`):** `plus_jakarta_sans.ttf` (`displayLarge`–`headlineSmall`, `titleLarge`).
- **Body & UI Controls (`Inter`):** `inter.ttf` (`titleMedium`–`labelSmall`).
- **Telemetry & Identifiers (`JetBrains Mono`):** `jetbrains_mono.ttf` via `PhotoStudioMonoStyle` for SHA-256 fingerprints, IP/ports, throughput speeds, EXIF camera specs, and version codes.

---

## 5. Glassmorphism & Bento Component Library
1. **Glass Surface Primitives (`GlassSurfaceComponents.kt`):** `GlassBackdropCanvas`, `glassContainerColor`, `glassBorderStroke`, `GlassCard`, `GlassPanel`, `GlassToolbar`, `GlassDialog`, `GlassBottomSheet`, `GlassContextMenu`, `BentoGrid`, `FloatingActionPanel`, `GlassDivider`.
2. **Telemetry & Bento Cards (`GlassTelemetryAndCards.kt`):** `SelectionPill`, `ExpandableNavigationItem`, `MetricCard`, `ProgressRing`, `ActivityChart`, `SearchField`, `MediaCard`, `TaskCard`, `WorkerCard`, `ConnectionCard`.
3. **Compatibility & Feedback Wrappers (`PhotoStudioComponents.kt`, `PhotoStudioChartsAndFeedback.kt`):** `PhotoStudioCard`, `PhotoStudioMetricTile`, `PhotoStudioSearchBar`, `PhotoStudioRingGauge`, `PhotoStudioFloatingActionButton`, `PhotoStudioStatusBadge`, `PhotoStudioUsageBar`, `PhotoStudioStackedBarChart`, `PhotoStudioEmptyState`, `PhotoStudioErrorBanner`, `PhotoStudioLoadingSkeleton`.

---

## 6. Cross-Platform Shared Tokens (`design-tokens.json` & `desktop_ui/`)
- `docs/design/design-tokens.json` exports exact hex/alpha colors, presets, accents, radii, spacing, typography weights, animation timings, and 3-tier `visualEffectsModes`.
- `docs/design/desktop_ui/photostudio_theme.py` and `glass_widgets.py` provide ready-to-drop PySide6 reference widgets wired to `design-tokens.json`.
