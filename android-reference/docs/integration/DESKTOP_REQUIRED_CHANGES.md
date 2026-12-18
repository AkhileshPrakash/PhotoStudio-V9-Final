# PhotoStudio Desktop Controller — Required & Recommended Changes

All 56 OpenAPI paths (`1.1.1-ps7.0.0`) implemented in `HttpDesktopApiClient` already match the live Ubuntu controller (`https://192.168.1.5:8765/api/mobile/v1/openapi.json` had **0 path diffs** in the prior contract verification). Therefore, **no breaking endpoint changes are required** for core gallery browsing, chunked sync, People management, AI task control, private vault authorization, or APK self-updates.

Below are the **non-breaking desktop improvements** needed to close remaining schema, UX, and optional capability gaps cleanly.

---

## 1. Populate `info.version` and `components.schemas` in Live `/api/mobile/v1/openapi.json`

- **Existing Behavior:** Live `/api/mobile/v1/openapi.json` returns all 56 paths, but reports `info.version: "1.0.0-ps7.0.0"` and empty `components.schemas` (`{}`).
- **Required Behavior:** Align `info.version` to `"1.1.1-ps7.0.0"` and emit complete JSON Schemas inside `components.schemas` matching `docs/integration/openapi.yaml`.
- **Why Needed:** Enables automated schema contract diffing in CI without relying on external ZIP archives.
- **Proposed Endpoint:** `GET /api/mobile/v1/openapi.json` (existing).
- **Database Changes:** None.
- **Authentication:** Unauthenticated (same as `/health`, LAN-only).
- **Backward Compatibility:** 100% additive; existing clients ignore unknown fields.
- **Acceptance Test:** Fetch `/api/mobile/v1/openapi.json` and assert `info.version == "1.1.1-ps7.0.0"` and non-empty `components.schemas`.

---

## 2. Include Full 64-Character `cert_sha256` in QR Pairing Payloads

- **Existing Behavior:** Older QR payloads sometimes included only a 16-character `cert_sha256_prefix` (`QrPairingPayload.certSha256Prefix`).
- **Required Behavior:** Always include `"cert_sha256": "<64-hex-chars>"` alongside `"cert_sha256_prefix"` in the generated QR JSON payload.
- **Why Needed:** Android now enforces full 64-character SHA-256 certificate pinning (`OkHttpClientFactory.isValidFullSha256`) for all stored sessions. While Android can capture the leaf 64-char SHA-256 during QR bootstrap, emitting the full 64-char hash directly in the QR payload eliminates prefix ambiguity.
- **Proposed Payload:**
  ```json
  {
    "service": "photostudio",
    "api_version": "v1",
    "host": "192.168.1.5",
    "port": 8765,
    "code": "MOB-123456",
    "cert_sha256_prefix": "337c6018dd95155b",
    "cert_sha256": "337c6018dd95155b973b25880b5f52f59f00026e047b8963eb6168376fdad9bd"
  }
  ```
- **Backward Compatibility:** Android `QrPairingPayload.effectiveCertPin()` accepts both `cert_sha256` and `cert_sha256_prefix`.

---

## 3. Desktop Support for Remote Album Item Mutations (`POST /api/mobile/v1/albums/items`)

- **Existing Behavior:** Endpoint `/api/mobile/v1/albums/items` exists in the OpenAPI contract, and Android `DesktopConnectionViewModel.mutateRemoteAlbumItems` is wired, while desktop capabilities previously noted individual PC album item add/remove as `planned` on the desktop UI/DB side.
- **Required Behavior:** Persist `add` / `remove` mutations for `album_id` + `media_ids` in `photostudio.db` and return `{"album_id": 12, "updated_count": 3}` with `"album_item_mutations": true` in `GET /api/mobile/v1/capabilities`.
- **Database Changes:** Standard `album_items(album_id, media_id)` insert/delete inside SQLite transaction.
- **Authentication:** `X-PhotoStudio-Mobile-Device` + `X-PhotoStudio-Mobile-Token` (`401` if unapproved/revoked).
- **Acceptance Test:** `POST /api/mobile/v1/albums/items` with `{"album_id": 1, "action": "add", "media_ids": [10, 11]}` returns `200` and reflects on subsequent `GET /api/mobile/v1/albums`.

---

## 4. Optional Remote Desktop Power Control (`POST /api/mobile/v1/system/power`) — Proposed Future Endpoint

- **Existing Behavior:** Wake-on-LAN (`POST /api/mobile/v1/workers/wol`) is implemented and verified in contract; remote authorized sleep/shutdown of the desktop host is not part of the frozen 56-path V7.0.0 spec.
- **Required Behavior (If Desired):** Add opt-in, explicitly user-confirmed `POST /api/mobile/v1/system/power` (`action`: `"sleep"` | `"shutdown"`) gated by a desktop permission flag (`permissions.allow_power_control == true`) and capability flag (`"system_power_control": true`).
- **Security Requirement:** Disabled by default (`403 Forbidden`), rate-limited (`429`), and logged in audit trail.
- **Backward Compatibility:** Android checks `CapabilitiesResponse.supports("system_power_control")` before exposing any control.
