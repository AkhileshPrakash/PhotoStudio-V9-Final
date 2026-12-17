# Security Model

- **Transport**: TLS 1.2+ with SHA-256 certificate pinning (`cert_sha256_prefix` from QR pairing).
- **Pairing**: Single-use 5-minute pairing code (`MOB-XXXXXX`) + explicit PC approval (`approval_status='approved'`).
- **Headers**: `X-PhotoStudio-Mobile-Device` + `X-PhotoStudio-Mobile-Token`.
- **Installation Isolation**: Normal (`normal`) and Secure Folder (`secure_folder`) installations receive distinct `device_id`s, tokens, permissions, and backup directories.
- **Private Library Isolation**: Requires `private_authorized=1` on the device, `X-PhotoStudio-Private-Auth: 1` header, AND a valid `X-PhotoStudio-Private-Session` token (issued by `POST /api/mobile/v1/private/session`); excluded from normal `/library`, `/search`, `/thumbnails`, and `/sync`.
