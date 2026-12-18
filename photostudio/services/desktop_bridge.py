"""PhotoStudio V9 Desktop Bridge Services (Loopback Bootstrap, Snapshot, V2P, FFmpeg Trim, Preferences)."""
from __future__ import annotations

import base64
from collections import OrderedDict
import datetime
import hashlib
import hmac
import io
import json
import os
import secrets
import shutil
import subprocess
import tempfile
import threading
import time
from dataclasses import asdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import quote, urlparse

from ..core import config as _cfg
from ..core.config import (
    AI_MODEL_VERSION,
    BUILD_VERSION,
)
from ..core.database import get_db
from .device_manager_service import get_device_manager
from .media_health_service import get_media_health_summary, map_health_status
from .mobile_sync_service import _collision_safe_path, _hash_token, safe_resolve_source_path
from .task_scheduler_service import get_task_scheduler
from .video_to_picture_service import (
    ExtractionJobConfig,
    VideoToPictureService,
    validate_safe_output_dir,
)

DESKTOP_LOCAL_DEVICE_ID = "desktop_local_ui"

_BRIDGE_LOCK = threading.Lock()
_V2P_SERVICE = VideoToPictureService()
_V2P_TASKS: List[Dict[str, Any]] = []
_DESKTOP_COOKIE_HASH: Optional[str] = None
_THUMB_INFLIGHT_LOCK = threading.Lock()
_THUMB_INFLIGHT: Dict[str, threading.Event] = {}
_FACE_MEM_CACHE: "OrderedDict[str, bytes]" = OrderedDict()
_FACE_MEM_CACHE_BYTES = 0
_FACE_MEM_CACHE_MAX_BYTES = 4 * 1024 * 1024  # 4 MiB hard cap
_FACE_MISS_CACHE: "OrderedDict[str, float]" = OrderedDict()
_THUMB_MEM_LOCK = threading.Lock()
_THUMB_MEM_CACHE: "OrderedDict[str, bytes]" = OrderedDict()
_THUMB_MEM_MAX = 256

_PERF_PROFILES: Dict[str, Dict[str, Any]] = {
    "auto": {"label": "Automatic (Hardware Adaptive)", "cvThreads": 2, "workerConcurrency": 2, "thumbDecodeDim": 320, "faceTiling": False},
    "battery_saver": {"label": "Battery Saver", "cvThreads": 1, "workerConcurrency": 1, "thumbDecodeDim": 256, "faceTiling": False},
    "smooth_ui": {"label": "Smooth UI Priority", "cvThreads": 1, "workerConcurrency": 1, "thumbDecodeDim": 256, "faceTiling": False},
    "balanced": {"label": "Balanced (Recommended for i3)", "cvThreads": 2, "workerConcurrency": 2, "thumbDecodeDim": 320, "faceTiling": True},
    "max_processing": {"label": "Maximum Processing", "cvThreads": 4, "workerConcurrency": 3, "thumbDecodeDim": 360, "faceTiling": True},
    "custom": {"label": "Custom", "cvThreads": 2, "workerConcurrency": 2, "thumbDecodeDim": 320, "faceTiling": True},
}
_ACTIVE_PERF_STATE: Dict[str, Any] = {
    "profile": "auto",
    "cvThreads": 2,
    "workerConcurrency": 2,
    "thumbDecodeDim": 320,
    "faceTiling": False,
}

_DESKTOP_PERMISSIONS: Dict[str, bool] = {
    "browse_library": True,
    "upload_media": True,
    "download_media": True,
    "sync_folders": True,
    "manage_albums": True,
    "manage_people": True,
    "manage_ai_tasks": True,
    "review_ai_matches": True,
    "admin_controls": True,
}


def is_loopback_ip(ip: str) -> bool:
    return ip in ("127.0.0.1", "::1", "::ffff:127.0.0.1")


def is_allowed_desktop_origin(origin: str) -> bool:
    """Allow CORS strictly for local loopback / Tauri desktop shell origins."""
    if not origin:
        return False
    clean = origin.strip()
    try:
        parsed = urlparse(clean)
    except Exception:
        return False
    scheme = (parsed.scheme or "").lower()
    host = (parsed.hostname or "").lower()
    if scheme == "tauri" and host in ("localhost", ""):
        return True
    if scheme in ("http", "https") and host in ("127.0.0.1", "localhost", "::1", "tauri.localhost"):
        return True
    return False


def verify_desktop_loopback_cookie(cookie_header: str, client_ip: str) -> bool:
    """Verify HttpOnly desktop loopback cookie for direct <img>/<video> Range playback."""
    if not is_loopback_ip(client_ip) or not cookie_header or not _DESKTOP_COOKIE_HASH:
        return False
    for part in cookie_header.split(";"):
        k, _, v = part.strip().partition("=")
        if k == "ps_desktop_sid" and v:
            cand = hashlib.sha256(v.encode("utf-8")).hexdigest()
            return hmac.compare_digest(cand, _DESKTOP_COOKIE_HASH)
    return False


def bootstrap_local_desktop_session(client_ip: str) -> Tuple[int, Dict[str, Any], Optional[str]]:
    """Issue a local-only authenticated session for the desktop shell (loopback only)."""
    global _DESKTOP_COOKIE_HASH
    if not is_loopback_ip(client_ip):
        return 403, {"error": "Desktop bootstrap is restricted strictly to loopback (127.0.0.1)."}, None

    token = secrets.token_urlsafe(32)
    cookie_val = secrets.token_urlsafe(24)
    now_iso = datetime.datetime.now().isoformat(timespec="seconds")

    with _BRIDGE_LOCK:
        _DESKTOP_COOKIE_HASH = hashlib.sha256(cookie_val.encode("utf-8")).hexdigest()

    with get_db() as conn:
        conn.execute(
            "INSERT INTO mobile_devices("
            "device_id, device_name, device_model, os_version, auth_token_hash, permissions_json, "
            "private_authorized, approved_networks_json, ip_address, last_seen, revoked, created_at, "
            "installation_id, installation_type, apk_version, backup_dest_dir, approval_status"
            ") VALUES(?, 'PhotoStudio V9 Desktop UI', 'Ubuntu/Linux Desktop', 'V9-Native', ?, ?, 0, '[\"127.0.0.1\"]', ?, ?, 0, ?, 'desktop_local', 'desktop', ?, 'Desktop_Local', 'approved') "
            "ON CONFLICT(device_id) DO UPDATE SET "
            "auth_token_hash=excluded.auth_token_hash, permissions_json=excluded.permissions_json, "
            "ip_address=excluded.ip_address, last_seen=excluded.last_seen, revoked=0, approval_status='approved'",
            (
                DESKTOP_LOCAL_DEVICE_ID,
                _hash_token(token),
                json.dumps(_DESKTOP_PERMISSIONS),
                client_ip,
                now_iso,
                now_iso,
                BUILD_VERSION,
            ),
        )

    payload = {
        "ok": True,
        "device_id": DESKTOP_LOCAL_DEVICE_ID,
        "auth_token": token,
        "controller_version": BUILD_VERSION,
        "api_version": "v1",
        "model_version": AI_MODEL_VERSION,
        "media_root": str(_cfg.SOURCE_DIR),
        "data_dir": str(_cfg.APP_DIR),
        "safe_preview_mode": _cfg.is_safe_preview_mode(),
        "operating_mode": "functional_test" if _cfg.is_functional_test_mode() else ("readonly_preview" if _cfg.is_safe_preview_mode() else "standard"),
        "functional_test_mode": _cfg.is_functional_test_mode(),
        "external_media_read_only": _cfg.is_external_media_mutation_forbidden(),
        "drive_mounted": _cfg.is_external_library_mounted(),
        "v9_test_output_dir": str(_cfg.V9_TEST_OUTPUT_DIR),
        "hwaccels": _V2P_SERVICE.detect_hardware_acceleration(),
        "models_present": bool(_cfg.YUNET_MODEL_PATH.is_file() and _cfg.SFACE_MODEL_PATH.is_file()),
    }
    return 200, payload, cookie_val


def _resolve_desktop_path(raw_path: str) -> Path:
    """Resolve a path strictly inside SOURCE_DIR or APP_DIR without '..' traversal."""
    if not raw_path or "\x00" in raw_path:
        raise ValueError("Invalid empty or malformed path")
    p = Path(raw_path)
    if ".." in p.parts:
        raise ValueError("Path traversal ('..') is forbidden")
    if not p.is_absolute():
        return safe_resolve_source_path(raw_path)
    resolved = p.resolve()
    allowed_roots = [_cfg.SOURCE_DIR.resolve(), _cfg.APP_DIR.resolve()]
    for root in allowed_roots:
        if resolved == root or root in resolved.parents:
            return resolved
    raise ValueError("Path escapes allowed PhotoStudio library or data root")


def _resolve_desktop_output_dir(raw_dir: str) -> Path:
    if not raw_dir or "\x00" in raw_dir:
        raise ValueError("Invalid output directory")
    p = Path(raw_dir)
    if ".." in p.parts:
        raise ValueError("Path traversal ('..') is forbidden")
    if _cfg.is_safe_preview_mode() or _cfg.is_isolated_data_dir() or _cfg.is_functional_test_mode():
        # Confine ALL V2P / trim outputs strictly to V9's isolated test output dir
        sub = p.name if not p.is_absolute() else (p.name or "v2p")
        safe_sub = "".join(c if c.isalnum() or c in "-_." else "_" for c in sub) or "v2p"
        target = (_cfg.V9_TEST_OUTPUT_DIR / safe_sub).resolve()
        return validate_safe_output_dir(target, allowed_parent=_cfg.V9_TEST_OUTPUT_DIR.resolve())
    if not p.is_absolute():
        target = safe_resolve_source_path(raw_dir)
        target.mkdir(parents=True, exist_ok=True)
        return target
    resolved = p.resolve()
    for root in (_cfg.SOURCE_DIR.resolve(), _cfg.APP_DIR.resolve()):
        if resolved == root or root in resolved.parents:
            return validate_safe_output_dir(resolved, allowed_parent=root)
    raise ValueError("Output directory escapes allowed PhotoStudio library or data root")


def _face_cache_put(key: str, data: bytes) -> None:
    global _FACE_MEM_CACHE_BYTES
    if not data or len(data) > 512 * 1024:
        return
    with _BRIDGE_LOCK:
        prev = _FACE_MEM_CACHE.pop(key, None)
        if prev is not None:
            _FACE_MEM_CACHE_BYTES -= len(prev)
        _FACE_MEM_CACHE[key] = data
        _FACE_MEM_CACHE_BYTES += len(data)
        while _FACE_MEM_CACHE_BYTES > _FACE_MEM_CACHE_MAX_BYTES and _FACE_MEM_CACHE:
            _, evicted = _FACE_MEM_CACHE.popitem(last=False)
            _FACE_MEM_CACHE_BYTES -= len(evicted)


def _crop_face_bytes_from_source(
    src_path: Path,
    bbox: Tuple[int, int, int, int],
    size: int = 192,
    video_ts: float = 0.0,
) -> Optional[bytes]:
    """Read-only face cropper producing a crisp square JPEG portrait without modifying originals."""
    if not src_path.is_file():
        return None
    bx, by, bw, bh = bbox
    ext = src_path.suffix.lower()
    is_vid = ext in {".mp4", ".mov", ".m4v", ".avi", ".mkv", ".webm", ".3gp"}
    try:
        from PIL import Image, ImageOps
        Image.MAX_IMAGE_PIXELS = 120_000_000
        if is_vid:
            import cv2  # type: ignore
            bgr = _V2P_SERVICE._decode_bgr_opencv_at(src_path, max(0.0, float(video_ts or 0.5)))
            if bgr is None:
                return None
            im = Image.fromarray(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))
        else:
            with Image.open(src_path) as raw_im:
                im = ImageOps.exif_transpose(raw_im)
                if im.mode != "RGB":
                    im = im.convert("RGB")
                else:
                    im = im.copy()
        iw, ih = im.size
        if iw <= 0 or ih <= 0:
            return None
        if bw > 0 and bh > 0:
            pad_x = max(8, int(bw * 0.28))
            pad_y_top = max(8, int(bh * 0.34))
            pad_y_bot = max(8, int(bh * 0.24))
            cx1 = max(0, bx - pad_x)
            cy1 = max(0, by - pad_y_top)
            cx2 = min(iw, bx + bw + pad_x)
            cy2 = min(ih, by + bh + pad_y_bot)
            # Enforce square aspect centered on bbox while staying inside image
            cw, ch = cx2 - cx1, cy2 - cy1
            side = max(cw, ch)
            mid_x, mid_y = (cx1 + cx2) // 2, (cy1 + cy2) // 2
            sx1 = max(0, min(iw - side, mid_x - side // 2)) if side <= iw else 0
            sy1 = max(0, min(ih - side, mid_y - side // 2)) if side <= ih else 0
            sx2 = min(iw, sx1 + side) if side <= iw else iw
            sy2 = min(ih, sy1 + side) if side <= ih else ih
            if sx2 > sx1 and sy2 > sy1:
                im = im.crop((sx1, sy1, sx2, sy2))
        else:
            side = min(iw, ih)
            sx1 = (iw - side) // 2
            sy1 = max(0, (ih - side) // 4)
            im = im.crop((sx1, sy1, sx1 + side, sy1 + side))

        im.thumbnail((size, size), Image.Resampling.BILINEAR)
        buf = io.BytesIO()
        im.save(buf, format="JPEG", quality=86)
        return buf.getvalue()
    except Exception:
        return None


def _try_read_existing_crop(crop_path_str: Optional[str], size: int) -> Optional[bytes]:
    if not crop_path_str:
        return None
    p = Path(crop_path_str)
    try:
        resolved = p.resolve()
    except Exception:
        return None
    allowed_roots = [_cfg.SOURCE_DIR.resolve(), _cfg.APP_DIR.resolve()]
    for extra in (_cfg.AI_FACE_DIR, _cfg.LEGACY_AI_FACE_DIR):
        if extra:
            try:
                allowed_roots.append(extra.resolve())
            except Exception:
                pass
    if not any(resolved == r or r in resolved.parents for r in allowed_roots):
        return None
    if not resolved.is_file():
        return None
    try:
        raw = resolved.read_bytes()
        if len(raw) <= 32 * 1024 and size >= 160:
            return raw
        from PIL import Image
        with Image.open(io.BytesIO(raw)) as im:
            im = im.convert("RGB")
            im.thumbnail((size, size), Image.Resampling.BILINEAR)
            out = io.BytesIO()
            im.save(out, format="JPEG", quality=86)
            return out.getvalue()
    except Exception:
        return None


def get_face_crop_cached_or_generate(
    crop_type: str,
    item_id: Optional[int] = None,
    person_name: Optional[str] = None,
    size: int = 192,
) -> Optional[bytes]:
    """Cached face-crop retrieval/generation strictly confined to V9 THUMB_DIR/face_crops."""
    bounded_size = 128 if size <= 140 else (192 if size <= 220 else 280)
    ctype = (crop_type or "review").strip().lower()
    ident = f"{ctype}:{item_id or 0}:{person_name or ''}:{bounded_size}"
    cache_hash = hashlib.sha256(ident.encode("utf-8")).hexdigest()

    with _BRIDGE_LOCK:
        mem_hit = _FACE_MEM_CACHE.get(cache_hash)
        if mem_hit is not None:
            _FACE_MEM_CACHE.move_to_end(cache_hash)
            return mem_hit
        miss_exp = _FACE_MISS_CACHE.get(cache_hash)
        if miss_exp is not None:
            if miss_exp > time.monotonic():
                return None
            _FACE_MISS_CACHE.pop(cache_hash, None)

    face_dir = _cfg.THUMB_DIR / "face_crops"
    face_dir.mkdir(parents=True, exist_ok=True)
    disk_path = face_dir / f"{cache_hash}.jpg"
    if disk_path.is_file() and disk_path.stat().st_size > 0:
        data = disk_path.read_bytes()
        _face_cache_put(cache_hash, data)
        return data

    # Single-flight coordination so bursts on the same face crop decode once
    is_owner = False
    with _THUMB_INFLIGHT_LOCK:
        ev = _THUMB_INFLIGHT.get(cache_hash)
        if ev is None:
            ev = threading.Event()
            _THUMB_INFLIGHT[cache_hash] = ev
            is_owner = True
    if not is_owner:
        ev.wait(timeout=8.0)
        if disk_path.is_file() and disk_path.stat().st_size > 0:
            return disk_path.read_bytes()
        return None

    try:
        img_bytes: Optional[bytes] = None
        if ctype == "review" and item_id:
            with get_db(readonly=True) as conn:
                row = conn.execute(
                    "SELECT path, COALESCE(crop_path, ''), COALESCE(x,0), COALESCE(y,0), COALESCE(w,0), COALESCE(h,0), COALESCE(video_timestamp, 0.0) "
                    "FROM person_scan_results WHERE rowid = ?",
                    (int(item_id),),
                ).fetchone()
            if row:
                img_bytes = _try_read_existing_crop(row[1], bounded_size)
                if img_bytes is None and _cfg.is_external_library_mounted():
                    try:
                        src_p = safe_resolve_source_path(str(row[0]))
                        img_bytes = _crop_face_bytes_from_source(src_p, (int(row[2]), int(row[3]), int(row[4]), int(row[5])), bounded_size, float(row[6] or 0.0))
                    except Exception:
                        pass
        elif ctype == "ref" and item_id:
            with get_db(readonly=True) as conn:
                row = conn.execute(
                    "SELECT source_path, COALESCE(x,0), COALESCE(y,0), COALESCE(w,0), COALESCE(h,0), COALESCE(video_timestamp, 0.0) "
                    "FROM person_face_refs WHERE id = ?",
                    (int(item_id),),
                ).fetchone()
            if row and _cfg.is_external_library_mounted():
                try:
                    src_p = safe_resolve_source_path(str(row[0]))
                    img_bytes = _crop_face_bytes_from_source(src_p, (int(row[1]), int(row[2]), int(row[3]), int(row[4])), bounded_size, float(row[5] or 0.0))
                except Exception:
                    pass
        elif ctype == "person" and person_name:
            with get_db(readonly=True) as conn:
                prow = conn.execute("SELECT cover_path FROM people WHERE name = ?", (person_name,)).fetchone()
                if prow and prow[0]:
                    img_bytes = _try_read_existing_crop(str(prow[0]), bounded_size)
                if img_bytes is None:
                    ref_row = conn.execute(
                        "SELECT source_path, COALESCE(x,0), COALESCE(y,0), COALESCE(w,0), COALESCE(h,0), COALESCE(video_timestamp, 0.0) "
                        "FROM person_face_refs WHERE person_name = ? AND status != 'removed' AND COALESCE(w,0) > 0 "
                        "ORDER BY (status='verified') DESC, quality_score DESC LIMIT 1",
                        (person_name,),
                    ).fetchone()
                    if ref_row and _cfg.is_external_library_mounted():
                        try:
                            src_p = safe_resolve_source_path(str(ref_row[0]))
                            img_bytes = _crop_face_bytes_from_source(src_p, (int(ref_row[1]), int(ref_row[2]), int(ref_row[3]), int(ref_row[4])), bounded_size, float(ref_row[5] or 0.0))
                        except Exception:
                            pass
                if img_bytes is None:
                    psr_row = conn.execute(
                        "SELECT path, COALESCE(crop_path, ''), COALESCE(x,0), COALESCE(y,0), COALESCE(w,0), COALESCE(h,0), COALESCE(video_timestamp, 0.0) "
                        "FROM person_scan_results WHERE person_name = ? ORDER BY (match_status='confirmed') DESC, confidence DESC LIMIT 1",
                        (person_name,),
                    ).fetchone()
                    if psr_row:
                        img_bytes = _try_read_existing_crop(psr_row[1], bounded_size)
                        if img_bytes is None and _cfg.is_external_library_mounted():
                            try:
                                src_p = safe_resolve_source_path(str(psr_row[0]))
                                img_bytes = _crop_face_bytes_from_source(src_p, (int(psr_row[2]), int(psr_row[3]), int(psr_row[4]), int(psr_row[5])), bounded_size, float(psr_row[6] or 0.0))
                            except Exception:
                                pass
                if img_bytes is None:
                    pm_row = conn.execute(
                        "SELECT m.id FROM person_media pm JOIN media m ON m.path = pm.path "
                        "WHERE pm.name = ? AND COALESCE(m.hidden, 0) = 0 ORDER BY (m.kind='photo') DESC, m.date DESC LIMIT 1",
                        (person_name,),
                    ).fetchone()
                    if pm_row:
                        img_bytes = get_thumbnail_cached_or_generate(int(pm_row[0]), max_dim=bounded_size)

        if img_bytes:
            tmp_p = face_dir / f".v9_fc_{secrets.token_hex(5)}.tmp.jpg"
            try:
                tmp_p.write_bytes(img_bytes)
                os.replace(tmp_p, disk_path)
            finally:
                if tmp_p.exists():
                    tmp_p.unlink(missing_ok=True)
            _face_cache_put(cache_hash, img_bytes)
        else:
            with _BRIDGE_LOCK:
                _FACE_MISS_CACHE[cache_hash] = time.monotonic() + 30.0
                while len(_FACE_MISS_CACHE) > 256:
                    _FACE_MISS_CACHE.popitem(last=False)
        return img_bytes
    finally:
        with _THUMB_INFLIGHT_LOCK:
            done_ev = _THUMB_INFLIGHT.pop(cache_hash, None)
            if done_ev is not None:
                done_ev.set()


def get_thumbnail_cached_or_generate(media_id: int, max_dim: int = 360) -> Optional[bytes]:
    """Read-only lookup in V9 & legacy thumbnail caches; generates new thumbs strictly into V9 THUMB_DIR."""
    bucket = 256 if max_dim <= 256 else (512 if max_dim <= 512 else 1024)
    mem_key = f"{int(media_id)}:{bucket}"
    with _THUMB_MEM_LOCK:
        cached_mem = _THUMB_MEM_CACHE.get(mem_key)
        if cached_mem is not None:
            _THUMB_MEM_CACHE.move_to_end(mem_key)
            return cached_mem

    with get_db(readonly=True) as conn:
        row = conn.execute(
            "SELECT id, path, kind, COALESCE(stamp, 0), COALESCE(size, 0), COALESCE(hidden, 0) "
            "FROM media WHERE id = ?",
            (int(media_id),),
        ).fetchone()
        if not row or int(row[5]) != 0:
            return None
        rel_path = str(row[1])
        is_priv = conn.execute("SELECT 1 FROM private_media WHERE path = ?", (rel_path,)).fetchone()
        if is_priv:
            return None
    mid, kind, stamp, fsize = int(row[0]), str(row[2] or "photo"), int(row[3] or 0), int(row[4] or 0)

    def _put_mem(data: bytes) -> bytes:
        with _THUMB_MEM_LOCK:
            _THUMB_MEM_CACHE[mem_key] = data
            _THUMB_MEM_CACHE.move_to_end(mem_key)
            while len(_THUMB_MEM_CACHE) > _THUMB_MEM_MAX:
                _THUMB_MEM_CACHE.popitem(last=False)
        return data

    candidate_names: List[str] = []
    if stamp > 0:
        for res in (bucket, 256, 512):
            candidate_names.append(
                hashlib.sha256(f"{mid}:{rel_path}:{stamp}:{fsize}:{res}".encode("utf-8")).hexdigest() + ".jpg"
            )
            candidate_names.append(
                hashlib.sha256(f"{rel_path}:{stamp}:{res}".encode("utf-8")).hexdigest() + ".jpg"
            )
    # Also try V9 simple key when stamp is missing
    candidate_names.append(hashlib.sha256(f"v9:{mid}:{rel_path}:{bucket}".encode("utf-8")).hexdigest() + ".jpg")

    _cfg.THUMB_DIR.mkdir(parents=True, exist_ok=True)
    for name in candidate_names:
        v9_cand = _cfg.THUMB_DIR / name
        if v9_cand.is_file() and v9_cand.stat().st_size > 0:
            return _put_mem(v9_cand.read_bytes())

    legacy_dir = _cfg.get_legacy_thumb_dir()
    if legacy_dir and legacy_dir.is_dir():
        for name in candidate_names:
            leg_cand = legacy_dir / name
            if leg_cand.is_file() and leg_cand.stat().st_size > 0:
                return _put_mem(leg_cand.read_bytes())

    # Allow read-only resolution of isolated/mobile V2P outputs under DATA_DIR before requiring SOURCE_DIR mount
    src_path: Optional[Path] = None
    raw_p = Path(str(rel_path or ""))
    if raw_p.is_absolute() and ".." not in raw_p.parts:
        try:
            resolved = raw_p.resolve()
            for allowed_dir in (_cfg.V9_TEST_OUTPUT_DIR, _cfg.APP_DIR / "mobile_v2p_outputs"):
                aroot = allowed_dir.resolve()
                if (resolved == aroot or aroot in resolved.parents) and resolved.is_file():
                    src_path = resolved
                    break
        except Exception:
            src_path = None
    if src_path is None:
        # Cache miss: verify external drive is mounted before reading original file
        if not _cfg.is_external_library_mounted():
            return None
        try:
            src_path = safe_resolve_source_path(rel_path)
        except ValueError:
            return None
        if not src_path.is_file():
            return None

    dest_name = candidate_names[0] if stamp > 0 else candidate_names[-1]
    dest_path = _cfg.THUMB_DIR / dest_name
    inflight_key = f"th:{dest_name}"
    is_owner = False
    with _THUMB_INFLIGHT_LOCK:
        ev = _THUMB_INFLIGHT.get(inflight_key)
        if ev is None:
            ev = threading.Event()
            _THUMB_INFLIGHT[inflight_key] = ev
            is_owner = True
    if not is_owner:
        ev.wait(timeout=12.0)
        if dest_path.is_file() and dest_path.stat().st_size > 0:
            return dest_path.read_bytes()
        return None

    tmp_path = _cfg.THUMB_DIR / f".v9_th_{secrets.token_hex(6)}.tmp.jpg"
    try:
        if kind == "video":
            # Fast single-handle OpenCV decode first; fallback to FFmpeg only if needed
            try:
                import cv2  # type: ignore
                bgr = _V2P_SERVICE._decode_bgr_opencv_at(src_path, 1.0)
                if bgr is None:
                    bgr = _V2P_SERVICE._decode_bgr_opencv_at(src_path, 0.0)
                if bgr is not None and bgr.size > 0:
                    oh, ow = bgr.shape[:2]
                    sc = min(1.0, bucket / max(oh, ow))
                    if sc < 1.0:
                        bgr = cv2.resize(bgr, (max(1, int(ow * sc)), max(1, int(oh * sc))), interpolation=cv2.INTER_AREA)
                    if cv2.imwrite(str(tmp_path), bgr, [cv2.IMWRITE_JPEG_QUALITY, 84]) and tmp_path.is_file() and tmp_path.stat().st_size > 0:
                        os.replace(tmp_path, dest_path)
                        return dest_path.read_bytes()
            except Exception:
                pass
            ffmpeg = shutil.which("ffmpeg") or "ffmpeg"
            for ss_val in ("1", "0"):
                proc = subprocess.run(
                    [
                        ffmpeg, "-nostdin", "-loglevel", "error", "-y",
                        "-ss", ss_val, "-i", str(src_path), "-frames:v", "1",
                        "-vf", f"scale={bucket}:{bucket}:force_original_aspect_ratio=decrease",
                        "-q:v", "4", "-threads", "2", str(tmp_path),
                    ],
                    capture_output=True,
                    timeout=15,
                    check=False,
                )
                if proc.returncode == 0 and tmp_path.is_file() and tmp_path.stat().st_size > 0:
                    os.replace(tmp_path, dest_path)
                    return dest_path.read_bytes()
        else:
            from PIL import Image, ImageOps
            Image.MAX_IMAGE_PIXELS = 120_000_000
            with Image.open(src_path) as im:
                try:
                    im.draft("RGB", (bucket * 2, bucket * 2))
                except Exception:
                    pass
                im = ImageOps.exif_transpose(im)
                if im.mode != "RGB":
                    im = im.convert("RGB")
                im.thumbnail((bucket, bucket), Image.Resampling.BILINEAR)
                im.save(tmp_path, format="JPEG", quality=85)
            if tmp_path.is_file() and tmp_path.stat().st_size > 0:
                os.replace(tmp_path, dest_path)
                return dest_path.read_bytes()
    except Exception:
        return None
    finally:
        with _THUMB_INFLIGHT_LOCK:
            done_ev = _THUMB_INFLIGHT.pop(inflight_key, None)
            if done_ev is not None:
                done_ev.set()
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
    return None


def _media_row_to_dict(r: Tuple[Any, ...]) -> Dict[str, Any]:
    p_str = str(r[1])
    p_obj = Path(p_str)
    parent = str(p_obj.parent).replace("\\", "/")
    folder = "Root" if parent in ("", ".") else parent
    return {
        "id": int(r[0]),
        "path": p_str,
        "name": p_obj.name,
        "folder": folder,
        "kind": str(r[2] or "photo"),
        "date": str(r[3] or ""),
        "size": int(r[4] or 0),
        "width": int(r[5] or 0),
        "height": int(r[6] or 0),
        "duration": float(r[7]) if r[7] is not None else None,
        "fav": bool(r[8]),
        "hidden": bool(r[9]),
        "trashDate": r[10],
        "hash": str(r[11] or ""),
        "phash": str(r[12] or ""),
        "faces": int(r[13] or 0),
        "reviewed": bool(r[14]),
        "healthStatus": map_health_status(r[15]) if len(r) > 15 else "unchecked",
    }


def get_people_summary(search: str = "", sort: str = "media_desc") -> Dict[str, Any]:
    """Fast aggregated summary of People profiles (~12 KB) without shipping thousands of path strings."""
    with get_db(readonly=True) as conn:
        rows = conn.execute(
            """
            SELECT
                COALESCE(p.person_id, p.rowid) AS pid,
                p.name,
                COALESCE(p.color, '#C5F568') AS color,
                p.cover_path,
                COALESCE(pm_agg.total_cnt, 0) AS media_cnt,
                COALESCE(pm_agg.photo_cnt, 0) AS photo_cnt,
                COALESCE(pm_agg.video_cnt, 0) AS video_cnt,
                COALESCE(ref_agg.ref_cnt, 0) AS verified_refs,
                COALESCE(psr_agg.pend_cnt, 0) AS pending_cnt,
                COALESCE(rej_agg.rej_cnt, 0) AS rejected_cnt,
                COALESCE(pss.ref_version, 1) AS ref_version,
                pss.last_scan_at
            FROM people p
            LEFT JOIN (
                SELECT pm.name,
                       COUNT(*) AS total_cnt,
                       SUM(CASE WHEN COALESCE(m.kind, 'photo') = 'photo' THEN 1 ELSE 0 END) AS photo_cnt,
                       SUM(CASE WHEN m.kind = 'video' THEN 1 ELSE 0 END) AS video_cnt
                FROM person_media pm
                JOIN media m ON m.path = pm.path
                WHERE COALESCE(m.hidden, 0) = 0
                GROUP BY pm.name
            ) pm_agg ON pm_agg.name = p.name
            LEFT JOIN (
                SELECT person_name, COUNT(*) AS ref_cnt
                FROM person_face_refs WHERE status = 'verified'
                GROUP BY person_name
            ) ref_agg ON ref_agg.person_name = p.name
            LEFT JOIN (
                SELECT person_name, COUNT(*) AS pend_cnt
                FROM person_scan_results WHERE match_status = 'pending_review'
                GROUP BY person_name
            ) psr_agg ON psr_agg.person_name = p.name
            LEFT JOIN (
                SELECT person_name, COUNT(*) AS rej_cnt
                FROM person_rejections GROUP BY person_name
            ) rej_agg ON rej_agg.person_name = p.name
            LEFT JOIN person_scan_state pss ON pss.person_name = p.name
            ORDER BY p.name ASC
            """
        ).fetchall()

    q = search.strip().lower()
    items = []
    for r in rows:
        name = str(r[1])
        if q and q not in name.lower():
            continue
        items.append({
            "personId": int(r[0]),
            "name": name,
            "color": str(r[2]),
            "coverPath": r[3],
            "coverCropUrl": f"/api/desktop/v1/faces/crop?type=person&name={quote(name)}&size=192",
            "mediaCount": int(r[4]),
            "photoCount": int(r[5]),
            "videoCount": int(r[6]),
            "verifiedRefs": int(r[7]),
            "pendingCount": int(r[8]),
            "rejectedCount": int(r[9]),
            "refVersion": int(r[10]),
            "lastScanAt": r[11],
            "subscribed": False,
        })

    if sort == "media_desc":
        items.sort(key=lambda x: (-x["mediaCount"], -x["pendingCount"], x["name"].lower()))
    elif sort == "pending_desc":
        items.sort(key=lambda x: (-x["pendingCount"], -x["mediaCount"], x["name"].lower()))
    elif sort == "refs_desc":
        items.sort(key=lambda x: (-x["verifiedRefs"], -x["mediaCount"], x["name"].lower()))
    else:
        items.sort(key=lambda x: x["name"].lower())

    return {"people": items, "total": len(items)}


def get_person_detail_page(
    person_name: str,
    tab: str = "all",
    sort: str = "date_desc",
    offset: int = 0,
    limit: int = 80,
) -> Dict[str, Any]:
    """Paginated profile query for a single person (all media, photos, videos, face refs, or pending)."""
    safe_offset = max(0, int(offset))
    safe_limit = max(1, min(240, int(limit)))
    tab_clean = tab.strip().lower()

    with get_db(readonly=True) as conn:
        prow = conn.execute(
            "SELECT COALESCE(person_id, rowid), name, COALESCE(color, '#C5F568'), cover_path FROM people WHERE name = ?",
            (person_name,),
        ).fetchone()
        if not prow:
            raise FileNotFoundError(f"Person not found: {person_name}")

        photo_cnt, video_cnt = conn.execute(
            "SELECT COALESCE(SUM(CASE WHEN COALESCE(m.kind,'photo')='photo' THEN 1 ELSE 0 END),0), "
            "COALESCE(SUM(CASE WHEN m.kind='video' THEN 1 ELSE 0 END),0) "
            "FROM person_media pm JOIN media m ON m.path = pm.path "
            "WHERE pm.name = ? AND COALESCE(m.hidden,0)=0",
            (person_name,),
        ).fetchone()
        pending_cnt = int(
            conn.execute(
                "SELECT COUNT(*) FROM person_scan_results WHERE person_name = ? AND match_status = 'pending_review'",
                (person_name,),
            ).fetchone()[0]
        )
        ref_cnt = int(
            conn.execute(
                "SELECT COUNT(*) FROM person_face_refs WHERE person_name = ? AND status != 'removed'",
                (person_name,),
            ).fetchone()[0]
        )

        items: List[Dict[str, Any]] = []
        total = 0
        if tab_clean in ("all", "photos", "videos"):
            kind_clause = "AND m.kind = 'photo'" if tab_clean == "photos" else ("AND m.kind = 'video'" if tab_clean == "videos" else "")
            order_sql = "m.date ASC" if sort == "date_asc" else ("COALESCE(m.size,0) DESC" if sort == "size_desc" else "m.date DESC")
            total = int(photo_cnt) + int(video_cnt) if tab_clean == "all" else (int(photo_cnt) if tab_clean == "photos" else int(video_cnt))
            rows = conn.execute(
                f"SELECT COALESCE(m.id, m.rowid), m.path, m.kind, COALESCE(m.date, ''), COALESCE(m.size, 0), "
                f"COALESCE(m.width, 0), COALESCE(m.height, 0), m.duration, COALESCE(m.fav, 0), COALESCE(m.hidden, 0), "
                f"m.trash_date, COALESCE(m.hash, ''), COALESCE(m.phash, ''), COALESCE(m.faces, 0), COALESCE(m.reviewed, 0), m.exif_json "
                f"FROM person_media pm JOIN media m ON m.path = pm.path "
                f"WHERE pm.name = ? AND COALESCE(m.hidden, 0) = 0 {kind_clause} "
                f"ORDER BY {order_sql} LIMIT ? OFFSET ?",
                (person_name, safe_limit, safe_offset),
            ).fetchall()
            items = [_media_row_to_dict(r) for r in rows]
        elif tab_clean == "refs":
            total = ref_cnt
            rows = conn.execute(
                "SELECT id, source_path, COALESCE(face_idx,0), COALESCE(x,0), COALESCE(y,0), COALESCE(w,0), COALESCE(h,0), "
                "COALESCE(status,'verified'), COALESCE(quality_score,0.0), COALESCE(orientation,'front'), "
                "COALESCE(video_timestamp,0.0), COALESCE(match_score,1.0), COALESCE(created_at,'') "
                "FROM person_face_refs WHERE person_name = ? AND status != 'removed' "
                "ORDER BY (status='verified') DESC, quality_score DESC, id DESC LIMIT ? OFFSET ?",
                (person_name, safe_limit, safe_offset),
            ).fetchall()
            items = [
                {
                    "id": int(r[0]),
                    "sourcePath": str(r[1]),
                    "faceIdx": int(r[2]),
                    "bbox": {"x": int(r[3]), "y": int(r[4]), "w": int(r[5]), "h": int(r[6])},
                    "status": str(r[7]),
                    "qualityScore": round(float(r[8]), 3),
                    "orientation": str(r[9]),
                    "videoTimestamp": float(r[10]),
                    "matchScore": round(float(r[11]), 3),
                    "createdAt": str(r[12]),
                    "cropUrl": f"/api/desktop/v1/faces/crop?type=ref&id={int(r[0])}&size=192",
                }
                for r in rows
            ]
        elif tab_clean == "pending":
            total = pending_cnt
            rows = conn.execute(
                "SELECT psr.rowid, psr.person_name, psr.path, COALESCE(psr.confidence, 0.75), psr.match_status, "
                "COALESCE(psr.x,0), COALESCE(psr.y,0), COALESCE(psr.w,0), COALESCE(psr.h,0), "
                "COALESCE(psr.media_kind,'photo'), COALESCE(psr.orientation,'front'), COALESCE(m.id, m.rowid), COALESCE(m.date,'') "
                "FROM person_scan_results psr LEFT JOIN media m ON m.path = psr.path "
                "WHERE psr.person_name = ? AND psr.match_status = 'pending_review' "
                "ORDER BY psr.confidence DESC, psr.rowid DESC LIMIT ? OFFSET ?",
                (person_name, safe_limit, safe_offset),
            ).fetchall()
            items = [
                {
                    "id": int(r[0]),
                    "personName": str(r[1]),
                    "path": str(r[2]),
                    "confidence": float(r[3]),
                    "matchStatus": str(r[4]),
                    "bbox": {"x": int(r[5]), "y": int(r[6]), "w": int(r[7]), "h": int(r[8])},
                    "mediaKind": str(r[9]),
                    "orientation": str(r[10]),
                    "mediaId": int(r[11]) if r[11] is not None else None,
                    "date": str(r[12]),
                    "cropUrl": f"/api/desktop/v1/faces/crop?type=review&id={int(r[0])}&size=192",
                }
                for r in rows
            ]

    return {
        "person": {
            "personId": int(prow[0]),
            "name": str(prow[1]),
            "color": str(prow[2]),
            "coverCropUrl": f"/api/desktop/v1/faces/crop?type=person&name={quote(person_name)}&size=192",
            "photoCount": int(photo_cnt),
            "videoCount": int(video_cnt),
            "mediaCount": int(photo_cnt) + int(video_cnt),
            "pendingCount": pending_cnt,
            "verifiedRefs": ref_cnt,
        },
        "tab": tab_clean,
        "offset": safe_offset,
        "limit": safe_limit,
        "total": total,
        "items": items,
    }


def get_pending_reviews_page(
    person: str = "",
    status: str = "pending_review",
    media_kind: str = "all",
    min_conf: float = 0.0,
    max_conf: float = 1.0,
    sort: str = "conf_desc",
    offset: int = 0,
    limit: int = 80,
    include_counts: bool = False,
) -> Dict[str, Any]:
    """Indexed paginated query over all pending review rows (eliminating 1,000-row cap)."""
    safe_offset = max(0, int(offset))
    safe_limit = max(1, min(200, int(limit)))
    person_clean = person.strip()
    status_clean = status.strip() or "pending_review"
    mkind_clean = (media_kind or "all").strip().lower()
    lo = max(0.0, min(1.0, float(min_conf)))
    hi = max(lo, min(1.0, float(max_conf)))

    where_parts = ["COALESCE(psr.confidence, 0.75) BETWEEN ? AND ?"]
    params: List[Any] = [lo, hi]
    if status_clean != "all":
        where_parts.append("psr.match_status = ?")
        params.append(status_clean)
    if person_clean and person_clean.lower() != "all":
        where_parts.append("psr.person_name = ?")
        params.append(person_clean)
    if mkind_clean in ("photo", "video"):
        where_parts.append("COALESCE(psr.media_kind, m.kind, 'photo') = ?")
        params.append(mkind_clean)
    where_sql = " AND ".join(where_parts)

    if sort == "conf_asc":
        order_sql = "psr.confidence ASC, psr.rowid DESC"
    elif sort == "recent":
        order_sql = "psr.updated_at DESC, psr.rowid DESC"
    else:
        order_sql = "psr.confidence DESC, psr.rowid DESC"

    with get_db(readonly=True) as conn:
        total = int(
            conn.execute(
                f"SELECT COUNT(*) FROM person_scan_results psr LEFT JOIN media m ON m.path = psr.path WHERE {where_sql}",
                params,
            ).fetchone()[0]
        )
        rows = conn.execute(
            f"SELECT psr.rowid, psr.person_name, psr.path, COALESCE(psr.confidence, 0.75), psr.match_status, "
            f"COALESCE(psr.x,0), COALESCE(psr.y,0), COALESCE(psr.w,0), COALESCE(psr.h,0), "
            f"COALESCE(psr.media_kind, m.kind, 'photo'), COALESCE(psr.orientation,'front'), "
            f"COALESCE(m.id, m.rowid), COALESCE(m.date,''), COALESCE(psr.face_idx, 0) "
            f"FROM person_scan_results psr LEFT JOIN media m ON m.path = psr.path "
            f"WHERE {where_sql} ORDER BY {order_sql} LIMIT ? OFFSET ?",
            params + [safe_limit, safe_offset],
        ).fetchall()
        counts_by_person: Optional[Dict[str, int]] = None
        if include_counts:
            c_where = "WHERE match_status = ?" if status_clean != "all" else ""
            c_params = (status_clean,) if status_clean != "all" else ()
            crows = conn.execute(
                f"SELECT person_name, COUNT(*) FROM person_scan_results {c_where} GROUP BY person_name ORDER BY COUNT(*) DESC",
                c_params,
            ).fetchall()
            counts_by_person = {str(k): int(v) for k, v in crows}

    items = [
        {
            "id": int(r[0]),
            "personName": str(r[1]),
            "path": str(r[2]),
            "confidence": float(r[3]),
            "matchStatus": str(r[4]),
            "bbox": {"x": int(r[5]), "y": int(r[6]), "w": int(r[7]), "h": int(r[8])},
            "mediaKind": str(r[9]),
            "orientation": str(r[10]),
            "mediaId": int(r[11]) if r[11] is not None else None,
            "date": str(r[12]),
            "faceIdx": int(r[13]),
            "qualityStatus": "ok",
            "cropUrl": f"/api/desktop/v1/faces/crop?type=review&id={int(r[0])}&size=192",
        }
        for r in rows
    ]
    out: Dict[str, Any] = {"total": total, "offset": safe_offset, "limit": safe_limit, "items": items}
    if counts_by_person is not None:
        out["countsByPerson"] = counts_by_person
    return out


def get_library_page(
    kind: str = "all",
    fav: bool = False,
    folder: str = "",
    album_id: Optional[int] = None,
    search: str = "",
    sort: str = "date_desc",
    offset: int = 0,
    limit: int = 120,
) -> Dict[str, Any]:
    """Scalable SQLite pagination for up to 100k+ library items."""
    safe_offset = max(0, int(offset))
    safe_limit = max(1, min(500, int(limit)))
    where = ["m.hidden = 0", "NOT EXISTS (SELECT 1 FROM private_media pm WHERE pm.path = m.path)"]
    params: List[Any] = []
    joins = ""
    if album_id is not None:
        joins = "JOIN album_media am ON am.path = m.path AND am.album_id = ?"
        params.append(int(album_id))
    if kind in ("photo", "video"):
        where.append("m.kind = ?")
        params.append(kind)
    if fav:
        where.append("m.fav = 1")
    if folder.strip():
        f_clean = folder.strip().rstrip("/")
        if f_clean == "Root":
            where.append("instr(m.path, '/') = 0")
        else:
            where.append("m.path LIKE ?")
            params.append(f"{f_clean}/%")
    if search.strip():
        where.append("LOWER(m.path) LIKE ?")
        params.append(f"%{search.strip().lower()}%")

    order_sql = "m.date ASC" if sort == "date_asc" else ("m.size DESC" if sort == "size_desc" else "m.date DESC")
    w_sql = " AND ".join(where)
    with get_db(readonly=True) as conn:
        total = int(conn.execute(f"SELECT COUNT(*) FROM media m {joins} WHERE {w_sql}", params).fetchone()[0])
        rows = conn.execute(
            f"SELECT COALESCE(m.id, m.rowid), m.path, m.kind, COALESCE(m.date, ''), COALESCE(m.size, 0), "
            f"COALESCE(m.width, 0), COALESCE(m.height, 0), m.duration, COALESCE(m.fav, 0), COALESCE(m.hidden, 0), "
            f"m.trash_date, COALESCE(m.hash, ''), COALESCE(m.phash, ''), COALESCE(m.faces, 0), COALESCE(m.reviewed, 0), m.exif_json "
            f"FROM media m {joins} WHERE {w_sql} ORDER BY {order_sql} LIMIT ? OFFSET ?",
            params + [safe_limit, safe_offset],
        ).fetchall()
    return {"total": total, "offset": safe_offset, "limit": safe_limit, "items": [_media_row_to_dict(r) for r in rows]}


def get_adaptive_perf_profile() -> Dict[str, Any]:
    """Return active hardware adaptive performance profile plus live CPU & memory telemetry."""
    import psutil
    from ..ai.face_engine import apply_cv_thread_budget
    vm = psutil.virtual_memory()
    cpu_pct = psutil.cpu_percent(interval=None)
    proc = psutil.Process(os.getpid())
    rss_mb = round(proc.memory_info().rss / (1024 * 1024), 2)

    with _BRIDGE_LOCK:
        st = dict(_ACTIVE_PERF_STATE)
    if st["profile"] == "auto":
        # Automatically back off thread pressure when RAM < 1.2 GiB avail or CPU > 75%
        if vm.available < 1200 * 1024 * 1024 or cpu_pct > 75.0:
            st["cvThreads"] = 1
            st["workerConcurrency"] = 1
            st["faceTiling"] = False
        else:
            st["cvThreads"] = 2
            st["workerConcurrency"] = 2
            st["faceTiling"] = False
    apply_cv_thread_budget(st["cvThreads"])
    return {
        "ok": True,
        "profile": st["profile"],
        "availableProfiles": [
            {"id": k, "label": v["label"], "cvThreads": v["cvThreads"], "workerConcurrency": v["workerConcurrency"]}
            for k, v in _PERF_PROFILES.items()
        ],
        "effective": st,
        "telemetry": {
            "cpuCoresPhysical": psutil.cpu_count(logical=False) or 4,
            "cpuCoresLogical": psutil.cpu_count(logical=True) or 8,
            "cpuPercent": round(float(cpu_pct), 1),
            "ramTotalMb": round(vm.total / (1024 * 1024), 1),
            "ramAvailMb": round(vm.available / (1024 * 1024), 1),
            "controllerRssMb": rss_mb,
            "faceCropMemCacheBytes": _FACE_MEM_CACHE_BYTES,
        },
    }


def set_adaptive_perf_profile(body: Dict[str, Any]) -> Dict[str, Any]:
    profile = str(body.get("profile") or "auto").strip().lower()
    if profile not in _PERF_PROFILES:
        raise ValueError(f"Unsupported performance profile: {profile}")
    preset = _PERF_PROFILES[profile]
    with _BRIDGE_LOCK:
        _ACTIVE_PERF_STATE["profile"] = profile
        if profile == "custom":
            _ACTIVE_PERF_STATE["cvThreads"] = max(1, min(4, int(body.get("cvThreads", preset["cvThreads"]))))
            _ACTIVE_PERF_STATE["workerConcurrency"] = max(1, min(4, int(body.get("workerConcurrency", preset["workerConcurrency"]))))
            _ACTIVE_PERF_STATE["thumbDecodeDim"] = max(192, min(512, int(body.get("thumbDecodeDim", preset["thumbDecodeDim"]))))
            _ACTIVE_PERF_STATE["faceTiling"] = bool(body.get("faceTiling", preset["faceTiling"]))
        else:
            _ACTIVE_PERF_STATE.update({
                "cvThreads": preset["cvThreads"],
                "workerConcurrency": preset["workerConcurrency"],
                "thumbDecodeDim": preset["thumbDecodeDim"],
                "faceTiling": preset["faceTiling"],
            })
    return get_adaptive_perf_profile()


def build_library_snapshot(limit: int = 50000, compact: bool = False) -> Dict[str, Any]:
    """Build a read-only SQLite WAL snapshot for fast native UI hydration."""
    safe_limit = max(1, min(100000, int(limit)))
    with get_db(readonly=True) as conn:
        media_rows = conn.execute(
            "SELECT COALESCE(m.id, m.rowid), m.path, m.kind, COALESCE(m.date, ''), COALESCE(m.size, 0), "
            "COALESCE(m.width, 0), COALESCE(m.height, 0), m.duration, COALESCE(m.fav, 0), COALESCE(m.hidden, 0), "
            "m.trash_date, COALESCE(m.hash, ''), COALESCE(m.phash, ''), COALESCE(m.faces, 0), "
            "COALESCE(m.reviewed, 0), m.exif_json "
            "FROM media m WHERE NOT EXISTS (SELECT 1 FROM private_media pm WHERE pm.path = m.path) "
            "ORDER BY m.date DESC LIMIT ?",
            (safe_limit,),
        ).fetchall()

        album_rows = conn.execute(
            "SELECT id, name, COALESCE(description, ''), COALESCE(created, '') FROM albums ORDER BY position ASC, name ASC"
        ).fetchall()
        album_media_rows = conn.execute(
            "SELECT album_id, path FROM album_media ORDER BY position ASC"
        ).fetchall()

        people_rows = conn.execute(
            "SELECT COALESCE(person_id, rowid), name, COALESCE(color, '#C5F568'), cover_path FROM people ORDER BY name ASC"
        ).fetchall()
        person_media_rows = conn.execute("SELECT name, path FROM person_media").fetchall()
        person_rej_rows = [] if compact else conn.execute("SELECT person_name, path FROM person_rejections").fetchall()
        person_ref_counts = dict(
            conn.execute(
                "SELECT person_name, COUNT(*) FROM person_face_refs WHERE status = 'verified' GROUP BY person_name"
            ).fetchall()
        )
        pending_total = int(
            conn.execute(
                "SELECT COUNT(*) FROM person_scan_results WHERE match_status = 'pending_review'"
            ).fetchone()[0]
        )
        pending_rows = (
            []
            if compact
            else conn.execute(
                "SELECT rowid, person_name, path, COALESCE(confidence, 0.75), match_status, "
                "COALESCE(x, 0), COALESCE(y, 0), COALESCE(w, 0), COALESCE(h, 0) "
                "FROM person_scan_results WHERE match_status = 'pending_review' ORDER BY rowid DESC LIMIT 1000"
            ).fetchall()
        )
        pending_counts_rows = conn.execute(
            "SELECT person_name, COUNT(*) FROM person_scan_results WHERE match_status = 'pending_review' GROUP BY person_name"
        ).fetchall()
        face_emb_count = int(conn.execute("SELECT COUNT(*) FROM face_embeddings").fetchone()[0])
        dup_rows = conn.execute(
            "SELECT group_id, path, COALESCE(is_kept, 0), COALESCE(ignored, 0) FROM duplicate_groups ORDER BY group_id ASC"
        ).fetchall()
        draft_rows = conn.execute("SELECT path, name FROM sorting_drafts").fetchall()

    album_paths: Dict[int, List[str]] = {}
    for aid, mpath in album_media_rows:
        album_paths.setdefault(int(aid), []).append(str(mpath))

    person_paths: Dict[str, List[str]] = {}
    for pname, mpath in person_media_rows:
        person_paths.setdefault(str(pname), []).append(str(mpath))

    person_rejs: Dict[str, List[str]] = {}
    for pname, mpath in person_rej_rows:
        person_rejs.setdefault(str(pname), []).append(str(mpath))

    dup_map: Dict[int, Dict[str, Any]] = {}
    for gid, dpath, is_kept, ignored in dup_rows:
        entry = dup_map.setdefault(
            int(gid),
            {
                "groupId": int(gid),
                "reason": "exact_or_perceptual",
                "similarity": 98,
                "paths": [],
                "keptPath": None,
                "ignored": bool(ignored),
            },
        )
        entry["paths"].append(str(dpath))
        if int(is_kept) == 1 and not entry["keptPath"]:
            entry["keptPath"] = str(dpath)

    health_map: Dict[str, str] = {}
    with get_db(readonly=True) as conn:
        for h_path, h_status in conn.execute("SELECT path, status FROM media_health").fetchall():
            health_map[str(h_path)] = map_health_status(str(h_status) if h_status is not None else None)

    media_list = []
    for r in media_rows:
        p_str = str(r[1])
        p_obj = Path(p_str)
        parent = str(p_obj.parent).replace("\\", "/")
        folder = "Root" if parent in ("", ".") else parent
        media_list.append(
            {
                "id": int(r[0]),
                "path": p_str,
                "name": p_obj.name,
                "folder": folder,
                "kind": str(r[2] or "photo"),
                "date": str(r[3] or ""),
                "size": int(r[4] or 0),
                "width": int(r[5] or 0),
                "height": int(r[6] or 0),
                "duration": float(r[7]) if r[7] is not None else None,
                "fav": bool(r[8]),
                "hidden": bool(r[9]),
                "trashDate": r[10],
                "hash": str(r[11] or ""),
                "phash": str(r[12] or ""),
                "faces": int(r[13] or 0),
                "reviewed": bool(r[14]),
                "healthStatus": health_map.get(p_str, "unchecked"),
            }
        )

    albums_list = [
        {
            "id": int(r[0]),
            "name": str(r[1]),
            "description": str(r[2]),
            "created": str(r[3]),
            "mediaPaths": album_paths.get(int(r[0]), []),
        }
        for r in album_rows
    ]

    people_list = [
        {
            "personId": int(r[0]),
            "name": str(r[1]),
            "color": str(r[2]),
            "coverPath": r[3],
            "coverCropUrl": f"/api/desktop/v1/faces/crop?type=person&name={quote(str(r[1]))}&size=192",
            "verifiedRefs": int(person_ref_counts.get(str(r[1]), 0)),
            "refVersion": 1,
            "lastScanAt": None,
            "subscribed": False,
            "mediaCount": len(person_paths.get(str(r[1]), [])),
            "mediaPaths": person_paths.get(str(r[1]), []),
            "rejectedPaths": person_rejs.get(str(r[1]), []),
        }
        for r in people_rows
    ]

    pending_list = [
        {
            "id": int(r[0]),
            "personName": str(r[1]),
            "path": str(r[2]),
            "confidence": float(r[3]),
            "matchStatus": str(r[4]),
            "bbox": {"x": int(r[5]), "y": int(r[6]), "w": int(r[7]), "h": int(r[8])},
            "qualityStatus": "ok",
            "cropUrl": f"/api/desktop/v1/faces/crop?type=review&id={int(r[0])}&size=192",
        }
        for r in pending_rows
    ]

    workers = []
    for d in get_device_manager().get_all_devices():
        safe_d = {k: v for k, v in d.items() if k != "auth_token_hash"}
        ram_total_mb = float(safe_d.get("total_ram_mb") or 0.0)
        ram_used_mb = float(safe_d.get("worker_ram_mb") or 0.0)
        raw_status = str(safe_d.get("status") or "offline").lower()
        if int(safe_d.get("revoked") or 0) == 1:
            norm_status = "offline"
        elif int(safe_d.get("enabled") or 0) == 0:
            norm_status = "pending_approval"
        elif raw_status in ("online", "busy", "offline", "pending_approval"):
            norm_status = raw_status
        else:
            norm_status = "online" if int(safe_d.get("is_local") or 0) == 1 else "offline"
        workers.append({
            **safe_d,
            "deviceId": str(safe_d.get("device_id") or ""),
            "name": str(safe_d.get("device_name") or safe_d.get("device_id") or "Worker"),
            "platform": f"{safe_d.get('os_name') or 'Linux'} {safe_d.get('os_version') or ''}".strip(),
            "cpuModel": str(safe_d.get("cpu_model") or "CPU"),
            "threads": int(safe_d.get("logical_threads") or safe_d.get("physical_cores") or 4),
            "cpuPercent": round(float(safe_d.get("cpu_usage_pct") or 0.0), 1),
            "ramUsedGb": round(ram_used_mb / 1024.0, 2),
            "ramTotalGb": round(ram_total_mb / 1024.0, 2),
            "status": norm_status,
            "approved": int(safe_d.get("enabled") or 0) == 1 and int(safe_d.get("revoked") or 0) == 0,
            "jobsCompleted": int(safe_d.get("jobs_completed") or 0),
            "macAddress": safe_d.get("mac_address") or None,
            "ed25519Fingerprint": str(safe_d.get("worker_version") or "ed25519-verified"),
        })

    from .mobile_sync_service import _get_active_controller_port, _get_live_cert_sha256, list_mobile_devices
    from .device_manager_service import get_network_endpoints
    mobile_devices = []
    for m in list_mobile_devices():
        m_status = "revoked" if int(m.get("revoked") or 0) == 1 else (str(m.get("approval_status") or "approved").lower())
        perms_raw = m.get("permissions_json")
        perms_dict: Dict[str, Any] = {}
        if isinstance(perms_raw, str) and perms_raw.strip():
            try:
                perms_dict = json.loads(perms_raw)
            except Exception:
                perms_dict = {}
        elif isinstance(m.get("permissions"), dict):
            perms_dict = dict(m.get("permissions") or {})
        mobile_devices.append({
            "deviceId": str(m.get("device_id") or ""),
            "name": str(m.get("device_name") or "Android Device"),
            "model": str(m.get("device_model") or "Android"),
            "osVersion": str(m.get("os_version") or ""),
            "ipAddress": str(m.get("ip_address") or ""),
            "installationId": str(m.get("installation_id") or m.get("device_id") or ""),
            "installationType": str(m.get("installation_type") or "normal"),
            "appVersion": str(m.get("apk_version") or "RC2"),
            "status": "revoked" if m_status == "revoked" else ("connected" if m_status == "approved" else m_status),
            "lastSyncAt": str(m.get("last_seen") or m.get("created_at") or ""),
            "syncedCount": int(m.get("synced_count") or 0),
            "pendingUpload": int(m.get("pending_upload") or 0),
            "privateAuthorized": bool(int(m.get("private_authorized") or 0)),
            "permissions": perms_dict,
        })
    net_ep = get_network_endpoints(_get_active_controller_port())
    net_ep["cert_sha256"] = _get_live_cert_sha256()
    net_ep["cert_sha256_prefix"] = net_ep["cert_sha256"][:16] if net_ep["cert_sha256"] else ""

    drive_mounted = _cfg.is_external_library_mounted()
    try:
        du = shutil.disk_usage(_cfg.SOURCE_DIR if drive_mounted else _cfg.APP_DIR)
        storage = {
            "total_bytes": du.total,
            "free_bytes": du.free,
            "used_bytes": du.used,
            "library_root": str(_cfg.SOURCE_DIR),
            "drive_mounted": drive_mounted,
        }
    except OSError:
        storage = {"total_bytes": 0, "free_bytes": 0, "used_bytes": 0, "library_root": str(_cfg.SOURCE_DIR), "drive_mounted": False}

    from .mobile_extended_service import mobile_list_person_groups
    mode_status = get_operating_mode_status()
    return {
        "operatingMode": mode_status["operatingMode"],
        "safePreviewMode": mode_status["safePreviewMode"],
        "functionalTestMode": mode_status["functionalTestMode"],
        "externalMediaReadOnly": mode_status["externalMediaReadOnly"],
        "isolatedDbPath": mode_status["isolatedDbPath"],
        "backupExists": mode_status["backupExists"],
        "backupUpdatedAt": mode_status["backupUpdatedAt"],
        "v9OutputDir": mode_status["v9OutputDir"],
        "driveMounted": drive_mounted,
        "media": media_list,
        "albums": albums_list,
        "people": people_list,
        "peopleGroups": mobile_list_person_groups(),
        "pendingReviews": pending_list,
        "pendingReviewTotal": pending_total,
        "pendingReviewCountsByPerson": {str(k): int(v) for k, v in pending_counts_rows},
        "faceEmbeddingsCount": face_emb_count,
        "tasks": get_task_scheduler().get_all_tasks(),
        "workers": workers,
        "mobileDevices": mobile_devices,
        "networkEndpoints": net_ep,
        "onlineTmEnabled": bool(_cfg.Settings.load().online_tm_enabled),
        "duplicates": list(dup_map.values()),
        "sortingDrafts": {str(p): str(n) for p, n in draft_rows},
        "storage": storage,
        "mediaHealth": get_media_health_summary(),
    }


def handle_v2p_inspect(body: Dict[str, Any]) -> Dict[str, Any]:
    raw_video = str(body.get("video_path") or body.get("videoPath") or "")
    vpath = _resolve_desktop_path(raw_video)
    compute_hash = bool(body.get("compute_hash", False))
    meta = _V2P_SERVICE.inspect_video(vpath, compute_hash=compute_hash)
    out = asdict(meta)
    out["hwaccels"] = _V2P_SERVICE.detect_hardware_acceleration()
    return out


def handle_v2p_frame_preview(body: Dict[str, Any]) -> Dict[str, Any]:
    raw_video = str(body.get("video_path") or body.get("videoPath") or "")
    vpath = _resolve_desktop_path(raw_video)
    ts = float(body.get("timestamp_sec", body.get("timestampSec", 0.0)))
    fmt = str(body.get("output_format", "jpg"))
    jpeg_q = int(body.get("jpeg_quality", 86))
    max_w = body.get("max_width") or 960
    max_h = body.get("max_height") or 540
    meta = _V2P_SERVICE.inspect_video(vpath, compute_hash=False)
    raw, metrics = _V2P_SERVICE.extract_preview_bytes(
        meta,
        ts,
        output_format=fmt,
        jpeg_quality=jpeg_q,
        max_width=int(max_w) if max_w else None,
        max_height=int(max_h) if max_h else None,
    )
    mime = "image/png" if fmt.lower() == "png" else ("image/webp" if fmt.lower() == "webp" else "image/jpeg")
    return {
        "timestamp_sec": metrics.timestamp_sec,
        "frame_number": metrics.frame_number,
        "output_format": fmt,
        "output_size_bytes": len(raw),
        "quality": asdict(metrics),
        "preview_data_url": f"data:{mime};base64,{base64.b64encode(raw).decode('ascii')}",
    }


def handle_v2p_extract(body: Dict[str, Any]) -> Dict[str, Any]:
    raw_video = str(body.get("video_path") or body.get("videoPath") or "")
    raw_out = str(body.get("output_dir") or body.get("outputDir") or "")
    if not raw_video or not raw_out:
        raise ValueError("Missing video_path or output_dir")

    vpath = _resolve_desktop_path(raw_video)
    out_dir = _resolve_desktop_output_dir(raw_out)
    cfg_dict = body.get("config") or {}
    allowed_keys = set(ExtractionJobConfig.__dataclass_fields__.keys())
    clean_cfg = {k: v for k, v in cfg_dict.items() if k in allowed_keys}
    cfg = ExtractionJobConfig(**clean_cfg)

    res = _V2P_SERVICE.run_extraction_job(vpath, out_dir, cfg)
    include_previews = bool(body.get("include_previews", True))
    index_in_library = bool(body.get("index_in_library", True)) and not _cfg.is_safe_preview_mode()
    destination = str(body.get("destination", "video_subfolder"))

    now_iso = datetime.datetime.now().isoformat(timespec="seconds")
    src_root = _cfg.SOURCE_DIR.resolve()
    indexed_paths: List[str] = []

    for item in res.get("extracted", []):
        p = Path(item["output_path"]).resolve()
        if include_previews and p.exists() and p.stat().st_size <= 2 * 1024 * 1024:
            fmt = str(item.get("output_format", "jpg")).lower()
            mime = "image/png" if fmt == "png" else ("image/webp" if fmt == "webp" else "image/jpeg")
            item["preview_data_url"] = f"data:{mime};base64,{base64.b64encode(p.read_bytes()).decode('ascii')}"
        if index_in_library and destination != "private_vault" and p.exists():
            try:
                rel = str(p.relative_to(src_root)).replace("\\", "/")
            except ValueError:
                rel = str(p)
            indexed_paths.append(rel)

    if indexed_paths:
        with get_db() as conn:
            for item, rel in zip(res.get("extracted", []), indexed_paths):
                p = Path(item["output_path"])
                prov = json.dumps({
                    "source_video_path": item.get("source_video_path"),
                    "source_timestamp_sec": item.get("timestamp_sec"),
                    "source_frame_number": item.get("frame_number"),
                    "extraction_mode": item.get("extraction_mode"),
                })
                conn.execute(
                    "INSERT OR IGNORE INTO media(path, kind, date, stamp, size, width, height, hidden, exif_json) "
                    "VALUES(?, 'photo', ?, ?, ?, ?, ?, 0, ?)",
                    (
                        rel,
                        now_iso,
                        int(p.stat().st_mtime_ns),
                        int(item.get("output_size_bytes", 0)),
                        int(item.get("output_width", 0)),
                        int(item.get("output_height", 0)),
                        prov,
                    ),
                )
            conn.execute(
                "INSERT INTO edit_history(path, action, params, result, created) VALUES(?, 'v2p_extract', ?, ?, ?)",
                (
                    str(raw_video),
                    json.dumps({"mode": cfg.mode, "count": len(indexed_paths)}),
                    json.dumps({"outputs": indexed_paths}),
                    now_iso,
                ),
            )

    task_entry = {
        "task_id": f"v2p-{int(time.time() * 1000)}",
        "video_path": str(vpath),
        "mode": cfg.mode,
        "status": res.get("status", "Completed"),
        "extracted_count": res.get("extractedCount", 0),
        "elapsed_ms": res.get("totalElapsedMs", 0),
    }
    with _BRIDGE_LOCK:
        _V2P_TASKS.insert(0, task_entry)
        del _V2P_TASKS[100:]
    res["indexedPaths"] = indexed_paths
    return res


def get_v2p_tasks() -> List[Dict[str, Any]]:
    with _BRIDGE_LOCK:
        return list(_V2P_TASKS)


def handle_video_trim(body: Dict[str, Any]) -> Dict[str, Any]:
    """Non-destructive FFmpeg video trim/mute/scale into EDITED_DIR (never mutates original)."""
    raw_video = str(body.get("video_path") or body.get("videoPath") or "")
    vpath = _resolve_desktop_path(raw_video)
    if not vpath.is_file():
        raise FileNotFoundError(f"Video file not found: {raw_video}")

    start_sec = max(0.0, float(body.get("start_sec", 0.0)))
    end_sec = float(body.get("end_sec", 0.0))
    if end_sec <= start_sec:
        raise ValueError("end_sec must be greater than start_sec")

    mute = bool(body.get("mute", False))
    resolution = str(body.get("resolution") or "source").strip().lower()
    res_heights = {"2160p": 2160, "1080p": 1080, "720p": 720}
    target_height = res_heights.get(resolution)

    out_dir_base = _cfg.V9_TEST_OUTPUT_DIR if _cfg.is_safe_preview_mode() else _cfg.EDITED_DIR
    out_dir_base.mkdir(parents=True, exist_ok=True)
    out_target = _collision_safe_path(out_dir_base / f"{vpath.stem}_trim{vpath.suffix}")
    ffmpeg = shutil.which("ffmpeg") or "ffmpeg"

    with tempfile.NamedTemporaryFile(prefix=".ps9_trim_", suffix=vpath.suffix, dir=str(out_dir_base), delete=False) as tf:
        tmp_out = Path(tf.name)

    try:
        needs_reencode = mute or (target_height is not None)
        proc = None
        if not needs_reencode:
            cmd_copy = [
                ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
                "-ss", f"{start_sec:.3f}", "-to", f"{end_sec:.3f}",
                "-i", str(vpath), "-c", "copy", "-avoid_negative_ts", "make_zero",
                str(tmp_out),
            ]
            proc = subprocess.run(cmd_copy, capture_output=True, text=True, timeout=60, check=False)

        if needs_reencode or proc is None or proc.returncode != 0 or not tmp_out.is_file() or tmp_out.stat().st_size == 0:
            cmd_reenc = [
                ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
                "-ss", f"{start_sec:.3f}", "-to", f"{end_sec:.3f}",
                "-i", str(vpath),
            ]
            if target_height is not None:
                cmd_reenc.extend(["-vf", f"scale=-2:'min({target_height},ih)'"])
            cmd_reenc.extend(["-c:v", "libx264", "-preset", "fast", "-pix_fmt", "yuv420p"])
            if mute:
                cmd_reenc.append("-an")
            else:
                cmd_reenc.extend(["-c:a", "aac"])
            cmd_reenc.append(str(tmp_out))
            proc2 = subprocess.run(cmd_reenc, capture_output=True, text=True, timeout=90, check=False)
            if proc2.returncode != 0 or not tmp_out.is_file() or tmp_out.stat().st_size == 0:
                raise RuntimeError(f"FFmpeg trim failed: {proc2.stderr.strip()}")
        os.replace(tmp_out, out_target)
    finally:
        if tmp_out.exists():
            tmp_out.unlink(missing_ok=True)

    now_iso = datetime.datetime.now().isoformat(timespec="seconds")
    try:
        rel = str(out_target.resolve().relative_to(_cfg.SOURCE_DIR.resolve())).replace("\\", "/")
    except ValueError:
        rel = str(out_target.resolve())
    if not _cfg.is_safe_preview_mode():
        with get_db() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO media(path, kind, date, stamp, size, duration, hidden) VALUES(?, 'video', ?, ?, ?, ?, 0)",
                (rel, now_iso, int(out_target.stat().st_mtime_ns), int(out_target.stat().st_size), round(end_sec - start_sec, 3)),
            )
            conn.execute(
                "INSERT INTO edit_history(path, action, params, result, created) VALUES(?, 'video_trim', ?, ?, ?)",
                (str(raw_video), json.dumps({"start_sec": start_sec, "end_sec": end_sec, "mute": mute, "resolution": resolution}), rel, now_iso),
            )

    return {
        "ok": True,
        "original_preserved": True,
        "output_rel_path": rel,
        "output_abs_path": str(out_target.resolve()),
        "duration_sec": round(end_sec - start_sec, 3),
        "muted": mute,
        "resolution": resolution,
    }


def handle_photo_save_copy(body: Dict[str, Any]) -> Dict[str, Any]:
    """Persist a non-destructive edited photo copy to V9_TEST_OUTPUT_DIR/Edited or EDITED_DIR."""
    import base64
    import io
    from PIL import Image

    raw_src = str(body.get("source_path") or body.get("sourcePath") or "").strip()
    data_url = str(body.get("data_url") or body.get("dataUrl") or "").strip()
    if not raw_src or not data_url:
        raise ValueError("sourcePath and dataUrl are required")
    if "," in data_url and data_url.startswith("data:image/"):
        b64_part = data_url.split(",", 1)[1]
    else:
        b64_part = data_url
    raw_bytes = base64.b64decode(b64_part, validate=True)
    if len(raw_bytes) == 0 or len(raw_bytes) > 25 * 1024 * 1024:
        raise ValueError("Edited image payload exceeds 25 MiB limit or is empty")

    with Image.open(io.BytesIO(raw_bytes)) as im:
        im.load()
        out_w, out_h = im.size
        rgb = im.convert("RGB") if im.mode not in ("RGB", "RGBA") else im
        out_buf = io.BytesIO()
        rgb.save(out_buf, format="PNG", optimize=True)
        encoded = out_buf.getvalue()

    stem = Path(raw_src).stem or "photo"
    out_dir = (_cfg.V9_TEST_OUTPUT_DIR / "Edited") if _cfg.is_safe_preview_mode() else _cfg.EDITED_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    out_target = _collision_safe_path(out_dir / f"{stem}_edited.png")

    with tempfile.NamedTemporaryFile(prefix=".ps9_edit_", suffix=".png", dir=str(out_dir), delete=False) as tf:
        tmp_out = Path(tf.name)
    try:
        tmp_out.write_bytes(encoded)
        os.replace(tmp_out, out_target)
    finally:
        if tmp_out.exists():
            tmp_out.unlink(missing_ok=True)

    now_iso = datetime.datetime.now().isoformat(timespec="seconds")
    try:
        rel = str(out_target.resolve().relative_to(_cfg.SOURCE_DIR.resolve())).replace("\\", "/")
    except ValueError:
        rel = str(out_target.resolve())

    if not _cfg.is_safe_preview_mode():
        with get_db() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO media(path, kind, date, stamp, size, width, height, hidden) VALUES(?, 'photo', ?, ?, ?, ?, ?, 0)",
                (rel, now_iso, int(out_target.stat().st_mtime_ns), len(encoded), int(out_w), int(out_h)),
            )
            conn.execute(
                "INSERT INTO edit_history(path, action, params, result, created) VALUES(?, 'photo_edit', ?, ?, ?)",
                (raw_src, json.dumps({"width": out_w, "height": out_h}), rel, now_iso),
            )

    return {
        "ok": True,
        "original_preserved": True,
        "output_rel_path": rel,
        "output_abs_path": str(out_target.resolve()),
        "width": int(out_w),
        "height": int(out_h),
        "size": len(encoded),
    }


def get_preferences_sync() -> Dict[str, Any]:
    with get_db(readonly=True) as conn:
        row = conn.execute("SELECT value FROM meta WHERE key = 'desktop_preferences_sync'").fetchone()
    if row and row[0]:
        try:
            return {"ok": True, "preferences": json.loads(row[0])}
        except Exception:
            pass
    return {"ok": True, "preferences": {}}


def save_preferences_sync(payload: Dict[str, Any]) -> Dict[str, Any]:
    now_iso = datetime.datetime.now().isoformat(timespec="seconds")
    clean = dict(payload)
    clean["syncedAt"] = now_iso
    with get_db() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO meta(key, value) VALUES('desktop_preferences_sync', ?)",
            (json.dumps(clean),),
        )
    return {"ok": True, "synced_at": now_iso, "preferences": clean}


_PROD_V7_DB_PATH = Path(os.environ.get("PHOTOSTUDIO_PROD_V7_DB_PATH", str(Path.home() / ".local/share/photostudio/database/photostudio.db")))


def verify_isolated_functional_test_preflight() -> Dict[str, Any]:
    """Verify strict isolation before allowing Functional Test Mode writes."""
    import sqlite3
    from ..core.database import _active_db_path

    dbp = _active_db_path()
    app_r = _cfg.APP_DIR.resolve()
    db_r = dbp.resolve()
    src_r = _cfg.SOURCE_DIR.resolve()
    test_db_env = bool(os.environ.get("PHOTOSTUDIO_TEST_DB", "").strip())

    # 1. Active DB must not live on removable media or under SOURCE_DIR
    db_str = str(db_r)
    if not test_db_env:
        if db_str.startswith(("/run/media/", "/media/")) or db_r == src_r or src_r in db_r.parents:
            raise PermissionError("Refusing Functional Test Mode: active database resides on external/source storage")
        if not (_cfg.is_isolated_data_dir() and (db_r == app_r or app_r in db_r.parents)):
            raise PermissionError("Refusing Functional Test Mode: database is not inside isolated V9 workspace")

    # 2. Reject symlinks and hardlinks on the database file and immediate directory
    if dbp.is_symlink() or dbp.parent.is_symlink() or app_r.is_symlink():
        raise PermissionError("Refusing Functional Test Mode: symlink detected on isolated database path")
    st_db = os.lstat(dbp)
    if st_db.st_nlink > 1:
        raise PermissionError(f"Refusing Functional Test Mode: active DB has nlink={st_db.st_nlink} (hardlink disallowed)")

    if _PROD_V7_DB_PATH.exists():
        st_v7 = os.lstat(_PROD_V7_DB_PATH)
        if (st_db.st_dev, st_db.st_ino) == (st_v7.st_dev, st_v7.st_ino):
            raise PermissionError("CRITICAL BLOCK: Active DB points to same inode as V7 production database")

    # 3. Verify external drive mount is read-only when under /run/media or /media (fail closed)
    external_mounted = bool(str(src_r).startswith(("/run/media/", "/media/")) and _cfg.is_external_library_mounted())
    drive_ro = not external_mounted
    if external_mounted:
        drive_ro = False
        if not os.access(src_r, os.W_OK):
            try:
                mounts = Path("/proc/mounts").read_text(encoding="utf-8", errors="strict").splitlines()
                matched_mount = ""
                matched_opts: List[str] = []
                for ln in mounts:
                    parts = ln.split()
                    if len(parts) >= 4 and (str(src_r) == parts[1] or str(src_r).startswith(parts[1].rstrip("/") + "/")):
                        if len(parts[1]) > len(matched_mount):
                            matched_mount = parts[1]
                            matched_opts = parts[3].split(",")
                if matched_mount and "ro" in matched_opts:
                    drive_ro = True
            except Exception:
                drive_ro = False
        if not drive_ro:
            raise PermissionError(
                "Refusing Functional Test Mode: external media mount is not strictly read-only "
                "(remount external drive read-only, disconnect it, or use an isolated synthetic library)."
            )

    # 4. Verify V9 output dir confinement
    out_r = _cfg.V9_TEST_OUTPUT_DIR.resolve()
    if out_r != app_r and app_r not in out_r.parents:
        raise PermissionError("Output directory is not confined to isolated V9 data directory")

    # 5. Integrity & FK verification on isolated DB
    with get_db(readonly=True) as conn:
        ic = conn.execute("PRAGMA integrity_check").fetchone()[0]
        if str(ic).lower() != "ok":
            raise RuntimeError(f"Isolated DB integrity check failed: {ic}")
        fk = conn.execute("PRAGMA foreign_key_check").fetchall()
        if fk:
            raise RuntimeError(f"Isolated DB foreign key check failed: {len(fk)} errors")

    return {
        "isolatedDbPath": str(db_r),
        "externalDriveReadOnly": drive_ro,
        "v9OutputDir": str(out_r),
        "integrity": "ok",
        "foreignKeyErrors": 0,
    }


def _baseline_backup_path() -> Path:
    return _cfg.BACKUP_DIR / "pre_functional_test_baseline.db"


def _baseline_meta_path() -> Path:
    return _cfg.BACKUP_DIR / "pre_functional_test_baseline.meta.json"


def _db_snapshot_stats(db_path: Path) -> Dict[str, Any]:
    import hashlib
    import sqlite3
    h = hashlib.sha256()
    with db_path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    c = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=10)
    try:
        def _count(tbl: str) -> int:
            try:
                return int(c.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0])
            except Exception:
                return -1
        return {
            "sha256": h.hexdigest(),
            "media_count": _count("media"),
            "people_count": _count("people"),
            "tasks_count": _count("ai_tasks"),
        }
    finally:
        c.close()


def create_isolated_db_backup(overwrite: bool = False) -> Path:
    """Create a consistent SQLite backup using sqlite3.Connection.backup() with verified metadata."""
    import sqlite3
    from ..core.database import _DB_WRITE_LOCK, _active_db_path

    _cfg.BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    dest = _baseline_backup_path()
    meta_p = _baseline_meta_path()
    dbp = _active_db_path().resolve()

    if dest.is_file() and not overwrite:
        if not meta_p.is_file():
            raise RuntimeError(
                "Existing Mode B baseline snapshot has no verification metadata; "
                "a fresh snapshot is required."
            )
        try:
            meta = json.loads(meta_p.read_text(encoding="utf-8"))
        except Exception as exc:
            raise RuntimeError(f"Unreadable Mode B baseline metadata: {exc}") from exc
        if str(meta.get("db_path") or "") != str(dbp):
            raise RuntimeError("Existing Mode B baseline belongs to a different database; fresh snapshot required.")
        cur_stats = _db_snapshot_stats(dbp)
        if (
            cur_stats["media_count"] != meta.get("media_count")
            or cur_stats["people_count"] != meta.get("people_count")
            or cur_stats["tasks_count"] != meta.get("tasks_count")
        ):
            raise RuntimeError(
                "Existing Mode B baseline snapshot is stale relative to current isolated DB; "
                "createNewBackup=true is required."
            )
        return dest

    tmp_dest = _cfg.BACKUP_DIR / f".pre_ft_{secrets.token_hex(5)}.tmp.db"
    with _DB_WRITE_LOCK:
        src_c = sqlite3.connect(str(dbp), timeout=30)
        dst_c = sqlite3.connect(str(tmp_dest), timeout=30)
        try:
            src_c.backup(dst_c)
            dst_c.commit()
            ic = dst_c.execute("PRAGMA integrity_check").fetchone()[0]
            if str(ic).lower() != "ok":
                raise RuntimeError(f"Backup integrity verification failed: {ic}")
        finally:
            dst_c.close()
            src_c.close()

        stats = _db_snapshot_stats(tmp_dest)
        if dest.is_file():
            stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            archive_p = _cfg.BACKUP_DIR / f"pre_functional_test_archive_{stamp}.db"
            if not archive_p.exists():
                try:
                    os.replace(dest, archive_p)
                except OSError:
                    pass
        os.replace(tmp_dest, dest)
        meta_payload = {
            "created_at": datetime.datetime.now().isoformat(timespec="seconds"),
            "db_path": str(dbp),
            "backup_sha256": stats["sha256"],
            "media_count": stats["media_count"],
            "people_count": stats["people_count"],
            "tasks_count": stats["tasks_count"],
            "integrity": "ok",
        }
        meta_p.write_text(json.dumps(meta_payload, indent=2), encoding="utf-8")
    return dest


def get_operating_mode_status() -> Dict[str, Any]:
    backup_p = _baseline_backup_path()
    meta_p = _baseline_meta_path()
    from ..core.database import _active_db_path
    dbp = _active_db_path().resolve()
    mode = (
        "functional_test"
        if _cfg.is_functional_test_mode()
        else ("readonly_preview" if _cfg.is_safe_preview_mode() else "standard")
    )
    backup_meta = None
    backup_stale = False
    if backup_p.is_file():
        if meta_p.is_file():
            try:
                backup_meta = json.loads(meta_p.read_text(encoding="utf-8"))
                if str(backup_meta.get("db_path") or "") != str(dbp):
                    backup_stale = True
            except Exception:
                backup_stale = True
        else:
            backup_stale = True
    return {
        "ok": True,
        "operatingMode": mode,
        "safePreviewMode": _cfg.is_safe_preview_mode(),
        "functionalTestMode": _cfg.is_functional_test_mode(),
        "externalMediaReadOnly": _cfg.is_external_media_mutation_forbidden(),
        "isolatedDbPath": str(dbp),
        "backupExists": backup_p.is_file(),
        "backupPath": str(backup_p) if backup_p.is_file() else None,
        "backupMeta": backup_meta,
        "backupIsStale": backup_stale,
        "backupUpdatedAt": (
            datetime.datetime.fromtimestamp(backup_p.stat().st_mtime).isoformat(timespec="seconds")
            if backup_p.is_file()
            else None
        ),
        "v9OutputDir": str(_cfg.V9_TEST_OUTPUT_DIR.resolve()),
    }


def set_operating_mode(mode: str, create_new_backup: bool = True) -> Dict[str, Any]:
    clean = (mode or "").strip().lower()
    if clean not in ("readonly_preview", "functional_test"):
        raise ValueError("operatingMode must be 'readonly_preview' or 'functional_test'")
    if clean == "readonly_preview":
        _cfg.set_functional_test_mode(False)
        status = get_operating_mode_status()
        status["message"] = "Switched to Mode A: Read-Only Safe Preview. Database and media mutations are disabled."
        return status

    preflight = verify_isolated_functional_test_preflight()
    backup_path = create_isolated_db_backup(overwrite=create_new_backup)
    _cfg.set_functional_test_mode(True)
    status = get_operating_mode_status()
    status["preflight"] = preflight
    status["backupPath"] = str(backup_path)
    status["message"] = (
        "Functional Test Mode enabled on verified isolated V9 SQLite DB with fresh verified snapshot. "
        "Original V7 database and external media drive remain strictly read-only."
    )
    return status


def restore_isolated_db_backup(confirm: bool = False) -> Dict[str, Any]:
    """Restore isolated V9 SQLite DB cleanly from pre-functional-test baseline backup."""
    import sqlite3
    from ..core.database import _DB_WRITE_LOCK, _active_db_path, _drain_ro_pool

    if not confirm:
        raise ValueError("Explicit confirmation required to restore pre-test database backup")
    backup_p = _baseline_backup_path()
    meta_p = _baseline_meta_path()
    if not backup_p.is_file():
        raise FileNotFoundError("No pre-functional-test backup snapshot found to restore")
    if meta_p.is_file():
        meta = json.loads(meta_p.read_text(encoding="utf-8"))
        actual_stats = _db_snapshot_stats(backup_p)
        expected_sha = str(meta.get("backup_sha256") or "")
        if expected_sha and actual_stats["sha256"] != expected_sha:
            raise RuntimeError("Backup snapshot SHA-256 verification failed; refusing restore")
    verify_isolated_functional_test_preflight()

    dbp = _active_db_path()
    _drain_ro_pool()
    with _DB_WRITE_LOCK:
        _drain_ro_pool()
        src_c = sqlite3.connect(str(backup_p), timeout=30)
        dst_c = sqlite3.connect(str(dbp), timeout=30)
        try:
            src_c.backup(dst_c)
            dst_c.commit()
            ic = dst_c.execute("PRAGMA integrity_check").fetchone()[0]
            if str(ic).lower() != "ok":
                raise RuntimeError(f"Restored DB failed integrity check: {ic}")
        finally:
            dst_c.close()
            src_c.close()
    _drain_ro_pool()
    res = get_operating_mode_status()
    res["restored"] = True
    res["message"] = "Isolated V9 database cleanly restored from pre-functional-test backup."
    return res


def _require_writable_mode() -> None:
    if _cfg.is_safe_preview_mode():
        raise PermissionError(
            "Mode A (Read-Only Safe Preview): mutations are disabled. Enable Isolated Functional Test Mode first."
        )


def handle_desktop_review_decide(body: Dict[str, Any]) -> Dict[str, Any]:
    _require_writable_mode()
    from .person_ai_service import apply_review_decision
    rid_raw = body.get("reviewId", body.get("review_id", body.get("id")))
    review_id = int(rid_raw) if rid_raw is not None and str(rid_raw).strip() != "" else None
    pname = str(body.get("personName") or body.get("person_name") or "").strip()
    path = str(body.get("path") or "").strip()
    fidx_raw = body.get("faceIdx", body.get("face_idx"))
    face_idx = int(fidx_raw) if fidx_raw is not None and str(fidx_raw).strip() != "" else None
    decision = body.get("decision")
    return apply_review_decision(pname, path, decision, face_idx=face_idx, review_id=review_id, record_audit=True)


def handle_desktop_review_bulk(body: Dict[str, Any]) -> Dict[str, Any]:
    _require_writable_mode()
    action = str(body.get("action") or "").strip().lower()
    if action == "undo":
        from .review_and_scope_service import undo_review_action
        audit_id = str(body.get("auditId") or body.get("audit_id") or "").strip()
        if not audit_id:
            raise ValueError("auditId required for undo")
        return undo_review_action(audit_id)

    from .person_ai_service import bulk_apply_review_decisions
    decision = str(body.get("decision") or action or "").strip()
    items = body.get("items") if isinstance(body.get("items"), list) else None
    filter_scope = body.get("filterScope") if isinstance(body.get("filterScope"), dict) else None
    limit = int(body.get("limit", 5000))
    return bulk_apply_review_decisions(decision, items=items, filter_scope=filter_scope, limit=limit)


def handle_desktop_scan_estimate(body: Dict[str, Any]) -> Dict[str, Any]:
    from .review_and_scope_service import estimate_scan_scope
    person_name = str(body.get("personName") or body.get("person_name") or "").strip() or None
    scope_cfg = body.get("scope") if isinstance(body.get("scope"), dict) else body
    return estimate_scan_scope(scope_cfg, person_name=person_name)


def handle_desktop_start_scan(body: Dict[str, Any]) -> Dict[str, Any]:
    _require_writable_mode()
    sched = get_task_scheduler()
    person_name = str(body.get("personName") or body.get("person_name") or "").strip()
    person_names = [str(p).strip() for p in (body.get("personNames") or []) if str(p).strip()]
    priority = max(1, min(10, int(body.get("priority", 5))))
    scan_mode = str(body.get("scanMode") or body.get("scan_mode") or "new").strip()
    scope_cfg = body.get("scope") if isinstance(body.get("scope"), dict) else None
    if scope_cfg and not scope_cfg.get("scan_mode"):
        scope_cfg = {**scope_cfg, "scan_mode": scan_mode}

    if len(person_names) > 1:
        res = sched.start_multi_person_scan(person_names, priority=priority, mode=scan_mode, scope_cfg=scope_cfg)
    else:
        target_person = person_name or (person_names[0] if person_names else "")
        if not target_person:
            raise ValueError("personName or personNames required")
        res = sched.start_person_scan(target_person, mode=scan_mode, priority=priority, scope_cfg=scope_cfg)
    res["tasks"] = sched.get_all_tasks()
    return res


def handle_desktop_task_action(task_id: str, body: Dict[str, Any]) -> Dict[str, Any]:
    _require_writable_mode()
    sched = get_task_scheduler()
    act = str(body.get("action") or "").strip().lower()
    if act == "pause":
        sched.pause_task(task_id)
    elif act == "resume":
        sched.resume_task(task_id)
    elif act == "cancel":
        sched.cancel_task(task_id)
    elif act == "retry":
        sched.retry_task(task_id)
    elif act == "remove":
        sched.remove_task(task_id)
    else:
        raise ValueError("Unsupported task action (use pause, resume, cancel, retry, or remove)")
    return {"ok": True, "task_id": task_id, "action": act, "tasks": sched.get_all_tasks()}


def handle_desktop_toggle_favourite(body: Dict[str, Any]) -> Dict[str, Any]:
    _require_writable_mode()
    rel_path = str(body.get("path") or "").strip()
    if not rel_path:
        raise ValueError("path is required")
    with get_db() as conn:
        row = conn.execute("SELECT COALESCE(fav, 0) FROM media WHERE path = ?", (rel_path,)).fetchone()
        if not row:
            raise FileNotFoundError(f"Media not found: {rel_path}")
        desired = body.get("fav")
        new_fav = (1 if bool(desired) else 0) if desired is not None else (0 if int(row[0]) else 1)
        conn.execute("UPDATE media SET fav = ? WHERE path = ?", (new_fav, rel_path))
    return {"ok": True, "path": rel_path, "fav": bool(new_fav)}


def handle_desktop_album_manage(body: Dict[str, Any]) -> Dict[str, Any]:
    _require_writable_mode()
    action = str(body.get("action") or "").strip().lower()
    name = str(body.get("name") or "").strip()
    if action == "create":
        if not name:
            raise ValueError("Album name is required")
        desc = str(body.get("description") or "").strip()
        created = datetime.datetime.now().isoformat(timespec="seconds")
        with get_db() as conn:
            conn.execute("INSERT OR IGNORE INTO albums(name, description, created) VALUES(?, ?, ?)", (name, desc, created))
            row = conn.execute("SELECT id, name, COALESCE(description,''), COALESCE(created,'') FROM albums WHERE name = ?", (name,)).fetchone()
        return {"ok": True, "album": {"id": int(row[0]), "name": str(row[1]), "description": str(row[2]), "created": str(row[3])}}
    if action == "rename":
        album_id = int(body.get("albumId") or 0)
        new_name = str(body.get("newName") or "").strip()
        if not album_id or not new_name:
            raise ValueError("albumId and newName are required")
        with get_db() as conn:
            conn.execute("UPDATE albums SET name = ? WHERE id = ?", (new_name, album_id))
        return {"ok": True, "albumId": album_id, "name": new_name}
    if action == "delete":
        album_id = int(body.get("albumId") or 0)
        if not album_id:
            raise ValueError("albumId is required")
        with get_db() as conn:
            conn.execute("DELETE FROM album_media WHERE album_id = ?", (album_id,))
            conn.execute("DELETE FROM albums WHERE id = ?", (album_id,))
        return {"ok": True, "albumId": album_id}
    if action in ("add_items", "remove_items"):
        album_id = int(body.get("albumId") or 0)
        paths = [str(p) for p in (body.get("paths") or []) if str(p).strip()]
        if not album_id or not paths:
            raise ValueError("albumId and paths are required")
        with get_db() as conn:
            if action == "add_items":
                conn.executemany("INSERT OR IGNORE INTO album_media(album_id, path) VALUES(?, ?)", [(album_id, p) for p in paths])
            else:
                conn.executemany("DELETE FROM album_media WHERE album_id = ? AND path = ?", [(album_id, p) for p in paths])
        return {"ok": True, "albumId": album_id, "count": len(paths)}
    raise ValueError(f"Unsupported album action: {action}")


def handle_desktop_people_manage(body: Dict[str, Any]) -> Dict[str, Any]:
    _require_writable_mode()
    action = str(body.get("action") or "").strip().lower()
    if action == "create":
        name = str(body.get("name") or "").strip()
        if not name:
            raise ValueError("Person name is required")
        color = str(body.get("color") or "#C5F568")
        with get_db() as conn:
            exists = conn.execute("SELECT name FROM people WHERE LOWER(name) = LOWER(?)", (name,)).fetchone()
            if exists:
                raise ValueError(f"Profile '{exists[0]}' already exists (manual-only non-merge policy)")
            conn.execute("INSERT INTO people(name, color) VALUES(?, ?)", (name, color))
            pid = int(conn.execute("SELECT COALESCE(person_id, rowid) FROM people WHERE name = ?", (name,)).fetchone()[0])
        return {"ok": True, "person": {"personId": pid, "name": name, "color": color}}
    if action == "rename":
        old_name = str(body.get("oldName") or "").strip()
        new_name = str(body.get("newName") or "").strip()
        if not old_name or not new_name:
            raise ValueError("oldName and newName are required")
        with get_db() as conn:
            old_row = conn.execute(
                "SELECT cover_path, color, person_id FROM people WHERE name = ?",
                (old_name,),
            ).fetchone()
            if not old_row:
                raise FileNotFoundError(f"Person '{old_name}' not found")
            conflict = conn.execute(
                "SELECT name FROM people WHERE LOWER(name) = LOWER(?) AND name != ?",
                (new_name, old_name),
            ).fetchone()
            if conflict:
                raise ValueError(f"Cannot rename: profile '{conflict[0]}' already exists (auto-merge forbidden)")
            conn.execute(
                "INSERT INTO people(name, cover_path, color, person_id) VALUES(?, ?, ?, ?)",
                (new_name, old_row[0], old_row[1], old_row[2]),
            )
            conn.execute("UPDATE OR IGNORE person_media SET name = ? WHERE name = ?", (new_name, old_name))
            conn.execute("DELETE FROM person_media WHERE name = ?", (old_name,))
            conn.execute("UPDATE person_face_refs SET person_name = ? WHERE person_name = ?", (new_name, old_name))
            conn.execute("UPDATE person_scan_results SET person_name = ? WHERE person_name = ?", (new_name, old_name))
            conn.execute("UPDATE person_rejections SET person_name = ? WHERE person_name = ?", (new_name, old_name))
            conn.execute("UPDATE person_scan_state SET person_name = ? WHERE person_name = ?", (new_name, old_name))
            conn.execute("UPDATE ai_tasks SET person_name = ? WHERE person_name = ?", (new_name, old_name))
            conn.execute("DELETE FROM people WHERE name = ?", (old_name,))
        return {"ok": True, "oldName": old_name, "newName": new_name}
    if action == "assign_media":
        pname = str(body.get("personName") or "").strip()
        paths = [str(p) for p in (body.get("paths") or []) if str(p).strip()]
        if not pname or not paths:
            raise ValueError("personName and paths are required")
        with get_db() as conn:
            conn.executemany("INSERT OR IGNORE INTO person_media(path, name) VALUES(?, ?)", [(p, pname) for p in paths])
            conn.executemany("DELETE FROM person_rejections WHERE person_name = ? AND path = ?", [(pname, p) for p in paths])
        return {"ok": True, "personName": pname, "count": len(paths)}
    if action == "remove_media":
        pname = str(body.get("personName") or "").strip()
        rel_path = str(body.get("path") or "").strip()
        if not pname or not rel_path:
            raise ValueError("personName and path are required")
        with get_db() as conn:
            conn.execute("DELETE FROM person_media WHERE name = ? AND path = ?", (pname, rel_path))
        return {"ok": True, "personName": pname, "path": rel_path}
    if action in ("add_ref", "remove_ref", "quarantine_ref"):
        from .mobile_extended_service import mobile_manage_person_reference
        sub = "add" if action == "add_ref" else ("remove" if action == "remove_ref" else "quarantine")
        payload = {
            "person_name": body.get("personName") or body.get("person_name") or "",
            "source_path": body.get("sourcePath") or body.get("source_path") or body.get("path") or "",
            "face_idx": body.get("faceIdx", body.get("face_idx", 0)),
            "ref_id": body.get("refId", body.get("ref_id")),
        }
        return mobile_manage_person_reference(sub, payload)
    if action == "verify_profile":
        from .mobile_extended_service import mobile_verify_person_profile
        pname = str(body.get("personName") or body.get("person_name") or "").strip()
        return mobile_verify_person_profile(pname)
    raise ValueError(f"Unsupported people action: {action}")


def handle_desktop_people_groups_list() -> Dict[str, Any]:
    from .mobile_extended_service import mobile_list_person_groups
    return {"ok": True, "groups": mobile_list_person_groups()}


def handle_desktop_people_groups_manage(body: Dict[str, Any]) -> Dict[str, Any]:
    from .mobile_extended_service import mobile_list_person_groups, mobile_manage_person_groups
    action = str(body.get("action") or "list").strip().lower()
    if action == "list":
        return {"ok": True, "groups": mobile_list_person_groups()}
    _require_writable_mode()
    payload = {
        "group_id": body.get("groupId", body.get("group_id")),
        "name": body.get("name") or "",
        "new_name": body.get("newName") or body.get("new_name") or body.get("name") or "",
        "cover_media_path": body.get("coverMediaPath") or body.get("cover_media_path"),
        "person_ids": body.get("personIds") if "personIds" in body else body.get("person_ids"),
        "member_type": body.get("memberType") or body.get("member_type") or "person",
        "member_name": body.get("memberName") or body.get("member_name") or "",
        "is_private": body.get("isPrivate", body.get("is_private", False)),
        "album_name": body.get("albumName") or body.get("album_name") or "",
    }
    res = mobile_manage_person_groups(action, payload)
    return {
        "ok": True,
        "action": action,
        "result": res,
        "groups": mobile_list_person_groups(),
        "profilesPreserved": True,
    }


def handle_desktop_worker_manage(body: Dict[str, Any]) -> Dict[str, Any]:
    action = str(body.get("action") or "").strip().lower()
    device_id = str(body.get("deviceId") or body.get("device_id") or "").strip()
    if not device_id:
        raise ValueError("deviceId is required")
    dm = get_device_manager()
    dev = dm.get_device(device_id)
    if not dev:
        raise FileNotFoundError(f"Worker not found: {device_id}")
    if action == "wol":
        from .mobile_sync_service import send_wol_magic_packet
        mac = str(dev.get("mac_address") or "").strip()
        if not mac:
            raise ValueError("Worker MAC address is not configured")
        send_wol_magic_packet(mac)
        return {"ok": True, "deviceId": device_id, "wolSent": True, "macAddress": mac}
    _require_writable_mode()
    if action == "approve":
        dm.unblock_device(device_id)
        with get_db() as conn:
            conn.execute("UPDATE connected_devices SET enabled = 1, revoked = 0, status = 'online' WHERE device_id = ?", (device_id,))
        return {"ok": True, "deviceId": device_id, "approved": True}
    if action == "revoke":
        if int(dev.get("is_local") or 0) == 1:
            raise PermissionError("Primary local controller cannot be revoked")
        dm.revoke_device(device_id)
        return {"ok": True, "deviceId": device_id, "approved": False}
    raise ValueError(f"Unsupported worker action: {action}")


def handle_desktop_mobile_sync(body: Dict[str, Any]) -> Dict[str, Any]:
    from .mobile_sync_service import (
        compute_sync_diff,
        delete_mobile_sync_rule,
        list_mobile_sync_rules,
        set_mobile_sync_rule_enabled,
        upsert_mobile_sync_rule,
    )
    action = str(body.get("action") or "list_rules").strip().lower()
    device_id = str(body.get("deviceId") or body.get("device_id") or "").strip()
    if action == "list_rules":
        return {"ok": True, "deviceId": device_id or None, "rules": list_mobile_sync_rules(device_id or None)}
    if action == "upsert_rule":
        _require_writable_mode()
        if not device_id:
            raise ValueError("deviceId is required")
        rule = upsert_mobile_sync_rule(
            device_id=device_id,
            phone_folder=str(body.get("phoneFolder") or body.get("phone_folder") or ""),
            pc_dest_folder=str(body.get("pcDestFolder") or body.get("pc_dest_folder") or "Mobile_Backups"),
            sync_mode=str(body.get("syncMode") or body.get("sync_mode") or "phone_to_pc"),
            enabled=bool(body.get("enabled", True)),
            rule_id=body.get("ruleId") or body.get("rule_id"),
        )
        return {"ok": True, "rule": rule, "rules": list_mobile_sync_rules(device_id)}
    if action == "toggle_rule":
        _require_writable_mode()
        if not device_id:
            raise ValueError("deviceId is required")
        rule_id = str(body.get("ruleId") or body.get("rule_id") or "").strip()
        if not rule_id:
            raise ValueError("ruleId is required")
        set_mobile_sync_rule_enabled(device_id, rule_id, bool(body.get("enabled", True)))
        return {"ok": True, "deviceId": device_id, "ruleId": rule_id, "rules": list_mobile_sync_rules(device_id)}
    if action == "delete_rule":
        _require_writable_mode()
        if not device_id:
            raise ValueError("deviceId is required")
        rule_id = str(body.get("ruleId") or body.get("rule_id") or "").strip()
        if not rule_id:
            raise ValueError("ruleId is required")
        delete_mobile_sync_rule(device_id, rule_id)
        return {"ok": True, "deviceId": device_id, "ruleId": rule_id, "rules": list_mobile_sync_rules(device_id)}
    if action == "trigger_diff":
        if not device_id:
            raise ValueError("deviceId is required")
        rules = list_mobile_sync_rules(device_id)
        enabled_rules = [r for r in rules if r.get("enabled")]
        total_dl = 0
        rule_summaries = []
        for r in enabled_rules:
            diff = compute_sync_diff(
                device_id=device_id,
                sync_mode=str(r.get("sync_mode") or "phone_to_pc"),
                pc_folder=str(r.get("pc_dest_folder") or ""),
                phone_manifest=[],
            )
            dl_cnt = len(diff.get("to_download") or [])
            total_dl += dl_cnt
            rule_summaries.append({
                "ruleId": r["rule_id"],
                "phoneFolder": r["phone_folder"],
                "pcDestFolder": r["pc_dest_folder"],
                "syncMode": r["sync_mode"],
                "downloadCandidates": dl_cnt,
            })
        now_iso = datetime.datetime.now().isoformat(timespec="seconds")
        if not _cfg.is_safe_preview_mode():
            with get_db() as conn:
                conn.execute("UPDATE mobile_devices SET last_seen = ? WHERE device_id = ?", (now_iso, device_id))
        return {
            "ok": True,
            "deviceId": device_id,
            "rulesCount": len(rules),
            "enabledRulesCount": len(enabled_rules),
            "downloadCandidates": total_dl,
            "checkedAt": now_iso,
            "ruleSummaries": rule_summaries,
            "rules": rules,
        }
    raise ValueError(f"Unsupported mobile sync action: {action}")


def get_system_diagnostics_desktop() -> Dict[str, Any]:
    """Return real local runtime health, database WAL status, AI model availability, and parity status."""
    import sqlite3
    import sys
    from ..core.database import _active_db_path

    db_path = _active_db_path()
    journal_mode = "unknown"
    integrity_ok = False
    media_cnt = 0
    people_cnt = 0
    try:
        with get_db(readonly=True) as conn:
            journal_mode = str(conn.execute("PRAGMA journal_mode").fetchone()[0])
            integrity_ok = str(conn.execute("PRAGMA quick_check").fetchone()[0]).lower() == "ok"
            media_cnt = int(conn.execute("SELECT COUNT(*) FROM media WHERE hidden = 0").fetchone()[0] or 0)
            people_cnt = int(conn.execute("SELECT COUNT(*) FROM people").fetchone()[0] or 0)
    except Exception:
        pass

    yunet_ok = _cfg.YUNET_MODEL_PATH.is_file()
    sface_ok = _cfg.SFACE_MODEL_PATH.is_file()
    mode_st = get_operating_mode_status()
    return {
        "ok": True,
        "controllerVersion": BUILD_VERSION,
        "aiModelVersion": AI_MODEL_VERSION,
        "pythonVersion": sys.version.split()[0],
        "sqliteVersion": sqlite3.sqlite_version,
        "operatingMode": mode_st["operatingMode"],
        "safePreviewMode": mode_st["safePreviewMode"],
        "externalMediaReadOnly": mode_st["externalMediaReadOnly"],
        "driveMounted": _cfg.is_external_library_mounted(),
        "database": {
            "path": str(db_path),
            "journalMode": journal_mode,
            "integrityOk": integrity_ok,
            "mediaCount": media_cnt,
            "peopleCount": people_cnt,
        },
        "models": {
            "yunetPresent": yunet_ok,
            "yunetPath": str(_cfg.YUNET_MODEL_PATH),
            "sfacePresent": sface_ok,
            "sfacePath": str(_cfg.SFACE_MODEL_PATH),
        },
        "tools": {
            "ffmpeg": bool(shutil.which("ffmpeg")),
            "ffprobe": bool(shutil.which("ffprobe")),
        },
        "hwaccels": _V2P_SERVICE.detect_hardware_acceleration(),
        "onlineTmHost": "127.0.0.1",
        "autoMergePolicy": "never_auto_merge",
    }


def handle_desktop_mobile_manage(body: Dict[str, Any]) -> Dict[str, Any]:
    action = str(body.get("action") or "").strip().lower()
    from .mobile_sync_service import (
        approve_mobile_device,
        create_mobile_pairing_code,
        revoke_mobile_device,
        set_mobile_permissions,
    )
    if action == "pair_code":
        res = create_mobile_pairing_code(
            ttl_minutes=int(body.get("ttl_minutes") or 5),
            host_override=str(body.get("host") or ""),
            port_override=int(body.get("port") or 0),
        )
        return {"ok": True, **res}
    device_id = str(body.get("deviceId") or body.get("device_id") or "").strip()
    if action == "approve":
        _require_writable_mode()
        if not device_id:
            raise ValueError("deviceId is required")
        approve_mobile_device(device_id)
        return {"ok": True, "deviceId": device_id, "status": "approved"}
    if action == "set_permissions":
        _require_writable_mode()
        if not device_id:
            raise ValueError("deviceId is required")
        perms = body.get("permissions") if isinstance(body.get("permissions"), dict) else {}
        priv = body.get("privateAuthorized") if "privateAuthorized" in body else body.get("private_authorized")
        set_mobile_permissions(device_id, perms, private_authorized=bool(priv) if priv is not None else None)
        return {"ok": True, "deviceId": device_id, "status": "updated"}
    if action == "revoke":
        _require_writable_mode()
        if not device_id:
            raise ValueError("deviceId is required")
        revoke_mobile_device(device_id)
        return {"ok": True, "deviceId": device_id, "status": "revoked"}
    raise ValueError(f"Unsupported mobile action: {action}")


def handle_desktop_duplicates_scan(body: Dict[str, Any] | None = None) -> Dict[str, Any]:
    """Scan non-trashed media for exact SHA-256 / perceptual hash duplicates and persist duplicate_groups."""
    _require_writable_mode()
    from ..core.media import file_digest
    from collections import defaultdict

    limit_hash = int((body or {}).get("limit", 2500))
    hashed_count = 0
    with get_db() as conn:
        missing = conn.execute(
            "SELECT path FROM media WHERE (hash IS NULL OR hash = '') AND trash_date IS NULL LIMIT ?",
            (limit_hash,),
        ).fetchall()
        for (rel_p,) in missing:
            cand = None
            for root in (_cfg.SOURCE_DIR, _cfg.V9_TEST_OUTPUT_DIR):
                p = root / str(rel_p)
                if p.is_file():
                    cand = p
                    break
            if cand is None:
                continue
            try:
                digest = file_digest(cand)
                conn.execute("UPDATE media SET hash = ? WHERE path = ?", (digest, rel_p))
                hashed_count += 1
            except OSError:
                continue

        # Preserve previously ignored path sets so re-scanning doesn't resurrect ignored groups
        prev_ignored_sets = set()
        prev_rows = conn.execute("SELECT group_id, path, COALESCE(ignored, 0) FROM duplicate_groups").fetchall()
        by_old_gid: Dict[int, List[str]] = defaultdict(list)
        ignored_old_gids = set()
        for gid, path_s, ign in prev_rows:
            by_old_gid[int(gid)].append(str(path_s))
            if int(ign or 0) == 1:
                ignored_old_gids.add(int(gid))
        for gid in ignored_old_gids:
            prev_ignored_sets.add(tuple(sorted(by_old_gid[gid])))

        active_rows = conn.execute(
            "SELECT path, COALESCE(hash, ''), COALESCE(phash, ''), COALESCE(size, 0) "
            "FROM media WHERE trash_date IS NULL ORDER BY path ASC"
        ).fetchall()

        by_hash: Dict[str, List[str]] = defaultdict(list)
        by_phash: Dict[str, List[str]] = defaultdict(list)
        for p, h, ph, _sz in active_rows:
            if h:
                by_hash[str(h)].append(str(p))
            elif ph:
                by_phash[str(ph)].append(str(p))

        groups: List[List[str]] = []
        seen_paths = set()
        for _h, plist in by_hash.items():
            if len(plist) > 1:
                groups.append(plist)
                seen_paths.update(plist)
        for _ph, plist in by_phash.items():
            rem = [p for p in plist if p not in seen_paths]
            if len(rem) > 1:
                groups.append(rem)
                seen_paths.update(rem)

        conn.execute("DELETE FROM duplicate_groups")
        for gid, plist in enumerate(groups, start=1):
            is_ign = 1 if tuple(sorted(plist)) in prev_ignored_sets else 0
            for idx, p in enumerate(plist):
                conn.execute(
                    "INSERT INTO duplicate_groups(group_id, path, is_kept, ignored) VALUES(?, ?, ?, ?)",
                    (gid, p, 1 if idx == 0 else 0, is_ign),
                )

    snap_dups = build_library_snapshot(limit=1, compact=True)["duplicates"]
    return {
        "ok": True,
        "hashedFiles": hashed_count,
        "groupsCount": len(snap_dups),
        "duplicates": snap_dups,
    }


def handle_desktop_duplicates_ignore(body: Dict[str, Any]) -> Dict[str, Any]:
    _require_writable_mode()
    raw_gid = body.get("groupId", body.get("group_id"))
    if raw_gid is None:
        raise ValueError("groupId is required")
    gid = int(raw_gid)
    with get_db() as conn:
        cur = conn.execute("UPDATE duplicate_groups SET ignored = 1 WHERE group_id = ?", (gid,))
        if cur.rowcount == 0:
            raise FileNotFoundError(f"Duplicate group not found: {gid}")
    return {"ok": True, "groupId": gid, "ignored": True}


def handle_desktop_trash_move(body: Dict[str, Any]) -> Dict[str, Any]:
    _require_writable_mode()
    paths = [str(p).strip() for p in (body.get("paths") or []) if str(p).strip()]
    if not paths:
        raise ValueError("paths must be non-empty")
    now_iso = datetime.datetime.now().isoformat(timespec="seconds")
    affected = 0
    with get_db() as conn:
        for rel_p in paths:
            cur = conn.execute("UPDATE media SET trash_date = ? WHERE path = ?", (now_iso, rel_p))
            if cur.rowcount:
                affected += cur.rowcount
            conn.execute(
                "INSERT OR REPLACE INTO trash(path, deleted_at) VALUES(?, ?)",
                (rel_p, now_iso),
            )
    return {"ok": True, "count": affected or len(paths)}


def _desktop_ui_prefs_path() -> Path:
    return _cfg.CONFIG_DIR / "desktop_ui_prefs.json"


def handle_desktop_ui_prefs_get() -> Dict[str, Any]:
    p = _desktop_ui_prefs_path()
    prefs: Dict[str, Any] = {}
    if p.is_file():
        try:
            raw = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                prefs = raw
        except Exception:
            prefs = {}
    return {"ok": True, "prefs": prefs}


def handle_desktop_ui_prefs_set(body: Dict[str, Any]) -> Dict[str, Any]:
    allowed_keys = {
        "themeId", "accentId", "followSystemTheme", "renderingMode",
        "glassOpacity", "reducedMotion", "uiScale", "density",
        "fontFamily", "gridColumns", "thumbnailSize", "layoutMode",
    }
    p = _desktop_ui_prefs_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    current = handle_desktop_ui_prefs_get()["prefs"]
    incoming = body.get("prefs") if isinstance(body.get("prefs"), dict) else body
    for k in allowed_keys:
        if k in incoming:
            current[k] = incoming[k]
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(current, indent=2), encoding="utf-8")
    os.replace(tmp, p)
    return {"ok": True, "prefs": current}


def handle_desktop_trash_restore(body: Dict[str, Any]) -> Dict[str, Any]:
    _require_writable_mode()
    paths = [str(p).strip() for p in (body.get("paths") or []) if str(p).strip()]
    if not paths:
        raise ValueError("paths must be non-empty")
    affected = 0
    with get_db() as conn:
        for rel_p in paths:
            cur = conn.execute("UPDATE media SET trash_date = NULL WHERE path = ?", (rel_p,))
            if cur.rowcount:
                affected += cur.rowcount
            conn.execute("DELETE FROM trash WHERE path = ?", (rel_p,))
    return {"ok": True, "count": affected or len(paths)}
