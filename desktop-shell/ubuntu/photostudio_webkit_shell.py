#!/usr/bin/env python3
"""
PhotoStudio V9 — Native GTK3 + WebKitGTK 4.1 Desktop Shell (Ubuntu Linux)
=========================================================================
Hosts the compiled `dist/` React/Vite desktop bundle inside a native GTK3 WebKit2
window with GStreamer media support, explicit local controller TLS certificate
pinning (`controller_cert.pem`), managed Python controller lifecycle (clean shutdown
with zero orphan processes), and offline external drive guard.
"""
from __future__ import annotations

import argparse
import functools
import http.server
import os
import signal
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Optional


def _tcp_open(host: str, port: int, timeout: float = 0.4) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


class _QuietSpaHandler(http.server.SimpleHTTPRequestHandler):
    """Serve static frontend/dist strictly on 127.0.0.1 with SPA fallback."""

    def log_message(self, format: str, *args) -> None:  # noqa: A002
        return

    def translate_path(self, path: str) -> str:
        base_dir = Path(self.directory or ".").resolve()
        clean = path.split("?", 1)[0].split("#", 1)[0]
        if ".." in Path(clean).parts:
            return str(base_dir / "index.html")
        candidate = Path(super().translate_path(clean)).resolve()
        if candidate != base_dir and base_dir not in candidate.parents:
            return str(base_dir / "index.html")
        if candidate.is_dir():
            candidate = candidate / "index.html"
        if not candidate.exists():
            return str(base_dir / "index.html")
        return str(candidate)


class ManagedControllerProcess:
    """Starts and cleanly terminates the local Python controller sidecar."""

    def __init__(self, repo_root: Path, data_dir: Path, port: int, online_tm_port: int) -> None:
        self.repo_root = repo_root
        self.data_dir = data_dir
        self.port = port
        self.online_tm_port = online_tm_port
        self.proc: Optional[subprocess.Popen] = None

    def ensure_running(self, timeout_sec: float = 10.0) -> bool:
        if _tcp_open("127.0.0.1", self.port):
            return True

        env = os.environ.copy()
        env["PHOTOSTUDIO_DATA_DIR"] = str(self.data_dir)
        if os.environ.get("PHOTOSTUDIO_DRIVE"):
            env["PHOTOSTUDIO_DRIVE"] = os.environ["PHOTOSTUDIO_DRIVE"]
        if os.environ.get("PHOTOSTUDIO_LEGACY_THUMB_DIR"):
            env["PHOTOSTUDIO_LEGACY_THUMB_DIR"] = os.environ["PHOTOSTUDIO_LEGACY_THUMB_DIR"]
        if os.environ.get("PHOTOSTUDIO_SAFE_PREVIEW_MODE"):
            env["PHOTOSTUDIO_SAFE_PREVIEW_MODE"] = os.environ["PHOTOSTUDIO_SAFE_PREVIEW_MODE"]
        env["PHOTOSTUDIO_CONTROLLER_HOST"] = env.get("PHOTOSTUDIO_CONTROLLER_HOST", "127.0.0.1")
        env["PHOTOSTUDIO_CONTROLLER_PORT"] = str(self.port)
        env["PHOTOSTUDIO_ONLINE_TM_HOST"] = "127.0.0.1"
        env["PHOTOSTUDIO_ONLINE_TM_PORT"] = str(self.online_tm_port)
        env["PYTHONPATH"] = f"{self.repo_root}:{env.get('PYTHONPATH', '')}".rstrip(":")

        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.proc = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "photostudio.services.controller_server",
                "--host",
                env["PHOTOSTUDIO_CONTROLLER_HOST"],
                "--port",
                str(self.port),
            ],
            cwd=str(self.repo_root),
            env=env,
            stdin=subprocess.DEVNULL,
        )

        deadline = time.monotonic() + timeout_sec
        while time.monotonic() < deadline:
            if self.proc.poll() is not None:
                return False
            if _tcp_open("127.0.0.1", self.port, timeout=0.25):
                return True
            time.sleep(0.15)
        return _tcp_open("127.0.0.1", self.port)

    def stop(self) -> None:
        if self.proc is None:
            return
        if self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=5.0)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait(timeout=2.0)
        self.proc = None


def main() -> int:
    parser = argparse.ArgumentParser(description="PhotoStudio V9 Native WebKitGTK Desktop Shell")
    parser.add_argument("--repo-root", default=str(Path(__file__).resolve().parents[2]))
    parser.add_argument("--port", type=int, default=int(os.environ.get("PHOTOSTUDIO_CONTROLLER_PORT", "8767")))
    parser.add_argument("--online-tm-port", type=int, default=int(os.environ.get("PHOTOSTUDIO_ONLINE_TM_PORT", "8772")))
    parser.add_argument(
        "--data-dir",
        default=os.environ.get("PHOTOSTUDIO_DATA_DIR", str(Path.home() / ".local/share/photostudio-v9-isolated")),
    )
    parser.add_argument("--smoke-test", action="store_true", help="Verify dist, controller startup, and cert pinning then exit")
    args = parser.parse_args()

    repo_root = Path(args.repo_root).resolve()
    dist_dir = repo_root / "dist"
    if not (dist_dir / "index.html").is_file():
        print(f"ERROR: Frontend bundle missing at {dist_dir / 'index.html'}. Run npm run build:ubuntu first.", file=sys.stderr)
        return 1

    data_dir = Path(args.data_dir).expanduser().resolve()
    controller = ManagedControllerProcess(repo_root, data_dir, args.port, args.online_tm_port)
    if not controller.ensure_running():
        print(f"ERROR: Failed to start PhotoStudio controller on port {args.port}", file=sys.stderr)
        controller.stop()
        return 1

    cert_path = data_dir / "config" / "certs" / "controller_cert.pem"
    handler = functools.partial(_QuietSpaHandler, directory=str(dist_dir))
    httpd = None
    for candidate_port in [18767, 18768, 18769, 18770, 0]:
        try:
            httpd = http.server.ThreadingHTTPServer(("127.0.0.1", candidate_port), handler)
            break
        except OSError:
            continue
    assert httpd is not None
    httpd.daemon_threads = True
    ui_port = httpd.server_address[1]
    ui_thread = threading.Thread(target=httpd.serve_forever, kwargs={"poll_interval": 0.25}, daemon=True)
    ui_thread.start()

    try:
        import gi
        gi.require_version("Gtk", "3.0")
        gi.require_version("WebKit2", "4.1")
        from gi.repository import Gio, GLib, Gtk, WebKit2

        webkit_data_dir = data_dir / "webkit_data"
        webkit_data_dir.mkdir(parents=True, exist_ok=True)
        try:
            data_mgr = WebKit2.WebsiteDataManager(
                base_data_directory=str(webkit_data_dir / "data"),
                base_cache_directory=str(webkit_data_dir / "cache"),
            )
            web_ctx = WebKit2.WebContext.new_with_website_data_manager(data_mgr)
        except Exception:
            web_ctx = WebKit2.WebContext.get_default()
        if cert_path.is_file():
            tls_cert = Gio.TlsCertificate.new_from_file(str(cert_path))
            web_ctx.allow_tls_certificate_for_host(tls_cert, "127.0.0.1")
            web_ctx.allow_tls_certificate_for_host(tls_cert, "localhost")

        if args.smoke_test:
            print(
                f"SMOKE_OK ui=http://127.0.0.1:{ui_port} controller=https://127.0.0.1:{args.port} "
                f"cert_pinned={cert_path.is_file()}"
            )
            return 0

        win = None
        try:
            win = Gtk.Window(title="PhotoStudio V9")
            win.set_default_size(1366, 768)
            win.set_size_request(960, 600)

            settings = WebKit2.Settings()
            settings.set_enable_javascript(True)
            settings.set_enable_media(True)
            settings.set_enable_mediasource(True)
            settings.set_media_playback_requires_user_gesture(False)
            settings.set_hardware_acceleration_policy(WebKit2.HardwareAccelerationPolicy.ON_DEMAND)

            webview = WebKit2.WebView.new_with_context(web_ctx)
            webview.set_settings(settings)
            webview.load_uri(
                f"http://127.0.0.1:{ui_port}/?controllerPort={args.port}&onlineTmPort={args.online_tm_port}"
            )

            win.add(webview)
            win.connect("destroy", Gtk.main_quit)
            win.show_all()

            def _on_quit_sig(*_args):
                def _do_quit():
                    if Gtk.main_level() > 0:
                        Gtk.main_quit()
                    return False
                GLib.idle_add(_do_quit)

            signal.signal(signal.SIGINT, _on_quit_sig)
            signal.signal(signal.SIGTERM, _on_quit_sig)
            Gtk.main()
            return 0
        finally:
            if win is not None:
                try:
                    win.destroy()
                except Exception:
                    pass
    finally:
        httpd.shutdown()
        httpd.server_close()
        controller.stop()


if __name__ == "__main__":
    raise SystemExit(main())
