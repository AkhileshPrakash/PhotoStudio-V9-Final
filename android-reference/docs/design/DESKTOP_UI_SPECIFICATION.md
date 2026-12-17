# PhotoStudio Ubuntu Desktop — Glassmorphism & Bento UI Specification (PySide6 / Qt 6)

**Target Stack:** Python 3.10+ • PySide6 (Qt 6 Widgets / Qt Quick QML) • SQLite `photostudio.db` • HTTPS Port `8765` • UDP `8766` • Optional Tailscale OTM `8770`

**Shared Token & Reference Artifacts Provided in Android Repo:**
- `docs/design/design-tokens.json` (Schema `2.0.0`)
- `docs/design/desktop_ui/photostudio_theme.py` (`ThemeEngine`, `VisualEffectsMode`, QSS generator, `contrast_foreground()`)
- `docs/design/desktop_ui/glass_widgets.py` (`GlassCard`, `GlassPanel`, `BentoGrid`, `ExpandableSidebar`, `SelectionPill`, `MetricCard`, `ProgressRing`, `ActivityChart`, `SearchField`, `TaskCard`, `WorkerCard`, `ConnectionCard`, `FloatingActionPanel`)

> **Repository Boundary Note:** The Ubuntu desktop repository is not co-located inside this Android build workspace, so the files in `docs/design/desktop_ui/` serve as shared cross-platform design tokens and drop-in PySide6 reference modules ready for integration into the desktop repository without changing SQLite tables or `/api/mobile/v1/` routes.

---

## 1. Visual Identity & Theme Tokens (Default: Midnight Glass + Lime Green)

Desktop supports the exact same presets and shared JSON tokens as Android (`design-tokens.json`):

| Preset Key | Display Name | Window Bg | Surface Card | Elevated / Variant | Text Primary | Text Muted | Primary Accent |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `midnight_glass` | **Midnight Glass** *(Default)* | `#0A101A` | `#152030` | `#1C2A40` | `#EAF1FA` | `#9BAAC0` | `#A3E635` (on `#0B1304`) |
| `golden_dark` | Golden Dark | `#13110C` | `#1B1811` | `#27231A` | `#FDFBD4` | `#CCC6A4` | `#D4AF37` |
| `golden_taupe` | Golden Taupe | `#1A1711` | `#231F16` | `#302B1F` | `#F7F2D9` | `#D0C9A9` | `#D4AF37` |
| `golden_light` | Golden Light | `#FDFCEF` | `#FFFFFF` | `#F3EED5` | `#1F1B10` | `#5D563E` | `#8A6B12` |
| `amoled_black` | AMOLED Black | `#000000` | `#090908` | `#151410` | `#FDFBD4` | `#CCC6A4` | `#A3E635` |
| `graphite` | Graphite | `#141619` | `#1C1F24` | `#262A31` | `#F0F2F5` | `#B4BAC5` | `#A3E635` |
| `ocean` | Ocean | `#0E1722` | `#152231` | `#1F3044` | `#EAF3FB` | `#A9C1D9` | `#5BA4E6` |
| `minimal_white` | Minimal White | `#FAFAFB` | `#FFFFFF` | `#F0F1F4` | `#141518` | `#5A5E69` | `#1F2329` |
| `sage` | Sage | `#F4F7F3` | `#FFFFFF` | `#E4ECE3` | `#17221B` | `#4B5F52` | `#3E6F54` |

### Three-Tier Visual Effects Modes (`VisualEffectsMode`)
- **`automatic` *(Default)*:** Enables `premium_glass` unless low-memory or non-composited environment requires `performance`.
- **`premium_glass`:** `0.78` primary / `0.68` secondary translucency, subtle `0.18` luminous border alpha, `QGraphicsDropShadowEffect` depth, smooth `180ms` sidebar animation.
- **`balanced_glass`:** `0.88` primary translucency, lighter shadows, reduced motion scale (`0.65`).
- **`performance`:** Opaque fills (`1.0` alpha), zero drop-shadow / blur passes, instant transitions.

---

## 2. Typography Stack
Load bundled fonts from Android `app/src/main/res/font/` via `QFontDatabase.addApplicationFont(...)`:
- **Display & Headlines:** `Plus Jakarta Sans`
- **Body & Controls:** `Inter`
- **Telemetry, SHA-256, IPs, Ports:** `JetBrains Mono`

---

## 3. Expandable Navigation Sidebar & Bento Workspace
- **`ExpandableSidebar` (`220px` expanded <-> `68px` compact rail):**
  - Translucent dark glass capsule sidebar with lime-green `#A3E635` active `SelectionPill` (`#0B1304` foreground).
  - Destinations: **Library**, **Albums & Folders**, **People & AI Review**, **Private Vault**, **Mobile Devices & Pairing**, **AI Tasks & Workers**, **Online Task Manager (8770) & Updates**, **Theme Studio & Settings**.
- **Adaptive `BentoGrid` Dashboards:**
  - Dashboard pairs `ConnectionCard`, 4-tile `MetricCard` bento grid, `ProgressRing` storage radial gauge, `ActivityChart`, `WorkerCard`, and `TaskCard`.
- **Top Workspace Header:**
  - Pill `SearchField` (`Ctrl+K`) + HTTPS `:8765` TLS fingerprint indicator + UDP `8766` status + Active Worker count.

---

## 4. Strict Data Integrity & Accessibility Rules
1. **Real Telemetry Only:** Never display placeholder percentages or fake worker counts. When no workers are connected, render an explicit empty state card.
2. **Luminance Contrast:** `contrast_foreground()` in `photostudio_theme.py` computes WCAG contrast against `#0B1304` vs `#FFFFFF` on every preset and custom accent.
3. **Scrollable & Resizable Windows:** Minimum `1024x680` reflows cleanly using `QSplitter` and `QScrollArea`.
