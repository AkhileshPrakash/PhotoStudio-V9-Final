# 15 — Build Instructions

## 1. Frontend & Ubuntu Desktop Bundle
- **Dependencies:** Node.js + npm (`package.json`, `package-lock.json`).
- **Build:**
  ```bash
  npm ci
  npm run lint
  npm test
  npm run build:ubuntu   # outputs dist/ with VITE_RUNTIME_MODE=native
  ```
- **System Dependencies (Ubuntu 22.04/24.04):** Python 3.12+/3.14, PyGObject / WebKitGTK 4.1 (`gir1.2-webkit2-4.1`), GStreamer, FFmpeg, `onnxruntime`, `opencv-python`, `pillow`, `cryptography`, `pytest` (see `desktop-shell/ubuntu/install-ubuntu.sh`).
  - *Note:* Python dependencies are currently installed via system/installer scripts rather than a root `requirements.txt` or `pyproject.toml`.

## 2. Isolated Ubuntu Installation (Side-by-Side Safe)
```bash
bash desktop-shell/ubuntu/install-ubuntu.sh --isolated --skip-tauri
```
Installs isolated controller on HTTPS `8767` and OTM on `127.0.0.1:8772` without touching V7.

## 3. Android RC3 APK (`android-reference/`)
- **Toolchain:** AGP `9.1.1`, Kotlin `2.4.21`, Java 17+, Android SDK (`libs.versions.toml`).
- **Side-by-side Test APK:**
  ```bash
  cd android-reference
  ./gradlew :app:assembleDebug -Pphotostudio.appIdSuffix=.v9test
  ```
- **Release APK:** Requires owner-controlled release keystore (not exported).

## 4. Windows Worker (`photostudio_worker/`)
- Run `desktop-shell/windows/install-windows.ps1` or build NSIS installer with `worker_packages/PhotoStudioWorkerSetup.nsi`.
