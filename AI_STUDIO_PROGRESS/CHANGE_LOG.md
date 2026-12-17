# PhotoStudio V9 — Change Log

## Environment & Packaging Manifests
- `/.env.example`: Added commented-only reference for `PHOTOSTUDIO_*` backend, controller, Online Task Manager, and Windows worker environment variables.
- `/requirements.txt` & `/pyproject.toml`: Added complete runtime, local AI (`onnxruntime`), PySide6, and dev/test Python dependency declarations (`>=3.11`).

## Python Backend & Controller (`photostudio/`)
- `/photostudio/services/mobile_sync_service.py`: Added `normalize_sync_folder`, `_VALID_SYNC_MODES`, `_UPLOAD_MODES`, `_DOWNLOAD_MODES`; hardened `compute_sync_diff` (path normalization, traversal guard, case-insensitive `pc_folder`, `COALESCE(hash, '')` media lookup, `trash_date IS NULL` filter, and `phone_shas` dedup on `to_download`); replaced upsert with idempotent folder-normalized upsert; added `set_mobile_sync_rule_enabled` and `delete_mobile_sync_rule`.
- `/photostudio/services/controller_server.py`: Hardened `_adapt_android_sync_diff` (supports `dict`/`str` items, fail-closed on `[]`/all-disabled rules, filters `conflicts`) and `_android_scoped_sync_downloads`; added routes `/api/desktop/v1/people/groups`, `/api/desktop/v1/mobile/sync`, `/api/desktop/v1/system/diagnostics`; added `400` validation mapping for `/api/mobile/v1/sync/rules`.
- `/photostudio/services/media_health_service.py`: Added `_verify_recovered_video` (`_run_ffprobe` + `decode_video_frame_ffmpeg`) and hardened non-destructive `recover_video_safe` into `APP_DIR/recovered`.
- `/photostudio/services/desktop_bridge.py`: Added `peopleGroups` in snapshot, `handle_desktop_people_groups_list`, `handle_desktop_people_groups_manage` (Mode A guard + `profilesPreserved: True`), `wol` action in `handle_desktop_worker_manage`, `handle_desktop_mobile_sync`, and `get_system_diagnostics_desktop()`.
- `/photostudio/services/mobile_extended_service.py`: Extended `mobile_manage_person_groups` `create` and `assign` to resolve both integer `person_id` values and string person names safely.
- `/photostudio/services/worker_package_service.py`: Extracted NSIS backslash paths into `yunet_nsis_line`/`sface_nsis_line` before f-string interpolation for Python 3.11 compatibility.

## Ubuntu Desktop React UI (`src/`)
- `/src/types.ts` & `/src/api/photostudioClient.ts`: Added `PersonGroup`, `MobileSyncRule`, `SystemDiagnosticsReport` types, new desktop endpoints, and client helpers.
- `/src/store/usePhotoStudioStore.ts`: Added `peopleGroups` CRUD actions, global background task polling (1500ms), `sendWorkerWol`, and async `triggerMobileSync`.
- `/src/components/GalleryGrid.tsx`: Extracted `React.memo` `GalleryListRow`/`GalleryGridCard` components and made sticky selection bar non-blocking to scroll wheel events (`pointer-events-none` / `pointer-events-auto`).
- `/src/components/LibraryViews.tsx`: Added non-destructive People Groups management bar & editor inside `PeopleView`.
- `/src/components/ToolsAndManagementViews.tsx`: Added loading/error handling for non-destructive video recovery and interactive System & Parity Diagnostics cards inside `HelpView`.
- `/src/components/OperationsCenterView.tsx` & `/src/components/AIAndTasksViews.tsx`: Wired `sendWorkerWol`, async `triggerMobileSync`, and interactive per-device Android **Folder Sync Rules** UI (`list_rules`, `upsert_rule`, `toggle_rule`, `delete_rule`).
- `/src/App.tsx`: Passed `store` and `onStatus` to `<HelpView />`.

## Windows AI Worker (`photostudio_worker/`)
- `/photostudio_worker/diagnostic.py`: Added missing `import tempfile`.
- `/photostudio_worker/worker.py`: Added `PHOTOSTUDIO_WORKER_CPU_LIMIT`, `PHOTOSTUDIO_WORKER_RAM_LIMIT_MB`, and `PHOTOSTUDIO_WORKER_THREADS` overrides; `apply_thread_limits()`; atomic `worker_status.json` / `worker_control.json` headless-to-GUI IPC; and safe `psutil` guards in `collect_hardware()`.

## Native Android Kotlin (`android-reference/`)
- `/android-reference/core/media/src/main/kotlin/com/photostudio/core/media/db/Daos.kt`: Added `SyncRuleDao.getAll()`.
- `/android-reference/app/src/main/java/com/photostudio/gallery/sync/SyncEngine.kt`: Implemented `normalizeSyncRelPath`, `evaluateSyncRuleScope`, `isPathAllowedByRules` with fail-closed empty/disabled rule behavior, filtered both upload and download paths by enabled rule direction, and added streaming SHA-256 verification (`DigestOutputStream`) in `downloadRemoteItemInternal()`.

## Regression Tests
- `/photostudio/tests/test_completion_suite.py`: Added stdlib `unittest` suite covering `dde633c` sync rules, People groups, Mode A/B guards, real FFmpeg non-destructive recovery, diagnostics, and worker IPC.
- `/photostudio/tests/test_phase3_desktop_remediation.py`: Replaced hardcoded `/mnt/data` path with repo-relative path.
- `/src/tests/parity.test.ts`: Added assertions for `peopleGroups` and new desktop endpoint constants.
- `/android-reference/app/src/test/java/com/photostudio/gallery/SyncAndSecurityUnitTest.kt`: Added `sync rules enforce direction fail closed on empty disabled and traversal paths`.
