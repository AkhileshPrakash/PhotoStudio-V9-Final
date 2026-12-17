# 07 — API Contracts

## Specifications Included
1. `PhotoStudio_Mobile_API/openapi.json` — **62 paths, 68 operations** (`1.2.0-ps7.0.0`) covering health, pairing, mobile gallery, albums, upload/download, chunked transfer resume, sync diff/rules, People, AI review, tasks, and Video-to-Picture.
2. `PhotoStudio-Contracts/openapi.yaml` — Shared cross-device contract specification alongside `SYNC_PROTOCOL.md`, `EVENT_PROTOCOL.md`, `SECURITY_MODEL.md`, `COMPATIBILITY.md`, `mock_server.py`, and `fixtures.json`.
3. `PhotoStudio_Mobile_API/ANDROID_INTEGRATION_GUIDE.md` & `PhotoStudio-Contracts/ANDROID_INTEGRATION_GUIDE.md` — Integration notes for Android TLS pinning, pagination, and sync payloads.

## Critical Contract Notes
- **Authentication:** Device bearer/session tokens + pinned controller `cert_sha256`; no credentials may be transmitted before certificate pin verification succeeds.
- **Desktop Bridge & Mode Switching:** `/api/desktop/v1/mode/set` enforces isolation preflight checks before enabling `functional_test` (Mode B) and creates/verifies a pre-test database snapshot.
- **Android Sync Contract (`QA-039`..`QA-041`, `dde633c`):** `controller_server.py` adapts Android `local_items` sync diff requests, scopes downloads to enabled rules, includes SHA-256 hashes for deduplication, and honors rule direction.
