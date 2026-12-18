"""PhotoStudio V4 Multi-Device Distributed & Security Integration Test Suite."""
from __future__ import annotations

import datetime
import json
import os
import shutil
import sys
import tempfile
import time
import urllib.error
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "xcb")

import psutil
from PySide6.QtWidgets import QApplication

REPORT_DIR = Path(__file__).resolve().parents[2] / "build/reports/V4_VERIFICATION_REPORT"
REPORT_DIR.mkdir(parents=True, exist_ok=True)


def run_v4_tests():
    import photostudio.core.config as cfg
    import photostudio.core.database as db_mod
    import photostudio.services.device_manager_service as dm_mod
    import photostudio.services.controller_server as cs_mod
    import photostudio.services.task_scheduler_service as tss
    from photostudio.services.worker_package_service import build_worker_packages, verify_package_signature
    from photostudio_worker.worker import WorkerClient

    real_db = cfg.DB_PATH
    tmpdir = Path(tempfile.mkdtemp(prefix="ps_v4_test_"))
    iso_db = tmpdir / "photostudio.db"
    shutil.copy2(real_db, iso_db)

    os.environ["PHOTOSTUDIO_TEST_DB"] = str(iso_db)
    cfg.DB_PATH = iso_db
    db_mod.DB_PATH = iso_db
    db_mod.init_db()
    dm_mod._device_mgr = None
    cs_mod._ctrl_server = None
    tss._scheduler = None

    app = QApplication.instance() or QApplication(sys.argv)
    metrics: dict = {}

    # ── 1. Build & Verify Signed Ubuntu & Windows Worker Packages ────────
    manifest = build_worker_packages()
    for plat in ("ubuntu_x64", "windows_x64"):
        info = manifest["packages"][plat]
        pkg_path = Path(__file__).resolve().parents[2] / "worker_packages" / info["filename"]
        assert pkg_path.is_file() and info["size_bytes"] > 1024
        assert verify_package_signature(pkg_path, info["sha256"], info["signature"])
    metrics["worker_packages_built_and_signed"] = {
        k: v["size_bytes"] for k, v in manifest["packages"].items()
    }

    # ── 2. Hardware Discovery & Local Benchmark ──────────────────────────
    dm = dm_mod.get_device_manager()
    bm = dm.benchmark_local_device()
    assert bm["benchmark_score_ips"] > 0
    metrics["local_benchmark"] = bm

    # ── 3. Start TLS Controller Server & Test Secure Pairing ─────────────
    ctrl = cs_mod.get_controller_server()
    port = ctrl.start(host="127.0.0.1", port=0)
    metrics["tls_controller_port"] = port

    wrk_cfg_dir = tmpdir / "wrk_cfg"
    worker = WorkerClient(config_dir=wrk_cfg_dir)

    # Reject invalid pairing code
    try:
        worker.pair("127.0.0.1", port, "00000000")
        assert False, "Invalid pairing code should fail"
    except urllib.error.HTTPError as e:
        assert e.code == 403
    metrics["invalid_pairing_rejected"] = True

    # Valid pairing
    pair_info = dm.generate_pairing_code(ttl_seconds=120)
    res_pair = worker.pair("127.0.0.1", port, pair_info["code"])
    did = res_pair["device_id"]
    assert did and res_pair["auth_token"]
    metrics["paired_simulated_worker_id"] = did

    # Reject single-use code reuse
    try:
        worker.pair("127.0.0.1", port, pair_info["code"])
        assert False, "Reused pairing code should fail"
    except urllib.error.HTTPError as e:
        assert e.code == 403
    metrics["single_use_code_enforced"] = True

    # ── 4. Distributed Batch Extraction & Private Album Restriction ──────
    sched = tss.get_task_scheduler()
    with db_mod.get_db() as conn:
        for i in range(6):
            p = f"synth_pub_{i}.jpg"
            fp = cfg.SOURCE_DIR / p
            fp.parent.mkdir(parents=True, exist_ok=True)
            if not fp.exists():
                from PIL import Image
                Image.new("RGB", (64, 64), (100 + i * 20, 120, 140)).save(fp)
            conn.execute(
                "INSERT OR IGNORE INTO media(path, kind, date, hidden) VALUES(?, 'photo', '2026-01-01', 0)",
                (p,),
            )
        for i in range(2):
            p = f"synth_priv_{i}.jpg"
            fp = cfg.SOURCE_DIR / p
            if not fp.exists():
                from PIL import Image
                Image.new("RGB", (64, 64), (50, 50, 50)).save(fp)
            conn.execute(
                "INSERT OR IGNORE INTO media(path, kind, date, hidden) VALUES(?, 'photo', '2026-01-01', 1)",
                (p,),
            )
    with db_mod.get_db(readonly=True) as conn:
        pub_paths = [r[0] for r in conn.execute("SELECT path FROM media WHERE kind='photo' AND hidden=0 LIMIT 6").fetchall()]
        priv_paths = [r[0] for r in conn.execute("SELECT path FROM media WHERE kind='photo' AND hidden=1 LIMIT 2").fetchall()]
    assert pub_paths and priv_paths, "Expected both public and private test inputs"

    tid = sched.enqueue_task("aishu", priority=1)
    sched.create_distributed_batches(tid, "aishu", pub_paths + priv_paths, batch_size=10)

    t0 = time.perf_counter()
    did_work = worker.run_once()
    assert did_work
    metrics["simulated_worker_batch_sec"] = round(time.perf_counter() - t0, 3)

    with db_mod.get_db(readonly=True) as conn:
        jrow = conn.execute("SELECT status, acknowledged, completed_items FROM distributed_jobs WHERE task_id=?", (tid,)).fetchone()
        assert jrow[0] == "Completed" and jrow[1] == 1 and jrow[2] == len(pub_paths), jrow
    metrics["private_album_filtered_and_committed"] = f"{jrow[2]}/{len(pub_paths)}"

    # ── 5. Task Migration & Stale-Worker Recovery ────────────────────────
    sched.create_distributed_batches(tid, "aishu", pub_paths[:3], batch_size=3)
    sched.migrate_task_to_device(tid, "local_main_pc")
    with db_mod.get_db(readonly=True) as conn:
        migrated_dev = conn.execute("SELECT execution_device FROM ai_tasks WHERE task_id=?", (tid,)).fetchone()[0]
    assert migrated_dev == "local_main_pc"
    metrics["task_migration"] = "ok"

    # Simulate stale worker heartbeat -> automatic Offline + job requeue
    old_hb = (datetime.datetime.now() - datetime.timedelta(seconds=120)).isoformat(timespec="seconds")
    with db_mod.get_db() as conn:
        conn.execute("UPDATE connected_devices SET last_heartbeat = ?, status = 'Online' WHERE device_id = ?", (old_hb, did))
        conn.execute("UPDATE distributed_jobs SET status = 'Leased', assigned_device_id = ?, acknowledged = 0 WHERE task_id = ? AND status = 'Queued'", (did, tid))
    off = dm.check_stale_workers(timeout_sec=30)
    assert did in off
    with db_mod.get_db(readonly=True) as conn:
        requeued = conn.execute("SELECT status, assigned_device_id FROM distributed_jobs WHERE task_id=? AND acknowledged=0", (tid,)).fetchone()
        assert requeued[0] == "Queued" and requeued[1] is None, requeued
    metrics["worker_failure_recovery"] = "ok"

    # ── 6. Revoke Access Enforcement ─────────────────────────────────────
    dm.revoke_device(did)
    try:
        worker.run_once()
        assert False, "Revoked worker should receive 401"
    except urllib.error.HTTPError as e:
        assert e.code == 401
    metrics["revocation_enforced"] = True

    # ── 7. Connected Devices UI Screenshot at 1366x768 ───────────────────
    from photostudio.ui.main_window import MainWindow
    win = MainWindow()
    win.resize(1366, 768)
    win.show()
    for _ in range(8):
        app.processEvents()
        time.sleep(0.02)
    win._navigate("Connected Devices")
    app.processEvents()
    win.grab().save(str(REPORT_DIR / "connected_devices_1366x768.png"))
    win.close()

    import atexit
    atexit.register(lambda: (ctrl.stop(), worker.stop(), shutil.rmtree(tmpdir, ignore_errors=True)))
    ctrl.stop()
    worker.stop()
    metrics["peak_ram_mb"] = round(psutil.Process(os.getpid()).memory_info().rss / (1024 * 1024), 1)
    (REPORT_DIR / "v4_metrics.json").write_text(json.dumps(metrics, indent=2))
    print("=== V4 DISTRIBUTED & SECURITY SUITE PASSED ===")
    print(json.dumps(metrics, indent=2))
    shutil.rmtree(tmpdir, ignore_errors=True)


if __name__ == "__main__":
    run_v4_tests()
