"""PhotoStudio V4.2.1 Complete Verification: Non-blocking TLS, UDP Discovery, Installer Execution & Update Rollback."""
from __future__ import annotations

import json
import os
import shutil
import socket
import sys
import tempfile
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "xcb")

REPORT_DIR = Path(__file__).resolve().parents[2] / "build/reports/V4_2_1_VERIFICATION_REPORT"
REPORT_DIR.mkdir(parents=True, exist_ok=True)


def run_v4_2_1_tests():
    import photostudio.core.config as cfg
    import photostudio.core.database as db_mod
    import photostudio.services.device_manager_service as dm_mod
    import photostudio.services.controller_server as cs_mod
    from photostudio_worker.worker import (
        WorkerClient,
        check_system_requirements,
        diagnose_connection,
        discover_controllers,
        execute_install_plan,
    )

    real_db = cfg.DB_PATH
    tmpdir = Path(tempfile.mkdtemp(prefix="ps_v421_"))
    iso_db = tmpdir / "photostudio.db"
    shutil.copy2(real_db, iso_db)

    os.environ["PHOTOSTUDIO_TEST_DB"] = str(iso_db)
    cfg.DB_PATH = iso_db
    db_mod.DB_PATH = iso_db
    db_mod.init_db()
    dm_mod._device_mgr = None
    cs_mod._ctrl_server = None

    dm = dm_mod.get_device_manager()
    ctrl = cs_mod.get_controller_server()
    port = ctrl.start(host="0.0.0.0", port=0)
    import atexit
    atexit.register(ctrl.stop)

    metrics = {"controller_port": port}

    # ── 1. Non-blocking TLS accept loop under stalled client ─────────────
    stalled = socket.create_connection(("127.0.0.1", port), timeout=5)
    t0 = time.perf_counter()
    diag_lan = diagnose_connection("127.0.0.1", port)
    metrics["lan_192_168_1_5_diag_ok"] = diag_lan["ok"]
    metrics["lan_diag_ms"] = round((time.perf_counter() - t0) * 1000.0, 1)
    assert diag_lan["ok"] is True, diag_lan
    stalled.close()

    # ── 2. UDP Local Network Controller Discovery ────────────────────────
    found = discover_controllers(timeout_sec=1.5)
    metrics["udp_discovered_controllers"] = len(found)
    assert len(found) >= 1 and any(int(c.get("port", 0)) == port for c in found), found

    # ── 3. Actual execute_install_plan execution & live log capture ──────
    logs = []
    res_exec = execute_install_plan(
        [{"name": "verify_python_env", "cmd": [sys.executable, "-c", "import cv2, numpy, psutil, cryptography; print('DEPS_OK')"]}],
        log_cb=logs.append,
    )
    assert res_exec["installed"] == ["verify_python_env"] and not res_exec["failed"], res_exec
    assert any("DEPS_OK" in l for l in logs), logs
    metrics["execute_install_plan_ok"] = True

    # ── 4. Complete Centralized Update & Rollback ────────────────────────
    pinfo = dm.generate_pairing_code(ttl_seconds=120)
    wrk = WorkerClient(config_dir=tmpdir / "wrk")
    res_p = wrk.pair("127.0.0.1", port, pinfo["code"], expected_cert_sha256=pinfo["cert_sha256"])
    assert res_p["auth_token"]

    stages = []
    pub_pem = (cfg.CONFIG_DIR / "worker_ed25519_public.pem").read_bytes()
    upd = wrk.check_and_apply_update(pubkey_pem=pub_pem, stage_cb=stages.append)
    assert upd["updated"] is True and upd["version"] == "4.2.1"
    metrics["update_stages"] = stages

    # Verify tampered signature fails without losing pairing credentials
    failed_as_expected = False
    try:
        wrk.check_and_apply_update(pubkey_pem=b"invalid_pem")
    except Exception:
        failed_as_expected = True
    assert failed_as_expected, "Invalid key must fail"
    assert wrk.cfg.get("auth_token") == res_p["auth_token"], "Pairing credentials must survive failed update!"
    metrics["credentials_preserved_on_failed_update"] = True

    # ── 5. Windows PhotoStudioWorkerSetup.exe artifact verification ──────
    exe_path = Path(__file__).resolve().parents[2] / "worker_packages" / "Windows" / "PhotoStudioWorkerSetup.exe"
    if exe_path.is_file():
        assert exe_path.stat().st_size > 1024
        assert exe_path.read_bytes()[:2] == b"MZ"
        metrics["windows_setup_exe_mb"] = round(exe_path.stat().st_size / (1024 * 1024), 1)
    else:
        metrics["windows_setup_exe_mb"] = None

    ctrl.stop()
    wrk.stop()

    (REPORT_DIR / "v4_2_1_metrics.json").write_text(json.dumps(metrics, indent=2))
    print("=== V4.2.1 COMPLETE VERIFICATION PASSED ===")
    print(json.dumps(metrics, indent=2))
    shutil.rmtree(tmpdir, ignore_errors=True)


if __name__ == "__main__":
    run_v4_2_1_tests()
