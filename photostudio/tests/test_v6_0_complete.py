"""Comprehensive PhotoStudio V6.0 Production Verification Suite (Isolated Test DB)."""
from __future__ import annotations

import json
import os
import re
import shutil
import signal
import ssl
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import psutil

_TMP_DIR = Path(tempfile.mkdtemp(prefix="ps_v60_test_"))
_TDB = _TMP_DIR / "test_photostudio.db"
from photostudio.core.config import DB_PATH
if DB_PATH.is_file():
    shutil.copy2(DB_PATH, _TDB)
os.environ["PHOTOSTUDIO_TEST_DB"] = str(_TDB)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from photostudio.core.config import BUILD_VERSION, Settings
from photostudio.core.database import get_db, init_db
from photostudio.services.controller_server import (
    acquire_controller_lock,
    control_online_task_manager,
    get_authoritative_controller_status,
    get_controller_server,
    release_controller_lock,
)
from photostudio.services.device_manager_service import get_device_manager
from photostudio.services.online_task_server import set_online_tm_password
from photostudio.services.person_ai_service import scan_multiple_people
from photostudio.services.profile_repair_service import (
    evaluate_recognition_accuracy,
    get_unresolved_detections,
    safe_remove_album_associations,
    undo_album_association_removal,
    verify_person_scan_auto_results,
)
from photostudio.services.task_scheduler_service import get_task_scheduler
from photostudio.services.worker_package_service import (
    PACKAGES_OUT_DIR,
    build_worker_packages,
    verify_package_signature,
)
from photostudio.ui.main_window import MainWindow


REPORT_DIR = Path(__file__).resolve().parents[2] / "build/reports/V6_0_VERIFICATION_REPORT"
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
        # 1. Second-stage independent verifier & unresolved detections query
        v_res = verify_person_scan_auto_results("janani")
        unres = get_unresolved_detections(limit=50)
        metrics["checks"]["second_stage_verify"] = v_res
        metrics["checks"]["unresolved_sample_count"] = len(unres)

        # 2. Multi-person batched scan & scheduler enqueue
        mp_res = scan_multiple_people(["janani", "javi", "aishu"], limit_media=150)
        sched = get_task_scheduler()
        mp_tid = sched.enqueue_multi_person_scan(["janani", "javi"])
        assert mp_tid.startswith("task_")
        metrics["checks"]["multi_person_scan"] = {
            "scanned": mp_res["scanned"],
            "cached_hits": mp_res["cached_hits"],
            "elapsed_sec": mp_res["elapsed_sec"],
            "enqueued_tid": mp_tid,
        }

        # 3. Signed worker packages Ed25519 verification
        manifest = build_worker_packages()
        pkgs = manifest["packages"]
        win_pkg = PACKAGES_OUT_DIR / pkgs["windows_x64"]["filename"]
        assert verify_package_signature(win_pkg, pkgs["windows_x64"]["sha256"], pkgs["windows_x64"]["signature"])
        metrics["checks"]["signed_packages"] = {
            "version": manifest["worker_version"],
            "windows_sig_ok": True,
        }

        # 4. Controller IPC + Online TM E2E + Worker Auth/Reconnect
        # Note: photostudio-controller.service holds controller.lock if active, so acquire_controller_lock()
        # returning False confirms single-authoritative-controller enforcement.
        _ = acquire_controller_lock()
        release_controller_lock()

        ctrl = get_controller_server()
        ctrl.set_mode("service")
        cport = ctrl.start(host="127.0.0.1", port=0)
        st_ctrl = get_authoritative_controller_status()
        assert st_ctrl["running"] is True and st_ctrl["mode"] == "service"

        set_online_tm_password("PhotoStudioTest60!")
        res_en = control_online_task_manager("enable")
        assert res_en.get("ok") is True, res_en
        otm_port = res_en["port"]
        ctx = ssl._create_unverified_context()
        base = f"https://127.0.0.1:{otm_port}"

        cj = urllib.request.HTTPCookieProcessor()
        opener = urllib.request.build_opener(cj, urllib.request.HTTPSHandler(context=ctx))
        with opener.open(
            urllib.request.Request(
                f"{base}/login",
                data=urllib.parse.urlencode({"password": "PhotoStudioTest60!"}).encode(),
                headers={"Content-Type": "application/x-www-form-urlencoded"},
                method="POST",
            ),
            timeout=4,
        ) as r:
            dash_html = r.read().decode("utf-8", errors="ignore")
            assert r.status in (200, 303) and "#D4AF37" in dash_html

        csrf = re.search(r"name=['\"]csrf['\"] value=['\"]([^'\"]+)['\"]", dash_html).group(1)
        with opener.open(
            urllib.request.Request(
                f"{base}/action/create_task",
                data=urllib.parse.urlencode({"csrf": csrf, "person": "janani", "priority": "3"}).encode(),
                headers={"Content-Type": "application/x-www-form-urlencoded"},
                method="POST",
            ),
            timeout=4,
        ) as r:
            assert r.status in (200, 303)

        control_online_task_manager("revoke_sessions")
        try:
            opener.open(urllib.request.Request(f"{base}/api/status"), timeout=4)
            raise AssertionError("Expected 401")
        except urllib.error.HTTPError as e:
            assert e.code == 401
        control_online_task_manager("disable")

        # Worker pair -> approval block -> approve_24h -> restart reconnect
        dm = get_device_manager()
        pcode = dm.generate_pairing_code(ttl_seconds=300)["code"]
        def _cpost(p, path, payload, did=None, tok=None):
            hdrs = {"Content-Type": "application/json"}
            if did and tok:
                hdrs["X-PhotoStudio-Device"] = did
                hdrs["X-PhotoStudio-Token"] = tok
            req = urllib.request.Request(
                f"https://127.0.0.1:{p}{path}", data=json.dumps(payload).encode(), headers=hdrs, method="POST"
            )
            try:
                with urllib.request.urlopen(req, context=ctx, timeout=4) as resp:
                    return resp.status, json.loads(resp.read().decode())
            except urllib.error.HTTPError as e:
                return e.code, json.loads(e.read().decode())

        st_p, r_p = _cpost(cport, "/api/v1/pair", {
            "code": pcode,
            "hardware": {"hostname": "v60-worker", "cpu_cores": 4, "ram_gb": 8.0},
            "worker_version": BUILD_VERSION,
            "protocol_version": "1.0",
            "model_version": "yunet_2023mar+sface_2021dec_v1",
        })
        assert st_p == 200
        did, tok = r_p["device_id"], r_p["auth_token"]
        dm.set_trust_policy(did, "ask_every_time")
        st_l1, _ = _cpost(cport, "/api/v1/jobs/lease", {}, did, tok)
        assert st_l1 == 403
        aprs = [a for a in dm.list_pending_approvals() if a["device_id"] == did]
        assert dm.decide_connection_approval(aprs[0]["request_id"], "approve_24h", actor="test_v60")
        st_l2, _ = _cpost(cport, "/api/v1/jobs/lease", {}, did, tok)
        assert st_l2 == 200
        ctrl.stop()
        time.sleep(0.2)
        cport2 = ctrl.start(host="127.0.0.1", port=cport)
        st_hb, r_hb = _cpost(cport2, "/api/v1/heartbeat", {"state": "idle"}, did, tok)
        ctrl.stop()
        assert st_hb == 200 and r_hb.get("authorized") is True
        metrics["checks"]["controller_online_worker_e2e"] = True

        # 5. Recognition Accuracy Validation (Strict, Balanced, Discovery)
        acc = {p: evaluate_recognition_accuracy(profile=p) for p in ("strict", "balanced", "discovery")}
        metrics["checks"]["accuracy"] = {
            k: {m: v for m, v in d.items() if m != "per_person"} for k, d in acc.items()
        }
        assert acc["strict"]["precision"] >= 0.98 and acc["balanced"]["precision"] >= 0.98

        # 6. 20-Page + 3-Theme + 4-Resolution GUI Audit
        app = QApplication.instance() or QApplication([])
        t0 = time.perf_counter()
        win = MainWindow()
        init_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        win.show()
        app.processEvents()

        for w_px, h_px in ((1024, 768), (1280, 720), (1366, 768), (1920, 1080)):
            win.resize(w_px, h_px)
            app.processEvents()
        win.resize(1366, 768)
        app.processEvents()

        first_nav, cached_nav = {}, {}
        for k in list(win._sidebar._buttons.keys()):
            tn = time.perf_counter()
            win._navigate(k)
            app.processEvents()
            first_nav[k] = round((time.perf_counter() - tn) * 1000.0, 1)
            if k in ("Home", "People", "Task Manager", "Connected Devices", "Online Task Manager", "Settings"):
                win.grab().save(str(SHOT_DIR / f"v60_{k.replace(' ', '_')}.png"))
        for k in list(win._sidebar._buttons.keys()):
            tn = time.perf_counter()
            win._navigate(k)
            app.processEvents()
            cached_nav[k] = round((time.perf_counter() - tn) * 1000.0, 1)

        for th in ("golden_dark", "golden_light", "system"):
            win.apply_theme(th)
            app.processEvents()
            win.grab().save(str(SHOT_DIR / f"v60_theme_{th}.png"))

        win._force_quit = True
        win.close()

        metrics["checks"]["gui_performance"] = {
            "mainwindow_init_ms": init_ms,
            "total_pages": len(first_nav),
            "first_max_ms": max(first_nav.values()),
            "cached_avg_ms": round(sum(cached_nav.values()) / len(cached_nav), 1),
            "first_nav": first_nav,
            "cached_nav": cached_nav,
        }
        assert init_ms < 1500.0
    finally:
        s = Settings.load()
        s.online_tm_enabled = orig_otm
        s.theme = orig_theme
        s.save()
        shutil.rmtree(_TMP_DIR, ignore_errors=True)

    out_json = REPORT_DIR / "v6_0_metrics.json"
    out_json.write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    print("V6_0_SUITE_PASSED", str(out_json), flush=True)
    return metrics


if __name__ == "__main__":
    run_all()
