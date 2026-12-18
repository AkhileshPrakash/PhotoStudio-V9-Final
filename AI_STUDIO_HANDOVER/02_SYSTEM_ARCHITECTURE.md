# 02 — System Architecture

## High-Level Topology
1. **Ubuntu Desktop & Controller (`photostudio/` + `src/` + `desktop-shell/`)**
   - **Frontend (`src/`):** React 19 + TypeScript + Vite 6 + Tailwind CSS v4. Built with `VITE_RUNTIME_MODE=native` (`npm run build:ubuntu`) and hosted inside a lightweight GTK/WebKitGTK 4.1 shell (`desktop-shell/ubuntu/photostudio_webkit_shell.py`), with an optional Tauri evaluation shell (`desktop-shell/src-tauri/`).
   - **Python Controller (`photostudio/services/controller_server.py`):** Authenticated HTTPS server (`0.0.0.0:8765` production / `0.0.0.0:8767` isolated V9) with self-signed TLS + SHA-256 certificate pinning, device pairing tokens, and UDP discovery (`8766`).
   - **Desktop Bridge (`photostudio/services/desktop_bridge.py`):** Local HTTP/JSON bridge used by the WebKitGTK shell to interact with SQLite WAL (`photostudio/core/database.py`), thumbnails, media health, People/AI, vault, and task scheduler.
   - **Online Task Manager (`photostudio/services/online_task_server.py`):** Loopback HTTP UI/API (`127.0.0.1:8770` / `8772`) with session auth, CSRF protection, `X-Frame-Options: DENY`, and SSE task updates.
   - **AI Engine (`photostudio/ai/face_engine.py`, `photostudio/services/person_ai_service.py`):** Local ONNX Runtime CPU inference using YuNet face detection and SFace 128-D embeddings.

2. **Android Client (`android-reference/`)**
   - Native Kotlin + Jetpack Compose + Material 3 + Hilt + Room + Paging 3 + WorkManager + Media3 ExoPlayer + Coil 3 + OkHttp 5.
   - Connects over LAN or private Tailscale HTTPS with TLS certificate pinning (`core/network`, `core/security`).
   - Supports local & remote PC gallery, albums, People/AI review, Video-to-Picture, Photo Editor, Private Vault (Biometric + encrypted storage), and SyncEngine (`SyncEngine.kt`).

3. **Windows AI Worker (`photostudio_worker/worker.py`)**
   - Python headless worker + native desktop status/settings GUI (`PhotoStudioV9Worker` scheduled task on Windows).
   - Polls/leases face-recognition tasks from the Ubuntu controller over TLS-pinned HTTPS, executes local CPU inference within configured CPU/RAM/thread limits (`eco`, `balanced`, `performance`, `custom`), respects thermal/cooling pauses while maintaining heartbeats, and submits validated results idempotently.
