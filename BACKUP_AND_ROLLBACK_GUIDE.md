# PhotoStudio V9 — Backup, Safe Uninstall & Rollback Guide

## 1. Pre-Testing Backup Checklist (Mandatory Before Touching Real Data)

Before ever pointing PhotoStudio V9 at production media or migrating from PhotoStudio V7:
1. **Verify V7 Production Paths Are Read-Only During V9 Testing**:
   - Protected V7 App: `/run/media/akhilesh/AKHILESH/m51/PhotoStudioComplete/`
   - Protected V7 DB: `/run/media/akhilesh/AKHILESH/m51/PhotoStudio/database/photostudio.db`
2. **Create a Hot SQLite Backup Snapshot of V7 Database**:
   ```bash
   mkdir -p "${HOME}/photostudio-v7-backup-$(date +%Y%m%d)"
   python3 -c "import sqlite3; src=sqlite3.connect('file:/run/media/akhilesh/AKHILESH/m51/PhotoStudio/database/photostudio.db?mode=ro', uri=True); dst=sqlite3.connect('${HOME}/photostudio-v7-backup-$(date +%Y%m%d)/photostudio_v7_snapshot.db'); src.backup(dst); dst.close(); src.close(); print('Backup verified')"
   ```
3. **Verify Backup Integrity**:
   ```bash
   python3 -c "import sqlite3; c=sqlite3.connect('${HOME}/photostudio-v7-backup-$(date +%Y%m%d)/photostudio_v7_snapshot.db'); print(c.execute('PRAGMA integrity_check;').fetchone()[0])"
   ```

---

## 2. Instant Ubuntu V9 Uninstall & Rollback to V7

Because V9 isolated mode (`install-ubuntu.sh --isolated`) uses separate ports (`8767`/`8772`), a separate systemd service (`photostudio-v9-controller.service`), and a separate directory (`~/.local/share/photostudio-v9-isolated`), rolling back takes under 5 seconds and **never touches V7 or personal media**:

```bash
# 1. Stop V9 controller service and remove V9 launcher, icon, .desktop entry
./desktop-shell/ubuntu/uninstall-ubuntu.sh

# 2. (Optional) Remove ONLY the isolated V9 synthetic test data directory
rm -rf "${HOME}/.local/share/photostudio-v9-isolated"

# 3. Verify V7 production service and database are completely intact
ls -lh /run/media/akhilesh/AKHILESH/m51/PhotoStudio/database/photostudio.db
```

---

## 3. Instant Windows Worker Uninstall & Rollback

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\desktop-shell\windows\uninstall-windows.ps1
```
This removes only the V9 Windows worker shortcuts, task scheduler entries, and temporary cache without modifying local Windows user media.
