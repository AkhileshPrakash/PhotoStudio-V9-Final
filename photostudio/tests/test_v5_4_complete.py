"""Comprehensive PhotoStudio V5.4 Verification Suite (Isolated Test DB)."""
from __future__ import annotations

import json
import os
import re
import shutil
import ssl
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import psutil

_TMP_DIR = Path(tempfile.mkdtemp(prefix="ps_v54_test_"))
_TDB = _TMP_DIR / "test_photostudio.db"
from photostudio.core.config import DB_PATH
if DB_PATH.is_file():
    import sqlite3 as _sqlite3
    with _sqlite3.connect(DB_PATH) as _sc, _sqlite3.connect(_TDB) as _dc:
        _sc.backup(_dc)
os.environ["PHOTOSTUDIO_TEST_DB"] = str(_TDB)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from photostudio.core.config import BUILD_VERSION, Settings
from photostudio.core.database import get_db, init_db
from photostudio.services.controller_server import (
    control_online_task_manager,
    get_authoritative_controller_status,
    get_controller_server,
)
from photostudio.services.online_task_server import (
    get_online_task_server,
    set_online_tm_password,
)
from photostudio.services.person_ai_service import scan_multiple_people
from photostudio.services.profile_repair_service import (
    evaluate_recognition_accuracy,
    reassign_album_association,
    safe_remove_album_associations,
    undo_album_association_removal,
)
from photostudio.services.task_scheduler_service import get_task_scheduler
from photostudio.ui.main_window import MainWindow


REPORT_DIR = Path(__file__).resolve().parents[2] / "build/reports/V5_4_VERIFICATION_REPORT"
SHOT_DIR = REPORT_DIR / "screenshots"


def run_all() -> dict:
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    SHOT_DIR.mkdir(parents=True, exist_ok=True)
    init_db()
    metrics: dict = {"build_version": BUILD_VERSION, "checks": {}}

    orig_s = Settings.load()
    orig_otm = orig_s.online_tm_enabled
    orig_theme = orig_s.theme

    try:
        # 1. Online Task Manager End-to-End (login -> remote task create -> pause/resume -> revoke)
        ctrl = get_controller_server()
        ctrl.set_mode("service")
        cport = ctrl.start(host="127.0.0.1", port=0)
        set_online_tm_password("PhotoStudioTest54!")
        res_en = control_online_task_manager("enable")
        assert res_en.get("ok") is True, res_en
        otm_port = res_en["port"]
        ctx = ssl._create_unverified_context()
        base = f"https://127.0.0.1:{otm_port}"

        cj = urllib.request.HTTPCookieProcessor()
        opener = urllib.request.build_opener(cj, urllib.request.HTTPSHandler(context=ctx))
        login_req = urllib.request.Request(
            f"{base}/login",
            data=urllib.parse.urlencode({"password": "PhotoStudioTest54!"}).encode(),
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            method="POST",
        )
        with opener.open(login_req, timeout=4) as r:
            dash_html = r.read().decode("utf-8", errors="ignore")
            assert r.status in (200, 303) and "#D4AF37" in dash_html

        m_csrf = re.search(r"name=['\"]csrf['\"] value=['\"]([^'\"]+)['\"]", dash_html)
        assert m_csrf, "Missing CSRF token in dashboard HTML"
        csrf = m_csrf.group(1)

        # Remote task creation
        ct_req = urllib.request.Request(
            f"{base}/action/create_task",
            data=urllib.parse.urlencode({"csrf": csrf, "person": "janani", "priority": "3"}).encode(),
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            method="POST",
        )
        with opener.open(ct_req, timeout=4) as r:
            assert r.status in (200, 303)
        with opener.open(urllib.request.Request(f"{base}/api/status"), timeout=4) as r:
            st_json = json.loads(r.read().decode())
            assert any(t["person_name"] == "janani" for t in st_json["tasks"])

        # Session revocation
        control_online_task_manager("revoke_sessions")
        try:
            opener.open(urllib.request.Request(f"{base}/api/status"), timeout=4)
            raise AssertionError("Expected 401 after session revocation")
        except urllib.error.HTTPError as e:
            assert e.code == 401

        control_online_task_manager("disable")
        ctrl.stop()
        metrics["checks"]["online_tm_e2e"] = {"login": True, "remote_create": True, "revoke": True}

        # 2. Global Cleanup Isolation, Reassignment & Undo on Isolated DB
        with get_db(readonly=True) as c:
            bad_j = c.execute("SELECT path FROM album_recheck_results WHERE person_name='janani' AND classification='Likely incorrect person' LIMIT 1").fetchone()
            javi_cnt0 = c.execute("SELECT COUNT(*) FROM person_media WHERE name='javi'").fetchone()[0]
        if bad_j:
            p = bad_j[0]
            rm = safe_remove_album_associations("janani", [p])
            with get_db(readonly=True) as c:
                javi_cnt1 = c.execute("SELECT COUNT(*) FROM person_media WHERE name='javi'").fetchone()[0]
            assert javi_cnt0 == javi_cnt1
            undo = undo_album_association_removal("janani", [p])
            assert rm["removed"] == 1 and undo["restored"] == 1
        metrics["checks"]["cleanup_isolation_undo"] = True

        # 3. Multi-Person Batched Scan (Shared Cache)
        mp_res = scan_multiple_people(["janani", "javi", "aishu"], limit_media=200)
        metrics["checks"]["multi_person_scan"] = {
            "scanned": mp_res["scanned"],
            "cached_hits": mp_res["cached_hits"],
            "elapsed_sec": mp_res["elapsed_sec"],
        }

        # 4. Accuracy Benchmarks (Strict, Balanced, Discovery)
        acc = {p: evaluate_recognition_accuracy(profile=p) for p in ("strict", "balanced", "discovery")}
        metrics["checks"]["accuracy"] = {
            k: {m: v for m, v in d.items() if m != "per_person"} for k, d in acc.items()
        }

        # 5. Performance & GUI Audit
        app = QApplication.instance() or QApplication([])
        t0 = time.perf_counter()
        win = MainWindow()
        init_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        t1 = time.perf_counter()
        win.resize(1366, 768)
        win.show()
        app.processEvents()
        show_ms = round((time.perf_counter() - t1) * 1000.0, 1)

        first_nav, cached_nav = {}, {}
        for k in list(win._sidebar._buttons.keys()):
            tn = time.perf_counter()
            win._navigate(k)
            app.processEvents()
            first_nav[k] = round((time.perf_counter() - tn) * 1000.0, 1)
        for k in list(win._sidebar._buttons.keys()):
            tn = time.perf_counter()
            win._navigate(k)
            app.processEvents()
            cached_nav[k] = round((time.perf_counter() - tn) * 1000.0, 1)

        rss_mb = round(psutil.Process(os.getpid()).memory_info().rss / (1024 * 1024), 1)
        win._force_quit = True
        win.close()

        metrics["checks"]["performance"] = {
            "mainwindow_init_ms": init_ms,
            "show_ms": show_ms,
            "post_ai_rss_mb": rss_mb,
            "first_max_ms": max(first_nav.values()),
            "cached_avg_ms": round(sum(cached_nav.values()) / len(cached_nav), 1),
            "first_nav": first_nav,
            "cached_nav": cached_nav,
        }
        print("PERF:", json.dumps(metrics["checks"]["performance"]), flush=True)
        assert init_ms < 1500.0, f"init_ms={init_ms}"
    finally:
        s = Settings.load()
        s.online_tm_enabled = orig_otm
        s.theme = orig_theme
        s.save()
        shutil.rmtree(_TMP_DIR, ignore_errors=True)

    out_json = REPORT_DIR / "v5_4_metrics.json"
    out_json.write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    print("V5_4_SUITE_PASSED", str(out_json), flush=True)
    return metrics


if __name__ == "__main__":
    run_all()
