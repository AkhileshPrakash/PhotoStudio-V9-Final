# PhotoStudio V9 — People Workspace Optimization Report

## Root Causes Identified
- All `58` rows in `people.cover_path` were NULL, causing `PeopleView` to render full-frame gallery thumbnails (`mediaPaths[0]`).
- `PeopleView` lacked server-side summary/detail endpoints, People search/sort, photo/video splits, face reference browsing, and per-person pending review filtering.
- `PeopleView` applied `backdrop-filter: blur(...)` (`ps-card`) to all 58 grid cards inside a scrolling container.

## Optimizations Implemented
- `photostudio/services/desktop_bridge.py`: Added `get_people_summary()` (`7.3 ms`), `get_person_detail_page()` (`5.7 ms` media / `3.6 ms` refs), and `get_face_crop_cached_or_generate()` prioritizing `people.cover_path`, verified `person_face_refs` bounding boxes (`1,781` rows), `person_scan_results` crops, and fallback `person_media` thumbnails.
- `src/components/LibraryViews.tsx`: Refactored `PeopleView` to use lightweight `.ps-tile` cards (zero per-card blur), square centered portrait face crops, live search & sort (`Most Media`, `Pending Reviews`, `Verified Refs`, `Name A–Z`), and a 5-tab detail workspace (`All Media`, `Photos`, `Videos`, `Face References`, `Pending Reviews`) with `80`-item pagination.
- Manual-only profile invariant preserved strictly: no profile auto-merge logic exists, and duplicate-name renames remain blocked.
