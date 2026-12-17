"""Phase 2 Remediation Tests: QA-028 (Online Task Manager) and QA-017 (Worker GUI state)."""
from __future__ import annotations

import importlib
import json
import ssl
import threading
import urllib.parse
import urllib.request
from pathlib import Path

import pytest


def test_qa028_online_tm_create_task_persists_scope_policy_and_device(tmp_path, monkeypatch):
    app_dir = tmp_path / "app_data"
    src_dir = tmp_path / "source_media"
    app_dir.mkdir(parents=True, exist_ok=True)
    src_dir.mkdir(parents=True, exist_ok=True)

    monkeypatch.setenv("PHOTOSTUDIO_DATA_DIR", str(app_dir))
    monkeypatch.setenv("PHOTOSTUDIO_SOURCE_DIR", str(src_dir))
    monkeypatch.setenv("PHOTOSTUDIO_TEST_DB", str(app_dir / "photostudio_test.db"))
    monkeypatch.setenv("PHOTOSTUDIO_MODE", "functional_test")

    import photostudio.core.config as cfg
    import photostudio.core.database as db
    import photostudio.services.online_task_server as ots
    import photostudio.services.task_scheduler_service as tss

    importlib.reload(cfg)
    importlib.reload(db)
    importlib.reload(tss)
    importlib.reload(ots)
    db.init_db()

    # Seed a person and registered worker
    with db.get_db() as conn:
        conn.execute("INSERT OR REPLACE INTO people(person_id, name) VALUES(1, 'Alice')")
        conn.execute(
            "INSERT OR REPLACE INTO connected_devices(device_id, device_name, auth_token_hash, enabled, paused, revoked) "
            "VALUES('qa-worker', 'QAWorker', 'hash', 1, 0, 0)"
        )

    # Set password and start OnlineTaskServer on ephemeral port
    ots.set_online_tm_password("test-pass-123")
    s = cfg.Settings.load()
    s.online_tm_bind_host = "127.0.0.1"
    s.online_tm_port = 0
    s.save()

    srv = ots.OnlineTaskServer()
    port = srv.start(host="127.0.0.1", port=0)

    # Avoid actually spinning background AI threads during unit test
    monkeypatch.setattr(tss.get_task_scheduler(), "start_queue", lambda: None)

    try:
        ctx = ssl._create_unverified_context()
        opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(),
            urllib.request.HTTPSHandler(context=ctx),
        )
        # Login
        login_data = urllib.parse.urlencode({"password": "test-pass-123"}).encode()
        req = urllib.request.Request(f"https://127.0.0.1:{port}/login", data=login_data, method="POST")
        with opener.open(req, timeout=5) as resp:
            html_body = resp.read().decode("utf-8")

        # Extract CSRF token
        import re
        m = re.search(r"name='csrf'\s+value='([^']+)'", html_body)
        assert m, "CSRF token not found in Online TM dashboard"
        csrf = m.group(1)

        # Submit create_task form with failed_media + locked + qa-worker
        form_data = urllib.parse.urlencode({
            "csrf": csrf,
            "person": "Alice",
            "scope_type": "failed_media",
            "device_id": "qa-worker",
            "policy": "locked",
            "priority": "2",
        }).encode()
        create_req = urllib.request.Request(f"https://127.0.0.1:{port}/action/create_task", data=form_data, method="POST")
        with opener.open(create_req, timeout=5) as resp:
            assert resp.status == 200

        with db.get_db(readonly=True) as conn:
            row = conn.execute(
                "SELECT person_name, priority, assignment_policy, preferred_device_id, scope_json "
                "FROM ai_tasks WHERE person_name = 'Alice' ORDER BY rowid DESC LIMIT 1"
            ).fetchone()
        assert row is not None
        assert row[0] == "Alice"
        assert int(row[1]) == 2
        assert row[2] == "locked"
        assert row[3] == "qa-worker"
        assert json.loads(row[4]) == {"scope_type": "failed_media"}
    finally:
        srv.stop()


def test_qa017_worker_gui_pause_does_not_report_connected_when_disconnected():
    # Verify source logic no longer blindly sets 'Connected & Running' in do_pause / do_connect
    worker_src = Path("/mnt/data/Projects/PhotoStudio-V9-Completion/photostudio_worker/worker.py").read_text(encoding="utf-8")
    assert 'status_var.set("Paused" if client._paused else "Connected & Running")' not in worker_src
    assert 'status_var.set("Connected & Running")' not in worker_src
