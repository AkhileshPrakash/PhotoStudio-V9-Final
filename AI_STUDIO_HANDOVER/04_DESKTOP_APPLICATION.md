# 04 — Ubuntu Desktop Application

## Frontend (`src/`)
- **Entry & State:** `src/App.tsx`, `src/store/usePhotoStudioStore.ts`, `src/api/photostudioClient.ts`, `src/types.ts`.
- **Views (`src/components/`):**
  - `HomeDashboard.tsx` — Bento dashboard with library stats, recent media, quick actions, and Safe Preview / Mode B status.
  - `GalleryGrid.tsx` — Virtualized media grid with multi-selection, sorting, search, and lazy thumbnail loading.
  - `LibraryViews.tsx` — Photos, Videos, Timeline (`Years`/`Months`/`Days`), Albums, Favourites, Folders, People, Trash.
  - `MediaViewerModal.tsx` — Full-resolution photo zoom/pan/rotate and HTML5 video playback/seeking/volume/mute.
  - `QuickEditorView.tsx` — Pixel-level `ImageData` adjustments (Exposure, Brightness, Contrast, Saturation, Warmth, Flip H/V, Rotate, Crop, Mono, Undo/Redo, Save Copy).
  - `VideoToPictureView.tsx` — Frame inspection, continuous playback/seek, AI/interval frame extraction, JPEG preview & export.
  - `PrivateVaultView.tsx` — PBKDF2-SHA256 + AES-256-GCM encrypted vault setup, import, lock/unlock, and verified restore.
  - `AIAndTasksViews.tsx` — AI Face Review (Confirm/Reject/Undo), Task Manager, Distributed Workers, Online Task Manager panel.
  - `ToolsAndManagementViews.tsx` — Media Health (async `Scan Unchecked`, `Rescan All`, `Cancel Scan`, pagination, video remux recovery), Duplicates scan/review/trash, Face Reference enrollment, Storage & Drives (Mode A / Mode B / backup restore), System & Parity.
  - `OperationsCenterView.tsx` & `SettingsWorkspace.tsx` — Device management, sync rules, Midnight Glassmorphism & rendering mode settings.

## Native Shell & Services
- **Shell:** `desktop-shell/ubuntu/photostudio_webkit_shell.py` (WebKitGTK 4.1, deterministic local UI port `18767` with fallback, `--smoke-test` support).
- **Controller & Bridge:** `photostudio/services/controller_server.py` + `desktop_bridge.py`.
- **Isolated V9 Ports:** Controller HTTPS `8767`, UDP Discovery `8766`, Online Task Manager `8772`, Data Dir `~/.local/share/photostudio-v9-isolated`.
