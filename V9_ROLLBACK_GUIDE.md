# PhotoStudio V9 — Rollback Guide

## 1. Rollback Source Code (Local Git)
A full pre-release Git bundle was created at:
`~/.local/share/photostudio-v9-isolated/release-rollback/photostudio-v9-pre-rc.bundle`

To inspect or revert to the baseline commit (`eadf894`) without discarding history:
```bash
cd /mnt/data/Projects/PhotoStudio-V9-Native
git status
git log -n 5 --oneline
git checkout eadf894
./desktop-shell/ubuntu/install-ubuntu.sh --isolated --skip-apt --skip-tauri --no-systemd
```

## 2. Rollback Isolated V9 Database
Consistent SQLite backups created via `sqlite3.Connection.backup()` are stored in:
`~/.local/share/photostudio-v9-isolated/database/backups/`

To restore the pre-audit isolated DB (stop controller first):
```bash
cp ~/.local/share/photostudio-v9-isolated/database/backups/photostudio_pre_audit_20261209_165328.db \
   ~/.local/share/photostudio-v9-isolated/database/photostudio.db
```
Or inside the app UI: **Settings -> Diagnostics -> Restore Pre-Test Backup**.

## 3. Fall Back to Untouched V7 Production
Original V7 (`~/.local/bin/photostudio`) and external drive data (`/run/media/akhilesh/AKHILESH/m51/PhotoStudio/database/photostudio.db`) were never modified.
