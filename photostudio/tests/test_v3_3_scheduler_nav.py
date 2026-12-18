"""PhotoStudio V3.3 Live GUI Tests: Navigation, AI Profile Manager & Local Task Scheduler."""
from __future__ import annotations

import glob
import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

import numpy as np
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QApplication

REPORT_DIR = Path(__file__).resolve().parents[2] / "build/reports/V3_3_VERIFICATION_REPORT"


def rss_mb() -> float:
    try:
        with open("/proc/self/status") as f:
            for line in f:
                if line.startswith("VmRSS:"):
                    return int(line.split()[1]) / 1024.0
    except Exception:
        pass
    return 0.0


def run_suite():
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    app = QApplication.instance() or QApplication(sys.argv)

    import photostudio.core.database as db_mod
    import photostudio.core.media as media_mod
    import photostudio.services.person_ai_service as ai_svc
    from photostudio.services.task_scheduler_service import LocalTaskScheduler
    from photostudio.ui.main_window import MainWindow
    from photostudio.ui.views.ai_profile_manager_view import AIProfileManagerDialog
    from photostudio.ui.views.task_manager_view import ConsolidatedReviewDialog, TaskManagerView

    metrics = {}

    # ── 1. Navigation & Breadcrumbs + AI Profile Manager on Real Read-Only DB ──
    t0 = time.perf_counter()
    win = MainWindow()
    win.show()
    for _ in range(10):
        app.processEvents()
        time.sleep(0.02)
    metrics["startup_sec"] = round(time.perf_counter() - t0, 3)
    metrics["idle_ram_mb"] = round(rss_mb(), 1)

    assert not win._back_btn.isEnabled(), "Back should be disabled initially"
    win._navigate("People")
    app.processEvents()
    assert win._back_btn.isEnabled()

    win._drilldown_person_gallery("janani")
    app.processEvents()
    win._gallery_view.verticalScrollBar().setValue(120)
    app.processEvents()
    win.grab().save(str(REPORT_DIR / "nav_breadcrumbs.png"))

    # Back -> People, Back -> Home, Forward -> People, Forward -> janani
    win._nav_back()
    app.processEvents()
    assert win._current_view == "People" and win._active_person_gallery is None
    win._nav_forward()
    app.processEvents()
    assert win._active_person_gallery == "janani"

    # AI Profile Manager
    pm_dlg = AIProfileManagerDialog()
    pm_dlg.show()
    app.processEvents()
    assert len(pm_dlg._summaries) == 58
    pm_dlg.grab().save(str(REPORT_DIR / "ai_profile_manager.png"))
    pm_dlg.close()

    # Consolidated Morning Review Centre
    mr_dlg = ConsolidatedReviewDialog()
    mr_dlg.show()
    app.processEvents()
    mr_dlg.grab().save(str(REPORT_DIR / "morning_review_centre.png"))
    mr_dlg.close()
    win.close()

    # ── 2. Isolated 100-Task Queue, Execution, Cooling Break & Crash Recovery ──
    aishu_photos = sorted(glob.glob("/run/media/akhilesh/AKHILESH/Face_Sorted/aishu/Photos/*.jpg"))[:15]
    janani_photos = sorted(glob.glob("/run/media/akhilesh/AKHILESH/Face_Sorted/janani/Photos/*.jpg"))[:10]

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        test_src = tmp / "m51"
        test_sorted = tmp / "Face_Sorted"
        test_ai = tmp / "AI_Face"
        test_db = tmp / "sched_test.db"
        test_src.mkdir()
        (test_sorted / "aishu" / "Photos").mkdir(parents=True)
        (test_sorted / "janani" / "Photos").mkdir(parents=True)
        (test_sorted / "unverified_person" / "Photos").mkdir(parents=True)
        (test_ai / "embeddings").mkdir(parents=True)
        (test_ai / "review").mkdir(parents=True)
        (test_ai / "reports").mkdir(parents=True)
        (test_ai / "backups").mkdir(parents=True)

        for i, p in enumerate(aishu_photos[:5]):
            shutil.copy2(p, test_sorted / "aishu" / "Photos" / f"aref_{i}.jpg")
        for i, p in enumerate(janani_photos[:5]):
            shutil.copy2(p, test_sorted / "janani" / "Photos" / f"jref_{i}.jpg")
        for i in range(10):
            shutil.copy2(aishu_photos[5 + (i % 5)], test_src / f"lib_{i:02d}.jpg")

        orig_db = db_mod.DB_PATH
        orig_src_svc, orig_sorted_svc = ai_svc.SOURCE_DIR, ai_svc.FACE_SORTED_DIR
        orig_ai, orig_emb, orig_rev = ai_svc.AI_FACE_DIR, ai_svc.AI_FACE_EMBEDDINGS_DIR, ai_svc.AI_FACE_REVIEW_DIR
        orig_msrc, orig_msort = media_mod.SOURCE_DIR, media_mod.FACE_SORTED_DIR

        try:
            db_mod.DB_PATH = test_db
            ai_svc.SOURCE_DIR = test_src
            ai_svc.FACE_SORTED_DIR = test_sorted
            ai_svc.AI_FACE_DIR = test_ai
            ai_svc.AI_FACE_EMBEDDINGS_DIR = test_ai / "embeddings"
            ai_svc.AI_FACE_REVIEW_DIR = test_ai / "review"
            media_mod.SOURCE_DIR = test_src
            media_mod.FACE_SORTED_DIR = test_sorted

            db_mod.init_db()
            with db_mod.get_db() as conn:
                conn.execute("INSERT INTO people(name, color) VALUES('aishu', '#e11d48')")
                conn.execute("INSERT INTO people(name, color) VALUES('janani', '#dc2626')")
                conn.execute("INSERT INTO people(name, color) VALUES('unverified_person', '#3b82f6')")
                for p in sorted(test_src.glob("*.jpg")):
                    st = p.stat()
                    conn.execute(
                        "INSERT INTO media(path, kind, date, stamp, size) VALUES(?, 'photo', '2026-11-29T10:00:00', ?, ?)",
                        (p.name, st.st_mtime_ns, st.st_size),
                    )

            sched = LocalTaskScheduler()

            # Enqueue 100 genuinely distinct tasks (test queue capacity, reorder, cancel, retry)
            names_100 = ["aishu", "janani", "unverified_person"] + [f"person_{i}" for i in range(97)]
            tids = sched.enqueue_multiple(names_100)
            assert len(sched.get_all_tasks()) == 100

            # Verify intentional duplicate rejection
            dup_tids = sched.enqueue_multiple(["dup_person", "dup_person"])
            assert dup_tids[0] == dup_tids[1]
            assert len(sched.get_all_tasks()) == 101

            # Reorder first two
            sched.move_task(tids[1], -1)
            assert sched.get_all_tasks()[0]["task_id"] == tids[1]

            # Screenshot of Task Manager with 100 tasks
            tm = TaskManagerView()
            tm._scheduler = sched
            tm.refresh()
            tm.resize(1100, 680)
            tm.show()
            app.processEvents()
            tm.grab().save(str(REPORT_DIR / "task_manager_20plus.png"))

            # Cancel tasks 4..99 and dup_person so we can run a fast end-to-end 3-task overnight execution
            for tid in tids[3:] + [dup_tids[0]]:
                sched.cancel_task(tid)
            sched.clear_completed_tasks()
            assert len(sched.get_all_tasks()) == 3

            # Latency monitor during queue run
            latencies = []
            last_t = [time.perf_counter()]
            def on_hb():
                now = time.perf_counter()
                latencies.append((now - last_t[0]) * 1000.0)
                last_t[0] = now
            hb = QTimer()
            hb.setInterval(16)
            hb.timeout.connect(on_hb)
            hb.start()

            t_q0 = time.perf_counter()
            sched.start_queue()
            while sched.is_running():
                app.processEvents()
                time.sleep(0.02)
            queue_sec = round(time.perf_counter() - t_q0, 2)
            hb.stop()

            tasks_after = sched.get_all_tasks()
            statuses = {t["person_name"]: t["status"] for t in tasks_after}
            assert statuses["unverified_person"] == "Awaiting Profile Verification", f"Got {statuses}"
            assert statuses["aishu"].startswith("Completed"), f"Got {statuses}"
            assert statuses["janani"].startswith("Completed"), f"Got {statuses}"

            # Test cooling break UI & skip_break
            tm._on_break_tick(595, 600)
            app.processEvents()
            tm.grab().save(str(REPORT_DIR / "cooling_break_active.png"))
            tm._on_break_ended()

            # Test crash recovery: simulate Running task left in DB -> new scheduler recovers it
            with db_mod.get_db() as conn:
                conn.execute("UPDATE ai_tasks SET status = 'Running' WHERE person_name = 'aishu'")
            sched_recovered = LocalTaskScheduler()
            rec_statuses = {t["person_name"]: t["status"] for t in sched_recovered.get_all_tasks()}
            assert rec_statuses["aishu"] == "Interrupted", f"Expected Interrupted after crash recovery, got {rec_statuses}"

            report_txt = sched_recovered.generate_overnight_report()
            assert "Overnight AI Sorting Report" in report_txt

            tm.close()
            lat_sorted = sorted(latencies)
            n_lat = len(lat_sorted)
            metrics.update({
                "queue_100_created": 100,
                "overnight_3_tasks_sec": queue_sec,
                "peak_ram_mb": round(rss_mb(), 1),
                "latency_p50_ms": round(lat_sorted[n_lat // 2], 2) if n_lat else 0.0,
                "latency_p95_ms": round(lat_sorted[int(n_lat * 0.95)], 2) if n_lat else 0.0,
                "latency_max_ms": round(lat_sorted[-1], 2) if n_lat else 0.0,
                "crash_recovery": "ok",
            })

            (REPORT_DIR / "v3_3_metrics.json").write_text(json.dumps(metrics, indent=2))
            print("=== V3.3 NAVIGATION, PROFILE MANAGER & TASK SCHEDULER SUITE PASSED ===")
            print(json.dumps(metrics, indent=2))
        finally:
            db_mod.DB_PATH = orig_db
            ai_svc.SOURCE_DIR, ai_svc.FACE_SORTED_DIR = orig_src_svc, orig_sorted_svc
            ai_svc.AI_FACE_DIR, ai_svc.AI_FACE_EMBEDDINGS_DIR, ai_svc.AI_FACE_REVIEW_DIR = orig_ai, orig_emb, orig_rev
            media_mod.SOURCE_DIR, media_mod.FACE_SORTED_DIR = orig_msrc, orig_msort


if __name__ == "__main__":
    run_suite()
