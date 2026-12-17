#!/usr/bin/env bash
set -euo pipefail

# PhotoStudio V9 — Safe Ubuntu Desktop Uninstaller / Rollback
# Removes V9 launcher, .desktop entry, icon, and V9 user systemd unit ONLY.
# NEVER deletes V7/V8 installations, user media, albums, encrypted vault files, or SQLite databases.

INSTALL_BIN="${HOME}/.local/bin/photostudio-v9"
DESKTOP_FILE="${HOME}/.local/share/applications/photostudio-v9.desktop"
ICON_FILE="${HOME}/.local/share/icons/hicolor/scalable/apps/photostudio-v9.svg"
SERVICE_FILE="${HOME}/.config/systemd/user/photostudio-v9-controller.service"
LEGACY_V9_SERVICE="${HOME}/.config/systemd/user/photostudio-controller.service"

echo "==> Uninstalling PhotoStudio V9 Ubuntu Desktop shortcuts & V9 user service..."

if command -v systemctl >/dev/null 2>&1; then
  for svc_path in "${SERVICE_FILE}" "${LEGACY_V9_SERVICE}"; do
    if [[ -f "${svc_path}" ]]; then
      svc_name="$(basename "${svc_path}")"
      systemctl --user disable --now "${svc_name}" 2>/dev/null || true
      rm -f "${svc_path}"
      echo "    Removed systemd user service: ${svc_name}"
    fi
  done
  systemctl --user daemon-reload || true
fi

rm -f "${INSTALL_BIN}" "${DESKTOP_FILE}" "${ICON_FILE}"

if command -v update-desktop-database >/dev/null 2>&1; then
  update-desktop-database "${HOME}/.local/share/applications" || true
fi

echo "==> Uninstall complete. PhotoStudio V7/V8, personal media, and SQLite databases were NOT modified."
