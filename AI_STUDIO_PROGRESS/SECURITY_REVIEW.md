# PhotoStudio V9 — Security & Privacy Review

## 1. Local-Only Biometric & AI Processing
- All face detection (YuNet) and embedding matching (SFace ONNX) remain strictly local or over authenticated LAN/Tailscale workers; zero cloud image uploads or cloud biometric APIs exist.
- People profiles never auto-merge: `desktop_bridge.handle_desktop_people_manage` rejects conflicting renames (`ValueError`) and `handle_desktop_people_groups_manage` sets `profilesPreserved: true` while grouping without merging identities.

## 2. Original Media & Safe Preview Protection
- `photostudio/core/config.py`: `is_external_media_mutation_forbidden()` enforces read-only protection on `/run/media/`, `/media/`, Safe Preview Mode (`PHOTOSTUDIO_SAFE_PREVIEW_MODE=1`), and isolated data directories unless explicitly enabled for synthetic testing.
- `desktop_bridge.py`: Mutating endpoints (`handle_desktop_people_groups_manage`, `handle_desktop_mobile_manage`, `handle_desktop_mobile_sync` writes, `handle_desktop_worker_manage` approve/revoke, `handle_desktop_duplicates_*`, `handle_desktop_trash_*`) enforce `_require_writable_mode()` (verified in `test_completion_suite.py`).
- `media_health_service.recover_video_safe()`: Rejects path traversal / escapes before disk access, writes exclusively to `APP_DIR/recovered/`, and keeps source files byte-for-byte intact (verified with real FFmpeg + SHA-256 comparison).

## 3. Loopback-Bound Online Task Manager & TLS Pinning
- `photostudio/core/config.py:246`: Hardcodes `settings.online_tm_bind_host = '127.0.0.1'` even if `settings.json` is edited; `online_task_server.py` enforces PBKDF2-SHA256 passwords, rate-limiting, `HttpOnly; SameSite=Strict` cookies, `X-Frame-Options: DENY`, and CSRF tokens.
- `photostudio_worker/worker.py`: `_build_pinned_opener` validates the controller certificate `cert_sha256` on the exact underlying TCP socket inside `_PinnedHTTPSConnection.connect()` before any credentials or jobs traverse HTTPS.

## 4. Sync Authorization & Path Safety (`dde633c` Hardening)
- `mobile_sync_service.py` & `controller_server.py`: Rejects `\x00`, drive letters (`C:\`), leading slashes, `.` and `..` path traversal; enforces fail-closed behavior on empty (`[]`) or all-disabled rule lists so zero unauthorized transfers or conflicts leak.
- `SyncEngine.kt` (`android-reference/`): Removed implicit default `DCIM/Camera` upload fallback when no rules are enabled; verifies rule direction for both uploads and downloads; validates streaming SHA-256 via `DigestOutputStream` before committing downloaded MediaStore items (deleting pending URIs on mismatch).

## 5. Secrets & `.env.example` Audit
- `/.env.example` contains documented comments only (zero plaintext API keys, passwords, certificates, or tokens).
- `AI_STUDIO_HANDOVER/` verified 100% unmodified (`19/19` manifest file SHA-256 matches plus `20_HANDOVER_MANIFEST.json`).
