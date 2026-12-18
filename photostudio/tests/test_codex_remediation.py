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


# ---------------------------------------------------------------------------
# CODEX-006: Worker AI result & SFace embedding integrity validation
# ---------------------------------------------------------------------------


def _unit_vec_b64(seed: float = 1.0, dim: int = 128) -> str:
    import base64
    import numpy as np

    vec = np.arange(1, dim + 1, dtype="<f4") + np.float32(seed)
    vec = vec / np.linalg.norm(vec)
    return base64.b64encode(vec.astype("<f4").tobytes()).decode("ascii")


def _valid_face(face_idx: int = 0, seed: float = 1.0) -> dict:
    return {
        "face_idx": face_idx,
        "x": 10 + face_idx * 50,
        "y": 15,
        "w": 40,
        "h": 40,
        "det_score": 0.92,
        "quality_score": 0.88,
        "quality_ok": True,
        "orientation": "front",
        "embedding_b64": _unit_vec_b64(seed=seed),
    }


@pytest.mark.parametrize(
    "bad_name,bad_face_mutator",
    [
        ("one_byte_embedding", lambda: {"face_idx": 0, "x": 10, "y": 10, "w": 40, "h": 40, "det_score": 0.9, "embedding_b64": "AQ=="}),
        ("empty_embedding", lambda: {**_valid_face(), "embedding_b64": ""}),
        ("wrong_dimensions_64f", lambda: {**_valid_face(), "embedding_b64": _unit_vec_b64(dim=64)}),
        ("invalid_base64", lambda: {**_valid_face(), "embedding_b64": "!!!not-base64!!!"}),
        ("oversized_payload", lambda: {**_valid_face(), "embedding_b64": "A" * 1028}),
        ("negative_coord", lambda: {**_valid_face(), "x": -1}),
        ("zero_width", lambda: {**_valid_face(), "w": 0}),
        ("bad_det_score", lambda: {**_valid_face(), "det_score": 1.5}),
        ("non_dict_face", lambda: "bad-face-entry"),
    ],
)
def test_codex006_rejects_malformed_embeddings_and_faces_atomically(tmp_path: Path, monkeypatch, bad_name: str, bad_face_mutator):
    from photostudio.tests.test_phase1_remediation import _setup_isolated_env, _seed_worker_and_job

    _, _, _, db, cs, _ = _setup_isolated_env(tmp_path, monkeypatch)
    ids = _seed_worker_and_job(db, f"job-{bad_name}", ["a.jpg", "b.jpg"])

    # Seed existing valid embedding & person assignment that must remain untouched on rejection
    with db.get_db() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO face_embeddings(media_id, path, face_idx, x, y, w, h, det_score, quality_ok, embedding) "
            "VALUES (?, 'a.jpg', 0, 5, 5, 30, 30, 0.9, 1, ?)",
            (ids["a.jpg"], b"\x01" * 512),
        )

    # Mixed batch: a.jpg is valid, b.jpg has the malformed face
    ok, res = cs._ControllerHandler._handle_submit(
        "wrk-1",
        {
            "job_id": f"job-{bad_name}",
            "model_version": cs.AI_MODEL_VERSION,
            "results": [
                {"media_id": ids["a.jpg"], "rel_path": "a.jpg", "faces": [_valid_face(0)]},
                {"media_id": ids["b.jpg"], "rel_path": "b.jpg", "faces": [bad_face_mutator()]},
            ],
        },
    )
    assert ok is False, f"Expected rejection for {bad_name}, got {res}"

    with db.get_db(readonly=True) as conn:
        row_a = conn.execute("SELECT embedding FROM face_embeddings WHERE path='a.jpg'").fetchone()
        row_b = conn.execute("SELECT COUNT(*) FROM face_embeddings WHERE path='b.jpg'").fetchone()
        job_row = conn.execute("SELECT status, acknowledged FROM distributed_jobs WHERE job_id=?", (f"job-{bad_name}",)).fetchone()
    assert row_a[0] == b"\x01" * 512
    assert row_b[0] == 0
    assert tuple(job_row) == ("Leased", 0)


def test_codex006_nan_inf_zero_norm_model_coords_auth_lease_and_retry(tmp_path: Path, monkeypatch):
    import base64
    import numpy as np
    from photostudio.tests.test_phase1_remediation import _setup_isolated_env, _seed_worker_and_job

    _, _, _, db, cs, _ = _setup_isolated_env(tmp_path, monkeypatch)
    ids = _seed_worker_and_job(db, "job-edge", ["a.jpg", "b.jpg"])
    with db.get_db() as conn:
        conn.execute("UPDATE media SET width = 400, height = 400 WHERE path = 'a.jpg'")

    # NaN, Inf, Zero-vector, Unnormalized vector
    for vec_vals in (
        [float("nan")] * 128,
        [float("inf")] + [0.0] * 127,
        [0.0] * 128,
        [2.0] * 128,
    ):
        b64 = base64.b64encode(np.array(vec_vals, dtype="<f4").tobytes()).decode("ascii")
        ok, _ = cs._ControllerHandler._handle_submit(
            "wrk-1",
            {
                "job_id": "job-edge",
                "model_version": cs.AI_MODEL_VERSION,
                "results": [
                    {"media_id": ids["a.jpg"], "rel_path": "a.jpg", "faces": [{**_valid_face(), "embedding_b64": b64}]},
                    {"media_id": ids["b.jpg"], "rel_path": "b.jpg", "faces": []},
                ],
            },
        )
        assert ok is False

    # Wrong model version
    ok_mod, _ = cs._ControllerHandler._handle_submit(
        "wrk-1",
        {"job_id": "job-edge", "model_version": "wrong_model", "results": []},
    )
    assert ok_mod is False

    # Out-of-bounds against image_width / image_height
    ok_dim, _ = cs._ControllerHandler._handle_submit(
        "wrk-1",
        {
            "job_id": "job-edge",
            "model_version": cs.AI_MODEL_VERSION,
            "results": [
                {"media_id": ids["a.jpg"], "rel_path": "a.jpg", "image_width": 30, "image_height": 100, "faces": [_valid_face()]},
                {"media_id": ids["b.jpg"], "rel_path": "b.jpg", "faces": []},
            ],
        },
    )
    assert ok_dim is False

    # Unauthorized worker rejected
    ok_unauth, _ = cs._ControllerHandler._handle_submit(
        "wrk-other",
        {
            "job_id": "job-edge",
            "model_version": cs.AI_MODEL_VERSION,
            "results": [
                {"media_id": ids["a.jpg"], "rel_path": "a.jpg", "faces": [_valid_face()]},
                {"media_id": ids["b.jpg"], "rel_path": "b.jpg", "faces": []},
            ],
        },
    )
    assert ok_unauth is False

    # Successful retry after rejected malformed submissions (multi-face + zero-face)
    ok_retry, res_retry = cs._ControllerHandler._handle_submit(
        "wrk-1",
        {
            "job_id": "job-edge",
            "model_version": cs.AI_MODEL_VERSION,
            "results": [
                {"media_id": ids["a.jpg"], "rel_path": "a.jpg", "image_width": 400, "image_height": 400, "faces": [_valid_face(0, 1.0), _valid_face(1, 2.0)]},
                {"media_id": ids["b.jpg"], "rel_path": "b.jpg", "faces": []},
            ],
        },
    )
    assert ok_retry is True
    assert res_retry["acknowledged"] is True
    assert res_retry["committed"] == 2

    # Duplicate submission is idempotent
    ok_dup, res_dup = cs._ControllerHandler._handle_submit(
        "wrk-1",
        {
            "job_id": "job-edge",
            "model_version": cs.AI_MODEL_VERSION,
            "results": [
                {"media_id": ids["a.jpg"], "rel_path": "a.jpg", "faces": [_valid_face(0, 1.0), _valid_face(1, 2.0)]},
                {"media_id": ids["b.jpg"], "rel_path": "b.jpg", "faces": []},
            ],
        },
    )
    assert ok_dup is True
    assert res_dup["duplicate"] is True
    assert res_dup["committed"] == 0

    # Expired lease rejected
    ids2 = _seed_worker_and_job(db, "job-exp", ["a.jpg"])
    with db.get_db() as conn:
        conn.execute("UPDATE distributed_jobs SET lease_expires_at='2020-01-01T00:00:00' WHERE job_id='job-exp'")
    ok_exp, res_exp = cs._ControllerHandler._handle_submit(
        "wrk-1",
        {
            "job_id": "job-exp",
            "model_version": cs.AI_MODEL_VERSION,
            "results": [{"media_id": ids2["a.jpg"], "rel_path": "a.jpg", "faces": []}],
        },
    )
    assert ok_exp is False
    assert "expired" in res_exp["error"].lower()


# ---------------------------------------------------------------------------
# CODEX-007, CODEX-008, CODEX-009, CODEX-010, CODEX-011 hardening tests
# ---------------------------------------------------------------------------


def test_codex007_lease_validation_missing_malformed_tz_and_task_ownership(tmp_path: Path, monkeypatch):
    from photostudio.tests.test_phase1_remediation import _setup_isolated_env, _seed_worker_and_job

    _, _, _, db, cs, _ = _setup_isolated_env(tmp_path, monkeypatch)
    ids = _seed_worker_and_job(db, "job-lease", ["a.jpg"])

    # 1. Missing lease_expires_at rejected
    with db.get_db() as conn:
        conn.execute("UPDATE distributed_jobs SET lease_expires_at = NULL WHERE job_id = 'job-lease'")
    ok_null, res_null = cs._ControllerHandler._handle_submit(
        "wrk-1", {"job_id": "job-lease", "model_version": cs.AI_MODEL_VERSION, "results": [{"media_id": ids["a.jpg"], "rel_path": "a.jpg", "faces": []}]}
    )
    assert ok_null is False and "lease" in res_null["error"].lower()

    # 2. Malformed lease_expires_at rejected
    with db.get_db() as conn:
        conn.execute("UPDATE distributed_jobs SET lease_expires_at = 'not-an-iso-date' WHERE job_id = 'job-lease'")
    ok_bad, res_bad = cs._ControllerHandler._handle_submit(
        "wrk-1", {"job_id": "job-lease", "model_version": cs.AI_MODEL_VERSION, "results": [{"media_id": ids["a.jpg"], "rel_path": "a.jpg", "faces": []}]}
    )
    assert ok_bad is False and "malformed" in res_bad["error"].lower()

    # 3. Timezone-aware active lease + task_id mismatch rejected
    future_utc = (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(minutes=10)).isoformat()
    with db.get_db() as conn:
        conn.execute("UPDATE distributed_jobs SET lease_expires_at = ? WHERE job_id = 'job-lease'", (future_utc,))
    ok_task, res_task = cs._ControllerHandler._handle_submit(
        "wrk-1", {"job_id": "job-lease", "task_id": "wrong-task", "model_version": cs.AI_MODEL_VERSION, "results": [{"media_id": ids["a.jpg"], "rel_path": "a.jpg", "faces": []}]}
    )
    assert ok_task is False and "task ownership" in res_task["error"].lower()

    # 4. Valid timezone-aware active lease + matching task_id accepted
    ok_good, res_good = cs._ControllerHandler._handle_submit(
        "wrk-1", {"job_id": "job-lease", "task_id": "task-1", "model_version": cs.AI_MODEL_VERSION, "results": [{"media_id": ids["a.jpg"], "rel_path": "a.jpg", "faces": []}]}
    )
    assert ok_good is True and res_good["acknowledged"] is True


def test_codex008_enforcement_accuracy_does_not_claim_containment_without_active_scope(tmp_path: Path):
    w = WorkerClient(config_dir=tmp_path / "wrk_acc")
    enf = w.get_enforcement_status()
    if not enf["os_enforced"]:
        assert enf["child_containment"] is False
        assert enf["cpu_enforced"] is False
        assert enf["ram_enforced"] is False
        assert enf["actual_os_limits"] is None
        assert "Best-Effort" in enf["label"]


def test_codex009_authoritative_media_geometry_enforced(tmp_path: Path, monkeypatch):
    from photostudio.tests.test_phase1_remediation import _setup_isolated_env, _seed_worker_and_job

    _, _, _, db, cs, _ = _setup_isolated_env(tmp_path, monkeypatch)
    ids = _seed_worker_and_job(db, "job-geom", ["a.jpg"])
    with db.get_db() as conn:
        conn.execute("UPDATE media SET width = 100, height = 100 WHERE path = 'a.jpg'")

    # Spoofed larger worker dimensions rejected against authoritative DB metadata
    ok_spoof, res_spoof = cs._ControllerHandler._handle_submit(
        "wrk-1",
        {
            "job_id": "job-geom",
            "model_version": cs.AI_MODEL_VERSION,
            "results": [{"media_id": ids["a.jpg"], "rel_path": "a.jpg", "image_width": 500, "image_height": 500, "faces": [_valid_face(0)]}],
        },
    )
    assert ok_spoof is False and "authoritative" in res_spoof["error"].lower()

    # Face exceeding authoritative 100x100 bounds without worker dimensions rejected
    oob_face = {**_valid_face(0), "x": 80, "w": 30}
    ok_oob, res_oob = cs._ControllerHandler._handle_submit(
        "wrk-1",
        {
            "job_id": "job-geom",
            "model_version": cs.AI_MODEL_VERSION,
            "results": [{"media_id": ids["a.jpg"], "rel_path": "a.jpg", "faces": [oob_face]}],
        },
    )
    assert ok_oob is False and "image_width" in res_oob["error"].lower()

    # Valid face within authoritative 100x100 bounds succeeds
    ok_ok, res_ok = cs._ControllerHandler._handle_submit(
        "wrk-1",
        {
            "job_id": "job-geom",
            "model_version": cs.AI_MODEL_VERSION,
            "results": [{"media_id": ids["a.jpg"], "rel_path": "a.jpg", "faces": [_valid_face(0)]}],
        },
    )
    assert ok_ok is True and res_ok["committed"] == 1


def test_codex010_and_codex011_dev_loopback_and_dependency_constraints():
    repo = Path(__file__).resolve().parents[2]
    pkg = json.loads((repo / "package.json").read_text(encoding="utf-8"))
    assert "127.0.0.1" in pkg["scripts"]["dev"]
    assert "127.0.0.1" in pkg["scripts"]["preview"]
    assert "0.0.0.0" not in pkg["scripts"]["dev"]
    assert "0.0.0.0" not in pkg["scripts"]["preview"]

    vite_cfg = (repo / "vite.config.ts").read_text(encoding="utf-8")
    assert "127.0.0.1" in vite_cfg
    assert "allowedHosts: true" not in vite_cfg

    constraints = (repo / "requirements-constraints.txt").read_text(encoding="utf-8")
    assert "cryptography==" in constraints
    assert "env_platform_qt" not in constraints
    pyproj = (repo / "pyproject.toml").read_text(encoding="utf-8")
    assert ">=3.11,<3.15" in pyproj


# ---------------------------------------------------------------------------
# CODEX-009 (missing dims), CODEX-012, CODEX-013, CODEX-014, CODEX-015
# ---------------------------------------------------------------------------


def test_codex009_missing_db_dimensions_cannot_trust_worker_dims(tmp_path: Path, monkeypatch):
    from photostudio.tests.test_phase1_remediation import _setup_isolated_env, _seed_worker_and_job

    _, _, _, db, cs, _ = _setup_isolated_env(tmp_path, monkeypatch)
    ids = _seed_worker_and_job(db, "job-nodims", ["a.jpg"])

    # DB has NULL width/height and no image file on disk -> non-empty faces must fail closed
    ok_fail, res_fail = cs._ControllerHandler._handle_submit(
        "wrk-1",
        {
            "job_id": "job-nodims",
            "model_version": cs.AI_MODEL_VERSION,
            "results": [{"media_id": ids["a.jpg"], "rel_path": "a.jpg", "image_width": 500, "image_height": 500, "faces": [_valid_face(0)]}],
        },
    )
    assert ok_fail is False and "authoritative media dimensions" in res_fail["error"].lower()

    # Zero-face result remains valid even without dimensions
    ok_zf, res_zf = cs._ControllerHandler._handle_submit(
        "wrk-1",
        {
            "job_id": "job-nodims",
            "model_version": cs.AI_MODEL_VERSION,
            "results": [{"media_id": ids["a.jpg"], "rel_path": "a.jpg", "faces": []}],
        },
    )
    assert ok_zf is True and res_zf["committed"] == 1


def test_codex012_and_codex013_local_control_pinning_and_file_permissions(tmp_path: Path, monkeypatch):
    import stat

    monkeypatch.setattr(ctrl, "_control_file_path", lambda: tmp_path / "controller_control.json")
    old_umask = os.umask(0o022)
    try:
        ctrl._write_controller_control_file(8767, "ctrl-tok", "test", cert_sha256="a" * 64)
    finally:
        os.umask(old_umask)
    cpath = tmp_path / "controller_control.json"
    mode = stat.S_IMODE(cpath.stat().st_mode)
    assert mode == 0o600

    # Symlink target must be rejected
    sym = tmp_path / "sym_control.json"
    sym.symlink_to(tmp_path / "target.txt")
    monkeypatch.setattr(ctrl, "_control_file_path", lambda: sym)
    with pytest.raises(PermissionError, match="symlink"):
        ctrl._write_controller_control_file(8767, "ctrl-tok", "test", cert_sha256="a" * 64)

    # Local controller query must reject rogue TLS cert (wrong pin) without sending X-PhotoStudio-Control
    cert_valid, key_valid, pin_valid = _make_self_signed_cert(tmp_path, "local_valid")
    cert_rogue, key_rogue, _ = _make_self_signed_cert(tmp_path, "local_rogue")
    received_ctrl_headers: list[str] = []

    class _LocalApi(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            received_ctrl_headers.append(self.headers.get("X-PhotoStudio-Control", ""))
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps({"ok": True}).encode("utf-8"))

        def log_message(self, *args):
            pass

    rogue_srv, rogue_port = _start_server(_LocalApi, (cert_rogue, key_rogue))
    valid_srv, valid_port = _start_server(_LocalApi, (cert_valid, key_valid))
    try:
        monkeypatch.setattr(ctrl, "_control_file_path", lambda: cpath)
        ctrl._write_controller_control_file(rogue_port, "secret-ctrl", "test", cert_sha256=pin_valid)
        assert ctrl._query_remote_controller("/api/v1/local/status") is None
        assert received_ctrl_headers == []

        ctrl._write_controller_control_file(valid_port, "secret-ctrl", "test", cert_sha256=pin_valid)
        assert ctrl._query_remote_controller("/api/v1/local/status") == {"ok": True}
        assert received_ctrl_headers == ["secret-ctrl"]
    finally:
        rogue_srv.shutdown()
        rogue_srv.server_close()
        valid_srv.shutdown()
        valid_srv.server_close()


def test_codex014_mount_preflight_fails_closed_when_proc_mounts_unreadable(tmp_path: Path, monkeypatch):
    from photostudio.services import desktop_bridge as db_bridge

    monkeypatch.setenv("PHOTOSTUDIO_TEST_DB", str(tmp_path / "preflight.db"))
    init_db()
    fake_src = Path("/run/media/synthetic_ro_test")
    monkeypatch.setattr(db_bridge._cfg, "SOURCE_DIR", fake_src)
    monkeypatch.setattr(db_bridge._cfg, "APP_DIR", tmp_path)
    monkeypatch.setattr(db_bridge._cfg, "V9_TEST_OUTPUT_DIR", tmp_path / "out")
    monkeypatch.setattr(db_bridge._cfg, "is_external_library_mounted", lambda: True)
    monkeypatch.setattr(db_bridge.os, "access", lambda _p, _m: False)

    orig_read_text = Path.read_text

    def _fail_mounts(self, *args, **kwargs):
        if str(self) == "/proc/mounts":
            raise OSError("unreadable /proc/mounts")
        return orig_read_text(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", _fail_mounts)
    with pytest.raises(PermissionError, match="not strictly read-only"):
        db_bridge.verify_isolated_functional_test_preflight()


def test_codex015_malformed_mobile_permissions_fail_closed(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("PHOTOSTUDIO_TEST_DB", str(tmp_path / "mob.db"))
    init_db()
    tok = "valid-mob-token"
    tok_hash = mobile._hash_token(tok)
    with get_db() as conn:
        conn.execute(
            "INSERT INTO mobile_devices(device_id, device_name, auth_token_hash, permissions_json, revoked, approval_status) "
            "VALUES ('m-bad', 'PhoneBad', ?, '{malformed-json', 0, 'approved')",
            (tok_hash,),
        )
        conn.execute(
            "INSERT INTO mobile_devices(device_id, device_name, auth_token_hash, permissions_json, revoked, approval_status) "
            "VALUES ('m-ok', 'PhoneOk', ?, '{\"upload_media\": false}', 0, 'approved')",
            (tok_hash,),
        )

    assert mobile.authenticate_mobile_device("m-bad", tok) is None
    ok_dev = mobile.authenticate_mobile_device("m-ok", tok)
    assert ok_dev is not None and ok_dev["permissions"]["upload_media"] is False


def test_ps_last_seen_worker_reload_and_shutdown_no_unhandled_thread_exception(tmp_path: Path, monkeypatch):
    import importlib
    import threading

    monkeypatch.setenv("PHOTOSTUDIO_TEST_DB", str(tmp_path / "last_seen.db"))
    init_db()
    tok = "tok-last-seen"
    with get_db() as conn:
        conn.execute(
            "INSERT INTO mobile_devices(device_id, device_name, auth_token_hash, permissions_json, revoked, approval_status) "
            "VALUES ('m-ls', 'PhoneLS', ?, '{}', 0, 'approved')",
            (mobile._hash_token(tok),),
        )

    thread_excs: list[BaseException] = []
    orig_excepthook = threading.excepthook
    threading.excepthook = lambda args: thread_excs.append(args.exc_value)
    try:
        assert mobile.authenticate_mobile_device("m-ls", tok, "127.0.0.1") is not None
        old_cond = mobile._LAST_SEEN_COND
        old_stop = mobile._LAST_SEEN_STOP_EV
        # Simulate module reload while background worker is running
        importlib.reload(mobile)
        assert mobile._LAST_SEEN_COND is not old_cond
        # Stop the pre-reload worker cleanly
        with old_cond:
            old_stop.set()
            old_cond.notify_all()
        mobile.shutdown_last_seen_worker(wait=True, timeout=2.0)
        assert thread_excs == []
    finally:
        threading.excepthook = orig_excepthook
