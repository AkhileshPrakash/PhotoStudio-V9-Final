# PhotoStudio V9 — Release Notes, Upgrade & Rollback Guide

## Highlights (v9.0.0)

- **Real Ubuntu Debian package** (`photostudio-v9_9.0.0_all.deb`) and **offline installation bundle** (`PhotoStudio-v9.0.0-ubuntu-offline-bundle.tar.gz`) ready for Ubuntu 24.04 / 26.04.
- **Safer network defaults**: Online Task Manager stays strictly on `127.0.0.1:8770`; HTTPS Controller (`8765`) restricts binding to loopback, private LAN, and Tailscale networks by default and skips UDP discovery (`8766`) on loopback.
- **Stronger loopback IPC security**: Local desktop-to-controller requests require TLS 1.2+ verified against the local pinned certificate.
- **Tamper-evident backups & safe rollback**: Automatic pre-migration snapshots with SHA-256 checksums and SQLite `PRAGMA quick_check`, plus the `photostudio-v9-rollback` CLI helper.
- **Zero-data-loss guarantee**: Upgrading, rolling back, or uninstalling never deletes personal photos, videos, or databases.

## Install on Ubuntu 24.04 / 26.04

```bash
# Option A: Direct .deb install
sudo dpkg -i photostudio-v9_9.0.0_all.deb || sudo apt-get install -f -y

# Option B: Offline bundle
tar -xzf PhotoStudio-v9.0.0-ubuntu-offline-bundle.tar.gz
cd PhotoStudio-v9.0.0-ubuntu-offline
./install-offline.sh
```

Launch the desktop app with `photostudio-v9`, or enable the background controller service:

```bash
systemctl --user enable --now photostudio-controller.service
```

Optional Python CV/AI environment for full YuNet + SFace recognition:

```bash
python3 -m venv ~/.local/share/photostudio/venv
~/.local/share/photostudio/venv/bin/pip install -r /opt/photostudio-v9/requirements.txt
```

## Verify or Roll Back Your Database

```bash
# List available backups with timestamps, schema versions, and checksums
photostudio-v9-rollback --list

# Verify a specific backup without modifying anything
photostudio-v9-rollback --verify ~/.local/share/photostudio/backups/<backup>.db

# Restore a verified backup (automatically saves a pre_rollback snapshot first)
photostudio-v9-rollback --restore-db ~/.local/share/photostudio/backups/<backup>.db
```

## Uninstall (Keeps Your Media & Database Safe)

```bash
photostudio-v9-rollback --remove-app
sudo apt remove photostudio-v9
```

## Not Yet Built in This Package Set

- Android Release APK (`0.2.0-rc3`) — build on host with JDK 17+ and Android SDK via `scripts/build-all-releases.sh`.
- Windows Worker EXE installer — build on Windows (or Wine) with PyInstaller + NSIS using `worker_packages/PhotoStudioWorkerSetup.nsi`.
- Linux AppImage / Tauri v2 binary — build on host with `appimagetool` / Rust toolchain.
