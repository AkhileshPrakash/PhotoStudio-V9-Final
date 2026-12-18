"""Local Network Mobile Integration, Pairing, Resumable Backup, Sync Engine & OpenAPI Service."""
from __future__ import annotations

import datetime
import hashlib
import hmac
import json
import os
import secrets
import shutil
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from ..core import config as _cfg
from ..core.config import BUILD_VERSION
from ..core.database import get_db

DEFAULT_MOBILE_PERMISSIONS: Dict[str, bool] = {
    "browse_library": True,
    "upload_media": True,
    "download_media": True,
    "sync_folders": True,
    "manage_albums": False,
    "manage_people": False,
    "manage_ai_tasks": False,
    "review_ai_matches": False,
    "admin_controls": False,
}


def _now_iso() -> str:
    return datetime.datetime.now().isoformat(timespec="seconds")


def _hash_token(tok: str) -> str:
    return hashlib.sha256(tok.encode("utf-8")).hexdigest()


def _upload_tmp_dir() -> Path:
    d = _cfg.SOURCE_DIR / ".photostudio_ai" / "mobile_upload_tmp"
    d.mkdir(parents=True, exist_ok=True)
    return d


def safe_resolve_source_path(rel_path: str) -> Path:
    """Resolve a relative path strictly under SOURCE_DIR; prevent path traversal."""
    clean = str(rel_path or "").replace("\\", "/").lstrip("/")
    if not clean or ".." in Path(clean).parts:
        raise ValueError("Invalid path: traversal not allowed")
    root = _cfg.SOURCE_DIR.resolve()
    target = (_cfg.SOURCE_DIR / clean).resolve()
    if target != root and root not in target.parents:
        raise ValueError("Invalid path: escapes library root")
    return target


def _collision_safe_path(dest: Path) -> Path:
    if not dest.exists():
        return dest
    stem, suffix = dest.stem, dest.suffix
    idx = 1
    while True:
        cand = dest.with_name(f"{stem}_{idx}{suffix}")
        if not cand.exists():
            return cand
        idx += 1


def _get_live_cert_sha256() -> str:
    """Return lowercase 64-char SHA-256 hex fingerprint of the controller TLS leaf certificate."""
    try:
        from .controller_server import _ensure_tls_certs
        from cryptography import x509
        from cryptography.hazmat.primitives import hashes
        crt_path, _ = _ensure_tls_certs()
        cert = x509.load_pem_x509_certificate(crt_path.read_bytes())
        return cert.fingerprint(hashes.SHA256()).hex()
    except Exception:
        return ""


def _get_active_controller_port() -> int:
    try:
        from .controller_server import get_authoritative_controller_status
        st = get_authoritative_controller_status()
        p = int(st.get("port") or 0)
        if p > 0:
            return p
    except Exception:
        pass
    try:
        return int(_cfg.Settings.load().controller_port or 8765)
    except Exception:
        return 8765


def create_mobile_pairing_code(ttl_minutes: int = 5, host_override: str = "", port_override: int = 0) -> Dict[str, Any]:
    """Generate a short-lived single-use mobile pairing token with full 64-char TLS cert QR payload."""
    from .device_manager_service import get_network_endpoints
    from .qr_svg import qr_svg_from_text

    code = f"MOB-{secrets.token_hex(3).upper()}"
    now = datetime.datetime.now()
    exp = (now + datetime.timedelta(minutes=ttl_minutes)).isoformat(timespec="seconds")
    with get_db() as conn:
        conn.execute(
            "INSERT INTO mobile_pairing_tokens(code, expires_at, used, created_at) VALUES(?, ?, 0, ?)",
            (code, exp, now.isoformat(timespec="seconds")),
        )

    port = int(port_override or _get_active_controller_port())
    net = get_network_endpoints(port)
    host = host_override.strip() or net["lan_ip"]
    cert_sha256 = _get_live_cert_sha256()
    cert_prefix = cert_sha256[:16] if cert_sha256 else ""
    qr_payload: Dict[str, Any] = {
        "service": "photostudio",
        "api_version": "v1",
        "host": host,
        "port": port,
        "code": code,
        "cert_sha256_prefix": cert_prefix,
        "cert_sha256": cert_sha256,
    }
    qr_json = json.dumps(qr_payload, separators=(",", ":"))
    try:
        qr_svg = qr_svg_from_text(qr_json)
    except Exception:
        qr_svg = ""
    return {
        "code": code,
        "expires_at": exp,
        "ttl_minutes": ttl_minutes,
        "host": host,
        "lan_ips": net["lan_ips"],
        "tailscale_ip": net["tailscale_ip"],
        "tailscale_connected": net["tailscale_connected"],
        "port": port,
        "udp_discovery_port": 8766,
        "api_version": "v1",
        "contract_version": f"1.2.0-ps{BUILD_VERSION}",
        "cert_sha256": cert_sha256,
        "cert_sha256_prefix": cert_prefix,
        "qr_payload": qr_payload,
        "qr_json": qr_json,
        "qr_svg": qr_svg,
    }


def pair_mobile_device(
    code: str,
    device_name: str,
    device_model: str = "",
    os_version: str = "",
    ip_address: str = "",
    installation_id: str = "",
    installation_type: str = "normal",
    apk_version: str = "",
    require_approval: bool = False,
) -> Tuple[bool, Dict[str, Any]]:
    """Pair a mobile installation (Normal or Secure Folder as separate client) using a single-use token."""
    clean_code = code.strip()
    itype = "secure_folder" if str(installation_type).strip().lower() == "secure_folder" else "normal"
    inst_id = installation_id.strip() or f"inst_{secrets.token_hex(4)}"
    safe_dev = "".join(c if c.isalnum() or c in "-_" else "_" for c in (device_name.strip() or "Android"))
    backup_dest = f"Mobile_Backups/{safe_dev}_{itype}"
    approval = "pending" if require_approval else "approved"
    now_iso = _now_iso()
    with get_db() as conn:
        row = conn.execute(
            "SELECT expires_at, used FROM mobile_pairing_tokens WHERE code = ?",
            (clean_code,),
        ).fetchone()
        if not row:
            return False, {"error": "Invalid pairing code"}
        if int(row[1]) != 0:
            return False, {"error": "Pairing code already used"}
        if str(row[0]) < now_iso:
            return False, {"error": "Pairing code expired"}

        conn.execute("UPDATE mobile_pairing_tokens SET used = 1 WHERE code = ?", (clean_code,))
        did = f"mob_{secrets.token_hex(6)}"
        token = secrets.token_urlsafe(32)
        conn.execute(
            "INSERT INTO mobile_devices"
            "(device_id, device_name, device_model, os_version, auth_token_hash, permissions_json, "
            "private_authorized, approved_networks_json, ip_address, last_seen, revoked, created_at, "
            "installation_id, installation_type, apk_version, backup_dest_dir, approval_status) "
            "VALUES(?, ?, ?, ?, ?, ?, 0, '[]', ?, ?, 0, ?, ?, ?, ?, ?, ?)",
            (
                did,
                device_name.strip() or "Android Device",
                device_model.strip(),
                os_version.strip(),
                _hash_token(token),
                json.dumps(DEFAULT_MOBILE_PERMISSIONS),
                ip_address,
                now_iso,
                now_iso,
                inst_id,
                itype,
                apk_version.strip(),
                backup_dest,
                approval,
            ),
        )
    return True, {
        "device_id": did,
        "auth_token": token,
        "installation_id": inst_id,
        "installation_type": itype,
        "backup_dest_dir": backup_dest,
        "approval_status": approval,
        "permissions": DEFAULT_MOBILE_PERMISSIONS,
        "controller_version": BUILD_VERSION,
        "api_version": "v1",
    }


import atexit as _atexit
import threading as _threading

_LAST_SEEN_CACHE: Dict[str, float] = {}
_LAST_SEEN_PENDING: Dict[str, Tuple[str, str]] = {}
_LAST_SEEN_MAX_PENDING = 256
_LAST_SEEN_COND = _threading.Condition()
_LAST_SEEN_WORKER: Optional[_threading.Thread] = None
_LAST_SEEN_STOP_EV = _threading.Event()
_LAST_SEEN_STATS: Dict[str, int] = {"coalesced": 0, "dropped": 0, "processed": 0}


def _last_seen_worker_loop(
    cond: _threading.Condition,
    pending: Dict[str, Tuple[str, str]],
    stop_ev: _threading.Event,
    stats: Dict[str, int],
) -> None:
    while True:
        with cond:
            while not pending and not stop_ev.is_set():
                cond.wait(timeout=1.0)
            if stop_ev.is_set() and not pending:
                return
            did, (ts_val, ip_addr) = next(iter(pending.items()))
            del pending[did]
        try:
            with get_db() as conn:
                conn.execute(
                    "UPDATE mobile_devices SET last_seen = ?, ip_address = COALESCE(NULLIF(?, ''), ip_address) WHERE device_id = ?",
                    (ts_val, ip_addr, did),
                )
            with cond:
                stats["processed"] += 1
        except Exception:
            pass


def _ensure_last_seen_worker() -> None:
    global _LAST_SEEN_WORKER
    # Called under _LAST_SEEN_COND lock by authenticate_mobile_device
    if _LAST_SEEN_WORKER is None or not _LAST_SEEN_WORKER.is_alive():
        _LAST_SEEN_STOP_EV.clear()
        _LAST_SEEN_WORKER = _threading.Thread(
            target=_last_seen_worker_loop,
            args=(_LAST_SEEN_COND, _LAST_SEEN_PENDING, _LAST_SEEN_STOP_EV, _LAST_SEEN_STATS),
            daemon=True,
            name="ps-last-seen-worker",
        )
        _LAST_SEEN_WORKER.start()


def shutdown_last_seen_worker(wait: bool = True, timeout: float = 3.0) -> None:
    """Gracefully drain pending last_seen updates and stop the bounded background worker."""
    global _LAST_SEEN_WORKER
    with _LAST_SEEN_COND:
        _LAST_SEEN_STOP_EV.set()
        _LAST_SEEN_COND.notify_all()
        t = _LAST_SEEN_WORKER
    if wait and t is not None and t.is_alive():
        t.join(timeout=timeout)
    with _LAST_SEEN_COND:
        if t is not None and not t.is_alive() and _LAST_SEEN_WORKER is t:
            _LAST_SEEN_WORKER = None


def get_last_seen_queue_stats() -> Dict[str, Any]:
    with _LAST_SEEN_COND:
        return {
            "pending_count": len(_LAST_SEEN_PENDING),
            "max_pending": _LAST_SEEN_MAX_PENDING,
            "coalesced": _LAST_SEEN_STATS["coalesced"],
            "dropped": _LAST_SEEN_STATS["dropped"],
            "processed": _LAST_SEEN_STATS["processed"],
            "worker_alive": bool(_LAST_SEEN_WORKER and _LAST_SEEN_WORKER.is_alive()),
        }


_atexit.register(shutdown_last_seen_worker, True, 2.0)


def authenticate_mobile_device(device_id: str, token: str, ip_address: str = "") -> Optional[Dict[str, Any]]:
    if not device_id or not token:
        return None
    with get_db(readonly=True) as conn:
        row = conn.execute(
            "SELECT device_name, auth_token_hash, permissions_json, private_authorized, revoked, "
            "COALESCE(installation_type, 'normal'), COALESCE(approval_status, 'approved'), backup_dest_dir "
            "FROM mobile_devices WHERE device_id = ?",
            (device_id,),
        ).fetchone()
    if not row or int(row[4]) != 0 or str(row[6]) != "approved":
        return None
    if not hmac.compare_digest(str(row[1] or ""), _hash_token(token)):
        return None

    # Throttle last_seen DB writes to once per 30s per device with bounded coalescing queue
    import time as _time
    now_mono = _time.monotonic()
    with _LAST_SEEN_COND:
        if now_mono - _LAST_SEEN_CACHE.get(device_id, 0.0) >= 30.0:
            _LAST_SEEN_CACHE[device_id] = now_mono
            if device_id in _LAST_SEEN_PENDING:
                _LAST_SEEN_STATS["coalesced"] += 1
            elif len(_LAST_SEEN_PENDING) >= _LAST_SEEN_MAX_PENDING:
                oldest = next(iter(_LAST_SEEN_PENDING))
                del _LAST_SEEN_PENDING[oldest]
                _LAST_SEEN_STATS["dropped"] += 1
            _LAST_SEEN_PENDING[device_id] = (_now_iso(), ip_address)
            _ensure_last_seen_worker()
            _LAST_SEEN_COND.notify()
    raw_perms = row[2]
    if raw_perms is None or str(raw_perms).strip() == "":
        perms = dict(DEFAULT_MOBILE_PERMISSIONS)
    else:
        try:
            parsed_perms = json.loads(str(raw_perms))
        except Exception:
            return None
        if not isinstance(parsed_perms, dict):
            return None
        perms = dict(DEFAULT_MOBILE_PERMISSIONS)
        for k, v in parsed_perms.items():
            if k in perms:
                perms[k] = bool(v)
    return {
        "device_id": device_id,
        "device_name": row[0],
        "permissions": perms,
        "private_authorized": bool(row[3]),
        "installation_type": row[5],
        "approval_status": row[6],
        "backup_dest_dir": row[7] or f"Mobile_Backups/{device_id}",
    }


def list_mobile_devices() -> List[Dict[str, Any]]:
    with get_db(readonly=True) as conn:
        rows = conn.execute(
            "SELECT device_id, device_name, device_model, os_version, permissions_json, private_authorized, "
            "ip_address, last_seen, revoked, created_at, COALESCE(installation_id, ''), "
            "COALESCE(installation_type, 'normal'), COALESCE(apk_version, ''), "
            "COALESCE(backup_dest_dir, ''), COALESCE(approval_status, 'approved') "
            "FROM mobile_devices ORDER BY created_at DESC"
        ).fetchall()
    out = []
    for r in rows:
        perms = dict(DEFAULT_MOBILE_PERMISSIONS)
        try:
            perms.update(json.loads(r[4] or "{}"))
        except Exception:
            pass
        out.append({
            "device_id": r[0],
            "device_name": r[1],
            "device_model": r[2],
            "os_version": r[3],
            "permissions": perms,
            "private_authorized": bool(r[5]),
            "ip_address": r[6],
            "last_seen": r[7],
            "revoked": bool(r[8]),
            "created_at": r[9],
            "installation_id": r[10],
            "installation_type": r[11],
            "apk_version": r[12],
            "backup_dest_dir": r[13],
            "approval_status": r[14],
        })
    return out


def approve_mobile_device(device_id: str) -> None:
    with get_db() as conn:
        conn.execute("UPDATE mobile_devices SET approval_status = 'approved', revoked = 0 WHERE device_id = ?", (device_id,))


def rename_mobile_device(device_id: str, new_name: str) -> None:
    clean = new_name.strip()
    if clean:
        with get_db() as conn:
            conn.execute("UPDATE mobile_devices SET device_name = ? WHERE device_id = ?", (clean, device_id))


def add_sync_tombstone(device_id: str, rel_path: str, sha256: str = "") -> None:
    with get_db() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO sync_tombstones(device_id, rel_path, sha256, created_at) VALUES(?, ?, ?, ?)",
            (device_id, rel_path.lstrip("/"), sha256, _now_iso()),
        )
    record_mobile_change("tombstone", rel_path, "tombstone")


def get_apk_update_manifest() -> Dict[str, Any]:
    """Return signed Android APK update manifest for stable/beta channels."""
    mp = _cfg.SOURCE_DIR / ".photostudio_ai" / "apk_updates" / "manifest.json"
    if mp.is_file():
        try:
            return json.loads(mp.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {
        "controller_version": BUILD_VERSION,
        "channels": {
            "stable": {"version_name": "1.0.0", "version_code": 1, "available": False, "sha256": "", "signature": "", "changelog": "Initial Android Studio release pending build"},
            "beta": {"version_name": "1.0.0-beta", "version_code": 1, "available": False, "sha256": "", "signature": "", "changelog": "Initial beta channel"},
        },
    }


_RELAY_QUEUE: Dict[str, List[Dict[str, Any]]] = {}


def stage_phone_relay(from_device_id: str, to_device_id: str, rel_path: str, note: str = "") -> Dict[str, Any]:
    """Stage an authorized LAN phone-to-phone media relay item."""
    if is_private_media(rel_path):
        raise PermissionError("Private media cannot be relayed")
    safe_resolve_source_path(rel_path)
    now_ts = time.time()
    q = _RELAY_QUEUE.setdefault(to_device_id, [])
    q[:] = [x for x in q if now_ts - x.get("_ts", now_ts) < 3600][-99:]
    rid = f"rly_{uuid.uuid4().hex[:10]}"
    item = {
        "relay_id": rid,
        "from_device_id": from_device_id,
        "to_device_id": to_device_id,
        "rel_path": rel_path,
        "note": note,
        "created_at": _now_iso(),
        "_ts": now_ts,
    }
    q.append(item)
    return {k: v for k, v in item.items() if k != "_ts"}


def list_phone_relay(device_id: str) -> List[Dict[str, Any]]:
    now_ts = time.time()
    q = _RELAY_QUEUE.get(device_id, [])
    q[:] = [x for x in q if now_ts - x.get("_ts", now_ts) < 3600]
    return [{k: v for k, v in x.items() if k != "_ts"} for x in q]


def send_wol_magic_packet(mac_address: str) -> bool:
    """Send a Wake-on-LAN UDP magic packet to an authorized worker MAC address."""
    import socket as _sock
    clean = mac_address.replace(":", "").replace("-", "").strip()
    if len(clean) != 12:
        raise ValueError("Invalid MAC address")
    payload = b"\xff" * 6 + bytes.fromhex(clean) * 16
    s = _sock.socket(_sock.AF_INET, _sock.SOCK_DGRAM)
    try:
        s.setsockopt(_sock.SOL_SOCKET, _sock.SO_BROADCAST, 1)
        s.sendto(payload, ("255.255.255.255", 9))
    finally:
        s.close()
    return True


def set_mobile_permissions(device_id: str, permissions: Dict[str, bool], private_authorized: Optional[bool] = None) -> None:
    perms = dict(DEFAULT_MOBILE_PERMISSIONS)
    for k in perms:
        if k in permissions:
            perms[k] = bool(permissions[k])
    with get_db() as conn:
        if private_authorized is None:
            conn.execute(
                "UPDATE mobile_devices SET permissions_json = ? WHERE device_id = ?",
                (json.dumps(perms), device_id),
            )
        else:
            conn.execute(
                "UPDATE mobile_devices SET permissions_json = ?, private_authorized = ? WHERE device_id = ?",
                (json.dumps(perms), 1 if private_authorized else 0, device_id),
            )


def revoke_mobile_device(device_id: str) -> None:
    with get_db() as conn:
        conn.execute("UPDATE mobile_devices SET revoked = 1 WHERE device_id = ?", (device_id,))


def is_private_media(rel_path: str) -> bool:
    with get_db(readonly=True) as conn:
        if conn.execute("SELECT 1 FROM private_media WHERE path = ?", (rel_path,)).fetchone():
            return True
        if conn.execute("SELECT 1 FROM media WHERE path = ? AND hidden = 1", (rel_path,)).fetchone():
            return True
    return False


def init_resumable_upload(
    device_id: str,
    device_name: str,
    rel_dest: str,
    file_size: int,
    sha256: str,
    backup_root: str = "Mobile_Backups",
) -> Dict[str, Any]:
    """Initialize a resumable phone-to-PC upload with SHA-256 duplicate detection."""
    clean_rel = str(rel_dest or "").replace("\\", "/").lstrip("/")
    if not clean_rel or ".." in Path(clean_rel).parts:
        raise ValueError("Invalid destination path")
    safe_dev = "".join(c if c.isalnum() or c in "-_" else "_" for c in (device_name or device_id))
    full_rel_dest = f"{backup_root}/{safe_dev}/{clean_rel}"

    with get_db() as conn:
        dups = conn.execute(
            "SELECT dest_path FROM mobile_transfers WHERE sha256 = ? AND device_id = ? AND status = 'Completed'",
            (sha256, device_id),
        ).fetchall()
        for (dup_dest,) in dups:
            try:
                if safe_resolve_source_path(dup_dest).is_file():
                    existing_mid = None
                    row_m = conn.execute("SELECT id FROM media WHERE path = ?", (dup_dest,)).fetchone()
                    if row_m:
                        existing_mid = int(row_m[0])
                    return {
                        "duplicate": True,
                        "deduplicated": True,
                        "existing_path": dup_dest,
                        "existing_media_id": existing_mid,
                        "transfer_id": None,
                        "upload_id": f"dedup_{uuid.uuid4().hex[:8]}",
                        "received_bytes": int(file_size),
                        "chunk_size": 524288,
                    }
            except ValueError:
                continue

        tid = f"tr_{uuid.uuid4().hex[:12]}"
        now = _now_iso()
        conn.execute(
            "INSERT INTO mobile_transfers(transfer_id, device_id, direction, source_path, dest_path, file_size, sha256, bytes_transferred, status, created_at, updated_at) "
            "VALUES(?, ?, 'phone_to_pc', ?, ?, ?, ?, 0, 'InProgress', ?, ?)",
            (tid, device_id, clean_rel, full_rel_dest, int(file_size), sha256, now, now),
        )
    part_file = _upload_tmp_dir() / f"{tid}.part"
    part_file.write_bytes(b"")
    return {
        "duplicate": False,
        "deduplicated": False,
        "transfer_id": tid,
        "upload_id": tid,
        "dest_path": full_rel_dest,
        "bytes_transferred": 0,
        "received_bytes": 0,
        "chunk_size": 524288,
    }


def append_upload_chunk(transfer_id: str, offset: int, chunk: bytes) -> Dict[str, Any]:
    if not transfer_id or not all(c.isalnum() or c in "-_" for c in transfer_id):
        raise ValueError("Invalid transfer_id")
    off = int(offset)
    if off < 0:
        raise ValueError("Invalid negative offset")
    part_file = _upload_tmp_dir() / f"{transfer_id}.part"
    if not part_file.is_file():
        raise FileNotFoundError(f"Upload session {transfer_id} not found")
    cur_size = part_file.stat().st_size
    if off > cur_size:
        raise ValueError(f"Offset {off} exceeds current staged size {cur_size}")
    with part_file.open("r+b") as fh:
        fh.seek(off)
        fh.write(chunk)
    new_size = part_file.stat().st_size
    complete = False
    with get_db() as conn:
        row_sz = conn.execute("SELECT file_size FROM mobile_transfers WHERE transfer_id = ?", (transfer_id,)).fetchone()
        if row_sz and int(row_sz[0] or 0) > 0 and new_size >= int(row_sz[0]):
            complete = True
        conn.execute(
            "UPDATE mobile_transfers SET bytes_transferred = ?, updated_at = ? WHERE transfer_id = ?",
            (new_size, _now_iso(), transfer_id),
        )
    return {
        "transfer_id": transfer_id,
        "upload_id": transfer_id,
        "bytes_transferred": new_size,
        "received_bytes": new_size,
        "complete": complete,
    }


def finalize_upload(transfer_id: str, mtime_epoch: Optional[float] = None, expected_sha_override: str = "") -> Dict[str, Any]:
    if not transfer_id or not all(c.isalnum() or c in "-_" for c in transfer_id):
        raise ValueError("Invalid transfer_id")
    with get_db(readonly=True) as conn:
        row = conn.execute(
            "SELECT dest_path, file_size, sha256, status FROM mobile_transfers WHERE transfer_id = ?",
            (transfer_id,),
        ).fetchone()
    if not row:
        raise ValueError(f"Transfer {transfer_id} not found")
    dest_rel, expected_size, expected_sha, tr_status = row[0], int(row[1]), str(row[2] or expected_sha_override or ""), str(row[3] or "")
    part_file = _upload_tmp_dir() / f"{transfer_id}.part"
    if not part_file.is_file():
        if tr_status == "Completed":
            with get_db(readonly=True) as conn:
                rm = conn.execute("SELECT id FROM media WHERE path = ?", (dest_rel,)).fetchone()
            return {
                "transfer_id": transfer_id,
                "status": "Completed",
                "dest_path": dest_rel,
                "path": dest_rel,
                "media_id": int(rm[0]) if rm else None,
                "already_finalized": True,
            }
        raise FileNotFoundError("Staging file missing")

    actual_size = part_file.stat().st_size
    if expected_size > 0 and actual_size != expected_size:
        raise ValueError(f"Size mismatch: expected {expected_size}, got {actual_size}")
    h = hashlib.sha256()
    with part_file.open("rb") as fh:
        for blk in iter(lambda: fh.read(65536), b""):
            h.update(blk)
    actual_sha = h.hexdigest()
    if expected_sha and actual_sha != expected_sha:
        raise ValueError("SHA-256 verification failed")

    final_abs = _collision_safe_path(safe_resolve_source_path(dest_rel))
    final_abs.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(part_file), str(final_abs))
    if mtime_epoch:
        try:
            os.utime(final_abs, (mtime_epoch, mtime_epoch))
        except Exception:
            pass

    final_rel = str(final_abs.relative_to(_cfg.SOURCE_DIR)).replace("\\", "/")
    ext = final_abs.suffix.lower()
    kind = "video" if ext in {".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v", ".3gp"} else "photo"
    st = final_abs.stat()
    now = _now_iso()
    media_id = None
    with get_db() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO media(path, kind, date, size, stamp, hidden) VALUES(?, ?, ?, ?, ?, 0)",
            (final_rel, kind, now, st.st_size, int(st.st_mtime_ns)),
        )
        rm = conn.execute("SELECT id FROM media WHERE path = ?", (final_rel,)).fetchone()
        if rm:
            media_id = int(rm[0])
        conn.execute(
            "UPDATE mobile_transfers SET dest_path = ?, bytes_transferred = ?, status = 'Completed', updated_at = ? WHERE transfer_id = ?",
            (final_rel, st.st_size, now, transfer_id),
        )
    return {
        "transfer_id": transfer_id,
        "status": "Completed",
        "dest_path": final_rel,
        "path": final_rel,
        "media_id": media_id,
        "sha256": actual_sha,
        "size": st.st_size,
    }


def preview_pc_to_phone_transfer(
    scope_type: str,
    targets: List[str],
    include_private: bool = False,
) -> Dict[str, Any]:
    """Preview PC-to-phone transfer sizes and file list (private collections excluded by default)."""
    from .review_and_scope_service import resolve_scan_scope_paths

    rows = resolve_scan_scope_paths({"scope_type": scope_type, "targets": targets})
    files = []
    total_bytes = 0
    for _mid, rel_path, kind, _stamp, size in rows:
        if not include_private and is_private_media(rel_path):
            continue
        abs_p = _cfg.SOURCE_DIR / rel_path
        sz = abs_p.stat().st_size if abs_p.is_file() else int(size or 0)
        total_bytes += sz
        files.append({"path": rel_path, "kind": kind, "size": sz})
    return {"file_count": len(files), "total_bytes": total_bytes, "files": files}


_VALID_SYNC_MODES = {
    "phone_to_pc",
    "pc_to_phone",
    "two_way_additive",
    "upload_only",
    "download_only",
    "two_way",
}
_UPLOAD_MODES = {"phone_to_pc", "upload_only", "two_way_additive", "two_way"}
_DOWNLOAD_MODES = {"pc_to_phone", "download_only", "two_way_additive", "two_way"}


def normalize_sync_folder(raw_folder: str) -> str:
    """Normalize a sync rule folder/path and reject traversal, control bytes, or drive prefixes."""
    cleaned = str(raw_folder or "").replace("\\", "/").strip()
    if not cleaned or "\x00" in cleaned:
        raise ValueError("Invalid empty or malformed folder path")
    if cleaned.startswith("/") or (len(cleaned) >= 2 and cleaned[1] == ":"):
        raise ValueError(f"Absolute or drive-qualified sync path forbidden: {raw_folder!r}")
    parts = [seg for seg in cleaned.split("/") if seg != ""]
    if not parts or any(seg in (".", "..") for seg in parts):
        raise ValueError(f"Path traversal forbidden in sync path: {raw_folder!r}")
    return "/".join(parts)


def compute_sync_diff(
    device_id: str,
    sync_mode: str,
    pc_folder: str,
    phone_manifest: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Compute loop-free additive sync diff (no automatic deletion propagation)."""
    mode_norm = str(sync_mode or "phone_to_pc").strip().lower()
    norm_prefix = str(pc_folder or "").replace("\\", "/").strip("/")
    if norm_prefix and any(part in (".", "..") for part in norm_prefix.split("/")):
        raise ValueError("Invalid pc_folder path traversal")
    norm_prefix_cf = norm_prefix.casefold()

    pc_files: Dict[str, Dict[str, Any]] = {}
    with get_db(readonly=True) as conn:
        rows = conn.execute(
            "SELECT path, kind, COALESCE(size, 0), COALESCE(hash, '') FROM media "
            "WHERE hidden = 0 AND trash_date IS NULL"
        ).fetchall()
        completed_shas = {
            r[0]: r[1]
            for r in conn.execute(
                "SELECT dest_path, sha256 FROM mobile_transfers WHERE status = 'Completed'"
            ).fetchall()
        }
        tombstones = {
            r[0]
            for r in conn.execute(
                "SELECT rel_path FROM sync_tombstones WHERE device_id = ?",
                (device_id,),
            ).fetchall()
        }
    for p, kind, sz, mhash in rows:
        p_str = str(p).replace("\\", "/")
        p_cf = p_str.casefold()
        matches_prefix = (not norm_prefix_cf) or p_cf.startswith(norm_prefix_cf + "/")
        if matches_prefix and not is_private_media(p_str):
            rel = p_str[len(norm_prefix) + 1:] if norm_prefix else p_str
            if rel not in tombstones:
                pc_files[rel] = {
                    "path": p_str,
                    "kind": kind,
                    "size": int(sz),
                    "sha256": completed_shas.get(p_str) or str(mhash or ""),
                }

    phone_map: Dict[str, Dict[str, Any]] = {}
    for x in phone_manifest:
        raw_rel = str(x.get("rel_path", "")).replace("\\", "/").strip()
        if not raw_rel or "\x00" in raw_rel or raw_rel.startswith("/"):
            continue
        segs = [s for s in raw_rel.split("/") if s != ""]
        if not segs or any(s in (".", "..") for s in segs):
            continue
        clean_rel = "/".join(segs)
        phone_map[clean_rel] = {**x, "rel_path": clean_rel}

    to_upload: List[Dict[str, Any]] = []
    to_download: List[Dict[str, Any]] = []
    skipped_identical: List[str] = []
    conflicts: List[Dict[str, Any]] = []

    if mode_norm in _UPLOAD_MODES:
        for rel, ph in phone_map.items():
            if rel in tombstones:
                continue
            if rel not in pc_files:
                to_upload.append(ph)
            else:
                pc = pc_files[rel]
                if ph.get("sha256") and pc.get("sha256"):
                    if ph["sha256"] == pc["sha256"]:
                        skipped_identical.append(rel)
                    else:
                        conflicts.append({"rel_path": rel, "resolution_options": ["keep_both", "skip"]})
                elif int(ph.get("size", -1)) == pc["size"]:
                    skipped_identical.append(rel)
                else:
                    conflicts.append({"rel_path": rel, "resolution_options": ["keep_both", "skip"]})

    if mode_norm in _DOWNLOAD_MODES:
        phone_shas = {str(ph.get("sha256") or "").lower() for ph in phone_map.values() if ph.get("sha256")}
        for rel, pc in pc_files.items():
            pc_sha = str(pc.get("sha256") or "").lower()
            if rel in phone_map or (pc_sha and pc_sha in phone_shas):
                if rel not in phone_map and rel not in skipped_identical:
                    skipped_identical.append(rel)
                continue
            to_download.append({"rel_path": rel, **pc})

    return {
        "device_id": device_id,
        "sync_mode": mode_norm,
        "to_upload": to_upload,
        "to_download": to_download,
        "skipped_identical": skipped_identical,
        "conflicts": conflicts,
    }


def renew_mobile_token(device_id: str) -> Dict[str, Any]:
    """Rotate a paired mobile device's persistent authentication token."""
    new_tok = secrets.token_urlsafe(32)
    with get_db() as conn:
        cur = conn.execute(
            "UPDATE mobile_devices SET auth_token_hash = ?, last_seen = ? WHERE device_id = ? AND revoked = 0",
            (_hash_token(new_tok), _now_iso(), device_id),
        )
        if cur.rowcount == 0:
            raise ValueError("Device not found or revoked")
    return {"device_id": device_id, "auth_token": new_tok, "renewed_at": _now_iso()}


def record_mobile_change(entity_type: str, entity_id: str, action: str) -> int:
    with get_db() as conn:
        cur = conn.execute(
            "INSERT INTO mobile_change_log(entity_type, entity_id, action, changed_at) VALUES(?, ?, ?, ?)",
            (entity_type, str(entity_id), action, _now_iso()),
        )
        return int(cur.lastrowid or 0)


def get_changes_since_cursor(device_id: str, cursor_seq: int = 0, limit: int = 200) -> Dict[str, Any]:
    with get_db() as conn:
        rows = conn.execute(
            "SELECT seq, entity_type, entity_id, action, changed_at FROM mobile_change_log "
            "WHERE seq > ? ORDER BY seq ASC LIMIT ?",
            (int(cursor_seq), min(500, max(1, int(limit)))),
        ).fetchall()
        latest = rows[-1][0] if rows else int(cursor_seq)
        conn.execute(
            "INSERT OR REPLACE INTO sync_cursors(device_id, last_seq, updated_at) VALUES(?, ?, ?)",
            (device_id, latest, _now_iso()),
        )
    return {
        "cursor": int(cursor_seq),
        "next_cursor": latest,
        "changes": [
            {"seq": r[0], "entity_type": r[1], "entity_id": r[2], "action": r[3], "changed_at": r[4]}
            for r in rows
        ],
    }


def list_mobile_sync_rules(device_id: Optional[str] = None) -> List[Dict[str, Any]]:
    with get_db(readonly=True) as conn:
        if device_id:
            rows = conn.execute(
                "SELECT rule_id, device_id, phone_folder, pc_dest_folder, sync_mode, enabled, exclude_private, last_sync_at "
                "FROM mobile_sync_rules WHERE device_id = ? ORDER BY phone_folder ASC",
                (device_id,),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT rule_id, device_id, phone_folder, pc_dest_folder, sync_mode, enabled, exclude_private, last_sync_at "
                "FROM mobile_sync_rules ORDER BY device_id ASC, phone_folder ASC"
            ).fetchall()
    return [
        {
            "rule_id": r[0], "device_id": r[1], "phone_folder": r[2], "pc_dest_folder": r[3],
            "sync_mode": r[4], "enabled": bool(r[5]), "exclude_private": bool(r[6]), "last_sync_at": r[7],
        }
        for r in rows
    ]


def upsert_mobile_sync_rule(
    device_id: str,
    phone_folder: str,
    pc_dest_folder: str,
    sync_mode: str = "phone_to_pc",
    enabled: bool = True,
    rule_id: Optional[str] = None,
) -> Dict[str, Any]:
    clean_phone = normalize_sync_folder(phone_folder)
    clean_pc = normalize_sync_folder(pc_dest_folder)
    mode_norm = str(sync_mode or "phone_to_pc").strip().lower()
    if mode_norm not in _VALID_SYNC_MODES:
        raise ValueError(f"Unsupported sync_mode: {sync_mode!r}")

    rid = str(rule_id or "").strip()
    with get_db() as conn:
        existing = None
        if rid:
            existing = conn.execute(
                "SELECT rule_id FROM mobile_sync_rules WHERE rule_id = ? AND device_id = ?",
                (rid, device_id),
            ).fetchone()
        if not existing:
            existing = conn.execute(
                "SELECT rule_id FROM mobile_sync_rules WHERE device_id = ? AND LOWER(phone_folder) = LOWER(?)",
                (device_id, clean_phone),
            ).fetchone()
        if existing:
            rid = str(existing[0])
            conn.execute(
                "UPDATE mobile_sync_rules SET phone_folder = ?, pc_dest_folder = ?, sync_mode = ?, enabled = ?, exclude_private = 1 "
                "WHERE rule_id = ? AND device_id = ?",
                (clean_phone, clean_pc, mode_norm, 1 if enabled else 0, rid, device_id),
            )
        else:
            rid = rid or f"rule_{uuid.uuid4().hex[:10]}"
            conn.execute(
                "INSERT INTO mobile_sync_rules(rule_id, device_id, phone_folder, pc_dest_folder, sync_mode, enabled, exclude_private) "
                "VALUES(?, ?, ?, ?, ?, ?, 1)",
                (rid, device_id, clean_phone, clean_pc, mode_norm, 1 if enabled else 0),
            )
    return {
        "rule_id": rid,
        "device_id": device_id,
        "phone_folder": clean_phone,
        "pc_dest_folder": clean_pc,
        "sync_mode": mode_norm,
        "enabled": bool(enabled),
        "exclude_private": True,
    }


def set_mobile_sync_rule_enabled(device_id: str, rule_id: str, enabled: bool) -> Dict[str, Any]:
    with get_db() as conn:
        cur = conn.execute(
            "UPDATE mobile_sync_rules SET enabled = ? WHERE rule_id = ? AND device_id = ?",
            (1 if enabled else 0, rule_id, device_id),
        )
        if cur.rowcount == 0:
            raise FileNotFoundError(f"Sync rule not found for device: {rule_id}")
    return {"ok": True, "device_id": device_id, "rule_id": rule_id, "enabled": bool(enabled)}


def delete_mobile_sync_rule(device_id: str, rule_id: str) -> Dict[str, Any]:
    with get_db() as conn:
        cur = conn.execute(
            "DELETE FROM mobile_sync_rules WHERE rule_id = ? AND device_id = ?",
            (rule_id, device_id),
        )
        if cur.rowcount == 0:
            raise FileNotFoundError(f"Sync rule not found for device: {rule_id}")
    return {"ok": True, "device_id": device_id, "rule_id": rule_id, "deleted": True}


def get_media_by_id(media_id: int) -> Optional[Dict[str, Any]]:
    with get_db(readonly=True) as conn:
        row = conn.execute(
            "SELECT id, path, kind, date, COALESCE(size, 0), COALESCE(fav, 0), COALESCE(hidden, 0), COALESCE(duration, 0.0) "
            "FROM media WHERE id = ?",
            (int(media_id),),
        ).fetchone()
    if not row or int(row[6]) != 0 or is_private_media(str(row[1])):
        return None
    return {
        "id": row[0], "path": row[1], "kind": row[2], "date": row[3],
        "size": row[4], "fav": bool(row[5]), "duration": row[7],
    }


def get_thumbnail_jpeg_by_id(media_id: int, max_dim: int = 360) -> Optional[bytes]:
    """Generate/fetch a bounded JPEG thumbnail for photo or video without loading full video into RAM."""
    import cv2
    item = get_media_by_id(media_id)
    if not item:
        return None
    fpath = safe_resolve_source_path(item["path"])
    if not fpath.is_file():
        return None
    frame = None
    if item["kind"] == "video":
        cap = cv2.VideoCapture(str(fpath))
        try:
            if cap.isOpened():
                ok, frm = cap.read()
                if ok:
                    frame = frm
        finally:
            cap.release()
    else:
        frame = cv2.imread(str(fpath))
    if frame is None:
        return None
    h, w = frame.shape[:2]
    scale = min(1.0, float(max_dim) / max(1, max(w, h)))
    if scale < 1.0:
        frame = cv2.resize(frame, (max(1, int(w * scale)), max(1, int(h * scale))), interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 82])
    return bytes(buf) if ok else None


def cancel_mobile_transfer(device_id: str, transfer_id: str) -> bool:
    with get_db() as conn:
        cur = conn.execute(
            "UPDATE mobile_transfers SET status = 'Cancelled', updated_at = ? "
            "WHERE transfer_id = ? AND device_id = ? AND status IN ('InProgress', 'Queued')",
            (_now_iso(), transfer_id, device_id),
        )
        ok = cur.rowcount > 0
    if ok:
        (_upload_tmp_dir() / f"{transfer_id}.part").unlink(missing_ok=True)
    return ok


def get_mobile_openapi_spec() -> Dict[str, Any]:
    """Return frozen V7.0 OpenAPI 3.0 specification matching deployed controller routes."""
    return {
        "openapi": "3.0.3",
        "info": {
            "title": "PhotoStudio Local Mobile Integration API",
            "version": f"1.2.0-ps{BUILD_VERSION}",
            "description": (
                "Backward-compatible PhotoStudio Mobile contract (all 56 v1.1.1-ps7.0.0 base routes preserved + "
                "6 additive /api/mobile/v1/v2p/* Video-to-Picture routes). Authenticated TLS LAN API."
            ),
        },
        "servers": [{"url": "https://{host}:8765", "description": "Local LAN Controller"}],
        "components": {
            "securitySchemes": {
                "MobileDeviceId": {"type": "apiKey", "in": "header", "name": "X-PhotoStudio-Mobile-Device"},
                "MobileToken": {"type": "apiKey", "in": "header", "name": "X-PhotoStudio-Mobile-Token"},
            },
            "schemas": {
                "HealthResponse": {
                    "type": "object",
                    "required": ["status", "api_version"],
                    "properties": {
                        "status": {"type": "string"},
                        "mock": {"type": "boolean"},
                        "api_version": {"type": "string"},
                        "controller_version": {"type": "string"},
                    },
                },
                "CapabilitiesResponse": {
                    "type": "object",
                    "properties": {
                        "api_version": {"type": "string"},
                        "controller_version": {"type": "string"},
                        "contract_version": {"type": "string"},
                        "features": {"type": "object", "additionalProperties": {"type": "boolean"}},
                        "planned_features": {"type": "object", "additionalProperties": {"type": "boolean"}},
                    },
                },
                "PairRequest": {
                    "type": "object",
                    "required": ["code", "device_name"],
                    "properties": {
                        "code": {"type": "string"},
                        "device_name": {"type": "string"},
                        "device_model": {"type": "string"},
                        "os_version": {"type": "string"},
                        "installation_id": {"type": "string"},
                        "installation_type": {"type": "string"},
                        "apk_version": {"type": "string"},
                    },
                },
                "PairResponse": {
                    "type": "object",
                    "required": ["device_id", "auth_token", "approval_status"],
                    "properties": {
                        "device_id": {"type": "string"},
                        "auth_token": {"type": "string"},
                        "backup_dest_dir": {"type": "string"},
                        "approval_status": {"type": "string"},
                        "permissions": {"type": "object", "additionalProperties": {"type": "boolean"}},
                        "controller_version": {"type": "string"},
                        "api_version": {"type": "string"},
                        "installation_type": {"type": "string"},
                    },
                },
                "RemoteMediaItem": {
                    "type": "object",
                    "required": ["id", "path", "kind"],
                    "properties": {
                        "id": {"type": "integer"},
                        "path": {"type": "string"},
                        "kind": {"type": "string"},
                        "date": {"type": "string"},
                        "size": {"type": "integer"},
                    },
                },
                "RemoteLibraryPage": {
                    "type": "object",
                    "properties": {
                        "items": {"type": "array", "items": {"$ref": "#/components/schemas/RemoteMediaItem"}},
                        "limit": {"type": "integer"},
                        "offset": {"type": "integer"},
                        "total": {"type": "integer"},
                    },
                },
                "AlbumItemsMutationRequest": {
                    "type": "object",
                    "required": ["album_id", "action", "media_ids"],
                    "properties": {
                        "album_id": {"type": "integer"},
                        "action": {"type": "string", "enum": ["add", "remove"]},
                        "media_ids": {"type": "array", "items": {"type": "integer"}},
                    },
                },
                "AlbumItemsMutationResponse": {
                    "type": "object",
                    "properties": {
                        "status": {"type": "string"},
                        "album_id": {"type": "integer"},
                        "item_count": {"type": "integer"},
                    },
                },
                "MediaMoveRequest": {
                    "type": "object",
                    "required": ["media_ids", "target_folder"],
                    "properties": {
                        "media_ids": {"type": "array", "items": {"type": "integer"}},
                        "target_folder": {"type": "string"},
                    },
                },
                "UploadInitRequest": {
                    "type": "object",
                    "required": ["filename", "relative_path", "total_size", "sha256"],
                    "properties": {
                        "filename": {"type": "string"},
                        "relative_path": {"type": "string"},
                        "total_size": {"type": "integer"},
                        "sha256": {"type": "string"},
                    },
                },
                "UploadInitResponse": {
                    "type": "object",
                    "required": ["upload_id"],
                    "properties": {
                        "upload_id": {"type": "string"},
                        "deduplicated": {"type": "boolean"},
                        "received_bytes": {"type": "integer"},
                        "chunk_size": {"type": "integer"},
                    },
                },
                "PendingReviewDto": {
                    "type": "object",
                    "required": ["review_id", "person_id", "media_id"],
                    "properties": {
                        "review_id": {"type": "integer"},
                        "person_id": {"type": "integer"},
                        "person_name": {"type": "string"},
                        "media_id": {"type": "integer"},
                        "face_idx": {"type": "integer"},
                        "confidence": {"type": "number"},
                        "status": {"type": "string"},
                    },
                },
                "RemoteTaskDto": {
                    "type": "object",
                    "required": ["task_id", "stage", "state"],
                    "properties": {
                        "task_id": {"type": "string"},
                        "stage": {"type": "string"},
                        "state": {"type": "string"},
                        "worker_id": {"type": "string"},
                        "total_files": {"type": "integer"},
                        "processed_files": {"type": "integer"},
                        "failed_files": {"type": "integer"},
                    },
                },
                "ApkManifestResponse": {
                    "type": "object",
                    "properties": {
                        "channel": {"type": "string"},
                        "package_name": {"type": "string"},
                        "channels": {"type": "object"},
                        "history": {"type": "array", "items": {"type": "object"}},
                    },
                },
                "V2pInspectRequest": {
                    "type": "object",
                    "properties": {
                        "media_id": {"type": "integer"},
                        "video_path": {"type": "string"},
                    },
                },
                "V2pExtractRequest": {
                    "type": "object",
                    "required": ["mode"],
                    "properties": {
                        "media_id": {"type": "integer"},
                        "video_path": {"type": "string"},
                        "mode": {"type": "string"},
                        "async": {"type": "boolean"},
                        "output_format": {"type": "string"},
                        "quality": {"type": "integer"},
                        "interval_sec": {"type": "number"},
                        "every_nth_frame": {"type": "integer"},
                        "fixed_count": {"type": "integer"},
                        "start_sec": {"type": "number"},
                        "end_sec": {"type": "number"},
                        "timestamps_sec": {"type": "array", "items": {"type": "number"}},
                    },
                },
                "V2pTaskDto": {
                    "type": "object",
                    "required": ["task_id", "state", "mode"],
                    "properties": {
                        "task_id": {"type": "string"},
                        "media_id": {"type": "integer"},
                        "mode": {"type": "string"},
                        "state": {"type": "string"},
                        "progress": {"type": "number"},
                        "extracted_count": {"type": "integer"},
                        "outputs": {"type": "array", "items": {"type": "object"}},
                    },
                },
            },
        },
        "security": [{"MobileDeviceId": [], "MobileToken": []}],
        "paths": {
            "/api/mobile/v1/health": {"get": {"summary": "Mobile API health", "security": []}},
            "/api/mobile/v1/openapi.json": {"get": {"summary": "OpenAPI 3.0 JSON spec", "security": []}},
            "/api/mobile/v1/pair": {"post": {"summary": "Pair phone installation (Normal or Secure Folder) with single-use code", "security": []}},
            "/api/mobile/v1/capabilities": {"get": {"summary": "Controller capabilities & API version"}},
            "/api/mobile/v1/auth/renew": {"post": {"summary": "Rotate persistent mobile auth token"}},
            "/api/mobile/v1/auth/revoke": {"post": {"summary": "Revoke current mobile session"}},
            "/api/mobile/v1/info": {"get": {"summary": "Controller & storage availability info"}},
            "/api/mobile/v1/library": {"get": {"summary": "Browse non-private library media (paginated)"}},
            "/api/mobile/v1/favourites": {"get": {"summary": "List favourite non-private media"}},
            "/api/mobile/v1/search": {"get": {"summary": "Search non-private media by path/date"}},
            "/api/mobile/v1/media/{id}": {"get": {"summary": "Get media metadata by stable ID"}},
            "/api/mobile/v1/thumbnails/{id}": {"get": {"summary": "Fetch photo or video JPEG thumbnail by ID"}},
            "/api/mobile/v1/media/stream/{id}": {"get": {"summary": "HTTP Range video/photo streaming by ID"}},
            "/api/mobile/v1/media/download": {"get": {"summary": "Range-capable original media download"}},
            "/api/mobile/v1/media/edited": {"post": {"summary": "Upload edited copy without overwriting original"}},
            "/api/mobile/v1/folders": {"get": {"summary": "List library folders"}},
            "/api/mobile/v1/albums": {"get": {"summary": "List logical albums"}, "post": {"summary": "Create or rename album"}},
            "/api/mobile/v1/albums/items": {"post": {"summary": "Add or remove media in logical album (originals preserved)"}},
            "/api/mobile/v1/media/move": {"post": {"summary": "Safely move authorized media between folders"}},
            "/api/mobile/v1/people": {"get": {"summary": "List people & optional person groups"}},
            "/api/mobile/v1/people/groups": {"get": {"summary": "List person groups"}, "post": {"summary": "Create/rename/manage person groups & sub-albums"}},
            "/api/mobile/v1/people/references": {"get": {"summary": "List person AI references"}, "post": {"summary": "Add exact face_idx or quarantine/remove reference"}},
            "/api/mobile/v1/people/profile/verify": {"post": {"summary": "Audit, quarantine & rebuild person AI profile"}},
            "/api/mobile/v1/people/subscriptions": {"get": {"summary": "List per-person auto-download subscriptions"}, "post": {"summary": "Update person subscription"}},
            "/api/mobile/v1/reviews/pending": {"get": {"summary": "List pending AI face reviews"}},
            "/api/mobile/v1/reviews/decide": {"post": {"summary": "Confirm or reject pending AI review"}},
            "/api/mobile/v1/reviews/bulk": {"post": {"summary": "Bulk reject, confirm, recheck or undo pending reviews"}},
            "/api/mobile/v1/tasks": {"get": {"summary": "List AI tasks"}, "post": {"summary": "Create AI task with scan scope"}},
            "/api/mobile/v1/tasks/{task_id}/action": {"post": {"summary": "Pause, resume, cancel or retry AI task"}},
            "/api/mobile/v1/workers": {"get": {"summary": "List connected AI workers"}},
            "/api/mobile/v1/workers/wol": {"post": {"summary": "Send Wake-on-LAN magic packet to worker"}},
            "/api/mobile/v1/uploads/init": {"post": {"summary": "Init resumable upload with SHA-256 dedup"}},
            "/api/mobile/v1/uploads/chunk": {"post": {"summary": "Append upload chunk (bounds-checked)"}},
            "/api/mobile/v1/uploads/finalize": {"post": {"summary": "Verify SHA-256 & index uploaded media"}},
            "/api/mobile/v1/transfers/preview": {"post": {"summary": "Preview PC-to-phone transfer"}},
            "/api/mobile/v1/transfers/history": {"get": {"summary": "List transfer history"}},
            "/api/mobile/v1/transfers/{transfer_id}/cancel": {"post": {"summary": "Cancel active transfer"}},
            "/api/mobile/v1/sync/diff": {"post": {"summary": "Compute additive tombstone-aware sync diff"}},
            "/api/mobile/v1/sync/changes": {"get": {"summary": "Fetch incremental changes since cursor"}},
            "/api/mobile/v1/sync/rules": {"get": {"summary": "List sync rules"}, "post": {"summary": "Create sync rule"}},
            "/api/mobile/v1/events/stream": {"get": {"summary": "Authenticated SSE live delta event stream (Last-Event-ID)"}},
            "/api/mobile/v1/events/poll": {"get": {"summary": "Bounded cursor fallback for live events"}},
            "/api/mobile/v1/private/unlock": {"post": {"summary": "Create short-lived private unlock session (requires PC private_authorized=1 + X-PhotoStudio-Private-Auth: 1)"}},
            "/api/mobile/v1/private/library": {"get": {"summary": "Browse private library (requires PC private_authorized=1 + X-PhotoStudio-Private-Auth: 1 + X-PhotoStudio-Private-Session)"}},
            "/api/mobile/v1/diagnostics": {"get": {"summary": "Controller & watchdog diagnostics (admin_controls)"}},
            "/api/mobile/v1/apk/manifest": {"get": {"summary": "Signed Android APK update manifest & release history"}},
            "/api/mobile/v1/apk/download/{channel}": {"get": {"summary": "Resumable Range-capable signed APK binary download"}},
            "/api/mobile/v1/apk/upload": {"post": {"summary": "Register signed APK release (admin_controls)"}},
            "/api/mobile/v1/media_health": {"get": {"summary": "Media health summary"}},
            "/api/mobile/v1/storage": {"get": {"summary": "Library storage availability"}},
            "/api/mobile/v1/trash": {"get": {"summary": "List PC Trash items (manage_albums)"}},
            "/api/mobile/v1/trash/move": {"post": {"summary": "Move media to PC Trash (non-destructive)"}},
            "/api/mobile/v1/trash/restore": {"post": {"summary": "Restore media from PC Trash"}},
            "/api/mobile/v1/relay/pending": {"get": {"summary": "List pending phone-to-phone LAN relay items"}},
            "/api/mobile/v1/relay/stage": {"post": {"summary": "Stage non-private item for phone-to-phone LAN relay"}},
            "/api/mobile/v1/reports/summary": {"get": {"summary": "Export library & health summary report"}},
            "/api/mobile/v1/v2p/inspect": {"post": {"summary": "Inspect non-private PC video metadata & supported Video-to-Picture extraction modes"}},
            "/api/mobile/v1/v2p/frame_preview": {"post": {"summary": "Extract bounded frame preview JPEG at timestamp without modifying source video"}},
            "/api/mobile/v1/v2p/extract": {"post": {"summary": "Submit synchronous or background Video-to-Picture extraction job (persisted in Task Manager)"}},
            "/api/mobile/v1/v2p/tasks": {"get": {"summary": "List persistent mobile Video-to-Picture tasks, progress, and outputs"}},
            "/api/mobile/v1/v2p/tasks/{task_id}/cancel": {"post": {"summary": "Cancel active Video-to-Picture extraction job"}},
            "/api/mobile/v1/v2p/download": {"get": {"summary": "Range-capable download of extracted Video-to-Picture output frame (download_media permission)"}},
        },
    }
