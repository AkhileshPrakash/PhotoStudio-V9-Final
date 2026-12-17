# PhotoStudio V9 — Person Scan & Profile Verification

## Fixes Applied

1. **Writable Isolated AI Paths (`photostudio/core/config.py`, `photostudio/core/media.py`)**:
   - Redirected `AI_FACE_DIR` to `APP_DIR/ai_face` and `FACE_SORTED_DIR` to `V9_TEST_OUTPUT_DIR/Face_Sorted` when `PHOTOSTUDIO_DATA_DIR` is active, keeping `/run/media/` read-only while preserving `LEGACY_AI_FACE_DIR` for read-only crop fallback.
   - `copy_to_face_sorted()` skips physical file copying in safe preview and isolated test modes.
2. **Album & Group Scope SQL Fix (`photostudio/services/review_and_scope_service.py`)**:
   - Fixed `resolve_scan_scope_paths()` (`albums` & `person_group`) to join `album_media` with `albums` on `albums.id = album_media.album_id`, eliminating SQL failures caused by querying nonexistent `album_media.album`.
3. **Scoped & Persistable Scan Tasks (`photostudio/services/task_scheduler_service.py`, `photostudio/core/database.py`)**:
   - Added `ai_tasks.scope_json` column migration and wired `scope_cfg` through `enqueue_task`, `start_person_scan`, `_run_loop`, and `LocalTaskBackend.execute_person_scan` -> `scan_library_for_person(..., scope_cfg=...)`.
   - Preserved duplicate scan deduplication per `(person_name, scope_json)` and live progress stats (`speed_fps`, `eta_sec`, `elapsed_sec`, `stage`, `current_file`) returned on `GET /api/desktop/v1/tasks/status`.
4. **Frontend Controls (`ScanConfigModal.tsx`, `AIAndTasksViews.tsx`, `LibraryViews.tsx`, `GalleryGrid.tsx`)**:
   - Added `ScanConfigModal` supporting single/multi-person targets, scope (`unprocessed`, `entire_library`, `pending_review`, `albums`, `folders`, `selected_media`, `rescan_all`), media types (`both`, `photo`, `video`), and live server scope estimate (`/api/desktop/v1/tasks/scan_estimate`).
   - Added 1s task polling in `TaskManagerView` while queued/running/paused tasks exist, and Pause/Resume/Cancel/Retry buttons backed by `/api/desktop/v1/tasks/<id>/action`.
   - Added explicit Face Reference inspection (`/api/desktop/v1/media/faces`), add/remove reference actions (fixed `mobile_manage_person_reference` SQLite columns on `person_face_refs`), and non-merge rename protection (`PeopleView`).
   - Updated `GalleryGrid.tsx` count header to display `in viewport · loaded of total`.
