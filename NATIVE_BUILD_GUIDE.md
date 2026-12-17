# PhotoStudio V9 — Native Build Guide (Ubuntu 22.04/24.04 & Windows 10/11)

## 1. Prerequisites

### Ubuntu 22.04 / 24.04 (Primary Target: Intel Core i3-10100, 8 GB RAM, Intel UHD 630)
- **Node.js 20+** and **npm**
- **Python 3.11+**, **FFmpeg**, **FFprobe**, **SQLite3**
- **Rust / Cargo** (`curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh`) for Tauri v2 native desktop shell
- **WebKitGTK & GStreamer system libraries** (automatically installed by `desktop-shell/ubuntu/install-ubuntu.sh`):
  `build-essential pkg-config libssl-dev libgtk-3-dev libayatana-appindicator3-dev librsvg2-dev libwebkit2gtk-4.1-dev gstreamer1.0-plugins-base gstreamer1.0-plugins-good gstreamer1.0-plugins-bad gstreamer1.0-libav ffmpeg sqlite3`
- Optional Intel UHD 630 hardware decode driver: `intel-media-va-driver-non-free` (`vainfo` should list `/dev/dri/renderD128`).

### Windows 10 / 11 (Secondary Target: Intel Core i3-class, 8 GB RAM)
- **Python 3.11+**, **FFmpeg** (on `PATH`), **PowerShell 5.1+**
- Optional (for native Windows Tauri desktop build): **Node.js 20+**, **Rust/Cargo**, **Visual Studio C++ Build Tools**, and **WebView2 Runtime**.

---

## 2. Ubuntu Native Build & Isolated Installation Commands

```bash
# 1. Verify dependencies, Python compilation, real FFmpeg tests, Vitest, SQLite WAL & native build
./scripts/antigravity-native-verify.sh

# 2. Install PhotoStudio V9 in ISOLATED side-by-side mode (safe alongside V7; ports 8767/8772)
./desktop-shell/ubuntu/install-ubuntu.sh --isolated

# 3. Build Ubuntu .deb bundle via Tauri v2 (once Rust/Cargo is installed)
cd desktop-shell/src-tauri
cargo tauri build --bundles deb
```

### Starting the Standalone Video-to-Picture Native HTTP Bridge (Loopback-Only)
```bash
python3 -m photostudio.services.v2p_http_server --host 127.0.0.1 --port 8769
```

---

## 3. Windows 10 / 11 Distributed Worker & Desktop Setup Commands

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass

# Install isolated Windows worker environment
.\desktop-shell\windows\install-windows.ps1

# Launch distributed worker throttled for i3-class 8 GB laptop (connects to isolated Ubuntu port 8767)
.\desktop-shell\windows\launch-windows-worker.ps1 `
  -ControllerUrl "https://<UBUNTU_LAN_OR_TAILSCALE_IP>:8767" `
  -MaxThreads 2 `
  -CpuLimitPercent 50
```
