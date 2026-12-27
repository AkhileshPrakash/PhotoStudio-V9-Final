# PhotoStudio V9 — Source-of-Truth Matrix

## External Repository Audit Status

All four requested GitHub repositories were checked from this build environment and returned **HTTP 404** without authentication (private repositories; no GitHub credentials or `.git` metadata are present in the container):

| Repository | Access Status | Notes |
| --- | --- | --- |
| `https://github.com/AkhileshPrakash/PhotoStudio-V9-Integrated` | Blocked (HTTP 404, private) | Not cloned or diffed from this container |
| `https://github.com/AkhileshPrakash/PhotoStudio-desktop` | Blocked (HTTP 404, private) | Not cloned or diffed from this container |
| `https://github.com/AkhileshPrakash/PhotoStudio-V9-AIStudio-Final` | Blocked (HTTP 404, private) | Not cloned or diffed from this container |
| `https://github.com/AkhileshPrakash/PhotoStudio-V9-Final` | Blocked (HTTP 404, private) | Imported workspace snapshot is already loaded at `/app/applet` |

Consequently, reconciliation below is verified strictly against the imported workspace snapshot (provenance baseline `dde633cb1fafe7eb6a39cc40734d8f1b98356a9c` in `AI_STUDIO_HANDOVER/19_SOURCE_PROVENANCE.json`, 19/19 handover documents verified unchanged).

## Winning Implementation Matrix (Current Integrated Workspace)

| Subsystem | Active Path | Version / Baseline | Notes |
| --- | --- | --- | --- |
| React + TypeScript Frontend | `src/` | `9.0.0` (Midnight Glassmorphism) | Virtualized 100k grid, 26/26 Vitest passing |
| Ubuntu Native Shell | `desktop-shell/ubuntu/` | WebKitGTK + systemd user unit | Packaged cleanly into `photostudio-v9_9.0.0_all.deb` |
| Tauri v2 Candidate Shell | `desktop-shell/src-tauri/` | Candidate source only | Not compiled in container (`rustc`/`cargo` absent) |
| Python Backend & SQLite WAL | `photostudio/` | Schema v15 | Pre-migration verified backups + safe rollback added |
| HTTPS Controller & IPC | `photostudio/services/controller_server.py` | Protocol `1.2.0-ps7.0.0` | LAN-only default bind + TLS 1.2+ pinned loopback IPC |
| Online Task Manager | `photostudio/services/online_task_server.py` | `127.0.0.1:8770` (isolated `8772`) | Strictly loopback-only behind private Tailscale Serve |
| Android Reference App | `android-reference/` | `0.2.0-rc3` (Room v4) | Source verified present; APK not built (no Android SDK) |
| Windows AI Worker | `photostudio_worker/`, `worker_packages/` | Headless IPC + resource limits | Source verified & tested; `.exe` not built (no NSIS/PyInstaller) |
| Shared API Contracts | `PhotoStudio-Contracts/`, `PhotoStudio_Mobile_API/` | `1.2.0-ps7.0.0` (62 paths) | Backward-compatible with Android RC2 (`1.1.1-ps7.0.0`) |
| Ubuntu Packaging & Rollback | `scripts/build-ubuntu-deb.sh`, `scripts/rollback-ubuntu.sh`, `scripts/build-all-releases.sh` | `9.0.0` | Real `.deb`, offline bundle, and rollback tarballs verified |
