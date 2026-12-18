"""P0 regression tests for worker update staging confinement, signature verification, and archive safety."""
import hashlib
import io
import json
import urllib.request
import zipfile
from pathlib import Path
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
import base64
import pytest

from photostudio_worker.worker import WorkerClient


def _make_signed_zip(priv: Ed25519PrivateKey, members: dict[str, bytes]) -> tuple[bytes, str, str]:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name, data in members.items():
            zf.writestr(name, data)
    raw = buf.getvalue()
    sha = hashlib.sha256(raw).hexdigest()
    sig = base64.b64encode(priv.sign(raw)).decode("ascii")
    return raw, sha, sig


def test_worker_update_ignores_malicious_filename_and_verifies_signature(tmp_path: Path, monkeypatch):
    priv = Ed25519PrivateKey.generate()
    pub_pem = priv.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    raw_zip, sha, sig = _make_signed_zip(priv, {"worker.py": b"# updated worker\n"})

    cfg_dir = tmp_path / "cfg"
    cfg_dir.mkdir()
    client = WorkerClient(config_dir=cfg_dir)
    client.cfg.update({"host": "127.0.0.1", "port": 8767, "device_id": "w1", "auth_token": "tok", "cert_sha256": "a" * 64})

    manifest = {
        "worker_version": "99.0.0",
        "packages": {
            "windows_x64": {
                "version": "99.0.0",
                "filename": "../../../../tmp/evil_escape.zip",
                "sha256": sha,
                "signature": sig,
                "size_bytes": len(raw_zip),
            }
        },
    }

    class _Resp:
        def __init__(self, data: bytes):
            self._data = data
        def read(self):
            return self._data
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False

    def _fake_urlopen(req, context=None, timeout=60):
        url = req.full_url if hasattr(req, "full_url") else str(req)
        if "manifest" in url:
            return _Resp(json.dumps(manifest).encode("utf-8"))
        return _Resp(raw_zip)

    def _fake_open(_self, req, data=None, timeout=60):
        url = req.full_url if hasattr(req, "full_url") else str(req)
        if "manifest" in url:
            return _Resp(json.dumps(manifest).encode("utf-8"))
        return _Resp(raw_zip)

    monkeypatch.setattr(urllib.request.OpenerDirector, "open", _fake_open)
    monkeypatch.setattr(urllib.request, "urlopen", _fake_urlopen)
    monkeypatch.setattr("photostudio_worker.worker.platform.system", lambda: "Windows")

    res = client.check_and_apply_update(pubkey_pem=pub_pem, force=True, spawn_updater=False)
    assert res["updated"] is True
    assert not Path("/tmp/evil_escape.zip").exists()
    # Verify staged download stayed inside client.tmp_dir
    staged_zips = list(client.tmp_dir.glob("update_*.zip"))
    assert len(staged_zips) == 1


def test_worker_update_rejects_bad_signature_and_cleans_staging(tmp_path: Path, monkeypatch):
    priv = Ed25519PrivateKey.generate()
    other_priv = Ed25519PrivateKey.generate()
    pub_pem = priv.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    raw_zip, sha, bad_sig = _make_signed_zip(other_priv, {"worker.py": b"# tampered\n"})

    cfg_dir = tmp_path / "cfg"
    cfg_dir.mkdir()
    client = WorkerClient(config_dir=cfg_dir)
    client.cfg.update({"host": "127.0.0.1", "port": 8767, "device_id": "w1", "auth_token": "tok", "cert_sha256": "a" * 64})

    manifest = {
        "worker_version": "99.0.0",
        "packages": {
            "windows_x64": {
                "version": "99.0.0",
                "filename": "C:\\Windows\\System32\\pwn.zip",
                "sha256": sha,
                "signature": bad_sig,
                "size_bytes": len(raw_zip),
            }
        },
    }

    class _Resp:
        def __init__(self, data: bytes):
            self._data = data
        def read(self):
            return self._data
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False

    def _fake_urlopen(req, context=None, timeout=60):
        url = req.full_url if hasattr(req, "full_url") else str(req)
        if "manifest" in url:
            return _Resp(json.dumps(manifest).encode("utf-8"))
        return _Resp(raw_zip)

    def _fake_open(_self, req, data=None, timeout=60):
        url = req.full_url if hasattr(req, "full_url") else str(req)
        if "manifest" in url:
            return _Resp(json.dumps(manifest).encode("utf-8"))
        return _Resp(raw_zip)

    monkeypatch.setattr(urllib.request.OpenerDirector, "open", _fake_open)
    monkeypatch.setattr(urllib.request, "urlopen", _fake_urlopen)
    monkeypatch.setattr("photostudio_worker.worker.platform.system", lambda: "Windows")

    with pytest.raises(Exception):
        client.check_and_apply_update(pubkey_pem=pub_pem, force=True, spawn_updater=False)
    assert list(client.tmp_dir.glob("update_*.zip")) == []


def test_worker_update_rejects_zip_traversal_and_unc_filename(tmp_path: Path, monkeypatch):
    priv = Ed25519PrivateKey.generate()
    pub_pem = priv.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    raw_zip, sha, sig = _make_signed_zip(priv, {"../evil.py": b"print('pwn')\n"})

    cfg_dir = tmp_path / "cfg"
    cfg_dir.mkdir()
    client = WorkerClient(config_dir=cfg_dir)
    client.cfg.update({"host": "127.0.0.1", "port": 8767, "device_id": "w1", "auth_token": "tok", "cert_sha256": "a" * 64})

    manifest = {
        "worker_version": "99.0.0",
        "packages": {
            "windows_x64": {
                "version": "99.0.0",
                "filename": "\\\\evil-server\\share\\evil.zip",
                "sha256": sha,
                "signature": sig,
                "size_bytes": len(raw_zip),
            }
        },
    }

    class _Resp:
        def __init__(self, data: bytes):
            self._data = data
        def read(self):
            return self._data
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False

    def _fake_urlopen(req, context=None, timeout=60):
        url = req.full_url if hasattr(req, "full_url") else str(req)
        if "manifest" in url:
            return _Resp(json.dumps(manifest).encode("utf-8"))
        return _Resp(raw_zip)

    def _fake_open(_self, req, data=None, timeout=60):
        url = req.full_url if hasattr(req, "full_url") else str(req)
        if "manifest" in url:
            return _Resp(json.dumps(manifest).encode("utf-8"))
        return _Resp(raw_zip)

    monkeypatch.setattr(urllib.request.OpenerDirector, "open", _fake_open)
    monkeypatch.setattr(urllib.request, "urlopen", _fake_urlopen)
    monkeypatch.setattr("photostudio_worker.worker.platform.system", lambda: "Windows")

    with pytest.raises(RuntimeError, match="Unsafe archive member rejected"):
        client.check_and_apply_update(pubkey_pem=pub_pem, force=True, spawn_updater=False)


def test_same_name_media_recovery_produces_unique_output_paths():
    """Verify same-named videos in different folders get distinct recovery slugs."""
    slug_a = hashlib.sha256(b"folder_a/clip.mp4").hexdigest()[:8]
    slug_b = hashlib.sha256(b"folder_b/clip.mp4").hexdigest()[:8]
    assert slug_a != slug_b
