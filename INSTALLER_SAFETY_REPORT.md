# PhotoStudio V9 — Native Installation Safety & Network Isolation Report

## 1. Non-Destructive Side-by-Side Isolated Mode (`--isolated`)

To guarantee zero risk to the live PhotoStudio V7 production installation (`/run/media/akhilesh/AKHILESH/m51/PhotoStudioComplete/` and `/run/media/akhilesh/AKHILESH/m51/PhotoStudio/database/photostudio.db`), `desktop-shell/ubuntu/install-ubuntu.sh --isolated` enforces complete separation across all 8 runtime dimensions:

| Isolation Dimension | PhotoStudio V7 Production (PROTECTED — NEVER TOUCHED) | PhotoStudio V9 Isolated Test Mode (`--isolated`) |
| :--- | :--- | :--- |
| **Application Directory** | `/run/media/akhilesh/AKHILESH/m51/PhotoStudioComplete/` | Separate checkout (`/mnt/data/Projects/PhotoStudio-V9/`) |
| **SQLite Database** | `/run/media/akhilesh/AKHILESH/m51/PhotoStudio/database/photostudio.db` | `~/.local/share/photostudio-v9-isolated/photostudio.db` (or `PHOTOSTUDIO_TEST_DB`) |
| **Configuration Directory** | `~/.config/photostudio/` | `~/.local/share/photostudio-v9-isolated/config/` |
| **Thumbnail Cache** | `~/.cache/photostudio/thumbnails/` | `~/.local/share/photostudio-v9-isolated/cache/` |
| **Temporary Storage** | `/tmp/photostudio/` | `~/.local/share/photostudio-v9-isolated/tmp/` |
| **Systemd User Service** | Existing V7 service (never stopped or overwritten) | `photostudio-v9-controller.service` (installed disabled by default; requires explicit `systemctl --user enable --now`) |
| **Network Ports** | HTTPS `8765`, UDP `8766`, Online TM `8770` | HTTPS **`8767`**, UDP **`8768`**, Online TM **`8772`** |
| **Log Directory** | V7 logs | `~/.local/share/photostudio-v9-isolated/logs/` |

---

## 2. Network Binding Security Architecture (Loopback Bridge vs. Authenticated LAN Controller)

PhotoStudio V9 enforces a strict 3-tier network boundary:
1. **Desktop Loopback Bridge (`photostudio/services/v2p_http_server.py`)**:
   - Binds strictly to **`127.0.0.1:8769`** by default. Never exposed to LAN or public internet.
2. **Online Task Manager (`PHOTOSTUDIO_ONLINE_TM_HOST`)**:
   - Hardcoded to **`127.0.0.1`** in `desktop-shell/ubuntu/photostudio-controller.service` (`PHOTOSTUDIO_ONLINE_TM_HOST=127.0.0.1`). Remote access is exclusively via private `tailscale serve`.
3. **Authenticated Mobile & Worker HTTPS Controller (`PHOTOSTUDIO_CONTROLLER_HOST`)**:
   - Configurable (`0.0.0.0:8767` in isolated LAN/Tailscale testing, or `127.0.0.1` for local-only mode) with mandatory TLS + device pairing headers (`X-PhotoStudio-Mobile-Device` + `X-PhotoStudio-Mobile-Token`), Ed25519 worker approval, and dual-gate Private Vault headers (`X-PhotoStudio-Private-Auth: 1` + `X-PhotoStudio-Private-Session`).

---

## 3. Installer Safety Guards Verified

- **Root Rejection**: `install-ubuntu.sh` aborts immediately if executed as `root` (`EUID -eq 0`), keeping all config/data files strictly user-owned (`chmod 0700`).
- **Path Traversal Protection**: `validate_safe_output_dir()` in `video_to_picture_service.py` rejects `..` and null bytes (`\x00`), verified by `test_06_corrupt_video_and_path_traversal_rejection`.
- **Atomic File Output & Zero Source Mutation**: Every extracted frame writes to `.ps9_tmp_*` and atomically replaces (`os.replace`) into a collision-free filename, verifying source video SHA-256 before and after every job.
- **Zero Cloud Credentials**: `.env.example` contains zero uncommented `KEY=VALUE` lines (verified by `parity.test.ts`), eliminating credential prompts.
