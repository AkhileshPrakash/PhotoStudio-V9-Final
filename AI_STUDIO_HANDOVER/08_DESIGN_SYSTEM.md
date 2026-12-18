# 08 — Shared Design System

- **Authoritative Spec:** `SHARED_DESIGN_SYSTEM.md` and `shared-design-tokens.json`
- **Frontend Implementation:** `src/design/tokens.ts`, `src/index.css`

## Palette (Midnight Glassmorphism — Default)
- `bgMain`: `#101923` (Primary canvas)
- `bgSurface`: `#1C2B38` (Solid cards, dialogs, opaque surfaces)
- `bgGlassSolid` / `bgGlass`: `#293B4B` / `rgba(41, 59, 75, 0.72)`
- `accent`: `#C5F568` (Active navigation pill, primary CTAs, selection rings)
- `textPrimary`: `#E8EDF3`
- `textSecondary`: `#9DAFBE`
- Optional non-default themes include `frost_glass` and `golden_taupe_legacy`.

## Performance Rendering Modes
- `glass_lightweight` (**Default**): 8px blur, 0.86 opacity (60 FPS target on Intel UHD 630).
- `glass_full`: 18px blur, 0.72 opacity.
- `opaque_performance`: 0px blur, solid surfaces, zero shadows.
