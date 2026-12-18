# Copyable Prompt for Antigravity Desktop Development Agent

```text
You are maintaining the PhotoStudio Ubuntu desktop controller (Python / PySide6 / SQLite photostudio.db / OpenCV YuNet+SFace / HTTPS API on port 8765 + UDP discovery on port 8766 + optional Tailscale Online Task Manager on port 8770).

The PhotoStudio Android companion app (com.photostudio.gallery, Contract 1.1.1-ps7.0.0) has been audited and verified against all 56 OpenAPI paths under /api/mobile/v1/. Preserve all existing desktop features, database tables, and mobile API paths without breaking backward compatibility.

Please implement the following targeted improvements in the desktop controller:

1. OpenAPI Schema Completeness (`GET /api/mobile/v1/openapi.json`):
   - Update `info.version` to `"1.1.1-ps7.0.0"`.
   - Populate `components.schemas` so the live `/api/mobile/v1/openapi.json` matches the full request/response DTO definitions expected by automated contract tests.

2. Full 64-Character TLS Fingerprint in QR Pairing Payloads:
   - Keep `"cert_sha256_prefix"` for backward compatibility, and always include `"cert_sha256"` with the full 64-character lowercase hexadecimal SHA-256 fingerprint of the active HTTPS leaf certificate.
   - Do not weaken TLS pinning or expect Android to trust UDP 8766 discovery fingerprints automatically (Android intentionally ignores UDP pins and requires QR or manual 64-char verification).

3. Album Item Mutations (`POST /api/mobile/v1/albums/items`):
   - Complete SQLite persistence for adding and removing `media_ids` in `album_id` (`{"album_id": long, "action": "add"|"remove", "media_ids": [long]}`).
   - Advertise `"album_item_mutations": true` in `GET /api/mobile/v1/capabilities`.

4. Optional Authorized Power Control (`POST /api/mobile/v1/system/power`, Opt-In Only):
   - Only if enabled in desktop security settings, expose `POST /api/mobile/v1/system/power` (`{"action": "sleep"|"shutdown"}`) gated by `permissions.allow_power_control == true`, capability flag `"system_power_control": true`, rate limiting (429), and audit logging. Return 403 by default when disabled.

5. Verification Checklist Before Finishing:
   - Run automated pytest / API contract checks verifying:
     * 56 paths present in `/api/mobile/v1/openapi.json` with `info.version == "1.1.1-ps7.0.0"` and non-empty `components.schemas`.
     * `401` on all protected routes when `X-PhotoStudio-Mobile-Device` / `X-PhotoStudio-Mobile-Token` is missing or unapproved.
     * `400` on `POST /api/mobile/v1/uploads/chunk` with `offset < 0`.
     * `403` on `GET /api/mobile/v1/private/library` without both `X-PhotoStudio-Private-Auth: 1` and valid `X-PhotoStudio-Private-Session`.
     * Separate `installation_id` and `backup_dest_dir` isolation between `normal` and `secure_folder` mobile pairings.

6. UI/UX Parity (Optional Separate Track):
   - See `docs/design/DESKTOP_UI_SPECIFICATION.md` and `docs/design/DESKTOP_UI_AGENT_PROMPT.md` for matching the PhotoStudio Golden Taupe / 8-preset Theme Engine, Navigation Rail, and live worker/task telemetry cards in PySide6 / Qt6.
```
