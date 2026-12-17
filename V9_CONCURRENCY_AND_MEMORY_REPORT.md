# PhotoStudio V9 — Concurrency, Adaptive Profiles & Memory Report

## Memory Bloat Root Cause & Fix
During initial Phase G testing, launching V2P decoding followed by 100 concurrent multi-threaded HTTP requests caused Python controller RSS to grow from `342.38 MiB` to `618.32 MiB`:
1. Unbounded `ThreadingHTTPServer` thread creation allocated per-thread glibc heaps and held per-thread SQLite read-only connections (`_RO_TLS.conn`) with `8 MB` page caches each.
2. Keeping up to 3 `cv2.VideoCapture` FFmpeg H.264 decoders open held `~62 MiB`+ of native decoder buffers per handle.

## Architectural Fixes Verified
- `photostudio/core/database.py`: Replaced unbounded `_RO_TLS` with a bounded **4-connection LIFO `_RO_POOL`** (`PRAGMA cache_size=-2000`, `<= 8 MiB` combined ceiling).
- `photostudio/services/controller_server.py`: Bounded `_NonBlockingTLSServer` to a `12`-worker `ThreadPoolExecutor` (`server_close` clean shutdown).
- `photostudio/services/video_to_picture_service.py`: Capped `_cap_lru` to **1 active video** with a `2.5s` idle reaper calling `cap.release()` + Linux `malloc_trim(0)`; capped `_preview_cache` at `32` entries / `<= 8 MiB`.
- `photostudio/services/desktop_bridge.py`: Capped `_FACE_MEM_CACHE` at `4 MiB`, added single-flight deduplication (`_THUMB_INFLIGHT`) and negative-miss caching (`_FACE_MISS_CACHE`).

## Measured Concurrency & Stability Result
- `100`-cycle mixed concurrent burst (`/people/summary`, `/reviews/pending`, `/library/page`, face crops): `100%` HTTP `200`, RSS moved only `+4.83 MiB` (`272.53 MiB -> 277.36 MiB`).
- Adaptive profiles (`Automatic`, `Battery Saver`, `Smooth UI`, `Balanced`, `Maximum Processing`, `Custom`) wired via `/api/desktop/v1/perf/profile` + `psutil` CPU/RAM telemetry.
- Note: A full 30-minute idle wall-clock soak was not executed in automated CLI tests; burst concurrency (`40` + `100` parallel/sequential requests) and `25` unit/integration tests verified stability cleanly.
