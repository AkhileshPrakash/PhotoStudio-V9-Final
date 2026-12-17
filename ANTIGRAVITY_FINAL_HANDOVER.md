# PhotoStudio V9 — Antigravity Final Freeze & Native Testing Handover

## 1. Handover Summary & Source Export Procedure

- **Target GitHub Repository**: `https://github.com/AkhileshPrakash/PhotoStudio-V9-Integrated` (Private)
- **Target Development Branch**: `v9/optimized-native-handover` (protected `main` branch MUST NOT be overwritten)
- **Export Mechanism Note**: This AI Studio container does not contain `.git` history, a GitHub CLI (`gh`), or GitHub push credentials. Export this frozen workspace directly using the **AI Studio "Export to GitHub"** button (selecting repository `AkhileshPrakash/PhotoStudio-V9-Integrated` and branch `v9/optimized-native-handover`), or download the workspace archive and overlay it onto a fresh `git checkout -b v9/optimized-native-handover` branch locally without deleting existing backend/PySide6/worker/Android directories listed in `FINAL_SOURCE_INVENTORY.md`.
- **`.gitignore` Verified**: Explicitly excludes `node_modules/`, `dist/`, `desktop-shell/src-tauri/target/`, `.venv/`, `__pycache__/`, `*.db`, `*.db-wal`, `*.db-shm`, `*.key`, `*.pem`, `*.apk`, `*.exe`, `*.onnx`, `.env`, `.aistudio/`, and personal media directories.

---

## 2. Exact Source Locations Delivered in This Workspace

- **React + TypeScript Frontend (`24` files)**: `src/` (including `src/components/VideoToPictureView.tsx`, `src/components/GalleryGrid.tsx`, `src/components/SettingsWorkspace.tsx`, `src/api/photostudioClient.ts`, `src/store/usePhotoStudioStore.ts`, `src/design/tokens.ts`, `src/utils/vaultCrypto.ts`, `src/tests/parity.test.ts`).
- **Native Python Video-to-Picture Backend & HTTP Bridge (`6` files)**:
  - `photostudio/services/video_to_picture_service.py`
  - `photostudio/services/v2p_http_server.py` (loopback-only `127.0.0.1:8769` HTTP bridge)
  - `photostudio/tests/test_video_to_picture.py` (`8/8` passing real FFmpeg/FFprobe + HTTP tests)
- **Native Desktop Shell & Installers (`17` files)**:
  - `desktop-shell/src-tauri/` (Tauri v2 Rust/WebKitGTK shell config)
  - `desktop-shell/ubuntu/` (`install-ubuntu.sh --isolated`, `launch-ubuntu.sh`, `uninstall-ubuntu.sh`, `verify-ubuntu-stack.sh`, `photostudio-controller.service`, `.desktop`, `.svg`)
  - `desktop-shell/windows/` (`install-windows.ps1`, `launch-windows-worker.ps1`, `uninstall-windows.ps1`)
- **Frozen Mobile API Contracts (`14` files)**: `PhotoStudio-Contracts/` (`openapi.yaml` `1.1.1-ps7.0.0`, 56 paths / 62 operations untouched) and `PhotoStudio_Mobile_API/`.
- **Verification & Benchmark Suite (`6` files)**: `scripts/antigravity-native-verify.sh`, `scripts/benchmark-native-hardware.py`, `scripts/benchmark-video-to-picture.py`, `scripts/benchmark-frontend.mjs`, `benchmark-v2p-results.json`, `native-hardware-benchmark-results.json`.

---

## 3. Exact Antigravity Verification & Merge Commands

```bash
# 1. On Ubuntu primary machine inside /mnt/data/Projects/PhotoStudio-V9/ on branch v9/optimized-native-handover:
./scripts/antigravity-native-verify.sh

# 2. Install isolated V9 test instance (ports 8767/8772, separate DB, never touches V7):
./desktop-shell/ubuntu/install-ubuntu.sh --isolated

# 3. Start standalone V2P HTTP bridge (or mount routes into photostudio/services/mobile_controller.py):
python3 -m photostudio.services.v2p_http_server --host 127.0.0.1 --port 8769

# 4. Run original V7/V9 backend regression tests in the full repo using PHOTOSTUDIO_TEST_DB:
PHOTOSTUDIO_TEST_DB="${HOME}/.local/share/photostudio-v9-isolated/test.db" pytest photostudio/tests/

# 5. Compile native Ubuntu Tauri v2 .deb bundle:
cd desktop-shell/src-tauri && cargo tauri build --bundles deb
```

---

## 4. Known Limitations, Remaining Defects & Unfinished Physical Tests

1. **Full Python Backend & Android Reference Live Outside This Sandbox**: `photostudio/core/`, `photostudio/ai/`, `photostudio/ui/` (PySide6 fallback), `photostudio_worker/`, and `android-reference/` were not imported into this AI Studio container and must remain preserved on branch `v9/optimized-native-handover` during merge.
2. **Tauri Rust Compilation Pending Physical Ubuntu/Windows Machine**: `cargo`/`rustc` are absent from the AI Studio container; `cargo tauri build --bundles deb` has not yet been compiled to a native binary.
3. **Physical Hardware Benchmarks Pending**: Real WebKitGTK cold/warm startup, 60 FPS GPU scrolling, VA-API/QSV hardware decode on Intel UHD 630, YuNet+SFace ONNX inference, physical Galaxy M51/S23 FE RC2 pairing, Windows laptop worker failover, and 2-hour memory soak tests remain unfinished until executed by Antigravity (`PHYSICAL_INTEGRATION_TEST_PLAN.md`).
4. **Bundle Chunk Size Optimization Opportunity**: Vite build emits a single main JS chunk of `948.01 kB` (`220.30 kB` gzip). Route-level `React.lazy()` code splitting can optionally be applied in a follow-up optimization pass without changing features.
5. **Headless Browser Screenshots**: Playwright/Chromium is unavailable in this container; visual screenshots across `1366×768`, `1920×1080`, and `2560×1440` must be captured during Antigravity native WebKitGTK verification.
