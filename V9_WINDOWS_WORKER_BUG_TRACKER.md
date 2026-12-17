# PhotoStudio V9 — Windows Worker Bug Tracker

| Bug ID | Severity | Area | Root Cause | Fix & Regression Test | Status |
| :--- | :---: | :--- | :--- | :--- | :---: |
| WIN-001 | Medium | `photostudio_worker/worker.py` (`collect_hardware`, `intensity`) | `collect_hardware()` hardcoded `instruction_sets=["sse2"]` and `accel_backends=["cpu"]`; lacked `custom` profile limits, RAM/CPU throttling, `idle_only`, and `pause_on_battery` laptop protections | Implemented live Linux/Windows ISA + ONNX provider probe, `get_effective_limits()` (`eco`/`balanced`/`performance`/`custom`), adaptive CPU/RAM/battery/idle guards, and **Limits & Startup** UI dialog (`test_03_windows_worker_profiles_hardware_and_job_cycle`) | `VERIFIED` |
| WIN-002 | Medium | `photostudio/services/worker_package_service.py` | Portable bundles & `_nsis_stage` omitted `photostudio_worker/diagnostic.py` | Bundled `diagnostic.py` alongside `worker.py` in Ubuntu tar, Windows zip, and `PhotoStudioWorkerSetup.nsi`; rebuilt `worker_packages/` with `0` host-path leaks (`V9_WINDOWS_WORKER_RELEASE_MANIFEST.json`) | `VERIFIED` |
