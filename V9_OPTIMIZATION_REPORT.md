# PhotoStudio V9 — Executive Optimization Report

Date: 2026-12-08  
Branch: `v9/optimized-native-handover`  
Target Hardware: Intel Core i3-10100 (4C/8T), Intel UHD 630 GPU, 6.83 GiB usable RAM, Ubuntu Linux, external FAT32 drive mounted strictly `ro`.

## Resolved Bottlenecks
1. **People Profiles**: Replaced full-library client joins and full-frame media covers with `/api/desktop/v1/people/summary` (`7.3 ms`), `/api/desktop/v1/people/detail` (`3.6–5.7 ms`), and cached square face-crop covers (`/api/desktop/v1/faces/crop`) strictly written under isolated `THUMB_DIR/face_crops`. Added People search, sort, Photo/Video counts, Face References tab, Pending Reviews tab, and paginated loading (`80` items/page).
2. **AI Face & Pending Reviews**: Eliminated the 1,000-row truncation cap by adding `/api/desktop/v1/reviews/pending` backed by `idx_psr_status_conf` and `idx_psr_person_status_conf` (`5.2 ms` across all `10,645` database pending reviews), plus face-crop thumbnails (`cropUrl`), confidence band filters, and sort controls.
3. **Video to Picture (V2P)**: Added stat-keyed metadata/SHA-256 caching, skipped full multi-hundred-MB SHA-256 reads during interactive inspect/scrubbing, replaced per-timestamp `ffmpeg` subprocess spawning with single-handle batch `cv2.VideoCapture` seeking + numpy vectorized Laplacian scoring, eliminated unprompted auto-extraction on tab open, windowed the `2,334`-video list (`48` items + search), and wired `AbortController` debounced live scrub previews + Cancel.
4. **Theme, Glassmorphism & Memory Stability**: Unified design tokens (`--bg-selected`, `--border-strong`, `--accent-soft`, `--bg-glass` alpha) across themes and accents, removed per-card `backdrop-filter` blur overhead inside scrollable grids (`.ps-card` / `.ps-tile`) while retaining `.ps-glass` for shell chrome, bounded SQLite RO connections to a 4-slot pool, bounded HTTPS worker threads to `12`, and added a 2.5s idle `VideoCapture` reaper (`malloc_trim(0)`).
