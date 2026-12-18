"""Authenticated HTTPS Online Task Manager (Responsive Mobile & Desktop Web Dashboard)."""
from __future__ import annotations

import datetime
import hashlib
import hmac
import html
import json
import secrets
import ssl
import threading
import time
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import parse_qs

from ..core.config import BUILD_VERSION, Settings
from ..core.database import get_db
from .controller_server import _ensure_tls_certs
from .device_manager_service import get_device_manager
from .media_health_service import get_media_health_summary
from .task_scheduler_service import get_task_scheduler


def _hash_password(password: str, salt: Optional[bytes] = None) -> str:
    salt = salt or secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 120_000)
    return f"{salt.hex()}:{dk.hex()}"


def _verify_password(password: str, stored: str) -> bool:
    try:
        salt_hex, dk_hex = stored.split(":", 1)
        dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), 120_000)
        return hmac.compare_digest(dk.hex(), dk_hex)
    except Exception:
        return False


def set_online_tm_password(password: str) -> None:
    if len(password) < 6:
        raise ValueError("Password must be at least 6 characters")
    with get_db() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO meta(key, value) VALUES('online_tm_pw_hash', ?)",
            (_hash_password(password),),
        )


def has_online_tm_password() -> bool:
    with get_db(readonly=True) as conn:
        row = conn.execute("SELECT value FROM meta WHERE key='online_tm_pw_hash'").fetchone()
    return bool(row and row[0])


def _audit_log(actor: str, action: str, target: str, ip: str) -> None:
    now_iso = datetime.datetime.now().isoformat(timespec="seconds")
    try:
        with get_db() as conn:
            conn.execute(
                "INSERT INTO online_audit_logs(actor, action, target, ip_address, created_at) VALUES(?, ?, ?, ?, ?)",
                (actor, action, target, ip, now_iso),
            )
    except Exception:
        pass


_SESSIONS: Dict[str, Tuple[float, str]] = {}  # sid -> (expires_ts, csrf_token)
_FAIL_RATE: Dict[str, List[float]] = {}


def _check_rate_limit(ip: str) -> bool:
    now = time.monotonic()
    hits = [t for t in _FAIL_RATE.get(ip, []) if now - t < 60.0]
    _FAIL_RATE[ip] = hits
    return len(hits) < 6


def _record_auth_fail(ip: str) -> None:
    _FAIL_RATE.setdefault(ip, []).append(time.monotonic())


class _OnlineHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args: Any) -> None:
        return

    def _send_html(self, code: int, body: str, extra_headers: Optional[Dict[str, str]] = None) -> None:
        raw = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Cache-Control", "no-store")
        if extra_headers:
            for k, v in extra_headers.items():
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(raw)

    def _send_json(self, code: int, obj: Dict[str, Any]) -> None:
        raw = json.dumps(obj).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def _get_session(self) -> Optional[Tuple[str, str]]:
        cookie_hdr = self.headers.get("Cookie", "")
        c = SimpleCookie()
        c.load(cookie_hdr)
        if "ps_sid" not in c:
            return None
        sid = c["ps_sid"].value
        sess = _SESSIONS.get(sid)
        if not sess or sess[0] < time.monotonic():
            _SESSIONS.pop(sid, None)
            return None
        return sid, sess[1]

    def _read_body(self) -> bytes:
        n = int(self.headers.get("Content-Length", "0") or 0)
        if n > 65536:
            raise ValueError("Payload too large")
        return self.rfile.read(n) if n > 0 else b""

    def do_HEAD(self) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()

    def do_GET(self) -> None:
        if self.path == "/health":
            self._send_json(200, {
                "ok": True,
                "version": BUILD_VERSION,
                "ts": datetime.datetime.now().isoformat(timespec="seconds"),
            })
            return

        if self.path == "/api/status":
            if not self._get_session():
                self._send_json(401, {"error": "Unauthorized"})
                return
            sched = get_task_scheduler()
            dm = get_device_manager()
            with get_db(readonly=True) as conn:
                logs = conn.execute(
                    "SELECT started_at, person_name, task_id, files_processed, failures, error_summary "
                    "FROM ai_task_logs ORDER BY started_at DESC LIMIT 20"
                ).fetchall()
            self._send_json(200, {
                "controller_online": True,
                "version": BUILD_VERSION,
                "synced_at": datetime.datetime.now().isoformat(timespec="seconds"),
                "tasks": sched.get_all_tasks(),
                "devices": [
                    {k: v for k, v in d.items() if k != "auth_token_hash"}
                    for d in dm.get_all_devices()
                ],
                "approvals": dm.list_pending_approvals(),
                "media_health": get_media_health_summary(),
                "pending_reviews": sched.get_all_pending_counts(),
                "logs": [
                    {"ts": r[0], "person": r[1], "task_id": r[2], "files": r[3], "fail": r[4], "err": r[5]}
                    for r in logs
                ],
            })
            return

        sess = self._get_session()
        if not sess:
            self._send_html(200, self._render_login())
            return
        _, csrf = sess
        self._send_html(200, self._render_dashboard(csrf))

    def do_POST(self) -> None:
        peer_ip = self.client_address[0]
        xff = self.headers.get("X-Forwarded-For", "").split(",")[0].strip() if peer_ip in ("127.0.0.1", "::1") else ""
        ip = xff or peer_ip
        try:
            raw = self._read_body().decode("utf-8", errors="ignore")
        except ValueError:
            self._send_json(413, {"error": "Payload too large"})
            return
        form = parse_qs(raw)

        if self.path == "/login":
            if not _check_rate_limit(ip):
                self._send_html(429, "<h2>Too many failed attempts. Wait 60s.</h2>")
                return
            _record_auth_fail(ip)
            pw = (form.get("password") or [""])[0]
            with get_db(readonly=True) as conn:
                row = conn.execute("SELECT value FROM meta WHERE key='online_tm_pw_hash'").fetchone()
            if not row or not _verify_password(pw, row[0]):
                _audit_log("unknown", "login_failed", "online_tm", ip)
                self._send_html(401, self._render_login("Invalid password"))
                return
            _FAIL_RATE.pop(ip, None)
            sid = secrets.token_urlsafe(24)
            csrf = secrets.token_urlsafe(16)
            _SESSIONS[sid] = (time.monotonic() + 12 * 3600, csrf)
            _audit_log("remote_user", "login_success", "online_tm", ip)
            self.send_response(303)
            prefix = self.headers.get("X-Forwarded-Prefix", "").rstrip("/")
            if not prefix and "/v9-tasks" in self.headers.get("Referer", ""):
                prefix = "/v9-tasks"
            self.send_header("Location", f"{prefix}/" if prefix else "/")
            self.send_header("Content-Length", "0")
            self.send_header("Set-Cookie", f"ps_sid={sid}; HttpOnly; SameSite=Strict; Path=/")
            self.end_headers()
            return

        sess = self._get_session()
        if not sess:
            self._send_json(401, {"error": "Unauthorized"})
            return
        sid, csrf = sess
        req_csrf = (form.get("csrf") or [""])[0]
        if not hmac.compare_digest(req_csrf, csrf):
            self._send_json(403, {"error": "Invalid CSRF token"})
            return

        sched = get_task_scheduler()
        dm = get_device_manager()

        if self.path == "/logout":
            _SESSIONS.pop(sid, None)
            _audit_log("remote_user", "logout", "online_tm", ip)
            self._redirect_root()
            return

        if self.path == "/action/create_task":
            pname = (form.get("person") or [""])[0].strip()
            pri = int((form.get("priority") or ["5"])[0] or 5)
            scope = (form.get("scope_type") or form.get("scope") or ["entire_library"])[0].strip()
            device_id = (form.get("device_id") or [""])[0].strip()
            policy = (form.get("policy") or ["automatic"])[0].strip()
            scan_mode_map = {
                "entire_library": "all",
                "all": "all",
                "unprocessed": "unprocessed",
                "pending_review": "new",
                "failed_media": "new",
                "new": "new",
            }
            scan_mode = scan_mode_map.get(scope, "new")
            scope_cfg = {"scope_type": scope} if scope else None
            if pname:
                tid = sched.enqueue_task(
                    pname,
                    priority=pri,
                    scan_mode=scan_mode,
                    assignment_policy=policy,
                    preferred_device_id=device_id or None,
                    scope_cfg=scope_cfg,
                )
                sched.start_queue()
                _audit_log("remote_user", "create_task", f"{pname}:{tid}:{scope}:{policy}", ip)
        elif self.path == "/action/task":
            act = (form.get("act") or [""])[0]
            tid = (form.get("task_id") or [""])[0]
            if act == "pause":
                sched.pause_task(tid)
            elif act == "resume":
                sched.resume_task(tid)
            elif act == "cancel":
                sched.cancel_task(tid)
            elif act == "retry":
                sched.retry_task(tid)
            _audit_log("remote_user", f"task_{act}", tid, ip)
        elif self.path == "/action/move_task":
            from .distributed_scheduler_service import set_task_assignment
            tid = (form.get("task_id") or [""])[0]
            dev = (form.get("device_id") or ["automatic"])[0]
            pol = "automatic" if dev == "automatic" else (form.get("policy") or ["preferred"])[0]
            set_task_assignment(tid, policy=pol, device_id=None if dev == "automatic" else dev)
            _audit_log("remote_user", "move_task", f"{tid}->{dev}", ip)
        elif self.path == "/action/priority":
            tid = (form.get("task_id") or [""])[0]
            pri = int((form.get("priority") or ["5"])[0] or 5)
            sched.set_task_priority(tid, pri)
            _audit_log("remote_user", "set_priority", f"{tid}:{pri}", ip)
        elif self.path == "/action/device":
            did = (form.get("device_id") or [""])[0]
            dact = (form.get("act") or [""])[0]
            if dact == "pause":
                dm.pause_device(did)
            elif dact == "resume":
                dm.resume_device(did)
            _audit_log("remote_user", f"device_{dact}", did, ip)
        elif self.path == "/action/approve":
            req_id = (form.get("request_id") or [""])[0]
            dec = (form.get("decision") or ["approve_once"])[0]
            dm.decide_connection_approval(req_id, dec, actor="online_tm")
            _audit_log("remote_user", f"approval_{dec}", req_id, ip)

        self._redirect_root()

    def _redirect_root(self) -> None:
        prefix = self.headers.get("X-Forwarded-Prefix", "").rstrip("/")
        if not prefix and "/v9-tasks" in self.headers.get("Referer", ""):
            prefix = "/v9-tasks"
        self.send_response(303)
        self.send_header("Location", f"{prefix}/" if prefix else "/")
        self.send_header("Content-Length", "0")
        self.end_headers()

    @staticmethod
    def _render_login(err: str = "") -> str:
        err_html = f"<p style='color:#ef4444'>{html.escape(err)}</p>" if err else ""
        return (
            "<!doctype html><html><head><meta name='viewport' content='width=device-width,initial-scale=1'>"
            "<script>if(location.pathname==='/v9-tasks')location.replace('/v9-tasks/'+location.search);</script>"
            "<title>PhotoStudio Online Task Manager</title>"
            "<style>body{background:#171815;color:#FDFBD4;font-family:sans-serif;display:flex;justify-content:center;align-items:center;height:100vh;margin:0}"
            ".card{background:#25271F;padding:24px;border-radius:12px;width:90%;max-width:360px;border:1px solid #3A3C31}"
            "h2{color:#D4AF37;margin-top:0}p{color:#BDB76B}"
            "input,button{width:100%;padding:10px;margin:8px 0;border-radius:8px;border:1px solid #3A3C31;box-sizing:border-box}"
            "input{background:#171815;color:#FDFBD4}button{background:#D4AF37;color:#171815;font-weight:bold;border:none;cursor:pointer}</style></head>"
            f"<body><div class='card'><h2>PhotoStudio V9</h2><p>Online Task Manager</p>{err_html}"
            "<form method='POST' action='login'><input type='password' name='password' placeholder='Access Password' required>"
            "<button type='submit'>Sign In</button></form></div></body></html>"
        )

    @staticmethod
    def _render_dashboard(csrf: str) -> str:
        sched = get_task_scheduler()
        dm = get_device_manager()
        tasks = sched.get_all_tasks()
        devs = [d for d in dm.get_all_devices() if not int(d.get("archived") or 0) and not int(d.get("revoked") or 0)]
        approvals = dm.list_pending_approvals()
        pend = sched.get_all_pending_counts()
        mh = get_media_health_summary()
        with get_db(readonly=True) as conn:
            people = [r[0] for r in conn.execute("SELECT name FROM people ORDER BY name COLLATE NOCASE").fetchall()]

        opts = "".join(f"<option value='{html.escape(p)}'>{html.escape(p)}</option>" for p in people)
        dev_opts = "<option value='automatic'>Automatic — Best Available</option>" + "".join(
            f"<option value='{html.escape(d['device_id'])}'>{html.escape(d['device_name'])} ({html.escape(d['status'])})</option>"
            for d in devs
        )
        t_rows = ""
        for t in tasks[:30]:
            tid = html.escape(t["task_id"])
            tot = t["total_work"] or 0
            done = t["completed_work"] or 0
            pct = int(done * 100 / tot) if tot else 0
            pol = html.escape(str(t.get("assignment_policy") or "automatic"))
            t_rows += (
                f"<div class='item'><b>{html.escape(t['person_name'])}</b> — {html.escape(t['status'])} "
                f"({done}/{tot}, {pct}%) · {html.escape(str(t['execution_device']))} [{pol}]"
                f"<form method='POST' action='action/task' style='display:inline;margin-left:8px'>"
                f"<input type='hidden' name='csrf' value='{csrf}'><input type='hidden' name='task_id' value='{tid}'>"
                "<button name='act' value='pause'>Pause</button><button name='act' value='resume'>Resume</button>"
                "<button name='act' value='retry'>Retry</button><button name='act' value='cancel'>Cancel</button></form>"
                f"<form method='POST' action='action/move_task' style='display:inline;margin-left:6px'>"
                f"<input type='hidden' name='csrf' value='{csrf}'><input type='hidden' name='task_id' value='{tid}'>"
                f"<select name='device_id'>{dev_opts}</select><button type='submit'>Assign</button></form></div>"
            )
        d_rows = "".join(
            f"<div class='item'><b>{html.escape(d['device_name'])}</b> — {html.escape(d['status'])} "
            f"· Trust: {html.escape(str(d.get('trust_policy','always_trust')))} · CPU {d.get('cpu_usage_pct',0):.0f}% · RAM {d.get('avail_ram_mb',0):.0f}MB"
            f"<form method='POST' action='action/device' style='display:inline;margin-left:8px'>"
            f"<input type='hidden' name='csrf' value='{csrf}'><input type='hidden' name='device_id' value='{html.escape(d['device_id'])}'>"
            "<button name='act' value='pause'>Pause</button><button name='act' value='resume'>Resume</button></form></div>"
            for d in devs
        )
        a_rows = "".join(
            f"<div class='item'>Approval Request: <b>{html.escape(str(a['device_name']))}</b> ({html.escape(str(a['ip_address']))})"
            f"<form method='POST' action='action/approve'><input type='hidden' name='csrf' value='{csrf}'>"
            f"<input type='hidden' name='request_id' value='{html.escape(a['request_id'])}'>"
            "<button name='decision' value='approve_once'>Approve Once</button>"
            "<button name='decision' value='approve_24h'>24h</button>"
            "<button name='decision' value='always_trust'>Always Trust</button>"
            "<button name='decision' value='block'>Block</button></form></div>"
            for a in approvals
        )

        return (
            "<!doctype html><html><head><meta name='viewport' content='width=device-width,initial-scale=1,maximum-scale=1'>"
            "<script>if(location.pathname==='/v9-tasks')location.replace('/v9-tasks/'+location.search);</script>"
            "<title>PhotoStudio Online Task Manager</title>"
            "<style>"
            "*{box-sizing:border-box}html,body{max-width:100vw;overflow-x:hidden;background:#171815;color:#FDFBD4;font-family:system-ui,sans-serif;margin:0;padding:12px 12px 76px}"
            ".hdr{display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap}"
            ".pill{padding:5px 10px;border-radius:999px;font-size:12px;font-weight:700;background:#25271F;border:1px solid #3A3C31}"
            ".pill.ok{color:#4ade80;border-color:#22c55e}.pill.err{color:#f87171;border-color:#ef4444}"
            ".card{background:#25271F;padding:14px;border-radius:12px;margin-bottom:12px;border:1px solid #3A3C31}"
            "h2,h3{color:#D4AF37;margin:0 0 8px}.item{padding:10px 0;border-bottom:1px solid #3A3C31;font-size:14px}"
            "button,select,input{min-height:42px;padding:8px 12px;margin:4px 2px;border-radius:8px;border:1px solid #3A3C31;background:#171815;color:#FDFBD4;font-size:14px}"
            "button.pri{background:#D4AF37;color:#171815;border:none;font-weight:700}"
            ".nav{position:fixed;bottom:0;left:0;right:0;background:#25271F;border-top:1px solid #3A3C31;display:flex;justify-content:space-around;padding:6px 4px;z-index:20}"
            ".nav button{flex:1;margin:0 2px;min-height:44px;font-size:12px;background:#171815}"
            ".sec{display:none}.sec.active{display:block}"
            ".prog{height:8px;background:#171815;border-radius:999px;overflow:hidden;margin:6px 0}.prog>div{height:100%;background:#D4AF37}"
            "</style></head><body>"
            f"<div class='card'><div class='hdr'><h2>PhotoStudio V9</h2>"
            "<span id='connPill' class='pill ok'>● Live</span></div>"
            f"<p id='syncMeta' style='color:#BDB76B;margin:6px 0;font-size:13px'>Pending Reviews: {sum(pend.values())} · Healthy: {mh['healthy']} · Corrupted: {mh['corrupted']}</p>"
            "<div style='display:flex;gap:8px;flex-wrap:wrap'>"
            "<button class='pri' type='button' onclick='reconnectNow()'>↻ Reconnect & Refresh</button>"
            f"<form method='POST' action='logout' style='display:inline'><input type='hidden' name='csrf' value='{csrf}'><button type='submit'>Logout</button></form>"
            "</div></div>"
            "<div id='sec_tasks' class='sec active'>"
            + (f"<div class='card'><h3>Pending Approvals ({len(approvals)})</h3>{a_rows}</div>" if approvals else "")
            + f"<div class='card'><h3>Task Queue ({len(tasks)})</h3>{t_rows or '<p>No tasks</p>'}</div></div>"
            f"<div id='sec_workers' class='sec'><div class='card'><h3>Connected Computers ({len(devs)})</h3>{d_rows}</div></div>"
            f"<div id='sec_create' class='sec'><div class='card'><h3>Create AI Task</h3><form method='POST' action='action/create_task'>"
            f"<input type='hidden' name='csrf' value='{csrf}'><label>Person</label><br><select name='person' style='width:100%'>{opts}</select><br>"
            "<label>Scan Scope</label><br><select name='scope_type' style='width:100%'>"
            "<option value='entire_library'>Entire Library</option><option value='unprocessed'>Unprocessed Only</option>"
            "<option value='pending_review'>Pending Review Only</option><option value='failed_media'>Failed Media Only</option></select><br>"
            f"<label>Device</label><br><select name='device_id' style='width:100%'>{dev_opts}</select><br>"
            "<label>Policy</label><br><select name='policy' style='width:100%'><option value='automatic'>Automatic</option><option value='preferred'>Preferred Device</option><option value='locked'>Locked Device</option></select><br>"
            "<label>Priority</label><br><input type='number' name='priority' value='3' min='1' max='10' style='width:100%'><br>"
            "<button class='pri' type='submit' style='width:100%;margin-top:8px'>Start / Queue Scan</button></form></div></div>"
            f"<div id='sec_health' class='sec'><div class='card'><h3>Controller & Media Health</h3>"
            f"<p>Healthy Media: {mh['healthy']} · Suspected: {mh.get('suspected', 0)} · Confirmed Corrupted: {mh['corrupted']}</p>"
            f"<p>Total Pending Reviews: {sum(pend.values())}</p></div></div>"
            "<div id='sec_logs' class='sec'><div class='card'><h3>Recent Task Logs</h3><div id='logsBox'>Loading…</div></div></div>"
            "<div class='nav'>"
            "<button type='button' onclick=\"showSec('tasks')\">Tasks</button>"
            "<button type='button' onclick=\"showSec('workers')\">Workers</button>"
            "<button type='button' onclick=\"showSec('create')\">+ Task</button>"
            "<button type='button' onclick=\"showSec('health')\">Health</button>"
            "<button type='button' onclick=\"showSec('logs')\">Logs</button>"
            "</div>"
            "<script>"
            "function showSec(id){document.querySelectorAll('.sec').forEach(e=>e.classList.remove('active'));document.getElementById('sec_'+id).classList.add('active');}"
            "async function reconnectNow(){const p=document.getElementById('connPill');p.textContent='↻ Reconnecting…';p.className='pill';try{const r=await fetch('api/status',{cache:'no-store'});if(r.status===401){location.reload();return;}if(!r.ok)throw new Error('HTTP '+r.status);const d=await r.json();p.textContent='● Live ('+d.synced_at.slice(11)+')';p.className='pill ok';const lb=document.getElementById('logsBox');if(lb&&d.logs){lb.innerHTML=d.logs.map(x=>`<div class='item'><b>${x.person}</b> ${x.ts} · files=${x.files} fail=${x.fail} ${x.err||''}</div>`).join('')||'No logs';}if(d.tasks&&document.getElementById('sec_tasks')){const tb=document.querySelector('#sec_tasks .card');if(tb&&d.tasks.length===0){/* keep */}}}catch(e){p.textContent='✕ Offline (Reconnect Tailscale)';p.className='pill err';}}"
            "setInterval(reconnectNow,8000);reconnectNow();"
            "</script></body></html>"
        )


class _NonBlockingOnlineTLSServer(ThreadingHTTPServer):
    """Resilient HTTPS server handling dropped mobile/Tailscale TLS handshakes cleanly."""
    allow_reuse_address = True
    daemon_threads = True
    request_queue_size = 64

    def process_request_thread(self, request, client_address) -> None:  # type: ignore[override]
        try:
            if hasattr(request, "do_handshake"):
                request.do_handshake()
            super().process_request_thread(request, client_address)
        except (BrokenPipeError, ConnectionResetError, TimeoutError, OSError):
            pass
        except Exception:
            pass


class OnlineTaskServer:
    """Optional HTTPS Online Task Manager server (Tailscale/WireGuard/LAN compatible)."""

    def __init__(self):
        self._server: Optional[ThreadingHTTPServer] = None
        self._thread: Optional[threading.Thread] = None
        self._running = False
        self._port = Settings.load().online_tm_port
        self._last_error: str = ""
        self._last_started_at: str = ""

    def is_running(self) -> bool:
        return self._running

    def port(self) -> int:
        return self._port

    def last_error(self) -> str:
        return self._last_error

    def last_started_at(self) -> str:
        return self._last_started_at

    @staticmethod
    def active_session_count() -> int:
        now = time.monotonic()
        return sum(1 for _k, (exp, _) in list(_SESSIONS.items()) if exp >= now)

    @staticmethod
    def get_cert_status() -> Dict[str, Any]:
        try:
            cert_path, key_path = _ensure_tls_certs()
            return {
                "ok": cert_path.is_file() and key_path.is_file(),
                "cert_path": str(cert_path),
                "key_path": str(key_path),
            }
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def start(self, host: Optional[str] = None, port: Optional[int] = None) -> int:
        if self._running and self._server is not None:
            return self._port
        try:
            s = Settings.load()
            bind_host = host if host is not None else s.online_tm_bind_host
            bind_port = port if port is not None else s.online_tm_port
            cert_path, key_path = _ensure_tls_certs()
            httpd = _NonBlockingOnlineTLSServer((bind_host, bind_port), _OnlineHandler)
            httpd.allow_reuse_address = True
            httpd.daemon_threads = True
            httpd.request_queue_size = 64
            try:
                import socket as _sock
                httpd.socket.setsockopt(_sock.SOL_SOCKET, _sock.SO_KEEPALIVE, 1)
            except Exception:
                pass
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            ctx.load_cert_chain(certfile=str(cert_path), keyfile=str(key_path))
            httpd.socket = ctx.wrap_socket(httpd.socket, server_side=True, do_handshake_on_connect=False)
            self._port = httpd.server_address[1]
            self._server = httpd
            self._running = True
            self._last_error = ""
            self._last_started_at = datetime.datetime.now().isoformat(timespec="seconds")
            self._thread = threading.Thread(target=httpd.serve_forever, daemon=True)
            self._thread.start()
            return self._port
        except Exception as exc:
            self._last_error = str(exc)
            self._running = False
            raise

    def stop(self) -> None:
        if self._server is not None:
            try:
                self._server.shutdown()
                self._server.server_close()
            except Exception:
                pass
            self._server = None
        self._running = False

    @staticmethod
    def revoke_all_sessions() -> int:
        """Invalidate all active Online Task Manager login sessions."""
        cnt = len(_SESSIONS)
        _SESSIONS.clear()
        return cnt


def get_tailscale_status() -> Dict[str, Any]:
    """Inspect local Tailscale installation, login state, IP, and DNS name."""
    import shutil
    import subprocess
    ts_bin = shutil.which("tailscale")
    if not ts_bin:
        return {
            "installed": False,
            "connected": False,
            "tailscale_ip": "",
            "dns_name": "",
            "install_cmd": "curl -fsSL https://tailscale.com/install.sh | sh",
            "up_cmd": "sudo tailscale up",
        }
    res: Dict[str, Any] = {
        "installed": True,
        "connected": False,
        "tailscale_ip": "",
        "dns_name": "",
        "install_cmd": "curl -fsSL https://tailscale.com/install.sh | sh",
        "up_cmd": "sudo tailscale up",
    }
    try:
        out = subprocess.check_output([ts_bin, "status", "--json"], text=True, timeout=4)
        st = json.loads(out)
        self_node = st.get("Self") or {}
        ips = self_node.get("TailscaleIPs") or []
        tailnet = st.get("CurrentTailnet") or {}
        res["tailscale_ip"] = ips[0] if ips else ""
        res["dns_name"] = str(self_node.get("DNSName") or "").rstrip(".")
        res["connected"] = str(st.get("BackendState", "")).lower() == "running"
        res["backend_state"] = str(st.get("BackendState", ""))
        res["magic_dns_enabled"] = bool(tailnet.get("MagicDNSEnabled", False))
        res["exit_node_active"] = bool(st.get("ExitNodeStatus"))
        res["split_tunnel_ok"] = not res["exit_node_active"]
    except Exception as exc:
        res["error"] = str(exc)
    return res


def diagnose_tailscale_connection(port: int = 8770) -> Dict[str, Any]:
    """Return 7-point Online Task Manager & Tailscale diagnostics with split-tunnel check."""
    import shutil
    import socket as _sock
    import subprocess
    import urllib.request
    ts = get_tailscale_status()
    cert_st = OnlineTaskServer.get_cert_status()
    serve_ok = False
    ts_bin = shutil.which("tailscale")
    if ts_bin and ts.get("connected"):
        try:
            sv = subprocess.check_output([ts_bin, "serve", "status", "--json"], text=True, timeout=3)
            serve_ok = str(port) in sv or "443" in sv
        except Exception:
            pass
    dns_ok = False
    if ts.get("dns_name"):
        try:
            _sock.gethostbyname(ts["dns_name"])
            dns_ok = True
        except Exception:
            pass
    local_ok = False
    try:
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        with urllib.request.urlopen(f"https://127.0.0.1:{int(port)}/health", context=ctx, timeout=2) as r:
            local_ok = r.status == 200
    except Exception:
        pass
    remote_url_ok = False
    if ts.get("connected") and ts.get("tailscale_ip"):
        try:
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
            with urllib.request.urlopen(f"https://{ts['tailscale_ip']}:{int(port)}/health", context=ctx, timeout=2) as r:
                remote_url_ok = r.status == 200
        except Exception:
            pass

    indicators = {
        "controller_service": True,
        "local_web_server": local_ok,
        "tailscale_auth": bool(ts.get("connected")),
        "tailscale_serve": serve_ok,
        "dns_resolution": dns_ok,
        "https_certificate": bool(cert_st.get("ok")),
        "remote_url_health": remote_url_ok,
    }
    steps = [
        ("Controller Service", "PASS", "Authoritative controller ready"),
        ("Local Web Server", "PASS" if local_ok else "FAIL", f"https://127.0.0.1:{port}/health"),
        ("Tailscale Auth", "PASS" if ts.get("connected") else "FAIL", ts.get("backend_state", "Not connected")),
        ("Tailscale Serve", "PASS" if serve_ok else "INFO", "HTTPS 443 proxy active" if serve_ok else "Not configured or not running"),
        ("DNS Resolution", "PASS" if dns_ok else "INFO", ts.get("dns_name") or "Use Tailscale IP"),
        ("HTTPS Certificate", "PASS" if cert_st.get("ok") else "FAIL", cert_st.get("cert_path", "")),
        ("Remote URL Health", "PASS" if remote_url_ok else "WARN", f"https://{ts.get('tailscale_ip')}:{port}/health" if ts.get("tailscale_ip") else "No Tailscale IP"),
        ("Split-Tunnel (No Exit Node)", "PASS" if ts.get("split_tunnel_ok", True) else "WARN", "Normal phone internet bypasses PC" if ts.get("split_tunnel_ok", True) else "Exit node active"),
    ]
    hints = [
        "1. Toggle Tailscale ON on your phone (Android shows a VPN icon even in split-tunnel mode; normal internet stays direct).",
        f"2. If MagicDNS caches a stale entry after Wi-Fi/5G transition, open https://{ts.get('tailscale_ip') or '<Tailscale-IP>'}:{port} directly.",
        "3. Tap 'Reconnect & Refresh' in the Online Task Manager header to fetch live controller state.",
    ]
    return {"tailscale": ts, "indicators": indicators, "steps": steps, "hints": hints}


def configure_tailscale_serve(port: int) -> Tuple[bool, str]:
    """Configure private HTTPS reverse proxy via `tailscale serve` (no public internet exposure)."""
    import shutil
    import subprocess
    ts_bin = shutil.which("tailscale")
    if not ts_bin:
        return False, "Tailscale is not installed. Run: curl -fsSL https://tailscale.com/install.sh | sh"
    try:
        proc = subprocess.run(
            [ts_bin, "serve", "--bg", "--https=443", f"https+insecure://127.0.0.1:{int(port)}"],
            capture_output=True, text=True, timeout=8,
        )
        if proc.returncode == 0:
            return True, proc.stdout.strip() or "Tailscale Serve configured on HTTPS port 443."
        return False, (proc.stderr or proc.stdout or "tailscale serve failed").strip()
    except Exception as exc:
        return False, str(exc)


def install_controller_systemd_service() -> Tuple[bool, str]:
    """Install a user-level systemd service for `--controller-only` background execution."""
    import sys
    import subprocess
    from pathlib import Path
    unit_dir = Path.home() / ".config" / "systemd" / "user"
    unit_dir.mkdir(parents=True, exist_ok=True)
    unit_path = unit_dir / "photostudio-controller.service"
    py_exe = sys.executable
    proj_root = str(Path(__file__).resolve().parents[2])
    unit_txt = (
        "[Unit]\n"
        "Description=PhotoStudio Background Controller & Online Task Manager\n"
        "After=network-online.target\n\n"
        "[Service]\n"
        f"WorkingDirectory={proj_root}\n"
        f'ExecStart="{py_exe}" -m photostudio.main --controller-only\n'
        "Restart=on-failure\n"
        "RestartSec=5\n\n"
        "[Install]\n"
        "WantedBy=default.target\n"
    )
    unit_path.write_text(unit_txt, encoding="utf-8")
    try:
        res = subprocess.run(
            ["systemctl", "--user", "daemon-reload"],
            timeout=5, check=False, capture_output=True, text=True,
        )
        if res.returncode != 0:
            return False, f"systemd reload failed: {(res.stderr or '').strip() or res.returncode}"
    except Exception as exc:
        return False, f"systemd reload failed: {exc}"
    return True, str(unit_path)


_online_srv: Optional[OnlineTaskServer] = None


def get_online_task_server() -> OnlineTaskServer:
    global _online_srv
    if _online_srv is None:
        _online_srv = OnlineTaskServer()
    return _online_srv
