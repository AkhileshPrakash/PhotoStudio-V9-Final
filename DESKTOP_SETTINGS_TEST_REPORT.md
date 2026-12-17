# PhotoStudio V9 — Desktop Settings & Contract Verification Report

## 1. Automated Unit & Contract Tests (`src/tests/parity.test.ts`)

Verified via `npx vitest run`:
1. Default theme is `midnight_glass` (`#101923`, `#1C2B38`, `#293B4B`, `#E8EDF3`, `#9DAFBE`) and default accent is `lime_pulse` (`#C5F568`).
2. Exactly 12 themes (including light, dark, high-contrast, and optional non-default `golden_taupe_legacy`) and 7 accent options exist.
3. Exactly 17 distinct settings categories are registered and searchable.
4. Exactly 23 customizable modules exist, with core safety locks protecting `Home`, `Photos`, `Operations Center`, `Trash`, `Private Album`, and `Settings`.
5. Settings validation clamps out-of-range inputs (`uiScale`, `thumbnailSize`, `cpuLimitPercent`, `autoAssignThreshold`), keeps Cross-Device Settings Sync strictly opt-in (`false`), binds Online Task Manager strictly to `127.0.0.1`, and permanently locks `manualOnlyPeopleLock = true`.
6. OpenAPI `1.1.1-ps7.0.0` client validates exact endpoint paths, mobile headers (`X-PhotoStudio-Mobile-Device`, `X-PhotoStudio-Mobile-Token`), dual-gate private headers (`X-PhotoStudio-Private-Auth: 1`, `X-PhotoStudio-Private-Session`), and throws `BackendUnavailableError` rather than falling back to mock data when private session tokens are absent.

## 2. Functional Settings Verification Checklist

- **Immediate UI effect verified in code**: Theme, Accent, Font Family, UI Scale, Rendering Mode (`glass_full` / `glass_lightweight` / `opaque_performance`), Glass Opacity, Density, Reduced Motion, Sidebar Modules, Bento Cards, Gallery Grid/List, Sort Order, Thumbnail Size, Viewer Slideshow/Zoom, Runtime Mode (`preview` ↔ `native`).
- **Persistence verified**: Persisted via `localStorage` under `photostudio_v9_workspace_v2` with JSON Export (redacted of credentials) and Import validation.
- **Native-bound settings (`REQUIRES_NATIVE_INTEGRATION`)**: Media root path, SQLite WAL path, ONNX `MODEL_DIR`, CPU/RAM worker caps, autostart/tray OS hooks, LAN UDP 8766 listener, and Tailscale Serve binding persist in configuration and require the restored Python backend daemon to enact OS-level changes.
