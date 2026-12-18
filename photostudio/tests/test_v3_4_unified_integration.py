"""Mandatory V3.4 Integration Test Suite (Tests A-J) on Isolated DB Copy."""
from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "xcb")

import psutil
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QApplication

REPORT_DIR = Path(os.environ.get("PHOTOSTUDIO_REPORT_DIR", Path(__file__).resolve().parents[2] / "V3_4_VERIFICATION_REPORT"))


def rss_mb() -> float:
    return psutil.Process(os.getpid()).memory_info().rss / (1024 * 1024)


def run_suite():
    import sqlite3
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    import photostudio.core.config as cfg

    real_db = cfg.DB_PATH
    tmpdir = Path(tempfile.mkdtemp(prefix="ps_v34_int_"))
    iso_db = tmpdir / "photostudio.db"
    with sqlite3.connect(real_db) as src_c, sqlite3.connect(iso_db) as dst_c:
        src_c.backup(dst_c)

    orig_env_db = os.environ.get("PHOTOSTUDIO_TEST_DB")
    os.environ["PHOTOSTUDIO_TEST_DB"] = str(iso_db)
    import photostudio.core.database as db_mod
    import photostudio.services.task_scheduler_service as tss
    import photostudio.services.person_ai_service as pas

    orig_cfg_db, orig_mod_db = cfg.DB_PATH, db_mod.DB_PATH
    cfg.DB_PATH = iso_db
    db_mod.DB_PATH = iso_db
    db_mod.init_db()
    tss._scheduler = None
    try:
        return _run_suite_body(cfg, db_mod, tss, pas)
    finally:
        cfg.DB_PATH = orig_cfg_db
        db_mod.DB_PATH = orig_mod_db
        if orig_env_db is None:
            os.environ.pop("PHOTOSTUDIO_TEST_DB", None)
        else:
            os.environ["PHOTOSTUDIO_TEST_DB"] = orig_env_db
        shutil.rmtree(tmpdir, ignore_errors=True)


def _run_suite_body(cfg, db_mod, tss, pas):
    with db_mod.get_db() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO ai_tasks(task_id, person_name, task_type, status) VALUES('seed_aishu', 'aishu', 'person_scan', 'Running')"
        )

    app = QApplication.instance() or QApplication(sys.argv)
    proc = psutil.Process(os.getpid())
    proc.cpu_percent(interval=None)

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
    from photostudio.ui.dialogs.person_scan_dialog import PersonAIScanDialog

    sched = tss.get_task_scheduler()
    # Test G: Crash recovery check on initial load (live DB had aishu Running -> Recovered to Interrupted)
    tasks_after_rec = sched.get_all_tasks()
    aishu_rec = next((t for t in tasks_after_rec if t["person_name"] == "aishu"), None)
    assert aishu_rec is not None and aishu_rec["status"] == "Interrupted", aishu_rec
    metrics = {"test_G_crash_recovery": "ok"}

    # Clear old tasks in isolated DB to test clean queue A-J
    with db_mod.get_db() as conn:
        conn.execute("DELETE FROM ai_tasks")

    win = MainWindow()
    win.resize(1366, 768)
    win.show()
    for _ in range(10):
        app.processEvents()
        time.sleep(0.02)

    # ── Test I: Verify Task Manager at 1366x768 (no clipped controls) ────
    win._navigate("Task Manager")
    app.processEvents()
    tm = win._task_manager_view
    tm_w = tm.width()
    for btn_name in ("_btn_add", "_btn_add_multi", "_btn_add_ready", "_btn_start",
                     "_btn_pause", "_btn_resume", "_btn_view_toggle", "_btn_settings", "_btn_more"):
        b = getattr(tm, btn_name)
        assert b.isVisible(), f"{btn_name} not visible"
        assert b.geometry().right() <= tm_w, f"{btn_name} clipped at 1366x768: {b.geometry().right()} > {tm_w}"
    metrics["test_I_1366x768_unclipped"] = "ok"

    # ── Test A & F: Queue aishu, janani, javi; start from Task Manager ───
    t_aishu = sched.enqueue_task("aishu", priority=1)
    t_janani = sched.enqueue_task("janani", priority=2)
    t_javi = sched.enqueue_task("javi", priority=3)
    # Duplicate prevention check
    t_aishu_dup = sched.enqueue_task("aishu", priority=1)
    assert t_aishu_dup == t_aishu, "Duplicate task created for aishu!"
    metrics["duplicate_queue_prevented"] = True

    sched.start_queue()
    for _ in range(25):
        app.processEvents()
        time.sleep(0.05)
        if sched.get_active_worker_count() == 1:
            break
    assert sched.get_active_worker_count() == 1, "Expected 1 active worker"

    # Capture 1366x768 Task Manager Card View with active task
    tm.refresh()
    app.processEvents()
    win.grab().save(str(REPORT_DIR / "task_mgr_1366x768.png"))

    # Open People overview while aishu is running
    win._navigate("People")
    for _ in range(15):
        app.processEvents()
        time.sleep(0.04)
    win.grab().save(str(REPORT_DIR / "people_live_status.png"))

    # Open PersonAIScanDialog for aishu -> must attach to t_aishu, NOT start 2nd worker
    scan_dlg = PersonAIScanDialog("aishu", parent=None)
    scan_dlg.show()
    for _ in range(10):
        app.processEvents()
        time.sleep(0.03)
    assert scan_dlg._attached_task_id == t_aishu, f"Expected attach to {t_aishu}, got {scan_dlg._attached_task_id}"
    assert sched.get_active_worker_count() == 1, "Second worker started!"
    # Try clicking AI Scan Library while active -> must attach, still 1 worker
    scan_dlg._start_workflow()
    app.processEvents()
    assert sched.get_active_worker_count() == 1
    scan_dlg.grab().save(str(REPORT_DIR / "person_scan_attached.png"))
    metrics["test_A_H_single_worker_attached"] = True

    # ── Test C: Pause from Task Manager, Resume from PersonAIScanDialog ──
    sched.pause_task(t_aishu)
    for _ in range(6):
        app.processEvents()
        time.sleep(0.03)
    assert sched.is_paused() and "Resume" in scan_dlg._pause_btn.text()
    scan_dlg._toggle_pause()
    for _ in range(6):
        app.processEvents()
        time.sleep(0.03)
    assert not sched.is_paused() and "Pause" in scan_dlg._pause_btn.text()
    metrics["test_C_pause_resume_sync"] = "ok"

    # ── Test E & J: Open/close person workspace & Back/Forward during scan ──
    scan_dlg.close()
    app.processEvents()
    assert sched.get_active_worker_count() == 1, "Closing dialog cancelled active scan!"
    win._drilldown_person_gallery("aishu")
    for _ in range(8):
        app.processEvents()
        time.sleep(0.03)
    win.grab().save(str(REPORT_DIR / "unified_person_workspace.png"))
    win._nav_back()
    app.processEvents()
    assert win._current_view == "People"
    win._nav_forward()
    app.processEvents()
    assert win._active_person_gallery == "aishu"
    win.showMinimized()
    app.processEvents()
    win.showNormal()
    app.processEvents()
    assert sched.get_active_worker_count() == 1
    metrics["test_E_J_nav_close_continuity"] = "ok"

    # ── Test D: Confirm/reject synchronization ───────────────────────────
    with db_mod.get_db(readonly=True) as conn:
        row = conn.execute(
            "SELECT path FROM person_scan_results WHERE person_name='aishu' AND match_status='pending_review' LIMIT 1"
        ).fetchone()
    assert row is not None, "Expected a pending_review row for aishu in Test D"
    before_pend = sched.get_all_pending_counts().get("aishu", 0)
    pas.reject_candidate("aishu", row[0])
    after_pend = sched.get_all_pending_counts().get("aishu", 0)
    assert after_pend < before_pend, (before_pend, after_pend)
    metrics["test_D_review_sync"] = f"ok ({before_pend}->{after_pend})"

    # ── Test B: Manual scan registration check ───────────────────────────
    sched.cancel_queue()
    for _ in range(20):
        app.processEvents()
        time.sleep(0.05)
        if not sched.is_running():
            break

    with db_mod.get_db() as conn:
        conn.execute("DELETE FROM ai_tasks")
    dlg_j = PersonAIScanDialog("janani", parent=None)
    dlg_j._start_workflow()
    app.processEvents()
    j_tasks = [t for t in sched.get_all_tasks() if t["person_name"] == "janani"]
    assert len(j_tasks) == 1, j_tasks
    metrics["test_B_manual_registers_in_tm"] = j_tasks[0]["task_id"]
    dlg_j.close()

    sched.cancel_queue()
    for _ in range(20):
        app.processEvents()
        time.sleep(0.05)
        if not sched.is_running():
            break

    lat_timer.stop()
    win.close()

    lat_s = sorted(latencies) if latencies else [0.0]
    metrics["active_workers_max"] = sched.get_active_worker_count()
    metrics["peak_ram_mb"] = round(rss_mb(), 1)
    metrics["cpu_pct"] = round(proc.cpu_percent(interval=None), 1)
    metrics["latency_p50_ms"] = round(lat_s[len(lat_s) // 2], 2)
    metrics["latency_p95_ms"] = round(lat_s[int(len(lat_s) * 0.95)], 2)
    metrics["latency_max_ms"] = round(lat_s[-1], 2)

    (REPORT_DIR / "v3_4_metrics.json").write_text(json.dumps(metrics, indent=2))
    print("=== V3.4 UNIFIED INTEGRATION SUITE PASSED ===")
    print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    run_suite()
