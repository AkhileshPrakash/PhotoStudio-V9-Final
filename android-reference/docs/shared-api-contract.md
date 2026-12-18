# PhotoStudio Shared Desktop & Worker API Contract

> **STATUS: AUTHORITATIVE FROZEN V7.0.0 SPECIFICATION (`1.1.1-ps7.0.0` / Live OpenAPI 56 Paths)**
>
> Verified against authoritative archive `PhotoStudio-Contracts.zip` (`10,211` bytes, SHA-256 `570891776DD924538C505F9B1302233411EC84F076DF65A1EF41D72A241FA82F`, `VERSION.txt`: `contract_version=1.1.1-ps7.0.0`, `openapi_paths=56`) AND live Ubuntu controller `https://192.168.1.5:8765/api/mobile/v1/openapi.json` (`0` path diffs).
> Use `HttpDesktopApiClient` for `/api/mobile/v1/` TLS-pinned integration once paired with the Ubuntu desktop controller, and keep mock-server / fixture testing strictly separated (`isMockClient = true`, `X-PhotoStudio-Mock: true`).

## 1. Transport, Discovery & Security
- **LAN Discovery (Verified Live):** UDP port `8766` — broadcast `"PHOTOSTUDIO_DISCOVER_V1"` to `255.255.255.255:8766` and active interface broadcast addresses -> live response `{"name":"akhilesh","ip":"192.168.1.5","port":8765,"version":"7.0.0","protocol":"1.0","cert_sha256":"337c6018dd95155b973b25880b5f52f59f00026e047b8963eb6168376fdad9bd"}`. Manual `IP:Port` and CameraX+ZXing QR fallback supported.
- **QR Pairing Payload:** `{service, api_version, host, port: 8765, code, cert_sha256_prefix}`.
- **Controller Base URL:** `https://{host}:8765/api/mobile/v1/` (`TLSv1.3` / `TLSv1.2+` with SHA-256 certificate prefix pinning via `OkHttpClientFactory.createPinnedTlsClient` & `PinnedOkHttpRegistry`).
- **Authentication Headers & Hardening (`v1.1.1`):**
  - `X-PhotoStudio-Mobile-Device: mob_xxxxxxxxxxxx`
  - `X-PhotoStudio-Mobile-Token: <auth_token>`
  - Enforces per-device rate limiting (`429`), negative chunk upload offset rejection (`400`), and `401 Unauthorized` on all protected routes without an approved device session.
- **Installation Isolation:**
  - Normal installation: `installation_type = "normal"`
  - Samsung Secure Folder installation: `installation_type = "secure_folder"` with independent `installation_id`, `device_id`, Keystore-encrypted token, DataStore preferences, Room DB, and `backup_dest_dir`.
- **Private Library Double-Gate Isolation:**
  - `POST /api/mobile/v1/private/unlock` requires PC `private_authorized = 1` + header `X-PhotoStudio-Private-Auth: 1` -> issues short-lived `X-PhotoStudio-Private-Session`.
  - `GET /api/mobile/v1/private/library` requires BOTH PC `private_authorized = 1`, `X-PhotoStudio-Private-Auth: 1`, AND valid `X-PhotoStudio-Private-Session` (else `403`).

## 2. All 56 OpenAPI Paths (`HttpDesktopApiClient`)
Every path in `PhotoStudio-Contracts/openapi.yaml` and live `/api/mobile/v1/openapi.json` is implemented in `HttpDesktopApiClient` and verified via `MockWebServer` in `ContractMockDesktopApiClientTest`:
- **Discovery / Auth / Negotiation (7):** `/health`, `/openapi.json`, `/pair`, `/capabilities`, `/auth/renew`, `/auth/revoke`, `/info`
- **Gallery / Media / Streaming / Editing (12):** `/library`, `/favourites`, `/search`, `/media/{id}`, `/thumbnails/{id}`, `/media/stream/{id}` (HTTP `Range` `206`), `/media/download`, `/media/edited`, `/folders`, `/albums` (`GET`/`POST`), `/albums/items` (`POST`), `/media/move` (`POST`)
- **People, Face References & Reviews (8):** `/people`, `/people/groups` (`GET`/`POST`), `/people/references` (`GET`/`POST`), `/people/profile/verify` (`POST`), `/people/subscriptions` (`GET`/`POST`), `/reviews/pending`, `/reviews/decide`, `/reviews/bulk` (`POST`)
- **Tasks & Workers (4):** `/tasks` (`GET`/`POST`), `/tasks/{task_id}/action`, `/workers`, `/workers/wol`
- **Uploads / Transfers / Sync & Live Events (12):** `/uploads/init`, `/uploads/chunk` (`offset >= 0` validated), `/uploads/finalize`, `/transfers/preview`, `/transfers/history`, `/transfers/{transfer_id}/cancel`, `/sync/diff`, `/sync/changes?cursor=<seq>`, `/sync/rules` (`GET`/`POST`), `/events/stream` (`Last-Event-ID` SSE), `/events/poll` (`GET` bounded fallback)
- **Private Vault (2):** `/private/unlock` (`POST`), `/private/library` (`GET`)
- **Storage / Trash / Relay / Updates / Diagnostics (11):** `/storage`, `/media_health`, `/trash`, `/trash/move`, `/trash/restore`, `/relay/pending`, `/relay/stage`, `/diagnostics`, `/apk/manifest`, `/apk/download/{channel}`, `/apk/upload`, `/reports/summary`

## 3. Development Mock Server
- `PhotoStudio-Contracts/mock_server.py` listens on `http://127.0.0.1:18765`, sets `X-PhotoStudio-Mock: true`, and serves `fixtures.json` (`/health`, `/pair`, `/library` — verified live HTTP `200 OK`).
- Android `ContractMockDesktopApiClient` provides in-memory fixture responses cleanly flagged with `isMockClient = true`. Mock responses are never reported as live Ubuntu controller verification.
