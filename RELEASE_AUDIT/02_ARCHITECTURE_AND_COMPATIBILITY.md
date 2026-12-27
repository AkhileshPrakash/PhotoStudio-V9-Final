# PhotoStudio V9 — Architecture & Cross-Platform Compatibility

## Contract & Data Compatibility

- **Active API contract**: `1.2.0-ps7.0.0` (`62` OpenAPI paths in `PhotoStudio-Contracts/`).
- **Backward compatibility**: Compatible with existing Android RC2 (`0.2.0-rc2`, contract `1.1.1-ps7.0.0`).
- **SQLite schema version**: `15` (WAL journal mode, foreign keys enabled, bounded read-only connection pool).
- **AI policy**: Local CPU-compatible YuNet + SFace ONNX inference; People profiles are never auto-merged.

## Network & Port Architecture

| Service | Default Port | Isolated Port | Binding Policy |
| --- | --- | --- | --- |
| HTTPS Controller API | `8765` | `8767` | Loopback, private LAN (RFC1918), link-local, Tailscale (`100.64.0.0/10`), or interface wildcard; public IPs refused unless `PHOTOSTUDIO_ALLOW_PUBLIC_BIND=1` or `--allow-public-bind` |
| LAN UDP Discovery | `8766` | `8766` | Skipped when Controller is bound to loopback; otherwise scoped to the selected bind interface |
| Online Task Manager | `8770` | `8772` | Strictly `127.0.0.1` loopback-only (use private Tailscale Serve for remote access) |

## Cross-Device Platform Roles

- **Ubuntu Desktop Controller** (`photostudio-v9_9.0.0_all.deb`): Primary library owner, SQLite database authority, local AI scheduler, backup/rollback manager, and device coordinator.
- **Android Client** (`android-reference/`): Independent local gallery, photo/video editors, LAN/QR/manual pairing, certificate-pinned HTTPS sync, and remote task control.
- **Windows AI Worker** (`photostudio_worker/`): Optional distributed processing worker with configurable CPU/RAM/thread caps and cross-process control IPC. Never opens the primary SQLite database over the network.

## Safe Upgrades & Rollback

1. Whenever `init_db()` detects an existing database with an older schema version (`0 < version < 15`), it runs a verified snapshot (`PRAGMA quick_check` + SHA-256 `.meta.json` sidecar) before applying additive migrations.
2. `rollback-ubuntu.sh --restore-db <backup.db>` verifies checksum and SQLite integrity before restoring, takes a `pre_rollback` safety snapshot of the current database, removes stale `-wal`/`-shm` files, and atomically swaps the verified file into place.
3. Uninstalling or upgrading the `.deb` package never deletes user media folders, databases, or backups.
