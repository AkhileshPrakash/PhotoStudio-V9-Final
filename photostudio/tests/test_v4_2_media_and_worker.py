"""PhotoStudio V4.2 Verification: Media Health (113 videos), Safe Recovery, Worker Health & Network Diagnostics."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "xcb")

from PySide6.QtWidgets import QApplication

REPORT_DIR = Path(__file__).resolve().parents[2] / "build/reports/V4_2_VERIFICATION_REPORT"
REPORT_DIR.mkdir(parents=True, exist_ok=True)


def run_v4_2_tests():
    import photostudio.core.config as cfg
    import photostudio.core.database as db_mod
    import photostudio.services.media_health_service as mhs
    import photostudio.services.controller_server as cs_mod
    from photostudio.services.worker_package_service import build_worker_packages, export_worker_packages_to_folder
    from photostudio_worker.worker import build_install_plan, check_system_requirements, diagnose_connection

    tmpdir = Path(tempfile.mkdtemp(prefix="ps_v42_"))
    iso_db = tmpdir / "photostudio.db"

    orig_test_db_env = os.environ.get("PHOTOSTUDIO_TEST_DB")
    orig_cfg_db = cfg.DB_PATH
    orig_mod_db = db_mod.DB_PATH
    os.environ["PHOTOSTUDIO_TEST_DB"] = str(iso_db)
    cfg.DB_PATH = iso_db
    db_mod.DB_PATH = iso_db
    db_mod._close_ro_tls_conn()
    db_mod.init_db()
    cs_mod._ctrl_server = None

    app = QApplication.instance() or QApplication(sys.argv)
    metrics = {}

    # ── 1. Recheck all 113 flagged unreadable videos (isolated synthetic fixtures) ──
    # Seed 112 valid synthetic mp4s + 1 corrupt mp4 in tmpdir so the test is self-contained
    # and never depends on mutable production rows in person_scan_results.
    valid_clip = tmpdir / "seed_valid.mp4"
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=c=green:s=160x120:d=0.5", str(valid_clip)],
        check=True, capture_output=True,
    )
    corrupt_clip = tmpdir / "seed_corrupt.mp4"
    corrupt_clip.write_bytes(b"NOT_A_VALID_MP4_HEADER_CORRUPT")
    with db_mod.get_db() as conn:
        conn.execute("DELETE FROM person_scan_results WHERE match_status = 'unreadable'")
        for i in range(112):
            p_clip = tmpdir / f"seed_healthy_{i}.mp4"
            os.link(valid_clip, p_clip)
            conn.execute(
                "INSERT INTO person_scan_results (person_name, path, ref_version, media_kind, match_status, confidence, updated_at) "
                "VALUES (?, ?, 1, 'video', 'unreadable', 0.0, '2026-01-01T00:00:00')",
                ("SeedPerson", f"seed_healthy_{i}.mp4"),
            )
        conn.execute(
            "INSERT INTO person_scan_results (person_name, path, ref_version, media_kind, match_status, confidence, updated_at) "
            "VALUES (?, ?, 1, 'video', 'unreadable', 0.0, '2026-01-01T00:00:00')",
            ("SeedPerson", "seed_corrupt.mp4"),
        )

    orig_src_1 = mhs.SOURCE_DIR
    mhs.SOURCE_DIR = tmpdir
    try:
        t0 = time.perf_counter()
        res_113 = mhs.recheck_flagged_unreadable()
        metrics["recheck_113_sec"] = round(time.perf_counter() - t0, 2)
        metrics["recheck_113_summary"] = res_113
        assert res_113["total"] == 113 and res_113["healthy"] == 112 and res_113["corrupted"] == 1, res_113
    finally:
        mhs.SOURCE_DIR = orig_src_1

    # ── 2. Safe Non-Destructive FFmpeg Recovery Test (synthetic remuxable clip)
    syn_src = tmpdir / "syn_test.mp4"
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=c=blue:s=320x240:d=1", str(syn_src)],
        check=True, capture_output=True,
    )
    # Temporarily point SOURCE_DIR to tmpdir for isolated recovery test
    orig_src = mhs.SOURCE_DIR
    orig_app = mhs.APP_DIR
    import atexit
    def _cleanup():
        mhs.SOURCE_DIR = orig_src
        mhs.APP_DIR = orig_app
        db_mod._close_ro_tls_conn()
        cfg.DB_PATH = orig_cfg_db
        db_mod.DB_PATH = orig_mod_db
        if orig_test_db_env is None:
            os.environ.pop("PHOTOSTUDIO_TEST_DB", None)
        else:
            os.environ["PHOTOSTUDIO_TEST_DB"] = orig_test_db_env
        shutil.rmtree(tmpdir, ignore_errors=True)
    atexit.register(_cleanup)

    mhs.SOURCE_DIR = tmpdir
    mhs.APP_DIR = tmpdir / "app"
    orig_bytes = syn_src.read_bytes()
    rec = mhs.recover_video_safe("syn_test.mp4")
    assert rec["ok"] and rec["status"] == "Successfully recovered" and Path(rec["recovered_path"]).is_file()
    assert syn_src.is_file() and syn_src.read_bytes() == orig_bytes, "Original file must never be modified!"
    mhs.SOURCE_DIR = orig_src
    mhs.APP_DIR = orig_app
    metrics["safe_recovery_test"] = rec["method"]

    # ── 3. Worker Health, Requirements & Install Plan ────────────────────
    req = check_system_requirements()
    assert req["overall"] in ("Ready", "Repair required"), req
    # Simulate missing opencv-python & ffmpeg -> verify install plan
    fake_req = {"components": {"opencv-python": {"status": "Missing"}, "ffmpeg": {"status": "Missing"}}}
    plan = build_install_plan(fake_req)
    assert len(plan) == 2 and "pip" in " ".join(plan[0]["cmd"])
    metrics["worker_requirements_overall"] = req["overall"]
    metrics["install_plan_verified"] = [p["name"] for p in plan]

    # ── 4. Connection Timeout vs Healthy TLS Diagnosis ───────────────────
    ctrl = cs_mod.get_controller_server()
    port = ctrl.start(host="127.0.0.1", port=0)
    diag_ok = diagnose_connection("127.0.0.1", port)
    assert diag_ok["ok"] is True
    import socket as _sock
    with _sock.socket(_sock.AF_INET, _sock.SOCK_STREAM) as _s:
        _s.bind(("127.0.0.1", 0))
        closed_port = _s.getsockname()[1]
    diag_refused = diagnose_connection("127.0.0.1", closed_port)
    assert diag_refused["ok"] is False
    ctrl.stop()
    metrics["connection_diagnostics"] = "ok"

    # ── 5. Media Health Dashboard Screenshot at 1366x768 ─────────────────
    from photostudio.ui.main_window import MainWindow
    win = MainWindow()
    win.resize(1366, 768)
    win.show()
    for _ in range(8):
        app.processEvents()
        time.sleep(0.02)
    win._navigate("Media Health")
    app.processEvents()
    win.grab().save(str(REPORT_DIR / "media_health_1366x768.png"))
    win.close()

    # ── 6. Build & Export V4.2 Worker Packages to External Drive ─────────
    build_worker_packages()
    exp = export_worker_packages_to_folder()
    metrics["exported_workers"] = exp

    (REPORT_DIR / "v4_2_metrics.json").write_text(json.dumps(metrics, indent=2))
    print("=== V4.2 MEDIA HEALTH & WORKER SUITE PASSED ===")
    print(json.dumps(metrics, indent=2))
    db_mod._close_ro_tls_conn()
    cfg.DB_PATH = orig_cfg_db
    db_mod.DB_PATH = orig_mod_db
    if orig_test_db_env is None:
        os.environ.pop("PHOTOSTUDIO_TEST_DB", None)
    else:
        os.environ["PHOTOSTUDIO_TEST_DB"] = orig_test_db_env
    shutil.rmtree(tmpdir, ignore_errors=True)


if __name__ == "__main__":
    run_v4_2_tests()
