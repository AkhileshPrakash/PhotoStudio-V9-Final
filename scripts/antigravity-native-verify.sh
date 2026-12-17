#!/usr/bin/env bash
set -euo pipefail

# PhotoStudio V9 — Antigravity Native Ubuntu Verification Runner
# Target Hardware: Intel Core i3-10100 (4C/8T), 8 GB RAM, Intel UHD 630
# Safety: Strictly read-only against personal media and V7 production directories.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
ISOLATED_DATA_DIR="${HOME}/.local/share/photostudio-v9-isolated"

echo "===================================================================="
echo " PhotoStudio V9 — Antigravity Native Ubuntu Verification"
echo " Repo Root: ${REPO_ROOT}"
echo "===================================================================="

echo ""
echo "[1/7] Verifying system runtime dependencies..."
for bin in python3 ffmpeg ffprobe node npm; do
  if command -v "${bin}" >/dev/null 2>&1; then
    echo "  [OK] ${bin}: $(command -v "${bin}")"
  else
    echo "  [MISSING] ${bin} — install via desktop-shell/ubuntu/install-ubuntu.sh" >&2
    exit 1
  fi
done

if command -v cargo >/dev/null 2>&1; then
  echo "  [OK] cargo: $(cargo --version)"
else
  echo "  [WARN] cargo not installed (required for Tauri v2 native binary compilation)"
fi

if [[ -e /dev/dri/renderD128 ]]; then
  echo "  [OK] Intel VA-API render node detected: /dev/dri/renderD128"
else
  echo "  [INFO] No /dev/dri/renderD128 hardware decode node in current environment (software fallback active)"
fi

echo ""
echo "[2/7] Compiling Python Video-to-Picture modules..."
cd "${REPO_ROOT}"
python3 -m py_compile \
  photostudio/services/video_to_picture_service.py \
  photostudio/services/v2p_http_server.py \
  photostudio/tests/test_video_to_picture.py
echo "  [OK] Python bytecode compilation passed"

echo ""
echo "[3/7] Running real FFmpeg/FFprobe + HTTP Bridge unit tests..."
python3 -m unittest -v photostudio/tests/test_video_to_picture.py

echo ""
echo "[4/7] Running frontend TypeScript validation, Vitest suite & native production build..."
npm run lint
npm run test
npm run build:ubuntu

echo ""
echo "[5/7] Running isolated SQLite WAL integrity check..."
mkdir -p "${ISOLATED_DATA_DIR}"
TEST_DB="${ISOLATED_DATA_DIR}/verify_wal_integrity.db"
rm -f "${TEST_DB}" "${TEST_DB}-wal" "${TEST_DB}-shm"
python3 -c "import sqlite3; c=sqlite3.connect('${TEST_DB}'); assert c.execute('PRAGMA journal_mode=WAL;').fetchone()[0].lower()=='wal'; c.execute('CREATE TABLE media_check(id INTEGER PRIMARY KEY, path TEXT NOT NULL)'); c.execute('INSERT INTO media_check(path) VALUES (\"isolated_test.jpg\")'); c.commit(); assert c.execute('PRAGMA integrity_check;').fetchone()[0]=='ok'; c.close(); print('  [OK] SQLite WAL mode and integrity check passed')"
rm -f "${TEST_DB}" "${TEST_DB}-wal" "${TEST_DB}-shm"

echo ""
echo "[6/7] Checking local YuNet + SFace ONNX model directory..."
MODEL_DIR="${HOME}/.local/share/photostudio/models"
if [[ -d "${MODEL_DIR}" ]]; then
  ls -lh "${MODEL_DIR}" || true
else
  echo "  [INFO] ${MODEL_DIR} not yet populated on this machine. Place YuNet & SFace ONNX models here during Antigravity native setup."
fi

echo ""
echo "[7/7] Running native Python & frontend benchmarks..."
python3 scripts/benchmark-native-hardware.py
npm run benchmark

echo ""
echo "===================================================================="
echo " Verification Complete — Review native-hardware-benchmark-results.json"
echo " Next: ./desktop-shell/ubuntu/install-ubuntu.sh --isolated"
echo "===================================================================="
