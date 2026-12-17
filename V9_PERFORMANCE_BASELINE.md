# PhotoStudio V9 — Phase A Real-Library Performance Baseline (Pre-Optimization)

Measured on: 2026-12-08  
Hardware: Intel Core i3-10100 (4 physical cores / 8 logical threads), Intel UHD 630 GPU, 6.83 GiB usable RAM (`3.55 GiB` available at sample time), `/dev/sdc1` external USB drive mounted strictly `ro` (FAT32).  
Library scope: `6,868` media items (`4,534` photos, `2,334` videos), `5` albums, `58` People profiles, `3,117` person-media links, `1,781` verified/provisional face refs (`1,714` with bboxes), `15,232` face embeddings (`11,211` with `crop_path`), `5,495` face regions, `10,645` `pending_review` rows (`100%` with existing `crop_path` and bbox).

## 1. Memory & Startup Baseline (GTK3 + WebKitGTK + Python Controller)

| Process / Stage | Baseline Measurement |
|---|---:|
| Controller cold start (`controller_server` ready to bootstrap) | `650.3 ms` |
| Loopback `POST /api/desktop/v1/bootstrap` | `104.8 ms` |
| Controller RSS after bootstrap | `178.75 MiB` |
| Controller RSS after snapshot generation | `220.65 MiB` |
| Controller RSS end of baseline workload | `236.89 MiB` |
| GTK3 + WebKitGTK UI process (`photostudio_webkit_shell.py`) | `181.95 MiB` |
| `WebKitWebProcess` | `205.16 MiB` |
| `WebKitNetworkProcess` | `68.07 MiB` |
| Auxiliary WebKit sandbox (`bwrap` + `glycin-svg`) | `20.55 MiB` |
| **Total Native App Process-Tree RSS (Idle Startup)** | **`661.97 MiB`** |

## 2. API Payload & Navigation Bottlenecks

| Operation / Endpoint | Baseline Result | Root Cause Identified |
|---|---:|---|
| `GET /api/desktop/v1/library/snapshot` median | `112.8 ms` (`117.8 / 112.8 / 105.2 ms`) | Serializes ALL `6,868` media rows + relations + `1,000` reviews into one monolithic `3.806 MiB` payload |
| Snapshot JSON size | `3.806 MiB` | No paginated `/people/*`, `/reviews/pending`, or `/library/page` endpoints |
| Pending reviews truncated | `1,000` returned of `10,645` DB rows | Filter-by-person in `AIFaceView` misses `9,645` reviews (`90.6%` omitted from client state) |
| Thumbnails (`24` warm photos, `size=320`) | `195.9 ms` (`3.7 ms` avg) | Fast on warm cache hits |
| People `58` covers sequential fetch | `444.5 ms` | All `58` `people.cover_path` DB rows are NULL; falls back to full-frame `mediaPaths[0]` JPEG instead of face crops |

## 3. Video to Picture (V2P) Baseline (`105.7 MiB` real MP4, `720x1280`, `573.96s`)

| V2P Stage | Baseline Result | Root Cause Identified |
|---|---:|---|
| `POST /api/desktop/v1/v2p/inspect` (cold) | `770.7 ms` | Re-runs `ffprobe` + full-file `compute_file_sha256` across `105.7 MiB` USB read |
| `POST /api/desktop/v1/v2p/inspect` (2nd call) | `266.2 ms` | No metadata cache; re-hashes entire `105.7 MiB` file again |
| `POST /api/desktop/v1/v2p/frame_preview` (scrub) | `434.6 ms` | Calls uncached `inspect_video()` (re-hashing `105.7 MiB`) + spawns `ffmpeg` process + re-reads |
| `POST /api/desktop/v1/v2p/extract` (`120` candidate best/smart scan) | `33,960.3 ms` (`33.96 s`) | Spawns up to `120` sequential `ffmpeg` subprocesses + pure-Python `64x64` Laplacian loop + hashes source file twice (`inspect` + end verify) |
| VA-API `-hwaccel vaapi` probe | `rc=251` (`45.4 ms`) | Filter graph incompatibility on `renderD128` vs CPU single-handle `cv2.VideoCapture` (`12.7 ms` open, `15.4–37.3 ms` seek) |

## 4. SQLite `EXPLAIN QUERY PLAN` Audit (Cold Read-Only)

| Query | Exec (ms) | Plan | Finding |
|---|---:|---|---|
| `gallery_default` (`LIMIT 200`) | `0.98` | `SCAN media USING INDEX idx_media_date` | Good (`idx_media_hidden_date_path` available) |
| `gallery_video_filter` | `1.48` | `SEARCH idx_media_kind` + `TEMP B-TREE` | Needs `(hidden, kind, date DESC)` when hidden filter matches `COALESCE` vs literal `0` |
| `search_path_like` | `2.88` | `SCAN media USING INDEX idx_media_date` | Works cleanly at `6.8k`; inspect scaling at `50k–100k` |
| `people_summary_join` | `0.48` | `COVERING INDEX` both tables | Very fast in SQLite; bottleneck is frontend + missing summary endpoint/face crops |
| `person_detail_media` (`1,343` rows) | `2.02` | `idx_person_media_name_path` + `TEMP B-TREE` | Fast in SQLite if paginated |
| `pending_reviews_all` (`LIMIT 100`) | `1.96` | `idx_psr_match_status` + `TEMP B-TREE` | Needs index aligned with `(match_status, confidence DESC, rowid DESC)` to eliminate temp B-tree at 100k scale |
| `pending_reviews_person` (`LIMIT 60`) | `0.15` | `idx_psr_summary_cover` | Fast with covering index |
| `person_face_refs_lookup` | `0.04` | `idx_person_face_refs_name` | Fast (`0.04 ms`) |
| `albums_with_counts` | `0.61` | `SCAN a` + `COVERING INDEX` `am` | Fast |

## 5. AI Face Detection & Recognition (`YuNet + SFace` Local ONNX CPU)

- `get_face_engine().detect_and_embed()` over `8` real photos (`7` faces detected):
  - Per-photo timings: `[720.0, 592.3, 612.0, 608.2, 186.8, 116.2, 132.4, 91.8] ms` (avg `382.5 ms/photo`).
  - Notes: Higher latencies (`592–720 ms`) occur when zero faces are found at `1400px` and `fallback_tiling=True` runs tiled re-detection passes; positive detections finish in `92–187 ms`.

## 6. UI / Theme / Rendering Audit Findings (Pre-Optimization)

- `.ps-card` and `.ps-glass` apply `backdrop-filter: blur(var(--glass-blur))` unconditionally across scrollable People, AI Face Review, Settings, and Tools cards (heavy compositing cost in WebKitGTK on Intel UHD 630).
- `applyDesignTokensToDocument()` sets `--accent` dynamically, but `--bg-selected` and `--border-strong` remain hardcoded to `#C5F568` rgba tokens in theme presets.
- `--glass-opacity` CSS variable is computed in TypeScript (`src/design/tokens.ts`) but not dynamically applied to `--bg-glass` / `--bg-sidebar` surface alpha.
