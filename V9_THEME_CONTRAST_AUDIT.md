# PhotoStudio V9 — Theme & Contrast Audit Report

## Contrast Verification Results

Verified programmatically across all **12 themes** (`dark` and `light` modes) and all **4 elevation surfaces** (`bgMain`, `bgSurface`, `bgElevated`, `bgInput`) in `shared-design-tokens.json`, plus `ACCENTS` (`textOnAccent` vs `color`) and `LIGHT_ACCENT_INK` in `src/design/tokens.ts` (`src/tests/themeContrastAndControls.test.ts` — 3/3 passed).

| Metric | Standard | Status Across All 12 Themes |
| --- | --- | --- |
| `textPrimary` on 4 surfaces | WCAG AA >= 4.5:1 | Pass (all themes) |
| `textSecondary` on 4 surfaces | WCAG AA >= 4.5:1 | Pass (all themes) |
| `textMuted` on 4 surfaces | WCAG AA >= 4.5:1 | Pass (updated dark muted tokens; minimum >= 4.66:1 on `bgElevated`) |
| `ACCENTS[*].textOnAccent` on `color` | WCAG AA >= 4.5:1 | Pass (all 7 accents) |
| `LIGHT_ACCENT_INK` (`--accent-ink`) on Light Surfaces | WCAG AA >= 4.5:1 | Pass across `frost_light` and `daylight_slate` |
| `.ps-btn-danger` (`#C92A2A` / `#FFFFFF`) | WCAG AA >= 4.5:1 | Pass (~5.55:1 contrast + `0.48` opacity `:disabled`) |
| Control Borders (`--border-control`) | WCAG UI >= 3.0:1 | Pass |

## WebKitGTK Computed Style Verification

Measured directly inside GTK3 `WebKit2.WebView` (`WebKit2 4.1`) against `dist/`:

- **Graphite Studio (`graphite_studio`, `colorScheme: "dark"`)**:
  - `.ps-select-trigger`: `backgroundColor: rgb(25, 27, 30)`, `color: rgb(236, 238, 242)`
  - `.ps-select-popover`: `backgroundColor: rgb(40, 43, 48)`
  - Active `<option>` (`[role="option"]`): `color: rgb(13, 21, 16)` on `#C5F568`
  - Native `<select>` count in DOM: `0`
- **Frost Light (`frost_light`, `colorScheme: "light"`)**:
  - `.ps-select-trigger`: `backgroundColor: rgb(255, 255, 255)`, `color: rgb(16, 25, 35)`
  - `.ps-select-popover`: `backgroundColor: rgb(227, 236, 243)`
  - Native `<select>` count in DOM: `0`
