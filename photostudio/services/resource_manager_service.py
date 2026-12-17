"""Centralized Resource Manager & Operating Mode Controller."""
from __future__ import annotations

import os
import shutil
from typing import Any, Dict

import psutil

from ..core.config import SOURCE_DIR

_MODES: Dict[str, Dict[str, Any]] = {
    "balanced": {"max_ai_cpu_pct": 70, "ai_workers": 2, "batch_size": 16, "io_throttle_ms": 5},
    "performance": {"max_ai_cpu_pct": 90, "ai_workers": 4, "batch_size": 32, "io_throttle_ms": 0},
    "low_resource": {"max_ai_cpu_pct": 40, "ai_workers": 1, "batch_size": 8, "io_throttle_ms": 25},
    "background": {"max_ai_cpu_pct": 55, "ai_workers": 1, "batch_size": 12, "io_throttle_ms": 15},
}


class ResourceManager:
    def __init__(self):
        self.mode = "balanced"
        self.custom_cfg: Dict[str, Any] = dict(_MODES["balanced"])

    def set_mode(self, mode: str, custom: Dict[str, Any] | None = None) -> None:
        if mode == "custom" and custom:
            self.mode = "custom"
            self.custom_cfg.update(custom)
        elif mode in _MODES:
            self.mode = mode

    def get_budget(self) -> Dict[str, Any]:
        cfg = dict(self.custom_cfg if self.mode == "custom" else _MODES[self.mode])
        vm = psutil.virtual_memory()
        cpu = psutil.cpu_percent(interval=None)
        avail_mb = round(vm.available / (1024 * 1024), 1)
        # Apply dynamic backpressure when RAM is tight (< 1024 MB)
        if avail_mb < 1024:
            cfg["ai_workers"] = 1
            cfg["batch_size"] = min(cfg["batch_size"], 8)
            cfg["backpressure"] = True
        else:
            cfg["backpressure"] = False
        disk_free_gb = 0.0
        try:
            if SOURCE_DIR.exists():
                disk_free_gb = round(shutil.disk_usage(SOURCE_DIR).free / (1024 ** 3), 2)
        except Exception:
            pass
        return {
            "mode": self.mode,
            "cpu_pct": cpu,
            "avail_ram_mb": avail_mb,
            "disk_free_gb": disk_free_gb,
            "process_ram_mb": round(psutil.Process(os.getpid()).memory_info().rss / (1024 * 1024), 1),
            **cfg,
        }


_RES_MGR = ResourceManager()


def get_resource_manager() -> ResourceManager:
    return _RES_MGR
