#!/usr/bin/env bash
set -euo pipefail

# PhotoStudio V9 — Idempotent, Side-by-Side Safe Ubuntu 22.04 / 24.04 Desktop Installer
# Target hardware: Intel Core i3-10100 (4C/8T), 8 GB RAM, Intel UHD iGPU
# Safety guarantees:
#   - Never overwrites PhotoStudio V7 or archived V8 installations.
#   - Never modifies or deletes user media, albums, vault files, or production SQLite databases.
#   - Supports --isolated mode (separate data dir & non-conflicting ports 8767/8772) for risk-free V9 testing.
#   - Controller HTTPS listens on LAN/Tailscale (0.0.0.0) with TLS+device auth so Android RC2 & Windows workers connect.
#   - Online Task Manager remains STRICTLY loopback-only (127.0.0.1) behind private Tailscale Serve.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"
TAURI_DIR="${REPO_ROOT}/desktop-shell/src-tauri"
INSTALL_BIN_DIR="${HOME}/.local/bin"
DESKTOP_APPS_DIR="${HOME}/.local/share/applications"
ICONS_DIR="${HOME}/.local/share/icons/hicolor/scalable/apps"
SYSTEMD_USER_DIR="${HOME}/.config/systemd/user"

SKIP_APT=0
SKIP_TAURI=0
INSTALL_SYSTEMD=1
ISOLATED=0
CONTROLLER_HOST="0.0.0.0"
CONTROLLER_PORT="8765"
ONLINE_TM_PORT="8770"
SERVICE_NAME="photostudio-v9-controller.service"
DATA_DIR="${HOME}/.local/share/photostudio-v9"

usage() {
  cat <<EOF
Usage: $(basename "$0") [options]
  --isolated             Install side-by-side isolated V9 test instance (ports 8767/8772, separate data dir)
  --controller-host IP   Bind address for authenticated HTTPS controller (default: 0.0.0.0 for LAN/Tailscale)
  --controller-port NUM  HTTPS controller port (default: 8765, or 8767 with --isolated)
  --skip-apt             Skip apt system dependency installation (no sudo required)
  --skip-tauri           Skip Cargo/Tauri native binary build (build web bundle + launcher only)
  --no-systemd           Do not install user systemd service
  -h, --help             Show this help message
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --isolated)
      ISOLATED=1
      CONTROLLER_PORT="8767"
      ONLINE_TM_PORT="8772"
      DATA_DIR="${HOME}/.local/share/photostudio-v9-isolated"
      shift
      ;;
    --controller-host)
      CONTROLLER_HOST="$2"
      shift 2
      ;;
    --controller-port)
      CONTROLLER_PORT="$2"
      shift 2
      ;;
    --skip-apt) SKIP_APT=1; shift ;;
    --skip-tauri) SKIP_TAURI=1; shift ;;
    --no-systemd) INSTALL_SYSTEMD=0; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown option: $1" >&2; usage; exit 1 ;;
  esac
done

# Reject running the whole script as root so user files stay owned by the user
if [[ "${EUID}" -eq 0 ]]; then
  echo "ERROR: Do not run install-ubuntu.sh as root. Run as your regular Ubuntu user (sudo is invoked only for apt if needed)." >&2
  exit 1
fi

echo "==> PhotoStudio V9 Ubuntu Desktop Setup"
echo "    Repository:       ${REPO_ROOT}"
echo "    Mode:             $([[ "${ISOLATED}" -eq 1 ]] && echo 'ISOLATED V9 SANDBOX (safe alongside V7)' || echo 'STANDARD V9')"
echo "    Controller Bind:  ${CONTROLLER_HOST}:${CONTROLLER_PORT} (TLS + Device Auth)"
echo "    Online TM Bind:   127.0.0.1:${ONLINE_TM_PORT} (Loopback-only behind Tailscale Serve)"
echo "    V9 Data Dir:      ${DATA_DIR}"

if [[ "${SKIP_APT}" -eq 0 ]]; then
  if command -v apt-get >/dev/null 2>&1; then
    echo "==> Installing Ubuntu desktop & media runtime packages (WebKitGTK, GStreamer, FFmpeg)..."
    sudo apt-get update -y
    sudo apt-get install -y \
      build-essential \
      curl \
      wget \
      pkg-config \
      libssl-dev \
      libgtk-3-dev \
      libayatana-appindicator3-dev \
      librsvg2-dev \
      libwebkit2gtk-4.1-dev \
      gstreamer1.0-plugins-base \
      gstreamer1.0-plugins-good \
      gstreamer1.0-plugins-bad \
      gstreamer1.0-libav \
      ffmpeg \
      sqlite3
  else
    echo "WARN: apt-get not found; skipping system package installation."
  fi
fi

echo "==> Checking Node.js & npm..."
if ! command -v node >/dev/null 2>&1 || ! command -v npm >/dev/null 2>&1; then
  echo "ERROR: Node.js 20+ and npm are required to build the PhotoStudio V9 frontend." >&2
  exit 1
fi

echo "==> Installing frontend dependencies & building Ubuntu Native bundle (VITE_RUNTIME_MODE=native)..."
cd "${REPO_ROOT}"
npm ci --no-audit --no-fund || npm install --no-audit --no-fund
npm run lint
npm run test
VITE_RUNTIME_MODE=native VITE_API_BASE_URL="https://127.0.0.1:${CONTROLLER_PORT}" npm run build

TAURI_BIN=""
if [[ "${SKIP_TAURI}" -eq 0 ]]; then
  if command -v cargo >/dev/null 2>&1; then
    echo "==> Building Tauri v2 native desktop shell..."
    cd "${TAURI_DIR}"
    cargo build --release
    if [[ -x "${TAURI_DIR}/target/release/photostudio-v9-desktop" ]]; then
      TAURI_BIN="${TAURI_DIR}/target/release/photostudio-v9-desktop"
    fi
  else
    echo "WARN: Rust/Cargo not installed. Install rustup (https://rustup.rs) and re-run to compile the Tauri binary."
    echo "      Launcher will still be installed with PySide6 fallback support."
  fi
fi

echo "==> Installing user-scoped launcher, icon, and Freedesktop .desktop entry..."
mkdir -p "${INSTALL_BIN_DIR}" "${DESKTOP_APPS_DIR}" "${ICONS_DIR}" "${DATA_DIR}"
chmod 0700 "${DATA_DIR}"

cp "${SCRIPT_DIR}/photostudio-v9.svg" "${ICONS_DIR}/photostudio-v9.svg"
install -m 0755 "${SCRIPT_DIR}/launch-ubuntu.sh" "${INSTALL_BIN_DIR}/photostudio-v9"
if [[ "${ISOLATED}" -eq 1 ]]; then
  cat > "${INSTALL_BIN_DIR}/photostudio-v9" <<EOF
#!/usr/bin/env bash
set -euo pipefail
export PHOTOSTUDIO_DATA_DIR="${DATA_DIR}"
export PHOTOSTUDIO_DRIVE="\${PHOTOSTUDIO_DRIVE:-/run/media/akhilesh/AKHILESH/m51}"
export PHOTOSTUDIO_LEGACY_THUMB_DIR="\${PHOTOSTUDIO_LEGACY_THUMB_DIR:-/run/media/akhilesh/AKHILESH/m51/PhotoStudio/thumbnails}"
export PHOTOSTUDIO_SAFE_PREVIEW_MODE="\${PHOTOSTUDIO_SAFE_PREVIEW_MODE:-1}"
export PHOTOSTUDIO_CONTROLLER_HOST="\${PHOTOSTUDIO_CONTROLLER_HOST:-${CONTROLLER_HOST}}"
export PHOTOSTUDIO_CONTROLLER_PORT="${CONTROLLER_PORT}"
export PHOTOSTUDIO_ONLINE_TM_PORT="${ONLINE_TM_PORT}"
export PHOTOSTUDIO_REPO_ROOT="${REPO_ROOT}"
exec "${SCRIPT_DIR}/launch-ubuntu.sh" "\$@"
EOF
  chmod 0755 "${INSTALL_BIN_DIR}/photostudio-v9"
fi

sed "s|__LAUNCH_BIN__|${INSTALL_BIN_DIR}/photostudio-v9|g" \
  "${SCRIPT_DIR}/photostudio-v9.desktop" > "${DESKTOP_APPS_DIR}/photostudio-v9.desktop"
chmod 0644 "${DESKTOP_APPS_DIR}/photostudio-v9.desktop"

if command -v update-desktop-database >/dev/null 2>&1; then
  update-desktop-database "${DESKTOP_APPS_DIR}" || true
fi

if [[ "${INSTALL_SYSTEMD}" -eq 1 ]] && command -v systemctl >/dev/null 2>&1; then
  PYTHON_BIN="$(command -v python3 || echo /usr/bin/python3)"
  if [[ -x "${REPO_ROOT}/.venv/bin/python" ]]; then
    PYTHON_BIN="${REPO_ROOT}/.venv/bin/python"
  fi
  mkdir -p "${SYSTEMD_USER_DIR}"
  sed \
    -e "s|__REPO_DIR__|${REPO_ROOT}|g" \
    -e "s|__PYTHON_BIN__|${PYTHON_BIN}|g" \
    -e "s|__CONTROLLER_HOST__|${CONTROLLER_HOST}|g" \
    -e "s|__CONTROLLER_PORT__|${CONTROLLER_PORT}|g" \
    -e "s|__ONLINE_TM_PORT__|${ONLINE_TM_PORT}|g" \
    -e "s|__DATA_DIR__|${DATA_DIR}|g" \
    "${SCRIPT_DIR}/photostudio-controller.service" > "${SYSTEMD_USER_DIR}/${SERVICE_NAME}"
  chmod 0644 "${SYSTEMD_USER_DIR}/${SERVICE_NAME}"
  systemctl --user daemon-reload || true
  echo "    Installed user systemd service: ${SYSTEMD_USER_DIR}/${SERVICE_NAME}"
  echo "    (Service is NOT auto-started to avoid colliding with an active V7 controller.)"
  echo "    Start when ready: systemctl --user enable --now ${SERVICE_NAME}"
fi

echo ""
echo "==> PhotoStudio V9 Ubuntu Desktop installation complete."
echo "    Launcher:  ${INSTALL_BIN_DIR}/photostudio-v9"
echo "    Menu item: ${DESKTOP_APPS_DIR}/photostudio-v9.desktop"
if [[ -n "${TAURI_BIN}" ]]; then
  echo "    Tauri bin: ${TAURI_BIN}"
fi
echo "    Verify:    ${SCRIPT_DIR}/verify-ubuntu-stack.sh"
