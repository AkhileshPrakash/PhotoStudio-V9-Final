# PhotoStudio V9 — Remaining Blockers & Hardware Dependencies

1. **Physical Android RC2 Integration (`HARDWARE_REQUIRED`)**:
   - Frozen contract `1.1.1-ps7.0.0` (`56` paths, `62` operations in `PhotoStudio-Contracts/openapi.yaml`) and TLS cert pinning verified via local contract/integration tests. Live pairing & bidirectional sync against physical Samsung Galaxy M51 / S23 FE devices remain to be executed by the user on LAN / Tailscale.
2. **Physical Windows Laptop Worker (`HARDWARE_REQUIRED`)**:
   - Worker lease, heartbeat, Ed25519 signature verification, and approve/revoke routes verified locally. Live Windows laptop worker registration & job execution remain to be tested when the Windows laptop is online.
3. **BIOS & Automatic Ubuntu Login (`USER_APPROVAL_REQUIRED` / Manual)**:
   - Gigabyte BIOS `AC BACK = Always On` and optional Ubuntu automatic login must be verified/enabled manually by the user (prohibited programmatically).
4. **Live V7 Production Cutover (`USER_APPROVAL_REQUIRED`)**:
   - PhotoStudio V9 remains isolated under `~/.local/share/photostudio-v9-isolated/` and `~/.local/bin/photostudio-v9`. V7 launcher (`~/.local/bin/photostudio`) and V7 database (`/run/media/akhilesh/AKHILESH/m51/PhotoStudio/database/photostudio.db`) remain untouched.
5. **Tauri Native Binary (`Optional / Not Built`)**:
   - Cargo/Rust Tauri binary was skipped (`--skip-tauri`), while the GTK3 + WebKitGTK 4.1 native shell (`photostudio_webkit_shell.py`) is built, installed, and verified (`SMOKE_OK`).
