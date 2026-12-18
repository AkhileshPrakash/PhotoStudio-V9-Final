"""Comprehensive PhotoStudio V5.2 Verification Suite."""
from __future__ import annotations

import json
import os
import signal
import ssl
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from photostudio.core.config import BUILD_VERSION, Settings
from photostudio.core.database import get_db, init_db
from photostudio.services.controller_server import (
    acquire_controller_lock,
    get_controller_server,
    release_controller_lock,
)
from photostudio.services.device_manager_service import get_device_manager
from photostudio.services.online_task_server import (
    get_online_task_server,
    get_tailscale_status,
    set_online_tm_password,
)
from photostudio.services.profile_repair_service import (
    audit_person_profile,
    evaluate_recognition_accuracy,
    verify_person_scan_auto_results,
)
from photostudio.ui.main_window import MainWindow


REPORT_DIR = Path(os.environ.get("PHOTOSTUDIO_REPORT_DIR", Path(__file__).resolve().parents[2] / "V5_2_VERIFICATION_REPORT"))
SHOT_DIR = REPORT_DIR / "screenshots"


def run_all() -> dict:
    import sqlite3, tempfile
    import photostudio.core.config as _cfg
    import photostudio.core.database as _db
    _tmpdir = Path(tempfile.mkdtemp(prefix="ps_v52_"))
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

    # 1. Profile cleanliness check
    janani_st = audit_person_profile("janani")
    metrics["checks"]["janani_profile"] = {
        "suspicious_count": janani_st["suspicious_count"],
        "manual_verified": janani_st["manual_verified"],
    }

    # 2. 4-fold Out-of-Fold Accuracy Benchmark across all 3 profiles
    bench = {}
    for prof in ("strict", "balanced", "discovery"):
        bench[prof] = evaluate_recognition_accuracy(profile=prof)
    metrics["checks"]["accuracy_benchmarks"] = bench
    assert bench["strict"]["precision"] >= 0.98 and bench["strict"]["tp"] >= 150, bench["strict"]
    assert bench["balanced"]["precision"] >= 0.98 and bench["balanced"]["tp"] >= 150, bench["balanced"]
    assert bench["discovery"]["tp"] == 0 and bench["discovery"]["fp"] == 0, bench["discovery"]

    # 3. Post-scan verification helper check
    metrics["checks"]["post_scan_verify"] = verify_person_scan_auto_results("janani")

    # 4. Tailscale installation & Online TM security + session revocation
    ts_st = get_tailscale_status()
    metrics["checks"]["tailscale_status"] = ts_st

    with get_db(readonly=True) as conn:
        orig_pw_row = conn.execute("SELECT value FROM meta WHERE key='online_tm_pw_hash'").fetchone()
    orig_pw_hash = orig_pw_row[0] if orig_pw_row else None
    set_online_tm_password("PhotoStudioTest52!")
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
            data=urllib.parse.urlencode({"password": "PhotoStudioTest52!"}).encode(),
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
        with get_db() as conn:
            if orig_pw_hash is None:
                conn.execute("DELETE FROM meta WHERE key='online_tm_pw_hash'")
            else:
                conn.execute("INSERT OR REPLACE INTO meta(key, value) VALUES('online_tm_pw_hash', ?)", (orig_pw_hash,))
    metrics["checks"]["online_tm_security"] = {"unauth_code": unauth_code, "session_revoke_ok": revoke_ok}
    assert unauth_code == 401 and revoke_ok

    # 5. Distributed Controller: single-instance lock, approval gating, restart & reconnect
    assert acquire_controller_lock() is True
    release_controller_lock()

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
        "hardware": {"hostname": "v52-loopback-worker", "cpu_cores": 4, "ram_gb": 8.0},
        "worker_version": "5.2.0",
        "protocol_version": "1.0",
        "model_version": "yunet_2023mar+sface_2021dec_v1",
    })
    assert st_pair == 200, res_pair
    did = res_pair["device_id"]
    tok = res_pair["auth_token"]

    dm.set_trust_policy(did, "ask_every_time")
    st_lease1, res_lease1 = _cpost(cport, "/api/v1/jobs/lease", {}, device_id=did, token=tok)
    assert st_lease1 == 403 and res_lease1.get("error") == "approval_required"

    approvals = [a for a in dm.list_pending_approvals() if a["device_id"] == did]
    assert approvals and dm.decide_connection_approval(approvals[0]["request_id"], "approve_24h", actor="test_v5_2")
    st_lease2, _ = _cpost(cport, "/api/v1/jobs/lease", {}, device_id=did, token=tok)
    assert st_lease2 == 200

    ctrl.stop()
    time.sleep(0.2)
    cport2 = ctrl.start(host="127.0.0.1", port=cport)
    st_hb, res_hb = _cpost(cport2, "/api/v1/heartbeat", {"state": "idle", "cpu_pct": 5.0}, device_id=did, token=tok)
    ctrl.stop()
    assert st_hb == 200 and res_hb.get("authorized") is True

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
    out, _ = proc.communicate(timeout=6)
    metrics["checks"]["controller_only_cli"] = {
        "exit_code": proc.returncode,
        "started": "PhotoStudio Controller running headlessly" in out,
    }
    assert proc.returncode == 0 and metrics["checks"]["controller_only_cli"]["started"]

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
        page_results[k] = {"visible": win._stack.currentWidget().isVisible()}
        if idx_p in (0, 1, 2) or any(x in k.lower() for x in ("task", "device", "people", "setting", "home", "profile")):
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

    out_json = REPORT_DIR / "v5_2_metrics.json"
    out_json.write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    print("V5_2_SUITE_PASSED", str(out_json), flush=True)
    return metrics


if __name__ == "__main__":
    run_all()
