# PhotoStudio V9 — Video to Picture Optimization Report

## Root Causes Found
1. `VideoToPictureView.tsx` auto-called `handleRunExtraction()` inside an initial `useEffect` whenever the view mounted, immediately launching a full multi-second extraction unprompted.
2. `VideoToPictureView.tsx` rendered all `2,334` library videos inside the queue DOM and never invoked `/api/desktop/v1/v2p/inspect` or debounced scrub previews while dragging the timeline.
3. `VideoToPictureService.inspect_video()` computed full-file SHA-256 on every call, reading all `105.7 MiB` from USB FAT32 on inspect, every scrub preview, and twice per extraction.
4. `run_extraction_job()` spawned up to `120` sequential `ffmpeg` subprocesses (`33.96 s`) and used a pure-Python `62x62` Laplacian loop.

## Changes Implemented & Measured Impact
- **FFprobe & Stat-Keyed Cache**: Cached `VideoMetadata` by `(path, mtime_ns, size)` with `compute_hash=False` on inspect/preview (`770.7 ms -> 46.9 ms` cold, `2.6 ms` cached).
- **Single-Handle Batch OpenCV Seek + Vectorized NumPy Quality Metrics**: Replaced per-timestamp `ffmpeg` analysis with single-handle `cv2.VideoCapture` + vectorized `np.abs(...)` Laplacian scoring (automatic FFmpeg fallback preserved). `best_picture` over `120` candidates dropped from **`33,960.3 ms` to `3,028.6 ms` (`11.2x` speedup)**.
- **Zero-Temp-File Preview Scrub Cache + Reaper**: Added `extract_preview_bytes()` with 50 ms quantized LRU (`<= 32` frames / `<= 8 MiB`) giving `50.7 ms` cold / `2.7 ms` cached scrub frames, plus a 2.5s idle `VideoCapture` reaper (`malloc_trim(0)`) freeing ~62 MiB codec buffers right after scrubbing stops.
- **UI Studio Refinements**: Removed unprompted extraction on mount, added search + `48`-item windowed video list, automatic FFprobe inspection, debounced `95 ms` `AbortController` scrub previews, and real request abortion on Cancel.
