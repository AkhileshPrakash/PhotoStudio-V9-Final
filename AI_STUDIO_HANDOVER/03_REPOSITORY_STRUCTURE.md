# 03 — Repository Structure

- `src/` — React + TypeScript desktop UI (`App.tsx`, `api/`, `components/`, `design/`, `store/`, `types.ts`).
- `photostudio/` — Python backend, AI engine, desktop services, SQLite core, PySide6 legacy/fallback UI, and `pytest` suite (`photostudio/tests/`).
  - `photostudio/core/` — `config.py`, `database.py` (SQLite WAL), `lru_cache.py`, `media.py`, `thumbnail_service.py`, `workers.py`.
  - `photostudio/ai/` — `face_detection.py`, `face_engine.py`, `smart_features.py`.
  - `photostudio/services/` — `controller_server.py`, `desktop_bridge.py`, `online_task_server.py`, `mobile_sync_service.py`, `mobile_extended_service.py`, `media_health_service.py`, `person_ai_service.py`, `person_group_service.py`, `distributed_scheduler_service.py`, `device_manager_service.py`, `task_scheduler_service.py`, `video_to_picture_service.py`, `vault.py`, etc.
  - `photostudio/tests/` — Automated Python test suite (40+ test modules).
- `desktop-shell/` — Native desktop wrappers and installers:
  - `desktop-shell/ubuntu/` — `photostudio_webkit_shell.py`, `install-ubuntu.sh`, `launch-ubuntu.sh`, `verify-ubuntu-stack.sh`, `photostudio-controller.service`, `photostudio-v9.desktop`.
  - `desktop-shell/windows/` — `install-windows.ps1`, `launch-windows-worker.ps1`, `uninstall-windows.ps1`.
  - `desktop-shell/src-tauri/` — Tauri evaluation wrapper (`TAURI_EVALUATION.md`).
- `android-reference/` — Complete RC3 Android Gradle multi-module project (`app`, `core:media`, `core:model`, `core:network`, `core:security`).
- `photostudio_worker/` — Windows/Ubuntu distributed AI worker (`worker.py`, `diagnostic.py`).
- `worker_packages/` — NSIS installer script (`PhotoStudioWorkerSetup.nsi`) and package manifest (`manifest.json`).
- `PhotoStudio-Contracts/` — Shared `openapi.yaml`, `SYNC_PROTOCOL.md`, `SECURITY_MODEL.md`, `EVENT_PROTOCOL.md`, `mock_server.py`, `fixtures.json`.
- `PhotoStudio_Mobile_API/` — Mobile API `openapi.json` (62 paths, 68 operations) and `ANDROID_INTEGRATION_GUIDE.md`.
- `scripts/` — Migration (`android_rc2_to_rc3_migration.py`) and benchmark/verification scripts.
- `AI_STUDIO_HANDOVER/` — Curated 20-file handover package for Google AI Studio.
