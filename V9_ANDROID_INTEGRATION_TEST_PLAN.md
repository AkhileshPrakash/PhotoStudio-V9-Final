# PhotoStudio V9 — Android RC2 Physical Integration Test Plan

**Frozen Contract:** `1.1.1-ps7.0.0` ([PhotoStudio-Contracts/openapi.yaml](file:///mnt/data/Projects/PhotoStudio-V9-Native/PhotoStudio-Contracts/openapi.yaml), `56` paths / `62` operations)  
**Target Devices:** Samsung Galaxy M51 (Normal + Secure Folder installs) and Samsung Galaxy S23 FE  
**Pre-Test Local Status:** All `56` OpenAPI paths and `62` operations verified present in `controller_server.py`; `test_03_online_tm_login_csrf_and_android_56_contract` passed locally (`200` on 19 core mobile GET endpoints + contract schema checks). **Physical device tests have not yet been executed.**

## 1. Pre-Conditions
1. Mount external drive read-only (`ro`) if testing full-res media streaming from `/run/media/akhilesh/AKHILESH/m51`.
2. Start isolated V9 controller: `~/.local/bin/photostudio-v9` (listening on HTTPS port `8767`, `0.0.0.0:8767`).
3. Ensure phone and Ubuntu PC are on the same LAN or private Tailscale network (do **not** enable Tailscale Funnel).

## 2. Physical Device Acceptance Matrix

| Step | Test Case | Procedure | Pass Criteria |
| --- | --- | --- | --- |
| A1 | UDP LAN Discovery & Manual / QR Pairing | Open **Mobile Devices -> Rotate Code** on desktop; pair Android RC2 via LAN or QR | Device appears in `Operations Center` & `Mobile Devices` with `connected` status; TLS cert pinned (`controller_cert.pem`) |
| A2 | Library, Thumbnail & Video Streaming | Browse All Media, Albums, People, and play an MP4 video on Android | Thumbnails load cleanly; video seeks cleanly via HTTP Range; private items stay hidden |
| A3 | Bidirectional Sync & Upload Staging | Capture 1 test photo on phone, run delta sync (`Sync Now`) | `sync/diff` & `uploads/init/chunk/finalize` complete without overwriting original external media |
| A4 | People, Pending Reviews & Scoped Scan | View People profiles, confirm/reject 1 synthetic test review (Mode B only), queue a scoped scan | Decision reflects on both Android & desktop SQLite WAL DB; `ai_tasks` progresses cleanly |
| A5 | Video to Picture Remote Extraction | Open Video to Picture from Android RC2, scrub & extract 1 frame | Extracted PNG/JPG saved under isolated output dir with provenance metadata |
| A6 | Preferences Sync & Tailscale Check | Toggle theme/preference sync; switch phone from LAN Wi-Fi to Tailscale | Preferences round-trip; Tailscale private IP connects cleanly; offline error message shown if controller stopped |
| A7 | Device Revocation & Token Renewal | Click **Revoke** in `Operations Center` -> verify phone receives `401` -> re-pair if needed | Revoked token immediately rejected (`401`); audit log records `mobile_device_revoked` |
