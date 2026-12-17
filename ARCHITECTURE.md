# PhotoStudio V9 — Architecture

- **Core (`photostudio/core/`)**: `config.py`, `database.py` (SQLite WAL, schema v15), `media.py`, `thumbnail_service.py`, `workers.py`.
- **AI (`photostudio/ai/`)**: `face_engine.py`, `smart_features.py` (YuNet + SFace 128-D embeddings).
- **Services (`photostudio/services/`)**: `controller_server.py`, `online_task_server.py`, `mobile_sync_service.py`, `mobile_extended_service.py`, `vault.py`, `device_manager_service.py`, `worker_package_service.py`, `media_health_service.py`, `diagnostics_service.py`, `hardware_service.py`.
- **UI (`photostudio/ui/`)**: PySide6 desktop app.
