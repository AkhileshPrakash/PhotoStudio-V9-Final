# PhotoStudio V9 — AI Face Review Verification

## Backend & Service Layer Fixes (`person_ai_service.py`, `review_and_scope_service.py`, `desktop_bridge.py`)

1. Removed duplicate spliced `apply_review_decision` definitions inside `bulk_reject_candidates` and `bulk_trash_candidates`, restoring complete return dictionaries and completion notifications.
2. Implemented canonical `apply_review_decision(..., face_idx=..., review_id=..., record_audit=True)`:
   - Isolates individual face detections by `person_scan_results.rowid` or `(person_name, path, face_idx)`. Confirming or rejecting one face in a multi-face photo never clobbers sibling faces or `person_media` when another face on the same photo remains confirmed.
   - Supports `confirmed`, `rejected`, and `skipped` states.
   - Confirming updates `person_scan_results` and inserts `person_media(path, name)` without automatically creating `person_face_refs` entries and without merging People profiles.
   - Records exact pre-decision state (`prev_status`, `had_person_media`, `had_rejection`, `row_existed`) in `review_audit_log`.
3. Implemented `bulk_apply_review_decisions` (atomic single SQLite write transaction for explicit item selection or verified `filter_scope`) and enhanced `undo_review_action(audit_id)` to restore `confirmed`, `rejected`, and `skipped` entries cleanly.
4. Fixed `ON CONFLICT(person_name, path, face_idx)` in `reevaluate_unresolved_candidates_bg`.
5. Added `mediaKind` (`all`/`photo`/`video`) and `status` (`pending_review`/`skipped`/`confirmed`/`rejected`/`all`) filtering + `faceIdx` payload field to `/api/desktop/v1/reviews/pending`.

## Historical `>= 90%` Pending Review Investigation

- Isolated personal library (`~/.local/share/photostudio-v9-isolated/database/photostudio.db`) contains `10,645` `pending_review` rows across `3,504` distinct paths (`2,612` multi-face paths, including `123` historical `0.90–0.99` confidence rows preserved untouched for manual confirmation). Zero personal rows were auto-confirmed.

## Automated & WebKitGTK Verification

- `photostudio/tests/test_v9_functional_mode_and_reviews.py::test_02_multi_face_confirm_reject_skip_undo_and_no_auto_ref_merge` passed.
- WebKitGTK live test (`verify_webkitgtk.py`): enabled Mode B, clicked `Confirm` in `AIFaceView`, observed item removal, header count drop (`1 -> 0 pending in DB`), dropdown person counter update (`Aarav (1) -> Aarav (0)`), `Undo Last Decision` visibility, and clean baseline restore.
