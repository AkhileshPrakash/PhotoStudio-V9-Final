"""UI Event-Loop Watchdog, Latency Monitor, Stack Dumper & Diagnostics Service."""
from __future__ import annotations

import datetime
import json
import os
import re
import sys
import threading
import time
import traceback
from collections import deque
from pathlib import Path
from typing import Any, Deque, Dict, List, Optional

import psutil

from ..core.config import SOURCE_DIR

_LOG_LOCK = threading.Lock()
_RECENT_STALLS: Deque[Dict[str, Any]] = deque(maxlen=100)
_RECENT_OPS: Deque[Dict[str, Any]] = deque(maxlen=200)
_ACTIVE_OPS: Dict[str, Dict[str, Any]] = {}
_LATENCY_SAMPLES_MS: Deque[float] = deque(maxlen=500)


def _redact(text: str) -> str:
    """Redact personal media paths and auth tokens from diagnostic exports."""
    if not text:
        return text
    src = str(SOURCE_DIR)
    if src:
        text = text.replace(src, "<LIBRARY_ROOT>")
    text = re.sub(r"(?i)(token|password|secret|auth)['\"]?\s*[:=]\s*['\"]?[^\s,'\"\}]+", r"\1=<REDACTED>", text)
    return text


def _diag_log_path() -> Path:
    d = SOURCE_DIR / ".photostudio_ai" / "diagnostics"
    d.mkdir(parents=True, exist_ok=True)
    return d / "freeze_diagnostics.jsonl"


def record_operation_metric(
    op_id: str,
    op_type: str,
    duration_ms: float,
    db_ms: float = 0.0,
    lock_wait_ms: float = 0.0,
    status: str = "ok",
) -> None:
    rec = {
        "ts": datetime.datetime.now().isoformat(timespec="seconds"),
        "op_id": op_id,
        "op_type": op_type,
        "thread": threading.current_thread().name,
        "duration_ms": round(duration_ms, 2),
        "db_ms": round(db_ms, 2),
        "lock_wait_ms": round(lock_wait_ms, 2),
        "status": status,
    }
    with _LOG_LOCK:
        _RECENT_OPS.append(rec)


def register_active_op(op_id: str, op_type: str, stage: str = "Running") -> None:
    with _LOG_LOCK:
        _ACTIVE_OPS[op_id] = {
            "op_id": op_id,
            "op_type": op_type,
            "stage": stage,
            "thread": threading.current_thread().name,
            "started_at": datetime.datetime.now().isoformat(timespec="seconds"),
        }


def unregister_active_op(op_id: str) -> None:
    with _LOG_LOCK:
        _ACTIVE_OPS.pop(op_id, None)


def capture_thread_stacks() -> Dict[str, str]:
    """Capture redacted stack traces for all live Python threads."""
    frames = sys._current_frames()
    id_to_name = {t.ident: t.name for t in threading.enumerate() if t.ident is not None}
    out: Dict[str, str] = {}
    for tid, frame in frames.items():
        tname = id_to_name.get(tid, f"Thread-{tid}")
        st = "".join(traceback.format_stack(frame))
        out[f"{tname}#{tid}"] = _redact(st)
    return out


class UIEventLoopWatchdog:
    """Independent daemon watchdog detecting blocked Qt UI event loops."""

    def __init__(self, stall_threshold_ms: float = 500.0):
        self.stall_threshold_ms = stall_threshold_ms
        self._last_ui_ping = time.monotonic()
        self._last_ui_delta_ms = 0.0
        self._stop_ev = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._last_capture_ts = 0.0

    def ping_from_ui(self, expected_interval_ms: float = 50.0) -> float:
        now = time.monotonic()
        delta_ms = max(0.0, (now - self._last_ui_ping) * 1000.0 - expected_interval_ms)
        self._last_ui_ping = now
        self._last_ui_delta_ms = delta_ms
        _LATENCY_SAMPLES_MS.append(delta_ms)
        return delta_ms

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            if not self._stop_ev.is_set():
                return
            self._thread.join(timeout=1.0)
            if self._thread.is_alive():
                return
        self._stop_ev.clear()
        self._last_ui_ping = time.monotonic()
        self._thread = threading.Thread(target=self._run, name="UIWatchdog", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_ev.set()

    def _run(self) -> None:
        proc = psutil.Process(os.getpid())
        while not self._stop_ev.wait(0.2):
            stall_ms = (time.monotonic() - self._last_ui_ping) * 1000.0
            if stall_ms >= self.stall_threshold_ms and (time.monotonic() - self._last_capture_ts) >= 2.0:
                self._last_capture_ts = time.monotonic()
                entry = {
                    "ts": datetime.datetime.now().isoformat(timespec="seconds"),
                    "stall_ms": round(stall_ms, 1),
                    "cpu_pct": psutil.cpu_percent(interval=None),
                    "ram_mb": round(proc.memory_info().rss / (1024 * 1024), 1),
                    "active_ops": list(_ACTIVE_OPS.values()),
                    "stacks": capture_thread_stacks(),
                }
                with _LOG_LOCK:
                    _RECENT_STALLS.append(entry)
                try:
                    if SOURCE_DIR.exists():
                        lp = _diag_log_path()
                        if lp.is_file() and lp.stat().st_size > 2 * 1024 * 1024:
                            lp.replace(lp.with_suffix(".jsonl.1"))
                        with lp.open("a", encoding="utf-8") as fh:
                            fh.write(json.dumps(entry) + "\n")
                except Exception:
                    pass


_WATCHDOG = UIEventLoopWatchdog()


def get_ui_watchdog() -> UIEventLoopWatchdog:
    return _WATCHDOG


def get_diagnostics_summary() -> Dict[str, Any]:
    proc = psutil.Process(os.getpid())
    samples = sorted(_LATENCY_SAMPLES_MS)
    p95 = samples[int(len(samples) * 0.95)] if samples else 0.0
    return {
        "ram_mb": round(proc.memory_info().rss / (1024 * 1024), 1),
        "cpu_pct": psutil.cpu_percent(interval=None),
        "ui_p95_latency_ms": round(p95, 2),
        "recent_stalls": list(_RECENT_STALLS),
        "slow_operations": [op for op in list(_RECENT_OPS) if op["duration_ms"] >= 100.0],
        "active_operations": list(_ACTIVE_OPS.values()),
    }
