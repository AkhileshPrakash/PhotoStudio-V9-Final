"""Regression tests for BUG-AUDIT-001, 003, 004, 005, and 006."""
import json
import os
import ssl
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

import cv2
import numpy as np
import pytest

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "photostudio_worker"))


@pytest.fixture
def isolated_env(tmp_path, monkeypatch):
    db_path = tmp_path / "audit_fixes.db"
    monkeypatch.setenv("PHOTOSTUDIO_TEST_DB", str(db_path))
    import photostudio.core.config as cfg
    monkeypatch.setattr(cfg, "APP_DIR", tmp_path)
    monkeypatch.setattr(cfg, "CONFIG_DIR", tmp_path / "config")
    monkeypatch.setattr(cfg, "V9_TEST_OUTPUT_DIR", tmp_path / "v9_test_outputs")
    monkeypatch.setattr(cfg, "THUMB_DIR", tmp_path / "thumbs")
    monkeypatch.setattr(cfg, "SOURCE_DIR", tmp_path / "source")
    import photostudio.services.controller_server as cs
    monkeypatch.setattr(cs, "APP_DIR", tmp_path, raising=False)
    monkeypatch.setattr(cs, "SOURCE_DIR", tmp_path / "source", raising=False)
    (tmp_path / "source").mkdir(parents=True, exist_ok=True)
    (tmp_path / "thumbs").mkdir(parents=True, exist_ok=True)
    from photostudio.core.database import init_db
    init_db()
    return tmp_path


def test_bug_001_v2p_output_thumbnail(isolated_env, monkeypatch):
    from photostudio.core.database import get_db
    import photostudio.services.desktop_bridge as db_bridge
    import photostudio.core.config as cfg

    out_dir = isolated_env / "v9_test_outputs" / "Extracted_Pictures"
    out_dir.mkdir(parents=True, exist_ok=True)
    img_path = out_dir / "frame_001.jpg"
    arr = np.full((120, 160, 3), 180, dtype=np.uint8)
    cv2.imwrite(str(img_path), arr)

    outside_path = isolated_env / "secret.jpg"
    cv2.imwrite(str(outside_path), arr)

    with get_db() as conn:
        conn.execute("INSERT INTO media (path, kind, size, hidden) VALUES (?, 'photo', 1000, 0)", (str(img_path),))
        mid_ok = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        conn.execute("INSERT INTO media (path, kind, size, hidden) VALUES (?, 'photo', 1000, 0)", (str(outside_path),))
        mid_bad = conn.execute("SELECT last_insert_rowid()").fetchone()[0]

    monkeypatch.setattr(cfg, "is_external_library_mounted", lambda: False)
    jpg = db_bridge.get_thumbnail_cached_or_generate(mid_ok, max_dim=256)
    assert jpg is not None and jpg[:2] == b"\xff\xd8"
    assert db_bridge.get_thumbnail_cached_or_generate(mid_bad, max_dim=256) is None


def test_bug_003_004_005_mobile_endpoints(isolated_env, monkeypatch):
    monkeypatch.setenv("PHOTOSTUDIO_SAFE_PREVIEW_MODE", "0")
    from photostudio.core.database import get_db
    from photostudio.services.controller_server import ControllerServer
    from photostudio.services.mobile_sync_service import (
        approve_mobile_device,
        create_mobile_pairing_code,
        pair_mobile_device,
        set_mobile_permissions,
    )

    with get_db() as conn:
        conn.execute(
            "INSERT INTO connected_devices (device_id, device_name, is_local, status, enabled, paused, revoked, archived) "
            "VALUES ('wrk_active', 'ActiveWin', 0, 'Online', 1, 0, 0, 0)"
        )
        conn.execute(
            "INSERT INTO connected_devices (device_id, device_name, is_local, status, enabled, paused, revoked, archived) "
            "VALUES ('wrk_revoked', 'OldWin', 0, 'Offline', 0, 0, 1, 0)"
        )
        conn.execute(
            "INSERT INTO connected_devices (device_id, device_name, is_local, status, enabled, paused, revoked, archived) "
            "VALUES ('wrk_archived', 'ArchWin', 0, 'Offline', 0, 0, 0, 1)"
        )

    srv = ControllerServer()
    srv.start(port=18777)
    ctx = ssl._create_unverified_context()
    try:
        code = create_mobile_pairing_code()["code"]
        ok, pair = pair_mobile_device(code, device_name="TestPhone", apk_version="0.2.0-rc3")
        assert ok
        did = pair["device_id"]
        tok = pair.get("token") or pair.get("auth_token") or pair.get("device_token")
        approve_mobile_device(did)
        set_mobile_permissions(did, {"browse_library": True, "manage_ai_tasks": True})

        def req(method, path, body=None):
            data = json.dumps(body).encode() if body is not None else None
            hdrs = {"X-PhotoStudio-Mobile-Device": did, "X-PhotoStudio-Mobile-Token": tok}
            if data is not None:
                hdrs["Content-Type"] = "application/json"
            r = urllib.request.Request(f"https://127.0.0.1:18777{path}", data=data, headers=hdrs, method=method)
            with urllib.request.urlopen(r, context=ctx, timeout=5) as resp:
                return resp.status, json.loads(resp.read().decode())

        st, wrks = req("GET", "/api/mobile/v1/workers")
        assert st == 200
        ids = {w["device_id"] for w in wrks["workers"]}
        assert "wrk_active" in ids
        assert "wrk_revoked" not in ids and "wrk_archived" not in ids

        st, task_res = req("POST", "/api/mobile/v1/tasks", {"scan_scope": "unscanned", "stage": "face_scan"})
        assert st == 200 and task_res["ok"] and task_res["task_id"]

        st, relay_res = req("GET", "/api/mobile/v1/relay/pending")
        assert st == 200 and isinstance(relay_res.get("items"), list)
    finally:
        srv.stop()


def test_bug_006_worker_cooling_accelerated(tmp_path):
    import worker

    wc = worker.WorkerClient(config_dir=tmp_path)
    wc.cfg = {"host": "127.0.0.1", "port": 8767, "device_id": "wrk_cool", "auth_token": "tok"}
    calls = []

    def fake_post(path, payload, timeout=15):
        calls.append((path, payload.get("worker_state")))
        if path == "/api/v1/heartbeat":
            return {"cooling_work_min": 0.001, "cooling_break_min": 0.003}  # 0.06s work, 0.18s break
        if path == "/api/v1/jobs/lease":
            if len([c for c in calls if c[0] == "/api/v1/jobs/lease"]) == 1:
                return {"job": {"job_id": "j1", "person_name": "Alice", "items": []}}
            return {"job": None}
        if path == "/api/v1/jobs/submit":
            return {"acknowledged": True, "committed": 0}
        return {}

    def slow_process(job):
        time.sleep(0.08)
        return []

    wc._post = fake_post
    wc._process_job = slow_process

    # 1. First run_once leases & processes job -> active_work_sec > 0.06s
    assert wc.run_once() is True
    assert wc._active_work_sec >= 0.06

    # 2. Next run_once enters Cooling, sends heartbeat, and does NOT lease
    leases_before = len([c for c in calls if c[0] == "/api/v1/jobs/lease"])
    assert wc.run_once() is False
    assert wc.worker_state == "Cooling"
    assert len([c for c in calls if c[0] == "/api/v1/jobs/lease"]) == leases_before

    # 3. During break, still sends heartbeat with worker_state='Cooling' and skips lease
    assert wc.run_once() is False
    assert any(p == "/api/v1/heartbeat" and st == "Cooling" for p, st in calls)
    assert len([c for c in calls if c[0] == "/api/v1/jobs/lease"]) == leases_before

    # 4. After 0.20s break expires, resumes leasing automatically
    time.sleep(0.20)
    wc.run_once()
    assert len([c for c in calls if c[0] == "/api/v1/jobs/lease"]) == leases_before + 1
    assert wc.worker_state != "Cooling"


def test_mode_b_isolation_backup_restore(isolated_env, monkeypatch):
    import photostudio.core.config as cfg
    import photostudio.services.desktop_bridge as db_bridge
    from photostudio.core.database import get_db

    monkeypatch.setattr(cfg, "BACKUP_DIR", isolated_env / "backups")
    monkeypatch.setattr(cfg, "is_isolated_data_dir", lambda: True)
    monkeypatch.setattr(cfg, "is_external_library_mounted", lambda: False)
    monkeypatch.setenv("PHOTOSTUDIO_SAFE_PREVIEW_MODE", "1")
    cfg.set_functional_test_mode(False)

    # Mode A -> Mode B creates baseline backup
    res_b = db_bridge.set_operating_mode("functional_test", create_new_backup=True)
    assert res_b["functionalTestMode"] is True
    assert Path(res_b["backupPath"]).is_file()

    # Mutate isolated DB in Mode B
    with get_db() as conn:
        conn.execute("INSERT INTO albums (name) VALUES ('TempModeBAlbum')")
        cnt_during = conn.execute("SELECT COUNT(*) FROM albums WHERE name='TempModeBAlbum'").fetchone()[0]
    assert cnt_during == 1

    # Switch back to Mode A and restore baseline backup
    res_a = db_bridge.set_operating_mode("readonly_preview")
    assert res_a["safePreviewMode"] is True and res_a["functionalTestMode"] is False
    rst = db_bridge.restore_isolated_db_backup(confirm=True)
    assert rst["ok"] is True

    with get_db(readonly=True) as conn:
        cnt_after = conn.execute("SELECT COUNT(*) FROM albums WHERE name='TempModeBAlbum'").fetchone()[0]
    assert cnt_after == 0


def test_thumb_mem_lru_cache(isolated_env, monkeypatch):
    import photostudio.core.config as cfg
    import photostudio.services.desktop_bridge as db_bridge
    from photostudio.core.database import get_db

    img_p = isolated_env / "source" / "lru_test.jpg"
    cv2.imwrite(str(img_p), np.full((120, 160, 3), 150, dtype=np.uint8))
    with get_db() as conn:
        conn.execute("INSERT INTO media (path, kind, size, hidden) VALUES ('lru_test.jpg', 'photo', 1000, 0)")
        mid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]

    monkeypatch.setattr(cfg, "is_external_library_mounted", lambda: True)
    db_bridge._THUMB_MEM_CACHE.clear()
    jpg1 = db_bridge.get_thumbnail_cached_or_generate(mid, max_dim=256)
    assert jpg1 is not None and jpg1[:2] == b"\xff\xd8"
    # Second call hits in-memory LRU cache even if source file is removed
    img_p.unlink()
    jpg2 = db_bridge.get_thumbnail_cached_or_generate(mid, max_dim=256)
    assert jpg2 == jpg1
