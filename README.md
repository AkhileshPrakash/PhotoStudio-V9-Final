# PhotoStudio V9 (RC3 — Acceptance Preview)

> **Status:** **RC3 Acceptance Preview** — Not a fully certified production release. AutoPilot is disabled by default. Windows standalone `.exe` packaging and Ubuntu 22.04/24.04 native `.deb` caches/AppImages are prepared in `.github/workflows/native-cross-platform-builds.yml` and await native CI execution.

PhotoStudio V9 is a local-first, privacy-focused photo & video organizer, album manager, and distributed AI face-grouping suite across **Ubuntu**, **Windows**, and **Android**.

![PhotoStudio V9 Preview](docs/screenshots/photostudio-v9-preview.png)

## Key Implemented Features
- **Local-First Gallery & Albums:** Organize photos/videos, create albums, search/filter, and manage thumbnails without uploading personal media to external clouds.
- **Distributed AI Face Detection & Grouping:** Uses OpenCV **YuNet** (`face_detection_yunet_2023mar.onnx`) and **SFace** (`face_recognition_sface_2021dec.onnx`) on CPU with configurable worker resource profiles (`Eco`, `Balanced`, `Performance`, `Custom`).
- **Controller & Worker Architecture:** Run the main Controller on your primary Ubuntu PC and offload AI face processing to secondary Ubuntu or Windows workers over authenticated TLS.
- **Android Companion App:** Side-by-side isolated `com.photostudio.gallery.v9test` client for gallery viewing, device pairing, and folder-rule synchronization.
- **Flexible Storage:** Choose any writable local drive or secondary SSD/HDD during first-launch setup.

## Supported Operating Systems & Hardware
| Component | Supported OS / Arch | Runtime Notes | Verification Status |
|---|---|---|---|
| **Ubuntu Controller** | Ubuntu 26.04 x64 (verified rootless); Ubuntu 24.04 & 22.04 x64 (CI-prepared) | Python 3.14 / 3.12 / 3.10 + WebKitGTK (`gir1.2-webkit2-4.1`) | Rootless 26.04 PASS; 22.04/24.04 awaiting native CI/device test |
| **Ubuntu Worker** | Ubuntu 26.04 / 24.04 / 22.04 x64 | Includes CPU/RAM resource controls & worker GUI | Rootless 26.04 PASS; 22.04/24.04 awaiting native CI/device test |
| **Windows Worker** | Windows 10 / 11 x64 | `PhotoStudioWorkerSetup.exe` / portable ZIP (currently requires Python 3.10+; zero-Python PyInstaller build via GitHub Actions) | Scripts prepared; awaiting Windows CI/physical test |
| **Android App** | Android 9+ (API 28+), `arm64-v8a`, `armeabi-v7a`, `x86_64`, `universal` | Isolated `com.photostudio.gallery.v9test` | Unit tests & `aapt2`/`apksigner` PASS; awaiting physical device test |

- **Minimum Hardware:** 64-bit x86_64 CPU (no GPU required), 8 GB RAM (tested target: Intel Core i3 10th Gen, 8 GB RAM), 2 GB free disk space + media storage.

## Installation (No Programming Required)
Download the individual installer for your device from the **GitHub Releases** page (`https://github.com/AkhileshPrakash/PhotoStudio-V9-Final/releases`) or open `START-HERE.html` in the release bundle:

1. **Ubuntu Controller PC:** Open the folder matching your exact Ubuntu version (`Ubuntu-26.04-x64`, `Ubuntu-24.04-x64`, or `Ubuntu-22.04-x64`) and run `./install-controller-online.sh` (or `controller-offline/install-offline.sh`). Launch **PhotoStudio V9 RC3 (Acceptance Preview)** from your application menu.
2. **Ubuntu Worker PC:** Run `./install-worker-online.sh` (or `worker-offline/install-offline.sh`) and launch **PhotoStudio Worker V9 RC3**.
3. **Windows Worker Laptop:** Run `PhotoStudioWorkerSetup.exe` (or extract the portable ZIP) and follow the setup wizard.
4. **Android Phone:** Install `PhotoStudio-v0.2.0-rc3-acceptance-preview-arm64-v8a.apk` (recommended for modern 64-bit phones) or the `universal` APK.

## First-Launch Setup, Storage & Device Pairing
1. Launch **PhotoStudio V9 RC3** on the controller PC and select your photo/data storage folder.
2. Open **Devices** to view the controller address and pairing code / QR code.
3. On your Worker or Android app, use automatic LAN discovery (or enter the controller `IP:Port` manually) and confirm pairing.

## Privacy, Security & Offline Operation
- All photo indexing, thumbnails, and AI embeddings stay on your own devices.
- Workers and Android clients verify pinned controller TLS certificates and reject unexpected HTTPS-to-HTTP or cross-origin redirects.
- **AutoPilot is disabled** in this release.

## Backup, Upgrade, Uninstall & Troubleshooting
- **Backups:** Always back up your SQLite database (`database/photostudio.db`) and `config/` before upgrading.
- **Uninstall:** Removing the `.deb` or Windows app preserves your original photos and user media.
- **Troubleshooting:** If automatic LAN discovery is blocked by a firewall, verify port `8767` (or configured controller port) is reachable on the same subnet and enter the controller `IP:Port` manually.

## Known Limitations
- Clean-device physical tests across Ubuntu 22.04/24.04, Windows 10/11, and physical Android hardware (19-checkpoint checklist) are still pending.
- Android APKs are currently debug-signed for isolated acceptance preview (`com.photostudio.gallery.v9test`).

## Third-Party Licenses
See `THIRD_PARTY_LICENSES.md` and `PACKAGED_DEPENDENCY_SBOM.json` for included open-source libraries and OpenCV Zoo YuNet (MIT) / SFace (Apache-2.0) models.
