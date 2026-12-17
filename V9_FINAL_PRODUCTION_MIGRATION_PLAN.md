# PhotoStudio V9 — Final Production Migration Plan

> **CRITICAL:** Do NOT execute production migration until the owner completes visual acceptance, logo replacement, and grants explicit approval.

1. **Pre-Migration Backup:**
   - Snapshot V7 database (`/run/media/akhilesh/AKHILESH/m51/PhotoStudio/database/photostudio.db`) and `~/.local/share/photostudio-v9-isolated/` with SHA-256 checksums.
2. **Database Integrity Check:**
   - Run `PRAGMA integrity_check;` and `PRAGMA foreign_key_check;` on a copy of the V7 database before cutover.
3. **Cutover:**
   - Stop V7 services, point `PHOTOSTUDIO_DATA_DIR` to the production data directory, launch V9, and verify library count (`6,868` media, `58` people).
4. **Rollback:**
   - Restore the pre-migration V7 database backup and launch `~/.local/bin/photostudio`.
