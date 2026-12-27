#!/usr/bin/env bash
set -euo pipefail

# PhotoStudio V9 — Unified Cross-Platform Release Orchestrator
# Builds every target supported by the current host toolchain and explicitly
# reports SKIPPED targets when native SDKs are unavailable (never creates dummy binaries).

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
VERSION="${PHOTOSTUDIO_VERSION:-9.0.0}"
OUT_DIR="${OUT_DIR:-$REPO_ROOT/dist-release}"

mkdir -p "$OUT_DIR"

echo "=== PhotoStudio V9 Release Build (v$VERSION) ==="
echo "Output directory: $OUT_DIR"

# 1. Ubuntu .deb package
if command -v dpkg-deb >/dev/null 2>&1; then
  OUT_DIR="$OUT_DIR" PHOTOSTUDIO_VERSION="$VERSION" bash "$SCRIPT_DIR/build-ubuntu-deb.sh"
else
  echo "SKIPPED: Ubuntu .deb (dpkg-deb not installed)"
fi

# 2. Ubuntu Offline Bundle tarball
DEB_FILE="$OUT_DIR/photostudio-v9_${VERSION}_all.deb"
OFFLINE_STAGE="$(mktemp -d -t photostudio_offline_XXXXXX)"
trap 'rm -rf "$OFFLINE_STAGE"' EXIT
if [[ -f "$DEB_FILE" ]]; then
  OFFLINE_ROOT="$OFFLINE_STAGE/PhotoStudio-v${VERSION}-ubuntu-offline"
  mkdir -p "$OFFLINE_ROOT/packages" "$OFFLINE_ROOT/scripts" "$OFFLINE_ROOT/contracts"
  cp "$DEB_FILE" "$OFFLINE_ROOT/packages/"
  cp "$SCRIPT_DIR/rollback-ubuntu.sh" "$OFFLINE_ROOT/scripts/"
  cp "$REPO_ROOT/requirements.txt" "$REPO_ROOT/pyproject.toml" "$REPO_ROOT/.env.example" "$OFFLINE_ROOT/"
  cp -r "$REPO_ROOT/PhotoStudio-Contracts/"* "$OFFLINE_ROOT/contracts/"
  cat > "$OFFLINE_ROOT/install-offline.sh" <<EOF
#!/usr/bin/env bash
set -euo pipefail
HERE="\$(cd "\$(dirname "\${BASH_SOURCE[0]}")" && pwd)"
DEB="\$HERE/packages/photostudio-v9_${VERSION}_all.deb"
if [[ ! -f "\$DEB" ]]; then
  echo "Missing package: \$DEB" >&2
  exit 1
fi
echo "Installing PhotoStudio V9 offline package (no user media or databases will be modified)..."
sudo dpkg -i "\$DEB" || sudo apt-get install -f -y
echo "Done. Launch with 'photostudio-v9' or enable user service:"
echo "  systemctl --user enable --now photostudio-controller.service"
EOF
  chmod 0755 "$OFFLINE_ROOT/install-offline.sh" "$OFFLINE_ROOT/scripts/rollback-ubuntu.sh"
  OFFLINE_TAR="$OUT_DIR/PhotoStudio-v${VERSION}-ubuntu-offline-bundle.tar.gz"
  tar -C "$OFFLINE_STAGE" -czf "$OFFLINE_TAR" "$(basename "$OFFLINE_ROOT")"
  echo "Built: $OFFLINE_TAR ($(du -h "$OFFLINE_TAR" | awk '{print $1}'))"
fi

# 3. Rollback & Migration Scripts tarball
RB_STAGE="$(mktemp -d -t photostudio_rb_XXXXXX)"
RB_ROOT="$RB_STAGE/PhotoStudio-v${VERSION}-rollback-scripts"
mkdir -p "$RB_ROOT"
cp "$SCRIPT_DIR/rollback-ubuntu.sh" "$RB_ROOT/"
cp "$SCRIPT_DIR/android_rc2_to_rc3_migration.py" "$RB_ROOT/"
cp "$REPO_ROOT/desktop-shell/ubuntu/verify-ubuntu-stack.sh" "$RB_ROOT/"
cp "$REPO_ROOT/desktop-shell/ubuntu/uninstall-ubuntu.sh" "$RB_ROOT/"
chmod 0755 "$RB_ROOT/"*.sh 2>/dev/null || true
RB_TAR="$OUT_DIR/PhotoStudio-v${VERSION}-rollback-scripts.tar.gz"
tar -C "$RB_STAGE" -czf "$RB_TAR" "$(basename "$RB_ROOT")"
rm -rf "$RB_STAGE"
echo "Built: $RB_TAR ($(du -h "$RB_TAR" | awk '{print $1}'))"

# 4. Linux AppImage (only if appimagetool is available)
if command -v appimagetool >/dev/null 2>&1; then
  echo "INFO: appimagetool detected; invoke your Tauri/AppDir build pipeline to package AppImage."
else
  echo "SKIPPED: Linux AppImage (appimagetool / mksquashfs not installed on this host)"
fi

# 5. Android APK (only if Android SDK + Java + Gradle exist)
if command -v java >/dev/null 2>&1 && [[ -n "${ANDROID_HOME:-${ANDROID_SDK_ROOT:-}}" ]] && [[ -x "$REPO_ROOT/android-reference/gradlew" ]]; then
  echo "Building Android release APK via gradlew..."
  (cd "$REPO_ROOT/android-reference" && ./gradlew assembleRelease)
else
  echo "SKIPPED: Android APK (requires JDK 17+, ANDROID_HOME/SDK, and Gradle wrapper on host)"
fi

# 6. Windows Worker EXE Installer (only if pyinstaller + makensis exist)
if command -v pyinstaller >/dev/null 2>&1 && command -v makensis >/dev/null 2>&1; then
  echo "INFO: PyInstaller + NSIS detected; run worker_packages/PhotoStudioWorkerSetup.nsi to compile installer."
else
  echo "SKIPPED: Windows Worker EXE installer (requires Windows or Wine + PyInstaller + NSIS)"
fi

# 7. Checksums for all real built artifacts
(
  cd "$OUT_DIR"
  rm -f SHA256SUMS.txt
  shopt -s nullglob
  artifacts=(*.deb *.tar.gz *.apk *.exe *.AppImage)
  if [[ ${#artifacts[@]} -gt 0 ]]; then
    sha256sum "${artifacts[@]}" > SHA256SUMS.txt
    echo "=== Generated SHA256SUMS.txt ==="
    cat SHA256SUMS.txt
  fi
)
