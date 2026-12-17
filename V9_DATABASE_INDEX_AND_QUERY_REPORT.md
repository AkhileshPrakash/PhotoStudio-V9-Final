# PhotoStudio V9 — SQLite Database Indexes & Query Plan Report

Database Integrity (`photostudio.db` isolated copy): `integrity_check = ok`, `foreign_key_check = 0` errors, `schema_version = 15`.  
Original production database at `/run/media/akhilesh/AKHILESH/m51/PhotoStudio/database/photostudio.db` was NOT modified (`/dev/sdc1` mounted strictly `ro`).

## Added Additive Indexes (`photostudio/core/database.py`)
- `idx_psr_status_conf ON person_scan_results(match_status, confidence DESC, updated_at DESC)`
- `idx_psr_person_status_conf ON person_scan_results(person_name, match_status, confidence DESC)`
- `idx_person_face_refs_name_qual ON person_face_refs(person_name, status, quality_score DESC)`
- `idx_person_media_path_name ON person_media(path, name)`

## Verified Post-Optimization Query Plans (`EXPLAIN QUERY PLAN`)
| Query | Exec (ms) | Plan |
|---|---:|---|
| `gallery_default` (`hidden=0 ORDER BY date DESC`) | `0.97` | `SEARCH media USING INDEX idx_media_hidden_date_path (hidden=?)` |
| `gallery_video_filter` (`hidden=0 AND kind='video'`) | `0.23` | `SEARCH media USING INDEX idx_media_kind_hidden_date (hidden=? AND kind=?)` |
| `people_summary_join` (`58` profiles) | `0.48` | `COVERING INDEX` on `people` + `idx_person_media_name_path` |
| `pending_reviews_all_sorted` (`ORDER BY confidence DESC`) | `0.30` | `SEARCH person_scan_results USING INDEX idx_psr_status_conf` (Temp B-tree eliminated) |
| `pending_reviews_person_sorted` | `0.07` | `SEARCH person_scan_results USING INDEX idx_psr_person_status_conf` |
| `person_face_refs_qual` | `0.04` | `SEARCH person_face_refs USING INDEX idx_person_face_refs_name_qual` |
