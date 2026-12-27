# PhotoStudio V9 — Ubuntu Installation & Recovery Report

## Execution Environment Clarification

This report was produced inside the **Google AI Studio cloud container** (`Debian GNU/Linux 12 bookworm`, `x86_64`, gVisor kernel `4.19.0-gvisor`, `uid=0`, hostname `localhost`), **not** on your physical Ubuntu desktop.

Because your personal desktop filesystem, database, media drives, desktop display, and LAN are not attached to this container, live desktop installation and production data recovery **could not be executed here** and are **explicitly marked blocked / host-required**.

## 1. Artifact & Checksum Verification (EXECUTED — PASS)

All three release artifacts exist at `/.aistudio/artifacts/brain/de380ce4-09e7-43f8-b6f7-bc1d002ad197/release/` and passed `sha256sum -c` against both the release directory `SHA256SUMS.txt` and `RELEASE_AUDIT/SHA256SUMS.txt`:

| Artifact | Size | SHA-256 | Checksum Verify |
| --- | --- | --- | --- |
| `photostudio-v9_9.0.0_all.deb` | 550 KB | `e7db4ac3198efdf7c66bc2d787071065807fff31cab835f2c67ab454c063f763` | PASS |
| `PhotoStudio-v9.0.0-ubuntu-offline-bundle.tar.gz` | 563 KB | `29ec6ff06bc104b855eae22acf93095a9aade160f6ca1e5d84fec576ee4d1201` | PASS |
| `PhotoStudio-v9.0.0-rollback-scripts.tar.gz` | 9.5 KB | `4a5c1e301e6699916b0e6afe63101da4c8760edfaffc2724504b4ec49fdbb59b` | PASS |

Verified documentation present in `/app/applet/RELEASE_AUDIT/`:
- `01_SOURCE_OF_TRUTH_MATRIX.md`, `02_ARCHITECTURE_AND_COMPATIBILITY.md`, `03_SECURITY_AUDIT.md`, `04_TEST_REPORT.md`, `05_RELEASE_NOTES_AND_UPGRADE.md`
- `DEPENDENCY_INVENTORY.md`, `SBOM.json`, `SHA256SUMS.txt`, `VERSION_MANIFEST.json`

*Note*: The `walkthrough.md` artifact written earlier via the AI Studio artifact tool is not visible on the container shell filesystem (`/.aistudio/artifacts/brain/de380ce4-09e7-43f8-b6f7-bc1d002ad197/` contains only `release/` inside bash). All release audit and walkthrough facts are therefore persisted directly inside `RELEASE_AUDIT/` in the repository.

## 2. Existing Installation & Recovery Discovery (CHECKED)

| Path / Item | Status in Container | Host Action Required |
| --- | --- | --- |
| `.git` repository metadata | Absent | Run checks in your local clone on Ubuntu |
| `/opt/photostudio-v9` | Absent | Checked automatically by `scripts/ubuntu-desktop-integrate.sh` |
| `~/.local/share/photostudio` | Absent | Backed up automatically before install on Ubuntu |
| `/home/akhilesh`, `/run/media/akhilesh`, `/mnt/data` | Absent | Never accessed or modified from container |
| Existing `.db`, `.pem`, `.key` files | None found in workspace | Preserved strictly on your Ubuntu host |

## 3. Package & Rollback Verification (EXECUTED — PASS)

- **`dpkg --simulate -i photostudio-v9_9.0.0_all.deb`**: Passed cleanly (`Selecting previously unselected package photostudio-v9`).
- **Extracted `.deb` smoke test**: Zero `.db`, `.pem`, `.key`, `.jks`, `.env`, `node_modules`, or `__pycache__` entries; `rollback-ubuntu.sh --help` and `photostudio.core.database.SCHEMA_VERSION == 15` verified from the extracted payload.
- **End-to-end `scripts/rollback-ubuntu.sh` CLI smoke test** (isolated synthetic temp DB):
  - Created verified `pre_install` backup (`schema=v15`, SHA-256 sidecar).
  - `--list`: listed backup timestamp, schema version, label, and SHA-256 prefix.
  - `--verify`: returned `VERIFIED (... (ok))`.
  - Deleted rows from synthetic live DB, ran `--restore-db`: returned `"ok": true, "verified": true`, automatically created a `pre_rollback` safety snapshot, restored `media=1, people=1`, and preserved synthetic media files.

## 4. Not Executed Here (Requires Physical Ubuntu Desktop)

- Live `dpkg -i` on Ubuntu 24.04 / 26.04 with `systemctl --user enable --now photostudio-controller.service`.
- Opening the native WebKitGTK desktop window (`DISPLAY`/`WAYLAND_DISPLAY` absent in container).
- Verifying live login/authentication against your production database, certificates, and users.
- LAN/Tailscale Controller communication (`8765`/`8766`) and loopback Online Task Manager verification (`127.0.0.1:8770`) across real devices.
- Real worker registration and distributed job execution on your LAN.

## 5. Ready-to-Run Host Script

Run `scripts/ubuntu-desktop-integrate.sh <release_dir>` on your Ubuntu desktop after downloading the three artifacts and `SHA256SUMS.txt`. It verifies checksums, inspects existing installations/backups, creates a verified pre-install snapshot without overwriting newer data, refuses downgrades, and guides safe installation and verification.
