# PhotoStudio V9 — Final Automated Test Report

## 1. Test Execution Summary (All Supported Tests Executed Against Frozen Source)

| Suite | Exact Command | Result | Duration | Notes / Limitations |
| :--- | :--- | :---: | :---: | :--- |
| **TypeScript Static Validation** | `npm run lint` (`tsc --noEmit`) | **PASS (0 errors)** | `< 3s` | Strict type-checking across all 24 `src/` files |
| **Frontend Production Build (Web)** | `npm run build` | **PASS** | `~6.8s` | Verified cleanly by `compile_applet` |
| **Frontend Production Build (Ubuntu Native)** | `npm run build:ubuntu` (`VITE_RUNTIME_MODE=native vite build`) | **PASS** | `6.79s` | `dist/index.html` `1.29 kB`, CSS `34.69 kB`, JS `948.01 kB` (`220.30 kB` gzip) |
| **Frontend Automated Tests (Parity, Contract, Virtualization, Crypto, Security)** | `npm run test` (`vitest run`) | **20 / 20 PASS** | `876ms` (`215ms` tests) | Covers 12 themes, 7 accents, 4 visual modes, 24 modules, 17 settings categories, 6 performance profiles, 56 frozen OpenAPI paths, 100k DOM cap (`<= 72`), AES-256-GCM vault crypto, zero `.env.example` secrets, Ubuntu Tauri/systemd checks |
| **Python Bytecode Compilation** | `python3 -m py_compile photostudio/services/video_to_picture_service.py photostudio/services/v2p_http_server.py photostudio/tests/test_video_to_picture.py` | **PASS (0 errors)** | `< 0.2s` | Python `3.11.2` |
| **Video to Picture Native FFmpeg/FFprobe + Local HTTP Bridge Suite** | `python3 -m unittest -v photostudio/tests/test_video_to_picture.py` | **8 / 8 PASS (`OK`)** | `14.301s` | Real `/usr/bin/ffmpeg` & `/usr/bin/ffprobe` decoding, 5 formats (`JPG`, `PNG`, `WebP`, `TIFF`, `BMP`), portrait aspect ratio, non-colliding filenames, corrupt/traversal rejection, cancellation, and live HTTP round-trip (`test_08_local_http_bridge_end_to_end`) |
| **Frontend Virtualization & 500-Cycle Stability Benchmark** | `npm run benchmark` (`node scripts/benchmark-frontend.mjs`) | **PASS** | `~2.1s` | `2k -> 100k` synthetic library scale + 500-cycle heap stability |
| **Real FFmpeg Multi-Resolution V2P Benchmark** | `python3 scripts/benchmark-video-to-picture.py` | **PASS** | `~28s` | `720p`, `1080p 30fps`, `1080p 60fps`, `4K UHD`, `720p VFR`, 5-video batch (`benchmark-v2p-results.json`) |
| **SQLite WAL + V2P HTTP Bridge Benchmark** | `python3 scripts/benchmark-native-hardware.py` | **PASS** | `~10s` | `10k / 50k / 100k` SQLite WAL + live HTTP inspect/preview + 10-cycle RSS delta (`native-hardware-benchmark-results.json`) |

---

## 2. Skipped / Unavailable Tests in AI Studio Container (Assigned to Antigravity)

The following tests could **not** run inside the AI Studio Linux gVisor container and are explicitly handed over to Antigravity in `PHYSICAL_INTEGRATION_TEST_PLAN.md`:
1. **Original V7/V9 Python Backend Regression Tests** (`photostudio/tests/test_*.py` outside `test_video_to_picture.py`) — those files reside in the full private checkout (`PhotoStudio-V9-Integrated`), not imported into this container.
2. **Rust / Tauri v2 Native Compilation (`cargo build --release` / `cargo tauri build --bundles deb`)** — `cargo` and `rustc` are not installed in the AI Studio sandbox. Packaging configs (`Cargo.toml`, `tauri.conf.json`, `install-ubuntu.sh`) are validated as configuration artifacts only, NOT counted as compiled native binaries.
3. **Intel UHD 630 VA-API / QSV Hardware Decode & Real 60 FPS WebKitGTK Rendering** — no physical GPU `/dev/dri/renderD128` in sandbox.
4. **Physical Samsung Galaxy M51 / S23 FE Android RC2 Pairing & Windows Laptop Worker Tests** — requires physical LAN / Tailscale hardware.
