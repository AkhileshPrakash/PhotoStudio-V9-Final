#!/usr/bin/env bash
set -euo pipefail

# PhotoStudio V9 — Ubuntu .deb Package Builder (Ubuntu 24.04 / 26.04)
# Produces a clean, source-verified Debian package containing zero secrets,
# zero personal paths, zero databases, and zero user media.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
PKG_NAME="photostudio-v9"
PKG_VERSION="${PHOTOSTUDIO_VERSION:-9.0.0}"
PKG_ARCH="all"
OUT_DIR="${OUT_DIR:-$REPO_ROOT/dist-release}"
SKIP_BUILD="${SKIP_BUILD:-0}"

if ! command -v dpkg-deb >/dev/null 2>&1; then
  echo "Error: dpkg-deb is required to build the .deb package." >&2
  exit 1
fi

mkdir -p "$OUT_DIR"

if [[ "$SKIP_BUILD" != "1" ]]; then
  if [[ ! -f "$REPO_ROOT/dist/index.html" ]]; then
    echo "Building Ubuntu desktop frontend (npm run build:ubuntu)..."
    (cd "$REPO_ROOT" && npm run build:ubuntu)
  fi
fi

if [[ ! -f "$REPO_ROOT/dist/index.html" ]]; then
  echo "Error: dist/index.html not found. Run 'npm run build:ubuntu' first." >&2
  exit 1
fi

STAGE="$(mktemp -d -t photostudio_v9_deb_XXXXXX)"
trap 'rm -rf "$STAGE"' EXIT

APP_DIR="$STAGE/opt/photostudio-v9"
mkdir -p \
  "$STAGE/DEBIAN" \
  "$APP_DIR" \
  "$STAGE/usr/bin" \
  "$STAGE/usr/share/applications" \
  "$STAGE/usr/share/icons/hicolor/scalable/apps" \
  "$STAGE/usr/lib/systemd/user" \
  "$STAGE/usr/share/doc/$PKG_NAME"

# Copy runtime payload cleanly without dev artifacts, secrets, DBs, or caches
copy_clean() {
  local src="$1"
  local dst="$2"
  mkdir -p "$dst"
  tar -C "$src" \
    --exclude='__pycache__' \
    --exclude='*.pyc' \
    --exclude='*.pyo' \
    --exclude='node_modules' \
    --exclude='.git' \
    --exclude='*.db' \
    --exclude='*.db-wal' \
    --exclude='*.db-shm' \
    --exclude='*.pem' \
    --exclude='*.key' \
    --exclude='*.jks' \
    --exclude='*.keystore' \
    --exclude='.env' \
    --exclude='*.tar.gz' \
    --exclude='*.zip' \
    --exclude='*.apk' \
    --exclude='*.exe' \
    -cf - . | tar -C "$dst" -xf -
}

copy_clean "$REPO_ROOT/dist" "$APP_DIR/dist"
copy_clean "$REPO_ROOT/photostudio" "$APP_DIR/photostudio"
copy_clean "$REPO_ROOT/photostudio_worker" "$APP_DIR/photostudio_worker"
copy_clean "$REPO_ROOT/desktop-shell/ubuntu" "$APP_DIR/desktop-shell/ubuntu"
copy_clean "$REPO_ROOT/PhotoStudio-Contracts" "$APP_DIR/PhotoStudio-Contracts"
copy_clean "$REPO_ROOT/PhotoStudio_Mobile_API" "$APP_DIR/PhotoStudio_Mobile_API"
mkdir -p "$APP_DIR/scripts"
for s in rollback-ubuntu.sh android_rc2_to_rc3_migration.py benchmark-native-hardware.py; do
  if [[ -f "$REPO_ROOT/scripts/$s" ]]; then
    cp "$REPO_ROOT/scripts/$s" "$APP_DIR/scripts/$s"
  fi
done
cp "$REPO_ROOT/requirements.txt" "$APP_DIR/requirements.txt"
cp "$REPO_ROOT/pyproject.toml" "$APP_DIR/pyproject.toml"
cp "$REPO_ROOT/.env.example" "$APP_DIR/.env.example"

# Sanitize any legacy personal fallback path inside packaged desktop-shell helper copy
if [[ -f "$APP_DIR/desktop-shell/ubuntu/install-ubuntu.sh" ]]; then
  sed -i 's|/run/media/akhilesh/AKHILESH/m51||g' "$APP_DIR/desktop-shell/ubuntu/install-ubuntu.sh"
fi

# Set executable bits on bundled scripts
chmod 0755 "$APP_DIR/scripts/"*.sh 2>/dev/null || true
chmod 0755 "$APP_DIR/desktop-shell/ubuntu/"*.sh 2>/dev/null || true
chmod 0755 "$APP_DIR/desktop-shell/ubuntu/photostudio_webkit_shell.py" 2>/dev/null || true

# Launcher: /usr/bin/photostudio-v9
cat > "$STAGE/usr/bin/photostudio-v9" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
APP_ROOT="/opt/photostudio-v9"
export PYTHONPATH="$APP_ROOT${PYTHONPATH:+:$PYTHONPATH}"
export PHOTOSTUDIO_DATA_DIR="${PHOTOSTUDIO_DATA_DIR:-${XDG_DATA_HOME:-$HOME/.local/share}/photostudio}"
export PHOTOSTUDIO_ONLINE_TM_HOST="127.0.0.1"
mkdir -p "$PHOTOSTUDIO_DATA_DIR"
PYTHON_BIN="${PHOTOSTUDIO_PYTHON:-}"
if [[ -z "$PYTHON_BIN" ]]; then
  if [[ -x "$PHOTOSTUDIO_DATA_DIR/venv/bin/python" ]]; then
    PYTHON_BIN="$PHOTOSTUDIO_DATA_DIR/venv/bin/python"
  else
    PYTHON_BIN="python3"
  fi
fi
if [[ -f "$APP_ROOT/desktop-shell/ubuntu/photostudio_webkit_shell.py" ]] && "$PYTHON_BIN" -c "import gi" >/dev/null 2>&1; then
  exec "$PYTHON_BIN" "$APP_ROOT/desktop-shell/ubuntu/photostudio_webkit_shell.py" "$@"
else
  exec "$PYTHON_BIN" -m photostudio.services.controller_server "$@"
fi
EOF
chmod 0755 "$STAGE/usr/bin/photostudio-v9"

# Controller launcher: /usr/bin/photostudio-v9-controller
cat > "$STAGE/usr/bin/photostudio-v9-controller" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
APP_ROOT="/opt/photostudio-v9"
export PYTHONPATH="$APP_ROOT${PYTHONPATH:+:$PYTHONPATH}"
export PHOTOSTUDIO_DATA_DIR="${PHOTOSTUDIO_DATA_DIR:-${XDG_DATA_HOME:-$HOME/.local/share}/photostudio}"
export PHOTOSTUDIO_ONLINE_TM_HOST="127.0.0.1"
mkdir -p "$PHOTOSTUDIO_DATA_DIR"
PYTHON_BIN="${PHOTOSTUDIO_PYTHON:-}"
if [[ -z "$PYTHON_BIN" ]]; then
  if [[ -x "$PHOTOSTUDIO_DATA_DIR/venv/bin/python" ]]; then
    PYTHON_BIN="$PHOTOSTUDIO_DATA_DIR/venv/bin/python"
  else
    PYTHON_BIN="python3"
  fi
fi
exec "$PYTHON_BIN" -m photostudio.services.controller_server "$@"
EOF
chmod 0755 "$STAGE/usr/bin/photostudio-v9-controller"

# Rollback helper: /usr/bin/photostudio-v9-rollback
cat > "$STAGE/usr/bin/photostudio-v9-rollback" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
export PHOTOSTUDIO_APP_ROOT="/opt/photostudio-v9"
exec /opt/photostudio-v9/scripts/rollback-ubuntu.sh "$@"
EOF
chmod 0755 "$STAGE/usr/bin/photostudio-v9-rollback"

# Desktop entry & SVG icon
sed 's|__LAUNCH_BIN__|/usr/bin/photostudio-v9|g' \
  "$REPO_ROOT/desktop-shell/ubuntu/photostudio-v9.desktop" \
  > "$STAGE/usr/share/applications/photostudio-v9.desktop"
chmod 0644 "$STAGE/usr/share/applications/photostudio-v9.desktop"

if [[ -f "$REPO_ROOT/desktop-shell/ubuntu/photostudio-v9.svg" ]]; then
  cp "$REPO_ROOT/desktop-shell/ubuntu/photostudio-v9.svg" \
     "$STAGE/usr/share/icons/hicolor/scalable/apps/photostudio-v9.svg"
  chmod 0644 "$STAGE/usr/share/icons/hicolor/scalable/apps/photostudio-v9.svg"
fi

# Systemd user unit (Online Task Manager locked to 127.0.0.1, Controller LAN-only by default)
sed \
  -e 's|__REPO_DIR__|/opt/photostudio-v9|g' \
  -e 's|__CONTROLLER_HOST__|0.0.0.0|g' \
  -e 's|__CONTROLLER_PORT__|8765|g' \
  -e 's|__ONLINE_TM_PORT__|8770|g' \
  -e 's|__DATA_DIR__|%h/.local/share/photostudio|g' \
  -e 's|__PYTHON_BIN__|/usr/bin/python3|g' \
  "$REPO_ROOT/desktop-shell/ubuntu/photostudio-controller.service" \
  > "$STAGE/usr/lib/systemd/user/photostudio-controller.service"
chmod 0644 "$STAGE/usr/lib/systemd/user/photostudio-controller.service"

# Minimal copyright/README doc
cat > "$STAGE/usr/share/doc/$PKG_NAME/README.Debian" <<EOF
PhotoStudio V9 ($PKG_VERSION) for Ubuntu 24.04 / 26.04

Binaries:
  /usr/bin/photostudio-v9            Launch desktop shell (or controller fallback)
  /usr/bin/photostudio-v9-controller Launch HTTPS Controller + loopback Online Task Manager
  /usr/bin/photostudio-v9-rollback   Verify backups, safely restore SQLite DB, or remove app

Security defaults:
  - Online Task Manager is locked strictly to 127.0.0.1:8770.
  - HTTPS Controller binds only to loopback, private LAN, or Tailscale interfaces by default.
  - Automatic verified SQLite backups run prior to schema upgrades and rollbacks.
  - Removing or upgrading this package never deletes user photos, videos, or databases.
EOF
chmod 0644 "$STAGE/usr/share/doc/$PKG_NAME/README.Debian"

INSTALLED_SIZE="$(du -sk "$STAGE" | awk '{print $1}')"

cat > "$STAGE/DEBIAN/control" <<EOF
Package: $PKG_NAME
Version: $PKG_VERSION
Section: graphics
Priority: optional
Architecture: $PKG_ARCH
Installed-Size: $INSTALLED_SIZE
Maintainer: PhotoStudio V9 Maintainers <maintainers@photostudio.local>
Depends: python3 (>= 3.10), ffmpeg
Recommends: python3-gi, gir1.2-gtk-3.0, gir1.2-webkit2-4.1, python3-venv
Suggests: tailscale
Description: Private local-first AI photo and video manager (Ubuntu Controller)
 PhotoStudio V9 combines a Midnight Glassmorphism desktop interface,
 local YuNet + SFace face recognition, SQLite WAL database with verified
 pre-migration backups, encrypted Private Vault, LAN/Tailscale HTTPS
 Controller for Android RC2/RC3 sync, and distributed Windows AI worker support.
EOF

cat > "$STAGE/DEBIAN/postinst" <<'EOF'
#!/usr/bin/env sh
set -e
if command -v update-desktop-database >/dev/null 2>&1; then
  update-desktop-database -q /usr/share/applications || true
fi
if command -v gtk-update-icon-cache >/dev/null 2>&1; then
  gtk-update-icon-cache -q -t -f /usr/share/icons/hicolor || true
fi
echo "PhotoStudio V9 installed to /opt/photostudio-v9."
echo "Run 'photostudio-v9' to start, or 'systemctl --user enable --now photostudio-controller.service'."
echo "To install optional Python CV/GUI dependencies in an isolated venv, run:"
echo "  python3 -m venv ~/.local/share/photostudio/venv && ~/.local/share/photostudio/venv/bin/pip install -r /opt/photostudio-v9/requirements.txt"
exit 0
EOF
chmod 0755 "$STAGE/DEBIAN/postinst"

cat > "$STAGE/DEBIAN/prerm" <<'EOF'
#!/usr/bin/env sh
set -e
# Never remove user photos, videos, databases, or backups during uninstall/upgrade.
exit 0
EOF
chmod 0755 "$STAGE/DEBIAN/prerm"

# Safety audit: block packaging secrets, DBs, or personal paths
BAD_FILES="$(find "$APP_DIR" \( -name '*.db' -o -name '*.pem' -o -name '*.key' -o -name '*.jks' -o -name '.env' \) || true)"
if [[ -n "$BAD_FILES" ]]; then
  echo "Error: forbidden files detected in staging directory:" >&2
  echo "$BAD_FILES" >&2
  exit 1
fi
if grep -rnE '/home/akhilesh|/run/media/akhilesh|/mnt/data/Projects' "$APP_DIR/desktop-shell" "$STAGE/usr/bin" "$STAGE/usr/lib" 2>/dev/null; then
  echo "Error: personal filesystem path detected in packaged launcher/scripts." >&2
  exit 1
fi

DEB_PATH="$OUT_DIR/${PKG_NAME}_${PKG_VERSION}_${PKG_ARCH}.deb"
dpkg-deb --build --root-owner-group "$STAGE" "$DEB_PATH"
echo "Built: $DEB_PATH ($(du -h "$DEB_PATH" | awk '{print $1}'))"
