# PhotoStudio V9 — Final Performance Report

## Measured Hardware Targets
- **Ubuntu Primary Controller:** Intel Core i3-10100, 6.8 GiB RAM
- **Windows Distributed Worker:** Intel Core i3-1115G4 (`avx2`), 16 GiB RAM
- **Samsung Galaxy M51:** `SM-M515F` (Android 12, API 31, arm64)

## Measured Metrics
- **Ubuntu Desktop (`test_v5_4_complete.py`):**
  - `mainwindow_init_ms`: `61.5 ms`
  - `show_ms`: `32.6 ms`
  - `post_ai_rss_mb`: `555.8 MB`
  - `cached_avg_ms`: `396.5 ms`
- **Ubuntu Isolated 30.5-Min Soak (Historical Baseline `v9.0.0-desktop-accepted`):** `976` requests, `0` errors, RSS `715.23 -> 450.87 MiB`, PSS `463.77 -> 314.03 MiB`.
- **Android M51 (`RZ8NB1A1FHE`):**
  - `com.photostudio.gallery` (`0.2.0-rc2`): `TOTAL PSS 168,515 KB` (~164.6 MiB)
  - `com.photostudio.gallery.v9test` (`0.2.0-rc3`): `TOTAL PSS 188,959 KB` (~184.5 MiB)
- **Ubuntu vs Windows YuNet `640x480` Comparison (Isolated Model Benchmark):**
  - Ubuntu (`i3-10100`): `19.37 ms` avg latency (`51.6 img/s`)
  - Windows (`i3-1115G4`, `avx2`): `12.13 ms` avg latency (`82.4 img/s`) — `1.60x` faster per frame
- **3-Way Identical 10-Image Synthetic Workload (`640x480`, YuNet):**
  - **Ubuntu only (`i3-10100`):** `10` images in `0.189s` (`52.97 img/s`, RSS `230.2 MB`)
  - **Windows only (`i3-1115G4`):** `10` images in `0.208s` (`48.06 img/s`, RSS `73.2 MB`)
  - **Ubuntu + Windows parallel (`5 + 5` images):** `ubu_5=0.091s` (`54.95 img/s`) + `win_5=0.118s` (`42.30 img/s`, RSS `69.8 MB`); combined compute wall `0.118s` (`84.75 img/s` excluding SSH startup)
- **Large-Scale E2E Pipeline Benchmarks (Inference + DB Commit):**
  - **Ubuntu `100` files:** `2.715s` (`36.8 img/s`, RSS `189.2 MB`, FDs `8`)
  - **Ubuntu `500` files:** `15.608s` (`32.0 img/s`, RSS `189.2 MB`, FDs `8`)
  - **Ubuntu `1,000` files:** `23.604s` (`42.4 img/s`, RSS `169.6 MB`, FDs `8`)
  - **Windows `100` files (`i3-1115G4`):** `1.162s` (`86.02 img/s`, RSS `153.8 MB`)
  - **Windows `500` files (`i3-1115G4`):** `6.468s` (`77.30 img/s`, RSS `505.2 MB`)
  - **Windows `1,000` files (`i3-1115G4`):** `13.623s` (`73.41 img/s`, RSS `62.0 MB`)
  - **Combined `1,000` files (`500` Ubuntu + `500` Windows parallel):** `total_wall=9.623s` (`103.9 img/s` combined, `2.45x` faster than Ubuntu alone)
- **Windows Worker End-to-End Distributed Job (`i3-1115G4`):**
  - Lease + process + submit (`job_dist_6ce7590c`): `575.1 ms`
