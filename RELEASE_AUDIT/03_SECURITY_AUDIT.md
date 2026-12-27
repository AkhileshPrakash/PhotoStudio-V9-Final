# PhotoStudio V9 — Security Audit Summary

## Dependency & Static Checks

- **Frontend dependency audit (`bun audit`)**: `0` vulnerabilities found across `175` checked packages.
- **Frontend template safety (`src/`)**: No raw HTML injection sinks (`dangerouslySetInnerHTML`, `innerHTML`, `outerHTML`, `document.write`) and no dynamic code execution (`eval(`, `new Function`).
- **Python backend & worker scan**: No unsafe shell invocation (`shell=True`), no unsafe deserialization (`pickle.loads`, `yaml.load`).
- **SQL query note**: Table/pragma identifier formatting and placeholder lists are constructed from fixed internal constants; user values use parameterized `?` bindings.
- **Packaged artifact check**: `photostudio-v9_9.0.0_all.deb` and `PhotoStudio-v9.0.0-ubuntu-offline-bundle.tar.gz` were verified free of `.db`, `.pem`, `.key`, `.jks`, `.env`, `node_modules`, `__pycache__`, and personal filesystem paths.

## Hardening Changes Verified in This Release

1. **LAN-Only Controller Default Binding**: `validate_controller_bind_host()` permits loopback, RFC1918 private LAN, link-local, Tailscale (`100.64.0.0/10`), and interface wildcards while refusing public IP binds unless explicitly opted in via `PHOTOSTUDIO_ALLOW_PUBLIC_BIND=1` or `--allow-public-bind`.
2. **Scoped UDP Discovery**: `_DiscoveryResponder` no longer opens UDP port `8766` when the Controller is bound to loopback and advertises the explicit bind IP when pinned to a specific LAN interface.
3. **Certificate-Pinned Loopback IPC**: `_query_remote_controller()` now verifies the local controller certificate with TLS 1.2+ instead of using an unverified SSL context, and fails closed if the certificate is absent.
4. **Tamper-Evident Backups & Atomic Rollback**: `backup_db()`, `verify_backup()`, and `restore_db_backup()` enforce `PRAGMA quick_check` plus SHA-256 sidecar verification before accepting any backup, and snapshot the active database before rolling back.
5. **Path Traversal Protection**: Sync folder normalization and video recovery reject directory traversal (`..`) and absolute OS paths before touching the filesystem.
6. **Personal Path Cleanup**: Legacy fallback path `/run/media/akhilesh/AKHILESH/m51` is stripped during `.deb` staging.

## Remaining Host-Side Security Checks

- Verify TLS certificate pinning and QR/manual pairing on physical Galaxy M51 / S23 FE devices over LAN and Tailscale.
- Verify signed Windows worker updates and Ed25519 challenge-response on real Windows hardware.
- Sign the `.deb` / offline bundle checksums with your private release GPG key before distribution (do not store signing keys in git).
