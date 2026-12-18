#!/bin/bash
set -euo pipefail

DRIVE="/run/media/akhilesh/AKHILESH"
if ! mountpoint -q "$DRIVE"; then
    echo "ERROR: External drive is not mounted at $DRIVE"
    exit 1
fi

DEST="$DRIVE/m51/PhotoStudioComplete"
mkdir -p "$DEST"
mkdir -p "$HOME/.local/share/applications"

# Copy package and runner
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cp -r "$SCRIPT_DIR/photostudio" "$DEST/"
cp -r "$SCRIPT_DIR/photostudio_worker" "$DEST/"
cp "$SCRIPT_DIR/run.sh" "$DEST/"
chmod +x "$DEST/run.sh"
git -C "$SCRIPT_DIR" rev-parse --short HEAD > "$DEST/BUILD_INFO" 2>/dev/null || echo "local" > "$DEST/BUILD_INFO"

# Create single file launcher for backward compatibility
cat > "$DEST/photostudio.py" << 'EOF'
#!/usr/bin/env python3
import sys
from pathlib import Path

# Add package directory to path
pkg_dir = Path(__file__).resolve().parent
if str(pkg_dir) not in sys.path:
    sys.path.insert(0, str(pkg_dir))

from photostudio.main import main

if __name__ == '__main__':
    main()
EOF
chmod +x "$DEST/photostudio.py"

# Create .desktop launcher
DESKTOP_FILE="$HOME/.local/share/applications/photostudio-local.desktop"
cat > "$DESKTOP_FILE" << EOF
[Desktop Entry]
Type=Application
Name=PhotoStudio
Comment=Native AI-Powered Photo & Video Studio for Ubuntu
Exec=$HOME/.local/bin/photostudio
Icon=multimedia-photo-viewer
Terminal=false
Categories=Graphics;Photography;Viewer;
StartupNotify=true
EOF
chmod +x "$DESKTOP_FILE"

# Ensure ~/.local/bin is created and photostudio wrapper is installed
mkdir -p "$HOME/.local/bin"
cat > "$HOME/.local/bin/photostudio" << 'EOF'
#!/bin/bash
set -euo pipefail
export QT_LOGGING_RULES="qt.multimedia.ffmpeg=false;*.debug=false"
APP_DIR="\${PHOTOSTUDIO_APP_DIR:-\$HOME/.local/share/photostudio}"
if [ -f "$APP_DIR/photostudio.py" ]; then
    exec python3 "$APP_DIR/photostudio.py" "$@"
else
    echo "Error: PhotoStudio not found at $APP_DIR" >&2
    exit 1
fi
EOF
chmod +x "$HOME/.local/bin/photostudio"

chmod +x "$DESKTOP_FILE"

echo "=== PhotoStudio Installation Successful ==="
echo "Application installed at: $DEST"
echo "Desktop launcher updated at: $DESKTOP_FILE"
echo "You can now launch PhotoStudio from the Ubuntu Applications menu or run: $DEST/run.sh"
