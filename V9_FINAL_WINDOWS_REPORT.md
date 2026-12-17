# PhotoStudio V9 — Final Windows Worker Report

- **Host Tested:** `Akhilesh` (`ssh photostudio-windows`, Intel64 Family 6 Model 140 `i3-1115G4`, `avx2`)
- **Package Verified:** `photostudio_worker_windows_x64.zip` (`SHA-256` prefix `1a7d848bb5ff2327`, matches `worker_packages/manifest.json`) + `PhotoStudioWorkerSetup.exe`
- **Hardware & Profiles:** `collect_hardware()` detected `sse2`, `sse4_2`, `avx`, `avx2`, `cpu`, `battery_percent=100.0`; `eco`, `balanced`, `performance`, and `custom` limits verified.
- **Windows AI Benchmark:** OpenCV `FaceDetectorYN` (`face_detection_yunet_2023mar.onnx`, `640x480`): `12.13 ms` average latency (`82.4 img/s`).
- **Live Distributed Processing:** Paired worker `wrk_25798da5efbb` to Ubuntu controller `https://192.168.1.9:8769`, approved in `connected_devices`, leased `job_dist_6ce7590c` (`face_scan`), executed `run_once()` on Windows in `575.1 ms`, and verified `distributed_jobs.status = 'Completed'` in Ubuntu SQLite.
- **Revocation & Security:** Revoked `wrk_25798da5efbb` via `get_device_manager().revoke_device(...)`; subsequent Windows worker heartbeat immediately received `HTTP Error 401: Unauthorized`.
- **Note:** Tailscale is not installed on the Windows laptop; LAN connectivity is verified.
