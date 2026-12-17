# PhotoStudio V9 — Final Performance & Benchmark Report

> **Strict Metric Separation Policy:** Algorithm microbenchmarks, Python service benchmarks, and unavailable physical desktop/hardware benchmarks are strictly separated below. The `0.001 ms` virtual window calculation is **algorithmic layout math only** (not end-to-end gallery render latency), and the `26.54 MB`–`86.04 MB` Python process RSS is **extraction/SQLite worker memory only** (not total WebKitGTK + Python + ONNX desktop memory).

---

## 1. Category A — Algorithm Microbenchmarks (Node.js v22.23.5, `npm run benchmark`)

Measured in `scripts/benchmark-frontend.mjs` across synthetic libraries from `2,000` to `100,000` records:

| Library Scale | Active Items | Filter/Search Median (ms) | Filter/Search P95 (ms) | Sort Median (ms) | Virtual Window Math Median (ms) | Virtual Window Math Max (ms) | Max Rendered DOM Cards Cap | Node Bench Process RSS (MB) |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `2,000` | `1,960` | `0.419` | `0.861` | `1.369` | `0.006` | `0.030` | `<= 72` | `125.4` |
| `7,000` | `6,860` | `1.972` | `4.895` | `5.207` | `0.001` | `0.002` | `<= 72` | `141.7` |
| `20,000` | `19,600` | `3.820` | `9.362` | `17.558` | `0.001` | `0.002` | `<= 72` | `174.2` |
| `50,000` | `49,000` | `8.081` | `13.004` | `54.825` | `0.001` | `0.002` | `<= 72` | `212.9` |
| `100,000` | `98,000` | `16.731` | `30.736` | `122.971` | `0.001` | `0.001` | `<= 72` | `261.0` |

- **100,000-Item Virtual Scroll (101 scroll steps)**: `maxRenderedDomCards = 72` (hard cap `72`), window calc median `0.003 ms`, P99 `0.035 ms`, max `0.057 ms`.
- **Concurrent Foreground Filter Under Background Batch Simulation**: median `0.002 ms`, P95 `0.043 ms`, max `0.055 ms`.
- **500-Cycle State/Navigation/Theme Stability Check**: `19.23 ms` total, Node heap start `108.05 MB` -> end `111.31 MB` (**`+3.26 MB`** delta).

---

## 2. Category B — Real Python Service Benchmarks (Python 3.11.2 + `/usr/bin/ffmpeg` + SQLite WAL)

### 2.1 SQLite WAL Indexing & Paged Gallery Queries (`scripts/benchmark-native-hardware.py`)

| Indexed Media Rows | Bulk Insert Time (ms) | Paged 72-Item Gallery Query (ms) | Folder Count Query (ms) | `PRAGMA integrity_check` |
| :---: | :---: | :---: | :---: | :---: |
| `10,000` | `168.40` | `0.511` | `0.277` | `ok` |
| `50,000` | `759.83` | `1.445` | `4.735` | `ok` |
| `100,000` | `1179.76` | `0.569` | `7.278` | `ok` |

### 2.2 Real FFmpeg Video-to-Picture Extraction (`scripts/benchmark-video-to-picture.py`, `benchmark-v2p-results.json`)

| Workload | Resolution & FPS | Mode & Format | `ffprobe` Inspect (ms) | Time to First Frame (ms) | Total Extraction (ms) | Pics Extracted | Throughput | Python Worker RSS (MB) | Source SHA-256 Preserved |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| 720p Manual Single | `1280×720 @ 30fps` | `manual` / `JPG` | `112.12` | `410.61` | `410.62` | `1` | `2.44 /s` | `26.53` | `true` |
| 1080p Time Interval | `1920×1080 @ 30fps` | `time_interval (1s)` / `JPG` | `126.08` | `1513.93` | `2661.02` | `5` | `1.88 /s` | `26.53` | `true` |
| 1080p 60fps Frame Interval | `1920×1080 @ 60fps` | `frame_interval (15f)` / `WebP` | `117.61` | `3599.95` | `8853.66` | `12` | `1.36 /s` | `26.53` | `true` |
| 4K UHD Best Picture | `3840×2160 @ 24fps` | `best_picture` / `PNG` | `167.86` | `4828.40` | `4828.41` | `1` | `0.21 /s` | `26.54` | `true` |
| 720p VFR Scene Change | `1280×720 @ 24fps` | `scene_change` / `JPG` | `98.67` | `2808.41` | `2808.42` | `1` | `0.36 /s` | `26.54` | `true` |
| 5-Video Mixed Batch | `720p`/`1080p`/`4K` | `fixed_count (2/vid)` / `JPG` | — | — | `6291.96` | `10` | `1.59 /s` | `26.54` | `true` |

### 2.3 Local HTTP Bridge Round-Trip & 10-Cycle Extraction Stability (`native-hardware-benchmark-results.json`)
- `GET /api/mobile/v1/health`: **`112.27 ms`** (`ok: true`)
- `POST /api/desktop/v1/v2p/inspect` (`1080p`): **`175.20 ms`**
- `POST /api/desktop/v1/v2p/frame_preview` (`640×360` JPEG base64, `20,599` bytes): **`647.95 ms`**
- 10 sustained extraction cycles: `5119.61 ms`, Python RSS before `86.04 MB` -> after `86.04 MB` (**`0.00 MB` RSS growth**).

---

## 3. Category C — Native Desktop & Physical Hardware Benchmarks (Unavailable in Sandbox — Executable Scripts Provided for Antigravity)

The following metrics require physical Intel Core i3-10100 (8 GB RAM, Intel UHD 630) Ubuntu + Windows hardware and **cannot** be measured inside a headless gVisor container:
- Cold / warm native Tauri WebKitGTK window startup time & time to usable window
- Real 60 FPS GPU-composited gallery scrolling FPS & main-thread frame rendering times
- Real idle/peak system CPU & total desktop RSS (WebKitGTK + Python Controller + ONNX YuNet/SFace runtime combined)
- Hardware VA-API / QSV video playback & extraction speedup vs software decode
- Real application shutdown latency & 2-hour soak memory stability

**Executable Scripts Provided for Antigravity:**
1. `scripts/antigravity-native-verify.sh` — Full Ubuntu dependency, compilation, SQLite WAL, FFmpeg, and benchmark check.
2. `scripts/benchmark-native-hardware.py` — Repeatable native SQLite WAL + FFmpeg + HTTP bridge + RSS stability harness.
3. `scripts/benchmark-video-to-picture.py` — Multi-resolution FFmpeg extraction benchmark.
4. `scripts/benchmark-frontend.mjs` — Multi-scale gallery virtualization benchmark.
