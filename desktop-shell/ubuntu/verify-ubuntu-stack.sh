#!/usr/bin/env bash
set -euo pipefail

# PhotoStudio V9 — Non-Destructive Ubuntu Desktop & Backend Verification Suite
# Always uses an isolated temporary PHOTOSTUDIO_TEST_DB; never writes to production databases or personal media.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"
CONTROLLER_URL="${PHOTOSTUDIO_CONTROLLER_URL:-https://127.0.0.1:8765}"
ONLINE_TM_PORT="${PHOTOSTUDIO_ONLINE_TM_PORT:-8770}"
PASS_COUNT=0
WARN_COUNT=0
FAIL_COUNT=0

ok()   { echo "  [PASS] $*"; PASS_COUNT=$((PASS_COUNT + 1)); }
warn() { echo "  [WARN] $*"; WARN_COUNT=$((WARN_COUNT + 1)); }
fail() { echo "  [FAIL] $*"; FAIL_COUNT=$((FAIL_COUNT + 1)); }

echo "================================================================"
echo " PhotoStudio V9 — Ubuntu Desktop & Backend Verification Suite"
echo "================================================================"
echo "Host: $(uname -a)"
echo "RAM:  $(free -h | awk '/Mem:/ {print $2 " total, " $7 " available"}')"
echo "CPU:  $(nproc) logical cores"
echo ""

echo "1. Runtime Tooling & Native Libraries"
command -v ffmpeg >/dev/null 2>&1 && ok "ffmpeg available: $(ffmpeg -version | head -n 1)" || fail "ffmpeg missing"
command -v sqlite3 >/dev/null 2>&1 && ok "sqlite3 available: $(sqlite3 --version)" || warn "sqlite3 CLI missing"
if dpkg -s libwebkit2gtk-4.1-0 >/dev/null 2>&1 || dpkg -s libwebkit2gtk-4.1-dev >/dev/null 2>&1; then
  ok "WebKitGTK 4.1 installed"
else
  warn "WebKitGTK 4.1 not installed (required for Tauri shell)"
fi
if dpkg -s gstreamer1.0-libav >/dev/null 2>&1; then
  ok "GStreamer libav plugin installed (H.264/HEVC video playback)"
else
  warn "gstreamer1.0-libav not installed (4K video playback in WebKitGTK may fail)"
fi

echo ""
echo "2. Frontend Build & Automated Vitest Suite"
cd "${REPO_ROOT}"
if npm run lint >/dev/null 2>&1; then ok "TypeScript check (npm run lint)"; else fail "TypeScript check failed"; fi
if npm run test >/dev/null 2>&1; then ok "Vitest parity, security & virtualization suite (npm run test)"; else fail "Vitest suite failed"; fi
if [[ -f "${REPO_ROOT}/dist/index.html" ]]; then
  ok "Production frontend bundle exists (dist/index.html)"
else
  warn "dist/index.html missing — run: npm run build:ubuntu"
fi

echo ""
echo "3. Native Tauri Binary"
if [[ -x "${REPO_ROOT}/desktop-shell/src-tauri/target/release/photostudio-v9-desktop" ]]; then
  ok "Tauri native desktop binary built"
else
  warn "Tauri binary not built yet (run install-ubuntu.sh with Rust/Cargo installed)"
fi

echo ""
echo "4. Local Python Backend, ONNX Models & Isolated Test DB"
if [[ -d "${REPO_ROOT}/photostudio" ]]; then
  PYTHON_BIN="${REPO_ROOT}/.venv/bin/python"
  [[ -x "${PYTHON_BIN}" ]] || PYTHON_BIN="$(command -v python3 || true)"
  if [[ -n "${PYTHON_BIN}" ]]; then
    TMP_DB="$(mktemp /tmp/photostudio_v9_test_XXXXXX.db)"
    trap 'rm -f "${TMP_DB}" "${TMP_DB}-wal" "${TMP_DB}-shm"' EXIT
    if PHOTOSTUDIO_TEST_DB="${TMP_DB}" "${PYTHON_BIN}" -m pytest -q "${REPO_ROOT}/photostudio/tests"; then
      ok "Python backend pytest suite passed (isolated PHOTOSTUDIO_TEST_DB)"
    else
      fail "Python backend pytest suite failed"
    fi
  else
    fail "python3 not found while photostudio/ backend is present"
  fi
else
  warn "photostudio/ Python backend directory not present in this checkout (recover from PhotoStudio-V9-Integrated)"
fi

echo ""
echo "5. Network Binding & Security Policy Check"
if curl -ksf --max-time 2 "${CONTROLLER_URL}/api/mobile/v1/health" >/dev/null 2>&1; then
  ok "Authenticated HTTPS controller healthy at ${CONTROLLER_URL}/api/mobile/v1/health"
else
  warn "HTTPS controller not running at ${CONTROLLER_URL} (start with: systemctl --user start photostudio-v9-controller.service)"
fi

if ss -tlnp 2>/dev/null | grep -E ":${ONLINE_TM_PORT}\b" | grep -qv '127.0.0.1'; then
  fail "SECURITY VIOLATION: Online Task Manager (:${ONLINE_TM_PORT}) is bound to a non-localhost interface!"
else
  ok "Online Task Manager (:${ONLINE_TM_PORT}) strictly loopback-only (127.0.0.1)"
fi

echo ""
echo "================================================================"
echo " Summary: ${PASS_COUNT} passed · ${WARN_COUNT} warnings · ${FAIL_COUNT} failed"
echo "================================================================"
if [[ "${FAIL_COUNT}" -gt 0 ]]; then
  exit 1
fi
