#!/usr/bin/env bash
set -euo pipefail

# PhotoStudio V9 — Safe Ubuntu Desktop Integration & Recovery Helper
# Run this script on your actual Ubuntu 24.04 / 26.04 desktop after downloading
# the release artifacts and SHA256SUMS.txt.
#
# Safety guarantees:
# - Never deletes or modifies personal photo/video folders.
# - Never overwrites a database with a newer schema version (> 15).
# - Always verifies SHA-256 checksums before installation.
# - Always creates a verified pre-install SQLite backup if an existing DB is found.
# - Requires explicit confirmation (or --yes-install) before running sudo dpkg -i.

REL_DIR="${1:-}"
YES_INSTALL=0
if [[ "${2:-}" == "--yes-install" || "$REL_DIR" == "--yes-install" ]]; then
  YES_INSTALL=1
  [[ "$REL_DIR" == "--yes-install" ]] && REL_DIR=""
fi

if [[ -z "$REL_DIR" ]]; then
  echo "Usage: bash scripts/ubuntu-desktop-integrate.sh <path-to-release-artifacts-dir> [--yes-install]"
  exit 1
fi

DEB_NAME="photostudio-v9_9.0.0_all.deb"
DEB_PATH="$REL_DIR/$DEB_NAME"
SUMS_PATH="$REL_DIR/SHA256SUMS.txt"
DATA_DIR="${PHOTOSTUDIO_DATA_DIR:-${XDG_DATA_HOME:-$HOME/.local/share}/photostudio}"
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

echo "=== 1. Verifying SHA-256 Checksums ==="
if [[ ! -f "$SUMS_PATH" || ! -f "$DEB_PATH" ]]; then
  echo "Error: Expected $DEB_NAME and SHA256SUMS.txt inside: $REL_DIR" >&2
  exit 1
fi
(cd "$REL_DIR" && sha256sum -c SHA256SUMS.txt)

echo "=== 2. Inspecting Existing Installation & Data (Read-Only) ==="
echo "Data dir: $DATA_DIR"
if [[ -d /opt/photostudio-v9 ]]; then
  echo "Existing /opt/photostudio-v9 found."
fi
if command -v dpkg >/dev/null 2>&1 && dpkg -s photostudio-v9 >/dev/null 2>&1; then
  dpkg -s photostudio-v9 | grep -E '^(Package|Version|Status):' || true
fi
if [[ -d "$DATA_DIR/backups" ]]; then
  echo "Existing backup count: $(find "$DATA_DIR/backups" -maxdepth 1 -name '*.db' | wc -l)"
fi

EXISTING_DB=""
for cand in "$DATA_DIR/photostudio.db" "$DATA_DIR/database/photostudio.db"; do
  if [[ -f "$cand" ]]; then
    EXISTING_DB="$cand"
    break
  fi
done

if [[ -n "$EXISTING_DB" ]]; then
  echo "=== 3. Checking Schema Version & Taking Verified Pre-Install Backup ==="
  PYTHONPATH="$REPO_ROOT${PYTHONPATH:+:$PYTHONPATH}" PHOTOSTUDIO_DATA_DIR="$DATA_DIR" \
    python3 - "$EXISTING_DB" <<'PY'
import sqlite3, sys
from pathlib import Path
from photostudio.core.database import SCHEMA_VERSION, backup_db, verify_backup

dbp = Path(sys.argv[1])
conn = sqlite3.connect(f"file:{dbp}?mode=ro", uri=True, timeout=10)
try:
    row = conn.execute("SELECT value FROM meta WHERE key='schema_version'").fetchone()
    ver = int(row[0]) if row else 0
finally:
    conn.close()

print(f"Found existing DB: {dbp} (schema v{ver}, package target v{SCHEMA_VERSION})")
if ver > SCHEMA_VERSION:
    print(f"ABORT: Existing database schema v{ver} is newer than v{SCHEMA_VERSION}.", file=sys.stderr)
    sys.exit(3)

bp = backup_db(dbp, label="pre_install_v9")
ok, reason = verify_backup(bp)
if not ok:
    print(f"ABORT: Pre-install backup failed verification: {reason}", file=sys.stderr)
    sys.exit(4)
print(f"Verified pre-install backup created: {bp}")
PY
else
  echo "=== 3. No existing default DB found in $DATA_DIR (skipping pre-install DB snapshot) ==="
fi

echo "=== 4. Package Installation ==="
if [[ "$YES_INSTALL" != "1" ]]; then
  read -r -p "Install $DEB_PATH using 'sudo dpkg -i'? [y/N] " REPLY
  if [[ ! "$REPLY" =~ ^[Yy]$ ]]; then
    echo "Installation skipped by user. No system changes were made."
    exit 0
  fi
fi

sudo dpkg -i "$DEB_PATH" || sudo apt-get install -f -y

echo "=== 5. Post-Install Checks ==="
command -v photostudio-v9 && command -v photostudio-v9-controller && command -v photostudio-v9-rollback
if command -v systemctl >/dev/null 2>&1; then
  systemctl --user daemon-reload || true
  echo "To start controller service: systemctl --user enable --now photostudio-controller.service"
fi
if command -v adb >/dev/null 2>&1; then
  echo "=== Connected Android Devices (ADB) ==="
  adb devices -l || true
else
  echo "ADB not installed (install with: sudo apt install adb) to detect Samsung Galaxy M51."
fi
echo "Done. No personal media files were modified or removed."
