# 06 — Windows AI Worker

## Source & Packaging
- **Worker Runtime:** `photostudio_worker/worker.py` (version `7.0.0`) & `photostudio_worker/diagnostic.py`.
- **Install & Launch Scripts:** `desktop-shell/windows/install-windows.ps1`, `launch-windows-worker.ps1`, `uninstall-windows.ps1`.
- **Installer Spec:** `worker_packages/PhotoStudioWorkerSetup.nsi` & `worker_packages/manifest.json`.

## Architecture & Behavior
- **Authentication & Security:** Pairs with Ubuntu controller via HTTPS + `cert_sha256` pinning and worker token; automatically falls back from LAN discovery (UDP `8766`) to private Tailscale IP when controller DHCP address changes.
- **Resource Profiles:** `WorkerClient.get_effective_limits()` supports `eco` (`<=40%` CPU, `1024 MB`, `1T`), `balanced`, `performance` (`<=90%`, `3072 MB`, `2T`), and `custom` limits.
- **Cooling & Heartbeat (`BUG-AUDIT-006`):** Tracks active processing time rather than idle uptime and continues sending heartbeats during thermal cooling pauses.
- **Known Open Items:**
  - Scheduled headless worker (`PhotoStudioV9Worker`) runs separately from the interactive Windows GUI window (which showed `Disconnected / Not Paired` in QA).
  - Connected GUI Pause/Resume, saving & persisting custom CPU/RAM limits across restart, actual CPU/RAM enforcement under load, and post-reboot synthetic AI task execution remain open for verification.
