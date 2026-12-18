# PhotoStudio V9 — Desktop Component Inventory

All components live in `src/` (ready to be moved intact into `frontend/src/` when re-merged alongside the restored Python backend `photostudio/`).

| File | Responsibility | Design Tokens Used | Mode Behavior |
|---|---|---|---|
| `shared-design-tokens.json` | Single source of truth for 12 themes, 7 accents, typography, spacing, radii, rendering profiles | Authoritative root | Both |
| `src/design/tokens.ts` | Applies CSS custom properties, system theme detection, rendering/density/reduced-motion attributes | All tokens | Both |
| `src/api/photostudioClient.ts` | Typed HTTP client covering OpenAPI `1.1.1-ps7.0.0`, mobile & dual-gate private headers, abort timeout | N/A | Native Mode (strict, no silent fallback) |
| `src/store/usePhotoStudioStore.ts` | Reactive state, 17-category validated settings, 23 modules, 11 bento cards, backend health probe | Midnight default | Dual (`preview` vs `native`) |
| `src/components/Sidebar.tsx` | Floating expandable glass sidebar, circular icons, lime pill active selection, 23 customizable modules | `--bg-glass`, `--accent`, `--accent-text` | Both |
| `src/components/TopBar.tsx` | Back/forward history, time scopes, sort, Grid/List switch, search, explicit Preview/Native indicator | `--bg-glass`, `--accent`, semantic borders | Both |
| `src/components/HomeDashboard.tsx` | 12-column asymmetric bento dashboard with 11 customizable interactive cards | `.ps-card`, `--accent`, `--info` | Preview Banner in Preview; Live in Native |
| `src/components/NativeDisconnectedView.tsx` | Explicit disconnected screen when Python controller is unreachable in Native Mode | `--error`, `--bg-input` | Native Mode only |
| `src/components/GalleryGrid.tsx` | Photo-first Grid & List views, Shift/Ctrl multiselect, drag-drop import, bulk album/trash | `--bg-surface`, `--accent` | Both |
| `src/components/MediaViewerModal.tsx` | Fullscreen viewer, mouse-wheel & keyboard zoom, slideshow timer, EXIF & manual People tagging | `--bg-surface`, `--accent` | Both |
| `src/components/LibraryViews.tsx` | Albums, Manual-Only People workspace, Folders tree, Trash restore/purge | `.ps-card`, `--accent` | Both |
| `src/components/AIAndTasksViews.tsx` | AI Face Pending Review (70–89%), Task Manager (Cards/Table/Morning Review), Workers, Android Sync, Online TM | `.ps-card`, semantic task badges | Preview UI / Native API ready |
| `src/components/OperationsCenterView.tsx` | Unified PC Controller & Operations Center (Ubuntu + Windows CPU/RAM telemetry, WoL, Android Normal/Secure Folder) | `.ps-card`, `--accent`, `--info` | Preview UI / Native API ready |
| `src/components/QuickEditorView.tsx` | Photo Editor (Exposure/Brightness/Contrast/Saturation/Filters/Crop/Rotate/Flip/Brush/Text/Undo-Redo) + FFmpeg Video Editor tab | `.ps-card`, `--accent` | Canvas Photo / FFmpeg Native Video |
| `src/components/PrivateVaultView.tsx` | Vault lock/unlock UI (Web Crypto preview only — explicitly documented as incompatible with native `vault.py`) | `.ps-card`, `--accent`, `--error` | Preview Demo / Native Dual-Gate |
| `src/components/SettingsWorkspace.tsx` | Complete 17-category searchable two-panel settings workspace with live theme previews & JSON export/import | All 12 themes & 7 accents | Both |
| `src/components/ToolsAndManagementViews.tsx` | Duplicates, Media Health, Storage & Drive Guard, Manual Sorting Drafts, Parity Help | `.ps-card`, semantic status tokens | Both |
