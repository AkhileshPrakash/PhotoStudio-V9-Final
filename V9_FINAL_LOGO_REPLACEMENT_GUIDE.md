# PhotoStudio V9 — Final Logo Replacement Guide

The application logo was intentionally preserved unchanged for final owner replacement.

## Desktop (Web/Vite + PySide6/GTK Shell)
- Replace SVG/PNG icon assets in `src/` and `desktop-shell/ubuntu/` / `desktop-shell/src-tauri/icons/` and rebuild with `npm run build:ubuntu`.

## Android (`android-reference/`)
- Replace `app/src/main/res/mipmap-*/ic_launcher*.png` and `app/src/main/res/drawable/ic_launcher_foreground.xml` (or use Android Studio **Image Asset Studio**), then rebuild `./gradlew assembleRelease`.
