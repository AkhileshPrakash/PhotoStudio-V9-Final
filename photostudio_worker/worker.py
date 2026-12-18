"""PhotoStudio Standalone Worker Application (Ubuntu & Windows, GUI + Headless)."""
from __future__ import annotations

import argparse
import base64
import ctypes
import gc
import hashlib
import http.client
import json
import os
import platform
import shutil
import socket
import ssl
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
import zipfile
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

try:
    import cv2
except ImportError:
    cv2 = None  # type: ignore[assignment]
try:
    import numpy as np
except ImportError:
    np = None  # type: ignore[assignment]
try:
    import psutil
except ImportError:
    psutil = None  # type: ignore[assignment]

WORKER_VERSION = "7.0.0"
PROTOCOL_VERSION = "1.0"
AI_MODEL_VERSION = "yunet_2023mar+sface_2021dec_v1"

PINNED_DEPS = {
    "opencv-python": {"min": "4.8.0", "reason": "Image decoding, YuNet face detection & SFace alignment", "size_mb": 42},
    "numpy": {"min": "1.24.0", "reason": "Vectorized 128-D face embedding similarity", "size_mb": 16},
    "psutil": {"min": "5.9.0", "reason": "CPU, RAM & thermal resource monitoring", "size_mb": 1},
    "cryptography": {"min": "41.0.0", "reason": "Ed25519 update signature & TLS certificate verification", "size_mb": 4},
}


def _default_config_dir() -> Path:
    if platform.system() == "Windows":
        return Path(os.environ.get("APPDATA", Path.home())) / "PhotoStudioWorker"
    return Path.home() / ".config" / "photostudio-worker"


def _worker_dir() -> Path:
    return Path(__file__).resolve().parent


def _find_models() -> tuple[Path, Path]:
    here = _worker_dir()
    for base in (
        here / "models",
        here.parent / "models",
        here.parent / "photostudio" / "models",
        Path.home() / ".local" / "share" / "photostudio" / "models",
    ):
        yn = base / "face_detection_yunet_2023mar.onnx"
        sf = base / "face_recognition_sface_2021dec.onnx"
        if yn.is_file() and sf.is_file():
            return yn, sf
    raise RuntimeError("YuNet / SFace ONNX models not found in worker package")


def discover_controllers(timeout_sec: float = 1.8) -> List[Dict[str, Any]]:
    """Broadcast UDP discovery packet on LAN port 8766 to find PhotoStudio Controllers."""
    found: List[Dict[str, Any]] = []
    seen = set()
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        sock.settimeout(0.4)
        sock.sendto(b"PHOTOSTUDIO_DISCOVER_V1", ("255.255.255.255", 8766))
        deadline = time.monotonic() + timeout_sec
        while time.monotonic() < deadline:
            try:
                data, addr = sock.recvfrom(2048)
                info = json.loads(data.decode("utf-8"))
                if not isinstance(info, dict):
                    continue
                info.setdefault("ip", addr[0])
                info.setdefault("port", 8765)
                key = (info["ip"], info["port"])
                if key not in seen:
                    seen.add(key)
                    found.append(info)
            except socket.timeout:
                continue
            except Exception:
                continue
        sock.close()
    except Exception:
        pass
    return found


def check_system_requirements() -> Dict[str, Any]:
    """Inspect Python, packages, FFmpeg/FFprobe, AI models, RAM & storage."""
    import importlib.metadata
    py_ok = sys.version_info >= (3, 10)
    statuses: Dict[str, Dict[str, Any]] = {
        "python": {
            "status": "Ready" if py_ok else "Incompatible",
            "version": platform.python_version(),
            "required": ">=3.10",
            "arch": platform.machine(),
        }
    }
    for pkg, meta in PINNED_DEPS.items():
        try:
            ver = importlib.metadata.version(pkg)
            ver_t = tuple(int(x) for x in ver.split(".")[:3] if x.isdigit())
            min_t = tuple(int(x) for x in meta["min"].split(".")[:3] if x.isdigit())
            dep_status = "Ready" if ver_t >= min_t else "Outdated"
            statuses[pkg] = {"status": dep_status, "version": ver, "required": f">={meta['min']}", "reason": meta["reason"], "size_mb": meta["size_mb"]}
        except importlib.metadata.PackageNotFoundError:
            statuses[pkg] = {"status": "Missing", "version": "None", "required": f">={meta['min']}", "reason": meta["reason"], "size_mb": meta["size_mb"]}

    for tool in ("ffmpeg", "ffprobe"):
        path = shutil.which(tool)
        statuses[tool] = {"status": "Ready" if path else "Missing", "path": path or "Not found"}

    try:
        yn, sf = _find_models()
        models_ok = yn.is_file() and yn.stat().st_size > 10000 and sf.is_file() and sf.stat().st_size > 100000
        statuses["ai_models"] = {"status": "Verified" if models_ok else "Damaged"}
    except Exception:
        statuses["ai_models"] = {"status": "Missing"}

    vm = psutil.virtual_memory()
    free_gb = round(shutil.disk_usage(Path.home()).free / (1024 ** 3), 1)
    statuses["ram"] = {"status": "Sufficient" if vm.total >= 3.5 * 1024 ** 3 else "Limited", "total_mb": round(vm.total / 1048576, 1)}
    statuses["storage"] = {"status": "Sufficient" if free_gb >= 2.0 else "Low", "free_gb": free_gb}
    statuses["video_codecs"] = {"status": "Supported" if statuses["ffmpeg"]["status"] == "Ready" else "Limited"}

    missing_or_bad = [
        k for k in ("python", *PINNED_DEPS.keys(), "ai_models")
        if statuses[k]["status"] in ("Missing", "Incompatible", "Damaged")
    ]
    overall = "Incompatible" if not py_ok else ("Repair required" if missing_or_bad or statuses["ffmpeg"]["status"] == "Missing" else "Ready")
    return {"overall": overall, "components": statuses, "worker_version": WORKER_VERSION}


def build_install_plan(req: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Build explicit user-approvable installation commands for missing dependencies only."""
    comps = req.get("components", {})
    plan: List[Dict[str, Any]] = []
    for pkg, meta in PINNED_DEPS.items():
        if comps.get(pkg, {}).get("status") in ("Missing", "Incompatible"):
            plan.append({
                "name": pkg,
                "reason": meta["reason"],
                "size_mb": meta["size_mb"],
                "source": "PyPI (via python -m pip)",
                "admin_required": False,
                "cmd": [sys.executable, "-m", "pip", "install", f"{pkg}>={meta['min']}"],
            })
    if comps.get("ffmpeg", {}).get("status") == "Missing":
        if platform.system() == "Windows":
            plan.append({
                "name": "ffmpeg",
                "reason": "Video frame extraction & codec fallback",
                "size_mb": 85,
                "source": "winget (Gyan.FFmpeg)",
                "admin_required": False,
                "cmd": ["winget", "install", "-e", "--id", "Gyan.FFmpeg"],
            })
        else:
            plan.append({
                "name": "ffmpeg",
                "reason": "Video frame extraction & codec fallback",
                "size_mb": 45,
                "source": "Ubuntu APT",
                "admin_required": True,
                "cmd": ["sudo", "apt-get", "install", "-y", "ffmpeg"],
            })
    return plan


def execute_install_plan(
    plan: List[Dict[str, Any]],
    log_cb: Optional[Callable[[str], None]] = None,
) -> Dict[str, Any]:
    """Execute user-approved dependency installation commands and verify results."""
    installed: List[str] = []
    failed: List[Dict[str, str]] = []
    for item in plan:
        cmd = item["cmd"]
        if log_cb:
            log_cb(f"$ {' '.join(cmd)}")
        try:
            proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            t_start = time.monotonic()
            if proc.stdout:
                for line in proc.stdout:
                    if time.monotonic() - t_start > 300:
                        proc.kill()
                        raise TimeoutError(f"Install timed out after 300s: {item['name']}")
                    if log_cb:
                        log_cb(line.rstrip())
            rem_timeout = max(1.0, 300.0 - (time.monotonic() - t_start))
            rc = proc.wait(timeout=rem_timeout)
            if rc == 0:
                installed.append(item["name"])
            else:
                failed.append({"name": item["name"], "error": f"Exit code {rc}"})
        except Exception as exc:
            failed.append({"name": item["name"], "error": str(exc)})
    post_req = check_system_requirements()
    return {"installed": installed, "failed": failed, "post_requirements": post_req}


def diagnose_connection(host: str, port: int, expected_cert_sha256: str = "") -> Dict[str, Any]:
    """Pre-pairing & live diagnostic wizard: local IP, TCP port, TLS cert, health & hints."""
    out: Dict[str, Any] = {"host": host, "port": port, "steps": [], "ok": False, "hints": []}
    if not host.strip() or not (1 <= int(port) <= 65535):
        out["steps"].append(("Address Check", "FAIL", "Invalid controller IP or port"))
        return out
    out["steps"].append(("Address Check", "OK", f"{host}:{port}"))

    local_ips = []
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            if not info[4][0].startswith("127."):
                local_ips.append(info[4][0])
    except Exception:
        pass
    out["steps"].append(("Local Network IP", "OK" if local_ips else "WARN", ", ".join(local_ips) or "No LAN IPv4 detected"))

    t0 = time.perf_counter()
    try:
        with socket.create_connection((host.strip(), int(port)), timeout=5) as sock:
            lat_ms = round((time.perf_counter() - t0) * 1000.0, 1)
            out["steps"].append(("TCP Port Reachable", "OK", f"Connected in {lat_ms} ms"))
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
            with ctx.wrap_socket(sock, server_hostname=host.strip()) as ssock:
                fp = hashlib.sha256(ssock.getpeercert(binary_form=True)).hexdigest()
                if expected_cert_sha256 and fp != expected_cert_sha256:
                    out["steps"].append(("TLS Certificate", "FAIL", f"Fingerprint mismatch ({fp[:16]}...)"))
                    out["hints"].append("Re-pair this worker with the current Controller pairing code.")
                    return out
                out["steps"].append(("TLS Certificate", "OK", f"SHA-256: {fp[:20]}..."))
    except socket.timeout:
        out["steps"].append(("TCP Port Reachable", "FAIL", "Connection timed out"))
        out["hints"].append("1. Verify both PCs are on the same Wi-Fi/LAN subnet (e.g. 192.168.1.x).")
        out["hints"].append("2. On Windows 11, set Wi-Fi network profile to Private (not Public) and allow Python in Windows Defender Firewall.")
        out["hints"].append("3. Verify Router AP/Client Isolation is disabled.")
        return out
    except ConnectionRefusedError:
        out["steps"].append(("TCP Port Reachable", "FAIL", "Connection refused"))
        out["hints"].append("Open PhotoStudio on the Main Ubuntu PC -> Connected Devices -> Start Controller Server.")
        return out
    except Exception as e:
        out["steps"].append(("TCP Port Reachable", "FAIL", str(e)))
        return out

    try:
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE

        class _DiagNoRedirect(urllib.request.HTTPRedirectHandler):
            def _reject(self, req, fp, code, headers, newurl=""):
                target = newurl or (headers.get("Location", "") if headers else "")
                raise urllib.error.HTTPError(
                    req.full_url, code, f"Redirect rejected for worker diagnostic ({code} -> {target})", headers, fp
                )

            def redirect_request(self, req, fp, code, msg, headers, newurl):
                return self._reject(req, fp, code, headers, newurl)

            def http_error_302(self, req, fp, code, msg, headers):
                return self._reject(req, fp, code, headers)

            http_error_301 = http_error_302
            http_error_303 = http_error_302
            http_error_307 = http_error_302
            http_error_308 = http_error_302

        class _DiagNoHTTP(urllib.request.HTTPHandler):
            def http_open(self, req):
                raise urllib.error.URLError("Plaintext HTTP is disallowed for worker diagnostic")

        opener = urllib.request.build_opener(
            _DiagNoRedirect(),
            _DiagNoHTTP(),
            urllib.request.HTTPSHandler(context=ctx),
        )
        with opener.open(f"https://{host.strip()}:{int(port)}/api/v1/health", timeout=5) as r:
            h = json.loads(r.read().decode("utf-8"))
        out["steps"].append(("Controller Health", "OK", f"Controller v{h.get('controller_version')} (protocol {h.get('protocol_version')})"))
        out["ok"] = (h.get("protocol_version") == PROTOCOL_VERSION)
        if not out["ok"]:
            out["steps"].append(("Protocol Compatibility", "FAIL", f"Mismatch: {h.get('protocol_version')} != {PROTOCOL_VERSION}"))
    except Exception as e:
        out["steps"].append(("Controller Health", "FAIL", str(e)))
    return out


class ResourceLimitExceeded(RuntimeError):
    """Raised when worker process-tree resource usage exceeds an enforced limit after recovery."""


class _ResourceEnforcer:
    """Cross-platform worker resource enforcement (Windows Job Objects, Linux cgroups v2, or best-effort guard)."""

    def __init__(self) -> None:
        self._job_handle: Any = None
        self._win_job_active = False
        self._last_enforcement: Dict[str, Any] = {
            "mode": "process_guard_best_effort",
            "os_enforced": False,
            "cpu_enforced": False,
            "ram_enforced": False,
            "child_containment": False,
            "label": "Best-Effort Mode (Process Guard)",
            "details": "OS-level cgroup/job limit not active; using process-tree monitoring and backpressure.",
        }
        self._proc = psutil.Process(os.getpid()) if psutil is not None else None
        if self._proc is not None:
            try:
                self._proc.cpu_percent(interval=None)
            except Exception:
                pass

    @staticmethod
    def _linux_cgroup_info() -> Dict[str, Any]:
        info: Dict[str, Any] = {"in_cgroup_v2": False, "controllers": [], "cpu_max": None, "memory_max": None, "memory_high": None, "path": ""}
        if not sys.platform.startswith("linux"):
            return info
        try:
            cg_raw = Path("/proc/self/cgroup").read_text(encoding="utf-8")
            cg_rel = ""
            for line in cg_raw.splitlines():
                if line.startswith("0::"):
                    cg_rel = line[3:].strip()
                    break
            if not cg_rel:
                return info
            cg_dir = Path("/sys/fs/cgroup") / cg_rel.lstrip("/")
            info["path"] = str(cg_dir)
            info["in_cgroup_v2"] = cg_dir.is_dir()
            ctrl_file = cg_dir / "cgroup.controllers"
            if ctrl_file.is_file():
                info["controllers"] = ctrl_file.read_text(encoding="utf-8").split()
            for key, fname in (("cpu_max", "cpu.max"), ("memory_max", "memory.max"), ("memory_high", "memory.high")):
                fpath = cg_dir / fname
                if fpath.is_file():
                    info[key] = fpath.read_text(encoding="utf-8").strip()
        except Exception:
            pass
        return info

    @staticmethod
    def systemd_user_available() -> bool:
        if not sys.platform.startswith("linux"):
            return False
        return bool(shutil.which("systemd-run"))

    @classmethod
    def build_contained_command(cls, cmd: List[str], limits: Dict[str, Any]) -> Tuple[List[str], bool]:
        """Wrap a Linux child/worker command in a systemd user cgroup v2 scope when available."""
        if cls.systemd_user_available():
            cpu_pct = max(15, min(100, int(limits.get("cpu_limit_pct", 65))))
            ram_mb = max(256, int(limits.get("ram_limit_mb", 1536)))
            soft_mb = max(128, int(ram_mb * 0.85))
            wrapped = [
                "systemd-run",
                "--user",
                "--scope",
                "--quiet",
                f"-p",
                f"CPUQuota={cpu_pct}%",
                f"-p",
                f"MemoryHigh={soft_mb}M",
                f"-p",
                f"MemoryMax={ram_mb}M",
                "--",
                *cmd,
            ]
            return wrapped, True
        return list(cmd), False

    def _apply_windows_job_object(self, limits: Dict[str, Any]) -> Dict[str, Any]:
        kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
        kernel32.CreateJobObjectW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p]
        kernel32.CreateJobObjectW.restype = ctypes.c_void_p
        kernel32.GetCurrentProcess.argtypes = []
        kernel32.GetCurrentProcess.restype = ctypes.c_void_p
        kernel32.AssignProcessToJobObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        kernel32.AssignProcessToJobObject.restype = ctypes.c_int
        kernel32.SetInformationJobObject.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32]
        kernel32.SetInformationJobObject.restype = ctypes.c_int
        kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
        kernel32.CloseHandle.restype = ctypes.c_int

        if not self._job_handle:
            handle = kernel32.CreateJobObjectW(None, None)
            if not handle or handle == ctypes.c_void_p(-1).value:
                raise OSError("CreateJobObjectW failed")
            cur_proc = kernel32.GetCurrentProcess()
            if not kernel32.AssignProcessToJobObject(handle, cur_proc):
                kernel32.CloseHandle(handle)
                raise OSError("AssignProcessToJobObject failed")
            self._job_handle = handle

        class _IO_COUNTERS(ctypes.Structure):
            _fields_ = [
                ("ReadOperationCount", ctypes.c_uint64),
                ("WriteOperationCount", ctypes.c_uint64),
                ("OtherOperationCount", ctypes.c_uint64),
                ("ReadTransferCount", ctypes.c_uint64),
                ("WriteTransferCount", ctypes.c_uint64),
                ("OtherTransferCount", ctypes.c_uint64),
            ]

        class _JOBOBJECT_BASIC_LIMIT_INFORMATION(ctypes.Structure):
            _fields_ = [
                ("PerProcessUserTimeLimit", ctypes.c_int64),
                ("PerJobUserTimeLimit", ctypes.c_int64),
                ("LimitFlags", ctypes.c_uint32),
                ("MinimumWorkingSetSize", ctypes.c_size_t),
                ("MaximumWorkingSetSize", ctypes.c_size_t),
                ("ActiveProcessLimit", ctypes.c_uint32),
                ("Affinity", ctypes.c_size_t),
                ("PriorityClass", ctypes.c_uint32),
                ("SchedulingClass", ctypes.c_uint32),
            ]

        class _JOBOBJECT_EXTENDED_LIMIT_INFORMATION(ctypes.Structure):
            _fields_ = [
                ("BasicLimitInformation", _JOBOBJECT_BASIC_LIMIT_INFORMATION),
                ("IoInfo", _IO_COUNTERS),
                ("ProcessMemoryLimit", ctypes.c_size_t),
                ("JobMemoryLimit", ctypes.c_size_t),
                ("PeakProcessMemoryUsed", ctypes.c_size_t),
                ("PeakJobMemoryUsed", ctypes.c_size_t),
            ]

        class _JOBOBJECT_CPU_RATE_CONTROL_INFORMATION(ctypes.Structure):
            _fields_ = [
                ("ControlFlags", ctypes.c_uint32),
                ("CpuRate", ctypes.c_uint32),
            ]

        ext = _JOBOBJECT_EXTENDED_LIMIT_INFORMATION()
        # JOB_OBJECT_LIMIT_JOB_MEMORY (0x0200) | JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE (0x2000)
        ext.BasicLimitInformation.LimitFlags = 0x0200 | 0x2000
        ext.JobMemoryLimit = int(limits["ram_limit_mb"]) * 1024 * 1024
        ok_mem = bool(
            kernel32.SetInformationJobObject(
                self._job_handle,
                9,  # JobObjectExtendedLimitInformation
                ctypes.byref(ext),
                ctypes.sizeof(ext),
            )
        )

        cpu_info = _JOBOBJECT_CPU_RATE_CONTROL_INFORMATION()
        # JOB_OBJECT_CPU_RATE_CONTROL_ENABLE (0x1) | JOB_OBJECT_CPU_RATE_CONTROL_HARD_CAP (0x4)
        cpu_info.ControlFlags = 0x1 | 0x4
        cpu_info.CpuRate = max(100, min(10000, int(limits["cpu_limit_pct"]) * 100))
        ok_cpu = bool(
            kernel32.SetInformationJobObject(
                self._job_handle,
                15,  # JobObjectCpuRateControlInformation
                ctypes.byref(cpu_info),
                ctypes.sizeof(cpu_info),
            )
        )
        self._win_job_active = ok_mem or ok_cpu
        return {
            "mode": "os_job_object" if (ok_mem and ok_cpu) else "process_guard_best_effort",
            "os_enforced": bool(ok_mem or ok_cpu),
            "cpu_enforced": ok_cpu,
            "ram_enforced": ok_mem,
            "child_containment": self._win_job_active,
            "label": "OS Hard Cap (Windows Job Object)" if (ok_mem and ok_cpu) else "Partial Job Object / Best-Effort",
            "details": f"JobMemoryLimit={limits['ram_limit_mb']}MB (ok={ok_mem}), CpuRate={limits['cpu_limit_pct']}% (ok={ok_cpu})",
        }

    def apply_limits(self, limits: Dict[str, Any]) -> Dict[str, Any]:
        if sys.platform == "win32":
            try:
                self._last_enforcement = self._apply_windows_job_object(limits)
                return dict(self._last_enforcement)
            except Exception as exc:
                self._last_enforcement = {
                    "mode": "process_guard_best_effort",
                    "os_enforced": False,
                    "cpu_enforced": False,
                    "ram_enforced": False,
                    "child_containment": False,
                    "label": "Best-Effort Mode (Job Object Unavailable)",
                    "details": str(exc),
                }
                return dict(self._last_enforcement)

        cg = self._linux_cgroup_info()
        cpu_max_str = str(cg.get("cpu_max") or "")
        cpu_limited = False
        if cpu_max_str and not cpu_max_str.startswith("max "):
            parts = cpu_max_str.split()
            if len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit() and int(parts[1]) > 0:
                cpu_limited = True
        mem_max_str = str(cg.get("memory_max") or "")
        mem_high_str = str(cg.get("memory_high") or "")
        mem_limited = mem_max_str.isdigit() or mem_high_str.isdigit()
        if cg["in_cgroup_v2"] and (cpu_limited or mem_limited):
            self._last_enforcement = {
                "mode": "cgroup_v2",
                "os_enforced": True,
                "cpu_enforced": cpu_limited,
                "ram_enforced": mem_limited,
                "child_containment": True,
                "systemd_user_available": self.systemd_user_available(),
                "actual_os_limits": {
                    "cpu_max": cpu_max_str or None,
                    "memory_max_bytes": int(mem_max_str) if mem_max_str.isdigit() else None,
                    "memory_high_bytes": int(mem_high_str) if mem_high_str.isdigit() else None,
                },
                "label": "OS Cgroup v2 Enforced",
                "details": f"cgroup={cg['path']} cpu.max={cg['cpu_max']} memory.max={cg['memory_max']} memory.high={cg['memory_high']}",
            }
        else:
            systemd_avail = self.systemd_user_available()
            self._last_enforcement = {
                "mode": "process_guard_best_effort",
                "os_enforced": False,
                "cpu_enforced": False,
                "ram_enforced": False,
                "child_containment": False,
                "systemd_user_available": systemd_avail,
                "actual_os_limits": None,
                "label": "Best-Effort Mode (Process Guard)",
                "details": (
                    "In-process worker using process-tree RSS/CPU guard; not launched inside an active cgroup v2 quota scope."
                ),
            }
        return dict(self._last_enforcement)

    def get_status(self) -> Dict[str, Any]:
        return dict(self._last_enforcement)

    def measure_process_tree(self) -> Dict[str, float]:
        if self._proc is None:
            return {"rss_mb": 0.0, "cpu_pct_normalized": 0.0, "child_count": 0.0}
        try:
            procs = [self._proc] + self._proc.children(recursive=True)
        except Exception:
            procs = [self._proc]
        total_rss = 0
        total_cpu = 0.0
        for p in procs:
            try:
                total_rss += int(p.memory_info().rss)
                total_cpu += float(p.cpu_percent(interval=None))
            except Exception:
                continue
        ncpu = max(1, os.cpu_count() or 1)
        return {
            "rss_mb": round(total_rss / (1024 * 1024), 2),
            "cpu_pct_normalized": round(min(100.0, total_cpu / ncpu), 2),
            "child_count": float(max(0, len(procs) - 1)),
        }

    def enforce_step(
        self,
        limits: Dict[str, Any],
        stop_ev: threading.Event,
        is_paused_fn: Callable[[], bool],
        on_release_cache_fn: Optional[Callable[[], None]] = None,
    ) -> Dict[str, float]:
        metrics = self.measure_process_tree()
        ram_limit = float(limits.get("ram_limit_mb", 1536))
        if metrics["rss_mb"] > ram_limit:
            gc.collect()
            metrics = self.measure_process_tree()
            if metrics["rss_mb"] > ram_limit and on_release_cache_fn is not None:
                on_release_cache_fn()
                gc.collect()
                metrics = self.measure_process_tree()
            if metrics["rss_mb"] > ram_limit:
                raise ResourceLimitExceeded(
                    f"Worker process-tree RSS {metrics['rss_mb']:.1f} MB exceeded limit {ram_limit:.0f} MB"
                )

        cpu_limit = float(limits.get("cpu_limit_pct", 65))
        if metrics["cpu_pct_normalized"] > cpu_limit:
            # Sustained duty-cycle backpressure without blocking pause/stop
            over_ratio = min(3.0, (metrics["cpu_pct_normalized"] - cpu_limit) / max(10.0, cpu_limit))
            budget_sleep = min(0.5, max(0.05, 0.15 * over_ratio))
            slept = 0.0
            while slept < budget_sleep and not stop_ev.is_set() and not is_paused_fn():
                step = min(0.05, budget_sleep - slept)
                time.sleep(step)
                slept += step
            metrics = self.measure_process_tree()
        return metrics

    def close(self) -> None:
        if sys.platform == "win32" and self._job_handle:
            try:
                kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
                kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
                kernel32.CloseHandle.restype = ctypes.c_int
                kernel32.CloseHandle(self._job_handle)
            except Exception:
                pass
            self._job_handle = None
            self._win_job_active = False


class WorkerClient:
    """Secure TLS-pinned HTTPS client for Windows/Ubuntu PhotoStudio Workers."""

    def __init__(self, config_dir: Optional[Path] = None):
        self.config_dir = config_dir or _default_config_dir()
        self.config_dir.mkdir(parents=True, exist_ok=True)
        self.cfg_path = self.config_dir / "worker_config.json"
        self.log_path = self.config_dir / "worker.log"
        self.checkpoint_path = self.config_dir / "worker_checkpoint.json"
        self.status_path = self.config_dir / "worker_status.json"
        self.control_path = self.config_dir / "worker_control.json"
        self.tmp_dir = Path(tempfile.mkdtemp(prefix="ps_worker_tmp_"))
        self.cfg: Dict[str, Any] = self._load_cfg()
        self._running = False
        self._paused = False
        self._stop_ev = threading.Event()
        self._batch_lock = threading.Lock()
        self._in_batch = False
        self._yunet = None
        self._sface = None
        self._status_cb = None
        self.worker_state = "Disconnected" if not self.cfg.get("auth_token") else "Connected-Idle"
        self.connection_status = "Not Paired" if not self.cfg.get("auth_token") else "Disconnected"
        self.current_person = "—"
        self.current_task_id = "—"
        self.current_task_name = "Idle"
        self.current_stage = "Idle"
        self.photos_processed = 0
        self.videos_processed = 0
        self.completed_items = 0
        self.total_items = 0
        self.speed_ips = 0.0
        self.elapsed_sec = 0.0
        self.eta_sec: Optional[float] = None
        self.cooling_remaining_sec = 0
        self.last_heartbeat_at = "—"
        self.last_submit_at = "—"
        self.update_status = "Up to date"
        self.update_available = False
        self.available_version = ""
        self.next_task_label = "—"
        self.update_mode = self.cfg.get("update_mode", "auto")  # auto | notify | manual
        self.intensity = self.cfg.get("intensity", "balanced")  # eco | balanced | performance | custom
        self.cpu_limit_pct = int(self.cfg.get("cpu_limit_pct", 65))
        self.ram_limit_mb = int(self.cfg.get("ram_limit_mb", 1536))
        self.max_threads = int(self.cfg.get("max_threads", 2))
        self.idle_only = bool(self.cfg.get("idle_only", False))
        self.pause_on_battery = bool(self.cfg.get("pause_on_battery", False))
        self.allowed_tasks = list(self.cfg.get("allowed_tasks", ["face_scan", "perceptual_hash", "media_health"]))
        self.hw_summary = self.collect_hardware()
        self._last_update_check_ts = 0.0
        self._active_work_sec = 0.0
        self._cooling_until_ts = 0.0
        self._consecutive_net_failures = 0
        self._enforcer = _ResourceEnforcer()
        self._submitted_job_ids: set[str] = set()
        self.apply_thread_limits()

    @staticmethod
    def _parse_int_env(name: str, low: int, high: int) -> Optional[int]:
        raw = os.environ.get(name, "").strip()
        if not raw:
            return None
        try:
            return max(low, min(high, int(raw)))
        except ValueError:
            return None

    def get_effective_limits(self) -> Dict[str, Any]:
        """Resolve thread count, CPU cap, RAM budget, and inter-item delay for active profile + env overrides."""
        mode = str(self.intensity or "balanced").lower()
        if mode == "eco":
            limits = {"mode": "eco", "cpu_limit_pct": 40, "ram_limit_mb": 1024, "max_threads": 1, "delay_sec": 0.08}
        elif mode == "performance":
            limits = {"mode": "performance", "cpu_limit_pct": 90, "ram_limit_mb": 3072, "max_threads": min(4, max(2, (os.cpu_count() or 4) // 2)), "delay_sec": 0.0}
        elif mode == "custom":
            limits = {
                "mode": "custom",
                "cpu_limit_pct": max(15, min(100, int(self.cpu_limit_pct))),
                "ram_limit_mb": max(128, min(16384, int(self.ram_limit_mb))),
                "max_threads": max(1, min(16, int(self.max_threads))),
                "delay_sec": 0.04 if self.cpu_limit_pct < 60 else 0.01,
            }
        else:
            limits = {"mode": "balanced", "cpu_limit_pct": 65, "ram_limit_mb": 1536, "max_threads": 2, "delay_sec": 0.02}

        env_cpu = self._parse_int_env("PHOTOSTUDIO_WORKER_CPU_LIMIT", 15, 100)
        env_ram = self._parse_int_env("PHOTOSTUDIO_WORKER_RAM_LIMIT_MB", 128, 16384)
        env_threads = self._parse_int_env("PHOTOSTUDIO_WORKER_THREADS", 1, 16)
        if env_cpu is not None:
            limits["cpu_limit_pct"] = env_cpu
        if env_ram is not None:
            limits["ram_limit_mb"] = env_ram
        if env_threads is not None:
            limits["max_threads"] = env_threads
        return limits

    def get_requested_limits(self) -> Dict[str, Any]:
        """Return user-configured profile and limits before env overrides."""
        return {
            "mode": str(self.intensity or "balanced").lower(),
            "cpu_limit_pct": int(self.cpu_limit_pct),
            "ram_limit_mb": int(self.ram_limit_mb),
            "max_threads": int(self.max_threads),
        }

    def get_enforcement_status(self) -> Dict[str, Any]:
        return self._enforcer.get_status()

    def set_profile(
        self,
        intensity: str,
        cpu_limit_pct: Optional[int] = None,
        ram_limit_mb: Optional[int] = None,
        max_threads: Optional[int] = None,
    ) -> Dict[str, Any]:
        mode = str(intensity or "balanced").strip().lower()
        if mode not in ("eco", "balanced", "performance", "custom"):
            raise ValueError(f"Unsupported worker profile: {intensity!r}")
        self.intensity = mode
        self.cfg["intensity"] = mode
        if cpu_limit_pct is not None:
            self.cpu_limit_pct = max(15, min(100, int(cpu_limit_pct)))
            self.cfg["cpu_limit_pct"] = self.cpu_limit_pct
        if ram_limit_mb is not None:
            self.ram_limit_mb = max(256, min(16384, int(ram_limit_mb)))
            self.cfg["ram_limit_mb"] = self.ram_limit_mb
        if max_threads is not None:
            self.max_threads = max(1, min(16, int(max_threads)))
            self.cfg["max_threads"] = self.max_threads
        self._save_cfg()
        self.apply_thread_limits()
        self.write_status_snapshot()
        return self.get_effective_limits()

    def apply_thread_limits(self, max_threads: Optional[int] = None) -> int:
        eff = self.get_effective_limits()
        threads = max(1, min(16, int(max_threads or eff["max_threads"])))
        t_str = str(threads)
        os.environ["OMP_NUM_THREADS"] = t_str
        os.environ["OPENBLAS_NUM_THREADS"] = t_str
        os.environ["MKL_NUM_THREADS"] = t_str
        os.environ["NUMEXPR_NUM_THREADS"] = t_str
        os.environ["VECLIB_MAXIMUM_THREADS"] = t_str
        if cv2 is not None:
            try:
                cv2.setNumThreads(threads)
            except Exception:
                pass
        self._enforcer.apply_limits(eff)
        return threads

    def _release_models(self) -> None:
        self._yunet = None
        self._sface = None

    def write_status_snapshot(self) -> None:
        limits = self.get_effective_limits()
        payload = {
            "pid": os.getpid(),
            "updated_at": time.time(),
            "worker_version": WORKER_VERSION,
            "worker_state": self.worker_state,
            "connection_status": self.connection_status,
            "paused": self._paused,
            "running": self._running,
            "intensity": self.intensity,
            "requested_limits": self.get_requested_limits(),
            "limits": limits,
            "enforcement": self.get_enforcement_status(),
            "process_tree": self._enforcer.measure_process_tree(),
            "current_task_id": self.current_task_id,
            "current_task_name": self.current_task_name,
            "current_person": self.current_person,
            "current_stage": self.current_stage,
            "completed_items": self.completed_items,
            "total_items": self.total_items,
            "photos_processed": self.photos_processed,
            "videos_processed": self.videos_processed,
            "speed_ips": self.speed_ips,
            "elapsed_sec": self.elapsed_sec,
            "eta_sec": self.eta_sec,
            "cooling_remaining_sec": self.cooling_remaining_sec,
            "last_heartbeat_at": self.last_heartbeat_at,
            "last_submit_at": self.last_submit_at,
            "next_task_label": self.next_task_label,
            "update_status": self.update_status,
        }
        tmp = self.config_dir / f".worker_status_{os.getpid()}.tmp"
        try:
            tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
            os.replace(tmp, self.status_path)
        except Exception:
            try:
                tmp.unlink(missing_ok=True)
            except Exception:
                pass

    def read_external_status(self, max_age_sec: float = 15.0) -> Optional[Dict[str, Any]]:
        if not self.status_path.is_file():
            return None
        try:
            data = json.loads(self.status_path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                return None
            if int(data.get("pid") or -1) == os.getpid():
                return None
            if (time.time() - float(data.get("updated_at") or 0.0)) > max_age_sec:
                return None
            if not data.get("running"):
                return None
            return data
        except Exception:
            return None

    def send_control_command(self, action: str, **kwargs: Any) -> None:
        payload = {"action": action, "ts": time.time(), **kwargs}
        tmp = self.config_dir / f".worker_control_{os.getpid()}.tmp"
        tmp.write_text(json.dumps(payload), encoding="utf-8")
        os.replace(tmp, self.control_path)

    def _poll_control_ipc(self) -> None:
        if not self.control_path.is_file():
            return
        try:
            cmd = json.loads(self.control_path.read_text(encoding="utf-8"))
            self.control_path.unlink(missing_ok=True)
        except Exception:
            return
        if not isinstance(cmd, dict):
            return
        action = str(cmd.get("action") or "").lower()
        if action == "pause":
            self._paused = True
            self.worker_state = "Paused"
            self.current_stage = "Paused"
        elif action == "resume":
            self._paused = False
            if self.worker_state == "Paused":
                self.worker_state = "Connected-Idle"
                self.current_stage = "Idle"
        elif action == "stop":
            self._stop_ev.set()
        elif action == "set_profile":
            mode = str(cmd.get("intensity") or "").lower()
            if mode in ("eco", "balanced", "performance", "custom"):
                self.set_profile(
                    mode,
                    cpu_limit_pct=cmd.get("cpu_limit_pct"),
                    ram_limit_mb=cmd.get("ram_limit_mb"),
                    max_threads=cmd.get("max_threads"),
                )
        elif action == "update":
            self.update_status = "Manual update triggered"
        self.write_status_snapshot()

    def _load_cfg(self) -> Dict[str, Any]:
        if self.cfg_path.is_file():
            try:
                return json.loads(self.cfg_path.read_text())
            except Exception:
                pass
        return {}

    def _save_cfg(self) -> None:
        self.cfg_path.write_text(json.dumps(self.cfg, indent=2))

    def log(self, event_type: str, msg: str, level: str = "INFO") -> None:
        ts = time.strftime("%Y-%m-%dT%H:%M:%S")
        line = f"[{ts}] [{level}] [{event_type}] {msg}\n"
        try:
            if self.log_path.is_file() and self.log_path.stat().st_size > 2 * 1024 * 1024:
                self.log_path.rename(self.log_path.with_suffix(".log.1"))
            with self.log_path.open("a", encoding="utf-8") as f:
                f.write(line)
        except Exception:
            pass
        if self._status_cb:
            self._status_cb(f"{event_type}: {msg}")

    def _ssl_ctx(self) -> ssl.SSLContext:
        ctx = ssl.create_default_context()
        ctx.minimum_version = ssl.TLSVersion.TLSv1_2
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        return ctx

    def _build_pinned_opener(
        self,
        expected_sha256: Optional[str] = None,
        allow_tofu: bool = False,
        captured_fp: Optional[List[str]] = None,
        expected_origin: Optional[Tuple[str, int]] = None,
    ) -> urllib.request.OpenerDirector:
        """Build a fail-closed HTTPS opener that pins the TLS cert and rejects redirects/HTTP."""
        pin = str(expected_sha256 if expected_sha256 is not None else (self.cfg.get("cert_sha256") or "")).strip().lower()
        if not pin and not allow_tofu:
            raise ssl.SSLError("Missing pinned controller TLS certificate SHA-256; re-pairing required")
        ssl_ctx = self._ssl_ctx()

        class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
            def _reject(handler_self, req, fp, code, headers, newurl=""):
                target = newurl or (headers.get("Location", "") if headers else "")
                raise urllib.error.HTTPError(
                    req.full_url,
                    code,
                    f"Redirect rejected for pinned worker request ({code} -> {target})",
                    headers,
                    fp,
                )

            def redirect_request(handler_self, req, fp, code, msg, headers, newurl):
                return handler_self._reject(req, fp, code, headers, newurl)

            def http_error_302(handler_self, req, fp, code, msg, headers):
                return handler_self._reject(req, fp, code, headers)

            http_error_301 = http_error_302
            http_error_303 = http_error_302
            http_error_307 = http_error_302
            http_error_308 = http_error_302

        class _RejectHTTPHandler(urllib.request.HTTPHandler):
            def http_open(handler_self, req: urllib.request.Request):
                raise urllib.error.URLError("Plaintext HTTP is disallowed for pinned worker requests")

        class _PinnedHTTPSConnection(http.client.HTTPSConnection):
            def connect(conn_self) -> None:
                super().connect()
                der = conn_self.sock.getpeercert(binary_form=True) if conn_self.sock else None
                if not der:
                    conn_self.close()
                    raise ssl.SSLError("Controller presented no TLS certificate")
                fp = hashlib.sha256(der).hexdigest().lower()
                if pin and fp != pin:
                    conn_self.close()
                    raise ssl.SSLError(
                        f"Controller TLS certificate mismatch! Expected {pin[:12]}..., got {fp[:12]}..."
                    )
                if captured_fp is not None:
                    captured_fp.clear()
                    captured_fp.append(fp)

        class _PinnedHTTPSHandler(urllib.request.HTTPSHandler):
            def https_open(handler_self, req: urllib.request.Request):
                parsed = urllib.parse.urlsplit(req.full_url)
                if parsed.scheme.lower() != "https":
                    raise urllib.error.URLError(f"Non-HTTPS scheme rejected: {parsed.scheme}")
                if expected_origin is not None:
                    exp_host, exp_port = expected_origin
                    req_host = (parsed.hostname or "").strip().lower()
                    req_port = parsed.port or 443
                    if req_host != str(exp_host).strip().lower() or int(req_port) != int(exp_port):
                        raise urllib.error.URLError(
                            f"Cross-origin request rejected: {req_host}:{req_port} != {exp_host}:{exp_port}"
                        )
                return handler_self.do_open(
                    lambda host, **kw: _PinnedHTTPSConnection(host, context=ssl_ctx, **kw),
                    req,
                )

        return urllib.request.build_opener(
            _NoRedirectHandler(),
            _RejectHTTPHandler(),
            _PinnedHTTPSHandler(context=ssl_ctx),
        )

    def _request_json(self, method: str, path: str, payload: Optional[Dict[str, Any]] = None, timeout: int = 15) -> Dict[str, Any]:
        host, port = str(self.cfg["host"]).strip(), int(self.cfg["port"])
        opener = self._build_pinned_opener(expected_origin=(host, port))
        url = f"https://{host}:{port}{path}"
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        req = urllib.request.Request(url, data=data, method=method)
        if data is not None:
            req.add_header("Content-Type", "application/json")
        if self.cfg.get("device_id") and self.cfg.get("auth_token"):
            req.add_header("X-PhotoStudio-Device", self.cfg["device_id"])
            req.add_header("X-PhotoStudio-Token", self.cfg["auth_token"])
        try:
            with opener.open(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.URLError as exc:
            if isinstance(exc.reason, ssl.SSLError):
                raise exc.reason
            raise

    def _post(self, path: str, payload: Dict[str, Any], timeout: int = 15) -> Dict[str, Any]:
        return self._request_json("POST", path, payload, timeout=timeout)

    def _ensure_models(self) -> None:
        limits = self.get_effective_limits()
        self.apply_thread_limits(limits["max_threads"])
        if self._yunet is None or self._sface is None:
            yn, sf = _find_models()
            self._yunet = cv2.FaceDetectorYN.create(str(yn), "", (320, 320), 0.70, 0.3, 5000)
            self._sface = cv2.FaceRecognizerSF.create(str(sf), "")

    def collect_hardware(self) -> Dict[str, Any]:
        vm = psutil.virtual_memory() if psutil is not None else None
        total_mb = round(vm.total / (1024 * 1024), 1) if vm is not None else 0.0
        avail_mb = round(vm.available / (1024 * 1024), 1) if vm is not None else 0.0
        isas = ["sse2"]
        cpu_model = platform.processor() or platform.machine()
        gpu_model = "CPU Worker"
        accel_backends = ["cpu"]
        if platform.system() == "Linux":
            try:
                cpuinfo = Path("/proc/cpuinfo").read_text(errors="ignore")
                for line in cpuinfo.splitlines():
                    if line.lower().startswith("model name") and ":" in line:
                        cpu_model = line.split(":", 1)[1].strip()
                    if line.lower().startswith("flags") and ":" in line:
                        fl = set(line.split(":", 1)[1].split())
                        for cand in ("sse4_2", "avx", "avx2", "fma"):
                            if cand in fl and cand not in isas:
                                isas.append(cand)
                        break
            except Exception:
                pass
        elif platform.system() == "Windows":
            try:
                import ctypes
                k32 = ctypes.windll.kernel32
                for feat_id, name in ((10, "sse2"), (38, "sse4_2"), (39, "avx"), (40, "avx2")):
                    try:
                        if k32.IsProcessorFeaturePresent(feat_id) and name not in isas:
                            isas.append(name)
                    except Exception:
                        pass
            except Exception:
                pass
        try:
            import onnxruntime as ort
            for prov in ort.get_available_providers():
                if prov == "OpenVINOExecutionProvider" and "openvino" not in accel_backends:
                    accel_backends.append("openvino")
                elif prov == "DmlExecutionProvider" and "directml" not in accel_backends:
                    accel_backends.append("directml")
                    gpu_model = "DirectML GPU + CPU"
        except Exception:
            pass
        batt_plugged: Optional[bool] = None
        batt_pct: Optional[float] = None
        try:
            batt = psutil.sensors_battery()
            if batt is not None:
                batt_plugged = bool(batt.power_plugged)
                batt_pct = round(float(batt.percent), 1)
        except Exception:
            pass
        phys_cores = (psutil.cpu_count(logical=False) if psutil is not None else None) or os.cpu_count() or 1
        log_threads = (psutil.cpu_count(logical=True) if psutil is not None else None) or os.cpu_count() or 1
        cpu_pct = round(psutil.cpu_percent(interval=0.05), 1) if psutil is not None else 0.0
        return {
            "device_name": platform.node() or "PhotoStudio-Worker",
            "os_name": platform.system(),
            "os_version": platform.release(),
            "cpu_vendor": "Intel" if "Intel" in cpu_model else "AMD" if "AMD" in cpu_model else "CPU",
            "cpu_model": cpu_model,
            "cpu_gen": "10th+" if ("10100" in cpu_model or "10" in cpu_model or "11" in cpu_model or "12" in cpu_model) else "Standard",
            "physical_cores": phys_cores,
            "logical_threads": log_threads,
            "arch": platform.machine(),
            "instruction_sets": isas,
            "total_ram_mb": total_mb,
            "avail_ram_mb": avail_mb,
            "gpu_model": gpu_model,
            "accel_backends": accel_backends,
            "storage_type": "SSD/Local",
            "storage_free_gb": round(shutil.disk_usage(Path.home()).free / (1024 ** 3), 1),
            "cpu_usage_pct": cpu_pct,
            "ac_power_plugged": batt_plugged,
            "battery_percent": batt_pct,
        }

    def pair(self, host: str, port: int, code: str, expected_cert_sha256: str = "") -> Dict[str, Any]:
        prev_host = self.cfg.get("host")
        prev_port = self.cfg.get("port")
        self.cfg["host"] = host.strip()
        self.cfg["port"] = int(port)
        captured_fp: List[str] = []
        try:
            clean_expected = expected_cert_sha256.strip().lower()
            opener = self._build_pinned_opener(
                expected_sha256=clean_expected,
                allow_tofu=not bool(clean_expected),
                captured_fp=captured_fp,
                expected_origin=(self.cfg["host"], int(self.cfg["port"])),
            )
            hw = self.collect_hardware()
            payload = {
                "code": code.strip(),
                "hardware": hw,
                "worker_version": WORKER_VERSION,
                "protocol_version": PROTOCOL_VERSION,
                "model_version": AI_MODEL_VERSION,
            }
            url = f"https://{self.cfg['host']}:{self.cfg['port']}/api/v1/pair"
            req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), method="POST")
            req.add_header("Content-Type", "application/json")
            with opener.open(req, timeout=15) as resp:
                res = json.loads(resp.read().decode("utf-8"))
        except Exception:
            if prev_host is not None:
                self.cfg["host"] = prev_host
            if prev_port is not None:
                self.cfg["port"] = prev_port
            raise

        fp = captured_fp[0] if captured_fp else ""
        if "auth_token" in res and fp:
            self.cfg["device_id"] = res["device_id"]
            self.cfg["auth_token"] = res["auth_token"]
            self.cfg["cert_sha256"] = fp
            self._save_cfg()
            self.log("paired", f"Paired with {host}:{port} as {res['device_id']} (TLS pinned)")
        return res

    @staticmethod
    def _parse_ver(v: str) -> tuple:
        try:
            return tuple(int(x) for x in str(v or "0").strip().lstrip("v").split(".")[:3])
        except Exception:
            return (0, 0, 0)

    def _report_update_status(self, status: str, error: Optional[str] = None, version: Optional[str] = None) -> None:
        self.update_status = status
        try:
            if self.cfg.get("auth_token"):
                self._post("/api/v1/updates/status", {
                    "status": status,
                    "error": error,
                    "worker_version": version or WORKER_VERSION,
                })
        except Exception:
            pass

    def _save_checkpoint(self, extra: Optional[Dict[str, Any]] = None) -> None:
        try:
            data = {
                "task_id": self.current_task_id,
                "person": self.current_person,
                "completed_items": self.completed_items,
                "total_items": self.total_items,
                "saved_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
            }
            if extra:
                data.update(extra)
            self.checkpoint_path.write_text(json.dumps(data, indent=2))
        except Exception:
            pass

    def check_and_apply_update(
        self,
        pubkey_pem: Optional[bytes] = None,
        stage_cb: Optional[Callable[[str], None]] = None,
        force: bool = False,
        spawn_updater: bool = True,
    ) -> Dict[str, Any]:
        """Full centralized update: check reqs -> manifest -> disk space -> download -> Ed25519 verify -> checkpoint -> wait batch -> separate updater + rollback."""
        def _stage(s: str, err: Optional[str] = None):
            self._report_update_status(s, error=err)
            if stage_cb:
                stage_cb(s)

        _stage("Checking system requirements")
        req = check_system_requirements()
        if req["overall"] == "Incompatible":
            _stage("Failed — Incompatible Python", err="Python < 3.10")
            return {"updated": False, "reason": "Incompatible Python < 3.10"}

        _stage("Checking controller manifest")
        manifest = self._request_json("GET", "/api/v1/updates/manifest")
        target_ver = str(manifest.get("worker_version") or "0.0.0")
        plat = "ubuntu_x64" if platform.system() == "Linux" else "windows_x64"
        pkg_info = manifest.get("packages", {}).get(plat)
        if not pkg_info:
            _stage("Up to date")
            return {"updated": False, "reason": f"No package for {plat}", "version": WORKER_VERSION}

        if not force and self._parse_ver(target_ver) <= self._parse_ver(WORKER_VERSION):
            self.update_available = False
            self.available_version = target_ver
            _stage("Up to date")
            return {"updated": False, "reason": "Already up to date", "version": WORKER_VERSION}

        self.update_available = True
        self.available_version = target_ver

        here = _worker_dir()
        free_mb = shutil.disk_usage(here).free / (1024 * 1024)
        need_mb = max(50.0, (pkg_info.get("size_bytes", 5 * 1024 * 1024) / (1024 * 1024)) * 3.0)
        if free_mb < need_mb:
            msg = f"Insufficient disk space ({free_mb:.1f} MB free, need {need_mb:.1f} MB)"
            _stage("Failed — Low disk space", err=msg)
            return {"updated": False, "reason": msg}

        if pubkey_pem is None:
            pk_file = here / "worker_ed25519_public.pem"
            if not pk_file.is_file():
                _stage("Failed — Missing Ed25519 key", err="Missing worker_ed25519_public.pem")
                return {"updated": False, "reason": "Missing Ed25519 public key"}
            pubkey_pem = pk_file.read_bytes()

        self.worker_state = "Updating"
        _stage(f"Downloading v{target_ver}")
        url = f"https://{self.cfg['host']}:{self.cfg['port']}/api/v1/updates/download/{plat}"
        req_http = urllib.request.Request(url, method="GET")
        req_http.add_header("X-PhotoStudio-Device", self.cfg["device_id"])
        req_http.add_header("X-PhotoStudio-Token", self.cfg["auth_token"])
        dl_ext = ".tar.gz" if plat == "ubuntu_x64" else ".zip"
        staging_root = self.tmp_dir.resolve()
        dl_path = (staging_root / f"update_{uuid.uuid4().hex[:12]}{dl_ext}").resolve()
        if dl_path.parent != staging_root:
            raise ValueError("Update download path escaped trusted staging directory")
        try:
            opener = self._build_pinned_opener(
                expected_origin=(str(self.cfg["host"]).strip(), int(self.cfg["port"]))
            )
            with opener.open(req_http, timeout=60) as resp:
                dl_path.write_bytes(resp.read())

            _stage("Verifying SHA-256 & Ed25519 signature")
            from cryptography.hazmat.primitives import serialization
            from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
            raw = dl_path.read_bytes()
            if hashlib.sha256(raw).hexdigest() != pkg_info["sha256"]:
                _stage("Failed — SHA-256 mismatch", err="SHA-256 mismatch")
                raise ValueError("Package SHA-256 mismatch")
            pub = serialization.load_pem_public_key(pubkey_pem)
            if not isinstance(pub, Ed25519PublicKey):
                raise ValueError("Invalid Ed25519 public key")
            pub.verify(base64.b64decode(pkg_info["signature"]), raw)
        except Exception:
            dl_path.unlink(missing_ok=True)
            raise

        _stage("Waiting for active batch & saving checkpoint")
        self._save_checkpoint({"pending_update_version": target_ver})
        with self._batch_lock:
            _stage("Saving rollback backup")
            rollback_dir = self.config_dir / "rollback"
            rollback_dir.mkdir(parents=True, exist_ok=True)
            if (here / "worker.py").is_file():
                shutil.copy2(here / "worker.py", rollback_dir / "worker.py.bak")
            (rollback_dir / "version.txt").write_text(WORKER_VERSION)

            _stage("Extracting update package")
            stage_dir = self.tmp_dir / f"stage_{uuid.uuid4().hex[:8]}"
            shutil.rmtree(stage_dir, ignore_errors=True)
            stage_dir.mkdir(parents=True, exist_ok=True)
            try:
                if plat == "ubuntu_x64":
                    if not hasattr(tarfile, "data_filter"):
                        raise RuntimeError("Python tarfile.data_filter is required for safe tar extraction")
                    with tarfile.open(dl_path, "r:gz") as tf:
                        tf.extractall(stage_dir, filter="data")
                else:
                    with zipfile.ZipFile(dl_path, "r") as zf:
                        stage_resolved = stage_dir.resolve()
                        for zi in zf.infolist():
                            norm_name = zi.filename.replace("\\", "/")
                            if (
                                norm_name.startswith("/")
                                or norm_name.startswith("//")
                                or ":" in norm_name.split("/")[0]
                                or ".." in norm_name.split("/")
                                or ((zi.external_attr >> 16) & 0o170000) == 0o120000
                            ):
                                raise ValueError(f"Unsafe archive member rejected: {zi.filename}")
                            dest_member = (stage_resolved / norm_name).resolve()
                            if stage_resolved not in dest_member.parents and dest_member != stage_resolved:
                                raise ValueError(f"Archive member escapes staging: {zi.filename}")
                        zf.extractall(stage_dir)

                # Locate extracted worker.py (either root or nested folder)
                extracted_root = stage_dir
                if not (extracted_root / "worker.py").is_file():
                    for sub in stage_dir.iterdir():
                        if sub.is_dir() and (sub / "worker.py").is_file():
                            extracted_root = sub
                            break

                updater_script = self.config_dir / "run_updater.py"
                marker_file = self.config_dir / "startup_ok.marker"
                marker_file.unlink(missing_ok=True)
                updater_code = (
                    "import os, shutil, subprocess, sys, time\n"
                    "from pathlib import Path\n"
                    f"parent_pid = {os.getpid()}\n"
                    f"src = Path({repr(str(extracted_root))})\n"
                    f"dst = Path({repr(str(here))})\n"
                    f"rb = Path({repr(str(rollback_dir))})\n"
                    f"marker = Path({repr(str(marker_file))})\n"
                    f"restart_args = {repr(sys.argv[1:])}\n"
                    "parent_exited = False\n"
                    "for _ in range(30):\n"
                    "    try:\n"
                    "        os.kill(parent_pid, 0)\n"
                    "        time.sleep(0.25)\n"
                    "    except OSError:\n"
                    "        parent_exited = True\n"
                    "        break\n"
                    "if not parent_exited:\n"
                    "    raise RuntimeError('Parent worker did not exit before file replacement')\n"
                    "try:\n"
                    "    for item in src.iterdir():\n"
                    "        target = dst / item.name\n"
                    "        if item.is_dir():\n"
                    "            shutil.copytree(item, target, dirs_exist_ok=True)\n"
                    "        else:\n"
                    "            shutil.copy2(item, target)\n"
                    "    proc = subprocess.Popen([sys.executable, str(dst / 'worker.py')] + restart_args)\n"
                    "    ready = False\n"
                    "    for _ in range(20):\n"
                    "        if marker.is_file():\n"
                    "            ready = True\n"
                    "            sys.exit(0)\n"
                    "        if proc.poll() is not None and proc.returncode != 0:\n"
                    "            raise RuntimeError('Restarted worker exited with error')\n"
                    "        time.sleep(0.4)\n"
                    "    if not ready:\n"
                    "        proc.terminate()\n"
                    "        raise RuntimeError('Restarted worker did not become ready')\n"
                    "except Exception:\n"
                    "    if (rb / 'worker.py.bak').is_file():\n"
                    "        shutil.copy2(rb / 'worker.py.bak', dst / 'worker.py')\n"
                    "    subprocess.Popen([sys.executable, str(dst / 'worker.py')] + restart_args)\n"
                )
                updater_script.write_text(updater_code, encoding="utf-8")
                _stage(f"Completed (v{target_ver} ready)")
                self.log("update_verified", f"Verified & staged v{target_ver}; external updater prepared")
                if spawn_updater and self._running:
                    self._stop_ev.set()
                    subprocess.Popen([sys.executable, str(updater_script)], start_new_session=True)
                return {
                    "updated": True,
                    "version": target_ver,
                    "rollback_saved": True,
                    "updater_script": str(updater_script),
                }
            except Exception as exc:
                self.rollback_update()
                _stage("Rolled back after error", err=str(exc))
                raise RuntimeError(f"Update failed and rolled back: {exc}")

    def rollback_update(self) -> bool:
        rb = self.config_dir / "rollback" / "worker.py.bak"
        target = _worker_dir() / "worker.py"
        if rb.is_file() and target.parent.exists():
            shutil.copy2(rb, target)
            self.log("rollback", "Restored previous worker version from rollback backup", level="WARNING")
            return True
        return False

    def _process_job(self, job: Dict[str, Any]) -> List[Dict[str, Any]]:
        self._ensure_models()
        limits = self.get_effective_limits()
        items = job.get("items", [])
        self.current_person = str(job.get("person_name") or "—")
        self.current_task_id = str(job.get("task_id") or "—")
        self.current_task_name = f"Scanning {self.current_person}"
        self.current_stage = "Processing"
        self.worker_state = "Processing"
        self.total_items = len(items)
        self.completed_items = 0
        t0 = time.perf_counter()
        out_results = []
        delay = float(limits["delay_sec"])
        for item in items:
            if self._stop_ev.is_set():
                break
            while self._paused and not self._stop_ev.is_set():
                self.worker_state = "Paused"
                self.current_stage = "Paused"
                time.sleep(0.25)
            # Process-tree resource enforcement (RAM recovery + CPU duty-cycle backpressure)
            self._enforcer.enforce_step(
                limits,
                self._stop_ev,
                lambda: self._paused,
                on_release_cache_fn=self._release_models,
            )
            self.worker_state = "Processing"
            self.current_stage = "Processing"
            if delay > 0:
                time.sleep(delay)
            b64 = item.get("jpeg_b64")
            if not b64:
                continue
            arr = np.frombuffer(base64.b64decode(b64), dtype=np.uint8)
            bgr = cv2.imdecode(arr, cv2.IMREAD_COLOR)
            if bgr is None:
                continue
            h, w = bgr.shape[:2]
            self._yunet.setInputSize((w, h))
            _, raw = self._yunet.detect(bgr)
            faces_out = []
            if raw is not None:
                for fidx, row in enumerate(raw):
                    fx, fy, fw, fh = int(row[0]), int(row[1]), int(row[2]), int(row[3])
                    det_score = float(row[14])
                    aligned = self._sface.alignCrop(bgr, row)
                    feat = self._sface.feature(aligned).flatten().astype(np.float32)
                    norm = float(np.linalg.norm(feat))
                    if norm <= 1e-6:
                        continue
                    emb = feat / norm
                    faces_out.append({
                        "face_idx": fidx,
                        "x": fx, "y": fy, "w": fw, "h": fh,
                        "det_score": det_score,
                        "quality_ok": fw >= 36 and fh >= 36 and det_score >= 0.70,
                        "quality_score": round(min(1.0, det_score), 4),
                        "orientation": "front",
                        "embedding_b64": base64.b64encode(emb.tobytes()).decode("ascii"),
                    })
            out_results.append({
                "media_id": item["media_id"],
                "rel_path": item["rel_path"],
                "faces": faces_out,
            })
            rel = str(item.get("rel_path", "")).lower()
            if rel.endswith((".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v", ".3gp")):
                self.videos_processed += 1
            else:
                self.photos_processed += 1
            self.completed_items += 1
            el = max(0.01, time.perf_counter() - t0)
            self.elapsed_sec = round(el, 1)
            self.speed_ips = round(self.completed_items / el, 2)
            rem = max(0, self.total_items - self.completed_items)
            self.eta_sec = round(rem / self.speed_ips, 1) if self.speed_ips > 0 else None
        return out_results

    def run_once(self) -> bool:
        self._poll_control_ipc()
        try:
            (self.config_dir / "startup_ok.marker").write_text(time.strftime("%Y-%m-%dT%H:%M:%S"))
        except Exception:
            pass
        self.apply_thread_limits()
        vm = psutil.virtual_memory()
        cpu_pct = round(psutil.cpu_percent(interval=0.05), 1)
        ram_mb = round(psutil.Process(os.getpid()).memory_info().rss / (1024 * 1024), 1)
        free_gb = round(shutil.disk_usage(_worker_dir()).free / (1024 ** 3), 1)
        limits = self.get_effective_limits()
        directives = self._post("/api/v1/heartbeat", {
            "avail_ram_mb": round(vm.available / (1024 * 1024), 1),
            "cpu_usage_pct": cpu_pct,
            "worker_ram_mb": ram_mb,
            "storage_free_gb": free_gb,
            "worker_version": WORKER_VERSION,
            "update_status": self.update_status,
            "worker_state": self.worker_state,
            "operating_mode": limits["mode"],
            "cpu_limit_pct": limits["cpu_limit_pct"],
            "ram_limit_mb": limits["ram_limit_mb"],
            "requested_limits": self.get_requested_limits(),
            "enforcement": self.get_enforcement_status(),
            "ac_power_only": self.pause_on_battery,
            "supported_tasks": self.allowed_tasks,
            "current_task_id": self.current_task_id if self.current_task_id != "—" else None,
            "current_person": self.current_person if self.current_person != "—" else None,
            "requirements": check_system_requirements(),
        })
        self.connection_status = "Connected"
        self.last_heartbeat_at = time.strftime("%H:%M:%S")
        nt = directives.get("next_task")
        self.next_task_label = f"{nt['person_name']} ({nt['task_id']})" if nt else "—"

        if directives.get("revoked"):
            self.worker_state = "Disconnected"
            self.connection_status = "Revoked"
            self.log("revoked", "Controller revoked device access", level="ERROR")
            self._stop_ev.set()
            return False

        # Handle automatic / requested updates safely between batches
        now_ts = time.time()
        should_check_upd = directives.get("update_requested") or (
            self.update_mode == "auto" and (now_ts - self._last_update_check_ts >= 300.0)
        )
        if directives.get("update_available"):
            self.update_available = True
            self.available_version = str(directives.get("target_version") or "")
            if self.update_mode == "notify" and not directives.get("update_requested"):
                self.update_status = f"Update v{self.available_version} available"
        if should_check_upd:
            self._last_update_check_ts = now_ts
            try:
                upd = self.check_and_apply_update(force=bool(directives.get("update_requested")))
                if upd.get("updated"):
                    return False
            except Exception as uex:
                self.log("update_error", str(uex), level="WARNING")

        if self._paused or directives.get("paused"):
            self.worker_state = "Paused"
            self.current_stage = "Paused"
            return False

        # Power & host-activity guards (important for Windows laptops)
        if self.pause_on_battery:
            try:
                batt = psutil.sensors_battery()
                if batt is not None and batt.power_plugged is False:
                    self.worker_state = "Battery-Paused"
                    self.current_stage = "On Battery (AC Required)"
                    return False
            except Exception:
                pass
        if self.idle_only and cpu_pct > 35.0:
            self.worker_state = "Active-Use-Paused"
            self.current_stage = f"Waiting for Idle (CPU {cpu_pct:.0f}%)"
            return False

        # Cooling period enforcement (counts actual processing time, keeps heartbeats alive)
        work_limit_s = max(0.05, float(directives.get("cooling_work_min", 180)) * 60.0)
        break_s = max(0.05, float(directives.get("cooling_break_min", 10)) * 60.0)
        if self._cooling_until_ts > now_ts:
            self.worker_state = "Cooling"
            self.current_stage = "Cooling Break"
            self.cooling_remaining_sec = max(1, int(self._cooling_until_ts - now_ts))
            return False
        if self._cooling_until_ts > 0.0 and now_ts >= self._cooling_until_ts:
            self._cooling_until_ts = 0.0
            self._active_work_sec = 0.0
            self.cooling_remaining_sec = 0
        if self._active_work_sec >= work_limit_s:
            self._cooling_until_ts = now_ts + break_s
            self.worker_state = "Cooling"
            self.current_stage = "Cooling Break"
            self.cooling_remaining_sec = int(break_s)
            return False

        self.worker_state = "Connected-Idle"
        self.current_stage = "Polling"
        lease = self._post("/api/v1/jobs/lease", {})
        job = lease.get("job")
        if not job:
            return False

        self.worker_state = "Assigned"
        self.current_stage = "Transferring"
        self.log("job_leased", f"Processing {len(job.get('items', []))} items for {job.get('person_name')}")
        batch_t0 = time.monotonic()
        job_id = str(job.get("job_id") or "")
        if job_id and job_id in self._submitted_job_ids:
            self.log("job_dedup", f"Skipping duplicate job_id {job_id} already submitted")
            return False
        with self._batch_lock:
            self._in_batch = True
            try:
                results = self._process_job(job)
                self.worker_state = "Uploading"
                self.current_stage = "Uploading"
                ack = self._post("/api/v1/jobs/submit", {
                    "job_id": job_id,
                    "model_version": AI_MODEL_VERSION,
                    "results": results,
                })
                if job_id and ack.get("acknowledged", True):
                    self._submitted_job_ids.add(job_id)
                self.worker_state = "Verifying"
                self.current_stage = "Verifying"
                self.last_submit_at = time.strftime("%H:%M:%S")
                self.log("job_submitted", f"Job {job_id} acknowledged={ack.get('acknowledged')} committed={ack.get('committed')}")
            except ResourceLimitExceeded as rle:
                self.current_stage = "Resource Limit Recovery"
                self.log("resource_limit_exceeded", str(rle), level="WARNING")
                return False
            finally:
                self._active_work_sec += max(0.0, time.monotonic() - batch_t0)
                self._in_batch = False
                self.current_task_name = "Idle"
                self.current_stage = "Idle"
                self.eta_sec = None
                self.worker_state = "Connected-Idle"
        return True

    def _try_recover_controller_host(self) -> bool:
        """Attempt UDP LAN discovery or fallback_hosts recovery when controller IP changes."""
        expected_fp = str(self.cfg.get("cert_sha256") or "").lower()
        candidates: List[Tuple[str, int]] = []
        try:
            for d in discover_controllers(timeout_sec=1.5):
                if d.get("host") and d.get("port"):
                    candidates.append((str(d["host"]), int(d["port"])))
        except Exception:
            pass
        for fh in self.cfg.get("fallback_hosts") or []:
            if fh:
                candidates.append((str(fh), int(self.cfg.get("port", 8767))))
        if not expected_fp:
            return False
        for chost, cport in candidates:
            if chost == self.cfg.get("host") and cport == int(self.cfg.get("port", 8767)):
                continue
            try:
                opener = self._build_pinned_opener(
                    expected_sha256=expected_fp,
                    expected_origin=(chost, int(cport)),
                )
                req = urllib.request.Request(f"https://{chost}:{cport}/api/v1/health", method="GET")
                with opener.open(req, timeout=5) as resp:
                    if resp.status != 200:
                        continue
                self.cfg["host"] = chost
                self.cfg["port"] = cport
                self._save_cfg()
                self.log("host_recovered", f"Updated controller host to {chost}:{cport}")
                return True
            except Exception:
                continue
        return False

    def start_loop(self) -> None:
        self._running = True
        self._stop_ev.clear()
        self.write_status_snapshot()
        while not self._stop_ev.is_set():
            try:
                did_work = self.run_once()
                self._consecutive_net_failures = 0
                self.write_status_snapshot()
                if self.worker_state == "Cooling":
                    time.sleep(min(30.0, max(1.0, float(self.cooling_remaining_sec))))
                else:
                    time.sleep(0.2 if did_work else 3.0)
            except Exception as e:
                self.worker_state = "Failed" if "certificate" in str(e).lower() else "Disconnected"
                self.connection_status = "Disconnected"
                self.log("error", str(e), level="WARNING")
                self.write_status_snapshot()
                self._consecutive_net_failures += 1
                if self._consecutive_net_failures >= 3 and "certificate" not in str(e).lower():
                    if self._try_recover_controller_host():
                        self._consecutive_net_failures = 0
                time.sleep(5.0)
        self._running = False
        self.write_status_snapshot()

    def stop(self) -> None:
        self._stop_ev.set()
        self._enforcer.close()
        self.write_status_snapshot()
        shutil.rmtree(self.tmp_dir, ignore_errors=True)


def _set_autostart(enabled: bool) -> None:
    if platform.system() == "Linux":
        autostart = Path.home() / ".config" / "autostart" / "photostudio-worker.desktop"
        if enabled:
            autostart.parent.mkdir(parents=True, exist_ok=True)
            autostart.write_text(
                f"[Desktop Entry]\nType=Application\nName=PhotoStudio Worker\n"
                f"Exec=python3 \"{Path(__file__).resolve()}\" --headless\nX-GNOME-Autostart-enabled=true\n"
            )
        else:
            autostart.unlink(missing_ok=True)
    elif platform.system() == "Windows":
        try:
            import winreg
            key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run", 0, winreg.KEY_SET_VALUE)
            if enabled:
                winreg.SetValueEx(key, "PhotoStudioWorker", 0, winreg.REG_SZ, f'pythonw "{Path(__file__).resolve()}" --headless')
            else:
                try:
                    winreg.DeleteValue(key, "PhotoStudioWorker")
                except FileNotFoundError:
                    pass
        except Exception:
            pass


def main():
    parser = argparse.ArgumentParser(description="PhotoStudio Worker")
    parser.add_argument("--pair", help="Controller IP:PORT")
    parser.add_argument("--code", help="Pairing code")
    parser.add_argument("--headless", action="store_true", help="Run headless without GUI")
    args = parser.parse_args()

    client = WorkerClient()
    if args.pair and args.code:
        host, _, port = args.pair.partition(":")
        res = client.pair(host, int(port or 8765), args.code)
        print("Paired:", res)
        if not args.headless:
            return

    if args.headless:
        client.start_loop()
        return

    import tkinter as tk
    from tkinter import messagebox, scrolledtext, ttk

    root = tk.Tk()
    root.title(f"PhotoStudio Worker v{WORKER_VERSION}")
    root.geometry("760x680")
    root.configure(bg="#171815")

    tk.Label(
        root, text=f"PhotoStudio AI Worker  ·  {platform.node()} (v{WORKER_VERSION})",
        fg="#D4AF37", bg="#171815", font=("Sans", 14, "bold"),
    ).pack(pady=(10, 4))

    card = tk.Frame(root, bg="#25271F", bd=1, relief="solid", padx=12, pady=8)
    card.pack(fill="x", padx=16, pady=4)

    tk.Label(card, text="Controller IP:Port", fg="#BDB76B", bg="#25271F").grid(row=0, column=0, sticky="w", pady=3)
    e_host = tk.Entry(card, width=28, bg="#171815", fg="#FDFBD4", insertbackground="#FDFBD4")
    e_host.insert(0, f"{client.cfg.get('host', '192.168.1.5')}:{client.cfg.get('port', 8765)}")
    e_host.grid(row=0, column=1, padx=8, pady=3)

    tk.Label(card, text="Pairing Code", fg="#BDB76B", bg="#25271F").grid(row=1, column=0, sticky="w", pady=3)
    e_code = tk.Entry(card, width=28, bg="#171815", fg="#FDFBD4", insertbackground="#FDFBD4")
    e_code.grid(row=1, column=1, padx=8, pady=3)

    def do_discover():
        found = discover_controllers()
        if not found:
            messagebox.showinfo("Discovery", "No controllers responded to UDP broadcast. Enter IP:Port manually (e.g. 192.168.1.5:8765).")
            return
        c0 = found[0]
        e_host.delete(0, tk.END)
        e_host.insert(0, f"{c0['ip']}:{c0['port']}")
        messagebox.showinfo("Controller Found", f"Found {c0['name']} (v{c0['version']}) at {c0['ip']}:{c0['port']}")

    tk.Button(card, text="Auto-Discover", command=do_discover, bg="#D4AF37", fg="#171815").grid(row=0, column=2, padx=4)

    # Telemetry Grid + Hardware Acceleration Summary
    tele_card = tk.Frame(root, bg="#25271F", bd=1, relief="solid", padx=12, pady=8)
    tele_card.pack(fill="x", padx=16, pady=4)

    hw_init = client.hw_summary
    isas_txt = ", ".join(s.upper() for s in hw_init.get("instruction_sets", ["sse2"]))
    accel_txt = "/".join(hw_init.get("accel_backends", ["cpu"]))
    hw_line_txt = f"Hardware: {hw_init.get('cpu_model', 'CPU')} ({hw_init.get('physical_cores')}C/{hw_init.get('logical_threads')}T) · ISA: {isas_txt} · Accel: {accel_txt}"

    status_var = tk.StringVar(value=f"State: {client.worker_state}  |  Controller: {client.connection_status}")
    hw_var = tk.StringVar(value=hw_line_txt)
    task_var = tk.StringVar(value="Task: Idle (—)  |  Person: —  |  Stage: Idle")
    counts_var = tk.StringVar(value="Processed: 0/0 (0%)  |  Rem: 0  |  Photos: 0  |  Videos: 0")
    perf_var = tk.StringVar(value="Speed: 0.0/s  |  Elapsed: 0.0s  |  ETA: —  |  Cooling: —")
    sys_var = tk.StringVar(value="CPU: 0%  |  RAM: 0 MB  |  Storage Free: 0 GB  |  Deps: Checking…")
    sync_var = tk.StringVar(value="Last Heartbeat: —  |  Last Submit: —  |  Next Task: —  |  Update: Up to date")

    tk.Label(tele_card, textvariable=status_var, fg="#D4AF37", bg="#25271F", font=("Sans", 10, "bold"), anchor="w").pack(fill="x", pady=1)
    tk.Label(tele_card, textvariable=hw_var, fg="#A3E635", bg="#25271F", font=("Sans", 8), anchor="w").pack(fill="x", pady=1)
    tk.Label(tele_card, textvariable=task_var, fg="#FDFBD4", bg="#25271F", anchor="w").pack(fill="x", pady=1)
    tk.Label(tele_card, textvariable=counts_var, fg="#FDFBD4", bg="#25271F", anchor="w").pack(fill="x", pady=1)
    prog = ttk.Progressbar(tele_card, orient="horizontal", length=680, mode="determinate")
    prog.pack(fill="x", pady=4)
    tk.Label(tele_card, textvariable=perf_var, fg="#BDB76B", bg="#25271F", font=("Sans", 9), anchor="w").pack(fill="x", pady=1)
    tk.Label(tele_card, textvariable=sys_var, fg="#BDB76B", bg="#25271F", font=("Sans", 9), anchor="w").pack(fill="x", pady=1)
    tk.Label(tele_card, textvariable=sync_var, fg="#BDB76B", bg="#25271F", font=("Sans", 9), anchor="w").pack(fill="x", pady=1)

    req_overall = [check_system_requirements()["overall"]]

    def refresh_ui():
        cpu = psutil.cpu_percent(interval=None)
        ram = psutil.Process(os.getpid()).memory_info().rss / (1024 * 1024)
        free_gb = shutil.disk_usage(_worker_dir()).free / (1024 ** 3)
        ext = None if client._running else client.read_external_status()
        if ext:
            lims = ext.get("limits", client.get_effective_limits())
            total_it = int(ext.get("total_items", 0))
            comp_it = int(ext.get("completed_items", 0))
            rem = max(0, total_it - comp_it)
            pct = int((comp_it * 100) / total_it) if total_it > 0 else 0
            eta_s = f"{float(ext['eta_sec']):.0f}s" if ext.get("eta_sec") is not None else "—"
            cool_s = f"{int(ext.get('cooling_remaining_sec', 0))}s" if int(ext.get("cooling_remaining_sec", 0)) > 0 else "—"
            enf = ext.get("enforcement") or client.get_enforcement_status()
            enf_tag = enf.get("label", "Best-Effort Mode")
            cpu_prefix = "" if enf.get("cpu_enforced") else "Target "
            status_var.set(f"State: {ext.get('worker_state')} (Headless PID {ext.get('pid')})  |  Controller: {ext.get('connection_status')}  |  Profile: {str(lims.get('mode', 'balanced')).title()} ({cpu_prefix}{lims.get('cpu_limit_pct')}% CPU · {enf_tag})  |  v{WORKER_VERSION}")
            task_var.set(f"Task: {ext.get('current_task_name')} ({ext.get('current_task_id')})  |  Person: {ext.get('current_person')}  |  Stage: {ext.get('current_stage')}")
            counts_var.set(f"Processed: {comp_it}/{total_it} ({pct}%)  |  Rem: {rem}  |  Photos: {ext.get('photos_processed', 0)}  |  Videos: {ext.get('videos_processed', 0)}")
            perf_var.set(f"Speed: {float(ext.get('speed_ips', 0.0)):.1f}/s  |  Elapsed: {float(ext.get('elapsed_sec', 0.0)):.1f}s  |  ETA: {eta_s}  |  Cooling: {cool_s}")
            sys_var.set(f"CPU: {cpu:.0f}%  |  RAM: {ram:.1f}/{lims.get('ram_limit_mb')} MB  |  Threads: {lims.get('max_threads')}  |  Storage Free: {free_gb:.1f} GB  |  Deps: {req_overall[0]}")
            sync_var.set(f"Heartbeat: {ext.get('last_heartbeat_at')}  |  Last Submit: {ext.get('last_submit_at')}  |  Next: {ext.get('next_task_label')}  |  Update: {ext.get('update_status')}")
            if total_it > 0:
                prog["maximum"] = total_it
                prog["value"] = comp_it
        else:
            rem = max(0, client.total_items - client.completed_items)
            pct = int((client.completed_items * 100) / client.total_items) if client.total_items > 0 else 0
            eta_s = f"{client.eta_sec:.0f}s" if client.eta_sec is not None else "—"
            cool_s = f"{client.cooling_remaining_sec}s" if client.cooling_remaining_sec > 0 else "—"
            lims = client.get_effective_limits()
            enf = client.get_enforcement_status()
            enf_tag = enf.get("label", "Best-Effort Mode")
            cpu_prefix = "" if enf.get("cpu_enforced") else "Target "
            status_var.set(f"State: {client.worker_state}  |  Controller: {client.connection_status}  |  Profile: {lims['mode'].title()} ({cpu_prefix}{lims['cpu_limit_pct']}% CPU · {enf_tag})  |  v{WORKER_VERSION}")
            task_var.set(f"Task: {client.current_task_name} ({client.current_task_id})  |  Person: {client.current_person}  |  Stage: {client.current_stage}")
            counts_var.set(f"Processed: {client.completed_items}/{client.total_items} ({pct}%)  |  Rem: {rem}  |  Photos: {client.photos_processed}  |  Videos: {client.videos_processed}")
            perf_var.set(f"Speed: {client.speed_ips:.1f}/s  |  Elapsed: {client.elapsed_sec:.1f}s  |  ETA: {eta_s}  |  Cooling: {cool_s}")
            sys_var.set(f"CPU: {cpu:.0f}%  |  RAM: {ram:.1f}/{lims['ram_limit_mb']} MB  |  Threads: {lims['max_threads']}  |  Storage Free: {free_gb:.1f} GB  |  Deps: {req_overall[0]}")
            sync_var.set(f"Heartbeat: {client.last_heartbeat_at}  |  Last Submit: {client.last_submit_at}  |  Next: {client.next_task_label}  |  Update: {client.update_status}")
            if client.total_items > 0:
                prog["maximum"] = client.total_items
                prog["value"] = client.completed_items
        root.after(1000, refresh_ui)

    client._status_cb = lambda m: None

    # Intensity & Update Mode selectors
    opts_row = tk.Frame(root, bg="#171815")
    opts_row.pack(fill="x", padx=16, pady=4)
    tk.Label(opts_row, text="Profile:", fg="#BDB76B", bg="#171815").pack(side="left")
    intensity_var = tk.StringVar(value=client.intensity)

    def on_profile_change():
        val = intensity_var.get()
        client.intensity = val
        client.cfg["intensity"] = val
        client._save_cfg()
        client.apply_thread_limits()
        if not client._running and client.read_external_status():
            client.send_control_command("set_profile", intensity=val)

    for mode_lbl in ("eco", "balanced", "performance", "custom"):
        tk.Radiobutton(
            opts_row, text=mode_lbl.title(), variable=intensity_var, value=mode_lbl,
            command=on_profile_change,
            bg="#171815", fg="#FDFBD4", selectcolor="#25271F",
        ).pack(side="left", padx=3)

    tk.Label(opts_row, text="  Updates:", fg="#BDB76B", bg="#171815").pack(side="left")
    upd_mode_var = tk.StringVar(value=client.update_mode)
    for um in ("auto", "notify", "manual"):
        tk.Radiobutton(
            opts_row, text=um.title(), variable=upd_mode_var, value=um,
            command=lambda: (setattr(client, "update_mode", upd_mode_var.get()), client.cfg.__setitem__("update_mode", upd_mode_var.get()), client._save_cfg()),
            bg="#171815", fg="#FDFBD4", selectcolor="#25271F",
        ).pack(side="left", padx=3)

    btns = tk.Frame(root, bg="#171815")
    btns.pack(pady=8)

    def do_connect():
        if client.read_external_status():
            client.send_control_command("resume")
            status_var.set("Attached to running Headless Worker (IPC Resume sent)")
            return
        h, _, p = e_host.get().partition(":")
        if e_code.get().strip():
            try:
                r = client.pair(h, int(p or 8767), e_code.get())
                messagebox.showinfo("Paired", f"Device ID: {r.get('device_id')}")
            except Exception as ex:
                messagebox.showerror("Pairing Error", str(ex))
                return
        if not client._running:
            threading.Thread(target=client.start_loop, daemon=True).start()
            status_var.set("Connecting…  |  Controller: Connecting")

    def do_pause():
        ext = None if client._running else client.read_external_status()
        if ext:
            next_pause = not bool(ext.get("paused"))
            client.send_control_command("pause" if next_pause else "resume")
            status_var.set(f"Sent {'Pause' if next_pause else 'Resume'} IPC command to Headless PID {ext.get('pid')}")
            return
        client._paused = not client._paused
        if client._paused:
            client.worker_state = "Paused"
            status_var.set(f"State: Paused  |  Controller: {client.connection_status}")
        elif not client._running or client.connection_status != "Connected":
            client.worker_state = "Disconnected" if not client._running else "Connecting"
            status_var.set(f"State: {client.worker_state}  |  Controller: {client.connection_status}")
        else:
            client.worker_state = "Connected-Idle"
            status_var.set(f"State: {client.worker_state}  |  Controller: {client.connection_status}")

    def do_logs():
        win = tk.Toplevel(root)
        win.title("Worker Logs")
        win.geometry("620x360")
        txt = scrolledtext.ScrolledText(win, bg="#121212", fg="#F1F5F9")
        txt.pack(fill="both", expand=True)
        txt.insert("1.0", client.log_path.read_text() if client.log_path.is_file() else "No logs yet.")

    def do_update():
        try:
            r = client.check_and_apply_update()
            messagebox.showinfo("Worker Update", json.dumps(r, indent=2))
        except Exception as ex:
            messagebox.showerror("Update Error", str(ex))

    def do_test_conn():
        h, _, p = e_host.get().partition(":")
        diag = diagnose_connection(h, int(p or 8767), client.cfg.get("cert_sha256", ""))
        lines = "\n".join(f"[{st}] {name}: {msg}" for name, st, msg in diag["steps"])
        if diag["hints"]:
            lines += "\n\nSuggested Solutions:\n" + "\n".join(diag["hints"])
        messagebox.showinfo("Pre-Pairing Connection Diagnostics", lines)

    def do_check_reqs():
        req = check_system_requirements()
        req_overall[0] = req["overall"]
        plan = build_install_plan(req)
        if not plan:
            messagebox.showinfo("Requirements Ready", f"Overall Status: {req['overall']}\nAll dependencies verified.")
            return
        # Explicit Permission-Based Installation Dialog with live output
        dlg = tk.Toplevel(root)
        dlg.title("Dependency Installation Approval")
        dlg.geometry("580x400")
        dlg.configure(bg="#121212")
        msg = "\n".join(f"• {p['name']} ({p['size_mb']} MB, {p['source']}): {p['reason']}\n  Cmd: {' '.join(p['cmd'])}" for p in plan)
        tk.Label(dlg, text="Missing Dependencies Detected:", fg="#F1F5F9", bg="#121212", font=("Sans", 11, "bold")).pack(pady=6)
        txt = scrolledtext.ScrolledText(dlg, height=14, bg="#242424", fg="#F1F5F9")
        txt.pack(fill="both", expand=True, padx=10, pady=4)
        txt.insert("1.0", msg + "\n")

        def run_install():
            def _safe_log(msg: str):
                try:
                    if dlg.winfo_exists():
                        txt.insert(tk.END, msg)
                except tk.TclError:
                    pass

            def worker_inst():
                res = execute_install_plan(plan, log_cb=lambda l: root.after(0, _safe_log, l + "\n"))
                req_overall[0] = res["post_requirements"]["overall"]
                root.after(0, _safe_log, f"\nDone! Installed: {res['installed']}, Failed: {res['failed']}, Status: {req_overall[0]}\n")
            threading.Thread(target=worker_inst, daemon=True).start()

        row = tk.Frame(dlg, bg="#121212")
        row.pack(pady=6)
        tk.Button(row, text="Install All Required Dependencies", command=run_install, bg="#818CF8", fg="#fff").pack(side="left", padx=6)
        tk.Button(row, text="Close / Cancel", command=dlg.destroy, bg="#242424", fg="#fff").pack(side="left", padx=6)

    def do_settings():
        dlg = tk.Toplevel(root)
        dlg.title("Custom Limits & Windows Startup")
        dlg.geometry("420x320")
        dlg.configure(bg="#171815")
        vars_map = {
            "cpu": tk.IntVar(value=client.cpu_limit_pct),
            "ram": tk.IntVar(value=client.ram_limit_mb),
            "threads": tk.IntVar(value=client.max_threads),
            "idle": tk.BooleanVar(value=client.idle_only),
            "battery": tk.BooleanVar(value=client.pause_on_battery),
            "autostart": tk.BooleanVar(value=bool(client.cfg.get("autostart_enabled", False))),
        }
        rows = [("Max CPU (%):", vars_map["cpu"]), ("Max RAM (MB):", vars_map["ram"]), ("Max Threads (1-8):", vars_map["threads"])]
        for idx, (lbl, v) in enumerate(rows):
            tk.Label(dlg, text=lbl, fg="#FDFBD4", bg="#171815").grid(row=idx, column=0, sticky="w", padx=12, pady=6)
            tk.Entry(dlg, textvariable=v, bg="#25271F", fg="#FDFBD4", width=12).grid(row=idx, column=1, padx=8, pady=6)
        tk.Checkbutton(dlg, text="Pause when host CPU > 35% (Idle-Only)", variable=vars_map["idle"], bg="#171815", fg="#FDFBD4", selectcolor="#25271F").grid(row=3, columnspan=2, sticky="w", padx=12, pady=4)
        tk.Checkbutton(dlg, text="Pause on battery power (AC only)", variable=vars_map["battery"], bg="#171815", fg="#FDFBD4", selectcolor="#25271F").grid(row=4, columnspan=2, sticky="w", padx=12, pady=4)
        tk.Checkbutton(dlg, text="Start automatically at login", variable=vars_map["autostart"], bg="#171815", fg="#FDFBD4", selectcolor="#25271F").grid(row=5, columnspan=2, sticky="w", padx=12, pady=4)

        def save_limits():
            client.cpu_limit_pct = max(15, min(100, int(vars_map["cpu"].get())))
            client.ram_limit_mb = max(512, min(8192, int(vars_map["ram"].get())))
            client.max_threads = max(1, min(8, int(vars_map["threads"].get())))
            client.idle_only = bool(vars_map["idle"].get())
            client.pause_on_battery = bool(vars_map["battery"].get())
            auto_en = bool(vars_map["autostart"].get())
            _set_autostart(auto_en)
            client.cfg.update({
                "cpu_limit_pct": client.cpu_limit_pct,
                "ram_limit_mb": client.ram_limit_mb,
                "max_threads": client.max_threads,
                "idle_only": client.idle_only,
                "pause_on_battery": client.pause_on_battery,
                "autostart_enabled": auto_en,
            })
            client._save_cfg()
            dlg.destroy()

        tk.Button(dlg, text="Save Settings", command=save_limits, bg="#D4AF37", fg="#171815").grid(row=6, column=0, padx=12, pady=12)
        tk.Button(dlg, text="Cancel", command=dlg.destroy, bg="#25271F", fg="#FDFBD4").grid(row=6, column=1, padx=12, pady=12)

    def do_unpair():
        client.stop()
        for k in ("device_id", "auth_token", "cert_sha256"):
            client.cfg.pop(k, None)
        client._save_cfg()
        client.worker_state = "Disconnected"
        client.connection_status = "Not Paired"
        messagebox.showinfo("Unpaired", "Local worker credentials cleared.")

    tk.Button(btns, text="Connect / Reconnect", command=do_connect, bg="#D4AF37", fg="#171815", padx=10).grid(row=0, column=0, padx=4, pady=3)
    tk.Button(btns, text="Pause / Resume", command=do_pause, bg="#25271F", fg="#FDFBD4", padx=10).grid(row=0, column=1, padx=4, pady=3)
    tk.Button(btns, text="Disconnect", command=client.stop, bg="#25271F", fg="#FDFBD4", padx=10).grid(row=0, column=2, padx=4, pady=3)
    tk.Button(btns, text="Diagnostics", command=do_test_conn, bg="#25271F", fg="#FDFBD4", padx=10).grid(row=1, column=0, padx=4, pady=3)
    tk.Button(btns, text="Repair / Install Deps", command=do_check_reqs, bg="#25271F", fg="#FDFBD4", padx=10).grid(row=1, column=1, padx=4, pady=3)
    tk.Button(btns, text="Check Updates", command=do_update, bg="#D4AF37", fg="#171815", padx=10).grid(row=1, column=2, padx=4, pady=3)
    tk.Button(btns, text="View Logs", command=do_logs, bg="#25271F", fg="#FDFBD4", padx=10).grid(row=2, column=0, padx=4, pady=3)
    tk.Button(btns, text="Limits & Startup", command=do_settings, bg="#25271F", fg="#FDFBD4", padx=10).grid(row=2, column=1, padx=4, pady=3)
    tk.Button(btns, text="Unpair", command=do_unpair, bg="#7F1D1D", fg="#FDFBD4", padx=10).grid(row=2, column=2, padx=4, pady=3)

    autostart_var = tk.BooleanVar(value=False)
    tk.Checkbutton(
        root, text="Start automatically with OS login", variable=autostart_var,
        command=lambda: _set_autostart(autostart_var.get()),
        bg="#171815", fg="#BDB76B", selectcolor="#25271F",
    ).pack(pady=4)

    root.after(500, refresh_ui)
    root.protocol("WM_DELETE_WINDOW", lambda: (client.stop(), root.destroy()))
    root.mainloop()


if __name__ == "__main__":
    main()
