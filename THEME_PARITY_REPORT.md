# PhotoStudio V9 — Theme & Accent Parity Report

- **Missing Authoritative Input**: `docs/design/design-tokens.json` and `docs/design/desktop_ui/photostudio_theme.py` from the separate Android RC2 workspace were not present in this container (`/app/applet/exports/` does not exist). Exact Android RC2 theme names/hex values beyond the verified Midnight Glassmorphism tokens (`#101923`, `#1C2B38`, `#293B4B`, `#C5F568`, `#E8EDF3`, `#9DAFBE`) must be synced once the Android RC2 archive is attached.

## Theme Matrix (12 Implemented Themes)

| # | Theme ID | Display Name | Mode | Status |
|---|---|---|---|---|
| 1 | `midnight_glass` | Midnight Glass (**Default**) | Dark | `FULL_PARITY` (verified RC2 hex tokens) |
| 2 | `deep_slate` | Deep Slate | Dark | `IMPLEMENTED_NOT_TESTED` (pending RC2 token diff) |
| 3 | `obsidian_oled` | Obsidian OLED | Dark | `IMPLEMENTED_NOT_TESTED` (pending RC2 token diff) |
| 4 | `nordic_fjord` | Nordic Fjord | Dark | `IMPLEMENTED_NOT_TESTED` (pending RC2 token diff) |
| 5 | `oceanic_abyss` | Oceanic Abyss | Dark | `IMPLEMENTED_NOT_TESTED` (pending RC2 token diff) |
| 6 | `forest_pine` | Forest Pine | Dark | `IMPLEMENTED_NOT_TESTED` (pending RC2 token diff) |
| 7 | `graphite_studio` | Graphite Studio | Dark | `IMPLEMENTED_NOT_TESTED` (pending RC2 token diff) |
| 8 | `nebula_indigo` | Nebula Indigo | Dark | `IMPLEMENTED_NOT_TESTED` (pending RC2 token diff) |
| 9 | `frost_light` | Frost Glass (Light) | Light | `IMPLEMENTED_NOT_TESTED` (pending RC2 token diff) |
| 10 | `daylight_slate` | Daylight Slate (Light) | Light | `IMPLEMENTED_NOT_TESTED` (pending RC2 token diff) |
| 11 | `high_contrast_dark` | High Contrast Dark | Dark | `DESKTOP_ADAPTED` (WCAG AAA contrast) |
| 12 | `golden_taupe_legacy` | Golden Taupe (Legacy V7) | Dark | `DESKTOP_ADAPTED` (optional non-default) |

## Accent Matrix (7 Implemented Accents)

1. `lime_pulse` (`#C5F568` — Default)
2. `cyan_wave` (`#4FD1F9`)
3. `cobalt_sky` (`#60A5FA`)
4. `emerald_mint` (`#34D399`)
5. `amber_glow` (`#F5B841`)
6. `coral_spark` (`#FB7185`)
7. `violet_mist` (`#A78BFA`)

## Capabilities Verified
- Instant zero-reload switching via CSS custom properties (`src/design/tokens.ts`).
- System appearance (`prefers-color-scheme`) toggle.
- Persistent storage & Reset All to default (`midnight_glass` + `lime_pulse`).
- Opt-in cross-device theme/accent sync toggles in Category 15.
