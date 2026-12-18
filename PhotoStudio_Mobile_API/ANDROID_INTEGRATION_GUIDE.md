# PhotoStudio Mobile — Android Studio Integration Guide (API v1)

## 1. Discovery & Pairing
- **UDP LAN Discovery**: Broadcast `PHOTOSTUDIO_DISCOVER_V1` on UDP port `8766` to discover controller `{ip, port, name, version}`.
- **QR / Manual Pairing**: In Desktop → Connected Devices → **+ Pair Mobile**, obtain `{host, port: 8765, code, cert_sha256_prefix}` (valid 5 minutes, single-use).
- **Pair Endpoint**: `POST https://<host>:8765/api/mobile/v1/pair`
  ```json
  {
    "code": "MOB-A1B2C3",
    "device_name": "Samsung M51",
    "device_model": "SM-M515F",
    "os_version": "Android 12"
  }
  ```
- **Response**:
  ```json
  {
    "device_id": "mob_1a2b3c4d5e6f",
    "auth_token": "<persistent-bearer-token>",
    "permissions": {
      "browse_library": true,
      "upload_media": true,
      "download_media": true,
      "sync_folders": true,
      "manage_albums": false,
      "manage_people": false,
      "manage_ai_tasks": false,
      "review_ai_matches": false,
      "admin_controls": false
    },
    "controller_version": "6.0.0",
    "api_version": "v1"
  }
  ```

## 2. Authentication & Local-Network Restriction
- Include headers on all authenticated requests:
  - `X-PhotoStudio-Mobile-Device: <device_id>`
  - `X-PhotoStudio-Mobile-Token: <auth_token>`
- **Local Wi-Fi Only**: The Android client must check `ConnectivityManager` / `NetworkCapabilities.TRANSPORT_WIFI` and verify the approved SSID/subnet before starting or resuming media transfers. Never route bulk media sync over mobile data or Tailscale.

## 3. Resumable Phone-to-PC Backup
1. Compute `sha256` and `file_size` of local media file.
2. `POST /api/mobile/v1/uploads/init` with `{rel_dest: "DCIM/Camera/IMG_001.jpg", file_size, sha256}`.
   - If `{"duplicate": true}`, skip upload cleanly.
3. `POST /api/mobile/v1/uploads/chunk` with `{transfer_id, offset, chunk_b64}`.
4. `POST /api/mobile/v1/uploads/finalize` with `{transfer_id, mtime_epoch}`.
   - Server verifies SHA-256, moves to `Mobile_Backups/<DeviceName>/...` with collision-safe naming, and indexes into `media`.

## 4. Resumable PC-to-Phone Download & Sync
- `POST /api/mobile/v1/transfers/preview` with `{scope_type, targets}` returns `{file_count, total_bytes, files}`.
- `GET /api/mobile/v1/media/download?path=<rel_path>` supports `Range: bytes=<start>-<end>` (`HTTP 206`).
- `POST /api/mobile/v1/sync/diff` with `{sync_mode: "two_way_additive", pc_folder, phone_manifest}` returns `{to_upload, to_download, skipped_identical, conflicts}`.

## 5. Privacy & Security
- Private collections (`private_media`) and hidden files are excluded from all standard mobile endpoints (`HTTP 403` on direct download).
- Mobile devices are stored in `mobile_devices` and are never classified as AI processing workers.
- Full OpenAPI 3.0 spec: `GET /api/mobile/v1/openapi.json` (and `openapi.json` in this folder).
