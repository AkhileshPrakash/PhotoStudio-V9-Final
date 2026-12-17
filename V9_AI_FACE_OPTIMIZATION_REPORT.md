# PhotoStudio V9 — AI Face & Pending Review Optimization Report

## Findings on Real Library (`10,645` Pending Reviews)
- All `10,645` `person_scan_results` (`match_status='pending_review'`) rows already had generated review crops and face bounding boxes (`x, y, w, h`), yet the UI ignored them and fetched full-frame `320px` media thumbnails while capping snapshot reviews at `1,000` (`9,645` inaccessible).
- `mobile_extended_service.check_mobile_rate_limit()` throttled `desktop_local_ui` at `120 requests / 5s`, risking HTTP `429` failures during fast People / Pending Review image bursts.
- `FaceEngine.detect_and_embed()` in `photostudio/ai/face_engine.py` decoded and scanned images twice (`1400px` then `3200px`) even when `inv_scale <= 1.08`.

## Optimizations Implemented
- `photostudio/core/database.py`: Added `idx_psr_status_conf` and `idx_psr_person_status_conf` covering `(match_status, confidence DESC, updated_at DESC)` and `(person_name, match_status, confidence DESC)`.
- `photostudio/services/desktop_bridge.py`: Added `get_pending_reviews_page()` (`5.2 ms` across all `10,645` rows) + cached `/api/desktop/v1/faces/crop?type=review&id=...` serving crisp face crops directly with `Cache-Control: private, max-age=3600` and negative-miss caching.
- `photostudio/services/mobile_extended_service.py`: Raised local desktop loopback limit cleanly (`2,400 / 5s`) while maintaining `120 / 5s` for external devices.
- `photostudio/ai/face_engine.py`: Added `batch_score_face_against_library()` (O(1) competing comparison per person), avoided redundant `3200px` fallback reads on small images, and wired `apply_cv_thread_budget()` to adaptive performance profiles.
- Existing `15,232` face embeddings and `5,495` face regions were preserved untouched (zero unnecessary library rescan).
