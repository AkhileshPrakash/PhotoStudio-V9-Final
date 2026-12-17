# PhotoStudio V9 — Engineering Master Plan

- **Imported Source Repository:** `https://github.com/AkhileshPrakash/PhotoStudio-V9-Final`
- **Source Commit Baseline:** `dde633cb1fafe7eb6a39cc40734d8f1b98356a9c` (export commit `96992e179ca9a771c6d7eee12efc5c0708c210e4`)
- **Initial Baseline:** 42 acceptance checkpoints (7 Scoped PASS, 20 PARTIAL, 14 BLOCKED, 1 N/A -> 34 outstanding).
- **Architecture Rule:** Preserve all 14 existing components across Python backend, SQLite WAL DB, React/TypeScript UI, GTK/WebKitGTK 4.1 shell, Tauri shell, Online Task Manager (`127.0.0.1`), native Android Kotlin (`android-reference/`), Windows AI worker (`photostudio_worker/`), and OpenAPI contracts.

## Execution Phases & Status

1. **Phase 0 — Handover & Architecture Verification** (`DONE`)
   - Verified all 20 files inside `AI_STUDIO_HANDOVER/` match `20_HANDOVER_MANIFEST.json` checksums and left them untouched.
   - Audited desktop React components, Python controller/services, GTK shell, Windows worker, and Android Kotlin source.

2. **Phase 1 — Sync Rule Direction & Rule Governance (`dde633c`)** (`DONE — SOFTWARE VERIFIED; M51 PHYSICAL TEST PENDING`)
   - Documented and enforced fail-closed empty/disabled rule policy across Python (`mobile_sync_service.py`, `controller_server.py`) and Android (`SyncEngine.kt`, `Daos.kt`).
   - Hardened folder normalization, case-insensitive `pc_folder` prefix matching, traversal rejection, `upsert_mobile_sync_rule` deduplication, per-device rule toggle/delete, and streaming SHA-256 verification on Android downloads.

3. **Phase 2 — Ubuntu Desktop Workflows & Performance** (`DONE — BUILD & UNIT VERIFIED; WAYLAND PHYSICAL CHECK PENDING`)
   - Memoized virtualized `GalleryListRow` and `GalleryGridCard` components and wrapped sticky selection bar in `pointer-events-none` / `pointer-events-auto` to prevent scroll-event trapping during large selections.
   - Added non-destructive People Groups management UI and backend bridge endpoints preserving individual People profiles and enforcing no-auto-merge.
   - Hardened non-destructive FFmpeg video recovery (`recover_video_safe` + `_verify_recovered_video`) into isolated `APP_DIR/recovered/`.
   - Wired System & Parity diagnostics, Windows Worker Wake-on-LAN, and interactive Android Folder Sync Rule governance UI + global background task polling.

4. **Phase 3 — Windows AI Worker Headless/GUI Attachment & Diagnostics** (`DONE — UNIT/IPC VERIFIED; WINDOWS HW LOAD TEST PENDING`)
   - Fixed `NameError: tempfile` in `photostudio_worker/diagnostic.py` and unguarded `psutil` references in `WorkerClient.collect_hardware()`.
   - Added `PHOTOSTUDIO_WORKER_CPU_LIMIT`, `PHOTOSTUDIO_WORKER_RAM_LIMIT_MB`, and `PHOTOSTUDIO_WORKER_THREADS` enforcement and `apply_thread_limits()` (`OMP_NUM_THREADS`, `OPENBLAS_NUM_THREADS`, `MKL_NUM_THREADS`, `cv2.setNumThreads`).
   - Added atomic `worker_status.json` / `worker_control.json` headless-to-GUI attachment and Pause/Resume/Profile IPC.

5. **Phase 4 — Security, Dependency Manifests & Verification** (`DONE — WITHIN CONTAINER CAPABILITIES`)
   - Verified `127.0.0.1` loopback bind for Online Task Manager, Mode A read-only guards, Safe Preview protection, and TLS SHA-256 socket pinning.
   - Fixed Python 3.11 f-string backslash compatibility in `worker_package_service.py` and hardcoded `/mnt/data` path in `test_phase3_desktop_remediation.py`.
   - Created `/requirements.txt`, `/pyproject.toml`, `/.env.example`, `/photostudio/tests/test_completion_suite.py`, and `/AI_STUDIO_PROGRESS/`.
