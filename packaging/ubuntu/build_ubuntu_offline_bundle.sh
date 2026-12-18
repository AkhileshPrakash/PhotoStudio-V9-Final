#!/usr/bin/env bash
set -euo pipefail

# Build a distro-matched Ubuntu offline installer bundle on the target Ubuntu release (22.04, 24.04, or 26.04 x64).
ROLE="${1:?Usage: $0 <controller|worker> <deb_path> <out_dir>}"
DEB_PATH="${2:?Usage: $0 <controller|worker> <deb_path> <out_dir>}"
OUT_DIR="${3:?Usage: $0 <controller|worker> <deb_path> <out_dir>}"

if [[ ! -f /etc/os-release ]]; then
  echo "ERROR: /etc/os-release not found." >&2
  exit 1
fi
# shellcheck disable=SC1091
source /etc/os-release
PY_MM="$(python3 -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')"

mkdir -p "${OUT_DIR}/apt-packages" "${OUT_DIR}/wheels"
cp "${DEB_PATH}" "${OUT_DIR}/"
DEB_NAME="$(basename "${DEB_PATH}")"

echo "Downloading Ubuntu ${VERSION_ID} (${VERSION_CODENAME}) apt packages..."
(
  cd "${OUT_DIR}/apt-packages"
  apt-get download \
    gir1.2-webkit2-4.1 \
    python3-gi \
    python3-tk \
    python3-opencv \
    python3-pil \
    python3-venv \
    python3-pip \
    zenity || true
)

echo "Downloading Python ${PY_MM} wheels..."
python3 -m pip download \
  --dest "${OUT_DIR}/wheels" \
  "cryptography==50.0.2" \
  "pillow-heif==1.3.0" \
  "Pillow>=10.2.0,<14.0.0" \
  "numpy>=1.26.0,<3.0.0" \
  "psutil==7.1.0" \
  "onnxruntime>=1.17.0,<2.0.0" \
  "qrcode==8.2" \
  pip setuptools wheel

cat > "${OUT_DIR}/UBUNTU-${VERSION_ID}-MANIFEST.json" <<EOF
{
  "role": "${ROLE}",
  "target_os": "Ubuntu ${VERSION_ID} (${VERSION_CODENAME}) x86_64",
  "target_python": "${PY_MM}",
  "deb_package": "${DEB_NAME}",
  "apt_packages_count": $(ls -1 "${OUT_DIR}/apt-packages"/*.deb 2>/dev/null | wc -l),
  "wheels_count": $(ls -1 "${OUT_DIR}/wheels"/*.whl 2>/dev/null | wc -l)
}
EOF

cat > "${OUT_DIR}/install-offline.sh" <<EOF
#!/usr/bin/env bash
set -euo pipefail

EXPECTED_ID="${VERSION_ID}"
EXPECTED_CODENAME="${VERSION_CODENAME}"
EXPECTED_PY="${PY_MM}"
SCRIPT_DIR="\$(cd "\$(dirname "\${BASH_SOURCE[0]}")" && pwd)"
MODE="\${1:-system}"

show_err() {
  echo "ERROR: \$1" >&2
  if command -v zenity >/dev/null 2>&1 && [[ -n "\${DISPLAY:-}\${WAYLAND_DISPLAY:-}" ]]; then
    zenity --error --title="PhotoStudio V9 RC3 Installer" --text="\$1" 2>/dev/null || true
  fi
}

if [[ ! -f /etc/os-release ]]; then
  show_err "Cannot detect OS (/etc/os-release missing). Refusing installation."
  exit 1
fi
# shellcheck disable=SC1091
source /etc/os-release
HOST_PY="\$(python3 -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")' 2>/dev/null || echo unknown)"

if [[ "\${ID:-}" != "ubuntu" || "\${VERSION_ID:-}" != "\${EXPECTED_ID}" ]]; then
  show_err "Incompatible OS: this offline bundle is built specifically for Ubuntu \${EXPECTED_ID} (\${EXPECTED_CODENAME}) x86_64. Detected: \${PRETTY_NAME:-unknown}. Please select the matching Ubuntu \${VERSION_ID:-?} installer from START-HERE.html."
  exit 2
fi

if [[ "\${HOST_PY}" != "\${EXPECTED_PY}" ]]; then
  show_err "Incompatible Python ABI: this offline bundle requires Python \${EXPECTED_PY}, but python3 is \${HOST_PY}."
  exit 2
fi

if ! ls "\${SCRIPT_DIR}/apt-packages/"*.deb >/dev/null 2>&1; then
  show_err "Offline apt-packages/*.deb directory is empty. Download or build the complete Ubuntu \${EXPECTED_ID} offline bundle from the native CI artifact before running offline install."
  exit 3
fi

if [[ "\${MODE}" == "--user" ]]; then
  INSTALL_ROOT="\${HOME}/.local/opt/photostudio-v9-rc3-${ROLE}"
  mkdir -p "\${INSTALL_ROOT}"
  dpkg-deb -x "\${SCRIPT_DIR}/${DEB_NAME}" "\${INSTALL_ROOT}/deb_root"
  python3 -m venv --system-site-packages "\${INSTALL_ROOT}/venv"
  "\${INSTALL_ROOT}/venv/bin/python" -m pip install --no-index --find-links="\${SCRIPT_DIR}/wheels" \
    cryptography==50.0.2 pillow-heif==1.3.0 psutil==7.1.0 qrcode==8.2 Pillow numpy onnxruntime
  echo "Rootless offline installation complete at \${INSTALL_ROOT}"
else
  sudo dpkg -i "\${SCRIPT_DIR}/apt-packages/"*.deb || true
  sudo dpkg -i "\${SCRIPT_DIR}/${DEB_NAME}"
  APP_OPT="/opt/photostudio-v9-rc3"
  [[ "${ROLE}" == "worker" ]] && APP_OPT="/opt/photostudio-worker-rc3"
  sudo python3 -m venv --system-site-packages "\${APP_OPT}/venv"
  sudo "\${APP_OPT}/venv/bin/python" -m pip install --no-index --find-links="\${SCRIPT_DIR}/wheels" \
    cryptography==50.0.2 pillow-heif==1.3.0 psutil==7.1.0 qrcode==8.2 Pillow numpy onnxruntime
  echo "System offline installation complete for Ubuntu \${EXPECTED_ID}!"
fi
EOF
chmod +x "${OUT_DIR}/install-offline.sh"
