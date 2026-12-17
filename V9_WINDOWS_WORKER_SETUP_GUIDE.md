# PhotoStudio V9 — Windows Worker Setup, Update & Rollback Guide

**Status:** `PHOTOSTUDIO_V9_WINDOWS_WORKER_READY_FOR_PHYSICAL_TESTING`  
**Version:** `7.0.0` (Protocol `1.0`, AI Model `yunet_2023mar+sface_2021dec_v1`)  
**Installer Signing Note:** Packages carry **Ed25519** cryptographic signatures verified by the worker updater; `PhotoStudioWorkerSetup.exe` does **not** carry a Microsoft Authenticode certificate (Windows SmartScreen may prompt "More info -> Run anyway" unless locally trusted).

---

## 1. Verified Artifact Locations & Checksums

See [V9_WINDOWS_WORKER_RELEASE_MANIFEST.json](file:///mnt/data/Projects/PhotoStudio-V9-Native/V9_WINDOWS_WORKER_RELEASE_MANIFEST.json):

| Artifact | Location | Size | SHA-256 |
| :--- | :--- | :---: | :--- |
| Windows Setup Installer | `worker_packages/PhotoStudioWorkerSetup.exe` | `36,277,769` B | `42a232421ef1a40444a62be68c2ba9c9c0798bc19dde4ae319cf4d567d0e59bd` |
| Portable Windows ZIP | `worker_packages/photostudio_worker_windows_x64.zip` | `36,136,398` B | `f9e4bcee6dd8fcd31c0fe1785fbbc4d4662334a365d436732aa6c4b660d76da0` |
| Ubuntu Worker Tarball | `worker_packages/photostudio_worker_ubuntu_x64.tar.gz` | `36,135,955` B | `396b6b13d41fdbcf3b87ce36dfabe03a2a056f98516c28e1ec032b5ea57353ac` |

## 2. Installation & Connection Steps (Windows Laptop)

1. Copy `worker_packages/PhotoStudioWorkerSetup.exe` (or `photostudio_worker_windows_x64.zip`) to the Windows laptop.
2. Run `PhotoStudioWorkerSetup.exe` -> installs into `%LOCALAPPDATA%\PhotoStudioWorker`, creates Desktop & Start Menu shortcuts, bootstraps `.venv` with `opencv-python`, `numpy`, `psutil`, `cryptography`, and launches the Worker GUI.
3. On Ubuntu (`~/.local/bin/photostudio-v9`), open **AI Workers** (`WorkersView`) / **Operations Center**, generate a worker pairing code.
4. In Windows Worker GUI: click **Auto-Discover** (UDP `8766`) or enter `192.168.1.9:8767` (LAN) / `100.94.204.96:8767` (private Tailscale), paste the pairing code, click **Connect / Reconnect**.
5. Approve the worker on Ubuntu, configure **Profile** (`Eco`, `Balanced`, `Performance`, `Custom`) and **Limits & Startup** (CPU cap, RAM cap, threads, idle-only, pause on battery, optional Windows login autostart).

## 3. Updates, Uninstall & Rollback

- **Updates:** Automatic between batches when enabled (`auto`/`notify`/`manual`), verified by SHA-256 + Ed25519 before staging (`%APPDATA%\PhotoStudioWorker\rollback\worker.py.bak` saved automatically).
- **Uninstall:** Run Start Menu -> **Uninstall** (`%LOCALAPPDATA%\PhotoStudioWorker\Uninstall.exe`). Config stays isolated in `%APPDATA%\PhotoStudioWorker`.
- **Rollback:** Call `WorkerClient.rollback_update()` or copy `%APPDATA%\PhotoStudioWorker\rollback\worker.py.bak` over `worker.py`.
