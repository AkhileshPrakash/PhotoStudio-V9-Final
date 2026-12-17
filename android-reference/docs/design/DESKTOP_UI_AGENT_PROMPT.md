# Copyable Prompt for Ubuntu Desktop UI/UX & Parity Agent

```text
You are maintaining and redesigning the UI/UX of the PhotoStudio Ubuntu desktop controller (Python / PySide6 Qt 6 / SQLite photostudio.db / OpenCV YuNet+SFace / HTTPS port 8765 / UDP 8766 / Tailscale OTM port 8770).

Read the shared Android-Desktop design specifications and reference tokens/modules in `docs/design/`:
- `design-tokens.json` (schema 2.0.0)
- `desktop_ui/photostudio_theme.py` (`ThemeEngine`, `VisualEffectsMode`, QSS generator)
- `desktop_ui/glass_widgets.py` (`GlassCard`, `BentoGrid`, `ExpandableSidebar`, `SelectionPill`, `MetricCard`, `ProgressRing`, `ActivityChart`, `SearchField`, `TaskCard`, `WorkerCard`, `ConnectionCard`)
- `DESIGN_SYSTEM.md`, `THEME_SPECIFICATION.md`, `NAVIGATION_ARCHITECTURE.md`, `DESKTOP_UI_SPECIFICATION.md`
Also preserve full backend/API compatibility documented in `docs/integration/API_CONTRACT_MATRIX.md` and `docs/integration/DESKTOP_AGENT_PROMPT.md` (Contract 1.1.1-ps7.0.0, all 56 /api/mobile/v1/ routes).

Please apply the Midnight Glassmorphism & Bento UI system without altering SQLite schemas, worker protocols, or mobile API contracts:

1. Shared Token Theme Engine & 3-Tier Visual Effects:
   - Make `Midnight Glass` (`#0A101A` / `#152030` / `#1C2A40`) + `Lime Green` (`#A3E635` active selection with `#0B1304` text) the default theme, while preserving `Golden Dark`, `Golden Taupe`, `Golden Light`, `AMOLED Black`, `Graphite`, `Ocean`, `Minimal White`, `Sage`, custom ARGB channels, and the 7 accent swatches.
   - Implement `VisualEffectsMode` (`automatic`, `premium_glass`, `balanced_glass`, `performance`) using `ThemeEngine.effects_for(...)`.
   - Register `Plus Jakarta Sans`, `Inter`, and `JetBrains Mono` fonts and enforce WCAG `contrast_foreground()`.

2. Expandable Floating/Rail Sidebar & Bento Dashboards:
   - Adopt `ExpandableSidebar` (`220px` <-> `68px`) with pill active highlights (`SelectionPill`) and `Ctrl+K` `SearchField`.
   - Structure Overview, Mobile Pairing, Workers, and AI Tasks with `BentoGrid`, `ConnectionCard`, `MetricCard`, `ProgressRing`, `ActivityChart`, `WorkerCard`, and `TaskCard` driven strictly by real SQLite and runtime metrics.

3. Verification Before Finishing:
   - Launch and inspect PySide6 screens in Midnight Glass + Lime Green, Golden Dark, and Golden Light at `1280x800` and `1920x1080` across Premium Glass and Performance modes.
   - Run existing backend & `/api/mobile/v1/` pytest checks to confirm all 56 mobile endpoints remain intact.
```
