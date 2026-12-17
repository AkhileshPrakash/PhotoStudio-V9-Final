# PhotoStudio V9 — Final Installation Guide

## 1. Ubuntu Desktop & Independent Service Management
- **Background Controller & Online TM (`systemd --user`):**
  - Service: `~/.config/systemd/user/photostudio-v9-controller.service` (runs independently of any AI/terminal session; `Restart=on-failure`).
  - Start: `systemctl --user start photostudio-v9-controller.service`
  - Stop: `systemctl --user stop photostudio-v9-controller.service`
  - Restart: `systemctl --user restart photostudio-v9-controller.service`
  - Status: `systemctl --user status photostudio-v9-controller.service`
  - Logs: `journalctl --user -u photostudio-v9-controller.service -f`
- **Desktop Window:** Launch `~/.local/bin/photostudio-v9` (attaches to the running `8767` controller cleanly; closing the window does not stop the background controller).
- Verify stack health: `QT_QPA_PLATFORM=offscreen ./desktop-shell/ubuntu/verify-ubuntu-stack.sh`.

## 2. Android Application (`0.2.0-rc3`, `versionCode=4`)
- **Signed Release APK:** `release_artifacts/PhotoStudio-v0.2.0-rc3-release.apk` (package `com.photostudio.gallery`).
- **Safe RC2-to-RC3 Data Migration Procedure (M51 `0.2.0-rc2` `DEBUGGABLE`):**
  1. Preserve `com.photostudio.gallery` (`0.2.0-rc2`) and test `com.photostudio.gallery.v9test` (`0.2.0-rc3`) side-by-side first.
  2. Before replacing `0.2.0-rc2`, back up `databases/photostudio_catalog.db*` and `files/datastore/` via `adb -s RZ8NB1A1FHE exec-out run-as com.photostudio.gallery tar -cf - databases files/datastore > m51_rc2_backup.tar`.
  3. Install `release_artifacts/PhotoStudio-v0.2.0-rc3-release.apk` (`adb install`).

## 3. Windows Distributed Worker & Tailscale
- Copy `worker_packages/photostudio_worker_windows_x64.zip` or `worker_packages/PhotoStudioWorkerSetup.exe` to Windows.
- Extract and run `install_windows.bat` (or `PhotoStudioWorkerSetup.exe`), then pair using the 8-digit code from **Connected Devices** in PhotoStudio Desktop.
- **Optional Windows Tailscale Setup:** Run `winget install --id Tailscale.Tailscale -e` on Windows, sign in to the owner's tailnet, and point the worker to `https://100.94.204.96:8767`.
