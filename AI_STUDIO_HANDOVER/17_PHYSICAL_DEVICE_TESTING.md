# 17 — Physical Device Testing Guide

*Note: All specific personal hostnames, serials, and private IPs are sanitized in this guide.*

## 1. Ubuntu Primary PC (i3-10100 / 8 GB RAM / Intel UHD 630)
- Run isolated controller (`8767`) with `PHOTOSTUDIO_SAFE_PREVIEW_MODE=1`.
- Launch WebKitGTK shell via `desktop-shell/ubuntu/launch-ubuntu.sh` and verify Wayland scrolling, multi-select (`QA-014`), and Mode A/B switching with synthetic media.

## 2. Android Phone (Samsung M51 / Android 12)
- Connect via USB ADB or wireless ADB on local LAN.
- Install side-by-side test package (`com.photostudio.gallery.v9test`) — **never uninstall RC2 (`com.photostudio.gallery`)**.
- Pair via manual HTTPS (`port 8767`) or QR code against an isolated disposable controller; verify TLS pin, automatic sync scheduling, conflict policy, and interrupt/resume.

## 3. Windows Laptop 1 (AI Worker)
- Connect via local LAN or private Tailscale SSH.
- Verify scheduled task `PhotoStudioV9Worker` and interactive GUI state (`Pause`/`Resume`), save custom CPU/RAM limits, restart worker, run synthetic AI workload under resource caps, and verify post-reboot task completion.
