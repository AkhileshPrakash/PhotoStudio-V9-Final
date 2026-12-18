"""PhotoStudio V4.1 Full Page, 3-Theme, Security, Ed25519 Update & Performance Audit."""
from __future__ import annotations

import json
import os
import shutil
import ssl
import sys
import tempfile
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "xcb")

import psutil
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

REPORT_DIR = Path(__file__).resolve().parents[2] / "build/reports/V4_1_VERIFICATION_REPORT"
REPORT_DIR.mkdir(parents=True, exist_ok=True)


def run_audit():
    import photostudio.core.config as cfg
    import photostudio.core.database as db_mod
    import photostudio.services.device_manager_service as dm_mod
    import photostudio.services.controller_server as cs_mod
    import photostudio.services.task_scheduler_service as tss
    from photostudio_worker.worker import WorkerClient

    real_db = cfg.DB_PATH
    tmpdir = Path(tempfile.mkdtemp(prefix="ps_v41_audit_"))
    iso_db = tmpdir / "photostudio.db"
    shutil.copy2(real_db, iso_db)

    orig_env_db = os.environ.get("PHOTOSTUDIO_TEST_DB")
    os.environ["PHOTOSTUDIO_TEST_DB"] = str(iso_db)
    cfg.DB_PATH = iso_db
    db_mod.DB_PATH = iso_db
    db_mod.init_db()
    dm_mod._device_mgr = None
    cs_mod._ctrl_server = None
    tss._scheduler = None

    app = QApplication.instance() or QApplication(sys.argv)
    latencies = []
    last_t = [time.perf_counter()]
    lat_timer = QTimer()
    lat_timer.setInterval(20)
    def _tick():
        now = time.perf_counter()
        latencies.append((now - last_t[0]) * 1000.0)
        last_t[0] = now
    lat_timer.timeout.connect(_tick)
    lat_timer.start()

    from photostudio.ui.main_window import MainWindow
    from photostudio.ui.views.ai_profile_manager_view import AIProfileManagerDialog

    metrics = {}

    # ── 1. Warm Startup & Page-by-Page Navigation at 1366x768 ───────────
    t0 = time.perf_counter()
    win = MainWindow()
    win.resize(1366, 768)
    win.show()
    for _ in range(10):
        app.processEvents()
        time.sleep(0.02)
    metrics["startup_sec"] = round(time.perf_counter() - t0, 3)

    all_pages = [
        "Home", "Albums", "People", "Photos", "Videos", "Favourites", "Folders",
        "AI Face", "Task Manager", "Connected Devices",
        "Editor", "Duplicates", "Trash",
        "Storage", "Private Album", "Sorting", "Settings", "Help",
    ]
    nav_times = []
    for sec in all_pages:
        ts = time.perf_counter()
        win._navigate(sec)
        app.processEvents()
        nav_times.append((time.perf_counter() - ts) * 1000.0)
        if sec == "People":
            win.grab().save(str(REPORT_DIR / "people_overview.png"))
        elif sec == "Task Manager":
            win.grab().save(str(REPORT_DIR / "task_manager.png"))
        elif sec == "Connected Devices":
            win.grab().save(str(REPORT_DIR / "connected_devices.png"))
        elif sec == "Settings":
            win.grab().save(str(REPORT_DIR / "settings.png"))

    metrics["avg_nav_ms"] = round(sum(nav_times) / len(nav_times), 1)
    metrics["pages_tested"] = len(all_pages)

    # Sidebar collapse & expand test
    win._sidebar.toggle_collapsed()
    app.processEvents()
    assert win._sidebar.width() == 56
    win._sidebar.toggle_collapsed()
    app.processEvents()
    assert win._sidebar.width() == 212
    metrics["sidebar_collapse_ok"] = True

    # ── 2. Three-Colour Design System (Dark, Light, Midnight) ────────────
    for th in ("dark", "light", "midnight"):
        win.apply_theme(th)
        win._navigate("Home")
        app.processEvents()
        assert win._current_view == "Home", f"Expected Home, got {win._current_view}"
        assert win._settings.theme == th, f"Expected theme {th}, got {win._settings.theme}"
        win.grab().save(str(REPORT_DIR / f"home_{th}.png"))
    win.apply_theme("dark")
    metrics["themes_verified"] = ["dark", "light", "midnight"]

    # ── 3. Person Workspace, Back/Forward & Search Latency ───────────────
    win._navigate("People")
    app.processEvents()
    win._drilldown_person_gallery("janani")
    app.processEvents()
    win.grab().save(str(REPORT_DIR / "person_workspace.png"))
    win._nav_back()
    app.processEvents()
    assert win._current_view == "People"
    win._nav_forward()
    app.processEvents()
    assert win._active_person_gallery == "janani"
    metrics["back_forward_ok"] = True

    win._navigate("Home")
    app.processEvents()
    t_s = time.perf_counter()
    win._search.setText("janani")
    win._do_refresh()
    app.processEvents()
    metrics["search_ms"] = round((time.perf_counter() - t_s) * 1000.0, 1)

    pm = AIProfileManagerDialog()
    pm.show()
    app.processEvents()
    pm.grab().save(str(REPORT_DIR / "ai_profile_manager.png"))
    pm.close()

    # ── 4. TLS Cert Pinning & Ed25519 Update / Rollback Verification ─────
    dm = dm_mod.get_device_manager()
    ctrl = cs_mod.get_controller_server()
    port = ctrl.start(host="127.0.0.1", port=0)

    pinfo = dm.generate_pairing_code(ttl_seconds=120)
    wrk = WorkerClient(config_dir=tmpdir / "wrk")
    # Reject mismatched TLS cert fingerprint
    try:
        wrk.pair("127.0.0.1", port, pinfo["code"], expected_cert_sha256="deadbeef" * 8)
        assert False, "Mismatched TLS cert fingerprint must fail"
    except ssl.SSLError:
        pass
    metrics["tls_cert_pinning_enforced"] = True

    # Pair with actual cert fingerprint
    res_p = wrk.pair("127.0.0.1", port, pinfo["code"], expected_cert_sha256=pinfo["cert_sha256"])
    assert res_p["auth_token"]

    # Ed25519 update download + verify
    pub_pem = (cfg.CONFIG_DIR / "worker_ed25519_public.pem").read_bytes()
    upd = wrk.check_and_apply_update(pubkey_pem=pub_pem)
    assert upd["updated"] is True and upd["rollback_saved"] is True
    metrics["ed25519_update_verified"] = upd["version"]

    import atexit
    atexit.register(lambda: (ctrl.stop(), wrk.stop()))
    ctrl.stop()
    wrk.stop()
    lat_timer.stop()
    win.close()

    lat_s = sorted(latencies) if latencies else [0.0]
    metrics["ui_p50_ms"] = round(lat_s[len(lat_s) // 2], 2)
    metrics["ui_p95_ms"] = round(lat_s[int(len(lat_s) * 0.95)], 2)
    metrics["ram_mb"] = round(psutil.Process(os.getpid()).memory_info().rss / (1024 * 1024), 1)

    (REPORT_DIR / "v4_1_metrics.json").write_text(json.dumps(metrics, indent=2))
    print("=== V4.1 FULL AUDIT PASSED ===")
    print(json.dumps(metrics, indent=2))
    shutil.rmtree(tmpdir, ignore_errors=True)


if __name__ == "__main__":
    run_audit()
