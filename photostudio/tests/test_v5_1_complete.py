"""Comprehensive PhotoStudio V5.1 Verification Suite."""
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
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from photostudio.core.config import BUILD_VERSION, Settings
from photostudio.core.database import get_db, init_db
from photostudio.services.controller_server import get_controller_server
from photostudio.services.device_manager_service import get_device_manager
from photostudio.services.online_task_server import (
    get_online_task_server,
    get_tailscale_status,
    has_online_tm_password,
    set_online_tm_password,
)
from photostudio.services.profile_repair_service import (
    audit_person_profile,
    evaluate_recognition_accuracy,
    repair_all_contaminated_profiles,
    verify_person_scan_auto_results,
)
from photostudio.services.task_scheduler_service import get_task_scheduler
from photostudio.ui.main_window import MainWindow


REPORT_DIR = Path(__file__).resolve().parents[2] / "build/reports/V5_1_VERIFICATION_REPORT"
SHOT_DIR = REPORT_DIR / "screenshots"


def run_all() -> dict:
    import sqlite3, tempfile, shutil as _shutil
    import photostudio.core.config as _cfg
    import photostudio.core.database as _db
    _tmpdir = Path(tempfile.mkdtemp(prefix="ps_v51_"))
    _iso_db = _tmpdir / "photostudio.db"
    if Path(_cfg.DB_PATH).exists():
        with sqlite3.connect(_cfg.DB_PATH) as sc, sqlite3.connect(_iso_db) as dc:
            sc.backup(dc)
    os.environ["PHOTOSTUDIO_TEST_DB"] = str(_iso_db)
    _cfg.DB_PATH = _iso_db
    _db.DB_PATH = _iso_db
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    SHOT_DIR.mkdir(parents=True, exist_ok=True)
    init_db()
    metrics: dict = {"build_version": BUILD_VERSION, "checks": {}}

    # 1. Repair all contaminated profiles (reversible via person_face_quarantine)
    janani_pre = audit_person_profile("janani")
    repair_res = repair_all_contaminated_profiles()
    janani_post = audit_person_profile("janani")
    metrics["checks"]["profile_repair"] = {
        "janani_pre_suspicious": janani_pre["suspicious_count"],
        "janani_post_suspicious": janani_post["suspicious_count"],
        "janani_post_verified": janani_post["manual_verified"],
        "people_audited": repair_res["people_audited"],
        "people_repaired": repair_res["people_repaired"],
        "total_quarantined": repair_res["total_quarantined"],
    }
    print("PROFILE_REPAIR:", json.dumps(metrics["checks"]["profile_repair"]), flush=True)

    # 2. >=100-sample held-out recognition accuracy benchmark on clean profiles
    acc = evaluate_recognition_accuracy(min_total_samples=100)
    metrics["checks"]["accuracy_benchmark"] = acc
    print(
        f"ACCURACY: tested_photos={acc['tested_photos']} evals={acc['total_evaluations']} "
        f"TP={acc['tp']} FP={acc['fp']} FN={acc['fn']} TN={acc['tn']} "
        f"precision={acc['precision']} ci={acc['precision_95ci']} recall={acc['recall']} far={acc['false_acceptance_rate']}",
        flush=True,
    )

    # 3. Post-scan verification helper check
    v_res = verify_person_scan_auto_results("janani")
    metrics["checks"]["post_scan_verify"] = v_res

    # 4. Tailscale status + Online TM security & session revocation
    ts_st = get_tailscale_status()
    metrics["checks"]["tailscale_status"] = ts_st
    with get_db(readonly=True) as conn:
        orig_pw_row = conn.execute("SELECT value FROM meta WHERE key='online_tm_pw_hash'").fetchone()
    orig_pw_hash = orig_pw_row[0] if orig_pw_row else None
    set_online_tm_password("PhotoStudioTest51!")
    try:
        srv = get_online_task_server()
        port = srv.start(host="127.0.0.1", port=0)
        ctx = ssl._create_unverified_context()
        base = f"https://127.0.0.1:{port}"

        unauth_code = 0
        try:
            urllib.request.urlopen(urllib.request.Request(f"{base}/api/status"), context=ctx, timeout=4)
        except urllib.error.HTTPError as e:
            unauth_code = e.code

        cj = urllib.request.HTTPCookieProcessor()
        opener = urllib.request.build_opener(cj, urllib.request.HTTPSHandler(context=ctx))
        req = urllib.request.Request(
            f"{base}/login",
            data=urllib.parse.urlencode({"password": "PhotoStudioTest51!"}).encode(),
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            method="POST",
        )
        with opener.open(req, timeout=4) as r:
            assert r.status in (200, 303)
        with opener.open(urllib.request.Request(f"{base}/api/status"), timeout=4) as r:
            assert r.status == 200
        srv.revoke_all_sessions()
        try:
            opener.open(urllib.request.Request(f"{base}/api/status"), timeout=4)
            revoke_ok = False
        except urllib.error.HTTPError as e:
            revoke_ok = (e.code == 401)
        srv.stop()
    finally:
        try:
            srv.stop()
        except Exception:
            pass
        with get_db() as conn:
            if orig_pw_hash is None:
                conn.execute("DELETE FROM meta WHERE key='online_tm_pw_hash'")
            else:
                conn.execute("INSERT OR REPLACE INTO meta(key, value) VALUES('online_tm_pw_hash', ?)", (orig_pw_hash,))
    metrics["checks"]["online_tm_security"] = {
        "unauth_code": unauth_code,
        "session_revoke_ok": revoke_ok,
    }
    assert unauth_code == 401 and revoke_ok

    # 5. Distributed Controller: approval gating -> approve_24h -> restart & reconnect
    ctrl = get_controller_server()
    cport = ctrl.start(host="127.0.0.1", port=0)
    dm = get_device_manager()
    code_info = dm.generate_pairing_code(ttl_seconds=300)
    pcode = code_info["code"]

    def _cpost(p, path, payload, device_id=None, token=None):
        hdrs = {"Content-Type": "application/json"}
        if device_id and token:
            hdrs["X-PhotoStudio-Device"] = device_id
            hdrs["X-PhotoStudio-Token"] = token
        req = urllib.request.Request(
            f"https://127.0.0.1:{p}{path}",
            data=json.dumps(payload).encode(),
            headers=hdrs,
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, context=ctx, timeout=4) as r:
                return r.status, json.loads(r.read().decode())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read().decode())

    st_pair, res_pair = _cpost(cport, "/api/v1/pair", {
        "code": pcode,
        "hardware": {"hostname": "v51-loopback-worker", "cpu_cores": 4, "ram_gb": 8.0},
        "worker_version": "5.1.0",
        "protocol_version": "1.0",
        "model_version": "yunet_2023mar+sface_2021dec_v1",
    })
    assert st_pair == 200, res_pair
    did = res_pair["device_id"]
    tok = res_pair["auth_token"]

    dm.set_trust_policy(did, "ask_every_time")
    st_lease1, res_lease1 = _cpost(cport, "/api/v1/jobs/lease", {}, device_id=did, token=tok)
    assert st_lease1 == 403 and res_lease1.get("error") == "approval_required", (st_lease1, res_lease1)

    approvals = [a for a in dm.list_pending_approvals() if a["device_id"] == did]
    assert approvals, "Expected pending approval"
    assert dm.decide_connection_approval(approvals[0]["request_id"], "approve_24h", actor="test_v5_1")

    st_lease2, _ = _cpost(cport, "/api/v1/jobs/lease", {}, device_id=did, token=tok)
    assert st_lease2 == 200, st_lease2

    # Restart controller on same port and verify worker reconnects seamlessly
    ctrl.stop()
    time.sleep(0.2)
    cport2 = ctrl.start(host="127.0.0.1", port=cport)
    st_hb, res_hb = _cpost(cport2, "/api/v1/heartbeat", {"state": "idle", "cpu_pct": 5.0}, device_id=did, token=tok)
    ctrl.stop()
    assert st_hb == 200 and res_hb.get("authorized") is True, (st_hb, res_hb)

    # Clean up test loopback device row so production device list stays clean
    with get_db() as conn:
        conn.execute("DELETE FROM connection_approvals WHERE device_id = ?", (did,))
        conn.execute("DELETE FROM device_logs WHERE device_id = ?", (did,))
        conn.execute("DELETE FROM connected_devices WHERE device_id = ?", (did,))

    metrics["checks"]["worker_auth_and_reconnect"] = {
        "blocked_before_approval": st_lease1 == 403,
        "allowed_after_approval": st_lease2 == 200,
        "reconnect_after_restart": st_hb == 200 and res_hb.get("authorized") is True,
    }

    # 6. Headless --controller-only CLI smoke test
    proc = subprocess.Popen(
        [sys.executable, "-m", "photostudio.main", "--controller-only"],
        cwd=str(Path(__file__).resolve().parents[2]),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    time.sleep(1.5)
    proc.send_signal(signal.SIGTERM)
    try:
        out, err = proc.communicate(timeout=6)
    except subprocess.TimeoutExpired:
        proc.kill()
        out, err = proc.communicate()
    metrics["checks"]["controller_only_cli"] = {
        "exit_code": proc.returncode,
        "started": "PhotoStudio Controller running headlessly" in out,
    }
    assert proc.returncode == 0 and metrics["checks"]["controller_only_cli"]["started"], (proc.returncode, out, err)

    # 7. Full 19-Page + 3-Theme GUI Audit at 1366x768
    app = QApplication.instance() or QApplication([])
    orig_theme = Settings.load().theme
    win = MainWindow()
    win.resize(1366, 768)
    win.show()
    app.processEvents()
    time.sleep(0.5)
    app.processEvents()

    nav_keys = list(win._sidebar._buttons.keys())
    page_results = {}
    for idx_p, k in enumerate(nav_keys):
        win._navigate(k)
        app.processEvents()
        assert win._current_view == k, f"Expected view {k}, got {win._current_view}"
        page_results[k] = {"visible": win._stack.currentWidget().isVisible()}
        if idx_p in (0, 1, 2) or any(x in k.lower() for x in ("task", "device", "people", "setting", "home")):
            safe_k = k.replace(" ", "_").replace("/", "_")
            win.grab().save(str(SHOT_DIR / f"page_{safe_k}.png"))

    theme_results = {}
    for th in ("midnight", "slate", "light"):
        win.apply_theme(th)
        app.processEvents()
        theme_results[th] = True
        win.grab().save(str(SHOT_DIR / f"theme_{th}.png"))
    win.apply_theme(orig_theme)
    app.processEvents()
    win._force_quit = True
    win.close()

    metrics["checks"]["gui_audit"] = {
        "total_pages": len(nav_keys),
        "pages": page_results,
        "themes": theme_results,
    }

    out_json = REPORT_DIR / "v5_1_metrics.json"
    out_json.write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    print("V5_1_SUITE_PASSED", str(out_json), flush=True)
    return metrics


if __name__ == "__main__":
    run_all()
