# PhotoStudio V9 — Shared Design System Specification

- **Status**: `PROVISIONAL_AWAITING_ANDROID_RC2_DESIGN_TOKENS_JSON`
- **Source Token File**: `shared-design-tokens.json`
- **TypeScript Runtime Adapter**: `src/design/tokens.ts`
- **CSS Variables Layer**: `src/index.css`

## 1. Authoritative Default Palette (Midnight Glassmorphism)

| Token | Hex / Value | Usage |
|---|---|---|
| `bgMain` (Midnight) | `#101923` | Primary application canvas |
| `bgSurface` (Blue-Grey) | `#1C2B38` | Solid cards, dialogs, opaque performance surfaces |
| `bgGlassSolid` / `bgGlass` | `#293B4B` / `rgba(41, 59, 75, 0.72)` | Translucent glass panels & floating sidebar |
| `accent` (Selection) | `#C5F568` | Pill-shaped active navigation, primary CTAs, selection rings |
| `textPrimary` | `#E8EDF3` | High-contrast primary copy |
| `textSecondary` | `#9DAFBE` | Metadata, secondary labels |

Golden Taupe (`#171815` / `#D4AF37`) has been removed as default and retained strictly as an optional non-default legacy theme (`golden_taupe_legacy`).

## 2. Typography Stack

- **Display / Headings**: `Plus Jakarta Sans`, `Inter`, system sans-serif
- **Body / Controls**: `Inter`, `Plus Jakarta Sans`, system sans-serif
- **Monospace / Paths / Hashes**: `JetBrains Mono`, monospace

## 3. Rendering Modes (Intel Core i3-10100 / 8 GB RAM Optimization)

1. `glass_full`: 18px blur, 0.72 opacity, full elevation shadows.
2. `glass_lightweight` (**Default**): 8px blur, 0.86 opacity, reduced shadow cost for smooth 60 FPS scrolling on integrated Intel UHD graphics.
3. `opaque_performance`: 0px blur, solid surfaces, zero shadows, disabled ambient gradients.

## 4. Multi-Platform Token Consumption

`shared-design-tokens.json` is structured to generate or feed:
- **React / Vite Desktop & Windows Client**: Directly imported by `src/design/tokens.ts` → CSS custom properties.
- **Kotlin Jetpack Compose (Android RC2)**: Direct 1:1 mapping to `ColorScheme`, `Typography`, and `Shapes` once `docs/design/design-tokens.json` from the Android RC2 archive is attached and diffed.
- **Python PySide6 (Fallback Desktop)**: Can consume the identical JSON hex tokens in `photostudio/ui/design_system.py`.
