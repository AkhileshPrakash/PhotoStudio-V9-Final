"""Device Registry, Secure Pairing, Hardware-Aware Selection & Failure Recovery."""
from __future__ import annotations

import datetime
import hashlib
import hmac
import json
import secrets
import socket
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from ..core.config import AI_MODEL_VERSION, BUILD_VERSION, PROTOCOL_VERSION, SOURCE_DIR, Settings
from ..core.database import get_db
from .hardware_service import detect_hardware_profile, run_hardware_benchmark

LOCAL_DEVICE_ID = "local_main_pc"


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _classify_ipv4_priority(addr: str) -> Tuple[int, str]:
    """Rank LAN IPv4 addresses: physical RFC1918 > other RFC1918 > Tailscale CGNAT > virtual bridge."""
    if not addr or addr.startswith("127.") or addr.startswith("169.254."):
        return (99, addr)
    if addr.startswith("192.168.122.") or addr.startswith("172.17."):
        return (50, addr)
    if addr.startswith("192.168."):
        return (1, addr)
    if addr.startswith("10."):
        return (2, addr)
    if addr.startswith("172."):
        try:
            second = int(addr.split(".")[1])
            if 16 <= second <= 31:
                return (3, addr)
        except Exception:
            pass
    if addr.startswith("100."):
        try:
            second = int(addr.split(".")[1])
            if 64 <= second <= 127:
                return (20, addr)
        except Exception:
            pass
    return (10, addr)


def get_local_lan_ips() -> List[str]:
    """Return non-loopback local IPv4 addresses prioritized for physical LAN pairing."""
    import ipaddress
    import subprocess
    candidates: List[str] = []
    try:
        proc = subprocess.run(
            ["ip", "-4", "-brief", "addr", "show"],
            capture_output=True, text=True, timeout=2,
        )
        if proc.returncode == 0:
            for line in proc.stdout.splitlines():
                parts = line.split()
                for tok in parts[2:]:
                    ip_only = tok.split("/", 1)[0]
                    try:
                        ipaddress.IPv4Address(ip_only)
                        if not ip_only.startswith("127.") and ip_only not in candidates:
                            candidates.append(ip_only)
                    except Exception:
                        pass
    except Exception:
        pass
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(0.2)
        s.connect(("10.255.255.255", 1))
        ip = s.getsockname()[0]
        s.close()
        if ip and not ip.startswith("127.") and ip not in candidates:
            candidates.append(ip)
    except Exception:
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            addr = info[4][0]
            if addr and not addr.startswith("127.") and addr not in candidates:
                candidates.append(addr)
    except Exception:
        pass
    candidates.sort(key=_classify_ipv4_priority)
    return candidates or ["127.0.0.1"]


def get_network_endpoints(port: int) -> Dict[str, Any]:
    """Return prioritized LAN IPv4 addresses plus private Tailscale IP when connected."""
    ips = get_local_lan_ips()
    lan_only = [ip for ip in ips if _classify_ipv4_priority(ip)[0] < 20]
    primary_lan = lan_only[0] if lan_only else (ips[0] if ips else "127.0.0.1")
    ts_ip = ""
    ts_connected = False
    try:
        from .online_task_server import get_tailscale_status
        ts = get_tailscale_status()
        ts_connected = bool(ts.get("connected"))
        ts_ip = str(ts.get("tailscale_ip") or "")
    except Exception:
        ts_cgnat = [ip for ip in ips if _classify_ipv4_priority(ip)[0] == 20]
        if ts_cgnat:
            ts_ip = ts_cgnat[0]
            ts_connected = True
    return {
        "lan_ip": primary_lan,
        "lan_ips": lan_only or ips,
        "tailscale_ip": ts_ip,
        "tailscale_connected": ts_connected,
        "port": int(port),
        "udp_discovery_port": 8766,
    }


def log_device_event(
    device_id: str,
    event_type: str,
    message: str,
    level: str = "INFO",
    task_id: Optional[str] = None,
    job_id: Optional[str] = None,
) -> None:
    now_iso = datetime.datetime.now().isoformat(timespec="seconds")
    try:
        with get_db() as conn:
            conn.execute(
                "INSERT INTO device_logs(device_id, task_id, job_id, level, event_type, message, created_at) "
                "VALUES(?, ?, ?, ?, ?, ?, ?)",
                (device_id, task_id, job_id, level, event_type, message, now_iso),
            )
    except Exception:
        pass


class DeviceManagerService:
    """Central registry for the main Ubuntu PC and optional paired Windows/Ubuntu workers."""

    def ensure_local_device(self) -> Dict[str, Any]:
        hw = detect_hardware_profile(SOURCE_DIR)
        now_iso = datetime.datetime.now().isoformat(timespec="seconds")
        with get_db() as conn:
            existing = conn.execute(
                "SELECT device_name, benchmark_score, benchmark_json, priority, cooling_work_min, cooling_break_min "
                "FROM connected_devices WHERE device_id = ?",
                (LOCAL_DEVICE_ID,),
            ).fetchone()
            settings = Settings.load()
            if existing:
                conn.execute(
                    "UPDATE connected_devices SET os_name=?, os_version=?, cpu_vendor=?, cpu_model=?, cpu_gen=?, "
                    "physical_cores=?, logical_threads=?, arch=?, instruction_sets_json=?, "
                    "total_ram_mb=?, avail_ram_mb=?, gpu_model=?, accel_backends_json=?, "
                    "storage_type=?, storage_free_gb=?, worker_version=?, protocol_version=?, "
                    "status='Online', cpu_usage_pct=?, temperature_c=?, last_heartbeat=?, last_connected_at=? "
                    "WHERE device_id=?",
                    (
                        hw["os_name"], hw["os_version"], hw["cpu_vendor"], hw["cpu_model"], hw["cpu_gen"],
                        hw["physical_cores"], hw["logical_threads"], hw["arch"], json.dumps(hw["instruction_sets"]),
                        hw["total_ram_mb"], hw["avail_ram_mb"], hw["gpu_model"], json.dumps(hw["accel_backends"]),
                        hw["storage_type"], hw["storage_free_gb"], BUILD_VERSION, PROTOCOL_VERSION,
                        hw["cpu_usage_pct"], hw["temperature_c"], now_iso, now_iso, LOCAL_DEVICE_ID,
                    ),
                )
            else:
                conn.execute(
                    "INSERT INTO connected_devices("
                    "device_id, device_name, is_local, os_name, os_version, cpu_vendor, cpu_model, cpu_gen, "
                    "physical_cores, logical_threads, arch, instruction_sets_json, total_ram_mb, avail_ram_mb, "
                    "gpu_model, accel_backends_json, storage_type, storage_free_gb, worker_version, protocol_version, "
                    "status, readiness, paused, enabled, priority, concurrency_limit, cooling_work_min, cooling_break_min, "
                    "cpu_usage_pct, temperature_c, last_heartbeat, last_connected_at, ip_address, created_at"
                    ") VALUES(?, ?, 1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Online', 'Available', 0, 1, 1, ?, ?, ?, ?, ?, ?, ?, '127.0.0.1', ?)",
                    (
                        LOCAL_DEVICE_ID, f"Main Ubuntu PC ({hw['device_name']})",
                        hw["os_name"], hw["os_version"], hw["cpu_vendor"], hw["cpu_model"], hw["cpu_gen"],
                        hw["physical_cores"], hw["logical_threads"], hw["arch"], json.dumps(hw["instruction_sets"]),
                        hw["total_ram_mb"], hw["avail_ram_mb"], hw["gpu_model"], json.dumps(hw["accel_backends"]),
                        hw["storage_type"], hw["storage_free_gb"], BUILD_VERSION, PROTOCOL_VERSION,
                        settings.task_concurrency, settings.cooling_work_min if hasattr(settings, "cooling_work_min") else settings.cooling_work_minutes,
                        settings.cooling_break_minutes, hw["cpu_usage_pct"], hw["temperature_c"],
                        now_iso, now_iso, now_iso,
                    ),
                )
        return self.get_device(LOCAL_DEVICE_ID) or {}

    def get_all_devices(self) -> List[Dict[str, Any]]:
        with get_db(readonly=True) as conn:
            cols = [r[1] for r in conn.execute("PRAGMA table_info(connected_devices)").fetchall()]
            rows = conn.execute(
                "SELECT * FROM connected_devices ORDER BY is_local DESC, priority ASC, device_name COLLATE NOCASE"
            ).fetchall()
        return [dict(zip(cols, r)) for r in rows]

    def get_device(self, device_id: str) -> Optional[Dict[str, Any]]:
        with get_db(readonly=True) as conn:
            cols = [r[1] for r in conn.execute("PRAGMA table_info(connected_devices)").fetchall()]
            row = conn.execute("SELECT * FROM connected_devices WHERE device_id = ?", (device_id,)).fetchone()
        return dict(zip(cols, row)) if row else None

    # ── Pairing & Authentication ───────────────────────────────────────

    def generate_pairing_code(self, ttl_seconds: int = 300) -> Dict[str, Any]:
        code = f"{secrets.randbelow(10**8):08d}"
        now = datetime.datetime.now()
        exp = now + datetime.timedelta(seconds=max(60, ttl_seconds))
        with get_db() as conn:
            conn.execute(
                "INSERT INTO pairing_tokens(code, created_at, expires_at, used) VALUES(?, ?, ?, 0)",
                (code, now.isoformat(timespec="seconds"), exp.isoformat(timespec="seconds")),
            )
        settings = Settings.load()
        cert_fp = ""
        try:
            from .controller_server import _ensure_tls_certs
            from cryptography import x509
            from cryptography.hazmat.primitives import hashes
            cert_p, _ = _ensure_tls_certs()
            cert_obj = x509.load_pem_x509_certificate(cert_p.read_bytes())
            cert_fp = cert_obj.fingerprint(hashes.SHA256()).hex()
        except Exception:
            pass
        return {
            "code": code,
            "expires_at": exp.isoformat(timespec="seconds"),
            "ips": get_local_lan_ips(),
            "port": settings.controller_port,
            "cert_sha256": cert_fp,
        }

    def pair_worker(
        self,
        code: str,
        hw_profile: Dict[str, Any],
        ip_address: str,
        worker_version: str,
        protocol_version: str,
        model_version: str,
    ) -> Tuple[bool, Dict[str, Any]]:
        now_iso = datetime.datetime.now().isoformat(timespec="seconds")
        with get_db() as conn:
            tok = conn.execute(
                "SELECT expires_at, used FROM pairing_tokens WHERE code = ?", (code.strip(),)
            ).fetchone()
            if not tok:
                return False, {"error": "Invalid pairing code"}
            if int(tok[1]) != 0:
                return False, {"error": "Pairing code already used"}
            if str(tok[0]) < now_iso:
                return False, {"error": "Pairing code expired"}

            if protocol_version != PROTOCOL_VERSION:
                return False, {"error": f"Incompatible protocol {protocol_version} (expected {PROTOCOL_VERSION})"}
            if model_version != AI_MODEL_VERSION:
                return False, {"error": f"Incompatible AI model {model_version} (expected {AI_MODEL_VERSION})"}

            device_id = hw_profile.get("device_id") or f"wrk_{secrets.token_hex(6)}"
            auth_token = secrets.token_urlsafe(32)
            token_hash = _sha256(auth_token)

            conn.execute(
                "UPDATE pairing_tokens SET used = 1, used_by_device_id = ? WHERE code = ?",
                (device_id, code.strip()),
            )
            conn.execute(
                "INSERT OR REPLACE INTO connected_devices("
                "device_id, device_name, is_local, os_name, os_version, cpu_vendor, cpu_model, cpu_gen, "
                "physical_cores, logical_threads, arch, instruction_sets_json, total_ram_mb, avail_ram_mb, "
                "gpu_model, accel_backends_json, storage_type, storage_free_gb, worker_version, protocol_version, "
                "status, readiness, paused, enabled, priority, concurrency_limit, cooling_work_min, cooling_break_min, "
                "cpu_usage_pct, temperature_c, last_heartbeat, last_connected_at, ip_address, auth_token_hash, revoked, created_at"
                ") VALUES(?, ?, 0, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Online', 'Available', 0, 1, 5, 1, 180, 10, ?, ?, ?, ?, ?, ?, 0, ?)",
                (
                    device_id,
                    hw_profile.get("device_name", device_id),
                    hw_profile.get("os_name", "Unknown"),
                    hw_profile.get("os_version", ""),
                    hw_profile.get("cpu_vendor", "Unknown"),
                    hw_profile.get("cpu_model", "Unknown"),
                    hw_profile.get("cpu_gen", "Unknown"),
                    int(hw_profile.get("physical_cores", 1)),
                    int(hw_profile.get("logical_threads", 1)),
                    hw_profile.get("arch", "x86_64"),
                    json.dumps(hw_profile.get("instruction_sets", [])),
                    float(hw_profile.get("total_ram_mb", 0.0)),
                    float(hw_profile.get("avail_ram_mb", 0.0)),
                    hw_profile.get("gpu_model", "Unknown"),
                    json.dumps(hw_profile.get("accel_backends", ["cpu"])),
                    hw_profile.get("storage_type", "Unknown"),
                    float(hw_profile.get("storage_free_gb", 0.0)),
                    worker_version,
                    protocol_version,
                    float(hw_profile.get("cpu_usage_pct", 0.0)),
                    hw_profile.get("temperature_c"),
                    now_iso, now_iso, ip_address, token_hash, now_iso,
                ),
            )
        log_device_event(device_id, "paired", f"Device paired from {ip_address} ({hw_profile.get('os_name')})")
        return True, {
            "device_id": device_id,
            "auth_token": auth_token,
            "model_version": AI_MODEL_VERSION,
            "protocol_version": PROTOCOL_VERSION,
        }

    def authenticate_worker(self, device_id: str, auth_token: str) -> bool:
        if not device_id or not auth_token:
            return False
        with get_db(readonly=True) as conn:
            row = conn.execute(
                "SELECT auth_token_hash, revoked FROM connected_devices WHERE device_id = ? AND is_local = 0",
                (device_id,),
            ).fetchone()
        if not row or int(row[1] or 0) != 0 or not row[0]:
            return False
        return hmac.compare_digest(str(row[0]), _sha256(auth_token))

    # ── Device Controls & Telemetry ────────────────────────────────────

    @staticmethod
    def _parse_ver(v: str) -> tuple:
        try:
            return tuple(int(x) for x in str(v or "0").strip().lstrip("v").split(".")[:3])
        except Exception:
            return (0, 0, 0)

    def record_heartbeat(self, device_id: str, telemetry: Dict[str, Any]) -> Dict[str, Any]:
        now_iso = datetime.datetime.now().isoformat(timespec="seconds")
        wver = str(telemetry.get("worker_version") or "").strip() or None
        ustatus = str(telemetry.get("update_status") or "").strip() or None
        wstate = str(telemetry.get("worker_state") or "").strip() or None
        sfree = telemetry.get("storage_free_gb")
        with get_db() as conn:
            conn.execute(
                "UPDATE connected_devices SET status = CASE WHEN paused=1 THEN 'Paused' ELSE 'Online' END, "
                "avail_ram_mb=?, cpu_usage_pct=?, worker_ram_mb=?, temperature_c=?, net_mbps=?, "
                "current_task_id=?, current_person=?, last_heartbeat=?, "
                "benchmark_score=COALESCE(NULLIF(?, 0.0), benchmark_score), "
                "worker_version=COALESCE(?, worker_version), "
                "update_status=COALESCE(?, update_status), "
                "worker_state=COALESCE(?, worker_state), "
                "storage_free_gb=COALESCE(?, storage_free_gb) "
                "WHERE device_id=?",
                (
                    float(telemetry.get("avail_ram_mb", 0.0)),
                    float(telemetry.get("cpu_usage_pct", 0.0)),
                    float(telemetry.get("worker_ram_mb", 0.0)),
                    telemetry.get("temperature_c"),
                    float(telemetry.get("net_mbps", 0.0)),
                    telemetry.get("current_task_id"),
                    telemetry.get("current_person"),
                    now_iso,
                    float(telemetry.get("benchmark_score", 0.0)),
                    wver,
                    ustatus,
                    wstate,
                    float(sfree) if sfree is not None else None,
                    device_id,
                ),
            )
            row = conn.execute(
                "SELECT paused, enabled, revoked, cooling_work_min, cooling_break_min, cpu_limit_pct, ram_limit_mb, "
                "worker_version, COALESCE(update_requested, 0), update_target_version "
                "FROM connected_devices WHERE device_id=?",
                (device_id,),
            ).fetchone()
            next_t = conn.execute(
                "SELECT task_id, person_name FROM ai_tasks WHERE status='Queued' "
                "AND (preferred_device_id IS NULL OR preferred_device_id=? OR assignment_policy='automatic') "
                "ORDER BY priority ASC, queue_pos ASC LIMIT 1",
                (device_id,),
            ).fetchone()
        if not row:
            return {"revoked": True}
        manifest_ver = ""
        try:
            from .worker_package_service import get_update_manifest
            manifest_ver = str(get_update_manifest().get("worker_version") or "")
        except Exception:
            pass
        cur_ver = str(row[7] or "0.0.0")
        upd_avail = bool(manifest_ver and self._parse_ver(manifest_ver) > self._parse_ver(cur_ver))
        return {
            "paused": bool(row[0]),
            "enabled": bool(row[1]),
            "revoked": bool(row[2]),
            "cooling_work_min": int(row[3] or 180),
            "cooling_break_min": int(row[4] or 10),
            "cpu_limit_pct": int(row[5] or 85),
            "ram_limit_mb": int(row[6] or 4096),
            "update_available": upd_avail,
            "target_version": manifest_ver or row[9] or "",
            "update_requested": bool(row[8]),
            "next_task": {"task_id": next_t[0], "person_name": next_t[1]} if next_t else None,
        }

    def check_stale_workers(self, timeout_sec: int = 30) -> List[str]:
        """Mark remote workers with stale heartbeats Offline and requeue their leased jobs."""
        cutoff = (datetime.datetime.now() - datetime.timedelta(seconds=timeout_sec)).isoformat(timespec="seconds")
        offline_ids: List[str] = []
        now_iso = datetime.datetime.now().isoformat(timespec="seconds")
        with get_db() as conn:
            rows = conn.execute(
                "SELECT device_id FROM connected_devices "
                "WHERE is_local = 0 AND status IN ('Online', 'Paused') AND last_heartbeat < ?",
                (cutoff,),
            ).fetchall()
            for (did,) in rows:
                offline_ids.append(did)
                conn.execute(
                    "UPDATE connected_devices SET status = 'Offline', error_info = 'Heartbeat timeout' WHERE device_id = ?",
                    (did,),
                )
                # Recover unfinished leased distributed jobs back to Queued
                conn.execute(
                    "UPDATE distributed_jobs SET status = 'Queued', assigned_device_id = NULL, "
                    "retry_count = retry_count + 1, updated_at = ? "
                    "WHERE assigned_device_id = ? AND status = 'Leased' AND acknowledged = 0",
                    (now_iso, did),
                )
        for did in offline_ids:
            log_device_event(did, "disconnected", "Worker heartbeat timed out; unacknowledged batches requeued", level="WARNING")
        return offline_ids

    def rename_device(self, device_id: str, new_name: str) -> None:
        with get_db() as conn:
            conn.execute("UPDATE connected_devices SET device_name = ? WHERE device_id = ?", (new_name.strip(), device_id))

    def pause_device(self, device_id: str) -> None:
        with get_db() as conn:
            conn.execute("UPDATE connected_devices SET paused = 1, status = 'Paused' WHERE device_id = ?", (device_id,))
        log_device_event(device_id, "paused", "Device paused by controller")

    def resume_device(self, device_id: str) -> None:
        with get_db() as conn:
            conn.execute("UPDATE connected_devices SET paused = 0, status = 'Online' WHERE device_id = ?", (device_id,))
        log_device_event(device_id, "resumed", "Device resumed by controller")

    def trigger_worker_update(self, device_id: Optional[str] = None) -> Dict[str, Any]:
        """Request one worker or all active remote workers to download & install the signed update."""
        from .worker_package_service import get_update_manifest
        manifest = get_update_manifest()
        target_ver = str(manifest.get("worker_version") or "")
        with get_db() as conn:
            if device_id:
                cur = conn.execute(
                    "UPDATE connected_devices SET update_requested=1, update_target_version=?, "
                    "update_status='Queued for update', update_error=NULL WHERE device_id=? AND is_local=0 AND revoked=0",
                    (target_ver, device_id),
                )
            else:
                cur = conn.execute(
                    "UPDATE connected_devices SET update_requested=1, update_target_version=?, "
                    "update_status='Queued for update', update_error=NULL WHERE is_local=0 AND revoked=0 AND COALESCE(archived,0)=0",
                    (target_ver,),
                )
            cnt = cur.rowcount
        if device_id:
            log_device_event(device_id, "update_requested", f"Controller requested update to v{target_ver}")
        return {"ok": True, "target_version": target_ver, "workers_queued": cnt}

    def record_worker_update_status(
        self,
        device_id: str,
        status: str,
        worker_version: Optional[str] = None,
        error: Optional[str] = None,
    ) -> None:
        clear_req = 1 if ("Completed" in status or "Up to date" in status or "Failed" in status or "Rolled back" in status) else 0
        with get_db() as conn:
            conn.execute(
                "UPDATE connected_devices SET update_status=?, update_error=?, "
                "worker_version=COALESCE(?, worker_version), "
                "update_requested=CASE WHEN ?=1 THEN 0 ELSE update_requested END "
                "WHERE device_id=?",
                (status, error, worker_version, clear_req, device_id),
            )
        log_device_event(device_id, "update_status", f"{status}" + (f": {error}" if error else ""), level="WARNING" if error else "INFO")

    def revoke_device(self, device_id: str) -> None:
        if device_id == LOCAL_DEVICE_ID:
            return
        with get_db() as conn:
            conn.execute(
                "UPDATE connected_devices SET revoked = 1, enabled = 0, status = 'Offline', error_info = 'Access revoked' "
                "WHERE device_id = ?",
                (device_id,),
            )
        log_device_event(device_id, "revoked", "Device access revoked", level="WARNING")

    def disconnect_temporarily(self, device_id: str) -> None:
        if device_id == LOCAL_DEVICE_ID:
            return
        with get_db() as conn:
            conn.execute(
                "UPDATE connected_devices SET paused = 1, status = 'Offline', error_info = 'Disconnected temporarily' "
                "WHERE device_id = ?",
                (device_id,),
            )
        log_device_event(device_id, "disconnected", "Device temporarily disconnected by controller")

    def archive_device(self, device_id: str, notes: str = "") -> None:
        if device_id == LOCAL_DEVICE_ID:
            return
        with get_db() as conn:
            conn.execute(
                "UPDATE connected_devices SET archived = 1, enabled = 0, status = 'Offline', notes = COALESCE(NULLIF(?, ''), notes) "
                "WHERE device_id = ? AND is_local = 0",
                (notes, device_id),
            )
        log_device_event(device_id, "archived", notes or "Device moved to archive")

    def restore_device(self, device_id: str) -> None:
        if device_id == LOCAL_DEVICE_ID:
            return
        with get_db() as conn:
            conn.execute(
                "UPDATE connected_devices SET archived = 0, enabled = 1, error_info = NULL WHERE device_id = ?",
                (device_id,),
            )
        log_device_event(device_id, "restored", "Device restored from archive")

    def rename_device(self, device_id: str, new_name: str) -> None:
        clean = str(new_name or "").strip()[:80]
        if not clean:
            return
        with get_db() as conn:
            conn.execute("UPDATE connected_devices SET device_name = ? WHERE device_id = ?", (clean, device_id))
        log_device_event(device_id, "renamed", f"Renamed device to {clean}")

    def set_auto_connect(self, device_id: str, enabled: bool) -> None:
        with get_db() as conn:
            conn.execute("UPDATE connected_devices SET auto_connect = ? WHERE device_id = ?", (1 if enabled else 0, device_id))

    def block_device(self, device_id: str) -> None:
        if device_id == LOCAL_DEVICE_ID:
            return
        self.set_trust_policy(device_id, "blocked")

    def unblock_device(self, device_id: str) -> None:
        if device_id == LOCAL_DEVICE_ID:
            return
        self.set_trust_policy(device_id, "ask_every_time")

    def forget_device(self, device_id: str) -> None:
        """Remove worker credentials/pairing while preserving historical task logs."""
        if device_id == LOCAL_DEVICE_ID:
            return
        with get_db() as conn:
            conn.execute("DELETE FROM connection_approvals WHERE device_id = ?", (device_id,))
            conn.execute("DELETE FROM connected_devices WHERE device_id = ? AND is_local = 0", (device_id,))

    def remove_device(self, device_id: str) -> None:
        if device_id == LOCAL_DEVICE_ID:
            return
        with get_db() as conn:
            conn.execute("DELETE FROM connection_approvals WHERE device_id = ?", (device_id,))
            conn.execute("DELETE FROM device_logs WHERE device_id = ?", (device_id,))
            conn.execute("DELETE FROM connected_devices WHERE device_id = ? AND is_local = 0", (device_id,))

    def audit_and_archive_stale_devices(self) -> Dict[str, Any]:
        """Safely archive confirmed loopback test devices and revoked historical duplicates without deleting genuine PCs."""
        archived_ids: List[str] = []
        with get_db() as conn:
            rows = conn.execute(
                "SELECT device_id, device_name, ip_address, worker_version, revoked, is_local, COALESCE(archived, 0) "
                "FROM connected_devices WHERE is_local = 0"
            ).fetchall()
            for did, dname, ip, wver, rev, _isl, arch in rows:
                if arch:
                    continue
                is_loopback_test = str(ip or "") in ("127.0.0.1", "::1") and str(dname or "") == did
                is_revoked_old = int(rev or 0) == 1
                if is_loopback_test or is_revoked_old:
                    note = "Archived loopback test record" if is_loopback_test else f"Archived revoked v{wver} record"
                    conn.execute(
                        "UPDATE connected_devices SET archived = 1, is_test_device = ?, enabled = 0, notes = ? WHERE device_id = ?",
                        (1 if is_loopback_test else 0, note, did),
                    )
                    archived_ids.append(did)
        return {"archived_count": len(archived_ids), "archived_ids": archived_ids}

    def cleanup_obsolete_test_devices(self) -> int:
        """Permanently delete confirmed automated test devices & archived revoked records."""
        with get_db() as conn:
            rows = conn.execute(
                "SELECT device_id FROM connected_devices WHERE is_local = 0 AND (COALESCE(is_test_device, 0) = 1 OR (COALESCE(archived, 0) = 1 AND revoked = 1))"
            ).fetchall()
            dids = [r[0] for r in rows]
            for did in dids:
                conn.execute("DELETE FROM connection_approvals WHERE device_id = ?", (did,))
                conn.execute("DELETE FROM device_logs WHERE device_id = ?", (did,))
                conn.execute("DELETE FROM connected_devices WHERE device_id = ?", (did,))
        return len(dids)

    def set_trust_policy(self, device_id: str, policy: str, hours: int = 0) -> None:
        exp = None
        if policy == "trust_24h" or hours > 0:
            exp = (datetime.datetime.now() + datetime.timedelta(hours=hours or 24)).isoformat(timespec="seconds")
        revoked = 1 if policy == "blocked" else 0
        enabled = 0 if policy in ("disabled", "blocked") else 1
        with get_db() as conn:
            conn.execute(
                "UPDATE connected_devices SET trust_policy=?, trust_expires_at=?, revoked=?, enabled=? WHERE device_id=?",
                (policy, exp, revoked, enabled, device_id),
            )
        log_device_event(device_id, "trust_policy", f"Trust policy updated to {policy}")

    def check_worker_authorization(self, device_id: str, ip_address: str) -> Tuple[bool, str]:
        """Evaluate persistent trust policy for an authenticated worker."""
        d = self.get_device(device_id)
        if not d:
            return False, "unknown_device"
        if int(d.get("archived") or 0) == 1:
            return False, "archived"
        if int(d.get("revoked") or 0) == 1 or d.get("trust_policy") == "blocked":
            return False, "blocked"
        pol = str(d.get("trust_policy") or "always_trust")
        now_iso = datetime.datetime.now().isoformat(timespec="seconds")
        if pol == "disabled":
            return False, "disabled"
        if pol in ("always_trust", "trust_until_restart"):
            return True, "authorized"
        if pol == "trust_24h":
            exp = str(d.get("trust_expires_at") or "")
            if exp and exp >= now_iso:
                return True, "authorized"
        # Needs approval (ask_every_time, manual_only, or expired trust_24h)
        req_id = f"apr_{secrets.token_hex(6)}"
        exp = (datetime.datetime.now() + datetime.timedelta(minutes=15)).isoformat(timespec="seconds")
        with get_db() as conn:
            existing = conn.execute(
                "SELECT request_id, status FROM connection_approvals WHERE device_id=? AND status='Pending' AND expires_at >= ?",
                (device_id, now_iso),
            ).fetchone()
            if not existing:
                conn.execute(
                    "INSERT INTO connection_approvals(request_id, device_id, device_name, ip_address, status, created_at, expires_at) "
                    "VALUES(?, ?, ?, ?, 'Pending', ?, ?)",
                    (req_id, device_id, d.get("device_name"), ip_address, now_iso, exp),
                )
        return False, "approval_required"

    def list_pending_approvals(self) -> List[Dict[str, Any]]:
        now_iso = datetime.datetime.now().isoformat(timespec="seconds")
        with get_db(readonly=True) as conn:
            rows = conn.execute(
                "SELECT request_id, device_id, device_name, ip_address, status, created_at, expires_at "
                "FROM connection_approvals WHERE status='Pending' AND expires_at >= ? ORDER BY created_at DESC",
                (now_iso,),
            ).fetchall()
        keys = ["request_id", "device_id", "device_name", "ip_address", "status", "created_at", "expires_at"]
        return [dict(zip(keys, r)) for r in rows]

    def decide_connection_approval(self, request_id: str, decision: str, actor: str = "desktop") -> bool:
        now_iso = datetime.datetime.now().isoformat(timespec="seconds")
        with get_db() as conn:
            row = conn.execute(
                "SELECT device_id, status FROM connection_approvals WHERE request_id=?",
                (request_id,),
            ).fetchone()
            if not row:
                return False
            did, cur_status = row
            if cur_status != "Pending":
                return False
            is_approved = decision.startswith("approve") or decision == "always_trust"
            conn.execute(
                "UPDATE connection_approvals SET status=?, approved_by=?, policy_granted=?, decided_at=? WHERE request_id=? AND status='Pending'",
                ("Approved" if is_approved else "Rejected", actor, decision, now_iso, request_id),
            )
        if decision == "approve_once":
            self.set_trust_policy(did, "trust_until_restart")
        elif decision == "approve_24h":
            self.set_trust_policy(did, "trust_24h", hours=24)
        elif decision == "always_trust":
            self.set_trust_policy(did, "always_trust")
        elif decision == "block":
            self.set_trust_policy(did, "blocked")
        log_device_event(did, "approval_decision", f"{decision} by {actor}")
        return True

    @staticmethod
    def send_wol(mac_address: str) -> bool:
        """Send standard Wake-on-LAN magic packet (UDP port 9) if MAC is configured."""
        clean = mac_address.replace(":", "").replace("-", "").strip()
        if len(clean) != 12:
            return False
        payload = b"\xff" * 6 + bytes.fromhex(clean) * 16
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            s.sendto(payload, ("255.255.255.255", 9))
        return True

    def set_device_priority(self, device_id: str, priority: int) -> None:
        with get_db() as conn:
            conn.execute("UPDATE connected_devices SET priority = ? WHERE device_id = ?", (int(priority), device_id))

    def update_device_limits(
        self,
        device_id: str,
        enabled: bool,
        concurrency_limit: int,
        cooling_work_min: int,
        cooling_break_min: int,
        cpu_limit_pct: int,
        ram_limit_mb: int,
        ac_power_only: bool = False,
        min_battery_pct: int = 20,
    ) -> None:
        with get_db() as conn:
            conn.execute(
                "UPDATE connected_devices SET enabled=?, concurrency_limit=?, cooling_work_min=?, "
                "cooling_break_min=?, cpu_limit_pct=?, ram_limit_mb=?, ac_power_only=?, min_battery_pct=? "
                "WHERE device_id=?",
                (
                    1 if enabled else 0, int(concurrency_limit), int(cooling_work_min),
                    int(cooling_break_min), int(cpu_limit_pct), int(ram_limit_mb),
                    1 if ac_power_only else 0, int(min_battery_pct), device_id,
                ),
            )

    def benchmark_local_device(self) -> Dict[str, Any]:
        bm = run_hardware_benchmark()
        with get_db() as conn:
            conn.execute(
                "UPDATE connected_devices SET benchmark_score = ?, benchmark_json = ? WHERE device_id = ?",
                (bm["benchmark_score_ips"], json.dumps(bm), LOCAL_DEVICE_ID),
            )
        log_device_event(LOCAL_DEVICE_ID, "benchmark", f"Local benchmark: {bm['benchmark_score_ips']} img/s")
        return bm

    def get_device_logs(self, device_id: Optional[str] = None, limit: int = 100) -> List[Dict[str, Any]]:
        with get_db(readonly=True) as conn:
            if device_id:
                rows = conn.execute(
                    "SELECT device_id, task_id, job_id, level, event_type, message, created_at "
                    "FROM device_logs WHERE device_id = ? ORDER BY id DESC LIMIT ?",
                    (device_id, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT device_id, task_id, job_id, level, event_type, message, created_at "
                    "FROM device_logs ORDER BY id DESC LIMIT ?",
                    (limit,),
                ).fetchall()
        keys = ["device_id", "task_id", "job_id", "level", "event_type", "message", "created_at"]
        return [dict(zip(keys, r)) for r in rows]

    # ── Hardware-Aware Selection & Adaptive Batch Size ─────────────────

    def select_best_device(
        self,
        processing_mode: str = "local_preferred",
        requested_device_id: Optional[str] = None,
    ) -> str:
        """Select optimal available device; always falls back to local_main_pc."""
        self.ensure_local_device()
        if processing_mode == "local_only":
            return LOCAL_DEVICE_ID

        devices = self.get_all_devices()
        online_compatible = [
            d for d in devices
            if d["status"] == "Online"
            and int(d.get("enabled", 1)) == 1
            and int(d.get("paused", 0)) == 0
            and int(d.get("revoked", 0)) == 0
            and float(d.get("avail_ram_mb") or 1024.0) >= 350.0
        ]
        if requested_device_id:
            for d in online_compatible:
                if d["device_id"] == requested_device_id:
                    return requested_device_id

        if processing_mode == "local_preferred":
            local_dev = next((d for d in online_compatible if d["device_id"] == LOCAL_DEVICE_ID), None)
            if local_dev and not local_dev.get("current_task_id"):
                return LOCAL_DEVICE_ID
            remotes = [d for d in online_compatible if d["device_id"] != LOCAL_DEVICE_ID and not d.get("current_task_id")]
            if remotes:
                remotes.sort(key=lambda d: (int(d.get("priority", 5)), -float(d.get("benchmark_score") or 5.0)))
                return remotes[0]["device_id"]
            return LOCAL_DEVICE_ID

        # 'automatic' or 'distributed': pick highest-scoring idle device
        idle = [d for d in online_compatible if not d.get("current_task_id")]
        pool = idle or online_compatible
        if pool:
            pool.sort(key=lambda d: (-float(d.get("benchmark_score") or 5.0), int(d.get("priority", 5))))
            return pool[0]["device_id"]
        return LOCAL_DEVICE_ID

    @staticmethod
    def recommended_batch_size(device: Dict[str, Any]) -> int:
        score = float(device.get("benchmark_score") or 0.0)
        ram = float(device.get("total_ram_mb") or 8192.0)
        if ram <= 4096 or (0.0 < score < 4.0) or device.get("storage_type") == "HDD":
            return 6
        if score >= 8.0 and ram >= 7000:
            return 20
        return 12


_device_mgr: Optional[DeviceManagerService] = None


def get_device_manager() -> DeviceManagerService:
    global _device_mgr
    if _device_mgr is None:
        mgr = DeviceManagerService()
        mgr.ensure_local_device()
        _device_mgr = mgr
    return _device_mgr
