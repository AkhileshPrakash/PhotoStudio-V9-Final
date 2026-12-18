"""Authenticated & TLS-Encrypted Local Controller Server for PhotoStudio Workers."""
from __future__ import annotations

import base64
import datetime
import hashlib
import hmac
import json
import math
import os
import socket
import ssl
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import cv2
import numpy as np

from ..core import config as _cfg
from ..core.config import (
    AI_MODEL_VERSION,
    BUILD_VERSION,
    CONFIG_DIR,
    PROTOCOL_VERSION,
    SOURCE_DIR,
    Settings,
)
from ..core.database import get_db
from .device_manager_service import get_device_manager, log_device_event


def _normalize_sync_rel_path(raw_path: str) -> str:
    """Normalize a relative sync folder/file path and return '' if empty or unsafe (traversal/absolute/drive)."""
    cleaned = str(raw_path or "").replace("\\", "/").strip()
    if not cleaned or "\x00" in cleaned:
        return ""
    if cleaned.startswith("/") or (len(cleaned) >= 2 and cleaned[1] == ":"):
        return ""
    parts = [seg for seg in cleaned.split("/") if seg != ""]
    if not parts or any(seg in (".", "..") for seg in parts):
        return ""
    return "/".join(parts)


def _android_rule_allows_path(rule: Dict[str, Any], path: str, *, download: bool) -> bool:
    modes = ("two_way", "two_way_additive", "download_only", "pc_to_phone") if download else (
        "two_way", "two_way_additive", "upload_only", "phone_to_pc"
    )
    if not bool(rule.get("enabled")):
        return False
    mode_norm = str(rule.get("sync_mode") or "").strip().lower()
    if mode_norm not in modes:
        return False
    folder = _normalize_sync_rel_path(str(rule.get("phone_folder", ""))).casefold()
    rel = _normalize_sync_rel_path(str(path)).casefold()
    if not folder or not rel:
        return False
    return rel == folder or rel.startswith(folder + "/")


def _adapt_android_sync_diff(result: Dict[str, Any], rules: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    """Keep the Android local_items response compatible with its typed sync DTO.

    Fail-closed empty-rule policy:
    - When `rules is None` (explicit legacy DTO adaptation without device rule context),
      `to_upload` and `conflicts` are preserved verbatim.
    - When `rules` is a list (including empty `[]` or all-disabled rules), BOTH
      `to_upload` and `conflicts` require at least one matching enabled upload rule,
      so a device with zero enabled rules cannot upload or trigger conflict actions.
    """
    def _item_rel(item: Any) -> str:
        if isinstance(item, str):
            return item
        if isinstance(item, dict):
            return str(item.get("rel_path") or item.get("path") or "")
        return ""

    raw_uploads = result.get("to_upload", [])
    raw_conflicts = result.get("conflicts", [])
    if rules is None:
        return {
            **result,
            "to_upload": [_item_rel(item) for item in raw_uploads],
            "conflicts": [{"path": _item_rel(item)} for item in raw_conflicts],
        }
    return {
        **result,
        "to_upload": [
            _item_rel(item)
            for item in raw_uploads
            if any(_android_rule_allows_path(rule, _item_rel(item), download=False) for rule in rules)
        ],
        "conflicts": [
            {"path": _item_rel(item)}
            for item in raw_conflicts
            if any(_android_rule_allows_path(rule, _item_rel(item), download=False) for rule in rules)
        ],
    }


def map_pc_path_to_phone_rule(
    rule: Dict[str, Any],
    pc_path: str,
    rel_hint: str = "",
) -> Optional[str]:
    """Map an authorized PC media path to its phone destination path for a download rule.

    Determines the rule's authorized PC source root (`pc_dest_folder`), validates
    source containment (rejecting traversal and unauthorized siblings), computes
    the relative path within that source root, and maps it to `phone_folder`
    while preserving all nested directories regardless of whether folder names match.
    """
    phone_folder = _normalize_sync_rel_path(str(rule.get("phone_folder", "")))
    if not phone_folder or not _android_rule_allows_path(rule, f"{phone_folder}/item", download=True):
        return None
    norm_pc_path = _normalize_sync_rel_path(pc_path)
    if not norm_pc_path:
        return None
    if rel_hint and not _normalize_sync_rel_path(rel_hint):
        return None

    pc_source_root = _normalize_sync_rel_path(str(rule.get("pc_dest_folder", "")))
    if pc_source_root:
        if not norm_pc_path.casefold().startswith(pc_source_root.casefold() + "/"):
            return None
        rel_in_root = _normalize_sync_rel_path(norm_pc_path[len(pc_source_root) + 1:])
        if not rel_in_root:
            return None
        scoped_rel = f"{phone_folder}/{rel_in_root}"
    else:
        if not _android_rule_allows_path(rule, norm_pc_path, download=True):
            return None
        scoped_rel = norm_pc_path

    if not _android_rule_allows_path(rule, scoped_rel, download=True):
        return None
    return scoped_rel


def _android_scoped_sync_downloads(device_id: str, manifest: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Return active remote additions only within this device's enabled download rules."""
    from .mobile_sync_service import compute_sync_diff, list_mobile_sync_rules
    candidates: Dict[str, Dict[str, Any]] = {}
    source_root = SOURCE_DIR.resolve()
    for rule in list_mobile_sync_rules(device_id):
        phone_folder = _normalize_sync_rel_path(str(rule.get("phone_folder", "")))
        if not phone_folder or not _android_rule_allows_path(rule, phone_folder + "/item", download=True):
            continue
        diff = compute_sync_diff(device_id, "pc_to_phone", str(rule.get("pc_dest_folder", "")), manifest)
        for item in diff.get("to_download", []):
            item_path = _normalize_sync_rel_path(str(item.get("path", "")))
            if not item_path:
                continue
            scoped_rel = map_pc_path_to_phone_rule(rule, item_path, str(item.get("rel_path", "")))
            if not scoped_rel:
                continue
            dedup_key = item_path.casefold()
            if dedup_key not in candidates:
                candidates[dedup_key] = {**item, "path": item_path, "rel_path": scoped_rel}
    if not candidates:
        return []
    out = []
    with get_db(readonly=True) as conn:
        for item in candidates.values():
            path = item["path"]
            row = conn.execute(
                "SELECT COALESCE(m.id,m.rowid) FROM media m WHERE m.path=? AND m.hidden=0 "
                "AND m.trash_date IS NULL AND NOT EXISTS (SELECT 1 FROM private_media p WHERE p.path=m.path)",
                (path,),
            ).fetchone()
            if row:
                source = (source_root / path).resolve()
                if not source.is_relative_to(source_root) or not source.is_file():
                    continue
                digest = hashlib.sha256()
                with source.open("rb") as stream:
                    for block in iter(lambda: stream.read(1024 * 1024), b""):
                        digest.update(block)
                out.append({**item, "id": int(row[0]), "sha256": digest.hexdigest()})
    return out


def _ensure_tls_certs() -> Tuple[Path, Path]:
    """Generate a local self-signed TLS certificate for LAN worker transport if missing."""
    cert_dir = _cfg.CONFIG_DIR / "certs"
    cert_dir.mkdir(parents=True, exist_ok=True)
    cert_path = cert_dir / "controller_cert.pem"
    key_path = cert_dir / "controller_key.pem"
    if cert_path.is_file() and key_path.is_file():
        return cert_path, key_path

    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID
    import ipaddress

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = issuer = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "PhotoStudio-Controller")])
    san_entries: List[x509.GeneralName] = [
        x509.DNSName("localhost"),
        x509.DNSName("PhotoStudio-Controller"),
        x509.IPAddress(ipaddress.ip_address("127.0.0.1")),
    ]
    try:
        lan_ip = _cfg.get_local_ip() if hasattr(_cfg, "get_local_ip") else None
        if lan_ip:
            san_entries.append(x509.IPAddress(ipaddress.ip_address(lan_ip)))
    except Exception:
        pass
    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(minutes=5))
        .not_valid_after(now + datetime.timedelta(days=3650))
        .add_extension(x509.SubjectAlternativeName(san_entries), critical=False)
        .sign(key, hashes.SHA256())
    )
    key_path.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.TraditionalOpenSSL,
            serialization.NoEncryption(),
        )
    )
    cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    return cert_path, key_path


def _encode_resized_jpeg_b64(src_path: Path, max_dim: int = 1200) -> Optional[str]:
    """Prepare bounded JPEG payload on controller so workers never browse filesystem."""
    try:
        img = cv2.imread(str(src_path))
        if img is None:
            return None
        h, w = img.shape[:2]
        scale = min(1.0, max_dim / max(1, max(h, w)))
        if scale < 1.0:
            img = cv2.resize(img, (max(1, int(w * scale)), max(1, int(h * scale))), interpolation=cv2.INTER_AREA)
        ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 90])
        if not ok:
            return None
        return base64.b64encode(buf.tobytes()).decode("ascii")
    except Exception:
        return None


def _parse_byte_range(rng: str, total: int) -> Tuple[int, int, int]:
    """Parse an HTTP Range header and return (status_code, start, end)."""
    if total <= 0:
        return 200, 0, -1
    start, end = 0, total - 1
    sc = 200
    if rng.startswith("bytes="):
        parts = rng[6:].split("-", 1)
        try:
            if parts[0]:
                start = max(0, int(parts[0]))
                end = int(parts[1]) if len(parts) > 1 and parts[1] else total - 1
            elif len(parts) > 1 and parts[1]:
                suffix = int(parts[1])
                start = max(0, total - suffix)
                end = total - 1
            end = min(end, total - 1)
            if start <= end:
                sc = 206
            else:
                start, end, sc = 0, total - 1, 200
        except ValueError:
            start, end, sc = 0, total - 1, 200
    return sc, start, end


_MONITOR_LOG_LOCK = threading.Lock()


def _log_http_access(client_ip: str, method: str, raw_path: str, code: int, elapsed_ms: float) -> None:
    """Append sanitized API telemetry line (never logs tokens, headers, cookies, or private payloads)."""
    try:
        clean_path = str(raw_path or "/").split("?", 1)[0]
        if not (clean_path.startswith("/api/mobile/v1/") or clean_path.startswith("/api/v1/") or int(code) >= 400):
            return
        log_dir = _cfg.LOG_DIR
        log_dir.mkdir(parents=True, exist_ok=True)
        lp = log_dir / "mobile_api_monitor.log"
        ts = datetime.datetime.now().isoformat(timespec="seconds")
        line = f"{ts} ip={client_ip} method={method} path={clean_path} status={int(code)} ms={elapsed_ms:.1f}\n"
        with _MONITOR_LOG_LOCK:
            if lp.is_file() and lp.stat().st_size > 1024 * 1024:
                lp.replace(lp.with_suffix(".log.1"))
            with lp.open("a", encoding="utf-8") as fh:
                fh.write(line)
    except Exception:
        pass


class _ControllerHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    disable_nagle_algorithm = True

    def setup(self) -> None:
        super().setup()
        self._req_started = time.perf_counter()

    def handle_one_request(self) -> None:
        self._req_started = time.perf_counter()
        super().handle_one_request()

    def send_response(self, code: int, message: Optional[str] = None) -> None:
        super().send_response(code, message)
        started = getattr(self, "_req_started", None)
        elapsed_ms = ((time.perf_counter() - started) * 1000.0) if started is not None else 0.0
        self._req_started = time.perf_counter()
        _log_http_access(
            self.client_address[0] if getattr(self, "client_address", None) else "unknown",
            getattr(self, "command", "REQ") or "REQ",
            getattr(self, "path", "/") or "/",
            code,
            elapsed_ms,
        )

    def log_message(self, format: str, *args: Any) -> None:
        return  # Keep stdout clean; diagnostic events go to mobile_api_monitor.log & device_logs

    def _read_raw_body(self) -> bytes:
        length = int(self.headers.get("Content-Length", "0") or 0)
        if length < 0 or length > 64 * 1024 * 1024:
            raise ValueError("Payload size exceeds 64 MiB limit")
        if length == 0:
            return b""
        return self.rfile.read(length)

    def _read_json(self) -> Dict[str, Any]:
        raw = self._read_raw_body()
        if not raw:
            return {}
        parsed = json.loads(raw.decode("utf-8"))
        return parsed if isinstance(parsed, dict) else {}

    def _parse_multipart_form(self) -> Tuple[Dict[str, str], Dict[str, Tuple[str, bytes]]]:
        from email.parser import BytesParser
        from email.policy import default as _email_default
        ctype = self.headers.get("Content-Type", "")
        raw = self._read_raw_body()
        msg = BytesParser(policy=_email_default).parsebytes(
            f"Content-Type: {ctype}\r\nMIME-Version: 1.0\r\n\r\n".encode("latin-1") + raw
        )
        fields: Dict[str, str] = {}
        files: Dict[str, Tuple[str, bytes]] = {}
        if msg.is_multipart():
            for part in msg.iter_parts():
                name = part.get_param("name", header="Content-Disposition")
                if not name:
                    continue
                fname = part.get_filename()
                payload = part.get_payload(decode=True) or b""
                if fname is not None:
                    files[str(name)] = (str(fname), payload)
                else:
                    fields[str(name)] = payload.decode("utf-8", errors="replace")
        return fields, files

    def _send_cors_headers(self) -> None:
        from .desktop_bridge import is_allowed_desktop_origin
        origin = self.headers.get("Origin", "")
        if is_allowed_desktop_origin(origin):
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")
            self.send_header("Access-Control-Allow-Credentials", "true")
            self.send_header(
                "Access-Control-Allow-Headers",
                "Content-Type, Accept, Last-Event-ID, X-PhotoStudio-Mobile-Device, X-PhotoStudio-Mobile-Token, "
                "X-PhotoStudio-Private-Auth, X-PhotoStudio-Private-Session, X-PhotoStudio-Control",
            )
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")

    def do_OPTIONS(self) -> None:
        self.send_response(204)
        self._send_cors_headers()
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _send_json(self, code: int, obj: Dict[str, Any], set_cookie: Optional[str] = None) -> None:
        body = json.dumps(obj).encode("utf-8")
        self.send_response(code)
        self._send_cors_headers()
        if set_cookie:
            self.send_header("Set-Cookie", set_cookie)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _auth_local_control(self) -> bool:
        if self.client_address[0] not in ("127.0.0.1", "::1"):
            self._send_json(403, {"error": "Localhost only"})
            return False
        tok = self.headers.get("X-PhotoStudio-Control", "")
        expected = get_controller_server().control_token()
        if not expected or not hmac.compare_digest(tok, expected):
            self._send_json(401, {"error": "Invalid local control token"})
            return False
        return True

    def _auth_device(self) -> Optional[str]:
        did = self.headers.get("X-PhotoStudio-Device", "")
        tok = self.headers.get("X-PhotoStudio-Token", "")
        if not get_device_manager().authenticate_worker(did, tok):
            self._send_json(401, {"error": "Unauthorized or revoked device"})
            return None
        return did

    def _auth_mobile(self, perm: Optional[str] = None, allow_loopback_cookie: bool = False) -> Optional[Dict[str, Any]]:
        from .mobile_sync_service import authenticate_mobile_device
        from .mobile_extended_service import check_mobile_rate_limit
        did = self.headers.get("X-PhotoStudio-Mobile-Device", "")
        tok = self.headers.get("X-PhotoStudio-Mobile-Token", "")
        mob = authenticate_mobile_device(did, tok, self.client_address[0])
        if not mob and allow_loopback_cookie:
            from .desktop_bridge import DESKTOP_LOCAL_DEVICE_ID, verify_desktop_loopback_cookie
            if verify_desktop_loopback_cookie(self.headers.get("Cookie", ""), self.client_address[0]):
                mob = {
                    "device_id": DESKTOP_LOCAL_DEVICE_ID,
                    "device_name": "PhotoStudio V9 Desktop UI",
                    "private_authorized": False,
                    "permissions": {"browse_library": True, "download_media": True},
                }
                did = DESKTOP_LOCAL_DEVICE_ID
        if not mob:
            self._send_json(401, {"error": "Unauthorized or revoked mobile device"})
            return None
        if not check_mobile_rate_limit(did):
            self._send_json(429, {"error": "Rate limit exceeded; slow down requests"})
            return None
        if perm and not mob["permissions"].get(perm, False):
            self._send_json(403, {"error": f"Permission '{perm}' required"})
            return None
        return mob

    def do_GET(self) -> None:
        if self.path == "/api/v1/health":
            self._send_json(200, {
                "status": "ok",
                "controller_version": BUILD_VERSION,
                "protocol_version": PROTOCOL_VERSION,
                "model_version": AI_MODEL_VERSION,
            })
            return

        if self.path == "/api/v1/local/status":
            if not self._auth_local_control():
                return
            self._send_json(200, _build_inprocess_controller_status())
            return

        if self.path == "/api/v1/updates/manifest":
            did = self._auth_device()
            if not did:
                return
            from .worker_package_service import get_update_manifest
            self._send_json(200, get_update_manifest())
            return

        if self.path.startswith("/api/v1/updates/download/"):
            did = self._auth_device()
            if not did:
                return
            plat = self.path.rsplit("/", 1)[-1]
            from .worker_package_service import get_package_path
            pkg = get_package_path(plat)
            if not pkg or not pkg.is_file():
                self._send_json(404, {"error": f"No package for {plat}"})
                return
            data = pkg.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return

        if self.path.startswith("/api/desktop/v1/"):
            self._handle_desktop_get()
            return

        if self.path == "/api/mobile/v1/openapi.json":
            from .mobile_sync_service import get_mobile_openapi_spec
            self._send_json(200, get_mobile_openapi_spec())
            return

        if self.path.startswith("/api/mobile/v1/"):
            self._handle_mobile_get()
            return

        self._send_json(404, {"error": "Not found"})

    def _handle_desktop_get(self) -> None:
        from urllib.parse import parse_qs, urlparse
        from .desktop_bridge import (
            build_library_snapshot,
            get_adaptive_perf_profile,
            get_face_crop_cached_or_generate,
            get_library_page,
            get_pending_reviews_page,
            get_people_summary,
            get_person_detail_page,
            get_v2p_tasks,
        )

        parsed = urlparse(self.path)
        qs = parse_qs(parsed.query)
        p = parsed.path

        if p == "/api/desktop/v1/faces/crop":
            mob = self._auth_mobile("browse_library", allow_loopback_cookie=True)
            if not mob:
                return
            ctype = qs.get("type", ["review"])[0]
            item_id_raw = qs.get("id", [None])[0]
            item_id = int(item_id_raw) if (item_id_raw and str(item_id_raw).isdigit()) else None
            pname = qs.get("name", [None])[0]
            size = int(qs.get("size", ["192"])[0])
            raw = get_face_crop_cached_or_generate(ctype, item_id=item_id, person_name=pname, size=size)
            if raw is None:
                self._send_json(404, {"error": "Face crop not available"})
                return
            self.send_response(200)
            self.send_header("Content-Type", "image/jpeg")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "private, max-age=3600")
            self._send_cors_headers()
            self.end_headers()
            self.wfile.write(raw)
            return

        mob = self._auth_mobile("browse_library")
        if not mob:
            return

        if p == "/api/desktop/v1/library/snapshot":
            limit = int(qs.get("limit", ["50000"])[0])
            compact = qs.get("compact", ["0"])[0] in ("1", "true", "True")
            self._send_json(200, build_library_snapshot(limit=limit, compact=compact))
            return
        if p == "/api/desktop/v1/library/page":
            aid_raw = qs.get("album_id", [None])[0]
            album_id = int(aid_raw) if (aid_raw and str(aid_raw).lstrip("-").isdigit()) else None
            self._send_json(200, get_library_page(
                kind=qs.get("kind", ["all"])[0],
                fav=qs.get("fav", ["0"])[0] in ("1", "true", "True"),
                folder=qs.get("folder", [""])[0],
                album_id=album_id,
                search=qs.get("q", [""])[0],
                sort=qs.get("sort", ["date_desc"])[0],
                offset=int(qs.get("offset", ["0"])[0]),
                limit=int(qs.get("limit", ["120"])[0]),
            ))
            return
        if p == "/api/desktop/v1/people/summary":
            self._send_json(200, get_people_summary(
                search=qs.get("q", [""])[0],
                sort=qs.get("sort", ["media_desc"])[0],
            ))
            return
        if p == "/api/desktop/v1/people/detail":
            pname = qs.get("name", [""])[0]
            if not pname:
                self._send_json(400, {"error": "Missing person name"})
                return
            try:
                self._send_json(200, get_person_detail_page(
                    person_name=pname,
                    tab=qs.get("tab", ["all"])[0],
                    sort=qs.get("sort", ["date_desc"])[0],
                    offset=int(qs.get("offset", ["0"])[0]),
                    limit=int(qs.get("limit", ["80"])[0]),
                ))
            except FileNotFoundError as exc:
                self._send_json(404, {"error": str(exc)})
            return
        if p == "/api/desktop/v1/reviews/pending":
            self._send_json(200, get_pending_reviews_page(
                person=qs.get("person", [""])[0],
                status=qs.get("status", ["pending_review"])[0],
                media_kind=qs.get("media_kind", ["all"])[0],
                min_conf=float(qs.get("min_conf", ["0.0"])[0]),
                max_conf=float(qs.get("max_conf", ["1.0"])[0]),
                sort=qs.get("sort", ["conf_desc"])[0],
                offset=int(qs.get("offset", ["0"])[0]),
                limit=int(qs.get("limit", ["80"])[0]),
                include_counts=qs.get("include_counts", ["0"])[0] in ("1", "true", "True"),
            ))
            return
        if p == "/api/desktop/v1/tasks/status":
            from .task_scheduler_service import get_task_scheduler
            self._send_json(200, {"tasks": get_task_scheduler().get_all_tasks()})
            return
        if p == "/api/desktop/v1/media/faces":
            from .person_ai_service import get_media_detected_faces
            rpath = qs.get("path", [""])[0]
            self._send_json(200, {"path": rpath, "faces": get_media_detected_faces(rpath)})
            return
        if p == "/api/desktop/v1/perf/profile":
            self._send_json(200, get_adaptive_perf_profile())
            return
        if p == "/api/desktop/v1/v2p/tasks":
            self._send_json(200, {"tasks": get_v2p_tasks()})
            return
        if p == "/api/desktop/v1/duplicates":
            self._send_json(200, {"duplicates": build_library_snapshot(limit=1, compact=True)["duplicates"]})
            return
        if p == "/api/desktop/v1/media_health":
            from .media_health_service import get_media_health_scan_state
            try:
                offset = max(0, int(qs.get("issue_offset", ["0"])[0]))
            except (TypeError, ValueError):
                offset = 0
            self._send_json(200, get_media_health_scan_state(issue_offset=offset))
            return
        if p == "/api/desktop/v1/sorting/drafts":
            self._send_json(200, {"sortingDrafts": build_library_snapshot(limit=1, compact=True)["sortingDrafts"]})
            return
        if p == "/api/desktop/v1/mode/status":
            from .desktop_bridge import get_operating_mode_status
            self._send_json(200, get_operating_mode_status())
            return
        if p == "/api/desktop/v1/ui_prefs":
            from .desktop_bridge import handle_desktop_ui_prefs_get
            self._send_json(200, handle_desktop_ui_prefs_get())
            return
        if p == "/api/desktop/v1/people/groups":
            from .desktop_bridge import handle_desktop_people_groups_list
            self._send_json(200, handle_desktop_people_groups_list())
            return
        if p == "/api/desktop/v1/mobile/sync":
            from .desktop_bridge import handle_desktop_mobile_sync
            did = str(qs.get("deviceId", qs.get("device_id", [""]))[0]).strip()
            self._send_json(200, handle_desktop_mobile_sync({"action": "list_rules", "deviceId": did}))
            return
        if p == "/api/desktop/v1/system/diagnostics":
            from .desktop_bridge import get_system_diagnostics_desktop
            self._send_json(200, get_system_diagnostics_desktop())
            return
        self._send_json(404, {"error": f"Unknown desktop route: {p}"})

    def _handle_mobile_get(self) -> None:
        from urllib.parse import parse_qs, urlparse
        import shutil as _sh
        from ..core.config import SOURCE_DIR
        from .mobile_sync_service import is_private_media, safe_resolve_source_path

        parsed = urlparse(self.path)
        qs = parse_qs(parsed.query)
        p = parsed.path

        if p == "/api/mobile/v1/info":
            mob = self._auth_mobile()
            if not mob:
                return
            import platform as _plat
            try:
                du = _sh.disk_usage(SOURCE_DIR)
            except OSError:
                self._send_json(503, {"error": "External storage drive unavailable"})
                return
            with get_db(readonly=True) as conn:
                tot_m = int(conn.execute("SELECT COUNT(*) FROM media WHERE hidden = 0").fetchone()[0] or 0)
                tot_f = int(conn.execute("SELECT COUNT(*) FROM media WHERE hidden = 0 AND fav = 1").fetchone()[0] or 0)
            self._send_json(200, {
                "controller_version": BUILD_VERSION,
                "api_version": "v1",
                "hostname": _plat.node() or "PhotoStudio-PC",
                "library_root": "PhotoStudio_Library",
                "total_media": tot_m,
                "total_favourites": tot_f,
                "private_authorized": bool(mob.get("private_authorized")),
                "storage_free_bytes": du.free,
                "storage_total_bytes": du.total,
                "device": mob,
                "storage_total_gb": round(du.total / (1024 ** 3), 2),
                "storage_free_gb": round(du.free / (1024 ** 3), 2),
            })
            return

        if p == "/api/mobile/v1/library":
            mob = self._auth_mobile("browse_library")
            if not mob:
                return
            limit = min(200, max(1, int(qs.get("limit", ["50"])[0])))
            offset = max(0, int(qs.get("offset", ["0"])[0]))
            aid_raw = qs.get("album_id", [None])[0]
            album_id = int(aid_raw) if (aid_raw and str(aid_raw).lstrip("-").isdigit()) else None
            folder_raw = (qs.get("folder", [None])[0] or "").strip().rstrip("/")
            where_clauses = [
                "m.hidden = 0",
                "NOT EXISTS (SELECT 1 FROM private_media pm WHERE pm.path = m.path)",
            ]
            params: List[Any] = []
            joins = ""
            if album_id is not None:
                joins = " JOIN album_media am ON am.path = m.path "
                where_clauses.append("am.album_id = ?")
                params.append(album_id)
            if folder_raw:
                escaped = folder_raw.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
                where_clauses.append("(m.path LIKE ? ESCAPE '\\' OR m.path = ?)")
                params.extend([f"{escaped}/%", folder_raw])
            where_sql = " AND ".join(where_clauses)
            with get_db(readonly=True) as conn:
                tot = int(conn.execute(
                    f"SELECT COUNT(*) FROM media m {joins} WHERE {where_sql}",
                    tuple(params),
                ).fetchone()[0] or 0)
                rows = conn.execute(
                    "SELECT m.id, m.path, m.kind, m.date, COALESCE(m.size, 0), COALESCE(m.width, 0), COALESCE(m.height, 0), "
                    "COALESCE(m.duration, 0), COALESCE(m.fav, 0), m.hash FROM media m "
                    f"{joins} WHERE {where_sql} "
                    "ORDER BY m.date DESC LIMIT ? OFFSET ?",
                    tuple(params) + (limit, offset),
                ).fetchall()
            self._send_json(200, {
                "items": [
                    {
                        "id": r[0], "path": r[1], "kind": r[2], "date": r[3] or "", "size": r[4],
                        "width": int(r[5] or 0), "height": int(r[6] or 0),
                        "duration_ms": int(float(r[7] or 0) * 1000),
                        "folder": str(Path(r[1]).parent).replace("\\", "/") if "/" in str(r[1]) else "",
                        "is_favorite": bool(r[8]),
                        "sha256": r[9] or None,
                    }
                    for r in rows
                ],
                "limit": limit,
                "offset": offset,
                "total": tot,
            })
            return

        if p == "/api/mobile/v1/albums":
            mob = self._auth_mobile("browse_library")
            if not mob:
                return
            with get_db(readonly=True) as conn:
                rows = conn.execute(
                    "SELECT a.id, a.name, COUNT(am.path) AS cnt, "
                    "(SELECT m.id FROM media m WHERE m.path = a.cover_path LIMIT 1) AS cover_id "
                    "FROM albums a LEFT JOIN album_media am ON am.album_id = a.id "
                    "GROUP BY a.id, a.name ORDER BY a.name ASC"
                ).fetchall()
            self._send_json(200, {
                "albums": [
                    {"id": int(r[0]), "name": r[1], "item_count": int(r[2] or 0), "cover_media_id": r[3]}
                    for r in rows
                ]
            })
            return

        if p == "/api/mobile/v1/people":
            mob = self._auth_mobile("browse_library")
            if not mob:
                return
            from .mobile_extended_service import mobile_list_person_groups
            with get_db(readonly=True) as conn:
                rows = conn.execute(
                    "SELECT COALESCE(p.person_id, p.rowid) AS pid, p.name, "
                    "(SELECT COUNT(*) FROM person_media pm WHERE pm.name = p.name) AS pcnt, "
                    "(SELECT COUNT(*) FROM person_face_refs pr WHERE pr.person_name = p.name AND pr.status = 'verified') AS rcnt, "
                    "(SELECT m.id FROM media m WHERE m.path = p.cover_path LIMIT 1) AS cov_id "
                    "FROM people p ORDER BY p.name ASC"
                ).fetchall()
            ppl = [
                {
                    "id": int(r[0]), "name": r[1], "photo_count": int(r[2] or 0),
                    "verified_count": int(r[3] or 0), "cover_media_id": r[4],
                }
                for r in rows
            ]
            self._send_json(200, {"people": ppl, "groups": mobile_list_person_groups()})
            return

        if p == "/api/mobile/v1/tasks":
            mob = self._auth_mobile("manage_ai_tasks")
            if not mob:
                return
            from .task_scheduler_service import get_task_scheduler
            raw_tasks = get_task_scheduler().get_all_tasks()
            out_tasks = []
            for t in raw_tasks:
                d = dict(t)
                d.setdefault("stage", d.get("task_type") or "face_scan")
                d.setdefault("state", d.get("status") or "queued")
                d.setdefault("worker_id", d.get("assigned_device_id") or d.get("execution_device"))
                d.setdefault("total_files", int(d.get("total_work") or 0))
                d.setdefault("processed_files", int(d.get("completed_work") or 0))
                d.setdefault("failed_files", int(d.get("failed_work") or 0))
                d.setdefault("scan_scope", d.get("person_name") or "unscanned")
                out_tasks.append(d)
            self._send_json(200, {"tasks": out_tasks})
            return

        if p == "/api/mobile/v1/workers":
            mob = self._auth_mobile("browse_library")
            if not mob:
                return
            devs = []
            for d in get_device_manager().get_all_devices():
                if int(d.get("revoked") or 0) == 1 or int(d.get("archived") or 0) == 1:
                    continue
                safe = {k: v for k, v in d.items() if k != "auth_token_hash"}
                tot_ram = float(safe.get("total_ram_mb") or 0.0)
                avail_ram = float(safe.get("avail_ram_mb") or 0.0)
                ram_pct = round(((tot_ram - avail_ram) / tot_ram) * 100.0, 1) if tot_ram > 0 else 0.0
                safe.setdefault("worker_id", safe.get("device_id", ""))
                safe.setdefault("hostname", safe.get("device_name", ""))
                safe.setdefault("version", safe.get("worker_version", ""))
                safe.setdefault("is_online", str(safe.get("status", "")).lower() == "online")
                safe.setdefault("private_authorized", bool(safe.get("is_local")))
                safe.setdefault("cpu_percent", float(safe.get("cpu_usage_pct") or 0.0))
                safe.setdefault("ram_percent", ram_pct)
                safe.setdefault("assigned_person", safe.get("current_person"))
                devs.append(safe)
            self._send_json(200, {"workers": devs})
            return

        if p == "/api/mobile/v1/transfers/history":
            mob = self._auth_mobile("browse_library")
            if not mob:
                return
            with get_db(readonly=True) as conn:
                rows = conn.execute(
                    "SELECT transfer_id, direction, source_path, dest_path, file_size, bytes_transferred, status, updated_at "
                    "FROM mobile_transfers WHERE device_id = ? ORDER BY updated_at DESC LIMIT 100",
                    (mob["device_id"],),
                ).fetchall()
            self._send_json(200, {
                "transfers": [
                    {
                        "transfer_id": r[0], "direction": r[1], "source_path": r[2], "dest_path": r[3],
                        "path": r[3] or r[2], "file_size": r[4], "total_bytes": int(r[4] or 0),
                        "bytes_transferred": r[5], "transferred_bytes": int(r[5] or 0),
                        "status": r[6], "updated_at": r[7],
                    }
                    for r in rows
                ]
            })
            return

        if p == "/api/mobile/v1/media/download":
            mob = self._auth_mobile("download_media")
            if not mob:
                return
            rel = qs.get("path", [""])[0]
            if not rel and "id" in qs:
                from .mobile_sync_service import get_media_by_id
                try:
                    item = get_media_by_id(int(qs["id"][0]))
                    rel = item["path"] if item else ""
                except Exception:
                    rel = ""
                if not rel:
                    self._send_json(404, {"error": "Media not found or private"})
                    return
            try:
                fpath = safe_resolve_source_path(rel)
            except ValueError as ve:
                self._send_json(400, {"error": str(ve)})
                return
            if is_private_media(rel):
                self._send_json(403, {"error": "Private collection media excluded from standard mobile endpoints"})
                return
            if not fpath.is_file():
                self._send_json(404, {"error": "File not found"})
                return
            total = fpath.stat().st_size
            rng = self.headers.get("Range", "")
            status_code, start, end = _parse_byte_range(rng, total)
            length = max(0, end - start + 1)
            self.send_response(status_code)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(length))
            if status_code == 206:
                self.send_header("Content-Range", f"bytes {start}-{end}/{total}")
            self.end_headers()
            with fpath.open("rb") as fh:
                fh.seek(start)
                rem = length
                while rem > 0:
                    blk = fh.read(min(65536, rem))
                    if not blk:
                        break
                    self.wfile.write(blk)
                    rem -= len(blk)
            return

        if p == "/api/mobile/v1/health":
            self._send_json(200, {"ok": True, "status": "ok", "api_version": "v1", "controller_version": BUILD_VERSION})
            return

        if p == "/api/mobile/v1/preferences/sync":
            mob = self._auth_mobile("browse_library")
            if not mob:
                return
            from .desktop_bridge import get_preferences_sync
            self._send_json(200, get_preferences_sync())
            return

        if p == "/api/mobile/v1/capabilities":
            mob = self._auth_mobile()
            if not mob:
                return
            self._send_json(200, {
                "api_version": "v1",
                "controller_version": BUILD_VERSION,
                "contract_version": f"1.2.0-ps{BUILD_VERSION}",
                "base_contract_version": f"1.1.1-ps{BUILD_VERSION}",
                "supports_range_streaming": True,
                "supports_chunked_uploads": True,
                "supports_sync_cursors": True,
                "permissions": mob["permissions"],
                "features": {
                    "album_item_mutations": True,
                    "range_streaming": True,
                    "chunked_uploads": True,
                    "sync_cursors": True,
                    "sse_events": True,
                    "people_groups": True,
                    "face_references": True,
                    "remote_trash": True,
                    "apk_updates": True,
                    "media_move": True,
                    "edited_uploads": True,
                    "private_vault_double_gate": True,
                    "video_to_picture": True,
                },
                "planned_features": {
                    "system_power_control": False,
                },
            })
            return

        if p == "/api/mobile/v1/folders":
            mob = self._auth_mobile("browse_library")
            if not mob:
                return
            with get_db(readonly=True) as conn:
                rows = conn.execute(
                    "SELECT id, path FROM media WHERE hidden = 0 "
                    "AND NOT EXISTS (SELECT 1 FROM private_media pm WHERE pm.path = media.path)"
                ).fetchall()
            folder_stats: Dict[str, Dict[str, Any]] = {}
            for mid, raw_p in rows:
                s_p = str(raw_p)
                parent = str(Path(s_p).parent).replace("\\", "/") if "/" in s_p else ""
                if not parent:
                    continue
                ent = folder_stats.get(parent)
                if ent is None:
                    folder_stats[parent] = {
                        "path": parent,
                        "name": parent.rsplit("/", 1)[-1] or parent,
                        "item_count": 1,
                        "cover_media_id": int(mid),
                    }
                else:
                    ent["item_count"] += 1
            self._send_json(200, {"folders": [folder_stats[k] for k in sorted(folder_stats.keys())]})
            return

        if p == "/api/mobile/v1/favourites":
            mob = self._auth_mobile("browse_library")
            if not mob:
                return
            limit = min(200, max(1, int(qs.get("limit", ["50"])[0])))
            offset = max(0, int(qs.get("offset", ["0"])[0]))
            with get_db(readonly=True) as conn:
                tot = int(conn.execute(
                    "SELECT COUNT(*) FROM media WHERE hidden = 0 AND fav = 1 AND NOT EXISTS (SELECT 1 FROM private_media pm WHERE pm.path = media.path)"
                ).fetchone()[0] or 0)
                rows = conn.execute(
                    "SELECT id, path, kind, date, COALESCE(size, 0), COALESCE(width, 0), COALESCE(height, 0) FROM media "
                    "WHERE hidden = 0 AND fav = 1 AND NOT EXISTS (SELECT 1 FROM private_media pm WHERE pm.path = media.path) "
                    "ORDER BY date DESC LIMIT ? OFFSET ?",
                    (limit, offset),
                ).fetchall()
            self._send_json(200, {
                "items": [
                    {"id": r[0], "path": r[1], "kind": r[2], "date": r[3] or "", "size": r[4], "width": int(r[5] or 0), "height": int(r[6] or 0), "is_favorite": True}
                    for r in rows
                ],
                "limit": limit,
                "offset": offset,
                "total": tot,
            })
            return

        if p == "/api/mobile/v1/search":
            mob = self._auth_mobile("browse_library")
            if not mob:
                return
            q = qs.get("q", [""])[0].strip()
            limit = min(200, max(1, int(qs.get("limit", ["50"])[0])))
            offset = max(0, int(qs.get("offset", ["0"])[0]))
            where_match = (
                "(path LIKE ? OR date LIKE ? OR EXISTS ("
                "SELECT 1 FROM album_media am JOIN albums a ON a.id = am.album_id "
                "WHERE am.path = media.path AND LOWER(a.name) = LOWER(?)"
                "))"
            )
            with get_db(readonly=True) as conn:
                tot = int(conn.execute(
                    f"SELECT COUNT(*) FROM media WHERE hidden = 0 AND {where_match} "
                    "AND NOT EXISTS (SELECT 1 FROM private_media pm WHERE pm.path = media.path)",
                    (f"%{q}%", f"%{q}%", q),
                ).fetchone()[0] or 0)
                rows = conn.execute(
                    f"SELECT id, path, kind, date, COALESCE(size, 0), COALESCE(fav, 0) FROM media "
                    f"WHERE hidden = 0 AND {where_match} "
                    "AND NOT EXISTS (SELECT 1 FROM private_media pm WHERE pm.path = media.path) "
                    "ORDER BY date DESC LIMIT ? OFFSET ?",
                    (f"%{q}%", f"%{q}%", q, limit, offset),
                ).fetchall()
            self._send_json(200, {
                "items": [{"id": r[0], "path": r[1], "kind": r[2], "date": r[3] or "", "size": r[4], "is_favorite": bool(r[5])} for r in rows],
                "limit": limit,
                "offset": offset,
                "total": tot,
            })
            return

        if p.startswith("/api/mobile/v1/thumbnails/"):
            mob = self._auth_mobile("browse_library", allow_loopback_cookie=True)
            if not mob:
                return
            from .desktop_bridge import get_thumbnail_cached_or_generate
            try:
                mid = int(p.rsplit("/", 1)[-1])
            except ValueError:
                self._send_json(400, {"error": "Invalid media_id"})
                return
            try:
                req_size = int(qs.get("size", ["360"])[0])
            except ValueError:
                req_size = 360
            jpg = get_thumbnail_cached_or_generate(mid, max_dim=max(64, min(1024, req_size)))
            if not jpg:
                self._send_json(404, {"error": "Thumbnail unavailable or private"})
                return
            self.send_response(200)
            self._send_cors_headers()
            self.send_header("Content-Type", "image/jpeg")
            self.send_header("Cache-Control", "private, max-age=3600")
            self.send_header("Content-Length", str(len(jpg)))
            self.end_headers()
            self.wfile.write(jpg)
            return

        if p.startswith("/api/mobile/v1/media/stream/"):
            mob = self._auth_mobile("download_media", allow_loopback_cookie=True)
            if not mob:
                return
            from .mobile_sync_service import get_media_by_id
            try:
                mid = int(p.rsplit("/", 1)[-1])
            except ValueError:
                self._send_json(400, {"error": "Invalid media_id"})
                return
            item = get_media_by_id(mid)
            if not item:
                self._send_json(404, {"error": "Media not found or private"})
                return
            fpath = safe_resolve_source_path(item["path"])
            if not fpath.is_file():
                self._send_json(404, {"error": "File missing"})
                return
            total = fpath.stat().st_size
            rng = self.headers.get("Range", "")
            sc, start, end = _parse_byte_range(rng, total)
            length = max(0, end - start + 1)
            ctype = "video/mp4" if item["kind"] == "video" else "image/jpeg"
            self.send_response(sc)
            self._send_cors_headers()
            self.send_header("Content-Type", ctype)
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(length))
            if sc == 206:
                self.send_header("Content-Range", f"bytes {start}-{end}/{total}")
            self.end_headers()
            with fpath.open("rb") as fh:
                fh.seek(start)
                rem = length
                while rem > 0:
                    blk = fh.read(min(65536, rem))
                    if not blk:
                        break
                    self.wfile.write(blk)
                    rem -= len(blk)
            return

        if p.startswith("/api/mobile/v1/media/") and p.count("/") == 5:
            mob = self._auth_mobile("browse_library")
            if not mob:
                return
            from .mobile_sync_service import get_media_by_id
            try:
                mid = int(p.rsplit("/", 1)[-1])
            except ValueError:
                self._send_json(400, {"error": "Invalid media_id"})
                return
            item = get_media_by_id(mid)
            if not item:
                self._send_json(404, {"error": "Media not found or private"})
                return
            self._send_json(200, item)
            return

        if p == "/api/mobile/v1/reviews/pending":
            mob = self._auth_mobile("review_ai_matches")
            if not mob:
                return
            from .desktop_bridge import get_pending_reviews_page
            from .mobile_extended_service import _resolve_person_name
            from .review_and_scope_service import get_global_pending_review_summary
            pid_raw = qs.get("person_id", [""])[0].strip()
            pname = qs.get("person_name", [""])[0].strip()
            if not pname and pid_raw:
                try:
                    pname = _resolve_person_name("", int(pid_raw))
                except ValueError:
                    pname = ""
            page = get_pending_reviews_page(person=pname, status="pending_review", limit=100, offset=0)
            with get_db(readonly=True) as conn:
                pmap = {r[0]: int(r[1]) for r in conn.execute("SELECT name, COALESCE(person_id, rowid) FROM people").fetchall()}
            reviews = [
                {
                    "review_id": int(it["id"]),
                    "person_id": pmap.get(it["personName"], 0),
                    "person_name": it["personName"],
                    "media_id": int(it["mediaId"]),
                    "path": it["path"],
                    "face_idx": int(it["faceIdx"]),
                    "confidence": float(it["confidence"]),
                    "status": "pending",
                }
                for it in page["items"]
            ]
            self._send_json(200, {
                "reviews": reviews,
                "total": int(page["total"]),
                "summary": get_global_pending_review_summary(),
            })
            return

        if p == "/api/mobile/v1/sync/changes":
            mob = self._auth_mobile("sync_folders")
            if not mob:
                return
            from .mobile_sync_service import get_changes_since_cursor
            cur = int(qs.get("cursor", ["0"])[0])
            self._send_json(200, get_changes_since_cursor(mob["device_id"], cur))
            return

        if p == "/api/mobile/v1/sync/rules":
            mob = self._auth_mobile("sync_folders")
            if not mob:
                return
            from .mobile_sync_service import list_mobile_sync_rules
            self._send_json(200, {"rules": list_mobile_sync_rules(mob["device_id"])})
            return

        if p == "/api/mobile/v1/private/library":
            mob = self._auth_mobile("browse_library")
            if not mob:
                return
            from .mobile_extended_service import verify_private_unlock_session
            psess = self.headers.get("X-PhotoStudio-Private-Session", "")
            if (
                not mob.get("private_authorized")
                or self.headers.get("X-PhotoStudio-Private-Auth", "") != "1"
                or not verify_private_unlock_session(mob["device_id"], psess)
            ):
                self._send_json(403, {"error": "Explicit PC private authorization, X-PhotoStudio-Private-Auth, and active private unlock session required"})
                return
            with get_db(readonly=True) as conn:
                rows = conn.execute(
                    "SELECT m.id, m.path, m.kind, m.date, COALESCE(m.size, 0) FROM private_media pm "
                    "JOIN media m ON m.path = pm.path ORDER BY m.date DESC LIMIT 200"
                ).fetchall()
            self._send_json(200, {"items": [{"id": r[0], "path": r[1], "kind": r[2], "date": r[3], "size": r[4]} for r in rows]})
            return

        if p == "/api/mobile/v1/diagnostics":
            mob = self._auth_mobile("admin_controls")
            if not mob:
                return
            from .diagnostics_service import get_diagnostics_summary
            from .resource_manager_service import get_resource_manager
            diag = get_diagnostics_summary()
            with get_db(readonly=True) as conn:
                act_w = int(conn.execute("SELECT COUNT(*) FROM connected_devices WHERE LOWER(status) = 'online'").fetchone()[0] or 0)
                pend_t = int(conn.execute("SELECT COUNT(*) FROM ai_tasks WHERE status IN ('Queued', 'Running', 'queued', 'running')").fetchone()[0] or 0)
            self._send_json(200, {
                "controller_status": "online",
                "schema_version": 9,
                "uptime_seconds": 0,
                "watchdog_active": True,
                "active_workers": act_w,
                "pending_tasks": pend_t,
                "diagnostics": diag,
                "resources": get_resource_manager().get_budget(),
            })
            return

        if p == "/api/mobile/v1/apk/manifest":
            mob = self._auth_mobile("browse_library")
            if not mob:
                return
            from .mobile_extended_service import get_apk_manifest_with_history
            cur_vc = int(qs.get("current_version_code", ["0"])[0])
            man = get_apk_manifest_with_history(cur_vc)
            ch = qs.get("channel", ["stable"])[0]
            latest_raw = man.get("channels", {}).get(ch)
            man["channel"] = ch
            man["latest"] = latest_raw if (isinstance(latest_raw, dict) and latest_raw.get("available")) else None
            man["releases"] = man.get("history", [])
            self._send_json(200, man)
            return

        if p.startswith("/api/mobile/v1/apk/download/"):
            mob = self._auth_mobile("browse_library")
            if not mob:
                return
            from .mobile_extended_service import get_apk_binary_path
            ch = p.rsplit("/", 1)[-1]
            apk_p = get_apk_binary_path(ch)
            if not apk_p:
                self._send_json(404, {"error": f"No APK uploaded for channel '{ch}'"})
                return
            total = apk_p.stat().st_size
            rng = self.headers.get("Range", "")
            sc, start, end = _parse_byte_range(rng, total)
            length = max(0, end - start + 1)
            self.send_response(sc)
            self.send_header("Content-Type", "application/vnd.android.package-archive")
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(length))
            if sc == 206:
                self.send_header("Content-Range", f"bytes {start}-{end}/{total}")
            self.end_headers()
            with apk_p.open("rb") as fh:
                fh.seek(start)
                rem = length
                while rem > 0:
                    blk = fh.read(min(65536, rem))
                    if not blk:
                        break
                    self.wfile.write(blk)
                    rem -= len(blk)
            return

        if p == "/api/mobile/v1/events/poll":
            mob = self._auth_mobile("browse_library")
            if not mob:
                return
            from .mobile_extended_service import get_events_since
            cur = int(qs.get("cursor", ["0"])[0])
            lim = min(200, max(1, int(qs.get("limit", ["100"])[0])))
            evs = get_events_since(cur)[:lim]
            nxt = evs[-1]["seq"] if evs else cur
            android_evs = [
                {
                    "id": int(ev["seq"]),
                    "event_type": str(ev["event"]),
                    "payload": {str(k): str(v) for k, v in (ev.get("data") or {}).items()},
                    "timestamp": ev.get("ts"),
                    **ev,
                }
                for ev in evs
            ]
            self._send_json(200, {"cursor": cur, "next_cursor": nxt, "last_event_id": nxt, "has_more": False, "events": android_evs})
            return

        if p == "/api/mobile/v1/events/stream":
            mob = self._auth_mobile("browse_library")
            if not mob:
                return
            from .mobile_extended_service import get_events_since
            last_id = int(self.headers.get("Last-Event-ID", qs.get("last_event_id", ["0"])[0]) or 0)
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Connection", "keep-alive")
            self.end_headers()
            try:
                evs = get_events_since(last_id)
                for ev in evs:
                    frame = f"id: {ev['seq']}\nevent: {ev['event']}\ndata: {json.dumps(ev)}\n\n".encode("utf-8")
                    self.wfile.write(frame)
                    last_id = ev["seq"]
                self.wfile.write(b": connected\n\n")
                self.wfile.flush()
                for _ in range(30):
                    time.sleep(1.0)
                    evs = get_events_since(last_id)
                    for ev in evs:
                        frame = f"id: {ev['seq']}\nevent: {ev['event']}\ndata: {json.dumps(ev)}\n\n".encode("utf-8")
                        self.wfile.write(frame)
                        last_id = ev["seq"]
                    if not evs:
                        self.wfile.write(b": keepalive\n\n")
                    self.wfile.flush()
            except Exception:
                pass
            return

        if p == "/api/mobile/v1/people/groups":
            mob = self._auth_mobile("browse_library")
            if not mob:
                return
            from .mobile_extended_service import mobile_list_person_groups
            self._send_json(200, {"groups": mobile_list_person_groups()})
            return

        if p == "/api/mobile/v1/people/references":
            mob = self._auth_mobile("browse_library")
            if not mob:
                return
            from .mobile_extended_service import _resolve_person_name, mobile_list_person_references
            pname = qs.get("person_name", [""])[0].strip()
            pid_raw = qs.get("person_id", [""])[0].strip()
            pid_val = int(pid_raw) if pid_raw.isdigit() else None
            resolved_name = _resolve_person_name(pname, person_id=pid_val)
            self._send_json(200, {
                "person_name": resolved_name or pname,
                "references": mobile_list_person_references(pname, person_id=pid_val),
            })
            return

        if p == "/api/mobile/v1/people/subscriptions":
            mob = self._auth_mobile("browse_library")
            if not mob:
                return
            from .mobile_extended_service import get_people_subscriptions
            self._send_json(200, {"subscriptions": get_people_subscriptions(mob["device_id"])})
            return

        if p == "/api/mobile/v1/media_health":
            mob = self._auth_mobile("browse_library")
            if not mob:
                return
            from .media_health_service import get_media_health_summary
            hs = dict(get_media_health_summary())
            with get_db(readonly=True) as conn:
                tot = int(conn.execute("SELECT COUNT(*) FROM media WHERE hidden = 0").fetchone()[0] or 0)
            corrupt = int(hs.get("corrupt_count") or hs.get("corrupt_files") or 0)
            hs.setdefault("total_files", tot)
            hs.setdefault("corrupt_files", corrupt)
            hs.setdefault("healthy_files", max(0, tot - corrupt))
            hs.setdefault("missing_thumbnails", int(hs.get("missing_thumbnails") or 0))
            hs.setdefault("duplicate_groups", int(hs.get("duplicate_groups") or 0))
            self._send_json(200, hs)
            return

        if p == "/api/mobile/v1/storage":
            mob = self._auth_mobile("browse_library")
            if not mob:
                return
            from ..core.config import APP_DIR, is_external_library_mounted
            drive_mounted = is_external_library_mounted()
            try:
                du = _sh.disk_usage(SOURCE_DIR if drive_mounted else APP_DIR)
                self._send_json(200, {
                    "library_root": "PhotoStudio_Library",
                    "library_path": str(SOURCE_DIR if drive_mounted else APP_DIR),
                    "drive_mounted": drive_mounted,
                    "free_bytes": du.free,
                    "total_bytes": du.total,
                    "used_bytes": du.used,
                    "backup_used_bytes": 0,
                    "total_gb": round(du.total / (1024 ** 3), 2),
                    "free_gb": round(du.free / (1024 ** 3), 2),
                    "used_gb": round(du.used / (1024 ** 3), 2),
                    "device_backup_dest": mob.get("backup_dest_dir"),
                })
            except OSError:
                self._send_json(503, {"error": "External storage drive unavailable", "drive_mounted": False})
            return

        if p == "/api/mobile/v1/trash":
            mob = self._auth_mobile("manage_albums")
            if not mob:
                return
            with get_db(readonly=True) as conn:
                rows = conn.execute(
                    "SELECT COALESCE(m.id, 0), t.path, COALESCE(m.kind, 'photo'), COALESCE(m.size, 0), t.deleted_at "
                    "FROM trash t LEFT JOIN media m ON m.path = t.path ORDER BY t.deleted_at DESC LIMIT 200"
                ).fetchall()
            self._send_json(200, {
                "items": [
                    {"id": int(r[0] or 0), "path": r[1], "kind": r[2], "size": int(r[3] or 0), "deleted_at": r[4], "trashed_at": r[4]}
                    for r in rows
                ]
            })
            return

        if p == "/api/mobile/v1/relay/pending":
            mob = self._auth_mobile("download_media")
            if not mob:
                return
            from .mobile_sync_service import list_phone_relay
            self._send_json(200, {"items": list_phone_relay(mob["device_id"])})
            return

        if p == "/api/mobile/v1/reports/summary":
            mob = self._auth_mobile("browse_library")
            if not mob:
                return
            from .media_health_service import get_media_health_summary
            from .task_scheduler_service import get_task_scheduler
            with get_db(readonly=True) as conn:
                m_cnt = int(conn.execute("SELECT COUNT(*) FROM media WHERE hidden = 0").fetchone()[0] or 0)
                p_cnt = int(conn.execute("SELECT COUNT(*) FROM people").fetchone()[0] or 0)
                a_cnt = int(conn.execute("SELECT COUNT(*) FROM albums").fetchone()[0] or 0)
                s_bytes = int(conn.execute("SELECT COALESCE(SUM(size), 0) FROM media WHERE hidden = 0").fetchone()[0] or 0)
            self._send_json(200, {
                "generated_at": datetime.datetime.now().isoformat(timespec="seconds"),
                "controller_version": BUILD_VERSION,
                "media_count": m_cnt,
                "total_media": m_cnt,
                "people_count": p_cnt,
                "total_people": p_cnt,
                "albums_count": a_cnt,
                "total_albums": a_cnt,
                "storage_used_bytes": s_bytes,
                "summary_text": f"{m_cnt} media items · {p_cnt} people · {a_cnt} albums",
                "media_health": get_media_health_summary(),
                "pending_reviews": sum(get_task_scheduler().get_all_pending_counts().values()),
            })
            return

        if p == "/api/mobile/v1/v2p/tasks":
            mob = self._auth_mobile("manage_ai_tasks")
            if not mob:
                return
            from .mobile_extended_service import mobile_v2p_list_tasks
            self._send_json(200, {"tasks": mobile_v2p_list_tasks()})
            return

        if p == "/api/mobile/v1/v2p/download":
            mob = self._auth_mobile("download_media")
            if not mob:
                return
            from .mobile_extended_service import mobile_v2p_resolve_download
            tid = qs.get("task_id", [""])[0].strip()
            fn = qs.get("file", [""])[0].strip()
            mid_raw = qs.get("media_id", [""])[0].strip()
            try:
                fpath = mobile_v2p_resolve_download(
                    tid,
                    filename=fn,
                    media_id=int(mid_raw) if mid_raw.isdigit() else None,
                )
            except PermissionError as pe:
                self._send_json(403, {"error": str(pe)})
                return
            except FileNotFoundError as fe:
                self._send_json(404, {"error": str(fe)})
                return
            except Exception as ex:
                self._send_json(400, {"error": str(ex)})
                return
            total = fpath.stat().st_size
            rng = self.headers.get("Range", "")
            sc, start, end = _parse_byte_range(rng, total)
            length = max(0, end - start + 1)
            ext = fpath.suffix.lower()
            ctype = "image/png" if ext == ".png" else ("image/webp" if ext == ".webp" else "image/jpeg")
            self.send_response(sc)
            self.send_header("Content-Type", ctype)
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(length))
            if sc == 206:
                self.send_header("Content-Range", f"bytes {start}-{end}/{total}")
            self.end_headers()
            with fpath.open("rb") as fh:
                fh.seek(start)
                rem = length
                while rem > 0:
                    blk = fh.read(min(65536, rem))
                    if not blk:
                        break
                    self.wfile.write(blk)
                    rem -= len(blk)
            return

        self._send_json(404, {"error": "Mobile endpoint not found"})

    def do_POST(self) -> None:
        from urllib.parse import parse_qs, urlparse
        parsed = urlparse(self.path)
        p = parsed.path
        qs = parse_qs(parsed.query)
        ctype = (self.headers.get("Content-Type") or "").lower()

        is_raw_binary_post = (
            (p == "/api/mobile/v1/uploads/chunk" and "application/json" not in ctype and ("upload_id" in qs or "transfer_id" in qs or "octet-stream" in ctype))
            or (p == "/api/mobile/v1/media/edited" and "multipart/form-data" in ctype)
        )
        body: Dict[str, Any] = {}
        if not is_raw_binary_post:
            try:
                body = self._read_json()
            except Exception:
                self._send_json(400, {"error": "Invalid JSON"})
                return

        if p == "/api/v1/local/online_tm":
            if not self._auth_local_control():
                return
            res = _execute_online_tm_action(
                action=str(body.get("action", "")),
                password=body.get("password"),
            )
            self._send_json(200 if res.get("ok") else 400, res)
            return

        if p == "/api/v1/local/workers/update":
            if not self._auth_local_control():
                return
            res = get_device_manager().trigger_worker_update(body.get("device_id"))
            self._send_json(200, res)
            return

        if p == "/api/desktop/v1/bootstrap":
            from .desktop_bridge import bootstrap_local_desktop_session
            code, payload, cookie_val = bootstrap_local_desktop_session(self.client_address[0])
            cookie_hdr = (
                f"ps_desktop_sid={cookie_val}; HttpOnly; SameSite=Lax; Path=/api/"
                if cookie_val
                else None
            )
            self._send_json(code, payload, set_cookie=cookie_hdr)
            return

        if p.startswith("/api/desktop/v1/"):
            orig_path = self.path
            self.path = p
            try:
                self._handle_desktop_post(body)
            finally:
                self.path = orig_path
            return

        from ..core.config import is_external_media_mutation_forbidden, is_safe_preview_mode
        _EXTERNAL_MEDIA_BLOCKED_POSTS = (
            "/api/mobile/v1/media/move",
            "/api/mobile/v1/media/edited",
            "/api/mobile/v1/trash/move",
            "/api/mobile/v1/trash/restore",
            "/api/mobile/v1/uploads/",
            "/api/mobile/v1/sync/rules",
            "/api/mobile/v1/v2p/extract",
        )
        if is_external_media_mutation_forbidden() and any(p.startswith(px) for px in _EXTERNAL_MEDIA_BLOCKED_POSTS):
            self._send_json(
                403,
                {"error": "External media protection: original photo/video deletion, move, rename, overwrite, or library upload is forbidden."},
            )
            return
        _SAFE_PREVIEW_BLOCKED_POSTS = (
            "/api/mobile/v1/albums",
            "/api/mobile/v1/albums/items",
            "/api/mobile/v1/media/move",
            "/api/mobile/v1/media/edited",
            "/api/mobile/v1/trash/move",
            "/api/mobile/v1/trash/restore",
            "/api/mobile/v1/uploads/",
            "/api/mobile/v1/sync/rules",
            "/api/mobile/v1/reviews/",
            "/api/mobile/v1/people/",
            "/api/mobile/v1/tasks",
            "/api/mobile/v1/preferences/sync",
            "/api/mobile/v1/apk/upload",
            "/api/mobile/v1/relay/stage",
            "/api/mobile/v1/private/unlock",
            "/api/mobile/v1/v2p/extract",
            "/api/mobile/v1/v2p/tasks/",
        )
        if is_safe_preview_mode() and any(p.startswith(px) for px in _SAFE_PREVIEW_BLOCKED_POSTS):
            self._send_json(
                403,
                {"error": "Mode A (Read-Only Safe Preview): mutations are disabled. Enable Isolated Functional Test Mode to test writes on the isolated DB."},
            )
            return

        if p == "/api/mobile/v1/preferences/sync":
            mob = self._auth_mobile("browse_library")
            if not mob:
                return
            from .desktop_bridge import save_preferences_sync
            self._send_json(200, save_preferences_sync(body))
            return

        if p == "/api/mobile/v1/pair":
            from .mobile_sync_service import pair_mobile_device
            ok, res = pair_mobile_device(
                code=str(body.get("code", "")),
                device_name=str(body.get("device_name", "Android Device")),
                device_model=str(body.get("device_model", "")),
                os_version=str(body.get("os_version", "")),
                ip_address=self.client_address[0],
                installation_id=str(body.get("installation_id", "")),
                installation_type=str(body.get("installation_type", "normal")),
                apk_version=str(body.get("apk_version", "")),
                require_approval=bool(body.get("require_approval", False)),
            )
            self._send_json(200 if ok else 403, res)
            return

        if p == "/api/mobile/v1/albums":
            mob = self._auth_mobile("manage_albums")
            if not mob:
                return
            album_id = body.get("album_id")
            act = str(body.get("action") or ("rename" if album_id is not None else "create")).lower()
            name = str(body.get("name", "")).strip()
            if not name:
                self._send_json(400, {"error": "Album name required"})
                return
            with get_db() as conn:
                if act == "create" and album_id is None:
                    conn.execute("INSERT OR IGNORE INTO albums(name) VALUES(?)", (name,))
                    row = conn.execute("SELECT id, name FROM albums WHERE name = ?", (name,)).fetchone()
                elif album_id is not None:
                    conn.execute("UPDATE albums SET name = ? WHERE id = ?", (name, int(album_id)))
                    row = conn.execute("SELECT id, name FROM albums WHERE id = ?", (int(album_id),)).fetchone()
                else:
                    new_name = str(body.get("new_name", "")).strip()
                    conn.execute("UPDATE albums SET name = ? WHERE name = ?", (new_name, name))
                    row = conn.execute("SELECT id, name FROM albums WHERE name = ?", (new_name or name,)).fetchone()
                aid = int(row[0]) if row else int(album_id or 0)
                aname = str(row[1]) if row else name
                cnt_r = conn.execute("SELECT COUNT(*) FROM album_media WHERE album_id = ?", (aid,)).fetchone()
                icnt = int(cnt_r[0] or 0) if cnt_r else 0
            self._send_json(200, {"ok": True, "action": act, "id": aid, "name": aname, "item_count": icnt, "cover_media_id": None})
            return

        if p == "/api/mobile/v1/tasks":
            mob = self._auth_mobile("manage_ai_tasks")
            if not mob:
                return
            from .task_scheduler_service import get_task_scheduler
            person = str(body.get("person_name") or body.get("target_path") or "").strip()
            stage = str(body.get("stage", "face_scan")).strip()
            scan_scope = str(body.get("scan_scope", "unscanned")).strip()
            if not person and scan_scope in ("unscanned", "all", "folder", "person"):
                person = "__all__"
            if not person:
                self._send_json(400, {"error": "person_name or scan_scope required"})
                return
            sched = get_task_scheduler()
            scan_mode_map = {"unscanned": "unprocessed", "all": "all", "new": "new"}
            scan_mode = scan_mode_map.get(scan_scope, "new")
            scope_cfg = {"stage": stage, "scan_scope": scan_scope}
            if body.get("target_path"):
                scope_cfg["target_path"] = str(body.get("target_path")).strip()
            tid = sched.enqueue_task(
                person,
                priority=int(body.get("priority", 5)),
                scan_mode=scan_mode,
                assignment_policy=str(body.get("assignment_policy", "automatic")),
                preferred_device_id=body.get("preferred_device_id") or body.get("worker_id"),
                scope_cfg=scope_cfg,
            )
            sched.start_queue()
            self._send_json(200, {
                "ok": True,
                "task_id": tid,
                "stage": stage,
                "state": "queued",
                "scan_scope": scan_scope,
                "total_files": 0,
                "processed_files": 0,
                "failed_files": 0,
            })
            return

        if p == "/api/mobile/v1/uploads/init":
            mob = self._auth_mobile("upload_media")
            if not mob:
                return
            from .mobile_sync_service import init_resumable_upload
            try:
                rel_dest = str(body.get("rel_dest") or body.get("relative_path") or body.get("filename") or "").strip()
                fsize = int(body.get("file_size") if body.get("file_size") is not None else body.get("total_size", 0))
                res = init_resumable_upload(
                    mob["device_id"],
                    mob["device_name"],
                    rel_dest=rel_dest,
                    file_size=fsize,
                    sha256=str(body.get("sha256", "")),
                )
                self._send_json(200, res)
            except Exception as ex:
                self._send_json(400, {"error": str(ex)})
            return

        if p == "/api/mobile/v1/uploads/chunk":
            mob = self._auth_mobile("upload_media")
            if not mob:
                return
            import base64 as _b64
            from .mobile_sync_service import append_upload_chunk
            try:
                if is_raw_binary_post:
                    tid = str((qs.get("upload_id") or qs.get("transfer_id") or [""])[0]).strip()
                    off = int((qs.get("offset") or ["0"])[0])
                    if off < 0:
                        raise ValueError("Invalid negative upload offset")
                    raw = self._read_raw_body()
                else:
                    tid = str(body.get("transfer_id") or body.get("upload_id") or "").strip()
                    off = int(body.get("offset", 0))
                    if off < 0:
                        raise ValueError("Invalid negative upload offset")
                    raw = _b64.b64decode(body.get("chunk_b64", ""))
                res = append_upload_chunk(tid, off, raw)
                self._send_json(200, res)
            except Exception as ex:
                self._send_json(400, {"error": str(ex)})
            return

        if p == "/api/mobile/v1/private/unlock":
            mob = self._auth_mobile("browse_library")
            if not mob:
                return
            if not mob.get("private_authorized") or self.headers.get("X-PhotoStudio-Private-Auth", "") != "1":
                self._send_json(403, {"error": "PC private authorization and X-PhotoStudio-Private-Auth required"})
                return
            from .mobile_extended_service import create_private_unlock_session
            self._send_json(200, create_private_unlock_session(mob["device_id"]))
            return

        if p == "/api/mobile/v1/albums/items":
            mob = self._auth_mobile("manage_albums")
            if not mob:
                return
            from .mobile_extended_service import mobile_album_items
            try:
                aid = body.get("album_id")
                mids = body.get("media_ids")
                res = mobile_album_items(
                    str(body.get("action", "add")),
                    str(body.get("album", "")),
                    list(body.get("paths", [])),
                    album_id=int(aid) if aid is not None else None,
                    media_ids=list(mids) if isinstance(mids, list) else None,
                )
                self._send_json(200, res)
            except Exception as ex:
                self._send_json(400, {"error": str(ex)})
            return

        if p == "/api/mobile/v1/media/move":
            mob = self._auth_mobile("manage_albums")
            if not mob:
                return
            from .mobile_extended_service import mobile_move_media
            try:
                mids = body.get("media_ids")
                res = mobile_move_media(
                    list(body.get("paths", [])),
                    str(body.get("dest_folder") or body.get("target_folder") or ""),
                    media_ids=list(mids) if isinstance(mids, list) else None,
                )
                self._send_json(200, res)
            except Exception as ex:
                self._send_json(400, {"error": str(ex)})
            return

        if p == "/api/mobile/v1/people/groups":
            mob = self._auth_mobile("manage_people")
            if not mob:
                return
            from .mobile_extended_service import mobile_manage_person_groups
            try:
                res = mobile_manage_person_groups(str(body.get("action", "create")), body)
                self._send_json(200, res)
            except Exception as ex:
                self._send_json(400, {"error": str(ex)})
            return

        if p == "/api/mobile/v1/people/references":
            mob = self._auth_mobile("manage_people")
            if not mob:
                return
            from .mobile_extended_service import mobile_manage_person_reference
            try:
                res = mobile_manage_person_reference(str(body.get("action", "add")), body)
                self._send_json(200, res)
            except PermissionError as pe:
                self._send_json(403, {"error": str(pe)})
            except Exception as ex:
                self._send_json(400, {"error": str(ex)})
            return

        if p == "/api/mobile/v1/people/profile/verify":
            mob = self._auth_mobile("manage_people")
            if not mob:
                return
            from .mobile_extended_service import mobile_verify_person_profile
            try:
                pid_raw = body.get("person_id")
                res = mobile_verify_person_profile(
                    str(body.get("person_name", "")),
                    person_id=int(pid_raw) if pid_raw is not None else None,
                )
                self._send_json(200, res)
            except Exception as ex:
                self._send_json(400, {"error": str(ex)})
            return

        if p == "/api/mobile/v1/reviews/bulk":
            mob = self._auth_mobile("review_ai_matches")
            if not mob:
                return
            from .mobile_extended_service import mobile_bulk_review
            try:
                res = mobile_bulk_review(str(body.get("action", "")), body)
                self._send_json(200, res)
            except Exception as ex:
                self._send_json(400, {"error": str(ex)})
            return

        if p == "/api/mobile/v1/people/subscriptions":
            mob = self._auth_mobile("manage_people")
            if not mob:
                return
            from .mobile_extended_service import set_people_subscription
            pid_raw = body.get("person_id")
            try:
                res = set_people_subscription(
                    mob["device_id"],
                    str(body.get("person_name", "")),
                    bool(body.get("auto_download", True)),
                    person_id=int(pid_raw) if pid_raw is not None else None,
                )
                self._send_json(200, res)
            except Exception as ex:
                self._send_json(400, {"error": str(ex)})
            return

        if p == "/api/mobile/v1/apk/upload":
            mob = self._auth_mobile("admin_controls")
            if not mob:
                return
            import base64 as _b64
            import tempfile as _tf
            from .mobile_extended_service import import_signed_apk
            tp = None
            try:
                raw = _b64.b64decode(body.get("apk_b64", ""))
                with _tf.NamedTemporaryFile(suffix=".apk", delete=False) as tf:
                    tf.write(raw)
                    tp = Path(tf.name)
                res = import_signed_apk(
                    tp,
                    channel=str(body.get("channel", "stable")),
                    package_name=str(body.get("package_name", "com.photostudio.gallery")),
                    version_code=int(body.get("version_code", 1)),
                    version_name=str(body.get("version_name", "1.0.0")),
                    min_sdk=int(body.get("min_sdk", 28)),
                    cert_sha256=str(body.get("cert_sha256", "")),
                    changelog=str(body.get("changelog", "")),
                    is_test_artifact=bool(body.get("is_test_artifact", False)),
                )
                self._send_json(200, res)
            except Exception as ex:
                self._send_json(400, {"error": str(ex)})
            finally:
                if tp is not None:
                    tp.unlink(missing_ok=True)
            return

        if p == "/api/mobile/v1/uploads/finalize":
            mob = self._auth_mobile("upload_media")
            if not mob:
                return
            from .mobile_sync_service import finalize_upload
            try:
                tid = str(body.get("transfer_id") or body.get("upload_id") or "").strip()
                res = finalize_upload(
                    tid,
                    mtime_epoch=body.get("mtime_epoch"),
                    expected_sha_override=str(body.get("sha256", "")),
                )
                self._send_json(200, res)
            except Exception as ex:
                self._send_json(400, {"error": str(ex)})
            return

        if p == "/api/mobile/v1/transfers/preview":
            mob = self._auth_mobile("download_media")
            if not mob:
                return
            from .mobile_sync_service import preview_pc_to_phone_transfer
            mids = body.get("media_ids")
            if isinstance(mids, list) and mids and not body.get("targets"):
                from .mobile_extended_service import _resolve_media_paths
                resolved = _resolve_media_paths([], [int(x) for x in mids])
                files = []
                total_b = 0
                for rp in resolved:
                    ap = SOURCE_DIR / rp
                    sz = ap.stat().st_size if ap.is_file() else 0
                    total_b += sz
                    files.append({"id": 0, "path": rp, "kind": "photo", "size": sz})
                self._send_json(200, {"file_count": len(files), "total_bytes": total_b, "files": files, "items": files})
                return
            res = preview_pc_to_phone_transfer(
                scope_type=str(body.get("scope_type", "albums")),
                targets=list(body.get("targets", [])),
                include_private=False,
            )
            res.setdefault("items", res.get("files", []))
            self._send_json(200, res)
            return

        if p == "/api/mobile/v1/sync/diff":
            mob = self._auth_mobile("sync_folders")
            if not mob:
                return
            from .mobile_sync_service import compute_sync_diff, list_mobile_sync_rules
            manifest = body.get("phone_manifest")
            android_contract = manifest is None and isinstance(body.get("local_items"), list)
            if android_contract:
                manifest = [
                    {
                        "rel_path": str(x.get("path", "")),
                        "sha256": str(x.get("sha256", "")),
                        "size": int(x.get("size", 0)),
                        "modified_ms": int(x.get("modified_ms", 0)),
                    }
                    for x in body.get("local_items", [])
                ]
            res = compute_sync_diff(
                mob["device_id"],
                sync_mode=str(body.get("sync_mode", "phone_to_pc")),
                pc_folder=str(body.get("pc_folder", "Mobile_Backups")),
                phone_manifest=list(manifest or []),
            )
            if android_contract:
                res['to_download'] = _android_scoped_sync_downloads(mob['device_id'], list(manifest or []))
            self._send_json(200, _adapt_android_sync_diff(res, list_mobile_sync_rules(mob['device_id'])) if android_contract else res)
            return

        if p == "/api/mobile/v1/auth/renew":
            mob = self._auth_mobile()
            if not mob:
                return
            from .mobile_sync_service import renew_mobile_token
            self._send_json(200, renew_mobile_token(mob["device_id"]))
            return

        if p == "/api/mobile/v1/auth/revoke":
            mob = self._auth_mobile()
            if not mob:
                return
            from .mobile_sync_service import revoke_mobile_device
            revoke_mobile_device(mob["device_id"])
            self._send_json(200, {"status": "revoked", "ok": True, "revoked": True})
            return

        if p == "/api/mobile/v1/sync/rules":
            mob = self._auth_mobile("sync_folders")
            if not mob:
                return
            from .mobile_sync_service import upsert_mobile_sync_rule
            try:
                res = upsert_mobile_sync_rule(
                    mob["device_id"],
                    phone_folder=str(body.get("phone_folder") or body.get("folder_path") or "DCIM/Camera"),
                    pc_dest_folder=str(body.get("pc_dest_folder", "Mobile_Backups")),
                    sync_mode=str(body.get("sync_mode") or body.get("direction") or "phone_to_pc"),
                    enabled=bool(body.get("enabled", True)),
                    rule_id=body.get("rule_id"),
                )
            except ValueError as ve:
                self._send_json(400, {"error": str(ve)})
                return
            res.setdefault("folder_path", res.get("phone_folder", "DCIM/Camera"))
            res.setdefault("direction", res.get("sync_mode", "upload_only"))
            res.setdefault("wifi_only", bool(body.get("wifi_only", True)))
            self._send_json(200, res)
            return

        if p.startswith("/api/mobile/v1/transfers/") and p.endswith("/cancel"):
            mob = self._auth_mobile("upload_media")
            if not mob:
                return
            from .mobile_sync_service import cancel_mobile_transfer
            tid = p.split("/")[-2]
            ok = cancel_mobile_transfer(mob["device_id"], tid)
            self._send_json(200, {"status": "cancelled" if ok else "not_found", "ok": ok, "transfer_id": tid})
            return

        if p == "/api/mobile/v1/media/edited":
            mob = self._auth_mobile("upload_media")
            if not mob:
                return
            import base64 as _b64
            from .mobile_extended_service import _resolve_media_paths
            from .mobile_sync_service import _collision_safe_path, safe_resolve_source_path
            orig_rel = ""
            raw = b""
            filename_hint = ""
            if is_raw_binary_post:
                fields, files = self._parse_multipart_form()
                file_tuple = files.get("file")
                if not file_tuple:
                    self._send_json(400, {"error": "Multipart file field required"})
                    return
                filename_hint, raw = file_tuple
                orig_mid_raw = fields.get("original_media_id", "").strip()
                if orig_mid_raw.isdigit():
                    rps = _resolve_media_paths([], [int(orig_mid_raw)])
                    orig_rel = rps[0] if rps else ""
                if not orig_rel:
                    safe_name = Path(fields.get("filename") or filename_hint or "edited.jpg").name
                    orig_rel = f"Mobile_Edits/{safe_name}"
            else:
                orig_rel = str(body.get("original_path", "")).strip()
                if not orig_rel and body.get("original_media_id") is not None:
                    rps = _resolve_media_paths([], [int(body["original_media_id"])])
                    orig_rel = rps[0] if rps else ""
                raw = _b64.b64decode(body.get("content_b64", ""))
            try:
                orig_abs = safe_resolve_source_path(orig_rel)
            except ValueError as ve:
                self._send_json(400, {"error": str(ve)})
                return
            edited_abs = _collision_safe_path(orig_abs.with_name(f"{orig_abs.stem}_edited{orig_abs.suffix or '.jpg'}"))
            edited_abs.parent.mkdir(parents=True, exist_ok=True)
            edited_abs.write_bytes(raw)
            edited_rel = str(edited_abs.relative_to(SOURCE_DIR)).replace("\\", "/")
            now_iso = datetime.datetime.now().isoformat(timespec="seconds")
            edited_mid = None
            with get_db() as conn:
                conn.execute(
                    "INSERT OR IGNORE INTO media(path, kind, date, size, stamp, hidden) VALUES(?, 'photo', ?, ?, ?, 0)",
                    (edited_rel, now_iso, len(raw), int(edited_abs.stat().st_mtime_ns)),
                )
                rm = conn.execute("SELECT id FROM media WHERE path = ?", (edited_rel,)).fetchone()
                if rm:
                    edited_mid = int(rm[0])
            self._send_json(200, {
                "status": "ok",
                "ok": True,
                "media_id": edited_mid,
                "path": edited_rel,
                "edited_path": edited_rel,
                "original_preserved": True,
            })
            return

        if p == "/api/mobile/v1/trash/move":
            mob = self._auth_mobile("manage_albums")
            if not mob:
                return
            from .bulk_operation_service import get_bulk_engine
            from .mobile_extended_service import _resolve_media_paths
            mids = body.get("media_ids")
            paths = _resolve_media_paths(list(body.get("paths", [])), media_ids=list(mids) if isinstance(mids, list) else None)
            op_id = get_bulk_engine().submit("trash_media", paths)
            self._send_json(200, {"status": "ok", "ok": True, "op_id": op_id, "count": len(paths), "affected": len(paths)})
            return

        if p == "/api/mobile/v1/trash/restore":
            mob = self._auth_mobile("manage_albums")
            if not mob:
                return
            from .bulk_operation_service import get_bulk_engine
            from .mobile_extended_service import _resolve_media_paths
            mids = body.get("media_ids")
            paths = _resolve_media_paths(list(body.get("paths", [])), media_ids=list(mids) if isinstance(mids, list) else None)
            op_id = get_bulk_engine().submit("restore_media", paths)
            self._send_json(200, {"status": "ok", "ok": True, "op_id": op_id, "count": len(paths), "affected": len(paths)})
            return

        if p == "/api/mobile/v1/relay/stage":
            mob = self._auth_mobile("upload_media")
            if not mob:
                return
            from .mobile_extended_service import _resolve_media_paths
            from .mobile_sync_service import stage_phone_relay
            try:
                rel_p = str(body.get("rel_path", "")).strip()
                if not rel_p and body.get("media_id") is not None:
                    rps = _resolve_media_paths([], [int(body["media_id"])])
                    rel_p = rps[0] if rps else ""
                item = stage_phone_relay(
                    mob["device_id"],
                    to_device_id=str(body.get("to_device_id") or body.get("target_device_id") or ""),
                    rel_path=rel_p,
                    note=str(body.get("note", "")),
                )
                item.setdefault("status", "staged")
                self._send_json(200, item)
            except Exception as ex:
                self._send_json(400, {"error": str(ex)})
            return

        if p == "/api/mobile/v1/workers/wol":
            mob = self._auth_mobile("admin_controls")
            if not mob:
                return
            from .mobile_sync_service import send_wol_magic_packet
            did = str(body.get("device_id") or body.get("worker_id") or "").strip()
            with get_db(readonly=True) as conn:
                row = conn.execute("SELECT mac_address, COALESCE(wol_supported, 0) FROM connected_devices WHERE device_id = ?", (did,)).fetchone()
            if not row or not row[0]:
                self._send_json(400, {"error": "Worker MAC address not configured"})
                return
            send_wol_magic_packet(str(row[0]))
            self._send_json(200, {"status": "sent", "ok": True, "device_id": did, "worker_id": did, "wol_sent": True})
            return

        if p.startswith("/api/mobile/v1/tasks/") and p.endswith("/action"):
            mob = self._auth_mobile("manage_ai_tasks")
            if not mob:
                return
            from .task_scheduler_service import get_task_scheduler
            tid = p.split("/")[-2]
            act = str(body.get("action", "")).lower()
            sched = get_task_scheduler()
            if act == "pause":
                sched.pause_task(tid)
            elif act == "resume":
                sched.resume_task(tid)
            elif act == "cancel":
                sched.cancel_task(tid)
            elif act == "retry":
                sched.retry_task(tid)
            else:
                self._send_json(400, {"error": "Unsupported task action"})
                return
            self._send_json(200, {"ok": True, "task_id": tid, "action": act, "stage": "face_scan", "state": act})
            return

        if p == "/api/mobile/v1/reviews/decide":
            mob = self._auth_mobile("review_ai_matches")
            if not mob:
                return
            from .person_ai_service import apply_review_decision
            pname = str(body.get("person_name", "")).strip()
            path = str(body.get("path", "")).strip()
            decision = str(body.get("decision", "")).strip().lower()
            if decision not in ("confirm", "confirmed", "reject", "rejected", "skip", "skipped", "undo"):
                self._send_json(400, {"error": "decision must be 'confirm', 'reject', 'skip', or 'undo'"})
                return
            fidx_raw = body.get("face_idx")
            rid_raw = body.get("review_id")
            if (not pname or not path) and rid_raw is not None:
                with get_db(readonly=True) as conn:
                    rrow = conn.execute(
                        "SELECT person_name, path, COALESCE(face_idx, 0) FROM person_scan_results WHERE rowid = ?",
                        (int(rid_raw),),
                    ).fetchone()
                if rrow:
                    pname = pname or str(rrow[0])
                    path = path or str(rrow[1])
                    if fidx_raw is None:
                        fidx_raw = int(rrow[2])
            if decision == "undo":
                if rid_raw is not None:
                    with get_db() as conn:
                        conn.execute(
                            "UPDATE person_scan_results SET match_status = 'pending_review', updated_at = ? WHERE rowid = ?",
                            (datetime.datetime.now().isoformat(timespec="seconds"), int(rid_raw)),
                        )
                    self._send_json(200, {"status": "ok", "ok": True, "review_id": int(rid_raw), "decision": "undo"})
                else:
                    self._send_json(400, {"error": "review_id required for undo"})
                return
            res = apply_review_decision(
                pname,
                path,
                decision,
                face_idx=int(fidx_raw) if fidx_raw is not None else None,
                review_id=int(rid_raw) if rid_raw is not None else None,
            )
            res.setdefault("review_id", int(rid_raw) if rid_raw is not None else 0)
            res.setdefault("decision", decision)
            self._send_json(200, res)
            return

        if p == "/api/mobile/v1/v2p/inspect":
            mob = self._auth_mobile("browse_library")
            if not mob:
                return
            from .mobile_extended_service import mobile_v2p_inspect
            try:
                self._send_json(200, mobile_v2p_inspect(body))
            except PermissionError as pe:
                self._send_json(403, {"error": str(pe)})
            except FileNotFoundError as fe:
                self._send_json(404, {"error": str(fe)})
            except Exception as ex:
                self._send_json(400, {"error": str(ex)})
            return

        if p == "/api/mobile/v1/v2p/frame_preview":
            mob = self._auth_mobile("browse_library")
            if not mob:
                return
            from .mobile_extended_service import mobile_v2p_frame_preview
            try:
                self._send_json(200, mobile_v2p_frame_preview(body))
            except PermissionError as pe:
                self._send_json(403, {"error": str(pe)})
            except FileNotFoundError as fe:
                self._send_json(404, {"error": str(fe)})
            except Exception as ex:
                self._send_json(400, {"error": str(ex)})
            return

        if p == "/api/mobile/v1/v2p/extract":
            mob = self._auth_mobile("manage_ai_tasks")
            if not mob:
                return
            from .mobile_extended_service import mobile_v2p_extract
            try:
                self._send_json(200, mobile_v2p_extract(mob["device_id"], body))
            except PermissionError as pe:
                self._send_json(403, {"error": str(pe)})
            except FileNotFoundError as fe:
                self._send_json(404, {"error": str(fe)})
            except Exception as ex:
                self._send_json(400, {"error": str(ex)})
            return

        if p.startswith("/api/mobile/v1/v2p/tasks/") and p.endswith("/cancel"):
            mob = self._auth_mobile("manage_ai_tasks")
            if not mob:
                return
            from .mobile_extended_service import mobile_v2p_cancel_task
            tid = p.split("/")[-2]
            try:
                self._send_json(200, mobile_v2p_cancel_task(tid))
            except FileNotFoundError as fe:
                self._send_json(404, {"error": str(fe)})
            except Exception as ex:
                self._send_json(400, {"error": str(ex)})
            return

        if p == "/api/v1/pair":
            ok, res = get_device_manager().pair_worker(
                code=str(body.get("code", "")),
                hw_profile=body.get("hardware", {}),
                ip_address=self.client_address[0],
                worker_version=str(body.get("worker_version", "1.0.0")),
                protocol_version=str(body.get("protocol_version", "")),
                model_version=str(body.get("model_version", "")),
            )
            self._send_json(200 if ok else 403, res)
            return

        did = self._auth_device()
        if not did:
            return

        if p == "/api/v1/heartbeat":
            auth_ok, auth_reason = get_device_manager().check_worker_authorization(did, self.client_address[0])
            directives = get_device_manager().record_heartbeat(did, body)
            directives["authorized"] = auth_ok
            directives["auth_status"] = auth_reason
            self._send_json(200, directives)
            return

        if p == "/api/v1/logs/sync":
            events = body.get("events", [])
            for ev in events[:50]:
                log_device_event(
                    did,
                    str(ev.get("event_type", "worker_log")),
                    str(ev.get("message", ""))[:400],
                    level=str(ev.get("level", "INFO")),
                    task_id=ev.get("task_id"),
                    job_id=ev.get("job_id"),
                )
            self._send_json(200, {"synced": min(50, len(events))})
            return

        if p == "/api/v1/updates/status":
            get_device_manager().record_worker_update_status(
                did,
                status=str(body.get("status", "")),
                worker_version=body.get("worker_version"),
                error=body.get("error"),
            )
            self._send_json(200, {"ok": True})
            return

        if p == "/api/v1/jobs/lease":
            auth_ok, auth_reason = get_device_manager().check_worker_authorization(did, self.client_address[0])
            if not auth_ok:
                self._send_json(403, {"job": None, "error": auth_reason})
                return
            res = self._handle_lease(did)
            self._send_json(200, res)
            return

        if p == "/api/v1/jobs/submit":
            ok, res = self._handle_submit(did, body)
            self._send_json(200 if ok else 400, res)
            return

        self._send_json(404, {"error": "Not found"})

    def _handle_desktop_post(self, body: Dict[str, Any]) -> None:
        from .desktop_bridge import (
            handle_v2p_extract,
            handle_v2p_frame_preview,
            handle_v2p_inspect,
            handle_video_trim,
            set_adaptive_perf_profile,
        )

        mob = self._auth_mobile("manage_ai_tasks")
        if not mob:
            return
        try:
            if self.path == "/api/desktop/v1/media/faces/prepare":
                from .person_ai_service import prepare_media_reference_faces
                path = str(body.get("path") or "")
                self._send_json(200, {"path": path, "faces": prepare_media_reference_faces(path)})
                return
            if self.path == "/api/desktop/v1/perf/profile":
                self._send_json(200, set_adaptive_perf_profile(body))
                return
            if self.path == "/api/desktop/v1/v2p/inspect":
                self._send_json(200, handle_v2p_inspect(body))
                return
            if self.path == "/api/desktop/v1/v2p/frame_preview":
                self._send_json(200, handle_v2p_frame_preview(body))
                return
            if self.path == "/api/desktop/v1/v2p/extract":
                self._send_json(200, handle_v2p_extract(body))
                return
            if self.path == "/api/desktop/v1/editor/video/trim":
                self._send_json(200, handle_video_trim(body))
                return
            if self.path == "/api/desktop/v1/editor/photo/save":
                from .desktop_bridge import handle_photo_save_copy
                self._send_json(200, handle_photo_save_copy(body))
                return
            if self.path == "/api/desktop/v1/workers/manage":
                from .desktop_bridge import handle_desktop_worker_manage
                self._send_json(200, handle_desktop_worker_manage(body))
                return
            if self.path == "/api/desktop/v1/mobile/manage":
                from .desktop_bridge import handle_desktop_mobile_manage
                self._send_json(200, handle_desktop_mobile_manage(body))
                return
            if self.path == "/api/desktop/v1/online_tm":
                res = _execute_online_tm_action(
                    action=str(body.get("action") or ""),
                    password=body.get("password"),
                )
                self._send_json(200 if res.get("ok") else 400, res)
                return
            if self.path == "/api/desktop/v1/mode/set":
                from .desktop_bridge import set_operating_mode
                target_mode = str(body.get("operatingMode") or body.get("mode") or "").strip().lower()
                if target_mode == "functional_test" and not bool(body.get("confirm", False)):
                    self._send_json(400, {"error": "Explicit confirm=true required to switch to Isolated Functional Test Mode"})
                    return
                res = set_operating_mode(target_mode, create_new_backup=bool(body.get("createNewBackup", True)))
                self._send_json(200, res)
                return
            if self.path == "/api/desktop/v1/mode/restore":
                from .desktop_bridge import restore_isolated_db_backup
                res = restore_isolated_db_backup(confirm=bool(body.get("confirm", False)))
                self._send_json(200, res)
                return
            if self.path == "/api/desktop/v1/reviews/decide":
                from .desktop_bridge import handle_desktop_review_decide
                self._send_json(200, handle_desktop_review_decide(body))
                return
            if self.path == "/api/desktop/v1/reviews/bulk":
                from .desktop_bridge import handle_desktop_review_bulk
                self._send_json(200, handle_desktop_review_bulk(body))
                return
            if self.path == "/api/desktop/v1/duplicates/scan":
                from .desktop_bridge import handle_desktop_duplicates_scan
                self._send_json(200, handle_desktop_duplicates_scan(body))
                return
            if self.path == "/api/desktop/v1/duplicates/ignore":
                from .desktop_bridge import handle_desktop_duplicates_ignore
                self._send_json(200, handle_desktop_duplicates_ignore(body))
                return
            if self.path == "/api/desktop/v1/media_health/scan":
                from .media_health_service import start_media_health_scan
                scope = str(body.get("scope") or "unchecked")
                limit = int(body.get("limit") or 0)
                self._send_json(200, start_media_health_scan(scope=scope, limit=limit))
                return
            if self.path == "/api/desktop/v1/media_health/cancel":
                from .media_health_service import cancel_media_health_scan
                self._send_json(200, cancel_media_health_scan())
                return
            if self.path == "/api/desktop/v1/media_health/recover":
                from .media_health_service import recover_video_safe
                rel_path = str(body.get("path") or "").strip()
                if not rel_path:
                    self._send_json(400, {"ok": False, "error": "path required"})
                    return
                self._send_json(200, recover_video_safe(rel_path))
                return
            if self.path == "/api/desktop/v1/trash/move":
                from .desktop_bridge import handle_desktop_trash_move
                self._send_json(200, handle_desktop_trash_move(body))
                return
            if self.path == "/api/desktop/v1/trash/restore":
                from .desktop_bridge import handle_desktop_trash_restore
                self._send_json(200, handle_desktop_trash_restore(body))
                return
            if self.path == "/api/desktop/v1/ui_prefs":
                from .desktop_bridge import handle_desktop_ui_prefs_set
                self._send_json(200, handle_desktop_ui_prefs_set(body))
                return
            if self.path == "/api/desktop/v1/tasks/scan":
                from .desktop_bridge import handle_desktop_start_scan
                self._send_json(200, handle_desktop_start_scan(body))
                return
            if self.path == "/api/desktop/v1/tasks/scan_estimate":
                from .desktop_bridge import handle_desktop_scan_estimate
                self._send_json(200, handle_desktop_scan_estimate(body))
                return
            if self.path.startswith("/api/desktop/v1/tasks/") and self.path.endswith("/action"):
                from .desktop_bridge import handle_desktop_task_action
                tid = self.path.split("/")[-2]
                self._send_json(200, handle_desktop_task_action(tid, body))
                return
            if self.path == "/api/desktop/v1/favourites/toggle":
                from .desktop_bridge import handle_desktop_toggle_favourite
                self._send_json(200, handle_desktop_toggle_favourite(body))
                return
            if self.path == "/api/desktop/v1/albums/manage":
                from .desktop_bridge import handle_desktop_album_manage
                self._send_json(200, handle_desktop_album_manage(body))
                return
            if self.path == "/api/desktop/v1/people/manage":
                from .desktop_bridge import handle_desktop_people_manage
                self._send_json(200, handle_desktop_people_manage(body))
                return
            if self.path == "/api/desktop/v1/people/groups":
                from .desktop_bridge import handle_desktop_people_groups_manage
                self._send_json(200, handle_desktop_people_groups_manage(body))
                return
            if self.path == "/api/desktop/v1/mobile/sync":
                from .desktop_bridge import handle_desktop_mobile_sync
                self._send_json(200, handle_desktop_mobile_sync(body))
                return
            if self.path == "/api/desktop/v1/sorting/drafts":
                from ..core.config import is_safe_preview_mode
                if is_safe_preview_mode():
                    self._send_json(403, {"error": "Mode A (Read-Only Safe Preview): sorting drafts mutation disabled."})
                    return
                drafts = body.get("sortingDrafts") or {}
                with get_db() as conn:
                    conn.execute("DELETE FROM sorting_drafts")
                    for p_str, person_name in drafts.items():
                        conn.execute(
                            "INSERT OR REPLACE INTO sorting_drafts(path, name) VALUES(?, ?)",
                            (str(p_str), str(person_name)),
                        )
                self._send_json(200, {"ok": True, "count": len(drafts)})
                return
            self._send_json(404, {"error": f"Unknown desktop route: {self.path}"})
        except PermissionError as exc:
            self._send_json(403, {"error": str(exc)})
        except FileNotFoundError as exc:
            self._send_json(404, {"error": str(exc)})
        except ValueError as exc:
            self._send_json(400, {"error": str(exc)})
        except Exception as exc:
            self._send_json(500, {"error": str(exc)})

    @staticmethod
    def _handle_lease(device_id: str) -> Dict[str, Any]:
        settings = Settings.load()
        now = datetime.datetime.now()
        now_iso = now.isoformat(timespec="seconds")
        lease_exp = (now + datetime.timedelta(seconds=120)).isoformat(timespec="seconds")

        with get_db() as conn:
            dev_row = conn.execute(
                "SELECT paused, enabled, revoked FROM connected_devices WHERE device_id = ?",
                (device_id,),
            ).fetchone()
            if not dev_row or int(dev_row[0]) != 0 or int(dev_row[1]) != 1 or int(dev_row[2]) != 0:
                return {"job": None}

            row = conn.execute(
                "SELECT job_id, task_id, person_name, media_paths_json FROM distributed_jobs "
                "WHERE status = 'Queued' AND (assigned_device_id IS NULL OR assigned_device_id = ?) "
                "ORDER BY batch_index ASC LIMIT 1",
                (device_id,),
            ).fetchone()
        if not row:
            try:
                from .distributed_scheduler_service import run_allocator_tick
                run_allocator_tick()
                with get_db(readonly=True) as conn:
                    row = conn.execute(
                        "SELECT job_id, task_id, person_name, media_paths_json FROM distributed_jobs "
                        "WHERE status = 'Queued' AND (assigned_device_id IS NULL OR assigned_device_id = ?) "
                        "ORDER BY batch_index ASC LIMIT 1",
                        (device_id,),
                    ).fetchone()
            except Exception:
                row = None
        if not row:
            return {"job": None}

        with get_db() as conn:

            job_id, task_id, person_name, paths_json = row
            rel_paths: List[str] = json.loads(paths_json)

            # Enforce Private Album restriction: never send hidden/private items to remote workers
            safe_items = []
            for rp in rel_paths:
                # Prevent path traversal
                if ".." in rp or rp.startswith("/"):
                    continue
                m_row = conn.execute(
                    "SELECT id, kind, hidden FROM media WHERE path = ?", (rp,)
                ).fetchone()
                if not m_row or (settings.restrict_private_to_local and int(m_row[2] or 0) != 0):
                    continue
                if m_row[1] == "photo":
                    b64 = _encode_resized_jpeg_b64(SOURCE_DIR / rp)
                    if b64:
                        safe_items.append({"media_id": int(m_row[0]), "rel_path": rp, "kind": "photo", "jpeg_b64": b64})

            if not safe_items:
                return {"job": None}

            cur = conn.execute(
                "UPDATE distributed_jobs SET status = 'Leased', assigned_device_id = ?, "
                "total_items = ?, lease_expires_at = ?, updated_at = ? WHERE job_id = ? AND status = 'Queued'",
                (device_id, len(safe_items), lease_exp, now_iso, job_id),
            )
            if cur.rowcount != 1:
                return {"job": None}
        return {
            "job": {
                "job_id": job_id,
                "task_id": task_id,
                "person_name": person_name,
                "model_version": AI_MODEL_VERSION,
                "items": safe_items,
            }
        }

    @staticmethod
    def _validate_worker_face(
        face: Any,
        rel_path: str,
        seen_face_indices: set[int],
        img_w: Optional[int],
        img_h: Optional[int],
    ) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
        """Validate a single worker-submitted face object and SFace 128-d float32 embedding."""
        if not isinstance(face, dict):
            return None, f"Malformed face object for {rel_path}"

        raw_idx = face.get("face_idx")
        if isinstance(raw_idx, bool) or not isinstance(raw_idx, int) or raw_idx < 0:
            return None, f"Invalid face_idx for {rel_path}: {raw_idx!r}"
        if raw_idx in seen_face_indices:
            return None, f"Duplicate face_idx {raw_idx} for {rel_path}"
        seen_face_indices.add(raw_idx)

        coords: Dict[str, int] = {}
        for cname in ("x", "y", "w", "h"):
            val = face.get(cname)
            if isinstance(val, bool) or not isinstance(val, int):
                return None, f"Invalid coordinate {cname} for {rel_path}: {val!r}"
            coords[cname] = val
        if coords["x"] < 0 or coords["y"] < 0 or coords["w"] <= 0 or coords["h"] <= 0:
            return None, f"Out-of-range bounding box for {rel_path}: {coords}"
        if coords["w"] > 32768 or coords["h"] > 32768:
            return None, f"Oversized bounding box for {rel_path}: {coords}"
        if img_w is not None and (coords["x"] + coords["w"] > img_w):
            return None, f"Bounding box exceeds image_width for {rel_path}"
        if img_h is not None and (coords["y"] + coords["h"] > img_h):
            return None, f"Bounding box exceeds image_height for {rel_path}"

        try:
            det_score = float(face.get("det_score"))
        except (TypeError, ValueError):
            return None, f"Invalid det_score for {rel_path}"
        if not math.isfinite(det_score) or det_score < 0.0 or det_score > 1.0:
            return None, f"Out-of-range det_score for {rel_path}: {det_score!r}"

        raw_q = face.get("quality_score", 0.7)
        try:
            quality_score = float(raw_q)
        except (TypeError, ValueError):
            return None, f"Invalid quality_score for {rel_path}"
        if not math.isfinite(quality_score) or quality_score < 0.0 or quality_score > 1.0:
            return None, f"Out-of-range quality_score for {rel_path}: {quality_score!r}"

        emb_b64 = face.get("embedding_b64")
        if not isinstance(emb_b64, str) or not emb_b64.strip():
            return None, f"Missing embedding_b64 for {rel_path}"
        if len(emb_b64) > 1024:
            return None, f"Oversized embedding_b64 payload for {rel_path}"
        try:
            emb_bytes = base64.b64decode(emb_b64.strip(), validate=True)
        except Exception:
            return None, f"Invalid base64 encoding in embedding_b64 for {rel_path}"
        if len(emb_bytes) != 512:
            return None, f"Invalid SFace embedding byte length for {rel_path}: expected 512, got {len(emb_bytes)}"

        vec = np.frombuffer(emb_bytes, dtype="<f4")
        if vec.shape != (128,) or not bool(np.all(np.isfinite(vec))):
            return None, f"Non-finite or invalid SFace embedding vector for {rel_path}"
        norm = float(np.linalg.norm(vec))
        if norm <= 1e-6 or not (0.98 <= norm <= 1.02):
            return None, f"Invalid unnormalized or zero-norm SFace embedding for {rel_path}: norm={norm:.6f}"

        return {
            "face_idx": raw_idx,
            "x": coords["x"],
            "y": coords["y"],
            "w": coords["w"],
            "h": coords["h"],
            "det_score": det_score,
            "quality_ok": 1 if bool(face.get("quality_ok", True)) else 0,
            "embedding": emb_bytes,
            "quality_score": quality_score,
            "orientation": str(face.get("orientation", "front"))[:32],
        }, None

    @staticmethod
    def _handle_submit(device_id: str, body: Dict[str, Any]) -> Tuple[bool, Dict[str, Any]]:
        job_id = str(body.get("job_id", "")).strip()
        model_ver = str(body.get("model_version", ""))
        if model_ver != AI_MODEL_VERSION:
            return False, {"error": f"Model mismatch: {model_ver}"}

        results = body.get("results")
        if not isinstance(results, list):
            return False, {"error": "results must be a list"}
        if len(results) > 2000:
            return False, {"error": "Oversized submission batch (> 2000 items)"}

        now_dt = datetime.datetime.now()
        now_iso = now_dt.isoformat(timespec="seconds")

        with get_db() as conn:
            dev_row = conn.execute(
                "SELECT enabled, revoked FROM connected_devices WHERE device_id = ?",
                (device_id,),
            ).fetchone()
            if not dev_row or int(dev_row[0] or 0) != 1 or int(dev_row[1] or 0) != 0:
                return False, {"error": "Worker is disabled or revoked"}

            job = conn.execute(
                "SELECT task_id, person_name, assigned_device_id, acknowledged, status, "
                "media_paths_json, lease_expires_at, total_items "
                "FROM distributed_jobs WHERE job_id = ?",
                (job_id,),
            ).fetchone()
            if not job:
                return False, {"error": "Unknown job_id"}
            task_id, person_name, assigned_did, ack, job_status, paths_json, lease_exp, total_items = job
            if int(ack or 0) == 1:
                return True, {"acknowledged": True, "duplicate": True, "committed": 0}
            if job_status != "Leased":
                return False, {"error": f"Job is not leased (status={job_status})"}
            if not assigned_did or assigned_did != device_id:
                return False, {"error": "Stale result from migrated/previous worker rejected"}
            req_task_id = body.get("task_id")
            if req_task_id is not None and str(req_task_id).strip() and str(req_task_id).strip() != str(task_id or ""):
                return False, {"error": f"Task ownership mismatch: {req_task_id!r} != {task_id!r}"}
            if not lease_exp or not str(lease_exp).strip():
                return False, {"error": "Missing or invalid job lease expiration"}
            try:
                exp_str = str(lease_exp).strip()
                if exp_str.endswith("Z"):
                    exp_str = exp_str[:-1] + "+00:00"
                exp_dt = datetime.datetime.fromisoformat(exp_str)
                cmp_now = datetime.datetime.now(exp_dt.tzinfo) if exp_dt.tzinfo is not None else now_dt
                if exp_dt < cmp_now:
                    return False, {"error": "Job lease expired"}
            except (TypeError, ValueError):
                return False, {"error": f"Malformed job lease expiration: {lease_exp!r}"}

            try:
                expected_paths = json.loads(paths_json or "[]")
            except Exception:
                expected_paths = []
            if not isinstance(expected_paths, list):
                expected_paths = []
            expected_set = {str(p).strip() for p in expected_paths if str(p).strip()}

            if expected_set and len(results) == 0:
                return False, {"error": "Empty results submitted for non-empty leased job"}

            # Validate every submitted item before mutating any rows
            validated_items: List[Tuple[int, str, List[Dict[str, Any]]]] = []
            seen_paths = set()
            for item in results:
                if not isinstance(item, dict):
                    return False, {"error": "Malformed result item"}
                rel_path = str(item.get("rel_path", "")).strip()
                if not rel_path or ".." in rel_path or rel_path.startswith("/"):
                    return False, {"error": f"Invalid rel_path in submission: {rel_path!r}"}
                if rel_path not in expected_set:
                    return False, {"error": f"Out-of-lease rel_path rejected: {rel_path}"}
                if rel_path in seen_paths:
                    return False, {"error": f"Duplicate rel_path in submission: {rel_path}"}
                seen_paths.add(rel_path)

                m_row = conn.execute(
                    "SELECT COALESCE(id, rowid), width, height FROM media WHERE path = ?",
                    (rel_path,),
                ).fetchone()
                if not m_row:
                    return False, {"error": f"Unknown media path in submission: {rel_path}"}
                db_media_id = int(m_row[0])
                db_w = int(m_row[1]) if m_row[1] is not None and int(m_row[1]) > 0 else None
                db_h = int(m_row[2]) if m_row[2] is not None and int(m_row[2]) > 0 else None
                raw_mid = item.get("media_id")
                if raw_mid is not None and str(raw_mid).strip() != "":
                    try:
                        req_mid = int(raw_mid)
                    except (TypeError, ValueError):
                        return False, {"error": f"Invalid media_id for {rel_path}"}
                    if req_mid != 0 and req_mid != db_media_id:
                        return False, {"error": f"Mismatched media_id for {rel_path}: {req_mid} != {db_media_id}"}

                faces = item.get("faces", [])
                if not isinstance(faces, list):
                    return False, {"error": f"faces must be a list for {rel_path}"}
                if len(faces) > 128:
                    return False, {"error": f"Too many faces (> 128) for {rel_path}"}
                img_w = item.get("image_width")
                img_h = item.get("image_height")
                if img_w is not None and (isinstance(img_w, bool) or not isinstance(img_w, int) or img_w <= 0):
                    return False, {"error": f"Invalid image_width for {rel_path}"}
                if img_h is not None and (isinstance(img_h, bool) or not isinstance(img_h, int) or img_h <= 0):
                    return False, {"error": f"Invalid image_height for {rel_path}"}
                if db_w is not None and img_w is not None and img_w != db_w:
                    return False, {"error": f"Worker image_width ({img_w}) mismatches authoritative media width ({db_w}) for {rel_path}"}
                if db_h is not None and img_h is not None and img_h != db_h:
                    return False, {"error": f"Worker image_height ({img_h}) mismatches authoritative media height ({db_h}) for {rel_path}"}
                auth_w = db_w
                auth_h = db_h
                if (auth_w is None or auth_h is None) and faces:
                    src_root = SOURCE_DIR.resolve()
                    media_file = (src_root / rel_path).resolve()
                    if media_file.is_relative_to(src_root) and media_file.is_file():
                        try:
                            from PIL import Image as _PILImage
                            with _PILImage.open(media_file) as _im:
                                fw, fh = _im.size
                                if fw > 0 and fh > 0:
                                    auth_w, auth_h = int(fw), int(fh)
                        except Exception:
                            pass
                    if auth_w is None or auth_h is None:
                        return False, {"error": f"Missing authoritative media dimensions for {rel_path}"}
                    if img_w is not None and img_w != auth_w:
                        return False, {"error": f"Worker image_width ({img_w}) mismatches authoritative media width ({auth_w}) for {rel_path}"}
                    if img_h is not None and img_h != auth_h:
                        return False, {"error": f"Worker image_height ({img_h}) mismatches authoritative media height ({auth_h}) for {rel_path}"}
                seen_face_indices: set[int] = set()
                validated_faces: List[Dict[str, Any]] = []
                for face_obj in faces:
                    vface, ferr = _ControllerHandler._validate_worker_face(
                        face_obj, rel_path, seen_face_indices, auth_w, auth_h
                    )
                    if ferr or vface is None:
                        return False, {"error": ferr or f"Invalid face entry for {rel_path}"}
                    validated_faces.append(vface)
                validated_items.append((db_media_id, rel_path, validated_faces))

            required_count = int(total_items or 0) if int(total_items or 0) > 0 else len(expected_set)
            if len(seen_paths) < required_count:
                return False, {
                    "error": f"Incomplete job submission: received {len(seen_paths)} of {required_count} expected items"
                }

            committed = 0
            for db_media_id, rel_path, faces in validated_items:
                conn.execute("DELETE FROM face_embeddings WHERE path = ?", (rel_path,))
                for f in faces:
                    conn.execute(
                        "INSERT OR REPLACE INTO face_embeddings"
                        "(media_id, path, face_idx, x, y, w, h, det_score, quality_ok, embedding, "
                        "quality_score, orientation, model_version) "
                        "VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        (
                            db_media_id, rel_path, f["face_idx"],
                            f["x"], f["y"], f["w"], f["h"],
                            f["det_score"], f["quality_ok"],
                            f["embedding"], f["quality_score"],
                            f["orientation"], AI_MODEL_VERSION,
                        ),
                    )
                committed += 1

            conn.execute(
                "UPDATE distributed_jobs SET status = 'Completed', acknowledged = 1, "
                "completed_items = ?, updated_at = ? WHERE job_id = ?",
                (committed, now_iso, job_id),
            )
            conn.execute(
                "UPDATE ai_tasks SET completed_work = COALESCE(completed_work, 0) + ? WHERE task_id = ?",
                (committed, task_id),
            )
            conn.execute(
                "UPDATE connected_devices SET last_submit_at = ? WHERE device_id = ?",
                (now_iso, device_id),
            )
        log_device_event(device_id, "job_committed", f"Committed {committed} items for {person_name}", task_id=task_id, job_id=job_id)
        try:
            from .distributed_scheduler_service import finalize_distributed_task_if_complete, run_allocator_tick
            if finalize_distributed_task_if_complete(task_id):
                run_allocator_tick()
        except Exception:
            pass
        return True, {"acknowledged": True, "committed": committed}


class _NonBlockingTLSServer(ThreadingHTTPServer):
    """Bounded worker-pool HTTPS server preventing thread/malloc-arena bloat under bursts."""

    request_queue_size = 64
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, server_address, RequestHandlerClass, ssl_ctx: ssl.SSLContext):
        from concurrent.futures import ThreadPoolExecutor
        self._ssl_ctx = ssl_ctx
        self._pool = ThreadPoolExecutor(max_workers=12, thread_name_prefix="ps_http")
        super().__init__(server_address, RequestHandlerClass)

    def process_request(self, request, client_address):
        try:
            self._pool.submit(self.process_request_thread, request, client_address)
        except Exception:
            try:
                request.close()
            except Exception:
                pass

    def server_close(self):
        try:
            self._pool.shutdown(wait=False, cancel_futures=True)
        except Exception:
            pass
        super().server_close()

    def handle_error(self, request, client_address) -> None:
        import sys
        _, exc, _ = sys.exc_info()
        if isinstance(exc, (BrokenPipeError, ConnectionResetError, TimeoutError, ssl.SSLError)):
            return
        super().handle_error(request, client_address)

    def process_request_thread(self, request, client_address):
        try:
            request.settimeout(15.0)
            tls_sock = self._ssl_ctx.wrap_socket(request, server_side=True)
            super().process_request_thread(tls_sock, client_address)
        except (ssl.SSLError, BrokenPipeError, ConnectionResetError, TimeoutError, OSError):
            try:
                request.close()
            except Exception:
                pass


class _DiscoveryResponder:
    """Optional LAN UDP broadcast responder (port 8766) for controller discovery."""

    def __init__(self, get_port_fn, cert_sha256: str):
        self._get_port = get_port_fn
        self._cert_sha256 = cert_sha256
        self._stop = threading.Event()
        self._sock: Optional[socket.socket] = None
        self._thread: Optional[threading.Thread] = None

    def start(self):
        if self._thread is not None:
            return
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind(("0.0.0.0", 8766))
            sock.settimeout(1.0)
            self._sock = sock
            self._stop.clear()
            self._thread = threading.Thread(target=self._loop, daemon=True)
            self._thread.start()
        except Exception:
            self._sock = None

    def _loop(self):
        import platform
        from .device_manager_service import get_local_lan_ips
        while not self._stop.is_set() and self._sock is not None:
            try:
                data, addr = self._sock.recvfrom(1024)
                if data.strip() == b"PHOTOSTUDIO_DISCOVER_V1":
                    ips = get_local_lan_ips()
                    resp = json.dumps({
                        "name": platform.node() or "PhotoStudio-Controller",
                        "ip": ips[0] if ips else "127.0.0.1",
                        "port": self._get_port(),
                        "version": BUILD_VERSION,
                        "protocol": PROTOCOL_VERSION,
                        "cert_sha256": self._cert_sha256,
                    }).encode("utf-8")
                    self._sock.sendto(resp, addr)
            except socket.timeout:
                continue
            except Exception:
                break

    def stop(self):
        self._stop.set()
        if self._sock is not None:
            try:
                self._sock.close()
            except Exception:
                pass
            self._sock = None
        self._thread = None


class ControllerServer:
    """Thread-safe HTTPS Controller Server (optional, standalone-first)."""

    def __init__(self):
        self._server: Optional[ThreadingHTTPServer] = None
        self._thread: Optional[threading.Thread] = None
        self._discovery: Optional[_DiscoveryResponder] = None
        self._running = False
        self._port = Settings.load().controller_port
        self._control_token = ""
        self._mode = "desktop"

    def is_running(self) -> bool:
        return self._running

    def port(self) -> int:
        return self._port

    def control_token(self) -> str:
        return self._control_token

    def set_mode(self, mode: str) -> None:
        self._mode = mode

    def mode(self) -> str:
        return self._mode

    def start(self, host: str = "0.0.0.0", port: Optional[int] = None) -> int:
        if self._running and self._server is not None:
            return self._port
        settings = Settings.load()
        bind_port = port if port is not None else settings.controller_port
        cert_path, key_path = _ensure_tls_certs()

        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(certfile=str(cert_path), keyfile=str(key_path))
        httpd = _NonBlockingTLSServer((host, bind_port), _ControllerHandler, ctx)

        cert_fp = ""
        try:
            from cryptography import x509
            from cryptography.hazmat.primitives import hashes
            cert_fp = x509.load_pem_x509_certificate(cert_path.read_bytes()).fingerprint(hashes.SHA256()).hex()
        except Exception:
            pass

        import secrets
        self._port = httpd.server_address[1]
        self._control_token = secrets.token_hex(24)
        self._server = httpd
        self._running = True
        self._thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        self._thread.start()

        self._discovery = _DiscoveryResponder(self.port, cert_fp)
        self._discovery.start()
        cert_sha256 = ""
        try:
            cert_path, _ = _ensure_tls_certs()
            from cryptography import x509 as _x509
            from cryptography.hazmat.primitives import serialization as _ser
            c_obj = _x509.load_pem_x509_certificate(cert_path.read_bytes())
            cert_sha256 = hashlib.sha256(c_obj.public_bytes(_ser.Encoding.DER)).hexdigest().lower()
        except Exception:
            pass
        _write_controller_control_file(self._port, self._control_token, self._mode, cert_sha256=cert_sha256)
        self._alloc_stop = threading.Event()
        self._alloc_thread = threading.Thread(target=self._allocator_loop, daemon=True, name="dist-allocator")
        self._alloc_thread.start()
        try:
            if settings.online_tm_enabled and getattr(settings, "online_tm_persistent", True):
                from .online_task_server import get_online_task_server, has_online_tm_password
                if has_online_tm_password():
                    get_online_task_server().start()
        except Exception:
            pass
        return self._port

    def _allocator_loop(self) -> None:
        while not self._alloc_stop.wait(3.0):
            if not self._running:
                break
            try:
                from .distributed_scheduler_service import run_allocator_tick
                from .task_scheduler_service import get_task_scheduler
                run_allocator_tick(start_local_fn=get_task_scheduler().start_queue)
            except Exception:
                pass

    def stop(self) -> None:
        if hasattr(self, "_alloc_stop"):
            self._alloc_stop.set()
        try:
            from .online_task_server import get_online_task_server
            get_online_task_server().stop()
        except Exception:
            pass
        try:
            from .mobile_sync_service import shutdown_last_seen_worker
            shutdown_last_seen_worker(wait=True, timeout=2.0)
        except Exception:
            pass
        if self._discovery is not None:
            self._discovery.stop()
            self._discovery = None
        if self._server is not None:
            try:
                self._server.shutdown()
                self._server.server_close()
            except Exception:
                pass
            self._server = None
        self._running = False
        _remove_controller_control_file()


_ctrl_server: Optional[ControllerServer] = None
_ctrl_lock_fh: Optional[Any] = None


def acquire_controller_lock() -> bool:
    """Acquire non-blocking exclusive lock so only one authoritative controller instance runs."""
    global _ctrl_lock_fh
    if _ctrl_lock_fh is not None:
        return True
    try:
        import fcntl
        from ..core.config import APP_DIR
        APP_DIR.mkdir(parents=True, exist_ok=True)
        fh = open(APP_DIR / "controller.lock", "a+", encoding="utf-8")
        fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        fh.seek(0)
        fh.truncate()
        fh.write(f"{os.getpid()}\n")
        fh.flush()
        _ctrl_lock_fh = fh
        return True
    except Exception:
        return False


def release_controller_lock() -> None:
    global _ctrl_lock_fh
    if _ctrl_lock_fh is not None:
        try:
            import fcntl
            fcntl.flock(_ctrl_lock_fh.fileno(), fcntl.LOCK_UN)
            _ctrl_lock_fh.close()
        except Exception:
            pass
        _ctrl_lock_fh = None


def get_controller_server() -> ControllerServer:
    global _ctrl_server
    if _ctrl_server is None:
        _ctrl_server = ControllerServer()
    return _ctrl_server


def _control_file_path() -> Path:
    from ..core.config import APP_DIR
    return APP_DIR / "controller_control.json"


def _write_controller_control_file(port: int, token: str, mode: str, cert_sha256: str = "") -> None:
    p = _control_file_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    if p.is_symlink():
        raise PermissionError(f"Refusing to write controller control file through symlink: {p}")
    payload = json.dumps({
        "pid": os.getpid(),
        "port": int(port),
        "control_token": token,
        "mode": mode,
        "cert_sha256": cert_sha256,
        "started_at": datetime.datetime.now().isoformat(timespec="seconds"),
    })
    tmp_path = p.parent / f".controller_control_{os.getpid()}_{uuid.uuid4().hex[:8]}.tmp"
    fd = os.open(str(tmp_path), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(payload)
        os.chmod(tmp_path, 0o600)
        os.replace(tmp_path, p)
    except Exception:
        try:
            tmp_path.unlink(missing_ok=True)
        except Exception:
            pass
        raise


def _remove_controller_control_file() -> None:
    try:
        p = _control_file_path()
        if p.is_file():
            data = json.loads(p.read_text(encoding="utf-8"))
            if int(data.get("pid", 0)) == os.getpid():
                p.unlink(missing_ok=True)
    except Exception:
        pass


def _build_inprocess_controller_status() -> Dict[str, Any]:
    from .online_task_server import get_online_task_server, has_online_tm_password
    from .task_scheduler_service import get_task_scheduler
    ctrl = get_controller_server()
    ots = get_online_task_server()
    sched = get_task_scheduler()
    s = Settings.load()
    return {
        "running": ctrl.is_running(),
        "pid": os.getpid(),
        "mode": ctrl.mode(),
        "port": ctrl.port(),
        "online_tm_enabled": bool(s.online_tm_enabled),
        "online_tm_persistent": bool(getattr(s, "online_tm_persistent", True)),
        "online_tm_running": ots.is_running(),
        "online_tm_port": ots.port(),
        "online_tm_error": ots.last_error(),
        "online_tm_started_at": ots.last_started_at(),
        "online_tm_sessions": ots.active_session_count(),
        "online_tm_has_password": has_online_tm_password(),
        "cert_status": ots.get_cert_status(),
        "active_workers": sched.get_active_worker_count(),
    }


def _execute_online_tm_action(action: str, password: Optional[str] = None) -> Dict[str, Any]:
    from .online_task_server import get_online_task_server, has_online_tm_password, set_online_tm_password
    ots = get_online_task_server()
    if password and len(password) >= 6:
        set_online_tm_password(password)
    s = Settings.load()
    try:
        if action in ("enable", "start"):
            if not has_online_tm_password():
                return {"ok": False, "error": "Access password not set (minimum 6 characters required)."}
            s.online_tm_enabled = True
            s.save()
            port = ots.start()
            return {"ok": True, "running": True, "port": port, "status": _build_inprocess_controller_status()}
        elif action in ("disable", "stop"):
            if action == "disable":
                s.online_tm_enabled = False
                s.save()
            ots.stop()
            return {"ok": True, "running": False, "status": _build_inprocess_controller_status()}
        elif action == "restart":
            ots.stop()
            if not has_online_tm_password():
                return {"ok": False, "error": "Access password not set (minimum 6 characters required)."}
            s.online_tm_enabled = True
            s.save()
            port = ots.start()
            return {"ok": True, "running": True, "port": port, "status": _build_inprocess_controller_status()}
        elif action == "revoke_sessions":
            cnt = ots.revoke_all_sessions()
            return {"ok": True, "revoked": cnt, "status": _build_inprocess_controller_status()}
        elif action in ("persistent_on", "persistent_off"):
            s.online_tm_persistent = (action == "persistent_on")
            s.save()
            return {"ok": True, "persistent": s.online_tm_persistent, "status": _build_inprocess_controller_status()}
        return {"ok": False, "error": f"Unknown action: {action}"}
    except Exception as exc:
        return {"ok": False, "error": str(exc), "status": _build_inprocess_controller_status()}


def _query_remote_controller(path: str, payload: Optional[Dict[str, Any]] = None) -> Optional[Dict[str, Any]]:
    p = _control_file_path()
    if not p.is_file() or p.is_symlink():
        return None
    try:
        info = json.loads(p.read_text(encoding="utf-8"))
        pid = int(info.get("pid", 0))
        if pid <= 0:
            return None
        os.kill(pid, 0)
        port = int(info.get("port", 0))
        tok = str(info.get("control_token", ""))
        pin = str(info.get("cert_sha256", "")).strip().lower()
        if not pin:
            cert_path = _cfg.CONFIG_DIR / "certs" / "controller_cert.pem"
            if cert_path.is_file():
                from cryptography import x509 as _x509
                from cryptography.hazmat.primitives import serialization as _ser
                c_obj = _x509.load_pem_x509_certificate(cert_path.read_bytes())
                pin = hashlib.sha256(c_obj.public_bytes(_ser.Encoding.DER)).hexdigest().lower()
        if port <= 0 or not tok or not pin:
            return None

        import http.client as _hc
        import urllib.error as _ue
        import urllib.request as _ur

        ssl_ctx = ssl.create_default_context()
        ssl_ctx.check_hostname = False
        ssl_ctx.verify_mode = ssl.CERT_NONE

        class _LocalNoRedirect(_ur.HTTPRedirectHandler):
            def _reject(self, req, fp, code, headers):
                raise _ue.HTTPError(req.full_url, code, "Redirect rejected for local controller IPC", headers, fp)

            def redirect_request(self, req, fp, code, msg, headers, newurl):
                return self._reject(req, fp, code, headers)

            def http_error_302(self, req, fp, code, msg, headers):
                return self._reject(req, fp, code, headers)

            http_error_301 = http_error_302
            http_error_303 = http_error_302
            http_error_307 = http_error_302
            http_error_308 = http_error_302

        class _LocalNoHTTP(_ur.HTTPHandler):
            def http_open(self, req):
                raise _ue.URLError("Plaintext HTTP disallowed for local controller IPC")

        class _PinnedLocalConn(_hc.HTTPSConnection):
            def connect(conn_self) -> None:
                super().connect()
                der = conn_self.sock.getpeercert(binary_form=True) if conn_self.sock else None
                if not der:
                    conn_self.close()
                    raise ssl.SSLError("Local controller presented no TLS certificate")
                fp = hashlib.sha256(der).hexdigest().lower()
                if fp != pin:
                    conn_self.close()
                    raise ssl.SSLError(f"Local controller TLS pin mismatch: {fp[:12]} != {pin[:12]}")

        class _PinnedLocalHTTPS(_ur.HTTPSHandler):
            def https_open(self, req):
                return self.do_open(lambda host, **kw: _PinnedLocalConn(host, context=ssl_ctx, **kw), req)

        opener = _ur.build_opener(_LocalNoRedirect(), _LocalNoHTTP(), _PinnedLocalHTTPS(context=ssl_ctx))
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        req = _ur.Request(
            f"https://127.0.0.1:{port}{path}",
            data=data,
            headers={"X-PhotoStudio-Control": tok, "Content-Type": "application/json"},
            method="POST" if payload is not None else "GET",
        )
        with opener.open(req, timeout=3) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception:
        return None


def get_authoritative_controller_status() -> Dict[str, Any]:
    """Return authoritative controller & Online Task Manager status across desktop or background service."""
    if get_controller_server().is_running():
        return _build_inprocess_controller_status()
    remote = _query_remote_controller("/api/v1/local/status")
    if remote is not None:
        return remote
    from .online_task_server import get_online_task_server, has_online_tm_password
    ots = get_online_task_server()
    s = Settings.load()
    return {
        "running": False,
        "pid": None,
        "mode": "none",
        "port": s.controller_port,
        "online_tm_enabled": bool(s.online_tm_enabled),
        "online_tm_persistent": bool(getattr(s, "online_tm_persistent", True)),
        "online_tm_running": ots.is_running(),
        "online_tm_port": ots.port(),
        "online_tm_error": ots.last_error(),
        "online_tm_started_at": ots.last_started_at(),
        "online_tm_sessions": ots.active_session_count(),
        "online_tm_has_password": has_online_tm_password(),
        "cert_status": ots.get_cert_status(),
        "active_workers": 0,
    }


def control_online_task_manager(action: str, password: Optional[str] = None) -> Dict[str, Any]:
    """Enable, disable, start, stop, restart, or revoke sessions on the authoritative Online Task Manager."""
    if get_controller_server().is_running():
        return _execute_online_tm_action(action, password)
    remote = _query_remote_controller("/api/v1/local/online_tm", {"action": action, "password": password})
    if remote is not None:
        return remote
    p = _control_file_path()
    if p.is_file():
        try:
            pid = int(json.loads(p.read_text(encoding="utf-8")).get("pid", 0))
            if pid > 0:
                os.kill(pid, 0)
                return {"ok": False, "error": "Authoritative background controller is running but unreachable or timed out."}
        except Exception:
            pass
    return _execute_online_tm_action(action, password)


def main() -> int:
    import argparse
    import signal
    import time
    from ..core.database import init_db

    parser = argparse.ArgumentParser(description="PhotoStudio V9 Authoritative HTTPS Controller Server")
    parser.add_argument("--host", default=None, help="Bind host (default from Settings / PHOTOSTUDIO_CONTROLLER_HOST)")
    parser.add_argument("--port", type=int, default=None, help="HTTPS port (default from Settings / PHOTOSTUDIO_CONTROLLER_PORT)")
    parser.add_argument("--isolated", action="store_true", help="Use isolated V9 data dir and port 8767/8772")
    args = parser.parse_args()

    if args.isolated:
        os.environ.setdefault("PHOTOSTUDIO_DATA_DIR", str(Path.home() / ".local/share/photostudio-v9-isolated"))
        os.environ.setdefault("PHOTOSTUDIO_CONTROLLER_PORT", "8767")
        os.environ.setdefault("PHOTOSTUDIO_ONLINE_TM_PORT", "8772")

    if not acquire_controller_lock():
        print("Another authoritative PhotoStudio Controller is already running.", flush=True)
        return 0

    init_db()
    try:
        from ..core.database import ensure_performance_indexes
        ensure_performance_indexes()
    except Exception:
        pass
    get_device_manager().ensure_local_device()
    settings = Settings.load()
    bind_host = args.host or settings.controller_bind_host
    bind_port = args.port if args.port is not None else settings.controller_port

    ctrl = get_controller_server()
    ctrl.set_mode("service")
    actual_port = ctrl.start(host=bind_host, port=bind_port)

    stop_ev = threading.Event()

    def _on_signal(_signum, _frame):
        stop_ev.set()

    signal.signal(signal.SIGINT, _on_signal)
    signal.signal(signal.SIGTERM, _on_signal)
    print(f"PhotoStudio V9 Controller listening on https://{bind_host}:{actual_port}", flush=True)

    try:
        while not stop_ev.is_set():
            stop_ev.wait(0.5)
    finally:
        ctrl.stop()
        release_controller_lock()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
