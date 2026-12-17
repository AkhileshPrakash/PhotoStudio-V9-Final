# PhotoStudio V9 — Physical Device Verification Checklist

Run the commands and checks below on physical owner hardware using **isolated test runtimes** (`PHOTOSTUDIO_SAFE_PREVIEW_MODE=1` and `.v9test` side-by-side Android package; keep RC2 untouched and keep original drive mounted `ro` or unmounted during testing).

## 1. Ubuntu Primary PC (Intel Core i3-10100 / 8 GB RAM / Intel UHD 630 / Wayland)
- [ ] Run host test venv: `pip install -r requirements.txt && pytest photostudio/tests -q`
- [ ] Rebuild & install isolated Ubuntu desktop bundle (`desktop-shell/ubuntu/install-ubuntu.sh --isolated`) and verify runtime commit/file provenance (#37).
- [ ] **#1 & #2 (`QA-014`):** Open a 3,000+ item synthetic gallery in WebKitGTK 4.1 on Wayland; select 15+ items via Shift/Ctrl; scroll rapidly top-to-bottom and confirm wheel/scrollbar works with sticky selection bar active and <= 16–33ms frame budget.
- [ ] **#4:** Initiate a Face Recognition scan directly from People/AI view with quality-approved references; confirm live global progress polling updates and pending review confirmation persists in SQLite.
- [ ] **#5, #7, #8, #9, #11:** Smoke-test People Group creation/rename/member add+remove/ungroup, real corrupt synthetic `.mp4` recovery + irrecoverable error banner in Media Health, System & Parity Diagnostics button, Operations Center WoL + Sync Now, and Folder Sync Rule toggles in Connected Devices.
- [ ] **#31:** Run Safe Preview HTTP/GUI write-endpoint sweep confirming 403 refusals when Safe Preview is active.

## 2. Samsung M51 (Android 12 — Side-by-Side `com.photostudio.gallery.v9test`)
- [ ] In `android-reference/`, run `./gradlew testDebugUnitTest assembleDebug -Pphotostudio.appIdSuffix=.v9test` and install via ADB without touching RC2.
- [ ] **#12, #13 (`dde633c`):** Test `upload_only`, `download_only`, `two_way`, disabled rules, empty rules (fail-closed zero transfers), and traversal rejection on live phone <-> isolated controller.
- [ ] **#14:** Stage same-filename / different-SHA-256 photo on phone and PC during `two_way` sync; confirm chosen conflict policy & visible notification.
- [ ] **#16, #17, #18:** Start a large synthetic video upload/download; toggle Wi-Fi or press Pause/Cancel; restore connection and resume via UI; confirm final SHA-256 matches source with zero duplicates.
- [ ] **#19:** Enable `Wi-Fi Only` and `Charging Only`; force-stop/relaunch `.v9test`; confirm preferences persist and background sync defers on battery/cellular.

## 3. Windows Laptop 1 (Windows 11 AI Worker)
- [ ] Deploy updated `photostudio_worker/worker.py` and `photostudio_worker/diagnostic.py`; run `python diagnostic.py` to confirm green self-check.
- [ ] **#20, #21:** With `PhotoStudioV9Worker` running headless, open worker GUI -> confirm it attaches showing `Connected-Idle` (not `Disconnected`); click `Pause` then `Resume` and confirm controller UI updates cleanly.
- [ ] **#22, #23, #24, #25, #28:** Save Custom limits (`55%` CPU, `1024 MB` RAM, `2` threads), restart worker, run synthetic face-recognition batch while measuring CPU% & working-set RAM, then restore `Balanced`.
- [ ] **#26, #27:** Reboot Windows Laptop 1, confirm auto-reconnect, complete synthetic leased AI task, and verify idempotent embedding counts in controller SQLite.

## 4. Final Owner Release Gates
- [ ] **#40, #41:** Generate final desktop/APK/worker packages and verify `sha256sum -c SHA256SUMS.txt`.
- [ ] **#42:** Replace temporary V9 branding logo per owner design, approve RC2->RC3 migration script, and sign off V7->V9 production cutover.
