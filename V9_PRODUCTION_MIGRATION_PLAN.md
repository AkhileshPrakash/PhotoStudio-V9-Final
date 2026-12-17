# PhotoStudio V9 — Production Migration, Installation, Backup & Rollback Plan

**Current Safety State:** PhotoStudio V9 runs strictly isolated at `~/.local/bin/photostudio-v9` and `~/.local/share/photostudio-v9-isolated/`. **Do NOT deploy over V7 (`/run/media/akhilesh/AKHILESH/m51/PhotoStudio/` or `~/.local/bin/photostudio`) without explicit post-acceptance user approval.**

## 1. Prepared Release & Rollback Packages
Located at `~/.local/share/photostudio-v9-isolated/release-packages/` (with verified `SHA256SUMS.json`):
- `photostudio-v9-runtime-bundle.tar.gz` (`110,180,939` bytes) — compiled `dist/`, Python backend `photostudio/`, `photostudio_worker/`, `desktop-shell/`, `worker_packages/`, `PhotoStudio-Contracts/`
- `photostudio-v9-source-sanitized.tar.gz` (`1,172,119` bytes, `613` tracked files) — sanitized source-only archive verified `0` `.db`/`.pem`/`.key`/`.onnx`/`node_modules`/personal media files
- `photostudio_v9_isolated_backup.db` (`84,414,464` bytes) — consistent `sqlite3.Connection.backup()` snapshot (`PRAGMA integrity_check = ok`)
- Git rollback bundle: `~/.local/share/photostudio-v9-isolated/release-rollback/photostudio-v9-pre-rc.bundle`

## 2. Sanitized GitHub Repository Status
Checked read-only via `gh repo view`:
- `AkhileshPrakash/PhotoStudio-desktop`: `PRIVATE`
- `AkhileshPrakash/PhotoStudio-V9-Integrated`: `PRIVATE`
- `AkhileshPrakash/PhotoStudio-V9-AIStudio-Final`: `PRIVATE`

To publish the sanitized source-only commit/tag to `PhotoStudio-V9-Integrated` when authorized (without touching `main`):
```bash
cd /mnt/data/Projects/PhotoStudio-V9-Native
git push origin v9/optimized-native-handover
git push origin v9.0.0-desktop-accepted
```

## 3. Authorized V7 -> V9 Cutover Procedure (Future, Only After Explicit User Approval)
1. Complete physical Android RC2 & Windows worker acceptance tests.
2. Mount external drive cleanly and run an offline `sqlite3.Connection.backup()` of `/run/media/akhilesh/AKHILESH/m51/PhotoStudio/database/photostudio.db` to internal ext4 + external cold backup.
3. Verify `PRAGMA integrity_check = ok` and `PRAGMA foreign_key_check = 0` on both backup and target DB.
4. Migrate/copy verified V9 SQLite DB + preferences only after user confirmation, keeping V7 database & `~/.local/bin/photostudio` backed up for instant 1-command rollback.

## 4. Instant Rollback Procedure
- **Launcher Rollback:** Run original V7 at `~/.local/bin/photostudio`.
- **Database Rollback:** Restore `~/.local/share/photostudio-v9-isolated/release-packages/photostudio_v9_isolated_backup.db` or use **Settings -> Diagnostics -> Restore Pre-Test Backup**.
- **Source Rollback:** `git checkout v9.0.0-desktop-accepted` (or `eadf894`), then re-run `./desktop-shell/ubuntu/install-ubuntu.sh --isolated --skip-apt --skip-tauri --no-systemd`.
