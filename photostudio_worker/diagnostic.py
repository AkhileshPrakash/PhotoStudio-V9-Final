"""PhotoStudio V5.2 Physical Windows/Ubuntu Worker Diagnostic Tool.

Run this on a Dell/HP Windows 11 or Ubuntu worker computer to verify runtime,
dependencies, TLS connectivity, pairing, photo/video decoding, and generate
a diagnostic report to return to the main controller.
"""
from __future__ import annotations

import datetime
import importlib
import json
import os
import platform
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path


def check_dependencies() -> dict:
    deps = {}
    for mod in ("cv2", "numpy", "onnxruntime", "PIL"):
        try:
            m = importlib.import_module(mod)
            deps[mod] = {"installed": True, "version": getattr(m, "__version__", "unknown")}
        except Exception as exc:
            deps[mod] = {"installed": False, "error": str(exc)}
    for tool in ("ffmpeg", "ffprobe"):
        p = shutil.which(tool)
        deps[tool] = {"installed": bool(p), "path": p or ""}
    return deps


def check_controller_tls(host: str, port: int = 8765) -> dict:
    if not host:
        return {"tested": False, "reason": "No controller host provided"}
    url = f"https://{host}:{port}/api/v1/health"
    ctx = ssl._create_unverified_context()
    try:
        t0 = datetime.datetime.now()
        with urllib.request.urlopen(urllib.request.Request(url), context=ctx, timeout=5) as resp:
            dt_ms = (datetime.datetime.now() - t0).total_seconds() * 1000.0
            body = json.loads(resp.read().decode("utf-8", errors="ignore"))
            return {
                "tested": True,
                "reachable": resp.status == 200,
                "latency_ms": round(dt_ms, 1),
                "controller_info": body,
            }
    except Exception as exc:
        return {"tested": True, "reachable": False, "error": str(exc)}


def check_worker_credentials() -> dict:
    cfg_dir = Path.home() / ".photostudio_worker"
    cfg_file = cfg_dir / "worker_config.json"
    if not cfg_file.is_file():
        return {"paired": False, "config_path": str(cfg_file)}
    try:
        data = json.loads(cfg_file.read_text(encoding="utf-8"))
        return {
            "paired": bool(data.get("device_id") and data.get("auth_token")),
            "device_id": data.get("device_id", ""),
            "controller_host": data.get("controller_host", ""),
            "controller_port": data.get("controller_port", 8765),
            "config_path": str(cfg_file),
        }
    except Exception as exc:
        return {"paired": False, "error": str(exc), "config_path": str(cfg_file)}


def test_local_media_decode() -> dict:
    res = {"photo_decode_ok": False, "video_probe_ok": False}
    try:
        import cv2
        import numpy as np
        img = np.zeros((120, 120, 3), dtype=np.uint8)
        ok, buf = cv2.imencode(".jpg", img)
        if ok:
            dec = cv2.imdecode(buf, cv2.IMREAD_COLOR)
            res["photo_decode_ok"] = dec is not None and dec.shape == (120, 120, 3)
    except Exception as exc:
        res["photo_error"] = str(exc)

    ffp = shutil.which("ffprobe")
    if ffp:
        try:
            ffm = shutil.which("ffmpeg")
            if ffm:
                with tempfile.TemporaryDirectory() as td:
                    vid = Path(td) / "probe_test.mp4"
                    subprocess.check_call(
                        [ffm, "-y", "-f", "lavfi", "-i", "color=c=black:s=64x64:d=0.1", "-pix_fmt", "yuv420p", str(vid)],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        timeout=6,
                    )
                    out = subprocess.check_output(
                        [ffp, "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(vid)],
                        text=True,
                        timeout=4,
                    )
                    res["video_probe_ok"] = float(out.strip() or 0.0) > 0.0
            else:
                out = subprocess.check_output([ffp, "-version"], text=True, timeout=4)
                res["video_probe_ok"] = "ffprobe version" in out.lower()
        except Exception as exc:
            res["video_error"] = str(exc)
    return res


def run_diagnostic(controller_host: str = "", controller_port: int = 8765, out_dir: Path | None = None) -> dict:
    creds = check_worker_credentials()
    if not controller_host:
        controller_host = str(creds.get("controller_host") or "")
        try:
            controller_port = int(creds.get("controller_port") or 8765)
        except (TypeError, ValueError):
            controller_port = 8765

    deps = check_dependencies()
    missing = [k for k, v in deps.items() if not v.get("installed")]

    report = {
        "generated_at": datetime.datetime.now().isoformat(timespec="seconds"),
        "hostname": socket.gethostname(),
        "os": platform.platform(),
        "python": sys.version.split()[0],
        "arch": platform.machine(),
        "dependencies": deps,
        "missing_dependencies": missing,
        "credentials": creds,
        "controller_tls": check_controller_tls(controller_host, controller_port),
        "media_decode": test_local_media_decode(),
    }

    dest = out_dir or Path.cwd()
    dest.mkdir(parents=True, exist_ok=True)
    json_path = dest / f"worker_diagnostic_{socket.gethostname()}.json"
    md_path = dest / f"worker_diagnostic_{socket.gethostname()}.md"
    json_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    md_lines = [
        f"# PhotoStudio Worker Diagnostic — {socket.gethostname()}",
        f"- Generated: `{report['generated_at']}`",
        f"- OS: `{report['os']}` | Python: `{report['python']}`",
        f"- Missing dependencies: `{missing or 'None'}`",
        f"- Paired credentials: `{creds.get('paired')}` (device_id: `{creds.get('device_id', 'none')}`)",
        f"- Controller TLS reachable: `{report['controller_tls'].get('reachable', 'Not tested')}`",
        f"- Photo decode OK: `{report['media_decode'].get('photo_decode_ok')}` | FFprobe OK: `{report['media_decode'].get('video_probe_ok')}`",
        "",
        "Return this report file to the main Ubuntu PhotoStudio controller.",
    ]
    md_path.write_text("\n".join(md_lines), encoding="utf-8")
    print(f"Diagnostic saved:\n  {json_path}\n  {md_path}")
    return report


if __name__ == "__main__":
    host = sys.argv[1] if len(sys.argv) > 1 else ""
    port = int(sys.argv[2]) if len(sys.argv) > 2 else 8765
    run_diagnostic(host, port)
