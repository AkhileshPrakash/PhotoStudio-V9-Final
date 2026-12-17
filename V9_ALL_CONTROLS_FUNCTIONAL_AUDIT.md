# PhotoStudio V9 — All Controls Functional Audit

Static audit + TypeScript compilation (`npm run lint` -> 0 errors) + automated component/backend integration tests confirm **0 raw `<select>` controls** in `src/components/*.tsx` and real handlers wired for interactive actions.

| View / Module | Controls / Buttons Audited | Dropdowns Replaced (`ThemedSelect`) | Backend / Behavior Status |
| --- | --- | --- | --- |
| `TopBar.tsx` | Back, Forward, Timeline scope pills, Sort dropdown, Grid/List toggle, Search input, Mode Switch, Themes | 1 (`Sort`) | Working (`Mode A` / `Mode B` strip in `App.tsx`) |
| `App.tsx` Banner & Modals | Enable Mode B modal, Return to Mode A, Restore Pre-Test Backup modal, Bulk Add to Album | N/A | Wired to `/api/desktop/v1/mode/set` & `/mode/restore` |
| `AIFaceView` (`AIAndTasksViews.tsx`) | Person/Confidence/MediaType/Status/Sort dropdowns, Select Page, Confirm/Reject/Skip (single & bulk), Bulk Confirmation Modal (>25), Undo Last Decision | 3 -> 5 `<ThemedSelect>` | Wired to `/api/desktop/v1/reviews/decide` & `/reviews/bulk`; Mode A safely disables with tooltip |
| `TaskManagerView` (`AIAndTasksViews.tsx`) | Person dropdown, New Person Scan, Scoped Scan…, Refresh, Pause, Resume, Cancel, Retry, Cards/Table/Morning views | 1 (`scanPerson`) | Wired to `/api/desktop/v1/tasks/scan`, `/tasks/status` (1s poll), `/tasks/<id>/action` |
| `ScanConfigModal.tsx` | Multi-person checklist, Scope/Media/Mode/Priority selectors, Album/Folder selectors, Live Estimate, Queue Person Scan | 4 (`scope`, `media`, `mode`, `priority`) | Wired to `/api/desktop/v1/tasks/scan_estimate` & `/tasks/scan` |
| `PeopleView` (`LibraryViews.tsx`) | Search (`!pl-8` fixed), Sort dropdown, Add Person, Rename, Queue Person Scan, Scoped Scan…, Detail Tabs, Confirm/Reject/Skip, Face Ref Add/Remove/Verify | 1 (`Sort`) | Wired to `/api/desktop/v1/people/manage`, `/media/faces`, `/reviews/decide` |
| `AlbumsView` / `FoldersView` / `TrashView` | Create/Rename/Delete Album, Add/Remove items, Favourites toggle | N/A | Wired to `/api/desktop/v1/albums/manage` & `/favourites/toggle` |
| `MediaViewerModal.tsx` | Zoom, Rotate, Info, Slideshow, Fav, Add to Album, Assign Person, Open Editor, V2P | 2 (`Album`, `Person`) | Verified (`ThemedSelect`) |
| `QuickEditorView.tsx` | Photo/Video tabs, Sliders, Undo/Redo, Reset, Crop/Transform, Video Select, Resolution/Format | 4 | Verified (`ThemedSelect` + 120-item bound) |
| `VideoToPictureView.tsx` | Video picker, Extraction Mode/Format/Preset/Quality dropdowns, Frame Preview, Extract | 11 | Verified (`ThemedSelect` + V2P endpoints) |
| `SettingsWorkspace.tsx` | 17 Categories, Themes (12), Accents (7), Mode A/B & Restore Backup in Diagnostics | 17 | Verified (`ThemedSelect` + `/api/desktop/v1/mode/*`) |
