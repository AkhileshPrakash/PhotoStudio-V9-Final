"""Hardware Discovery, Capability Detection & AI Benchmarking (Ubuntu & Windows)."""
from __future__ import annotations

import os
import platform
import re
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

import cv2
import numpy as np
import psutil


def _parse_intel_gen(cpu_model: str) -> str:
    m = re.search(r"i[3579]-(\d{4,5})", cpu_model)
    if m:
        num = m.group(1)
        gen = num[:2] if len(num) == 5 else num[:1]
        return f"{gen}th Gen"
    if "Ryzen" in cpu_model:
        rm = re.search(r"Ryzen\s+\d\s+(\d{4})", cpu_model)
        if rm:
            return f"Ryzen {rm.group(1)[0]}000"
    return "Unknown"


def detect_hardware_profile(storage_path: Optional[Path] = None) -> Dict[str, Any]:
    """Collect real CPU, RAM, GPU, storage, OS, thermal and power capabilities."""
    sys_name = platform.system()
    cpu_model = platform.processor() or "Unknown CPU"
    cpu_vendor = "Unknown"
    flags: List[str] = []

    if sys_name == "Linux" and Path("/proc/cpuinfo").is_file():
        try:
            txt = Path("/proc/cpuinfo").read_text(errors="ignore")
            for line in txt.splitlines():
                if line.startswith("model name") and ":" in line:
                    cpu_model = line.split(":", 1)[1].strip()
                elif line.startswith("vendor_id") and ":" in line:
                    cpu_vendor = line.split(":", 1)[1].strip()
                elif line.startswith("flags") and ":" in line:
                    flags = line.split(":", 1)[1].strip().split()
                    break
        except Exception:
            pass
    elif sys_name == "Windows":
        try:
            import winreg
            key = winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE,
                r"HARDWARE\DESCRIPTION\System\CentralProcessor\0",
            )
            cpu_model = winreg.QueryValueEx(key, "ProcessorNameString")[0].strip()
            cpu_vendor = winreg.QueryValueEx(key, "VendorIdentifier")[0].strip()
        except Exception:
            pass

    if "Intel" in cpu_model or "GenuineIntel" in cpu_vendor:
        cpu_vendor = "Intel"
    elif "AMD" in cpu_model or "AuthenticAMD" in cpu_vendor:
        cpu_vendor = "AMD"

    wanted_isa = ("avx512f", "avx2", "avx", "fma", "sse4_2", "sse4_1", "sse2")
    isa = [f for f in wanted_isa if f in flags] if flags else ["sse2"]

    vm = psutil.virtual_memory()
    total_ram_mb = round(vm.total / (1024 * 1024), 1)
    avail_ram_mb = round(vm.available / (1024 * 1024), 1)

    gpu_model = "Integrated / Unknown"
    if sys_name == "Linux":
        try:
            out = subprocess.check_output(["lspci"], text=True, timeout=2, stderr=subprocess.DEVNULL)
            for line in out.splitlines():
                if "VGA compatible controller" in line or "3D controller" in line:
                    gpu_model = line.split(":", 2)[-1].strip()
                    break
        except Exception:
            pass

    accel = ["cpu"]
    try:
        if cv2.ocl.haveOpenCL():
            accel.append("opencl")
    except Exception:
        pass

    check_path = storage_path if (storage_path and storage_path.exists()) else Path.home()
    try:
        du = shutil.disk_usage(check_path)
        free_gb = round(du.free / (1024 ** 3), 1)
    except Exception:
        free_gb = 0.0

    storage_type = "Unknown"
    if sys_name == "Linux":
        try:
            dev_id = os.stat(check_path).st_dev
            major, minor = os.major(dev_id), os.minor(dev_id)
            rot_candidates = [
                Path(f"/sys/dev/block/{major}:{minor}/queue/rotational"),
                Path(f"/sys/dev/block/{major}:{minor}/../queue/rotational"),
            ]
            for rf in rot_candidates:
                if rf.is_file():
                    val = rf.read_text().strip()
                    storage_type = "SSD/NVMe" if val == "0" else "HDD"
                    break
        except Exception:
            pass

    temp_c: Optional[float] = None
    try:
        temps = psutil.sensors_temperatures()
        if temps:
            for key in ("coretemp", "k10temp", "acpitz", *temps.keys()):
                entries = temps.get(key)
                if entries:
                    temp_c = round(float(entries[0].current), 1)
                    break
    except Exception:
        pass

    bat_pct: Optional[int] = None
    on_ac: Optional[bool] = None
    try:
        bat = psutil.sensors_battery()
        if bat is not None:
            bat_pct = int(bat.percent)
            on_ac = bool(bat.power_plugged)
    except Exception:
        pass

    return {
        "device_name": platform.node() or "PhotoStudio-Node",
        "os_name": sys_name,
        "os_version": platform.release(),
        "cpu_vendor": cpu_vendor,
        "cpu_model": cpu_model,
        "cpu_gen": _parse_intel_gen(cpu_model),
        "physical_cores": psutil.cpu_count(logical=False) or 1,
        "logical_threads": psutil.cpu_count(logical=True) or 1,
        "arch": platform.machine(),
        "instruction_sets": isa,
        "total_ram_mb": total_ram_mb,
        "avail_ram_mb": avail_ram_mb,
        "gpu_model": gpu_model,
        "accel_backends": accel,
        "storage_type": storage_type,
        "storage_free_gb": free_gb,
        "temperature_c": temp_c,
        "battery_pct": bat_pct,
        "on_ac_power": on_ac,
        "cpu_usage_pct": round(psutil.cpu_percent(interval=0.05), 1),
    }


def run_hardware_benchmark(sample_image: Optional[Path] = None) -> Dict[str, Any]:
    """Run real CPU/OpenCV/YuNet/SFace + NumPy benchmark and return measured metrics."""
    from ..ai.face_engine import get_face_engine

    eng = get_face_engine()
    eng._ensure_models()

    # Create or load 1280x720 synthetic/real test frame
    if sample_image and sample_image.is_file():
        t0 = time.perf_counter()
        bgr, _ = eng.load_bgr_with_exif(sample_image, max_dim=1400)
        decode_ms = (time.perf_counter() - t0) * 1000.0
    else:
        img = np.random.randint(0, 255, (720, 1280, 3), dtype=np.uint8)
        ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 90])
        t0 = time.perf_counter()
        bgr = cv2.imdecode(buf, cv2.IMREAD_COLOR) if ok else img
        decode_ms = (time.perf_counter() - t0) * 1000.0

    if bgr is None:
        bgr = np.zeros((720, 1280, 3), dtype=np.uint8)

    h, w = bgr.shape[:2]
    det_times = []
    for _ in range(3):
        t0 = time.perf_counter()
        with eng._lock:
            eng._yunet.setInputSize((w, h))
            _, faces = eng._yunet.detect(bgr)
        det_times.append((time.perf_counter() - t0) * 1000.0)
    detect_ms = sum(det_times) / len(det_times)

    # SFace embedding benchmark (aligned 112x112 crop)
    crop = np.zeros((112, 112, 3), dtype=np.uint8)
    emb_times = []
    for _ in range(3):
        t0 = time.perf_counter()
        with eng._lock:
            _ = eng._sface.feature(crop)
        emb_times.append((time.perf_counter() - t0) * 1000.0)
    embed_ms = sum(emb_times) / len(emb_times)

    # Vectorized NumPy cosine comparison benchmark (120 refs x 1000 queries)
    refs = np.random.randn(120, 128).astype(np.float32)
    queries = np.random.randn(1000, 128).astype(np.float32)
    t0 = time.perf_counter()
    _ = queries @ refs.T
    match_1k_ms = (time.perf_counter() - t0) * 1000.0

    per_img_ms = max(1.0, decode_ms + detect_ms + embed_ms)
    score = round(1000.0 / per_img_ms, 2)  # estimated images/sec

    return {
        "decode_ms": round(decode_ms, 2),
        "detect_ms": round(detect_ms, 2),
        "embed_ms": round(embed_ms, 2),
        "match_1k_ms": round(match_1k_ms, 2),
        "benchmark_score_ips": score,
        "ram_mb": round(psutil.Process(os.getpid()).memory_info().rss / (1024 * 1024), 1),
    }
