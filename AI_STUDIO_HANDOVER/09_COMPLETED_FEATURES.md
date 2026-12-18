# 09 — Completed & Verified Features (Evidence-Backed)

The following capabilities have passed automated tests, isolated WebKitGTK GUI tests, or physical device tests (without needing repetition unless modified):

1. **Ubuntu Desktop Core & Safety**
   - Cold startup (`photostudio_webkit_shell.py --smoke-test`), deterministic UI port + fallback, controller auto-connect on `8767`.
   - Mode A (`readonly_preview`) & Mode B (`functional_test`) switching with pre-test SQLite snapshot (`QA-001`).
   - Virtualized Gallery search, Timeline (`Years`/`Months`/`Days`), Albums creation, Favourites toggle, Folders view.
   - Photo Viewer zoom/rotate (`QA-013`) and Video Viewer H.264/AAC play/seek/mute/volume (`QA-015`).
   - Quick Editor pixel-level `ImageData` adjustments, crop, mono, undo/redo, save copy (`QA-005`/`006`/`016`).
   - Video-to-Picture continuous playback, seek, and JPEG frame extraction (`QA-004`).
   - Duplicate scan, Trash duplicate, and Trash restore UI (`QA-007`/`008`/`019`/`020`).
   - Private Vault setup, encrypt, lock, unlock, and SHA-256 verified restore (`QA-009`).
   - Media Health async `Scan Unchecked`, `Rescan All`, `Cancel Scan`, pagination, and unchecked state (`QA-034`, `QA-036`).
   - People profile creation refresh (`QA-035`), gallery selection preservation (`QA-037`), quality-approved & uncached reference face enrollment (`QA-038`, `47d400e`), and Pending Review confirm (`QA-002`).
   - Online Task Manager (`127.0.0.1:8772`) auth, `401` invalid login, `X-Frame-Options: DENY`, task cancellation.
   - Theme & accent persistence across fallback ports (`QA-024`).

2. **Android RC3 (Physical Samsung M51 `.v9test`)**
   - Cold launch & auto-reconnect (`QA-018`), filter chips, search, sort dialog, Smart Albums, Memories, Locations, Vault screen, Sync screen.
   - Photo Editor rotation Undo/Redo with verified exported pixel dimensions (`REM-M51-04`).
   - Manual HTTPS pairing (`QA-033` port `8767`), exact-extension `Download Original` (`QA-032`), `Save & Upload to PC` (`REM-M51-05`).
   - Manual GUI upload, PC-to-phone download, and duplicate-download prevention (`QA-039`, `QA-040`, `QA-041`).

3. **Security, Stability & Benchmarks**
   - TLS certificate pinning before credential transmission (`QA-011`, `QA-012`), idempotent worker result validation (`QA-025`, `QA-026`).
   - 2-hour controller stability soak (`6aeacd2`: `7,225.1s`, `240` samples, `0` errors, `12/12` SQLite integrity checks).
   - Distributed AI benchmarks (`1.04x` for 100, `1.41x` for 500, `1.47x` for 1,000 images).
