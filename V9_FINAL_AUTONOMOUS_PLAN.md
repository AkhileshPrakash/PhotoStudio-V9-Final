# PhotoStudio V9 — Final Autonomous Execution Plan

- **Workspace:** `/mnt/data/Projects/PhotoStudio-V9-Completion`
- **Branch:** `v9/urgent-completion-20261210`
- **Accepted Desktop Baseline:** `v9.0.0-desktop-accepted` (`281cf04e6ea967c948b92a51fd6dd805e5aed712`)
- **Cross-Device Checkpoint:** `1c22d65`
- **Target Deadline:** 2026-12-10 17:00 IST

## Execution Phases
1. **Android RC3 Completion & Compilation:** Implement `1.2.0-ps7.0.0` contract, 6 V2P endpoints + `PcVideoToPictureScreen.kt`, direct `album_id`/`folder` `/api/mobile/v1/library` filtering, PC Trash UI actions, and configurable `8772`/`8770` Online Task Manager policy; verify Gradle unit tests, lint, debug APK, and release-signed APK.
2. **Signing Compatibility & Physical M51 Testing:** Compare APK signing certificates against installed `com.photostudio.gallery` (`0.2.0-rc2`, `versionCode=3`); preserve existing app/data; install isolated `.v9test` (`0.2.0-rc3`, `versionCode=4`) side-by-side on `RZ8NB1A1FHE`.
3. **Windows Worker & Distributed AI Processing:** Build Ed25519-signed worker packages (`worker_packages/`), deploy to `photostudio-windows`, verify hardware/ISA/profile detection, run YuNet benchmark, pair/approve worker `wrk_25798da5efbb`, and execute end-to-end distributed job lease/submit.
4. **Cross-Device LAN & Tailscale Verification:** Verify `192.168.1.9:8769` (LAN) and `100.94.204.96:8769` (Tailscale) for `1.2.0-ps7.0.0` endpoints without exposing Funnel or public routes.
5. **Regression, Performance & Security Suites:** Run `pytest`, `npm run lint`, `npm test`, `verify-ubuntu-stack.sh`, `test_v5_3_complete.py`, `test_v5_4_complete.py`, `test_v6_0_complete.py`, SQLite integrity checks, and live API security boundary checks.
6. **Release Packaging & Final Documentation:** Generate release artifacts, SHA-256 manifest, and all `V9_FINAL_*` reports and owner acceptance checklist.
