# PhotoStudio Android Integration Guide (`com.photostudio.gallery`)

- **Application**: PhotoStudio
- **Package**: `com.photostudio.gallery`
- **Minimum SDK**: Android 9 / API 28
- **Android Studio Project**: `C:\Users\akhil\AndroidStudioProjects\PhotoStudio`
- **Test Devices**: Samsung Galaxy M51, Samsung Galaxy S23 FE
- **Contract Version**: `v1.0.0-ps7.0.0` (Frozen V7.0 API `/api/mobile/v1/`)

---

## 1. Connecting from Android (`OkHttp` + TLS Pinning)
1. **LAN Discovery (UDP `8766`)**: Send `"PHOTOSTUDIO_DISCOVER_V1"` to `255.255.255.255:8766` → JSON `{ip, port: 8765, name, version}`.
2. **QR / Manual Pairing (`POST /api/mobile/v1/pair`)**:
   - Desktop **Mobile Devices → + Pair Phone** displays QR JSON `{service, api_version, host, port: 8765, code, cert_sha256_prefix}`.
   - Normal app installation passes `installation_type = "normal"`; Secure Folder installation passes `installation_type = "secure_folder"` with its own `installation_id`.
   - Persist `{device_id, auth_token, cert_sha256_prefix}` in `EncryptedSharedPreferences`.
3. **Request Headers**:
   ```http
   X-PhotoStudio-Mobile-Device: mob_xxxxxxxxxxxx
   X-PhotoStudio-Mobile-Token: <auth_token>
   ```
4. **Local Wi-Fi Restriction**: Use `WorkManager` with `NetworkType.UNMETERED` and verify Wi-Fi before uploads/downloads/sync. Never use Tailscale or cellular data for bulk media sync.

## 2. Development Mock Server (For Android Studio Before PC Pairing)
Run on your PC or Windows machine:
```bash
python mock_server.py
```
Listens on `http://127.0.0.1:18765` (adds header `X-PhotoStudio-Mock: true`, serves `fixtures.json`).

## 3. Sample Kotlin Request / Response Payloads
- **Pair (`POST /api/mobile/v1/pair`)**:
  - Request: `{"code":"MOB-A1B2C3","device_name":"Samsung M51","device_model":"SM-M515F","os_version":"Android 12","installation_id":"inst_m51_norm","installation_type":"normal","apk_version":"1.0.0"}`
  - Response `200`: `{"device_id":"mob_...","auth_token":"...","backup_dest_dir":"Mobile_Backups/Samsung_M51_normal","approval_status":"approved","permissions":{...},"controller_version":"7.0.0","api_version":"v1"}`
- **Library (`GET /api/mobile/v1/library?limit=50&offset=0`)**:
  - Response `200`: `{"items":[{"id":1,"path":"DCIM/Camera/IMG_001.jpg","kind":"photo","date":"2026-12-01","size":2048576}],"limit":50,"offset":0}`
- **Private Library (`GET /api/mobile/v1/private/library`)**:
  - Requires PC `private_authorized = 1`, header `X-PhotoStudio-Private-Auth: 1`, AND a valid `X-PhotoStudio-Private-Session: <private_session_token>` header obtained via `POST /api/mobile/v1/private/session`. Without PC authorization or a valid private-session token, returns `403`.
