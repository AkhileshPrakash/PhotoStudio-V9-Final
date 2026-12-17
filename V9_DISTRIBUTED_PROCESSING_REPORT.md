# PhotoStudio V9 — Distributed Processing Architecture Report

- **Authoritative Scheduler & Database Owner:** Ubuntu PC (`ControllerServer` + `distributed_scheduler_service.py`) owns all SQLite WAL writes, lease timeouts (`120 s`), heartbeat expiry (`55 s`), cooling periods (`180 min` work / `10 min` break), and recognition matching decisions.
- **Supported Distributed Tasks (`supported_tasks`):** Strictly `face_scan` (YuNet face detection + SFace 128-D normalized embedding extraction on resized non-private JPEGs). Full-library file moves, thumbnail caches, Private Vault items, and V7 writes are intentionally excluded from remote workers.
- **Idempotent Result Commits:** `_handle_submit` checks `model_version == yunet_2023mar+sface_2021dec_v1`, verifies the leasing `assigned_device_id`, deduplicates already-acknowledged `job_id` submissions (`duplicate: True`), and rolls unacknowledged/expired leases back cleanly if a worker disconnects.
