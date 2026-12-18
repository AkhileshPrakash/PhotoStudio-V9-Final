# PhotoStudio V9 — Video to Picture Performance Report

## 1. Benchmark Methodology & Environment

- **Command Executed**:
  ```bash
  python3 scripts/benchmark-video-to-picture.py
  ```
- **Raw Output Artifact**: `/benchmark-v2p-results.json`
- **Binaries**: `/usr/bin/ffmpeg` and `/usr/bin/ffprobe`
- **Detected Hardware Accelerators**: `["vdpau", "cuda", "vaapi", "qsv", "drm", "opencl"]`
- **Memory Architecture**: Streaming single-frame decode via FFmpeg `-ss <ts> -i <video> -frames:v 1` and `64x36` luma pipe analysis (`analyze_frame_at_timestamp`). Entire video frame sequences are **never** loaded into RAM.

---

## 2. Measured Multi-Resolution & Mode Extraction Results

| Workload | Resolution & FPS | Extraction Mode | Format | `ffprobe` Inspect (ms) | Time to First Frame (ms) | Total Extraction (ms) | Pictures Extracted | Throughput (pics/sec) | Peak Process RSS (MB) | Source SHA-256 Preserved |
| :--- | :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **720p Manual Single** | `1280×720 @ 30fps` | `manual` | `JPG` | `112.12 ms` | `410.61 ms` | `410.62 ms` | `1` | `2.44 /s` | `26.53 MB` | `true` |
| **1080p Time Interval (1s)** | `1920×1080 @ 30fps` | `time_interval` | `JPG` | `126.08 ms` | `1513.93 ms` | `2661.02 ms` | `5` | `1.88 /s` | `26.53 MB` | `true` |
| **1080p 60fps Frame Interval** | `1920×1080 @ 60fps` | `frame_interval` (`15f`) | `WebP` | `117.61 ms` | `3599.95 ms` | `8853.66 ms` | `12` | `1.36 /s` | `26.53 MB` | `true` |
| **4K UHD Best Picture** | `3840×2160 @ 24fps` | `best_picture` | `PNG` | `167.86 ms` | `4828.40 ms` | `4828.41 ms` | `1` (top of candidates) | `0.21 /s` | `26.54 MB` | `true` |
| **720p VFR Scene Change** | `1280×720 @ 24fps (VFR)` | `scene_change` | `JPG` | `98.67 ms` | `2808.41 ms` | `2808.42 ms` | `1` | `0.36 /s` | `26.54 MB` | `true` |
| **5-Video Batch Extraction** | Mixed `720p` / `1080p` / `4K` | `fixed_count` (`2/video`) | `JPG` | — | — | `6291.96 ms` | `10` | `1.59 /s` | `26.54 MB` | `true` |

---

## 3. Resource & Responsiveness Analysis for Target Hardware (Intel Core i3-10100, 8 GB RAM)

1. **Flat Memory Footprint (`26.53 MB` – `26.54 MB` RSS)**:
   - Even when inspecting and extracting 4K (`3840×2160`) lossless PNG frames after 1080p 60fps WebP extraction, the Python worker process RSS remains flat at **`26.54 MB`**, well within the 8 GB RAM budget of the primary Ubuntu i3-10100 desktop and secondary Windows laptop.
2. **Virtualized Candidate Review Grid (`<= 48` DOM Cards)**:
   - In `/src/components/VideoToPictureView.tsx`, the Preview & Review Workspace paginates/virtualizes candidate frames to a maximum of **48 DOM cards per view** (`REVIEW_PAGE_SIZE = 48`), preventing DOM bloat even when reviewing 200+ candidate frames.
3. **Hardware Decode Auto-Probing (`VA-API` / `QSV`)**:
   - On the Intel Core i3-10100 (Intel UHD Graphics 630), `hwaccel_mode="auto"` automatically utilizes `vaapi` or `qsv` when `/dev/dri/renderD128` is present and falls back transparently to multi-threaded CPU decoding if unavailable.
