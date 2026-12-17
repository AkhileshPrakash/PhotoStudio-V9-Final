# PhotoStudio V9 — Final Owner Acceptance Checklist & Live Environment

## Live Owner Testing Environment (Ready Now)
- **Ubuntu Isolated V9 Desktop & Controller:**
  - Running in visible desktop window (`~/.local/bin/photostudio-v9` -> `/mnt/data/Projects/PhotoStudio-V9-Completion`, port `8767`, Online TM `8772`, `PHOTOSTUDIO_SAFE_PREVIEW_MODE=1`).
  - V7 DB (`/run/media/akhilesh/AKHILESH/m51/PhotoStudio/database/photostudio.db`) preserved untouched (`6868` media, `58` people, `5` albums).
- **Android M51 (`RZ8NB1A1FHE`):**
  - `com.photostudio.gallery` (`0.2.0-rc2`) preserved untouched.
  - `com.photostudio.gallery.v9test` (`0.2.0-rc3`, `versionCode=4`) installed side-by-side.
  - Live LAN pairing to `192.168.1.9:8767`: Code `MOB-94CFB8` | Cert SHA-256 `d1b89887f63e201fb534fd3899d2d03fb8afa8c7deead5ba94d2aac842d2ce8c`.
- **Windows Worker (`photostudio-windows`):**
  - Paired as `wrk_fd1f06616360` (`Akhilesh`) and approved `Online` on `8767`.
  - To run continuous worker loop: `ssh photostudio-windows "powershell -NoProfile -Command \"& \$env:LOCALAPPDATA\PhotoStudioWorker\venv\Scripts\python.exe \$env:LOCALAPPDATA\PhotoStudioWorkerV9Test\photostudio_worker\worker.py\""`

## Interactive Acceptance Checklist
- [ ] **Desktop Visual Acceptance:** Check Home Bento, Gallery, Albums, People, Video-to-Picture, Task Manager, Connected Devices (`Akhilesh` Online), and Settings/Themes.
- [ ] **Android RC3 (`com.photostudio.gallery.v9test`):** Pair/browse PC Gallery, test Album filter (`album_id`), open `PcVideoToPictureSheet`, and check Settings/Themes.
- [ ] **Logo Replacement:** Replace icons per `V9_FINAL_LOGO_REPLACEMENT_GUIDE.md`.
- [ ] **M51 Upgrade Decision:** Back up RC2 via `run-as com.photostudio.gallery` (see `V9_FINAL_INSTALLATION_GUIDE.md`) before installing `release_artifacts/PhotoStudio-v0.2.0-rc3-release.apk`.
- [ ] **Production Migration Approval:** Authorize V7-to-V9 cutover per `V9_FINAL_PRODUCTION_MIGRATION_PLAN.md`.
