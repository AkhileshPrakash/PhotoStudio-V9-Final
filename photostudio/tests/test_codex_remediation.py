"""Regression tests for CODEX-001, CODEX-002, CODEX-004 (sync mapping), and CODEX-005 (worker resource enforcement)."""
from __future__ import annotations

import datetime
import hashlib
import http.server
import ipaddress
import json
import os
import ssl
import subprocess
import sys
import threading
import time
import urllib.error
from pathlib import Path

import cv2
import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID

from photostudio.core.database import get_db, init_db
from photostudio.services import controller_server as ctrl
from photostudio.services import mobile_sync_service as mobile
from photostudio_worker.worker import ResourceLimitExceeded, WorkerClient, _ResourceEnforcer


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
# CODEX-002 & CODEX-004: Canonical synchronization mapping parameterized matrix
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "case_name,pc_folder,phone_folder,sync_mode,enabled,seeded_rel,expected_phone_rel",
    [
        ("matching_root", "allowed", "allowed", "two_way", True, "allowed/top.jpg", "allowed/top.jpg"),
        ("matching_nested", "base/allowed", "allowed", "two_way", True, "base/allowed/nested/child.jpg", "allowed/nested/child.jpg"),
        ("different_names_root", "pc_root", "phone_root", "two_way", True, "pc_root/top.jpg", "phone_root/top.jpg"),
        ("different_names_nested", "pc_root", "phone_root", "two_way", True, "pc_root/nested/child.jpg", "phone_root/nested/child.jpg"),
        ("multi_level_deep", "Archives/PC_2026", "DCIM/Synced", "download_only", True, "Archives/PC_2026/a/b/c/d/deep.jpg", "DCIM/Synced/a/b/c/d/deep.jpg"),
        ("spaces_and_unicode", "PC Photos", "Phone Álbum", "pc_to_phone", True, "PC Photos/Summer Trip/café_résumé.jpg", "Phone Álbum/Summer Trip/café_résumé.jpg"),
        ("case_insensitive_root", "PC_Root", "Phone_Root", "two_way_additive", True, "pc_root/Sub/Img.JPG", "Phone_Root/Sub/Img.JPG"),
        ("sibling_prefix_blocked", "pc_root", "phone_root", "two_way", True, "pc_root_other/leak.jpg", None),
        ("upload_only_blocked", "pc_root", "phone_root", "upload_only", True, "pc_root/nested/child.jpg", None),
        ("phone_to_pc_blocked", "pc_root", "phone_root", "phone_to_pc", True, "pc_root/nested/child.jpg", None),
        ("disabled_rule_blocked", "pc_root", "phone_root", "two_way", False, "pc_root/nested/child.jpg", None),
    ],
)
def test_codex004_parameterized_sync_mapping_matrix(
    tmp_path: Path,
    monkeypatch,
    case_name: str,
    pc_folder: str,
    phone_folder: str,
    sync_mode: str,
    enabled: bool,
    seeded_rel: str,
    expected_phone_rel: str | None,
):
    monkeypatch.setenv("PHOTOSTUDIO_TEST_DB", str(tmp_path / f"{case_name}.db"))
    init_db()
    monkeypatch.setattr(ctrl, "SOURCE_DIR", tmp_path)

    fpath = tmp_path / seeded_rel
    fpath.parent.mkdir(parents=True, exist_ok=True)
    fpath.write_bytes(f"payload:{case_name}".encode("utf-8"))
    with get_db() as conn:
        conn.execute("INSERT INTO media(path, kind) VALUES (?, 'photo')", (seeded_rel,))

    rule = {
        "enabled": enabled,
        "sync_mode": sync_mode,
        "phone_folder": phone_folder,
        "pc_dest_folder": pc_folder,
    }
    monkeypatch.setattr(mobile, "list_mobile_sync_rules", lambda _dev: [rule])
    scoped = ctrl._android_scoped_sync_downloads("dev-matrix", [])
    if expected_phone_rel is None:
        assert scoped == [], f"Expected empty for {case_name}, got {scoped}"
    else:
        assert len(scoped) == 1, f"Expected 1 item for {case_name}, got {scoped}"
        assert scoped[0]["rel_path"] == expected_phone_rel
        assert scoped[0]["path"] == seeded_rel


def test_codex004_overlapping_rules_exclusions_dedup_symlinks_and_interrupted_transfers(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("PHOTOSTUDIO_TEST_DB", str(tmp_path / "full_sync.db"))
    init_db()
    source_root = tmp_path / "source"
    source_root.mkdir()
    outside = tmp_path / "outside_secret.jpg"
    outside.write_bytes(b"secret-outside")
    monkeypatch.setattr(ctrl, "SOURCE_DIR", source_root)

    files = [
        "pc_alpha/top.jpg",
        "pc_alpha/nested/child.jpg",
        "pc_alpha/private.jpg",
        "pc_alpha/trashed.jpg",
        "pc_alpha/hidden.jpg",
        "pc_beta/b1.jpg",
        "pc_alpha_sibling/nope.jpg",
    ]
    for rel in files:
        p = source_root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(f"data:{rel}".encode("utf-8"))

    # Symlink escaping SOURCE_DIR must be rejected
    esc_link = source_root / "pc_alpha" / "escape_symlink.jpg"
    esc_link.symlink_to(outside)

    with get_db() as conn:
        conn.executemany(
            "INSERT INTO media(path, kind) VALUES (?, 'photo')",
            [(p,) for p in files] + [("pc_alpha/escape_symlink.jpg",)],
        )
        conn.execute("INSERT INTO private_media(path) VALUES (?)", ("pc_alpha/private.jpg",))
        conn.execute("UPDATE media SET trash_date='2026-12-01' WHERE path=?", ("pc_alpha/trashed.jpg",))
        conn.execute("UPDATE media SET hidden=1 WHERE path=?", ("pc_alpha/hidden.jpg",))
        # Interrupted transfer must NOT suppress download
        conn.execute(
            "INSERT INTO mobile_transfers(transfer_id, device_id, direction, source_path, dest_path, file_size, sha256, bytes_transferred, status) "
            "VALUES ('t-int', 'dev-1', 'pc_to_phone', 'pc_alpha/top.jpg', 'pc_alpha/top.jpg', 10, 'bad', 5, 'InProgress')"
        )

    dev1_rules = [
        {"enabled": True, "sync_mode": "two_way", "phone_folder": "PhoneA", "pc_dest_folder": "pc_alpha"},
        # Overlapping rule for same PC folder -> must not duplicate transfers
        {"enabled": True, "sync_mode": "download_only", "phone_folder": "PhoneA_Dup", "pc_dest_folder": "pc_alpha"},
        {"enabled": True, "sync_mode": "pc_to_phone", "phone_folder": "PhoneB", "pc_dest_folder": "pc_beta"},
    ]
    monkeypatch.setattr(mobile, "list_mobile_sync_rules", lambda dev: dev1_rules if dev == "dev-1" else [])

    # dev-1 gets authorized non-private, non-trashed, non-hidden, non-escaping files without duplicates
    scoped_dev1 = ctrl._android_scoped_sync_downloads("dev-1", [])
    assert sorted(x["rel_path"] for x in scoped_dev1) == [
        "PhoneA/nested/child.jpg",
        "PhoneA/top.jpg",
        "PhoneB/b1.jpg",
    ]
    assert len(scoped_dev1) == 3

    # Duplicate content already on phone (matched by sha256 in manifest) is skipped
    top_sha = hashlib.sha256(b"data:pc_alpha/top.jpg").hexdigest()
    with get_db() as conn:
        conn.execute("UPDATE media SET hash=? WHERE path=?", (top_sha, "pc_alpha/top.jpg"))
    scoped_dedup = ctrl._android_scoped_sync_downloads(
        "dev-1",
        [{"rel_path": "PhoneA/top.jpg", "sha256": top_sha, "size": 18}],
    )
    assert sorted(x["rel_path"] for x in scoped_dedup) == [
        "PhoneA/nested/child.jpg",
        "PhoneB/b1.jpg",
    ]

    # Device isolation: dev-2 has empty rules -> fail closed
    assert ctrl._android_scoped_sync_downloads("dev-2", []) == []

    # Invalid traversal in pc_dest_folder -> rejected
    monkeypatch.setattr(
        mobile,
        "list_mobile_sync_rules",
        lambda _dev: [{"enabled": True, "sync_mode": "two_way", "phone_folder": "PhoneA", "pc_dest_folder": "../outside"}],
    )
    with pytest.raises(ValueError, match="traversal"):
        ctrl._android_scoped_sync_downloads("dev-1", [])

    # Direct helper rejects invalid relative hints
    assert ctrl.map_pc_path_to_phone_rule(dev1_rules[0], "pc_alpha/top.jpg", "../escape.jpg") is None
    assert ctrl.map_pc_path_to_phone_rule(dev1_rules[0], "/etc/passwd") is None


# ---------------------------------------------------------------------------
# CODEX-005: Worker CPU/RAM enforcement, threads, profiles, containment, recovery
# ---------------------------------------------------------------------------


def test_codex005_profiles_persistence_threads_and_honest_enforcement_status(tmp_path: Path):
    cfg_dir = tmp_path / "wrk_cfg"
    w1 = WorkerClient(config_dir=cfg_dir)

    for mode, exp_cpu, exp_ram in (("eco", 40, 1024), ("balanced", 65, 1536), ("performance", 90, 3072)):
        eff = w1.set_profile(mode)
        assert eff["mode"] == mode
        assert eff["cpu_limit_pct"] == exp_cpu
        assert eff["ram_limit_mb"] == exp_ram

    custom_eff = w1.set_profile("custom", cpu_limit_pct=35, ram_limit_mb=640, max_threads=3)
    assert custom_eff["mode"] == "custom"
    assert custom_eff["cpu_limit_pct"] == 35
    assert custom_eff["ram_limit_mb"] == 640
    assert custom_eff["max_threads"] == 3
    assert os.environ["OMP_NUM_THREADS"] == "3"
    assert os.environ["OPENBLAS_NUM_THREADS"] == "3"
    assert os.environ["MKL_NUM_THREADS"] == "3"
    assert cv2.getNumThreads() == 3

    # Restart persistence: new WorkerClient reads persisted profile and custom limits
    w2 = WorkerClient(config_dir=cfg_dir)
    req = w2.get_requested_limits()
    assert req == {"mode": "custom", "cpu_limit_pct": 35, "ram_limit_mb": 640, "max_threads": 3}

    w2.write_status_snapshot()
    snap = json.loads(w2.status_path.read_text(encoding="utf-8"))
    assert snap["requested_limits"] == req
    assert snap["limits"]["cpu_limit_pct"] == 35
    assert "enforcement" in snap
    if not snap["enforcement"]["os_enforced"]:
        assert "Best-Effort" in snap["enforcement"]["label"]


def test_codex005_bounded_cpu_ram_enforcement_child_containment_and_recovery(tmp_path: Path, monkeypatch):
    w = WorkerClient(config_dir=tmp_path / "wrk_enf")
    enf = w._enforcer

    # 1. Child-process containment measurement with a bounded sleep child process
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(1.5)"])
    try:
        metrics = enf.measure_process_tree()
        assert metrics["child_count"] >= 1.0
        assert metrics["rss_mb"] > 0.0
    finally:
        child.terminate()
        child.wait(timeout=5)

    # 2. Linux systemd-run --user containment wrapper when available
    if sys.platform.startswith("linux") and _ResourceEnforcer.systemd_user_available():
        wrapped, contained = _ResourceEnforcer.build_contained_command(
            [sys.executable, "-c", "print('ok')"],
            {"cpu_limit_pct": 50, "ram_limit_mb": 512},
        )
        assert contained is True
        assert wrapped[:3] == ["systemd-run", "--user", "--scope"]

    # 3. CPU backpressure triggers measurable delay when process-tree CPU exceeds limit, while honoring pause/stop
    monkeypatch.setattr(enf, "measure_process_tree", lambda: {"rss_mb": 50.0, "cpu_pct_normalized": 95.0, "child_count": 0.0})
    t0 = time.perf_counter()
    enf.enforce_step({"cpu_limit_pct": 25, "ram_limit_mb": 1024}, w._stop_ev, lambda: False)
    elapsed = time.perf_counter() - t0
    assert elapsed >= 0.10

    # Stop event interrupts CPU throttling immediately
    w._stop_ev.set()
    t1 = time.perf_counter()
    enf.enforce_step({"cpu_limit_pct": 25, "ram_limit_mb": 1024}, w._stop_ev, lambda: False)
    assert (time.perf_counter() - t1) < 0.05
    w._stop_ev.clear()

    # 4. RAM limit exceeded invokes cache release and raises ResourceLimitExceeded if still over limit
    released = []
    monkeypatch.setattr(enf, "measure_process_tree", lambda: {"rss_mb": 900.0, "cpu_pct_normalized": 10.0, "child_count": 0.0})
    with pytest.raises(ResourceLimitExceeded, match="exceeded limit"):
        enf.enforce_step(
            {"cpu_limit_pct": 65, "ram_limit_mb": 512},
            w._stop_ev,
            lambda: False,
            on_release_cache_fn=lambda: released.append("released"),
        )
    assert released == ["released"]


def test_codex005_job_recovery_dedup_and_heartbeat_continuity(tmp_path: Path, monkeypatch):
    w = WorkerClient(config_dir=tmp_path / "wrk_rec")
    w.cfg.update({"host": "127.0.0.1", "port": 8767, "device_id": "w1", "auth_token": "tok", "cert_sha256": "a" * 64})

    calls: list[tuple[str, dict]] = []
    jobs = [
        {"job": {"job_id": "job-1", "person_name": "Alice", "task_id": "t-1", "items": []}},
        {"job": {"job_id": "job-1", "person_name": "Alice", "task_id": "t-1", "items": []}},
        {"job": None},
    ]

    def _fake_post(path: str, payload: dict, timeout: int = 15):
        calls.append((path, payload))
        if path == "/api/v1/heartbeat":
            return {"revoked": False, "update_available": False}
        if path == "/api/v1/jobs/lease":
            return jobs.pop(0)
        if path == "/api/v1/jobs/submit":
            return {"acknowledged": True, "committed": 0}
        return {}

    monkeypatch.setattr(w, "_post", _fake_post)

    # First run leases and raises ResourceLimitExceeded -> recovers cleanly without submitting corrupt results
    monkeypatch.setattr(w, "_process_job", lambda _job: (_ for _ in ()).throw(ResourceLimitExceeded("RAM cap")))
    assert w.run_once() is False
    assert "resource_limit_exceeded" in w.log_path.read_text(encoding="utf-8")
    assert w.worker_state == "Connected-Idle"
    assert not any(p == "/api/v1/jobs/submit" for p, _ in calls)

    # Second run leases job-1, succeeds, and submits once
    monkeypatch.setattr(w, "_process_job", lambda _job: [])
    assert w.run_once() is True
    assert sum(1 for p, _ in calls if p == "/api/v1/jobs/submit") == 1

    # Third run receives duplicate job-1 -> deduplicated, not submitted again; heartbeat continues
    assert w.run_once() is False
    assert sum(1 for p, _ in calls if p == "/api/v1/jobs/submit") == 1
    assert sum(1 for p, _ in calls if p == "/api/v1/heartbeat") == 3
