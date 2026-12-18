"""PhotoStudio V5.0 Regression, Accuracy Repair, Strict Face-ID & Online Task Manager Suite."""
from __future__ import annotations

import http.cookiejar
import json
import os
import re
import shutil
import ssl
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "xcb")

import numpy as np
from PySide6.QtWidgets import QApplication

REPORT_DIR = Path(__file__).resolve().parents[2] / "build/reports/V5_0_VERIFICATION_REPORT"
REPORT_DIR.mkdir(parents=True, exist_ok=True)


def run_v5_tests():
    import photostudio.core.config as cfg
    import photostudio.core.database as db_mod
    import photostudio.services.device_manager_service as dm_mod
    import photostudio.services.task_scheduler_service as tss
    import photostudio.services.online_task_server as ots
    import photostudio.services.profile_repair_service as prs
    import photostudio.services.person_ai_service as pas

    real_db = cfg.DB_PATH
    tmpdir = Path(tempfile.mkdtemp(prefix="ps_v50_"))
    iso_db = tmpdir / "photostudio.db"
    shutil.copy2(real_db, iso_db)

    os.environ["PHOTOSTUDIO_TEST_DB"] = str(iso_db)
    cfg.DB_PATH = iso_db
    db_mod.DB_PATH = iso_db
    db_mod.init_db()
    dm_mod._device_mgr = None
    tss._scheduler = None
    ots._online_srv = None

    app = QApplication.instance() or QApplication(sys.argv)
    metrics = {}

    # ── 1. Before-Repair Accuracy & Contamination Audit (Janani) ─────────
    eval_before = prs.evaluate_recognition_accuracy(["janani", "javi", "aishu"], max_per_person=30)
    metrics["accuracy_before_repair"] = eval_before

    audit_jan = prs.audit_person_profile("janani")
    metrics["janani_audit_before"] = {
        "total_refs": audit_jan["total_refs"],
        "suspicious_count": audit_jan["suspicious_count"],
        "conflict_count": audit_jan["conflict_count"],
    }
    assert audit_jan["suspicious_count"] > 0

    q_res = prs.quarantine_contaminated_references("janani")
    metrics["janani_quarantined"] = q_res

    eval_after = prs.evaluate_recognition_accuracy(["janani", "javi", "aishu"], max_per_person=30)
    metrics["accuracy_after_repair"] = eval_after

    # ── 2. Strict Face-Level Identity Regression ─────────────────────────
    e0 = np.ones(128, dtype=np.float32); e0 /= np.linalg.norm(e0)
    e1 = -np.ones(128, dtype=np.float32); e1 /= np.linalg.norm(e1)
    grp_path = str(tmpdir / "group_janani_javi.jpg")
    Path(grp_path).write_bytes(b"fake")
    pas.select_reference_faces("janani", grp_path, [{"face_idx": 0, "embedding": e0}])
    pas.select_reference_faces("javi", grp_path, [{"face_idx": 1, "embedding": e1}])
    with db_mod.get_db(readonly=True) as conn:
        jan_faces = conn.execute("SELECT face_idx FROM person_face_refs WHERE person_name='janani' AND source_path=?", (grp_path,)).fetchall()
        jav_faces = conn.execute("SELECT face_idx FROM person_face_refs WHERE person_name='javi' AND source_path=?", (grp_path,)).fetchall()
    assert jan_faces == [(0,)] and jav_faces == [(1,)], (jan_faces, jav_faces)
    metrics["strict_face_level_identity"] = "ok"

    # ── 3. Safe Album Removal Preserves Original & Other People ──────────
    orig_app = prs.APP_DIR
    prs.APP_DIR = tmpdir / "app"
    with db_mod.get_db() as conn:
        conn.execute("INSERT OR IGNORE INTO person_media(name, path) VALUES('janani', 'shared_sample.jpg')")
        conn.execute("INSERT OR IGNORE INTO person_media(name, path) VALUES('aishu', 'shared_sample.jpg')")
    rem_res = prs.safe_remove_album_associations("janani", ["shared_sample.jpg"])
    assert rem_res["removed"] == 1
    with db_mod.get_db(readonly=True) as conn:
        still_aishu = conn.execute("SELECT 1 FROM person_media WHERE name='aishu' AND path='shared_sample.jpg'").fetchone()
    assert still_aishu is not None, "Shared original association for other person must be preserved"
    prs.APP_DIR = orig_app
    metrics["safe_album_removal"] = "ok"

    # ── 4. Online Task Manager HTTPS Auth, CSRF, Task Sync & Remote Approval
    ots.set_online_tm_password("TestV5Pass!99")
    srv = ots.get_online_task_server()
    oport = srv.start(host="127.0.0.1", port=0)
    import atexit
    atexit.register(srv.stop)

    ssl_ctx = ssl.create_default_context()
    ssl_ctx.check_hostname = False
    ssl_ctx.verify_mode = ssl.CERT_NONE

    # Unauthenticated /api/status must return 401
    try:
        urllib.request.urlopen(f"https://127.0.0.1:{oport}/api/status", context=ssl_ctx, timeout=5)
        assert False, "Unauthenticated /api/status must return 401"
    except urllib.error.HTTPError as e:
        assert e.code == 401

    cj = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(
        urllib.request.HTTPCookieProcessor(cj),
        urllib.request.HTTPSHandler(context=ssl_ctx),
    )
    login_data = urllib.parse.urlencode({"password": "TestV5Pass!99"}).encode()
    dash_html = opener.open(f"https://127.0.0.1:{oport}/login", data=login_data, timeout=5).read().decode()
    m_csrf = re.search(r"name='csrf' value='([^']+)'", dash_html)
    assert m_csrf, "CSRF token missing in dashboard"
    csrf = m_csrf.group(1)

    status_json = json.loads(opener.open(f"https://127.0.0.1:{oport}/api/status", timeout=5).read().decode())
    assert status_json["controller_online"] is True

    # Remote task creation -> enters same persistent ai_tasks queue
    sched = tss.get_task_scheduler()
    with db_mod.get_db() as conn:
        conn.execute("DELETE FROM ai_tasks WHERE person_name='aishu'")
    ct_data = urllib.parse.urlencode({"csrf": csrf, "person": "aishu", "priority": "1"}).encode()
    opener.open(f"https://127.0.0.1:{oport}/action/create_task", data=ct_data, timeout=5)
    assert any(t["person_name"] == "aishu" for t in sched.get_all_tasks())
    # Verify authenticated action without valid CSRF token is rejected
    bad_csrf_data = urllib.parse.urlencode({"csrf": "invalid_csrf", "person": "aishu", "priority": "1"}).encode()
    csrf_rejected = False
    try:
        opener.open(f"https://127.0.0.1:{oport}/action/create_task", data=bad_csrf_data, timeout=5)
    except urllib.error.HTTPError as e:
        csrf_rejected = e.code in (400, 403)
    assert csrf_rejected, "Authenticated action without valid CSRF token must be rejected"
    sched.cancel_queue()
    metrics["online_tm_auth_csrf_sync"] = "ok"

    # Remote connection approval flow
    dm = dm_mod.get_device_manager()
    with db_mod.get_db() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO connected_devices(device_id, device_name, is_local, trust_policy, status) "
            "VALUES('wrk_test_apr', 'Dell-Test', 0, 'ask_every_time', 'Offline')"
        )
    ok_auth, reason = dm.check_worker_authorization("wrk_test_apr", "192.168.1.50")
    assert not ok_auth and reason == "approval_required"
    aprs = dm.list_pending_approvals()
    assert len(aprs) >= 1
    req_id = aprs[0]["request_id"]
    apr_data = urllib.parse.urlencode({"csrf": csrf, "request_id": req_id, "decision": "approve_24h"}).encode()
    opener.open(f"https://127.0.0.1:{oport}/action/approve", data=apr_data, timeout=5)
    ok_auth2, reason2 = dm.check_worker_authorization("wrk_test_apr", "192.168.1.50")
    assert ok_auth2 and reason2 == "authorized", (ok_auth2, reason2)
    metrics["remote_approval_24h"] = "ok"

    srv.stop()

    # ── 5. AI Profile Health Dialog Screenshot ───────────────────────────
    from photostudio.ui.dialogs.profile_health_dialog import AIProfileHealthDialog
    hdlg = AIProfileHealthDialog("janani")
    hdlg.show()
    for _ in range(5):
        app.processEvents()
        time.sleep(0.02)
    hdlg.grab().save(str(REPORT_DIR / "profile_health_janani.png"))
    hdlg.close()

    (REPORT_DIR / "v5_0_metrics.json").write_text(json.dumps(metrics, indent=2))
    print("=== V5.0 COMPLETE SUITE PASSED ===")
    print(json.dumps(metrics, indent=2))
    shutil.rmtree(tmpdir, ignore_errors=True)


if __name__ == "__main__":
    run_v5_tests()
