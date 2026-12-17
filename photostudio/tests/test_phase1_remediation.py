"""Phase 1 Remediation Tests: QA-011, QA-012, QA-025, QA-026."""
from __future__ import annotations

import datetime
import hashlib
import importlib
import json
import os
import socket
import ssl
import threading
import time
from pathlib import Path
from typing import Dict, Any

import pytest


def _setup_isolated_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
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
    import photostudio.services.controller_server as cs
    import photostudio.services.desktop_bridge as bridge

    importlib.reload(cfg)
    importlib.reload(db)
    importlib.reload(cs)
    importlib.reload(bridge)
    db.init_db()
    return app_dir, src_dir, cfg, db, cs, bridge


def _seed_worker_and_job(db, job_id: str, paths: list[str], extra_unrelated: str = "unassigned.jpg"):
    now = datetime.datetime.now().isoformat(timespec="seconds")
    future = (datetime.datetime.now() + datetime.timedelta(minutes=15)).isoformat(timespec="seconds")
    with db.get_db() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO connected_devices(device_id, device_name, auth_token_hash, enabled, paused, revoked) "
            "VALUES('wrk-1', 'WinWorker', 'hash', 1, 0, 0)"
        )
        for p in paths + [extra_unrelated]:
            conn.execute(
                "INSERT OR IGNORE INTO media(path, kind, hidden) VALUES(?, 'photo', 0)",
                (p,),
            )
        unassigned_id = conn.execute("SELECT id FROM media WHERE path = ?", (extra_unrelated,)).fetchone()[0]
        conn.execute(
            "INSERT OR REPLACE INTO face_embeddings(media_id, path, face_idx, x, y, w, h, det_score, quality_ok, embedding, quality_score, orientation, model_version) "
            "VALUES(?, ?, 0, 10, 10, 50, 50, 0.99, 1, X'01020304', 0.9, 'front', 'yunet_2023mar+sface_2021dec_v1')",
            (unassigned_id, extra_unrelated),
        )
        conn.execute(
            "INSERT OR REPLACE INTO ai_tasks(task_id, person_id, person_name, task_type, status, total_work, completed_work, created_at) "
            "VALUES('task-1', 1, 'Alice', 'person_scan', 'Running', ?, 0, ?)",
            (len(paths), now),
        )
        conn.execute(
            "INSERT OR REPLACE INTO distributed_jobs(job_id, task_id, person_name, batch_index, assigned_device_id, status, media_paths_json, total_items, lease_expires_at, created_at, updated_at) "
            "VALUES(?, 'task-1', 'Alice', 0, 'wrk-1', 'Leased', ?, ?, ?, ?, ?)",
            (job_id, json.dumps(paths), len(paths), future, now, now),
        )
        ids = {p: conn.execute("SELECT id FROM media WHERE path = ?", (p,)).fetchone()[0] for p in paths}
        ids[extra_unrelated] = unassigned_id
    return ids


def test_qa025_submit_rejects_out_of_lease_and_preserves_unrelated_embeddings(tmp_path, monkeypatch):
    _, _, _, db, cs, _ = _setup_isolated_env(tmp_path, monkeypatch)
    ids = _seed_worker_and_job(db, "job-025", ["assigned.jpg"])

    ok, res = cs._ControllerHandler._handle_submit(
        "wrk-1",
        {
            "job_id": "job-025",
            "model_version": cs.AI_MODEL_VERSION,
            "results": [{"media_id": ids["unassigned.jpg"], "rel_path": "unassigned.jpg", "faces": []}],
        },
    )
    assert ok is False
    assert "Out-of-lease" in res["error"]

    with db.get_db(readonly=True) as conn:
        emb_count = conn.execute("SELECT COUNT(*) FROM face_embeddings WHERE path = 'unassigned.jpg'").fetchone()[0]
        job_status = conn.execute("SELECT status, acknowledged FROM distributed_jobs WHERE job_id = 'job-025'").fetchone()
    assert emb_count == 1
    assert tuple(job_status) == ("Leased", 0)

    # Also reject mismatched media_id on valid path
    ok_mid, res_mid = cs._ControllerHandler._handle_submit(
        "wrk-1",
        {
            "job_id": "job-025",
            "model_version": cs.AI_MODEL_VERSION,
            "results": [{"media_id": ids["unassigned.jpg"], "rel_path": "assigned.jpg", "faces": []}],
        },
    )
    assert ok_mid is False
    assert "Mismatched media_id" in res_mid["error"]


def test_qa026_submit_rejects_empty_and_incomplete_results(tmp_path, monkeypatch):
    _, _, _, db, cs, _ = _setup_isolated_env(tmp_path, monkeypatch)
    ids = _seed_worker_and_job(db, "job-026", ["a.jpg", "b.jpg"])

    # Empty results rejected
    ok_empty, res_empty = cs._ControllerHandler._handle_submit(
        "wrk-1",
        {"job_id": "job-026", "model_version": cs.AI_MODEL_VERSION, "results": []},
    )
    assert ok_empty is False
    assert "Empty results" in res_empty["error"]

    # Partial 1/2 results rejected
    ok_partial, res_partial = cs._ControllerHandler._handle_submit(
        "wrk-1",
        {
            "job_id": "job-026",
            "model_version": cs.AI_MODEL_VERSION,
            "results": [{"media_id": ids["a.jpg"], "rel_path": "a.jpg", "faces": []}],
        },
    )
    assert ok_partial is False
    assert "Incomplete job submission" in res_partial["error"]

    # Complete 2/2 results accepted
    ok_full, res_full = cs._ControllerHandler._handle_submit(
        "wrk-1",
        {
            "job_id": "job-026",
            "model_version": cs.AI_MODEL_VERSION,
            "results": [
                {"media_id": ids["a.jpg"], "rel_path": "a.jpg", "faces": []},
                {"media_id": ids["b.jpg"], "rel_path": "b.jpg", "faces": []},
            ],
        },
    )
    assert ok_full is True
    assert res_full["committed"] == 2


def test_qa012_mode_b_creates_fresh_verified_snapshot_and_rejects_stale_reuse(tmp_path, monkeypatch):
    _, _, cfg, db, _, bridge = _setup_isolated_env(tmp_path, monkeypatch)
    cfg.set_functional_test_mode(False)

    # Enable Mode B with default create_new_backup=True
    res1 = bridge.set_operating_mode("functional_test")
    assert res1["functionalTestMode"] is True
    assert res1["backupExists"] is True
    assert res1["backupIsStale"] is False
    assert res1["backupMeta"]["media_count"] == 0

    # Mutate DB in Mode B, then switch back to Mode A
    with db.get_db() as conn:
        conn.execute("INSERT INTO media(path, kind, hidden) VALUES('new_photo.jpg', 'photo', 0)")
    bridge.set_operating_mode("readonly_preview")

    # Explicitly trying to reuse old snapshot without overwrite must fail as stale
    with pytest.raises(RuntimeError, match="stale"):
        bridge.set_operating_mode("functional_test", create_new_backup=False)

    # Default Mode B activation creates a fresh snapshot reflecting media_count=1
    res2 = bridge.set_operating_mode("functional_test")
    assert res2["backupMeta"]["media_count"] == 1

    # Add another row, then restore should revert to 1 media item
    with db.get_db() as conn:
        conn.execute("INSERT INTO media(path, kind, hidden) VALUES('temp_write.jpg', 'photo', 0)")
    rst = bridge.restore_isolated_db_backup(confirm=True)
    assert rst["restored"] is True
    with db.get_db(readonly=True) as conn:
        assert conn.execute("SELECT COUNT(*) FROM media").fetchone()[0] == 1


def test_qa011_tls_san_and_same_connection_worker_pinning(tmp_path, monkeypatch):
    _, _, _, _, cs, _ = _setup_isolated_env(tmp_path, monkeypatch)
    cert_path, key_path = cs._ensure_tls_certs()
    assert cert_path.is_file() and key_path.is_file()

    # Verify SAN extension exists on newly generated cert
    from cryptography import x509
    cert_obj = x509.load_pem_x509_certificate(cert_path.read_bytes())
    san = cert_obj.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    dns_names = san.get_values_for_type(x509.DNSName)
    ip_addrs = [str(ip) for ip in san.get_values_for_type(x509.IPAddress)]
    assert "localhost" in dns_names
    assert "127.0.0.1" in ip_addrs

    # Compute cert SHA-256
    from cryptography.hazmat.primitives import serialization
    der = cert_obj.public_bytes(serialization.Encoding.DER)
    real_fp = hashlib.sha256(der).hexdigest().lower()

    # Spin up minimal HTTPS server using this cert
    import http.server
    received_headers: Dict[str, str] = {}

    class _Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            received_headers["token"] = self.headers.get("X-PhotoStudio-Token", "")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(b'{"status":"ok"}')
        def log_message(self, *args):
            pass

    srv = http.server.HTTPServer(("127.0.0.1", 0), _Handler)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(certfile=str(cert_path), keyfile=str(key_path))
    srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
    port = srv.server_address[1]
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()

    try:
        from photostudio_worker.worker import WorkerClient
        client = WorkerClient(config_dir=tmp_path / "wrk_cfg")
        client.cfg["host"] = "127.0.0.1"
        client.cfg["port"] = port
        client.cfg["device_id"] = "wrk-1"
        client.cfg["auth_token"] = "secret-tok"

        # 1. Missing pin must fail before sending credentials
        client.cfg["cert_sha256"] = ""
        with pytest.raises(ssl.SSLError, match="Missing pinned"):
            client._request_json("GET", "/api/v1/health")
        assert received_headers.get("token", "") == ""

        # 2. Wrong pin must fail on the exact TLS connection before sending credentials
        client.cfg["cert_sha256"] = "0" * 64
        with pytest.raises(ssl.SSLError, match="mismatch"):
            client._request_json("GET", "/api/v1/health")
        assert received_headers.get("token", "") == ""

        # 3. Matching pin succeeds on the same TLS connection
        client.cfg["cert_sha256"] = real_fp
        out = client._request_json("GET", "/api/v1/health")
        assert out["status"] == "ok"
        assert received_headers["token"] == "secret-tok"
    finally:
        srv.shutdown()
        srv.server_close()
