# PhotoStudio V9 — Tauri vs PySide6 Native Desktop Shell Evaluation Plan

**Decision Gate**: `PENDING_LOCAL_BENCHMARK` (Do NOT finalize Tauri until verified on Intel Core i3-10100 / 8 GB RAM Ubuntu + Windows laptop.)

## Proposed Hybrid Runtime Topology

```text
[ Tauri Shell (WebKitGTK on Ubuntu / WebView2 on Windows) ]
        │  Serves bundled static frontend/dist (VITE_RUNTIME_MODE=native)
        │  HTTPS + Local Session Token (127.0.0.1:8765)
        ▼
[ Existing Python 3.14 Backend Daemon (photostudio/services/controller_server.py) ]
        ├── SQLite WAL (single-writer authority on Ubuntu)
        ├── OpenCV + YuNet + SFace ONNX (local CPU/worker inference)
        ├── FFmpeg subprocess (trim, remux, media health recovery)
        ├── Private Vault (cryptography AES-GCM)
        └── /api/mobile/v1/ (Android RC2 TLS pinned) + Distributed Windows Workers
```

## Mandatory Local Evaluation Criteria (Antigravity)
1. **Memory & Startup on Intel i3-10100 (8 GB RAM)**: Measure WebKitGTK + Python daemon idle RAM vs PySide6 (`< 300 MB` target) and cold start (`< 2s` target).
2. **4K HTTP `Range` (`206`) Video Playback**: Verify smooth scrubbing of local 4K H.264/HEVC clips in WebKitGTK (Ubuntu GStreamer plugins) and WebView2 (Windows).
3. **100,000+ Item Gallery Scrolling**: Benchmark virtualized thumbnail grid scrolling FPS and thumbnail cache eviction.
4. **Sidecar Lifecycle**: Guarantee clean termination of the Python controller subprocess on window close/crash with zero orphan processes holding SQLite WAL locks.
5. **External Drive Disconnection**: Verify safe offline state when USB/external drive UUID disappears mid-session.
6. **Windows Packaging**: Preserve existing `worker_packages/PhotoStudioWorkerSetup.nsi` Ed25519-signed worker installer alongside optional Windows Tauri client `.msi`/`.exe`.
