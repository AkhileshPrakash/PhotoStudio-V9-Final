# PhotoStudio V9 — User Acceptance Fixes Summary

Branch: `v9/optimized-native-handover`  
Launcher: `~/.local/bin/photostudio-v9`  
Isolated Data Dir: `~/.local/share/photostudio-v9-isolated/`

## User-Reported Failures Resolved

1. **White Dropdown Backgrounds & Invisible Text (`Graphite Studio`, `AI Face`, `People`, GTK/WebKitGTK)**
   - **Root Cause**: Native `<select>` popups inside Linux GTK3/WebKitGTK inherited the light GTK popup widget styling without CSS `color-scheme` scoping; `textMuted` failed WCAG AA `< 4.5:1` across dark themes; pale accents such as Lime `#C5F568` failed contrast when used as foreground text on light themes; and `.ps-input` control borders fell below `3:1`.
   - **Fix**:
     - Added accessible custom `<ThemedSelect>` (`src/components/ThemedSelect.tsx`) replacing every raw `<select>` across all views (`TopBar.tsx`, `MediaViewerModal.tsx`, `QuickEditorView.tsx`, `VideoToPictureView.tsx`, `SettingsWorkspace.tsx`, `AIAndTasksViews.tsx`, `LibraryViews.tsx`).
     - Added `:root[data-color-mode="dark/light"]` `color-scheme`, `--border-control`, `--accent-ink` (`LIGHT_ACCENT_INK` for light themes), and updated `shared-design-tokens.json` so all 12 themes meet `>= 4.5:1` across all 4 surfaces.
     - Verified live computed CSS in GTK3 `WebKit2.WebView` (`Graphite Studio` trigger `rgb(25,27,30)`/`rgb(236,238,242)`, popover `rgb(40,43,48)`; `Frost Light` trigger `rgb(255,255,255)`/`rgb(16,25,35)`, popover `rgb(227,236,243)`).

2. **Non-Functional AI Face Review Actions (`Confirm`, `Reject`, `Skip`, Selection, Undo)**
   - **Root Cause**: `PHOTOSTUDIO_SAFE_PREVIEW_MODE=1` blocked `/api/mobile/v1/reviews/*`, `usePhotoStudioStore.ts` only mutated local React state without calling backend HTTP routes, and `photostudio/services/person_ai_service.py` contained duplicate spliced `apply_review_decision` blocks inside `bulk_reject_candidates` and `bulk_trash_candidates`, ignored `face_idx`/`review_id`, and lacked `skipped` + Undo audit restoration.
   - **Fix**: Repaired `person_ai_service.py` & `review_and_scope_service.py` (with `review_id`/`face_idx` multi-face isolation, `confirm`/`reject`/`skip` + transactional bulk decisions + `review_audit_log` Undo + strict non-auto-merge / no auto-ref insertion), exposed desktop endpoints under Mode B guards, and wired full async state + optimistic counts sync + Undo button in `AIFaceView` and `PeopleView`.

3. **Non-Functional `Queue Person Scan` & Scan Configuration**
   - **Root Cause**: Frontend `enqueuePersonScan` never called the backend, `photostudio/core/config.py` pointed `AI_FACE_DIR` / `FACE_SORTED_DIR` onto the read-only external drive, and `review_and_scope_service.py` queried nonexistent `album_media.album` instead of joining `albums.id = album_media.album_id`.
   - **Fix**: Redirected isolated AI artifacts (`AI_FACE_DIR` & `V9_TEST_OUTPUT_DIR/Face_Sorted`) onto internal ext4, fixed `album_media` JOIN queries, added `ai_tasks.scope_json`, added `ScanConfigModal` with server scope estimation and 1s live progress polling in `TaskManagerView`.

4. **People Timeline Count Wording & Visual Polish**
   - Fixed `GalleryGrid.tsx` date header wording to clearly distinguish viewport count (`in viewport`), paginated loaded count (`loaded of X total`), fixed `Filter people…` input `!pl-8` icon overlap, and fixed `.ps-btn-danger` WCAG contrast + `:disabled` state.
   - Confirmed historical `>= 90%` pending reviews in isolated DB remain untouched until manually reviewed.

5. **Safe Mode A vs Mode B Architecture**
   - Startup defaults to **Mode A (Read-Only Safe Preview)** blocking all DB & media writes.
   - Added **Mode B (Isolated Functional Test Mode)** gated behind preflight checks + `sqlite3.Connection.backup()` + explicit confirmation UI + one-click **Restore Pre-Test Backup**.
