# PhotoStudio V9 — Android Security Audit Report

**Date:** 2026-12-09 (IST)  
**Scope:** Mobile pairing, TLS pinning, token storage/revocation, path traversal, multipart/chunked uploads, Private Vault isolation, Mobile V2P (`1.2.0-ps7.0.0`), V7 safety

---

## Verified Security Controls

1. **TLS Certificate Pinning (`64-char SHA-256`):**
   - `create_mobile_pairing_code()` extracts the exact 64-hex SHA-256 fingerprint of `server.crt` into `qr_payload.cert_sha256` and `MOBILE_DEVICES` UI; `DiscoveryManager` (`UDP 8766`) also emits the full `cert_sha256` leaf hash while treating discovery hints as unverified until user confirmation.
2. **Per-Installation Token Isolation, Least Privilege & Rotation:**
   - Normal (`normal`) and Samsung Secure Folder (`secure_folder`) installations receive distinct `device_id`s and SHA-256 hashed bearer tokens. After synthetic Functional Test Mode concludes, M51 permissions reset strictly to `DEFAULT_MOBILE_PERMISSIONS` (`browse_library=True` only; all write/upload/review/AI-task/download/admin mutations denied by default).
   - `POST /api/mobile/v1/auth/renew` rotates tokens and `POST /api/mobile/v1/auth/revoke` invalidates immediately.
3. **Upload, Download & Path Traversal Guards:**
   - `init_resumable_upload`, `safe_resolve_source_path`, and `mobile_v2p_resolve_download` reject `..`, `/`, and `\\` traversal escapes (`400`/`403`/`404`) before resolving filesystem paths; `append_upload_chunk` rejects negative offsets (`400`).
4. **Private Vault Double-Gate (`403` Default Deny) Across Gallery & V2P:**
   - Private media is excluded from `/library`, `/favourites`, `/search`, `/folders`, `/thumbnails/{id}`, `/people/references`, `/relay/stage`, AND `/v2p/{inspect,frame_preview,extract,download}` (`is_private_media()` -> `403`). Access to `/private/library` requires PC-side `private_authorized=1`, `X-PhotoStudio-Private-Auth: 1`, and a short-TTL `X-PhotoStudio-Private-Session` token.
5. **External Media & Mode A (Safe Preview) Enforcement:**
   - `_EXTERNAL_MEDIA_BLOCKED_POSTS` and `_SAFE_PREVIEW_BLOCKED_POSTS` (including `/api/mobile/v1/v2p/extract` and `/api/mobile/v1/v2p/tasks/`) execute strictly in `_ControllerHandler.do_POST` against normalized URL path `p`. Original videos are never modified by extraction (`output_dir` stays inside `V9_TEST_OUTPUT_DIR/mobile_v2p` or isolated `Extracted_Frames`). Original V7 DB mtime (`71,860,224` B) remained untouched.
6. **Clean Sandbox Separation:**
   - Synthetic Functional Test Mode runs exclusively inside `/home/akhilesh/.local/share/photostudio-v9-synthetic` via `~/.local/bin/photostudio-v9-synthetic` and is never mixed into `~/.local/share/photostudio-v9-isolated/`.
