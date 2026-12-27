# PhotoStudio V9 — Windows Worker Testing & Build Report

## Environment Check (EXECUTED)

| Requirement | Status in Container | Details |
| --- | --- | --- |
| Windows OS / Wine | MISSING | Running Linux Debian 12 gVisor container |
| `pyinstaller` | MISSING | Cannot bundle standalone worker executable |
| `makensis` (NSIS) | MISSING | Cannot compile `PhotoStudioWorkerSetup.exe` |
| Existing `.exe` / worker zip packages | NONE FOUND | `find . -name '*.exe'` returned zero files |
| ONNX model binaries | NONE FOUND | `find . -name '*.onnx'` returned zero files (sanitized source snapshot) |
| `_nsis_stage/` build inputs | ABSENT | `PhotoStudioWorkerSetup.nsi` expects `worker_ed25519_public.pem`, `PhotoStudioWorker_Bootstrap.bat`, `LaunchWorker.bat`, and both `.onnx` models |

## Source Audit Findings

- **Source files verified**: `photostudio_worker/worker.py` (77 KB), `photostudio_worker/diagnostic.py` (6.5 KB), `desktop-shell/windows/{install-windows.ps1,launch-windows-worker.ps1,uninstall-windows.ps1}`, `worker_packages/{manifest.json,PhotoStudioWorkerSetup.nsi}`.
- **Version / manifest discrepancy found**: `worker_packages/manifest.json` and `PhotoStudioWorkerSetup.nsi` still carry historical metadata `"controller_version": "7.0.0"`, `"worker_version": "7.0.0"`, `"protocol_version": "1.0"` and reference signed archive filenames (`photostudio_worker_windows_x64.zip`, `photostudio_worker_ubuntu_x64.tar.gz`) that are absent from this sanitized snapshot. Before publishing a V9 Windows installer, rebuild and re-sign the worker packages with your private Ed25519 signing key on your build machine (never commit private keys to git).

## Tests Executed vs Blocked

- **Executed (PASS)**: `test_worker_diagnostic_limits_and_headless_gui_ipc` in `photostudio/tests/test_completion_suite.py` verified diagnostic JSON/MD output, custom and env-overridden CPU/RAM/thread limits, `OMP_NUM_THREADS` clamping, atomic status snapshot writing, external status inspection, and `pause`/`resume`/`set_profile` IPC round-trips.
- **Blocked (needs `pytest` + `cryptography`)**: `photostudio/tests/test_r2_worker_security.py` could not run in this container.
- **Blocked (needs Windows 10/11 host + NSIS + ONNX models + signing key)**: Building `PhotoStudioWorkerSetup.exe`, install/uninstall tests, live registration with the Ubuntu Controller over LAN/Tailscale, Ed25519 auth/update verification, real ONNX job execution, and disconnect/reconnect recovery were **not executed**.

## Windows Build & Test Checklist

1. On your Windows 10/11 machine, install Python 3.11+, `requirements.txt`, and NSIS (`makensis`).
2. Stage `worker.py`, `diagnostic.py`, your `worker_ed25519_public.pem` (public key only), bootstrap/launch `.bat` wrappers, and the two local ONNX models (`face_detection_yunet_2023mar.onnx`, `face_recognition_sface_2021dec.onnx`) into `worker_packages\_nsis_stage\`.
3. Update `worker_packages\PhotoStudioWorkerSetup.nsi` / `manifest.json` version metadata to match the signed worker build you publish.
4. Compile with `makensis worker_packages\PhotoStudioWorkerSetup.nsi`.
5. Test install, pair with Ubuntu Controller (`https://<ubuntu-lan-ip>:8765`), run a synthetic face-scan batch, verify CPU/RAM limits, disconnect/reconnect recovery, and clean uninstall (confirming no user files are deleted).
