# PhotoStudio V9 — Windows Worker Security Report

**Date:** 2026-12-09 (IST)  
**Scope:** Worker pairing, TLS cert pinning, Ed25519 updates, archive extraction safety, Private Album exclusion, V7 protection

---

## Verified Security Guarantees (`test_r2_worker_security.py` + `test_v9_cross_device_integration.py`)

1. **TLS Leaf Fingerprint Pinning:** `WorkerClient.pair()` captures and persists the 64-char SHA-256 `cert_sha256` fingerprint; subsequent `_request_json()` calls verify the peer certificate before sending `X-PhotoStudio-Device` + `X-PhotoStudio-Token`.
2. **Ed25519 Update Verification & Extraction Sandbox:**
   - Every update (`ubuntu_x64`, `windows_x64`) must pass SHA-256 + `Ed25519PublicKey.verify()` against `worker_ed25519_public.pem`.
   - Downloads stage strictly inside a randomized temp directory (`update_<hex>`), reject `..` / drive-letter / symlink zip entries (`0o120000`) and tar filters (`filter="data"`), save `worker.py.bak` for rollback, and validate `startup_ok.marker`.
3. **Private Album & Original File Isolation:** `_handle_lease` skips `..`/absolute paths and excludes hidden/private media when `restrict_private_to_local` is active. Workers receive only resized temporary JPEGs (`_encode_resized_jpeg_b64`) and never gain write access to V7 media or SQLite.
4. **No Embedded Secrets or Ubuntu Paths:** `PhotoStudioWorkerSetup.nsi` uses portable relative paths (`0` `/mnt/data` or `/home/akhilesh` matches), and private Ed25519 keys stay strictly on the controller.
