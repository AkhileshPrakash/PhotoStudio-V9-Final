#!/usr/bin/env bash
set -euo pipefail

# Build an isolated PhotoStudio V9 RC3 Controller AppImage (scoped to Ubuntu 22.04+ / glibc >= 2.35 x86_64).
# Requires appimagetool on PATH or via APPIMAGETOOL env var.
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
OUT_DIR="${1:-${REPO_ROOT}/dist/appimage}"
APPIMAGETOOL="${APPIMAGETOOL:-$(command -v appimagetool || true)}"

if [[ -z "${APPIMAGETOOL}" || ! -x "${APPIMAGETOOL}" ]]; then
  echo "BLOCKED: appimagetool not found. Install or provide APPIMAGETOOL=/path/to/appimagetool-x86_64.AppImage." >&2
  exit 2
fi

APPDIR="${REPO_ROOT}/build/appimage/PhotoStudio-V9-RC3.AppDir"
rm -rf "${APPDIR}"
mkdir -p "${APPDIR}/usr/bin" "${APPDIR}/opt/photostudio-v9-rc3" "${APPDIR}/usr/share/applications" "${OUT_DIR}"

cp -a "${REPO_ROOT}/photostudio" "${APPDIR}/opt/photostudio-v9-rc3/"
cp -a "${REPO_ROOT}/models" "${APPDIR}/opt/photostudio-v9-rc3/"
cp -a "${REPO_ROOT}/frontend/dist" "${APPDIR}/opt/photostudio-v9-rc3/dist"
cp -a "${REPO_ROOT}/desktop-shell" "${APPDIR}/opt/photostudio-v9-rc3/"

python3 -m venv --system-site-packages "${APPDIR}/opt/photostudio-v9-rc3/venv"
"${APPDIR}/opt/photostudio-v9-rc3/venv/bin/python" -m pip install --upgrade pip
"${APPDIR}/opt/photostudio-v9-rc3/venv/bin/python" -m pip install \
  "cryptography==50.0.2" "pillow-heif==1.3.0" "Pillow>=10.2.0,<14.0.0" \
  "numpy>=1.26.0,<3.0.0" "psutil==7.1.0" "onnxruntime>=1.17.0,<2.0.0" "qrcode==8.2"

cat > "${APPDIR}/AppRun" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
HERE="$(dirname "$(readlink -f "${0}")")"
export PATH="${HERE}/opt/photostudio-v9-rc3/venv/bin:${PATH}"
export PYTHONPATH="${HERE}/opt/photostudio-v9-rc3:${PYTHONPATH:-}"
exec "${HERE}/opt/photostudio-v9-rc3/venv/bin/python" \
  "${HERE}/opt/photostudio-v9-rc3/desktop-shell/ubuntu/photostudio_webkit_shell.py" \
  --repo-root "${HERE}/opt/photostudio-v9-rc3" "$@"
EOF
chmod +x "${APPDIR}/AppRun"

cat > "${APPDIR}/photostudio-v9-rc3.desktop" <<'EOF'
[Desktop Entry]
Type=Application
Name=PhotoStudio V9 RC3 (Acceptance Preview)
Exec=AppRun
Icon=photostudio-v9-rc3
Categories=Graphics;Photography;
Terminal=false
EOF
cp "${APPDIR}/photostudio-v9-rc3.desktop" "${APPDIR}/usr/share/applications/"

# Minimal SVG icon placeholder if PNG icon is absent
if [[ -f "${REPO_ROOT}/frontend/public/favicon.png" ]]; then
  cp "${REPO_ROOT}/frontend/public/favicon.png" "${APPDIR}/photostudio-v9-rc3.png"
else
  printf '<svg xmlns="http://www.w3.org/2000/svg" width="128" height="128"><rect width="128" height="128" rx="24" fill="#1e293b"/><text x="64" y="76" font-size="48" text-anchor="middle" fill="#38bdf8">PS</text></svg>' > "${APPDIR}/photostudio-v9-rc3.svg"
fi

source /etc/os-release || true
OUT_APPIMAGE="${OUT_DIR}/PhotoStudio-V9-RC3-Controller-ubuntu${VERSION_ID:-linux}-x86_64.AppImage"
ARCH=x86_64 "${APPIMAGETOOL}" "${APPDIR}" "${OUT_APPIMAGE}"
echo "Built AppImage: ${OUT_APPIMAGE}"
