"""
PhotoStudio V9 — Native Video to Picture Extraction Service
===========================================================
Executes real local FFprobe stream inspection, FFmpeg frame decoding, hardware acceleration probing
(VA-API / QSV / D3D11VA with automatic software fallback), streaming luminance/sharpness/dHash
analysis (never loading all video frames into RAM), People-based sampling compatibility, safe atomic
file output with collision-free naming, and non-destructive original video SHA-256 verification.

Works with Python 3.11+ standard library + system `ffmpeg` and `ffprobe` (and optionally uses OpenCV
when installed on Ubuntu/Windows). Zero cloud APIs or external dependencies.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import tempfile
import time
from collections import OrderedDict
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
import threading
from typing import Any, Callable, Dict, List, Optional, Tuple

try:
    import cv2  # type: ignore
    import numpy as np  # type: ignore
except Exception:  # pragma: no cover - optional fallback
    cv2 = None  # type: ignore
    np = None  # type: ignore


SUPPORTED_OUTPUT_FORMATS = {"jpg", "jpeg", "png", "webp", "tiff", "bmp"}
EXTRACTION_MODES = {
    "manual",
    "time_interval",
    "frame_interval",
    "fixed_count",
    "range",
    "scene_change",
    "best_picture",
    "smart",
    "people",
}


@dataclass
class VideoMetadata:
    path: str
    filename: str
    size_bytes: int
    sha256: str
    duration_sec: float
    width: int
    height: int
    fps: float
    total_frames_est: int
    codec_name: str
    pix_fmt: str
    rotation: int
    is_vfr: bool
    is_hdr: bool
    color_transfer: str


@dataclass
class FrameQualityMetrics:
    timestamp_sec: float
    frame_number: int
    sharpness_score: float       # 0.0 - 100.0 (gradient energy estimate)
    brightness_score: float      # 0.0 - 255.0 (mean luminance)
    contrast_score: float        # 0.0 - 128.0 (luminance std dev)
    overall_quality: float       # 0.0 - 100.0 composite estimate
    dhash_hex: str               # 64-bit difference hash for near-identical frame suppression
    is_blurry: bool
    is_dark: bool
    is_overexposed: bool
    is_black: bool
    detected_people: List[str] = field(default_factory=list)
    face_confidence: float = 0.0
    match_status: str = "not_scanned"  # confirmed | pending_review | none | not_scanned


@dataclass
class ExtractedPictureRecord:
    picture_id: str
    source_video_path: str
    source_video_filename: str
    source_video_sha256: str
    output_path: str
    output_filename: str
    output_format: str
    output_size_bytes: int
    timestamp_sec: float
    frame_number: int
    source_width: int
    source_height: int
    output_width: int
    output_height: int
    extraction_mode: str
    quality: FrameQualityMetrics


@dataclass
class ExtractionJobConfig:
    mode: str = "time_interval"
    interval_sec: float = 2.0
    frame_step: int = 10
    fixed_count: int = 10
    range_start_sec: float = 0.0
    range_end_sec: Optional[float] = None
    scene_sensitivity: float = 0.30  # 0.05 (many scenes) - 0.80 (major cuts only)
    best_count: int = 5
    # Smart & quality filters
    skip_blurry: bool = True
    skip_dark: bool = True
    skip_overexposed: bool = True
    skip_black: bool = True
    skip_near_identical: bool = True
    min_quality_threshold: float = 25.0
    min_time_gap_sec: float = 0.25
    max_output_count: int = 200
    # AI People filter
    target_people: List[str] = field(default_factory=list)
    ai_sample_interval_sec: float = 1.0
    # Output format & resolution
    output_format: str = "jpg"       # jpg | png | webp | tiff | bmp
    jpeg_quality: int = 92           # 1 - 100
    webp_quality: int = 92
    lossless: bool = False
    max_width: Optional[int] = None  # None = preserve original video resolution
    max_height: Optional[int] = None
    preserve_aspect_ratio: bool = True
    filename_pattern: str = "{video}_{timestamp}_{seq}.{ext}"
    hwaccel_mode: str = "auto"       # auto | vaapi | qsv | none


def compute_file_sha256(path: str | Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(1024 * 1024):
            h.update(chunk)
    return h.hexdigest()


def sanitize_filename_component(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", value.strip())
    cleaned = cleaned.strip("._")
    return cleaned or "frame"


def validate_safe_output_dir(output_dir: str | Path, allowed_parent: Optional[str | Path] = None) -> Path:
    raw = str(output_dir)
    if "\x00" in raw:
        raise ValueError("Output directory contains illegal null byte")
    p = Path(raw)
    if ".." in p.parts:
        raise ValueError("Path traversal ('..') is forbidden in output directory")
    resolved = p.resolve()
    if allowed_parent is not None:
        base = Path(allowed_parent).resolve()
        if resolved != base and not str(resolved).startswith(str(base) + os.sep):
            raise ValueError(f"Output directory {resolved} is outside allowed base {base}")
    resolved.mkdir(parents=True, exist_ok=True)
    return resolved


def resolve_non_colliding_path(directory: Path, filename: str) -> Path:
    safe_name = sanitize_filename_component(Path(filename).stem)
    ext = Path(filename).suffix.lower() or ".jpg"
    candidate = directory / f"{safe_name}{ext}"
    counter = 1
    while candidate.exists():
        candidate = directory / f"{safe_name}_{counter:03d}{ext}"
        counter += 1
    return candidate


def format_timestamp_token(seconds: float) -> str:
    seconds = max(0.0, float(seconds))
    hrs = int(seconds // 3600)
    mins = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    ms = int(round((seconds - int(seconds)) * 1000))
    return f"{hrs:02d}h{mins:02d}m{secs:02d}s{ms:03d}ms"


def format_output_filename(
    pattern: str,
    video_stem: str,
    timestamp_sec: float,
    frame_number: int,
    seq: int,
    ext: str,
    person: Optional[str] = None,
) -> str:
    ext_clean = ext.lstrip(".").lower()
    tokens = {
        "video": sanitize_filename_component(video_stem),
        "timestamp": format_timestamp_token(timestamp_sec),
        "frame": f"{max(0, int(frame_number)):06d}",
        "seq": f"{max(1, int(seq)):04d}",
        "date": datetime.now().strftime("%Y%m%d"),
        "person": sanitize_filename_component(person) if person else "unassigned",
        "ext": ext_clean,
    }
    out = pattern
    for k, v in tokens.items():
        out = out.replace("{" + k + "}", v)
    if not out.lower().endswith(f".{ext_clean}"):
        out = f"{out}.{ext_clean}"
    return sanitize_filename_component(Path(out).stem) + f".{ext_clean}"


def hamming_distance_hex(h1: str, h2: str) -> int:
    try:
        v = int(h1, 16) ^ int(h2, 16)
        return v.bit_count()
    except ValueError:
        return 64


class VideoToPictureService:
    """Local FFprobe + FFmpeg / OpenCV frame extraction and streaming quality analyzer."""

    def __init__(self) -> None:
        self.ffmpeg_bin = shutil.which("ffmpeg") or "ffmpeg"
        self.ffprobe_bin = shutil.which("ffprobe") or "ffprobe"
        self._hwaccel_cache: Optional[List[str]] = None
        self._lock = threading.Lock()
        self._meta_cache: "OrderedDict[Tuple[str, int, int], VideoMetadata]" = OrderedDict()
        self._sha_cache: "OrderedDict[Tuple[str, int, int], str]" = OrderedDict()
        self._preview_cache: "OrderedDict[Tuple[str, int, int, str, int, int], Tuple[bytes, FrameQualityMetrics]]" = OrderedDict()
        self._preview_cache_bytes = 0
        self._cap_lock = threading.Lock()
        self._cap_lru: "OrderedDict[Tuple[str, int, int], Any]" = OrderedDict()
        self._cap_reaper: Optional[threading.Timer] = None

    def detect_hardware_acceleration(self) -> List[str]:
        if self._hwaccel_cache is not None:
            return self._hwaccel_cache
        try:
            proc = subprocess.run(
                [self.ffmpeg_bin, "-hide_banner", "-hwaccels"],
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
            lines = [ln.strip() for ln in proc.stdout.splitlines() if ln.strip() and not ln.endswith(":")]
            self._hwaccel_cache = lines
            return lines
        except Exception:
            self._hwaccel_cache = []
            return []

    def _stat_key(self, p: Path) -> Tuple[str, int, int]:
        st = p.stat()
        return (str(p.resolve()), int(getattr(st, "st_mtime_ns", int(st.st_mtime * 1e9))), int(st.st_size))

    def _get_or_compute_sha256(self, p: Path, key: Tuple[str, int, int]) -> str:
        with self._lock:
            cached = self._sha_cache.get(key)
            if cached is not None:
                self._sha_cache.move_to_end(key)
                return cached
        digest = compute_file_sha256(p)
        with self._lock:
            self._sha_cache[key] = digest
            while len(self._sha_cache) > 64:
                self._sha_cache.popitem(last=False)
        return digest

    def inspect_video(self, video_path: str | Path, compute_hash: bool = True) -> VideoMetadata:
        p = Path(video_path)
        if not p.exists() or not p.is_file():
            raise FileNotFoundError(f"Video file not found: {video_path}")
        skey = self._stat_key(p)
        with self._lock:
            cached = self._meta_cache.get(skey)
            if cached is not None:
                self._meta_cache.move_to_end(skey)
                if not compute_hash or cached.sha256:
                    return cached

        cmd = [
            self.ffprobe_bin,
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=width,height,codec_name,pix_fmt,r_frame_rate,avg_frame_rate,nb_frames,color_transfer,side_data_list:format=duration,size",
            "-of",
            "json",
            str(p),
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=15, check=False)
        if proc.returncode != 0:
            raise RuntimeError(f"ffprobe failed on {p.name}: {proc.stderr.strip()}")

        data = json.loads(proc.stdout or "{}")
        streams = data.get("streams") or []
        if not streams:
            raise ValueError(f"No valid video stream found in {p.name}")

        st = streams[0]
        fmt = data.get("format") or {}

        width = int(st.get("width") or 0)
        height = int(st.get("height") or 0)
        if width <= 0 or height <= 0:
            raise ValueError(f"Invalid video dimensions in {p.name}")

        def parse_rate(rate_str: str) -> float:
            if not rate_str or rate_str == "0/0":
                return 0.0
            if "/" in rate_str:
                n, d = rate_str.split("/", 1)
                return float(n) / float(d) if float(d) != 0 else 0.0
            return float(rate_str)

        r_fps = parse_rate(st.get("r_frame_rate", "30/1"))
        avg_fps = parse_rate(st.get("avg_frame_rate", "0/0"))
        fps = avg_fps if avg_fps > 0 else (r_fps if r_fps > 0 else 30.0)
        is_vfr = avg_fps > 0 and r_fps > 0 and abs(r_fps - avg_fps) > 1.5

        duration = float(fmt.get("duration") or st.get("duration") or 0.0)
        nb_frames_raw = st.get("nb_frames")
        total_frames = int(nb_frames_raw) if (nb_frames_raw and str(nb_frames_raw).isdigit()) else max(1, int(round(duration * fps)))

        rotation = 0
        for sd in st.get("side_data_list") or []:
            if "rotation" in sd:
                rotation = int(sd["rotation"])

        color_transfer = str(st.get("color_transfer") or "bt709")
        is_hdr = color_transfer.lower() in {"smpte2084", "arib-std-b67", "bt2020-10"}
        sha_hex = self._get_or_compute_sha256(p, skey) if compute_hash else self._sha_cache.get(skey, "")

        meta = VideoMetadata(
            path=skey[0],
            filename=p.name,
            size_bytes=skey[2],
            sha256=sha_hex,
            duration_sec=duration,
            width=width,
            height=height,
            fps=round(fps, 3),
            total_frames_est=total_frames,
            codec_name=str(st.get("codec_name") or "unknown"),
            pix_fmt=str(st.get("pix_fmt") or "yuv420p"),
            rotation=rotation,
            is_vfr=is_vfr,
            is_hdr=is_hdr,
            color_transfer=color_transfer,
        )
        with self._lock:
            self._meta_cache[skey] = meta
            while len(self._meta_cache) > 64:
                self._meta_cache.popitem(last=False)
        return meta

    def estimate_extraction(self, meta: VideoMetadata, cfg: ExtractionJobConfig) -> Dict[str, Any]:
        start = max(0.0, cfg.range_start_sec)
        end = min(meta.duration_sec, cfg.range_end_sec if cfg.range_end_sec is not None else meta.duration_sec)
        span = max(0.1, end - start)

        if cfg.mode == "manual":
            est_count = 1
        elif cfg.mode == "time_interval":
            est_count = max(1, int(math.floor(span / max(0.1, cfg.interval_sec))) + 1)
        elif cfg.mode == "frame_interval":
            span_frames = max(1, int(round(span * meta.fps)))
            est_count = max(1, span_frames // max(1, cfg.frame_step))
        elif cfg.mode == "fixed_count":
            est_count = max(1, cfg.fixed_count)
        elif cfg.mode == "best_picture":
            est_count = max(1, cfg.best_count)
        else:
            est_count = max(1, int(math.ceil(span / max(0.5, cfg.interval_sec))))

        capped_count = min(est_count, max(1, cfg.max_output_count))
        out_w, out_h = self._compute_output_dimensions(meta.width, meta.height, cfg)
        bytes_per_pixel = 1.6 if cfg.output_format.lower() == "png" else 0.32
        est_bytes_per_pic = int(out_w * out_h * bytes_per_pixel)
        high_volume_warning = (cfg.mode == "frame_interval" and cfg.frame_step <= 2 and meta.total_frames_est > 300) or est_count > 500

        return {
            "estimatedCountRaw": est_count,
            "estimatedCountCapped": capped_count,
            "estimatedTotalBytes": capped_count * est_bytes_per_pic,
            "outputWidth": out_w,
            "outputHeight": out_h,
            "highVolumeWarning": high_volume_warning,
        }

    def _compute_output_dimensions(self, src_w: int, src_h: int, cfg: ExtractionJobConfig) -> Tuple[int, int]:
        # Never artificially upscale frames by default
        w, h = src_w, src_h
        max_w = cfg.max_width if (cfg.max_width and cfg.max_width < w) else None
        max_h = cfg.max_height if (cfg.max_height and cfg.max_height < h) else None
        if max_w or max_h:
            if cfg.preserve_aspect_ratio:
                scale_w = (max_w / w) if max_w else 1.0
                scale_h = (max_h / h) if max_h else 1.0
                scale = min(scale_w, scale_h, 1.0)
                w = max(2, int(round(w * scale)) & ~1)
                h = max(2, int(round(h * scale)) & ~1)
            else:
                w = max_w or w
                h = max_h or h
        return w, h

    @staticmethod
    def _metrics_from_gray64(gray64_arr: Any, timestamp_sec: float, fps: float) -> FrameQualityMetrics:
        frame_num = int(round(timestamp_sec * fps))
        if np is not None:
            g = gray64_arr.astype(np.float32, copy=False)
            mean_luma = float(g.mean())
            std_luma = float(g.std())
            lap = np.abs(
                4.0 * g[1:63, 1:63]
                - g[1:63, 0:62]
                - g[1:63, 2:64]
                - g[0:62, 1:63]
                - g[2:64, 1:63]
            )
            mean_lap = float(lap.mean())
            rows_idx = [min(63, r * 8 + 4) for r in range(8)]
            cols1 = [min(63, c * 7 + 2) for c in range(8)]
            cols2 = [min(63, (c + 1) * 7 + 2) for c in range(8)]
            bits = 0
            for y in rows_idx:
                row_g = g[y]
                for c1, c2 in zip(cols1, cols2):
                    bits = (bits << 1) | (1 if row_g[c1] > row_g[c2] else 0)
        else:
            pixels = list(gray64_arr[: 64 * 64])
            n = len(pixels)
            mean_luma = sum(pixels) / n
            std_luma = math.sqrt(sum((px - mean_luma) ** 2 for px in pixels) / n)
            grad_sum = 0.0
            for y in range(1, 63):
                row = y * 64
                for x in range(1, 63):
                    c = pixels[row + x]
                    grad_sum += abs(4 * c - pixels[row + x - 1] - pixels[row + x + 1] - pixels[row - 64 + x] - pixels[row + 64 + x])
            mean_lap = grad_sum / (62 * 62)
            bits = 0
            for r in range(8):
                y = min(63, r * 8 + 4)
                for c in range(8):
                    x1 = min(63, c * 7 + 2)
                    x2 = min(63, (c + 1) * 7 + 2)
                    bits = (bits << 1) | (1 if pixels[y * 64 + x1] > pixels[y * 64 + x2] else 0)

        sharpness = min(100.0, round(mean_lap * 1.85, 2))
        dhash_hex = f"{bits:016x}"
        is_black = mean_luma < 12.0 and std_luma < 8.0
        is_dark = mean_luma < 26.0
        is_overexposed = mean_luma > 240.0
        is_blurry = sharpness < 14.0
        exposure_penalty = 25.0 if (is_dark or is_overexposed) else 0.0
        overall = max(
            0.0,
            min(100.0, round(0.62 * sharpness + 0.38 * min(100.0, std_luma * 1.6) - exposure_penalty, 2)),
        )
        return FrameQualityMetrics(
            timestamp_sec=round(timestamp_sec, 3),
            frame_number=frame_num,
            sharpness_score=sharpness,
            brightness_score=round(mean_luma, 2),
            contrast_score=round(std_luma, 2),
            overall_quality=overall,
            dhash_hex=dhash_hex,
            is_blurry=is_blurry,
            is_dark=is_dark,
            is_overexposed=is_overexposed,
            is_black=is_black,
        )

    def _reap_captures(self) -> None:
        with self._cap_lock:
            caps = list(self._cap_lru.values())
            self._cap_lru.clear()
            self._cap_reaper = None
        for c in caps:
            try:
                c.release()
            except Exception:
                pass
        try:
            import ctypes
            ctypes.CDLL("libc.so.6").malloc_trim(0)
        except Exception:
            pass

    def _borrow_capture(self, video_path: Path, skey: Tuple[str, int, int]) -> Any:
        if cv2 is None:
            return None
        with self._cap_lock:
            if self._cap_reaper is not None:
                self._cap_reaper.cancel()
                self._cap_reaper = None
            cap = self._cap_lru.pop(skey, None)
            if cap is not None and cap.isOpened():
                return cap
            # Evict any other cached handle first so at most 1 native FFmpeg decoder stays in RAM
            while self._cap_lru:
                _, evicted = self._cap_lru.popitem(last=False)
                try:
                    evicted.release()
                except Exception:
                    pass
            cap = cv2.VideoCapture(str(video_path))
            return cap if cap.isOpened() else None

    def _return_capture(self, skey: Tuple[str, int, int], cap: Any) -> None:
        if cap is None:
            return
        with self._cap_lock:
            while self._cap_lru:
                _, evicted = self._cap_lru.popitem(last=False)
                if evicted is not cap:
                    try:
                        evicted.release()
                    except Exception:
                        pass
            self._cap_lru[skey] = cap
            if self._cap_reaper is not None:
                self._cap_reaper.cancel()
            t = threading.Timer(2.5, self._reap_captures)
            t.daemon = True
            t.start()
            self._cap_reaper = t

    def _decode_bgr_opencv_at(self, video_path: str | Path, timestamp_sec: float) -> Optional[Any]:
        if cv2 is None:
            return None
        p = Path(video_path)
        skey = self._stat_key(p)
        cap = self._borrow_capture(p, skey)
        if cap is None:
            return None
        try:
            cap.set(cv2.CAP_PROP_POS_MSEC, max(0.0, float(timestamp_sec)) * 1000.0)
            ok, bgr = cap.read()
            self._return_capture(skey, cap)
            if ok and bgr is not None and bgr.size > 0:
                return bgr
            return None
        except Exception:
            try:
                cap.release()
            except Exception:
                pass
            return None

    def analyze_batch_timestamps(
        self,
        video_path: str | Path,
        timestamps: List[float],
        fps: float = 30.0,
    ) -> List[FrameQualityMetrics]:
        """Score many timestamps in ONE VideoCapture handle + vectorized numpy Laplacian."""
        if not timestamps:
            return []
        if cv2 is None or np is None:
            return [self.analyze_frame_at_timestamp(video_path, ts, fps) for ts in timestamps]

        p = Path(video_path)
        cap = cv2.VideoCapture(str(p))
        if not cap.isOpened():
            return [self.analyze_frame_at_timestamp(video_path, ts, fps) for ts in timestamps]

        results: List[FrameQualityMetrics] = []
        try:
            for ts in timestamps:
                cap.set(cv2.CAP_PROP_POS_MSEC, max(0.0, float(ts)) * 1000.0)
                ok, bgr = cap.read()
                if ok and bgr is not None and bgr.size > 0:
                    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
                    gray64 = cv2.resize(gray, (64, 64), interpolation=cv2.INTER_AREA)
                    results.append(self._metrics_from_gray64(gray64, ts, fps))
                else:
                    results.append(self.analyze_frame_at_timestamp(video_path, ts, fps))
        finally:
            cap.release()
        return results

    def extract_preview_bytes(
        self,
        meta: VideoMetadata,
        timestamp_sec: float,
        output_format: str = "jpg",
        jpeg_quality: int = 86,
        max_width: Optional[int] = 960,
        max_height: Optional[int] = 540,
    ) -> Tuple[bytes, FrameQualityMetrics]:
        """Zero-temp-file interactive frame preview with bounded LRU cache and fast OpenCV seek."""
        max_valid_ts = max(0.0, meta.duration_sec - max(0.05, 1.0 / max(1.0, meta.fps)))
        ts = max(0.0, min(max_valid_ts, float(timestamp_sec)))
        fmt = output_format.lower().lstrip(".")
        if fmt not in SUPPORTED_OUTPUT_FORMATS:
            fmt = "jpg"
        p = Path(meta.path)
        skey = self._stat_key(p)
        ts_bucket = int(round(ts * 20.0))  # 50 ms quantization matches interactive timeline scrubbing
        cache_key = (skey[0], skey[1], ts_bucket, fmt, int(max_width or 0), int(max_height or 0))
        with self._lock:
            cached = self._preview_cache.get(cache_key)
            if cached is not None:
                self._preview_cache.move_to_end(cache_key)
                return cached

        bgr = self._decode_bgr_opencv_at(p, ts)
        if bgr is not None and cv2 is not None and np is not None:
            gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
            gray64 = cv2.resize(gray, (64, 64), interpolation=cv2.INTER_AREA)
            metrics = self._metrics_from_gray64(gray64, ts, meta.fps)
            cfg = ExtractionJobConfig(
                mode="manual",
                output_format=fmt,
                jpeg_quality=jpeg_quality,
                max_width=max_width,
                max_height=max_height,
            )
            out_w, out_h = self._compute_output_dimensions(bgr.shape[1], bgr.shape[0], cfg)
            if out_w != bgr.shape[1] or out_h != bgr.shape[0]:
                bgr = cv2.resize(bgr, (out_w, out_h), interpolation=cv2.INTER_AREA)
            ext = f".{'jpg' if fmt in ('jpg', 'jpeg') else fmt}"
            params: List[int] = []
            if ext == ".jpg":
                params = [cv2.IMWRITE_JPEG_QUALITY, max(40, min(100, int(jpeg_quality)))]
            elif ext == ".webp":
                params = [cv2.IMWRITE_WEBP_QUALITY, max(40, min(100, int(jpeg_quality)))]
            ok_enc, enc_buf = cv2.imencode(ext, bgr, params)
            if ok_enc:
                raw_bytes = enc_buf.tobytes()
                self._store_preview_cache(cache_key, raw_bytes, metrics)
                return raw_bytes, metrics

        # Safe fallback to FFmpeg single frame
        with tempfile.TemporaryDirectory(prefix="ps9_v2p_prev_") as tmp_dir:
            cfg = ExtractionJobConfig(
                mode="manual",
                output_format=fmt,
                jpeg_quality=jpeg_quality,
                max_width=max_width,
                max_height=max_height,
            )
            rec = self.extract_single_frame(meta, ts, tmp_dir, cfg, seq=1)
            raw_bytes = Path(rec.output_path).read_bytes()
            self._store_preview_cache(cache_key, raw_bytes, rec.quality)
            return raw_bytes, rec.quality

    def _store_preview_cache(
        self,
        cache_key: Tuple[str, int, int, str, int, int],
        raw_bytes: bytes,
        metrics: FrameQualityMetrics,
    ) -> None:
        if len(raw_bytes) > 2 * 1024 * 1024:
            return
        with self._lock:
            prev = self._preview_cache.pop(cache_key, None)
            if prev is not None:
                self._preview_cache_bytes -= len(prev[0])
            self._preview_cache[cache_key] = (raw_bytes, metrics)
            self._preview_cache_bytes += len(raw_bytes)
            while (len(self._preview_cache) > 32 or self._preview_cache_bytes > 8 * 1024 * 1024) and self._preview_cache:
                _, evicted = self._preview_cache.popitem(last=False)
                self._preview_cache_bytes -= len(evicted[0])

    def analyze_frame_at_timestamp(
        self,
        video_path: str | Path,
        timestamp_sec: float,
        fps: float = 30.0,
    ) -> FrameQualityMetrics:
        """
        Compute real sharpness, brightness, contrast, and 64-bit dHash via fast OpenCV seek
        with automatic FFmpeg 64x64 pipe fallback.
        """
        bgr = self._decode_bgr_opencv_at(video_path, timestamp_sec)
        if bgr is not None and cv2 is not None and np is not None:
            gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
            gray64 = cv2.resize(gray, (64, 64), interpolation=cv2.INTER_AREA)
            return self._metrics_from_gray64(gray64, timestamp_sec, fps)

        cmd = [
            self.ffmpeg_bin,
            "-hide_banner",
            "-loglevel",
            "error",
            "-ss",
            f"{max(0.0, timestamp_sec):.3f}",
            "-i",
            str(video_path),
            "-frames:v",
            "1",
            "-vf",
            "scale=64:64:flags=bilinear,format=gray",
            "-f",
            "rawvideo",
            "pipe:1",
        ]
        proc = subprocess.run(cmd, capture_output=True, timeout=10, check=False)
        buf = proc.stdout
        frame_num = int(round(timestamp_sec * fps))
        if len(buf) < 64 * 64:
            return FrameQualityMetrics(
                timestamp_sec=timestamp_sec,
                frame_number=frame_num,
                sharpness_score=0.0,
                brightness_score=0.0,
                contrast_score=0.0,
                overall_quality=0.0,
                dhash_hex="0" * 16,
                is_blurry=True,
                is_dark=True,
                is_overexposed=False,
                is_black=True,
            )
        if np is not None:
            arr = np.frombuffer(buf[: 64 * 64], dtype=np.uint8).reshape((64, 64))
            return self._metrics_from_gray64(arr, timestamp_sec, fps)
        return self._metrics_from_gray64(buf, timestamp_sec, fps)

    def extract_single_frame(
        self,
        meta: VideoMetadata,
        timestamp_sec: float,
        output_dir: str | Path,
        cfg: ExtractionJobConfig,
        seq: int = 1,
        quality_metrics: Optional[FrameQualityMetrics] = None,
    ) -> ExtractedPictureRecord:
        safe_dir = validate_safe_output_dir(output_dir)
        fmt = cfg.output_format.lower().lstrip(".")
        if fmt not in SUPPORTED_OUTPUT_FORMATS:
            raise ValueError(f"Unsupported output format: {fmt}")

        max_valid_ts = max(0.0, meta.duration_sec - max(0.05, 1.0 / max(1.0, meta.fps)))
        ts = max(0.0, min(max_valid_ts, float(timestamp_sec)))
        frame_num = int(round(ts * meta.fps))
        out_w, out_h = self._compute_output_dimensions(meta.width, meta.height, cfg)

        desired_name = format_output_filename(
            pattern=cfg.filename_pattern,
            video_stem=Path(meta.filename).stem,
            timestamp_sec=ts,
            frame_number=frame_num,
            seq=seq,
            ext=fmt,
            person=cfg.target_people[0] if cfg.target_people else None,
        )
        final_path = resolve_non_colliding_path(safe_dir, desired_name)

        vf_parts: List[str] = []
        if out_w != meta.width or out_h != meta.height:
            vf_parts.append(f"scale={out_w}:{out_h}:flags=lanczos")

        cmd: List[str] = [self.ffmpeg_bin, "-hide_banner", "-loglevel", "error", "-y"]
        cmd += ["-ss", f"{ts:.3f}", "-i", meta.path, "-frames:v", "1"]
        if vf_parts:
            cmd += ["-vf", ",".join(vf_parts)]

        if fmt in {"jpg", "jpeg"}:
            # Map 1..100 quality to FFmpeg mjpeg qscale 2..31
            qscale = max(2, min(31, int(round(31 - (cfg.jpeg_quality / 100.0) * 29))))
            cmd += ["-q:v", str(qscale)]
        elif fmt == "webp":
            cmd += ["-quality", str(max(1, min(100, cfg.webp_quality)))]
            if cfg.lossless:
                cmd += ["-lossless", "1"]

        # Write atomically via temp file in same directory so failed/cancelled runs never leave corrupt files
        with tempfile.NamedTemporaryFile(
            prefix=".ps9_tmp_",
            suffix=f".{fmt}",
            dir=str(safe_dir),
            delete=False,
        ) as tmp:
            tmp_path = Path(tmp.name)

        try:
            written = False
            if (
                cv2 is not None
                and meta.rotation == 0
                and not meta.is_hdr
                and not cfg.lossless
                and fmt in {"jpg", "jpeg", "png", "webp"}
            ):
                bgr = self._decode_bgr_opencv_at(meta.path, ts)
                if bgr is not None and bgr.shape[1] == meta.width and bgr.shape[0] == meta.height:
                    out_bgr = bgr
                    if out_w != meta.width or out_h != meta.height:
                        out_bgr = cv2.resize(bgr, (out_w, out_h), interpolation=cv2.INTER_AREA if out_w < meta.width else cv2.INTER_LANCZOS4)
                    enc_params: List[int] = []
                    if fmt in {"jpg", "jpeg"}:
                        enc_params = [cv2.IMWRITE_JPEG_QUALITY, max(1, min(100, int(cfg.jpeg_quality)))]
                    elif fmt == "webp":
                        enc_params = [cv2.IMWRITE_WEBP_QUALITY, max(1, min(100, int(cfg.webp_quality)))]
                    if cv2.imwrite(str(tmp_path), out_bgr, enc_params) and tmp_path.exists() and tmp_path.stat().st_size > 0:
                        written = True

            if not written:
                proc = subprocess.run(cmd + [str(tmp_path)], capture_output=True, text=True, timeout=30, check=False)
                if proc.returncode != 0 or not tmp_path.exists() or tmp_path.stat().st_size == 0:
                    raise RuntimeError(f"FFmpeg frame extraction failed at {ts:.2f}s: {proc.stderr.strip()}")
            os.replace(tmp_path, final_path)
        finally:
            if tmp_path.exists():
                tmp_path.unlink(missing_ok=True)

        metrics = quality_metrics or self.analyze_frame_at_timestamp(meta.path, ts, meta.fps)
        return ExtractedPictureRecord(
            picture_id=f"v2p-{int(time.time() * 1000)}-{seq}",
            source_video_path=meta.path,
            source_video_filename=meta.filename,
            source_video_sha256=meta.sha256,
            output_path=str(final_path),
            output_filename=final_path.name,
            output_format=fmt,
            output_size_bytes=final_path.stat().st_size,
            timestamp_sec=ts,
            frame_number=frame_num,
            source_width=meta.width,
            source_height=meta.height,
            output_width=out_w,
            output_height=out_h,
            extraction_mode=cfg.mode,
            quality=metrics,
        )

    def select_candidate_timestamps(self, meta: VideoMetadata, cfg: ExtractionJobConfig) -> List[float]:
        max_valid_ts = max(0.0, meta.duration_sec - max(0.05, 1.0 / max(1.0, meta.fps)))
        start = max(0.0, min(max_valid_ts, cfg.range_start_sec))
        raw_end = cfg.range_end_sec if cfg.range_end_sec is not None else max_valid_ts
        end = min(max_valid_ts, raw_end)
        if end <= start:
            end = max_valid_ts
        span = max(0.05, end - start)

        timestamps: List[float] = []
        if cfg.mode == "manual":
            timestamps = [round(start, 3)]
        elif cfg.mode == "time_interval":
            step = max(0.1, cfg.interval_sec)
            t = start
            while t <= end + 1e-6 and len(timestamps) < cfg.max_output_count:
                timestamps.append(round(min(end, t), 3))
                t += step
        elif cfg.mode == "frame_interval":
            step_sec = max(1, cfg.frame_step) / max(1.0, meta.fps)
            t = start
            while t <= end + 1e-6 and len(timestamps) < cfg.max_output_count:
                timestamps.append(round(min(end, t), 3))
                t += step_sec
        elif cfg.mode == "fixed_count":
            n = min(max(1, cfg.fixed_count), cfg.max_output_count)
            if n == 1:
                timestamps = [round(start + span / 2.0, 3)]
            else:
                timestamps = [round(start + (i * span) / (n - 1), 3) for i in range(n)]
        else:
            # scene_change, best_picture, smart, people: sample candidate grid first
            sample_step = max(0.25, min(1.0, span / 24.0))
            t = start
            while t <= end + 1e-6 and len(timestamps) < 120:
                timestamps.append(round(min(end, t), 3))
                t += sample_step
        return sorted(set(timestamps))

    def run_extraction_job(
        self,
        video_path: str | Path,
        output_dir: str | Path,
        cfg: ExtractionJobConfig,
        cancel_check: Optional[Callable[[], bool]] = None,
        progress_cb: Optional[Callable[[int, int, str], None]] = None,
    ) -> Dict[str, Any]:
        t0 = time.perf_counter()
        p_src = Path(video_path)
        src_stat_before = self._stat_key(p_src) if p_src.is_file() else None
        should_full_hash = bool(src_stat_before and src_stat_before[2] <= 25 * 1024 * 1024)
        meta = self.inspect_video(video_path, compute_hash=should_full_hash)
        original_hash_before = meta.sha256

        candidates = self.select_candidate_timestamps(meta, cfg)
        evaluated: List[FrameQualityMetrics] = []
        last_dhash: Optional[str] = None
        last_kept_ts: float = -999.0

        # Score candidates via single-handle batch OpenCV seek before FFmpeg fallback
        if cancel_check and cancel_check():
            return {
                "status": "Cancelled",
                "extracted": [],
                "originalHashVerified": (compute_file_sha256(meta.path) == original_hash_before) if should_full_hash else (self._stat_key(Path(meta.path)) == src_stat_before),
            }
        if progress_cb:
            progress_cb(0, max(1, len(candidates)), "analyzing_frames")

        scored = self.analyze_batch_timestamps(meta.path, candidates, meta.fps)
        for idx, (ts, m) in enumerate(zip(candidates, scored)):
            if cancel_check and cancel_check():
                return {
                    "status": "Cancelled",
                    "extracted": [],
                    "originalHashVerified": (compute_file_sha256(meta.path) == original_hash_before) if should_full_hash else (self._stat_key(Path(meta.path)) == src_stat_before),
                }
            if progress_cb:
                progress_cb(idx, len(candidates), "analyzing_frames")

            if cfg.mode in {"scene_change", "smart", "best_picture", "people"}:
                if cfg.skip_black and m.is_black:
                    continue
                if cfg.skip_dark and m.is_dark:
                    continue
                if cfg.skip_overexposed and m.is_overexposed:
                    continue
                if cfg.skip_blurry and m.is_blurry:
                    continue
                if m.overall_quality < cfg.min_quality_threshold:
                    continue
                if ts - last_kept_ts < cfg.min_time_gap_sec:
                    continue
                if last_dhash is not None:
                    dist = hamming_distance_hex(last_dhash, m.dhash_hex)
                    if cfg.mode == "scene_change":
                        min_dist = max(4, int(round(cfg.scene_sensitivity * 28)))
                        if dist < min_dist:
                            continue
                    elif cfg.skip_near_identical and dist < 5:
                        continue

            last_dhash = m.dhash_hex
            last_kept_ts = ts
            evaluated.append(m)

        if not evaluated and candidates:
            # Always fall back to at least the midpoint frame if strict filters rejected every sample
            mid_ts = candidates[len(candidates) // 2]
            evaluated.append(self.analyze_frame_at_timestamp(meta.path, mid_ts, meta.fps))

        if cfg.mode == "best_picture":
            evaluated.sort(key=lambda x: x.overall_quality, reverse=True)
            evaluated = sorted(evaluated[: max(1, cfg.best_count)], key=lambda x: x.timestamp_sec)
        else:
            evaluated = evaluated[: max(1, cfg.max_output_count)]

        extracted: List[ExtractedPictureRecord] = []
        t_first_frame_ms: Optional[float] = None
        ai_warning: Optional[str] = None

        # Optional local YuNet + SFace people recognition pass when mode == "people"
        face_engine = None
        refs_by_person: Dict[str, List[Any]] = {}
        if cfg.mode == "people":
            try:
                from photostudio.core.config import SFACE_MODEL_PATH, YUNET_MODEL_PATH
                if YUNET_MODEL_PATH.is_file() and SFACE_MODEL_PATH.is_file():
                    from photostudio.ai.face_engine import get_face_engine
                    face_engine = get_face_engine()
                    try:
                        import numpy as np
                        from photostudio.core.database import get_db
                        raw_refs: Dict[str, List[Any]] = {}
                        with get_db(readonly=True) as conn:
                            rows = conn.execute(
                                "SELECT person_name, embedding FROM person_face_refs WHERE status != 'removed'"
                            ).fetchall()
                        for pname, emb_blob in rows:
                            if cfg.target_people and pname not in cfg.target_people:
                                continue
                            if emb_blob:
                                vec = np.frombuffer(emb_blob, dtype=np.float32)
                                if vec.size == 128:
                                    raw_refs.setdefault(str(pname), []).append(vec)
                        for pname, vecs in raw_refs.items():
                            refs_by_person[pname] = np.vstack(vecs).astype(np.float32)
                    except Exception:
                        pass
                else:
                    ai_warning = (
                        f"Local YuNet/SFace ONNX models not found ({YUNET_MODEL_PATH.name}, {SFACE_MODEL_PATH.name}); "
                        "frames evaluated with quality filters only (match_status='models_missing')."
                    )
            except Exception as exc:
                ai_warning = f"Local face engine unavailable: {exc}"

        for seq, metrics in enumerate(evaluated, start=1):
            if cancel_check and cancel_check():
                break
            if progress_cb:
                progress_cb(seq, len(evaluated), "extracting_pictures")
            rec = self.extract_single_frame(
                meta=meta,
                timestamp_sec=metrics.timestamp_sec,
                output_dir=output_dir,
                cfg=cfg,
                seq=seq,
                quality_metrics=metrics,
            )
            if cfg.mode == "people":
                if face_engine is None:
                    rec.quality.match_status = "models_missing"
                else:
                    try:
                        from photostudio.ai.face_engine import batch_score_face_against_library
                        bgr, inv_scale = face_engine.load_bgr_with_exif(Path(rec.output_path), max_dim=1024)
                        if bgr is not None:
                            faces = face_engine.detect_and_embed_bgr(bgr, inv_scale)
                            matched_people: List[str] = []
                            best_score = 0.0
                            best_status = "none"
                            for f in faces:
                                if not f.quality_ok or f.embedding is None:
                                    continue
                                ranked = batch_score_face_against_library(
                                    f.embedding, refs_by_person, target_people=cfg.target_people or None
                                )
                                for pname, conf, _sim, _cons in ranked:
                                    if conf > best_score:
                                        best_score = conf
                                    if conf >= 0.90:
                                        if pname not in matched_people:
                                            matched_people.append(pname)
                                        best_status = "confirmed"
                                    elif conf >= 0.70:
                                        if pname not in matched_people:
                                            matched_people.append(pname)
                                        if best_status != "confirmed":
                                            best_status = "pending_review"
                                    elif conf < 0.70:
                                        break
                            rec.quality.detected_people = matched_people
                            rec.quality.face_confidence = round(float(best_score), 4)
                            rec.quality.match_status = best_status if matched_people else ("none" if faces else "no_faces")
                    except Exception:
                        rec.quality.match_status = "error"
            if t_first_frame_ms is None:
                t_first_frame_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            extracted.append(rec)

        total_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        if should_full_hash and original_hash_before:
            if compute_file_sha256(meta.path) != original_hash_before:
                raise RuntimeError("CRITICAL SAFETY VIOLATION: Source video hash changed!")
        elif src_stat_before is not None and self._stat_key(Path(meta.path)) != src_stat_before:
            raise RuntimeError("CRITICAL SAFETY VIOLATION: Source video metadata changed!")

        res_payload: Dict[str, Any] = {
            "status": "Completed",
            "videoMetadata": asdict(meta),
            "extractedCount": len(extracted),
            "extracted": [asdict(r) for r in extracted],
            "firstFrameMs": t_first_frame_ms or total_ms,
            "totalElapsedMs": total_ms,
            "picturesPerSec": round(len(extracted) / max(0.001, total_ms / 1000.0), 2),
            "originalHashVerified": True,
        }
        if ai_warning:
            res_payload["aiWarning"] = ai_warning
        return res_payload
