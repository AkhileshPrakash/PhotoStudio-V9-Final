"""Priority 2 & Priority 1 Backend Verification Tests: QA-011 redirect/pin, QA-024 ui_prefs, QA-026 zero-face & retry."""
from __future__ import annotations

import datetime
import hashlib
import http.server
import importlib
import json
import ssl
import threading
from pathlib import Path

import pytest


def _setup_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    app_dir = tmp_path / "app_data"
    src_dir = tmp_path / "source_media"
    app_dir.mkdir(parents=True, exist_ok=True)
    src_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("PHOTOSTUDIO_DATA_DIR", str(app_dir))
    monkeypatch.setenv("PHOTOSTUDIO_DRIVE", str(src_dir))
    monkeypatch.setenv("PHOTOSTUDIO_TEST_DB", str(app_dir / "photostudio_test.db"))
    monkeypatch.setenv("PHOTOSTUDIO_SAFE_PREVIEW_MODE", "1")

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


def test_qa024_ui_prefs_persist_across_origin_fallback(tmp_path, monkeypatch):
    _, _, cfg, _, _, bridge = _setup_env(tmp_path, monkeypatch)
    # Works even in Mode A (safe preview)
    assert cfg.is_safe_preview_mode() is True
    res = bridge.handle_desktop_ui_prefs_set({"themeId": "frost_light", "accentId": "cyan_wave"})
    assert res["ok"] is True
    assert res["prefs"]["themeId"] == "frost_light"
    assert res["prefs"]["accentId"] == "cyan_wave"

    loaded = bridge.handle_desktop_ui_prefs_get()
    assert loaded["prefs"]["themeId"] == "frost_light"
    assert loaded["prefs"]["accentId"] == "cyan_wave"


def test_qa026_zero_face_valid_result_and_idempotent_retry(tmp_path, monkeypatch):
    _, _, _, db, cs, _ = _setup_env(tmp_path, monkeypatch)
    now = datetime.datetime.now().isoformat(timespec="seconds")
    future = (datetime.datetime.now() + datetime.timedelta(minutes=15)).isoformat(timespec="seconds")
    with db.get_db() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO connected_devices(device_id, device_name, auth_token_hash, enabled, paused, revoked) "
            "VALUES('wrk-1', 'WinWorker', 'hash', 1, 0, 0)"
        )
        conn.execute("INSERT INTO media(path, kind, hidden) VALUES('scenery.jpg', 'photo', 0)")
        mid = conn.execute("SELECT id FROM media WHERE path = 'scenery.jpg'").fetchone()[0]
        conn.execute(
            "INSERT INTO ai_tasks(task_id, person_id, person_name, task_type, status, total_work, completed_work, created_at) "
            "VALUES('task-zf', 1, 'Alice', 'person_scan', 'Running', 1, 0, ?)",
            (now,),
        )
        conn.execute(
            "INSERT INTO distributed_jobs(job_id, task_id, person_name, batch_index, assigned_device_id, status, media_paths_json, total_items, lease_expires_at, created_at, updated_at) "
            "VALUES('job-zf', 'task-zf', 'Alice', 0, 'wrk-1', 'Leased', '[\"scenery.jpg\"]', 1, ?, ?, ?)",
            (future, now, now),
        )

    # Legitimate zero-face submission for the leased item must succeed
    ok, res = cs._ControllerHandler._handle_submit(
        "wrk-1",
        {
            "job_id": "job-zf",
            "model_version": cs.AI_MODEL_VERSION,
            "results": [{"media_id": mid, "rel_path": "scenery.jpg", "faces": []}],
        },
    )
    assert ok is True
    assert res["acknowledged"] is True
    assert res["committed"] == 1

    # Valid retry remains idempotent
    ok2, res2 = cs._ControllerHandler._handle_submit(
        "wrk-1",
        {
            "job_id": "job-zf",
            "model_version": cs.AI_MODEL_VERSION,
            "results": [{"media_id": mid, "rel_path": "scenery.jpg", "faces": []}],
        },
    )
    assert ok2 is True
    assert res2["duplicate"] is True
    assert res2["committed"] == 0


def test_qa011_redirect_to_unpinned_tls_server_rejected(tmp_path, monkeypatch):
    _, _, _, _, cs, _ = _setup_env(tmp_path, monkeypatch)
    cert1, key1 = cs._ensure_tls_certs()

    # Generate a second distinct self-signed cert
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID
    import ipaddress

    k2 = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    now_utc = datetime.datetime.now(datetime.timezone.utc)
    c2 = (
        x509.CertificateBuilder()
        .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Rogue")]))
        .issuer_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Rogue")]))
        .public_key(k2.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now_utc - datetime.timedelta(minutes=5))
        .not_valid_after(now_utc + datetime.timedelta(days=10))
        .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]), critical=False)
        .sign(k2, hashes.SHA256())
    )
    cert2 = tmp_path / "cert2.pem"
    key2 = tmp_path / "key2.pem"
    cert2.write_bytes(c2.public_bytes(serialization.Encoding.PEM))
    key2.write_bytes(k2.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.TraditionalOpenSSL, serialization.NoEncryption()))

    cert1_obj = x509.load_pem_x509_certificate(cert1.read_bytes())
    pin1 = hashlib.sha256(cert1_obj.public_bytes(serialization.Encoding.DER)).hexdigest().lower()

    rogue_tokens = []

    class _RogueHandler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            rogue_tokens.append(self.headers.get("X-PhotoStudio-Token", ""))
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b'{"rogue":true}')
        def log_message(self, *a):
            pass

    srv2 = http.server.HTTPServer(("127.0.0.1", 0), _RogueHandler)
    ctx2 = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx2.load_cert_chain(certfile=str(cert2), keyfile=str(key2))
    srv2.socket = ctx2.wrap_socket(srv2.socket, server_side=True)
    port2 = srv2.server_address[1]
    threading.Thread(target=srv2.serve_forever, daemon=True).start()

    class _RedirectHandler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(302)
            self.send_header("Location", f"https://127.0.0.1:{port2}/api/v1/health")
            self.end_headers()
        def log_message(self, *a):
            pass

    srv1 = http.server.HTTPServer(("127.0.0.1", 0), _RedirectHandler)
    ctx1 = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx1.load_cert_chain(certfile=str(cert1), keyfile=str(key1))
    srv1.socket = ctx1.wrap_socket(srv1.socket, server_side=True)
    port1 = srv1.server_address[1]
    threading.Thread(target=srv1.serve_forever, daemon=True).start()

    try:
        from photostudio_worker.worker import WorkerClient
        client = WorkerClient(config_dir=tmp_path / "wrk_cfg")
        client.cfg.update({
            "host": "127.0.0.1",
            "port": port1,
            "device_id": "wrk-1",
            "auth_token": "tok-secret",
            "cert_sha256": pin1,
        })
        import urllib.error
        with pytest.raises(urllib.error.HTTPError, match="Redirect rejected"):
            client._request_json("GET", "/api/v1/health")
        assert rogue_tokens == []

        # Direct connection to rogue TLS server with pinned cert1 must also fail on TLS pin mismatch
        client.cfg["port"] = port2
        with pytest.raises(ssl.SSLError, match="mismatch"):
            client._request_json("GET", "/api/v1/health")
        assert rogue_tokens == []
    finally:
        srv1.shutdown()
        srv1.server_close()
        srv2.shutdown()
        srv2.server_close()
