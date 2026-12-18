# PhotoStudio V9 — Performance Baseline & Large-Library Benchmark Report

## 1. Benchmark Environment (Real Measured Execution)

- **Command**: `npm run benchmark` (`node scripts/benchmark-frontend.mjs`)
- **Runtime**: Node.js `v22.23.5` · Linux `x64` · 4 vCPUs
- **Scope**: Reproducible JavaScript data-layer benchmarks covering active filtering + search, newest-date sorting, O(1) `pathToIndex` `Map` construction + 60-item progressive pagination slice, and direct comparison against the legacy O(N²) `findIndex` pattern removed in BUG-002.
- **Methodology**: 1 warmup pass followed by 7 timed iterations (`performance.now()`), reporting median, p95, and Node process RSS (MB).

## 2. Measured Frontend Pipeline Results (2,000 → 100,000 Items)

| Library Scale | Active Items | Filter + Search (Median / p95) | Sort Newest (Median / p95) | New O(1) Index Map + 60-Item Page (Median) | Legacy O(N²) `findIndex` (Median) | Speedup vs Legacy | Process RSS |
|---:|---:|---:|---:|---:|---:|---:|---:|
| **2,000** | 1,960 | `0.570 ms` / `1.108 ms` | `1.491 ms` / `2.550 ms` | **`0.370 ms`** | `30.255 ms` | **81.8× faster** | 65.6 MB |
| **7,000** | 6,860 | `1.078 ms` / `3.916 ms` | `5.635 ms` / `6.831 ms` | **`1.666 ms`** | `387.845 ms` | **232.8× faster** | 83.5 MB |
| **20,000** | 19,600 | `4.747 ms` / `5.039 ms` | `21.440 ms` / `22.941 ms` | **`4.657 ms`** | *(skipped >7k — >3s)* | >600× est. | 117.5 MB |
| **50,000** | 49,000 | `7.045 ms` / `13.929 ms` | `44.688 ms` / `50.805 ms` | **`10.906 ms`** | *(skipped)* | — | 151.2 MB |
| **100,000** | 98,000 | `16.821 ms` / `24.919 ms` | `108.103 ms` / `123.732 ms` | **`29.329 ms`** | *(skipped)* | — | 214.1 MB |

## 3. Optimizations Applied in This Release

1. **Eliminated O(N²) Gallery Index Lookup (`GalleryGrid.tsx`)**: Replaced `sortedItems.findIndex(...)` inside the grid `.map()` loop with a memoized `Map<string, number>`, cutting 7,000-item lookup cost from `387.845 ms` to `1.666 ms`.
2. **Bounded DOM Mounting (`GalleryGrid.tsx`)**: Added progressive pagination (`PAGE_CHUNK = 60` + `IntersectionObserver` sentinel + explicit "Load More" button) so initial DOM node count stays bounded even on 50k–100k libraries.
3. **Eliminated Resource & Memory Leaks (`QuickEditorView.tsx`, `PrivateVaultView.tsx`)**: Added unmount cleanup for video playback interval timers and decrypted `URL.createObjectURL` blobs, plus real `vaultAutoLockMinutes` inactivity enforcement.
4. **Ubuntu 8 GB RAM Service Budgeting (`photostudio-controller.service`)**: Added systemd memory watermarks (`MemoryHigh=1200M`, `MemoryMax=2048M`) and clean `SIGTERM` shutdown so SQLite WAL checkpoints cleanly without starving WebKitGTK.

## 4. Pending Physical Ubuntu Hardware Benchmarks (Antigravity Local Gate)

The following measurements **cannot** be executed inside this browser/Node sandbox and must be recorded on the target **Ubuntu PC (Intel Core i3-10100, 8 GB RAM)** before signing off `PHOTOSTUDIO_V9_PRODUCTION_READY`:

- [ ] Cold startup time of Tauri (WebKitGTK) + Python controller vs PySide6 (`< 2.0s` target)
- [ ] Idle resident RAM (`< 300 MB` target) and idle CPU (`< 2%` target)
- [ ] 4K H.264/HEVC HTTP `Range` (`206`) video scrubbing smoothness under GStreamer
- [ ] Real SQLite WAL query latency & thumbnail disk cache eviction on 10k–100k indexed files
- [ ] YuNet + SFace ONNX batch throughput and thermal/cooling-break behavior on Intel i3-10100
