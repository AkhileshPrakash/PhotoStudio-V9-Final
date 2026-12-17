# PhotoStudio V9 — Theme, Design System & Glassmorphism Audit

Design Anchor: Midnight Glassmorphism + Lime Green (`#101923` midnight canvas, `#1C2B38` blue-grey surface, `#293B4B` glass, `#C5F568` selection accent, `#E8EDF3` primary text, `#9DAFBE` secondary text), aligned with Android RC2 parity tokens in `shared-design-tokens.json`.

## Defects Fixed
1. **Hardcoded Theme & Accent Leakage**: Over 200 Tailwind utility classes in `VideoToPictureView.tsx`, `SettingsWorkspace.tsx`, and `QuickEditorView.tsx` hardcoded dark/lime hexes (`#101923`, `#C5F568`, `#E8EDF3`, `#9DAFBE`), ignoring theme/accent switching. Replaced cleanly with CSS variables (`var(--accent)`, `var(--bg-input)`, `var(--text-primary)`, `var(--text-secondary)`, `var(--accent-text)`).
2. **Dynamic Accent & Opacity CSS Calculation**: `applyDesignTokensToDocument()` in `src/design/tokens.ts` previously left `--bg-selected` and `--border-strong` hardcoded to lime `#C5F568` rgba and did not drive `--bg-glass` / `--bg-sidebar` alpha from `glassOpacity`. Now computed dynamically via `hexToRgba(...)` across all 12 themes, 7 accents, and 4 rendering modes (`glass_full`, `glass_balanced`, `glass_lightweight`, `opaque_performance`).
3. **Scroll Compositor Optimization (Intel UHD 630)**: Removed `backdrop-filter: blur(...)` from `.ps-card` and scrolling grid tiles (`.ps-tile`) so large grids never stack costly WebKitGTK blur passes, while keeping frosted `.ps-glass` on top-level chrome (`Sidebar`, `TopBar`, status/hero bars, modals).
4. **Light-Theme Surface Polish**: Added light-mode utility overrides (`.bg-white/5`, `.bg-white/10`, `.border-white/10`) and global `accent-color: var(--accent)` rules in `src/index.css`.
