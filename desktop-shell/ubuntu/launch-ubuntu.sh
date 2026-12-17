#!/usr/bin/env bash
set -euo pipefail

# PhotoStudio V9 — Ubuntu Desktop Safe Launcher
# Verifies external drive mount safely (never creates an empty DB), checks local controller health,
# and launches the native Tauri shell (or PySide6 fallback via PHOTOSTUDIO_USE_PYSIDE6=1).

SCRIPT_PATH="$(readlink -f "${BASH_SOURCE[0]}")"
SCRIPT_DIR="$(dirname "${SCRIPT_PATH}")"

if [[ -f "${SCRIPT_DIR}/../../package.json" ]]; then
  REPO_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"
elif [[ -n "${PHOTOSTUDIO_REPO_ROOT:-}" ]]; then
  REPO_ROOT="${PHOTOSTUDIO_REPO_ROOT}"
else
  REPO_ROOT="${HOME}/PhotoStudio"
fi

MEDIA_ROOT="${PHOTOSTUDIO_MEDIA_ROOT:-}"
CONTROLLER_PROBE_HOST="${PHOTOSTUDIO_CONTROLLER_PROBE_HOST:-127.0.0.1}"
CONTROLLER_PORT="${PHOTOSTUDIO_CONTROLLER_PORT:-8765}"
SERVICE_NAME="${PHOTOSTUDIO_SERVICE_NAME:-photostudio-v9-controller.service}"
TAURI_BIN="${REPO_ROOT}/desktop-shell/src-tauri/target/release/photostudio-v9-desktop"

# External Drive Offline Guard: warn if configured /media or /mnt path is not mounted
if [[ -n "${MEDIA_ROOT}" && ( "${MEDIA_ROOT}" == /media/* || "${MEDIA_ROOT}" == /mnt/* ) ]]; then
  if ! grep -Fq " $(dirname "${MEDIA_ROOT}") " /proc/mounts 2>/dev/null && [[ ! -d "${MEDIA_ROOT}" ]]; then
    echo "WARN: External drive path '${MEDIA_ROOT}' is not mounted."
    echo "      Launching with Offline Guard active (no empty database will be created)."
  fi
fi

# Start user systemd V9 controller service if installed and port is not listening yet
if ! (echo >"/dev/tcp/${CONTROLLER_PROBE_HOST}/${CONTROLLER_PORT}") >/dev/null 2>&1; then
  if command -v systemctl >/dev/null 2>&1 && systemctl --user list-unit-files "${SERVICE_NAME}" >/dev/null 2>&1; then
    echo "==> Starting ${SERVICE_NAME}..."
    systemctl --user start "${SERVICE_NAME}" || true
    sleep 1
  fi
fi

# Launch native Tauri desktop binary if built
if [[ -x "${TAURI_BIN}" && "${PHOTOSTUDIO_USE_PYSIDE6:-0}" != "1" ]]; then
  exec "${TAURI_BIN}" "$@"
fi

# Launch native GTK3 + WebKitGTK 4.1 shell if frontend bundle & PyGObject WebKit2 are ready
WEBKIT_SHELL="${SCRIPT_DIR}/photostudio_webkit_shell.py"
if [[ -f "${WEBKIT_SHELL}" && -f "${REPO_ROOT}/dist/index.html" && "${PHOTOSTUDIO_USE_PYSIDE6:-0}" != "1" ]]; then
  PYTHON_BIN="${REPO_ROOT}/.venv/bin/python"
  [[ -x "${PYTHON_BIN}" ]] || PYTHON_BIN="$(command -v python3 || true)"
  if [[ -n "${PYTHON_BIN}" ]] && "${PYTHON_BIN}" -c "import gi; gi.require_version('WebKit2', '4.1')" 2>/dev/null; then
    exec "${PYTHON_BIN}" "${WEBKIT_SHELL}" --repo-root "${REPO_ROOT}" --port "${CONTROLLER_PORT}" "$@"
  fi
fi

# Fallback to native PySide6 desktop app if Python backend exists
PYTHON_BIN="${REPO_ROOT}/.venv/bin/python"
if [[ ! -x "${PYTHON_BIN}" ]]; then
  PYTHON_BIN="$(command -v python3 || true)"
fi

if [[ -n "${PYTHON_BIN}" && -f "${REPO_ROOT}/photostudio/main.py" ]]; then
  cd "${REPO_ROOT}"
  exec "${PYTHON_BIN}" -m photostudio.main "$@"
fi

echo "ERROR: Neither Tauri binary (${TAURI_BIN}) nor PySide6 backend (${REPO_ROOT}/photostudio/main.py) was found." >&2
echo "       Run desktop-shell/ubuntu/install-ubuntu.sh from the repository root." >&2
exit 1
