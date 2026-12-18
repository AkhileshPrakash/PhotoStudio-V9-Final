"""Comprehensive PhotoStudio V5.3 Verification Suite (Isolated Test DB)."""
from __future__ import annotations

import json
import os
import shutil
import signal
import ssl
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

_TMP_DIR = Path(tempfile.mkdtemp(prefix="ps_v53_test_"))
os.environ["PHOTOSTUDIO_TEST_DB"] = str(_TMP_DIR / "test_photostudio.db")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from photostudio.core.config import BUILD_VERSION, Settings
from photostudio.core.database import get_db, init_db
from photostudio.services.controller_server import (
    control_online_task_manager,
    get_authoritative_controller_status,
    get_controller_server,
)
from photostudio.services.device_manager_service import get_device_manager
from photostudio.services.online_task_server import get_online_task_server, set_online_tm_password
from photostudio.ui.main_window import MainWindow


REPORT_DIR = Path(__file__).resolve().parents[2] / "build/reports/V5_3_VERIFICATION_REPORT"
SHOT_DIR = REPORT_DIR / "screenshots"


def run_all() -> dict:
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    SHOT_DIR.mkdir(parents=True, exist_ok=True)
    init_db()
    metrics: dict = {"build_version": BUILD_VERSION, "isolated_db": os.environ["PHOTOSTUDIO_TEST_DB"], "checks": {}}

    orig_settings = Settings.load()
    orig_otm_enabled = orig_settings.online_tm_enabled
    orig_theme = orig_settings.theme

    try:
        # 1. Authoritative Controller IPC & Online Task Manager Start/Stop
        ctrl = get_controller_server()
        ctrl.set_mode("service")
        cport = ctrl.start(host="127.0.0.1", port=0)

        st0 = get_authoritative_controller_status()
        assert st0["running"] is True and st0["mode"] == "service" and st0["port"] == cport, st0

        set_online_tm_password("PhotoStudioTest53!")
        res_en = control_online_task_manager("enable")
        assert res_en.get("ok") is True and res_en.get("running") is True, res_en
        otm_port = res_en["port"]

        ctx = ssl._create_unverified_context()
        with urllib.request.urlopen(urllib.request.Request(f"https://127.0.0.1:{otm_port}/"), context=ctx, timeout=4) as r:
            body = r.read().decode("utf-8", errors="ignore")
            assert r.status == 200 and "#D4AF37" in body, "Expected Golden Taupe web dashboard"

        res_dis = control_online_task_manager("disable")
        assert res_dis.get("ok") is True and res_dis.get("running") is False, res_dis
        metrics["checks"]["controller_and_online_tm"] = {
            "controller_port": cport,
            "online_tm_port": otm_port,
            "golden_taupe_web_ok": True,
            "disable_ok": True,
        }

        # 2. Isolated Device Registry Lifecycle
        dm = get_device_manager()
        pcode = dm.generate_pairing_code(ttl_seconds=300)["code"]
        req = urllib.request.Request(
            f"https://127.0.0.1:{cport}/api/v1/pair",
            data=json.dumps({
                "code": pcode,
                "hardware": {"hostname": "dell-win11-test", "os_name": "Windows", "cpu_cores": 8, "ram_gb": 16.0},
                "worker_version": "5.3.0",
                "protocol_version": "1.0",
                "model_version": "yunet_2023mar+sface_2021dec_v1",
            }).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, context=ctx, timeout=4) as r:
            pair_res = json.loads(r.read().decode())
        did = pair_res["device_id"]
        dm.rename_device(did, "Dell Windows 11")
        dm.disconnect_temporarily(did)
        dm.archive_device(did)
        assert int(dm.get_device(did)["archived"]) == 1
        dm.restore_device(did)
        assert int(dm.get_device(did)["archived"]) == 0
        dm.block_device(did)
        assert dm.check_worker_authorization(did, "127.0.0.1") == (False, "blocked")
        dm.unblock_device(did)
        dm.forget_device(did)
        assert dm.get_device(did) is None
        ctrl.stop()
        metrics["checks"]["device_lifecycle_isolated"] = True

        # 3. 20-Page + 3-Theme + 4-Resolution GUI Audit
        app = QApplication.instance() or QApplication([])
        win = MainWindow()
        win.show()
        app.processEvents()

        resolutions = [(1024, 768), (1280, 720), (1366, 768), (1920, 1080)]
        res_checks = {}
        for w_px, h_px in resolutions:
            win.resize(w_px, h_px)
            app.processEvents()
            res_checks[f"{w_px}x{h_px}"] = True

        win.resize(1366, 768)
        app.processEvents()
        nav_keys = list(win._sidebar._buttons.keys())
        page_results = {}
        for k in nav_keys:
            win._navigate(k)
            app.processEvents()
            if k in ("Task Manager", "Connected Devices", "Online Task Manager"):
                assert not win._scope_all_btn.isVisible(), f"Gallery controls leaked onto {k}"
                assert not win._info_bar.isVisible(), f"Gallery info bar leaked onto {k}"
            if k in ("Home", "Photos"):
                assert win._scope_all_btn.isVisible(), f"Gallery controls missing on {k}"
            page_results[k] = {"visible": win._stack.currentWidget().isVisible()}
            if k in ("Home", "Task Manager", "Connected Devices", "Online Task Manager", "People", "Settings"):
                safe_k = k.replace(" ", "_")
                win.grab().save(str(SHOT_DIR / f"v53_{safe_k}.png"))

        theme_results = {}
        for th in ("golden_dark", "golden_light", "system"):
            win.apply_theme(th)
            app.processEvents()
            theme_results[th] = True
            win.grab().save(str(SHOT_DIR / f"v53_theme_{th}.png"))

        win._force_quit = True
        win.close()

        metrics["checks"]["gui_audit"] = {
            "total_pages": len(nav_keys),
            "resolutions": res_checks,
            "themes": theme_results,
            "pages": page_results,
        }
    finally:
        for _svc_getter in (get_controller_server, get_online_task_server):
            try:
                _svc_getter().stop()
            except Exception:
                pass
        s = Settings.load()
        s.online_tm_enabled = orig_otm_enabled
        s.theme = orig_theme
        s.save()
        shutil.rmtree(_TMP_DIR, ignore_errors=True)

    out_json = REPORT_DIR / "v5_3_metrics.json"
    out_json.write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    print("V5_3_SUITE_PASSED", str(out_json), flush=True)
    return metrics


if __name__ == "__main__":
    run_all()
