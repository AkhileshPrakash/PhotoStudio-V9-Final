# PhotoStudio V9 — Android API & Contract Test Report

**Date:** 2026-12-09 (IST)  
**Test Suite:** `pytest -q photostudio/tests` (`51 passed`) + `npx tsc --noEmit` (`0` errors) + `npm test -- --run` (`24 passed`)  
**Contract Version:** `1.2.0-ps7.0.0` (`62` unique paths / `68` operations; backward-compatible over frozen `1.1.1-ps7.0.0` `56` paths / `62` ops)

---

## 1. Automated Contract, Dual-Client & Mobile V2P Verification Results

Executed against an isolated synthetic SQLite database and live HTTPS TLS `ControllerServer`:

1. **`test_01_qr_roundtrip_and_udp_discovery_cert_pin`:** **PASSED**
   - `get_network_endpoints()` selected physical LAN IPv4 (`192.168.1.9`).
   - `create_mobile_pairing_code()` emitted 64-char `cert_sha256`, 16-char prefix, `qr_payload`, and `qr_svg`.
   - Encoded QR matrix verified 100% byte-exact round-trip via `cv2.QRCodeDetector().detectAndDecode()`.
2. **`test_02_concurrent_dual_android_clients_and_rc2_contracts`:** **PASSED**
   - Simultaneously paired 2 client sessions (`Galaxy M51` `normal` + `Galaxy S23 FE` `secure_folder`) with isolated tokens.
   - Verified `/openapi.json` (`info.version == "1.2.0-ps7.0.0"`, `62` paths, populated `components.schemas`), `/capabilities` (`contract_version == "1.2.0-ps7.0.0"`, `base_contract_version == "1.1.1-ps7.0.0"`, `album_item_mutations == True`, `video_to_picture == True`), `/search?q=Roadtrip` album matching, `/people/groups` `PersonGroupDto` numeric `id` & `person_ids`, `/folders`, `/library`, `POST /albums/items`, HTTP `206` `?id=` download, raw binary chunked upload (`/uploads/chunk`) + negative-offset `400` + SHA-256 `/uploads/finalize`, multipart `/media/edited`, `/reviews/pending?person_id=` + `/reviews/decide` (`confirm` + `undo` + re-`confirm`), concurrent 2-client burst (`0` errors), and Private Vault `403`.
3. **`test_04_mobile_v2p_and_security`:** **PASSED**
   - Permission gates: `browse_library=False` blocked (`403`) on `/v2p/inspect` & `/v2p/frame_preview`; `manage_ai_tasks=False` blocked (`403`) on `/v2p/extract` & `/v2p/tasks`; `download_media=False` enforced on `/v2p/download`.
   - Security isolation: private video blocked (`403`) on `/v2p/inspect` & `/v2p/extract`; path traversal rejected (`400`/`403`/`404` on inspect, `400` on `/v2p/download`); Mode A Safe Preview (`PHOTOSTUDIO_SAFE_PREVIEW_MODE=1`) blocked (`/v2p/extract` -> `403`).
   - Functional V2P pipeline: synchronous `fixed_count=2` extraction persisted in `ai_tasks` (`person_id=0`, `task_type='video_to_picture'`), `/v2p/tasks` listed output, `/v2p/download` returned valid JPEG (`200`) + `206 Partial Content` Range bytes, and `async=True` extraction cancelled cleanly (`POST /v2p/tasks/{tid}/cancel` -> `Cancelled`).
4. **Full Regression Totals:**
   - **Python (`pytest -q photostudio/tests`):** **`51 passed in 33.16s`** (including `test_03_online_tm_login_csrf_and_android_56_contract` updated to `62` paths / `68` ops).
   - **TypeScript (`npx tsc --noEmit`):** **`0` errors**.
   - **Vitest (`npm test -- --run`):** **`24 passed` (`2/2` test files)**.

---

## 2. Live Physical Traffic Observed So Far (Galaxy M51)

- Live isolated DB paired `samsung SM-M515F` (`mob_0893b792fe2c`, Android 12, `0.2.0-rc2`) over HTTPS `192.168.1.9:8767 <-> 192.168.1.8:48498`.
- Synthetic sandbox `/home/akhilesh/.local/share/photostudio-v9-synthetic/drive/m51/PhotoStudio/logs/mobile_api_monitor.log` observed real M51 `200 OK` calls to `/events/stream`, `/health`, `/capabilities`, `/info`, `/storage`, `/folders`, `/albums`, `/tasks`, `/library`, `/workers`, `/diagnostics`, `/media_health`, `/trash`, and `/reports/summary` (`2.4 ms`–`83.1 ms` controller latency).

---

## 3. Updated Handover Bundle

- Sanitized directory & archive: [V9_ANDROID_INTEGRATION_HANDOVER/](file:///mnt/data/Projects/PhotoStudio-V9-Native/V9_ANDROID_INTEGRATION_HANDOVER) and [V9_ANDROID_INTEGRATION_HANDOVER.zip](file:///mnt/data/Projects/PhotoStudio-V9-Native/V9_ANDROID_INTEGRATION_HANDOVER.zip) (`28` files, `46,654` bytes, verified `0` `.db`/`.sqlite`/`.apk`/`.pem`/`.key`/`.npy`/media files).
