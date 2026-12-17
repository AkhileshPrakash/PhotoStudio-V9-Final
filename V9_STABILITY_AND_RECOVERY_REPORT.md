# PhotoStudio V9 — Stability, Concurrency & Recovery Report

## 1. Power-Cut Recovery & Process Resilience
- **Automatic Power Failure Recovery**: Configured under `~/.local/share/photostudio-v9-recovery/` and `~/.local/bin/photostudio-v9-{resume,recovery-enable,recovery-disable,recovery-status}`, with `~/.config/autostart/photostudio-v9-recovery.desktop` launching `/usr/bin/ptyxis` -> `photostudio-v9-resume --autostart`.
- **Duplicate Session Guard**: Exclusive `flock` (`locks/recovery.lock`) + `agy` command-line match prevents duplicate PhotoStudio sessions without touching unrelated sessions.
- **24-Hour TTL Enforcement**: Configured for 24-hour TTL (`2026-12-10T16:51:44+05:30`), automatically disabled upon release completion.

## 2. Backend Concurrency & Process Restart Recovery
- **Mixed-Workload Burst**: `60` concurrent mixed HTTPS API requests (`/library/snapshot`, `/people/summary`, `/reviews/pending`, `/perf/profile`, `/thumbnails/1`) completed in `0.187s` (`100%` HTTP 200).
- **Restart & DB Integrity**: After full Python controller process exit and restart against the same isolated SQLite WAL database, `PRAGMA integrity_check` returned `ok` and `foreign_key_check` returned `0` violations.
- **Real Isolated Personal DB**: Verified `PRAGMA integrity_check = ok`, `foreign_key_check = 0`, `6,868` media, `58` People, `10,645` pending reviews preserved untouched; pre-audit SQLite backup saved at `~/.local/share/photostudio-v9-isolated/database/backups/photostudio_pre_audit_20261209_165328.db`.
- **Soak Duration Limitation**: Tested multi-round concurrent bursts and process restarts; an uninterrupted 30-minute wall-clock soak was not executed due to the 5 PM release window.
