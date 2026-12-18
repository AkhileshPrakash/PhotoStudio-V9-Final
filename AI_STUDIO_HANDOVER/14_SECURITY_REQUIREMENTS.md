# 14 — Security & Privacy Requirements

1. **Original Media Protection:** Original photos/videos must never be modified, moved, deleted, or re-encoded. `is_external_media_mutation_forbidden()` and `PHOTOSTUDIO_SAFE_PREVIEW_MODE=1` must remain enforced on all mutating paths.
2. **Mode B Isolation Preflight:** `/api/desktop/v1/mode/set` must never bypass preflight checks and must create/verify a pre-test isolated SQLite snapshot before enabling writable test mode.
3. **Local-Only AI Inference:** YuNet + SFace ONNX inference runs strictly on-device or on authenticated LAN/Tailscale workers. No cloud uploads of photos or biometric embeddings.
4. **TLS Pinning Before Credentials (`QA-011`, `QA-012`):** Android and Windows workers must verify controller `cert_sha256` on the actual connection before sending any auth token, and redirects/reconnections must not bypass pinning.
5. **Loopback Online Task Manager:** `online_task_server.py` binds strictly to `127.0.0.1` (`8770`/`8772`) behind private Tailscale Serve, with `X-Frame-Options: DENY`, CSRF protection, and session auth. Never enable public Funnel.
6. **Private Vault:** Uses PBKDF2-SHA256 + AES-256-GCM (Web Crypto / Python `vault.py`) and Android Keystore/Biometric isolation. Never export vault items as unencrypted plaintext.
7. **Worker Result Integrity (`QA-025`, `QA-026`):** Invalid worker payloads must not alter unrelated People embeddings; empty/incomplete jobs must not be marked Completed; retries must be idempotent.
8. **Excluded From Export:** No `.db`/`.sqlite`, `.pem`/`.key`/`.jks`/`.keystore`, pairing tokens, passwords, personal logs, `node_modules`, or personal media are included in this repository.
