# PhotoStudio V9 — Functional Test Mode Security & Isolation

## Dual Operating Modes

- **Mode A — Read-Only Personal Library Preview (`readonly_preview`, default at startup)**
  - Blocks all database writes and external media mutations with HTTP `403` across `/api/mobile/v1/*` and `/api/desktop/v1/*` mutation routes (`/reviews/*`, `/tasks/*`, `/people/*`, `/albums/*`, `/favourites/toggle`, `/sorting/drafts`, `/preferences/sync`).
- **Mode B — Isolated Functional Test Mode (`functional_test`, explicit opt-in)**
  - Only activates via `POST /api/desktop/v1/mode/set` with `operatingMode="functional_test"` and `confirm=true`.
  - Executes `verify_isolated_functional_test_preflight()`:
    1. Rejects any active DB residing under `/run/media/`, `/media/`, or `SOURCE_DIR`.
    2. Rejects any symlink on DB path, parent directory, or `APP_DIR`, and rejects hardlinks (`st_nlink > 1`).
    3. Compares `(st_dev, st_ino)` against `/run/media/akhilesh/AKHILESH/m51/PhotoStudio/database/photostudio.db` (`CRITICAL BLOCK` if identical).
    4. Verifies removable `/run/media/` mount is strictly read-only (`ro` in `/proc/mounts` and non-writable `SOURCE_DIR`).
    5. Verifies `V9_TEST_OUTPUT_DIR` is confined inside `APP_DIR` (`~/.local/share/photostudio-v9-isolated/`).
    6. Runs `PRAGMA integrity_check` (`ok`) and `PRAGMA foreign_key_check` (`0` errors).
  - Creates a verified SQLite consistent snapshot via `sqlite3.Connection.backup()` at `BACKUP_DIR/pre_functional_test_baseline.db` prior to enabling writes.

## Permanent Original Media Protection (Mode A & Mode B)

- `/dev/sdc1` mounted read-only (`ro`) at `/run/media/akhilesh/AKHILESH`.
- Controller permanently blocks (`403`) `/api/mobile/v1/media/move`, `/media/edited`, `/trash/move`, `/trash/restore`, `/uploads/*`, and `/sync/rules` whenever `is_external_media_mutation_forbidden()` is True (both Mode A and Mode B).
- Isolated `AI_FACE_DIR` (`APP_DIR/ai_face`) and `FACE_SORTED_DIR` (`V9_TEST_OUTPUT_DIR/Face_Sorted`) never write to `SOURCE_DIR`; `copy_to_face_sorted()` skips physical file duplication in safe/isolated modes.
- Verified end-to-end by `photostudio/tests/test_v9_functional_mode_and_reviews.py` (`test_01_mode_a_blocks_mutations_and_mode_b_preflight_creates_backup`).
