# 10 — Remaining Development & Verification Scope

Total Checkpoints: **42** | Scoped PASS: **7** | PARTIAL: **20** | BLOCKED: **14** | N/A: **1**
**Outstanding Checkpoints Requiring Completion/Verification: 34** (20 Partial + 14 Blocked).

## Priority Summary
1. **Verify `dde633c` Sync Direction on M51:** Confirm `two_way`, `phone_to_pc`, and `pc_to_phone` rules on physical Android + isolated controller.
2. **Ubuntu Desktop Open Workflows (AI Studio can implement & test in isolated WebKitGTK):**
   - Large-gallery scroll while selected (`#2`), GUI Face Recognition task initiation (`#4`), People Group CRUD UI (`#5`), genuine corrupt-video Media Health recovery (`#7`), Operations Center active-rule Sync (`#8`), System & Parity control outcomes (`#9`), Android Sync management controls (`#11`), Safe Preview endpoint mutation sweep (`#31`).
3. **Android Physical M51 Open Workflows (requires physical device):**
   - Automatic WorkManager phone-to-PC (`#12`) & PC-to-phone (`#13`) sync, two-way conflict policy & notification (`#14`), physical GUI transfer interrupt/resume/SHA-256 (`#16`–`#18`), sync restriction enforcement & restart persistence (`#19`).
4. **Windows Laptop 1 Open Workflows (requires Windows hardware):**
   - Attach interactive worker GUI to live paired state for Pause/Resume (`#20`, `#21`), save & persist custom CPU/RAM limits (`#22`, `#23`), enforce CPU/RAM limits under load (`#24`, `#25`), post-reboot synthetic AI task & duplicate prevention (`#26`, `#27`), Balanced restore (`#28`).
5. **Final Release & Owner Gates:**
   - Full regression rerun (`#36`), rebuild/re-manifest final artifacts (`#37`, `#38`, `#40`), physical Wayland smoothness (`#1`), final acceptance (`#42`).

## Outstanding Checkpoints Breakdown (34 Items)
| # | Area | Feature | Status | AI Studio Completable? | Physical HW Required? |
|---|---|---|---|---|---|
| 1 | Ubuntu Desktop | QA-014 physical multi-selection smoothness | BLOCKED | No (needs device/owner) | Yes |
| 2 | Ubuntu Desktop | Large gallery scrolling while selected | PARTIAL | Yes | Yes |
| 4 | Ubuntu Desktop | Face recognition with enrolled references | PARTIAL | Yes | No |
| 5 | Ubuntu Desktop | People group creation/management | BLOCKED | Yes | No |
| 7 | Ubuntu Desktop | Media Health recovery | PARTIAL | Yes | No |
| 8 | Ubuntu Desktop | Operations Center Sync/Revoke outcomes | PARTIAL | Yes | No |
| 9 | Ubuntu Desktop | System & Parity control outcomes | BLOCKED | Yes | No |
| 11 | Ubuntu Desktop | Android Sync management controls | PARTIAL | Yes | No |
| 12 | Samsung M51 | Automatic phone-to-PC sync | PARTIAL | No (needs device/owner) | Yes |
| 13 | Samsung M51 | Automatic PC-to-phone sync | PARTIAL | No (needs device/owner) | Yes |
| 14 | Samsung M51 | Two-way sync conflict handling | PARTIAL | No (needs device/owner) | Yes |
| 16 | Samsung M51 | Interrupt active transfer | BLOCKED | No (needs device/owner) | Yes |
| 17 | Samsung M51 | Resume interrupted transfer | BLOCKED | No (needs device/owner) | Yes |
| 18 | Samsung M51 | Resumed file SHA-256 and completion | BLOCKED | No (needs device/owner) | Yes |
| 19 | Samsung M51 | Sync settings and restrictions | PARTIAL | No (needs device/owner) | Yes |
| 20 | Windows Laptop 1 | Connected worker GUI Pause | BLOCKED | No (needs device/owner) | Yes |
| 21 | Windows Laptop 1 | Connected worker GUI Resume | BLOCKED | No (needs device/owner) | Yes |
| 22 | Windows Laptop 1 | Save custom CPU/RAM limits | PARTIAL | No (needs device/owner) | Yes |
| 23 | Windows Laptop 1 | Custom limits persist after restart | BLOCKED | No (needs device/owner) | Yes |
| 24 | Windows Laptop 1 | Actual CPU enforcement | BLOCKED | No (needs device/owner) | Yes |
| 25 | Windows Laptop 1 | Actual RAM enforcement | BLOCKED | No (needs device/owner) | Yes |
| 26 | Windows Laptop 1 | Synthetic AI task after reboot | BLOCKED | No (needs device/owner) | Yes |
| 27 | Windows Laptop 1 | AI result submission and duplicate prevention | BLOCKED | No (needs device/owner) | Yes |
| 28 | Windows Laptop 1 | Restore Balanced profile | PARTIAL | No (needs device/owner) | Yes |
| 31 | Security & Data Protection | Application Safe Preview protection | PARTIAL | Yes | No |
| 32 | Security & Data Protection | Protect original media and production DB | PARTIAL | Yes | No |
| 33 | Final Release Verification | Reconcile remaining partial/untested entries | PARTIAL | Yes | No |
| 34 | Final Release Verification | Fix newly discovered bugs | PARTIAL | Yes | Yes |
| 35 | Final Release Verification | Retest affected functions after fixes | PARTIAL | Yes | Yes |
| 36 | Final Release Verification | Targeted final regression | PARTIAL | Yes | No |
| 37 | Final Release Verification | Latest desktop frontend/controller versions | PARTIAL | Yes | Yes |
| 38 | Final Release Verification | Latest Android APK version | PARTIAL | Yes | Yes |
| 40 | Final Release Verification | Release packages/source provenance | PARTIAL | Yes | No |
| 42 | Final Release Verification | Final acceptance report | BLOCKED | No (needs device/owner) | Yes |
