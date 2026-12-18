"""
PhotoStudio V9 — Native Video to Picture Local HTTP Bridge
==========================================================
Standalone, stdlib-only local HTTP service wrapping VideoToPictureService so the
Tauri v2 / React desktop shell can invoke real FFprobe/FFmpeg frame extraction
directly on Ubuntu or Windows without external Python web framework dependencies.

Binds STRICTLY to 127.0.0.1 by default (desktop loopback bridge).
Endpoints:
  GET  /api/mobile/v1/health
  GET  /api/desktop/v1/v2p/tasks
  POST /api/desktop/v1/v2p/inspect
  POST /api/desktop/v1/v2p/frame_preview
  POST /api/desktop/v1/v2p/extract
"""

from __future__ import annotations

import argparse
import base64
import json
import mimetypes
import tempfile
import threading
import time
from dataclasses import asdict
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List

from photostudio.services.video_to_picture_service import (
    ExtractionJobConfig,
    VideoToPictureService,
)


def _file_to_data_url(path: Path) -> str:
    mime, _ = mimetypes.guess_type(str(path))
    mime = mime or "image/jpeg"
    raw = path.read_bytes()
    return f"data:{mime};base64,{base64.b64encode(raw).decode('ascii')}"


class V2PBridgeState:
    def __init__(self) -> None:
        self.service = VideoToPictureService()
        self.lock = threading.Lock()
        self.tasks: List[Dict[str, Any]] = []

    def record_task(self, entry: Dict[str, Any]) -> None:
        with self.lock:
            self.tasks.insert(0, entry)
            del self.tasks[100:]


def create_v2p_handler(state: V2PBridgeState):
    class V2PRequestHandler(BaseHTTPRequestHandler):
        def _send_json(self, code: int, payload: Dict[str, Any]) -> None:
            body = json.dumps(payload).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Headers", "Content-Type, Accept, X-PhotoStudio-Mobile-Device, X-PhotoStudio-Mobile-Token")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.end_headers()
            self.wfile.write(body)

        def do_OPTIONS(self) -> None:  # noqa: N802
            self.send_response(HTTPStatus.NO_CONTENT)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Headers", "Content-Type, Accept, X-PhotoStudio-Mobile-Device, X-PhotoStudio-Mobile-Token")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.end_headers()

        def do_GET(self) -> None:  # noqa: N802
            if self.path.startswith("/api/mobile/v1/health"):
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "ok": True,
                        "status": "healthy",
                        "service": "photostudio_v9_v2p_bridge",
                        "api_version": "1.1.1-ps7.0.0",
                        "hwaccels": state.service.detect_hardware_acceleration(),
                    },
                )
                return
            if self.path.startswith("/api/desktop/v1/v2p/tasks"):
                with state.lock:
                    items = list(state.tasks)
                self._send_json(HTTPStatus.OK, {"tasks": items})
                return
            self._send_json(HTTPStatus.NOT_FOUND, {"error": f"Unknown route: {self.path}"})

        def do_POST(self) -> None:  # noqa: N802
            try:
                content_length = int(self.headers.get("Content-Length", "0"))
                raw_body = self.rfile.read(content_length) if content_length > 0 else b"{}"
                payload = json.loads(raw_body.decode("utf-8"))
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": f"Invalid JSON body: {exc}"})
                return

            try:
                if self.path == "/api/desktop/v1/v2p/inspect":
                    video_path = payload.get("video_path") or payload.get("videoPath")
                    if not video_path:
                        self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Missing video_path"})
                        return
                    meta = state.service.inspect_video(video_path)
                    out = asdict(meta)
                    out["hwaccels"] = state.service.detect_hardware_acceleration()
                    self._send_json(HTTPStatus.OK, out)
                    return

                if self.path == "/api/desktop/v1/v2p/frame_preview":
                    video_path = payload.get("video_path") or payload.get("videoPath")
                    ts = float(payload.get("timestamp_sec", payload.get("timestampSec", 0.0)))
                    fmt = str(payload.get("output_format", "jpg"))
                    jpeg_q = int(payload.get("jpeg_quality", 92))
                    max_w = payload.get("max_width")
                    max_h = payload.get("max_height")
                    if not video_path:
                        self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Missing video_path"})
                        return
                    meta = state.service.inspect_video(video_path)
                    cfg = ExtractionJobConfig(
                        mode="manual",
                        output_format=fmt,
                        jpeg_quality=jpeg_q,
                        max_width=int(max_w) if max_w else None,
                        max_height=int(max_h) if max_h else None,
                    )
                    with tempfile.TemporaryDirectory(prefix="ps9_v2p_preview_") as tmp_dir:
                        rec = state.service.extract_single_frame(meta, ts, tmp_dir, cfg, seq=1)
                        out = asdict(rec)
                        out["preview_data_url"] = _file_to_data_url(Path(rec.output_path))
                    self._send_json(HTTPStatus.OK, out)
                    return

                if self.path == "/api/desktop/v1/v2p/extract":
                    video_path = payload.get("video_path") or payload.get("videoPath")
                    output_dir = payload.get("output_dir") or payload.get("outputDir")
                    cfg_dict = payload.get("config") or {}
                    if not video_path or not output_dir:
                        self._send_json(
                            HTTPStatus.BAD_REQUEST,
                            {"error": "Missing video_path or output_dir"},
                        )
                        return
                    allowed_keys = set(ExtractionJobConfig.__dataclass_fields__.keys())
                    clean_cfg = {k: v for k, v in cfg_dict.items() if k in allowed_keys}
                    cfg = ExtractionJobConfig(**clean_cfg)
                    res = state.service.run_extraction_job(video_path, output_dir, cfg)
                    include_previews = bool(payload.get("include_previews", True))
                    if include_previews:
                        for item in res.get("extracted", []):
                            p = Path(item["output_path"])
                            if p.exists() and p.stat().st_size <= 2 * 1024 * 1024:
                                item["preview_data_url"] = _file_to_data_url(p)
                    state.record_task(
                        {
                            "task_id": f"v2p-{int(time.time() * 1000)}",
                            "video_path": str(video_path),
                            "mode": cfg.mode,
                            "status": res.get("status", "Completed"),
                            "extracted_count": res.get("extractedCount", 0),
                            "elapsed_ms": res.get("totalElapsedMs", 0),
                        }
                    )
                    self._send_json(HTTPStatus.OK, res)
                    return

                self._send_json(HTTPStatus.NOT_FOUND, {"error": f"Unknown route: {self.path}"})
            except FileNotFoundError as exc:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": str(exc)})
            except ValueError as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            except Exception as exc:
                self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(exc)})

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

    return V2PRequestHandler


def create_server(host: str = "127.0.0.1", port: int = 8769) -> ThreadingHTTPServer:
    state = V2PBridgeState()
    handler = create_v2p_handler(state)
    return ThreadingHTTPServer((host, port), handler)


def main() -> None:
    parser = argparse.ArgumentParser(description="PhotoStudio V9 Local Video-to-Picture HTTP Bridge")
    parser.add_argument("--host", default="127.0.0.1", help="Bind host (default: 127.0.0.1 loopback)")
    parser.add_argument("--port", type=int, default=8769, help="Bind port (default: 8769)")
    args = parser.parse_args()
    server = create_server(host=args.host, port=args.port)
    print(f"PhotoStudio V9 Video-to-Picture HTTP Bridge listening on http://{args.host}:{args.port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
