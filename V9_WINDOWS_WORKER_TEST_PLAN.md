# PhotoStudio V9 — Windows Distributed Worker Physical Test Plan

**Controller Authority:** Ubuntu PC (`0.0.0.0:8767`, TLS + device token auth; SQLite WAL writes strictly on Ubuntu)  
**Pre-Test Local Status:** `test_r2_worker_security.py` (4/4), `worker_package_service.py` (`photostudio_worker_windows_x64.zip` 36.1 MB Ed25519 signature `True`), and `/api/desktop/v1/workers/manage` approve/revoke tests passed locally. **Physical Windows laptop tests have not yet been executed.**

## 1. Windows Laptop Setup & Installation
1. Copy `photostudio_worker_windows_x64.zip` (from `worker_packages/` or `desktop-shell/windows/install-windows.ps1`) to the Windows laptop.
2. Run `desktop-shell/windows/install-windows.ps1` (creates isolated Python worker venv and installs dependencies).
3. Launch worker via `desktop-shell/windows/launch-windows-worker.ps1` pointing to `https://<ubuntu-lan-or-tailscale-ip>:8767`.

## 2. Physical Worker Verification Matrix

| Step | Test Case | Procedure | Pass Criteria |
| --- | --- | --- | --- |
| W1 | Pairing & Admin Approval | Generate worker pairing code on Ubuntu; pair Windows laptop; approve in **Operations Center / Connected Devices** | Worker transitions `pending_approval -> online` in desktop UI; Ed25519 fingerprint shown |
| W2 | Heartbeat & Telemetry | Observe `Operations Center` for 60s | Real CPU %, RAM GB, thread count, and `last_heartbeat` update without stalling UI |
| W3 | Job Lease & Result Submission | In Mode B, queue a multi-item scan task; allow Windows worker to lease a batch (`/api/v1/jobs/lease`) | Batch executes on Windows; results submitted via `/api/v1/jobs/submit` deduplicated & persisted cleanly on Ubuntu |
| W4 | Disconnect & Lease Recovery | Disconnect Windows Wi-Fi mid-batch; wait lease expiry (`120s`) | Ubuntu controller reclaims expired lease cleanly; zero stuck tasks or duplicate DB rows |
| W5 | Signed Update & Rollback | Trigger `/api/v1/local/workers/update`; verify Ed25519 verification (`verify_package_signature`) | Valid signed bundle updates cleanly; tampered/invalid signature is rejected & rolled back |
| W6 | Wake-on-LAN & Revocation | Test **Wake-on-LAN** button (if NIC WoL enabled in BIOS) and **Revoke Access** | Revoked worker immediately receives `401` on heartbeat/lease; Ubuntu controller keeps working independently |
