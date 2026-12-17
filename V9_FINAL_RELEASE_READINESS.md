# PhotoStudio V9 — Final Release Readiness Report

**Date:** 2026-12-09 (IST)  
**Branch:** `v9/optimized-native-handover`  
**Status Classification:** `PHOTOSTUDIO_V9_DESKTOP_ACCEPTED_CROSS_DEVICE_TESTING_READY`  
**Note on Scope:** Desktop UX and isolated V9 backend stability are verified and user-approved across all 11 desktop categories. **Full production readiness (`PHOTOSTUDIO_V9_PRODUCTION_READY`) is NOT claimed** because physical Android (Samsung Galaxy M51 / S23 FE) and physical Windows laptop distributed worker acceptance tests remain pending live hardware execution.

---

## 1. User-Approved Desktop Acceptance (`11 / 11` Categories)

All 11 desktop evaluation categories were personally tested and approved by the user on Ubuntu desktop:

1. Application startup speed
2. Theme and overall appearance
3. Gallery scrolling and thumbnails
4. Photo and video playback
5. Video to Picture
6. People and AI Face recognition
7. Pending review and sorting
8. Photo and video editors
9. Task Manager and background processing
10. Operations Center
11. Settings and theme switching

---

## 2. Post-Acceptance Bug Fixes & Root-Cause Resolutions

All three previously reported background test/service issues were diagnosed, fixed, and verified:

1. **`task-51` (`pytest` DB / config path leakage):**
   - *Root Cause:* Stale module-level `CONFIG_DIR`, `AI_FACE_DIR`, and `PRIVATE_DIR` imports and `resolve_scan_scope_paths` opening a database connection on empty targets when switching `PHOTOSTUDIO_TEST_DB`.
   - *Fix:* Fixed dynamic config/DB lookup and test teardown cleanup in `photostudio/api/controller_server.py`, `photostudio/services/person_ai_service.py`, `photostudio/services/vault.py`, `photostudio/services/review_and_scope_service.py`, `photostudio/tests/conftest.py`, `photostudio/tests/test_core.py`, `photostudio/tests/test_v9_editors_and_ecosystem.py`, and `photostudio/tests/test_v9_functional_mode_and_reviews.py`. Also added `"cached_hits": 0, "newly_extracted": 0, "elapsed_sec": 0.0` to early-return dicts in `scan_multiple_people`.
2. **`task-330` (Online Task Manager `POST /login` `RemoteDisconnected`):**
   - *Root Cause:* `photostudio/services/online_task_server.py:206` referenced undefined `_AUTH_FAILS.pop(ip, None)` instead of `_FAIL_RATE.pop(ip, None)` upon successful login.
   - *Fix:* Updated line 206 to `_FAIL_RATE.pop(ip, None)`. Verified with `test_v5_4_complete.py` (`rc=0`), `test_v6_0_complete.py` (`rc=0`), and `test_03_online_tm_login_csrf_and_android_56_contract`.
3. **`task-388` (Native WebKit shell `SIGTERM` shutdown hang):**
   - *Root Cause:* Raw `GLib.unix_signal_add` did not wake `Gtk.main()` reliably alongside Python signal handlers.
   - *Fix:* Updated `desktop-shell/ubuntu/photostudio_webkit_shell.py` to dispatch clean teardown via `signal.signal(..., lambda: GLib.idle_add(...))`, paired with `httpd.daemon_threads = True` and `poll_interval=0.25`. Verified `SIGTERM rc=0`, `shutdown_ms=765.6`, and `leftovers=[]` across two clean relaunch cycles (`858.4 ms`, `754.7 ms`).
4. **Portable Windows NSIS Worker Script (`worker_package_service.py`):**
   - *Fix:* Updated `build_windows_setup_exe()` (`photostudio/services/worker_package_service.py`) to use relative `OutFile "PhotoStudioWorkerSetup.exe"`, `File "_nsis_stage\\..."`, and `cwd=str(PACKAGES_OUT_DIR)`, eliminating machine-specific `/mnt/data` or `/home/akhilesh` paths from generated worker packages and `.nsi` scripts.

---

## 3. Automated Test & Legacy Regression Scope

| Suite | Scope / Status | Notes / Limitations |
| :--- | :--- | :--- |
| `npm run lint` (TypeScript / ESLint) | Verified after final edits | Enforces strict TS compilation |
| `npm test` (Vitest) | `24 / 24` passing | Verified after final edits |
| `pytest` (isolated `PHOTOSTUDIO_TEST_DB`) | `47 / 47` passing | Core V9 services, Functional Test Mode, editors, ecosystem, Online TM, Android 56/62 contract |
| `QT_QPA_PLATFORM=offscreen ./desktop-shell/ubuntu/verify-ubuntu-stack.sh` | `8 passed · 3 warnings · 0 failed` | Native Ubuntu stack verification |
| `~/.local/bin/photostudio-v9 --smoke-test` | Verified after isolated install | Isolated launch & exit smoke check |
| Legacy `test_v5_3_complete.py` | `rc=0` (`V5_3_SUITE_PASSED`) | Fixed missing `get_online_task_server` import |
| Legacy `test_v5_4_complete.py` & `test_v6_0_complete.py` | `rc=0` against isolated temp DB copies | Verified Online TM + worker package Ed25519 signing |
| Legacy standalone `test_v3_*` – `test_v5_2` | Out of scope / require legacy fixtures | Depend on pre-populated DBs or `/run/media/.../Face_Sorted` fixtures not modified in V9 |

---

## 4. Performance, Stability & Security Summary

- **30.5-Minute Isolated Soak (`task-313`):** `1830.02 s`, `122` cycles, `976` requests, `0` errors, RSS `715.23 -> 450.87 MiB`, PSS `463.77 -> 314.03 MiB`, FDs `164 -> 97`, `PRAGMA quick_check = ok`.
- **Real Launcher Footprint (`task-371`):** Controller listen `663.3 ms`; total tree RSS `653.15 MiB`, total PSS `293.27 MiB`, idle CPU `0.0%`.
- **Android API Contract (`1.1.1-ps7.0.0`):** `PhotoStudio-Contracts/openapi.yaml` (`56` paths, `62` operations) audited against `controller_server.py` (`0` missing handlers); live local HTTP `GET` checks on `19` endpoints returned `200`.
- **Windows Worker Packaging:** Ed25519-signed bundles verified (`photostudio_worker_ubuntu_x64.tar.gz`, `photostudio_worker_windows_x64.zip`, `sig_ok=True`); zero `/mnt/data` or `/home/akhilesh` absolute paths remain.
- **V7 Safety & Privacy:** V7 database (`/run/media/akhilesh/AKHILESH/m51/PhotoStudio/database/photostudio.db`) checked read-only (`PRAGMA quick_check = ok`, `6,868` media, `58` people, unchanged `mtime`). All 3 GitHub repositories verified `PRIVATE`.

---

## 5. Remaining Gates Before Production Rollout

1. **Physical Android RC2 Verification:** Execute `V9_ANDROID_INTEGRATION_TEST_PLAN.md` on Galaxy M51 / S23 FE (QR/manual pairing, Tailscale TLS pinning, backup/restore, sync).
2. **Physical Windows Worker Verification:** Execute `V9_WINDOWS_WORKER_TEST_PLAN.md` on the Windows laptop (NSIS installer, registration, heartbeat/lease, Ed25519 self-update).
3. **Final Cutover Authorization:** Do **NOT** overwrite V7 (`/run/media/akhilesh/AKHILESH/m51/PhotoStudioComplete/` or V7 DB) without explicit user authorization after cross-device checks pass.

---

**Milestone Achieved:** `PHOTOSTUDIO_V9_DESKTOP_ACCEPTED_CROSS_DEVICE_TESTING_READY`
