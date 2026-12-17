# PhotoStudio V9 — Complete Automated & Interactive Test Report

**Release Candidate Status:** `PHOTOSTUDIO_V9_RELEASE_CANDIDATE_READY`  
**Branch:** `v9/optimized-native-handover`  
**Test Execution Date:** `2026-12-09 IST`

## 1. Automated Test Summary

| Suite / Command | Scope | Result | Timing / Notes |
| --- | --- | --- | --- |
| `npm run lint` (`tsc --noEmit`) | All TypeScript sources & tests | **Passed** (`0` errors) | Clean |
| `npm test` (`vitest run`) | `parity.test.ts` (21) + `themeContrastAndControls.test.ts` (3) | **24 / 24 passed** | `1.20s` |
| `QT_QPA_PLATFORM=offscreen ./desktop-shell/ubuntu/verify-ubuntu-stack.sh` | Full Ubuntu verification stack + entire `photostudio/tests/` directory (including `test_v9_editors_and_ecosystem.py`, `test_v9_functional_mode_and_reviews.py`, `test_v9_native_integration.py`, `test_v9_optimization_and_scale.py`, `test_video_to_picture.py`, `test_r2_worker_security.py`, `test_core.py`, `test_agent1_regressions.py`, `test_agent2_coderabbit_fixes.py`, `test_ai_review_stress.py`) | **46 / 46 pytest passed** + **8 stack checks passed** (`0` failed) | `10.76s` |
| `VITE_RUNTIME_MODE=native npm run build` | Production Vite React bundle | **Passed** | `2.44s` |
| `~/.local/bin/photostudio-v9 --smoke-test` | Controller bind (`127.0.0.1:8767`), UI HTTP, TLS cert pinning | **`SMOKE_OK`** (`cert_pinned=True`) | Clean |
| GTK3 `WebKit2.WebView` UI Verification | Live `dist/` + isolated controller across `Home`, `AI Face`, `People`, `Editor`, `Sorting`, `Operations Center`, `Storage` at `1366x768` & `1920x1080` | **Passed** (`0` raw `<select>`, `overflowX: false`, `Graphite Studio` `rgb(25,27,30)`/`rgb(236,238,242)`) | `27s` |
| `scripts/benchmark-native-hardware.py` | SQLite WAL 10k/50k/100k + V2P 1080p FFmpeg HTTP bridge | **Passed** (`0.254 ms` paged query at 100k; `53.38 ms` 1080p inspect) | Clean |
| `npm run benchmark` | Frontend virtualization 100k scroll & 500-cycle heap test | **Passed** (`72` DOM cap, `0.003 ms` frame calc, `+3.26 MB` / 500 cycles) | Clean |
| Isolated Restart & Mixed-Workload Recovery | 60 concurrent mixed HTTP requests across 6 threads -> process exit -> controller restart -> `PRAGMA integrity_check` | **`ROUND_1_OK` (`0.187s`) & `RESTART_RECOVERY_OK` (`ok`)** | Clean |
| Power-Cut Recovery Verification | `bash -n`, `desktop-file-validate`, `status`, `enable`/`disable`, `flock` lock contention, missing SSD/network, expired 24h TTL | **All passed** (`PHOTOSTUDIO_V9_AUTOMATIC_RECOVERY_CONFIGURED`) | Clean |

## 2. Notes on Legacy Script Modules

- Modules in `photostudio/tests/` named `test_v3_*`–`test_v6_*` and `test_remove_from_person.py` are standalone CLI/script functions (`if __name__ == "__main__":`) rather than `pytest`/`unittest` cases, so pytest collects 0 items from them (`test_ai_review_stress.py::test_face_picker_and_screenshots` IS collected and passes via `photostudio/tests/conftest.py`).
- Physical Android RC2 device pairing and physical Windows laptop worker execution remain unexecuted in this session because neither device was connected on USB/LAN (`HARDWARE_REQUIRED`).
