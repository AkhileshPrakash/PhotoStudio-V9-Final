"""Regression tests for CODEX-001 (worker redirect/TLS pinning) and CODEX-002 (Android nested sync)."""
from __future__ import annotations

import datetime
import hashlib
import http.server
import ipaddress
import json
import ssl
import threading
import urllib.error
from pathlib import Path

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID

from photostudio.core.database import get_db, init_db
from photostudio.services import controller_server as ctrl
from photostudio.services import mobile_sync_service as mobile
from photostudio_worker.worker import WorkerClient


def _make_self_signed_cert(tmp_path: Path, name: str = "cert") -> tuple[Path, Path, str]:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    now_utc = datetime.datetime.now(datetime.timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, name)]))
        .issuer_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, name)]))
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now_utc - datetime.timedelta(minutes=5))
        .not_valid_after(now_utc + datetime.timedelta(days=10))
        .add_extension(
            x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]),
            critical=False,
        )
        .sign(key, hashes.SHA256())
    )
    cert_path = tmp_path / f"{name}.pem"
    key_path = tmp_path / f"{name}_key.pem"
    der = cert.public_bytes(serialization.Encoding.DER)
    cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    key_path.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.TraditionalOpenSSL,
            serialization.NoEncryption(),
        )
    )
    return cert_path, key_path, hashlib.sha256(der).hexdigest().lower()


def _start_server(handler_cls, tls_pair: tuple[Path, Path] | None = None):
    srv = http.server.HTTPServer(("127.0.0.1", 0), handler_cls)
    if tls_pair is not None:
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(certfile=str(tls_pair[0]), keyfile=str(tls_pair[1]))
        srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, srv.server_address[1]


# ---------------------------------------------------------------------------
# CODEX-001: Worker redirect rejection, TLS pinning, and authorized requests
# ---------------------------------------------------------------------------


def test_codex001_rejects_https_to_http_redirect_get_and_post(tmp_path: Path):
    cert_p, key_p, pin = _make_self_signed_cert(tmp_path, "ctrl")
    sink_headers: list[dict[str, str]] = []

    class _Sink(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            sink_headers.append(dict(self.headers))
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"{}")

        do_POST = do_GET

        def log_message(self, *args):
            pass

    sink_srv, sink_port = _start_server(_Sink)

    class _Redirect(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(302)
            self.send_header("Location", f"http://127.0.0.1:{sink_port}/sink")
            self.end_headers()

        def do_POST(self):
            self.send_response(307)
            self.send_header("Location", f"http://127.0.0.1:{sink_port}/sink")
            self.end_headers()

        def log_message(self, *args):
            pass

    tls_srv, tls_port = _start_server(_Redirect, (cert_p, key_p))

    try:
        client = WorkerClient(config_dir=tmp_path / "wrk")
        client.cfg.update({
            "host": "127.0.0.1",
            "port": tls_port,
            "cert_sha256": pin,
            "device_id": "wrk-1",
            "auth_token": "secret-tok",
        })
        for method in ("GET", "POST"):
            with pytest.raises(urllib.error.HTTPError, match="Redirect rejected"):
                client._request_json(method, "/api/v1/tasks/next", payload={"k": 1} if method == "POST" else None)
        assert sink_headers == []
    finally:
        tls_srv.shutdown()
        tls_srv.server_close()
        sink_srv.shutdown()
        sink_srv.server_close()


def test_codex001_rejects_cross_origin_and_same_origin_https_redirects(tmp_path: Path):
    c1, k1, pin1 = _make_self_signed_cert(tmp_path, "c1")
    c2, k2, _ = _make_self_signed_cert(tmp_path, "c2")
    other_headers: list[dict[str, str]] = []

    class _Other(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            other_headers.append(dict(self.headers))
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"{}")

        def log_message(self, *args):
            pass

    other_srv, other_port = _start_server(_Other, (c2, k2))

    class _Ctrl(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/cross":
                target = f"https://127.0.0.1:{other_port}/steal"
            else:
                target = f"https://127.0.0.1:{self.server.server_address[1]}/ok"
            self.send_response(302)
            self.send_header("Location", target)
            self.end_headers()

        def log_message(self, *args):
            pass

    ctrl_srv, ctrl_port = _start_server(_Ctrl, (c1, k1))

    try:
        client = WorkerClient(config_dir=tmp_path / "wrk")
        client.cfg.update({
            "host": "127.0.0.1",
            "port": ctrl_port,
            "cert_sha256": pin1,
            "device_id": "wrk-1",
            "auth_token": "secret-tok",
        })
        with pytest.raises(urllib.error.HTTPError, match="Redirect rejected"):
            client._request_json("GET", "/cross")
        with pytest.raises(urllib.error.HTTPError, match="Redirect rejected"):
            client._request_json("GET", "/same")
        assert other_headers == []
    finally:
        ctrl_srv.shutdown()
        ctrl_srv.server_close()
        other_srv.shutdown()
        other_srv.server_close()


def test_codex001_mismatched_cert_and_authorized_communication(tmp_path: Path):
    cert_p, key_p, pin = _make_self_signed_cert(tmp_path, "valid")
    received: list[tuple[str, str, str]] = []

    class _Api(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            received.append(("GET", self.headers.get("X-PhotoStudio-Device", ""), self.headers.get("X-PhotoStudio-Token", "")))
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps({"ok": True}).encode("utf-8"))

        def do_POST(self):
            length = int(self.headers.get("Content-Length", "0"))
            body = self.rfile.read(length).decode("utf-8")
            received.append(("POST", self.headers.get("X-PhotoStudio-Device", ""), self.headers.get("X-PhotoStudio-Token", "")))
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps({"echo": json.loads(body)}).encode("utf-8"))

        def log_message(self, *args):
            pass

    srv, port = _start_server(_Api, (cert_p, key_p))

    try:
        client = WorkerClient(config_dir=tmp_path / "wrk")
        client.cfg.update({
            "host": "127.0.0.1",
            "port": port,
            "cert_sha256": "f" * 64,
            "device_id": "wrk-1",
            "auth_token": "secret-tok",
        })
        with pytest.raises(ssl.SSLError, match="mismatch"):
            client._request_json("GET", "/api/v1/health")
        assert received == []

        client.cfg["cert_sha256"] = pin
        assert client._request_json("GET", "/api/v1/health") == {"ok": True}
        assert client._post("/api/v1/tasks/heartbeat", {"step": 1}) == {"echo": {"step": 1}}
        assert received == [
            ("GET", "wrk-1", "secret-tok"),
            ("POST", "wrk-1", "secret-tok"),
        ]
    finally:
        srv.shutdown()
        srv.server_close()


# ---------------------------------------------------------------------------
# CODEX-002: End-to-end Android sync diff + _android_scoped_sync_downloads
# ---------------------------------------------------------------------------


def test_codex002_end_to_end_nested_folders_rules_and_boundaries(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("PHOTOSTUDIO_TEST_DB", str(tmp_path / "sync.db"))
    init_db()
    monkeypatch.setattr(ctrl, "SOURCE_DIR", tmp_path)

    media_paths = [
        "base/allowed/top.jpg",
        "base/allowed/nested/child.jpg",
        "base/allowed/nested/deep/grandchild.jpg",
        "base/allowed_other/prefix_leak.jpg",
        "base/other/sibling.jpg",
        "base/allowed/private.jpg",
        "base/allowed/trashed.jpg",
        "base/allowed/hidden.jpg",
        "extra/root_a.jpg",
        "extra/sub/root_b.jpg",
    ]
    for rel in media_paths:
        f = tmp_path / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(f"data:{rel}".encode("utf-8"))

    with get_db() as conn:
        conn.executemany("INSERT INTO media(path, kind) VALUES (?, 'photo')", [(p,) for p in media_paths])
        conn.execute("INSERT INTO private_media(path) VALUES (?)", ("base/allowed/private.jpg",))
        conn.execute("UPDATE media SET trash_date='2026-12-01' WHERE path=?", ("base/allowed/trashed.jpg",))
        conn.execute("UPDATE media SET hidden=1 WHERE path=?", ("base/allowed/hidden.jpg",))

    # 1. pc_dest_folder matches phone_folder suffix (base/allowed -> allowed) with nested levels
    rules = [
        {"enabled": True, "sync_mode": "two_way", "phone_folder": "allowed", "pc_dest_folder": "base/allowed"},
        # Overlapping rule for the same folder should not produce duplicates
        {"enabled": True, "sync_mode": "download_only", "phone_folder": "allowed", "pc_dest_folder": "base/allowed"},
        # Second enabled rule for a different root folder
        {"enabled": True, "sync_mode": "pc_to_phone", "phone_folder": "extra", "pc_dest_folder": "extra"},
        # Disabled rule for sibling folder
        {"enabled": False, "sync_mode": "two_way", "phone_folder": "other", "pc_dest_folder": "base/other"},
        # Upload-only rule for prefix sibling folder must not allow downloads
        {"enabled": True, "sync_mode": "upload_only", "phone_folder": "allowed_other", "pc_dest_folder": "base/allowed_other"},
    ]
    monkeypatch.setattr(mobile, "list_mobile_sync_rules", lambda _dev: rules)

    scoped = ctrl._android_scoped_sync_downloads("dev-1", [])
    returned_rels = sorted(item["rel_path"] for item in scoped)
    returned_paths = sorted(item["path"] for item in scoped)

    assert returned_rels == [
        "allowed/nested/child.jpg",
        "allowed/nested/deep/grandchild.jpg",
        "allowed/top.jpg",
        "extra/root_a.jpg",
        "extra/sub/root_b.jpg",
    ]
    assert returned_paths == [
        "base/allowed/nested/child.jpg",
        "base/allowed/nested/deep/grandchild.jpg",
        "base/allowed/top.jpg",
        "extra/root_a.jpg",
        "extra/sub/root_b.jpg",
    ]
    # Duplicate prevention: exactly 5 unique items
    assert len(scoped) == 5

    # 2. Distinct PC parent folder (pc_dest_folder="base", phone_folder="allowed")
    monkeypatch.setattr(
        mobile,
        "list_mobile_sync_rules",
        lambda _dev: [{"enabled": True, "sync_mode": "two_way", "phone_folder": "allowed", "pc_dest_folder": "base"}],
    )
    scoped_distinct = ctrl._android_scoped_sync_downloads("dev-1", [])
    assert sorted(item["rel_path"] for item in scoped_distinct) == [
        "allowed/nested/child.jpg",
        "allowed/nested/deep/grandchild.jpg",
        "allowed/top.jpg",
    ]

    # 3. Empty rules -> fail closed
    monkeypatch.setattr(mobile, "list_mobile_sync_rules", lambda _dev: [])
    assert ctrl._android_scoped_sync_downloads("dev-1", []) == []

    # 4. Path traversal in rule pc_dest_folder -> rejected
    monkeypatch.setattr(
        mobile,
        "list_mobile_sync_rules",
        lambda _dev: [{"enabled": True, "sync_mode": "two_way", "phone_folder": "allowed", "pc_dest_folder": "../base"}],
    )
    with pytest.raises(ValueError, match="traversal"):
        ctrl._android_scoped_sync_downloads("dev-1", [])
