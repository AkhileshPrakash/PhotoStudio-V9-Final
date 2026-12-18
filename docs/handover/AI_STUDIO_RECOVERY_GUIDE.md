# PhotoStudio V9 — AI Studio Recovery Guide

## 1. Verified Source Baseline
- **Repository:** `https://github.com/AkhileshPrakash/PhotoStudio-desktop` (private)
- **Branch / Commit:** `main` at `52e50b44a555d203e8fba1b698163ed656af7a66` (121 tracked files)
- **Archive:** `PhotoStudio-V9-Original-Source.zip` (`SHA-256`: `536b62ad313baa576c748366d3645bb88b5656e93e41e46c7d34976e8218e49a`)

## 2. How to Restore Alongside React + TypeScript + Vite
1. Extract `PhotoStudio-V9-Original-Source.zip` into the project root so `photostudio/`, `photostudio_worker/`, `worker_packages/`, `PhotoStudio-Contracts/`, and `PhotoStudio_Mobile_API/` sit alongside your React/Vite frontend.
2. **Do NOT replace** `photostudio/core/`, `photostudio/ai/`, or `photostudio/services/` with mock implementations:
   - Keep `photostudio/core/database.py` (SQLite WAL, `get_db(readonly=True)` / `get_db()`, `PHOTOSTUDIO_TEST_DB`).
   - Keep `photostudio/ai/face_engine.py` & `smart_features.py` (local YuNet + SFace; manual-only People merges).
   - Keep `photostudio/services/controller_server.py`, `online_task_server.py`, `vault.py`, `mobile_sync_service.py`, and `mobile_extended_service.py`.
3. Connect the React/Vite UI to the local Python controller/API endpoints rather than inventing mock state.
