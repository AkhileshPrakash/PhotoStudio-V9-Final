#!/usr/bin/env bash
set -euo pipefail

# PhotoStudio V9 — Safe Ubuntu Rollback & Database Recovery Utility
# Never deletes or modifies personal photo/video folders.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP_ROOT="${PHOTOSTUDIO_APP_ROOT:-$(cd "$SCRIPT_DIR/.." && pwd)}"
DATA_DIR="${PHOTOSTUDIO_DATA_DIR:-${XDG_DATA_HOME:-$HOME/.local/share}/photostudio}"
BACKUP_DIR="${PHOTOSTUDIO_BACKUP_DIR:-$DATA_DIR/backups}"
PYTHON_BIN="${PHOTOSTUDIO_PYTHON:-python3}"

usage() {
  cat <<'EOF'
PhotoStudio V9 Safe Rollback Utility

Usage:
  rollback-ubuntu.sh --list
      List available SQLite backups with verification metadata.

  rollback-ubuntu.sh --verify <backup.db>
      Verify SHA-256 sidecar checksum and SQLite PRAGMA quick_check integrity.

  rollback-ubuntu.sh --restore-db <backup.db> [--target <db_path>]
      Safely restore a verified backup. Automatically creates a pre_rollback
      safety snapshot of the active database before atomically replacing it.

  rollback-ubuntu.sh --remove-app
      Stop the PhotoStudio controller user service (if running) and show
      package removal instructions. Personal media and databases are untouched.

Environment variables:
  PHOTOSTUDIO_APP_ROOT    Installed PhotoStudio root (default: parent of script)
  PHOTOSTUDIO_DATA_DIR    User data directory (default: ~/.local/share/photostudio)
  PHOTOSTUDIO_BACKUP_DIR  Backup directory (default: $PHOTOSTUDIO_DATA_DIR/backups)
  PHOTOSTUDIO_PYTHON      Python interpreter (default: python3)
EOF
}

if [[ $# -eq 0 ]]; then
  usage
  exit 1
fi

MODE="$1"
shift

case "$MODE" in
  --list)
    if [[ ! -d "$BACKUP_DIR" ]]; then
      echo "No backup directory found at: $BACKUP_DIR"
      exit 0
    fi
    echo "Backups in: $BACKUP_DIR"
    shopt -s nullglob
    files=("$BACKUP_DIR"/*.db)
    if [[ ${#files[@]} -eq 0 ]]; then
      echo "  (none found)"
      exit 0
    fi
    for f in "${files[@]}"; do
      meta="${f}.meta.json"
      if [[ -f "$meta" ]]; then
        "$PYTHON_BIN" - "$f" "$meta" <<'PY'
import json, sys
f, m = sys.argv[1], sys.argv[2]
data = json.loads(open(m, encoding="utf-8").read())
print(f"  - {f}")
print(f"      created={data.get('created_at','?')} schema=v{data.get('schema_version','?')} label={data.get('label','') or '-'} sha256={str(data.get('sha256',''))[:16]}...")
PY
      else
        echo "  - $f (no .meta.json sidecar)"
      fi
    done
    ;;

  --verify)
    BACKUP_FILE="${1:-}"
    if [[ -z "$BACKUP_FILE" ]]; then
      echo "Error: --verify requires a backup .db path" >&2
      exit 1
    fi
    PYTHONPATH="$APP_ROOT${PYTHONPATH:+:$PYTHONPATH}" "$PYTHON_BIN" - "$BACKUP_FILE" <<'PY'
import sys
from pathlib import Path
from photostudio.core.database import verify_backup
ok, reason = verify_backup(Path(sys.argv[1]))
if ok:
    print(f"VERIFIED: {sys.argv[1]} ({reason})")
    sys.exit(0)
print(f"FAILED: {sys.argv[1]} ({reason})", file=sys.stderr)
sys.exit(2)
PY
    ;;

  --restore-db)
    BACKUP_FILE="${1:-}"
    shift || true
    TARGET_DB=""
    while [[ $# -gt 0 ]]; do
      case "$1" in
        --target)
          TARGET_DB="${2:-}"
          shift 2
          ;;
        *)
          echo "Unknown option: $1" >&2
          exit 1
          ;;
      esac
    done
    if [[ -z "$BACKUP_FILE" ]]; then
      echo "Error: --restore-db requires a backup .db path" >&2
      exit 1
    fi
    if command -v systemctl >/dev/null 2>&1; then
      if systemctl --user is-active --quiet photostudio-controller.service 2>/dev/null; then
        echo "Stopping photostudio-controller.service before database restore..."
        systemctl --user stop photostudio-controller.service || true
      fi
    fi
    PYTHONPATH="$APP_ROOT${PYTHONPATH:+:$PYTHONPATH}" PHOTOSTUDIO_DATA_DIR="$DATA_DIR" \
      "$PYTHON_BIN" - "$BACKUP_FILE" "$TARGET_DB" <<'PY'
import json, sys
from pathlib import Path
from photostudio.core.database import restore_db_backup
bp = Path(sys.argv[1])
tgt = Path(sys.argv[2]) if sys.argv[2] else None
res = restore_db_backup(bp, target_db_path=tgt)
print(json.dumps(res, indent=2))
PY
    echo "Database restore complete. Your previous database was preserved as a pre_rollback snapshot."
    echo "Personal media files were never touched."
    ;;

  --remove-app)
    if command -v systemctl >/dev/null 2>&1; then
      if systemctl --user is-enabled --quiet photostudio-controller.service 2>/dev/null; then
        systemctl --user disable --now photostudio-controller.service || true
      elif systemctl --user is-active --quiet photostudio-controller.service 2>/dev/null; then
        systemctl --user stop photostudio-controller.service || true
      fi
    fi
    if command -v dpkg >/dev/null 2>&1 && dpkg -s photostudio-v9 >/dev/null 2>&1; then
      echo "To remove the installed package binaries (leaving all photos, videos, and databases intact):"
      echo "  sudo apt remove photostudio-v9"
    else
      echo "Package photostudio-v9 is not registered via dpkg. User data in $DATA_DIR was preserved."
    fi
    ;;

  -h|--help|help)
    usage
    ;;

  *)
    echo "Unknown command: $MODE" >&2
    usage >&2
    exit 1
    ;;
esac
