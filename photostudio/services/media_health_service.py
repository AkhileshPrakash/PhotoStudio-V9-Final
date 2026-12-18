"""Media Health Diagnosis, Accurate Error Classification & Safe FFmpeg Recovery."""
from __future__ import annotations

import datetime
import json
import os
import shutil
import subprocess
import threading
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import cv2
import numpy as np

from ..core.config import APP_DIR, PHOTO_EXTS, SOURCE_DIR, VIDEO_EXTS
from ..core.database import get_db


def _run_ffprobe(fp: Path) -> Tuple[bool, Dict[str, Any], str]:
    if not shutil.which("ffprobe"):
        return False, {}, "ffprobe not installed"
    try:
        pr = subprocess.run(
            [
                "ffprobe", "-v", "error",
                "-show_entries", "format=format_name,duration,size:stream=codec_type,codec_name,width,height,tags",
                "-of", "json", str(fp),
            ],
            capture_output=True, text=True, timeout=15,
        )
        if pr.returncode != 0:
            return False, {}, (pr.stderr or "ffprobe failed").strip()
        data = json.loads(pr.stdout or "{}")
        return True, data, ""
    except Exception as e:
        return False, {}, str(e)


def decode_video_frame_ffmpeg(fp: Path, timestamp_sec: float = 0.0) -> Optional[np.ndarray]:
    """Decode a single video frame via FFmpeg stdout pipe when OpenCV VideoCapture fails."""
    if not shutil.which("ffmpeg"):
        return None
    try:
        cmd = [
            "ffmpeg", "-v", "error",
            "-ss", f"{max(0.0, timestamp_sec):.2f}",
            "-i", str(fp),
            "-frames:v", "1",
            "-f", "image2pipe",
            "-vcodec", "png",
            "-",
        ]
        pr = subprocess.run(cmd, capture_output=True, timeout=15)
        if pr.returncode != 0 or not pr.stdout:
            return None
        arr = np.frombuffer(pr.stdout, dtype=np.uint8)
        return cv2.imdecode(arr, cv2.IMREAD_COLOR)
    except Exception:
        return None


def classify_ffprobe_error(stderr: str) -> str:
    low = stderr.lower()
    if "permission denied" in low:
        return "Permission denied"
    if "moov atom not found" in low or "invalid data found" in low or "end of file" in low:
        return "Confirmed corruption"
    if "encrypted" in low or "drm" in low or "cenc" in low:
        return "Encrypted media"
    if "decoder" in low and ("not found" in low or "unknown" in low):
        return "Missing decoder"
    if "unsupported" in low or "could not find codec" in low:
        return "Unsupported codec"
    if "invalid" in low and "metadata" in low:
        return "Damaged metadata"
    if not low or "timed out" in low or "permission denied" in low or "i/o error" in low:
        return "Suspected corruption"
    return "Confirmed corruption"


def diagnose_media_file(rel_path: str, kind: Optional[str] = None) -> Dict[str, Any]:
    """Accurately diagnose a photo or video using filesystem checks, OpenCV and FFprobe/FFmpeg."""
    fp = SOURCE_DIR / rel_path
    now_iso = datetime.datetime.now().isoformat(timespec="seconds")
    if kind is None:
        ext = fp.suffix.lower()
        kind = "video" if ext in VIDEO_EXTS else "photo"

    base: Dict[str, Any] = {
        "path": rel_path, "media_kind": kind, "status": "Pending checks",
        "codec": "", "container": fp.suffix.lstrip(".").lower(),
        "duration": 0.0, "width": 0, "height": 0, "rotation": 0,
        "opencv_ok": 0, "ffmpeg_ok": 0, "error_detail": "", "recovered_path": "", "checked_at": now_iso,
    }

    if not fp.exists():
        base["status"] = "Missing file"
        base["error_detail"] = "File does not exist on storage drive"
        return base
    if not os.access(fp, os.R_OK):
        base["status"] = "Permission denied"
        base["error_detail"] = "Read permission denied"
        return base
    try:
        sz = fp.stat().st_size
    except OSError as e:
        base["status"] = "Temporary processing failure"
        base["error_detail"] = str(e)
        return base
    if sz == 0:
        base["status"] = "Incomplete file"
        base["error_detail"] = "0-byte file"
        return base

    if kind == "photo":
        ext = fp.suffix.lower()
        if ext and ext not in PHOTO_EXTS and ext not in VIDEO_EXTS:
            base["status"] = "Unsupported container"
            base["error_detail"] = f"Unsupported file extension: {ext}"
            return base
        im = cv2.imread(str(fp))
        if im is None:
            base["status"] = "Confirmed corruption"
            base["error_detail"] = "Image decode failed"
            return base
        # Extra truncation / stream integrity verification via Pillow when available
        try:
            from PIL import Image, ImageFile
            prev_trunc = ImageFile.LOAD_TRUNCATED_IMAGES
            ImageFile.LOAD_TRUNCATED_IMAGES = False
            try:
                with Image.open(fp) as pil_im:
                    pil_im.load()
            finally:
                ImageFile.LOAD_TRUNCATED_IMAGES = prev_trunc
        except ImportError:
            pass
        except Exception as exc:
            base["status"] = "Confirmed corruption"
            base["error_detail"] = f"Image integrity check failed: {exc}"[:300]
            return base
        base["status"] = "Healthy"
        base["opencv_ok"] = 1
        base["height"], base["width"] = im.shape[:2]
        return base

    # Video diagnosis: OpenCV + FFprobe + FFmpeg fallback
    cap = cv2.VideoCapture(str(fp), cv2.CAP_FFMPEG)
    if not cap.isOpened():
        cap = cv2.VideoCapture(str(fp))
    cv_ok = False
    if cap.isOpened():
        ok, frm = cap.read()
        if ok and frm is not None:
            cv_ok = True
            base["height"], base["width"] = frm.shape[:2]
    cap.release()
    base["opencv_ok"] = 1 if cv_ok else 0

    ffp_ok, data, ffp_err = _run_ffprobe(fp)
    if ffp_ok:
        fmt = data.get("format", {})
        base["container"] = str(fmt.get("format_name", base["container"]))
        try:
            base["duration"] = round(float(fmt.get("duration") or 0.0), 2)
        except Exception:
            pass
        vstreams = [s for s in data.get("streams", []) if s.get("codec_type") == "video"]
        if vstreams:
            vs = vstreams[0]
            base["codec"] = str(vs.get("codec_name", ""))
            base["width"] = int(vs.get("width") or base["width"])
            base["height"] = int(vs.get("height") or base["height"])
            tags = vs.get("tags") or {}
            try:
                base["rotation"] = int(float(tags.get("rotate", 0)))
            except Exception:
                pass
        if cv_ok:
            base["ffmpeg_ok"] = 1
            base["status"] = "Healthy"
            return base
        # OpenCV failed, try FFmpeg frame decode fallback
        frm = decode_video_frame_ffmpeg(fp, 0.0)
        if frm is not None:
            base["ffmpeg_ok"] = 1
            base["status"] = "Healthy"
            base["error_detail"] = "OpenCV failed; decoded via FFmpeg fallback"
            return base
        base["status"] = "Unsupported codec" if base["codec"] else "Confirmed corruption"
        base["error_detail"] = f"FFprobe ok ({base['codec']}), frame decode failed"
        return base

    if cv_ok:
        base["status"] = "Healthy"
        return base

    base["status"] = classify_ffprobe_error(ffp_err)
    base["error_detail"] = ffp_err[:300]
    return base


def save_media_health_rows(rows: List[Dict[str, Any]]) -> None:
    if not rows:
        return
    with get_db() as conn:
        conn.executemany(
            "INSERT OR REPLACE INTO media_health"
            "(path, media_kind, status, codec, container, duration, width, height, rotation, "
            "opencv_ok, ffmpeg_ok, error_detail, recovered_path, checked_at) "
            "VALUES(:path, :media_kind, :status, :codec, :container, :duration, :width, :height, :rotation, "
            ":opencv_ok, :ffmpeg_ok, :error_detail, :recovered_path, :checked_at)",
            rows,
        )


def recheck_flagged_unreadable(
    progress_cb: Optional[Callable[[int, int, str], None]] = None,
    cancel_check: Optional[Callable[[], bool]] = None,
) -> Dict[str, Any]:
    """Recheck all items currently marked 'unreadable' in person_scan_results without losing data."""
    with get_db(readonly=True) as conn:
        flagged = conn.execute(
            "SELECT DISTINCT path, COALESCE(media_kind, 'video') FROM person_scan_results WHERE match_status='unreadable'"
        ).fetchall()

    total = len(flagged)
    summary = {"total": total, "healthy": 0, "corrupted": 0, "unsupported": 0, "missing": 0, "other": 0}
    healthy_paths: List[str] = []
    health_rows: List[Dict[str, Any]] = []

    for idx, (rel_path, kind) in enumerate(flagged):
        if cancel_check and cancel_check():
            break
        if progress_cb:
            progress_cb(idx + 1, total, Path(rel_path).name)
        diag = diagnose_media_file(rel_path, kind)
        health_rows.append(diag)
        st = diag["status"]
        if st == "Healthy":
            summary["healthy"] += 1
            healthy_paths.append(rel_path)
        elif st == "Confirmed corruption":
            summary["corrupted"] += 1
        elif st in ("Unsupported codec", "Unsupported container", "Missing decoder"):
            summary["unsupported"] += 1
        elif st == "Missing file":
            summary["missing"] += 1
        else:
            summary["other"] += 1

    save_media_health_rows(health_rows)
    # Remove false 'unreadable' flags for verified healthy files so AI scan can process them
    if healthy_paths:
        with get_db() as conn:
            for i in range(0, len(healthy_paths), 400):
                chunk = healthy_paths[i:i + 400]
                ph = ",".join("?" * len(chunk))
                conn.execute(
                    f"DELETE FROM person_scan_results WHERE match_status='unreadable' AND path IN ({ph})",
                    chunk,
                )
    return summary


def _verify_recovered_video(out_path: Path) -> Tuple[bool, str, Dict[str, Any]]:
    if not out_path.is_file() or out_path.stat().st_size <= 0:
        return False, "Recovered output missing or empty", {}
    ok_ffp, ffp_data, ffp_err = _run_ffprobe(out_path)
    meta: Dict[str, Any] = {}
    if ok_ffp:
        fmt = ffp_data.get("format", {})
        vstreams = [s for s in ffp_data.get("streams", []) if s.get("codec_type") == "video"]
        if not vstreams:
            return False, "Recovered output contains no playable video stream", meta
        vs = vstreams[0]
        try:
            dur = round(float(fmt.get("duration") or 0.0), 2)
        except Exception:
            dur = 0.0
        meta = {
            "codec": str(vs.get("codec_name", "")),
            "container": str(fmt.get("format_name", "mp4")),
            "duration": dur,
            "width": int(vs.get("width") or 0),
            "height": int(vs.get("height") or 0),
        }
        if meta["width"] <= 0 or meta["height"] <= 0:
            return False, "Recovered video stream has invalid dimensions", meta
    elif shutil.which("ffprobe"):
        return False, (ffp_err or "ffprobe rejected recovered output"), meta

    if decode_video_frame_ffmpeg(out_path, 0.0) is None:
        return False, "Recovered file failed frame decode verification", meta
    return True, "", meta


def recover_video_safe(rel_path: str) -> Dict[str, Any]:
    """Non-destructive FFmpeg recovery: tries container remux first, then safe transcode."""
    clean_rel = str(rel_path or "").replace("\\", "/").strip()
    if not clean_rel or "\x00" in clean_rel or clean_rel.startswith("/") or any(p in (".", "..") for p in clean_rel.split("/")):
        return {"ok": False, "status": "Invalid path", "error": "Invalid or unsafe relative media path"}
    src_root = SOURCE_DIR.resolve()
    src = (src_root / clean_rel).resolve()
    if not src.is_relative_to(src_root):
        return {"ok": False, "status": "Invalid path", "error": "Path escapes library root"}
    if not src.is_file():
        return {"ok": False, "status": "Missing file", "error": "Original file missing"}
    if not shutil.which("ffmpeg"):
        return {"ok": False, "status": "Missing decoder", "error": "FFmpeg not installed"}

    import hashlib
    rec_dir = APP_DIR / "recovered"
    rec_dir.mkdir(parents=True, exist_ok=True)
    slug = hashlib.sha256(clean_rel.encode("utf-8")).hexdigest()[:8]
    out_path = rec_dir / f"{src.stem}_{slug}_recovered.mp4"
    tmp_path = rec_dir / f".{src.stem}_{slug}_recover.tmp.mp4"

    # Attempt 1: Non-destructive stream remux
    tmp_path.unlink(missing_ok=True)
    try:
        r1 = subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-i", str(src), "-c", "copy", "-movflags", "+faststart", str(tmp_path)],
            capture_output=True, text=True, timeout=60,
        )
    except subprocess.TimeoutExpired:
        tmp_path.unlink(missing_ok=True)
        return {"ok": False, "status": "Recovery timed out", "error": "FFmpeg remux timed out"}
    if r1.returncode == 0:
        verified, verr, vmeta = _verify_recovered_video(tmp_path)
        if verified:
            os.replace(tmp_path, out_path)
            _mark_recovered(clean_rel, str(out_path), vmeta)
            return {
                "ok": True,
                "status": "Successfully recovered",
                "original_preserved": True,
                "recovered_path": str(out_path),
                "method": "remux",
                "meta": vmeta,
            }

    # Attempt 2: Safe error-tolerant transcode
    tmp_path.unlink(missing_ok=True)
    try:
        r2 = subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error", "-err_detect", "ignore_err", "-i", str(src),
                "-c:v", "libx264", "-preset", "fast", "-crf", "20", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-movflags", "+faststart", str(tmp_path),
            ],
            capture_output=True, text=True, timeout=120,
        )
    except subprocess.TimeoutExpired:
        tmp_path.unlink(missing_ok=True)
        return {"ok": False, "status": "Recovery timed out", "error": "FFmpeg transcode timed out"}
    if r2.returncode == 0:
        verified, verr2, vmeta = _verify_recovered_video(tmp_path)
        if verified:
            os.replace(tmp_path, out_path)
            _mark_recovered(clean_rel, str(out_path), vmeta)
            return {
                "ok": True,
                "status": "Successfully recovered",
                "original_preserved": True,
                "recovered_path": str(out_path),
                "method": "transcode",
                "meta": vmeta,
            }
        err_msg = verr2
    else:
        err_msg = (r2.stderr or r1.stderr or "FFmpeg recovery failed").strip()

    tmp_path.unlink(missing_ok=True)
    return {
        "ok": False,
        "status": "Confirmed corruption",
        "original_preserved": True,
        "error": err_msg[:300] or "Irrecoverable video stream",
    }


def _mark_recovered(rel_path: str, recovered_path: str, vmeta: Optional[Dict[str, Any]] = None) -> None:
    now_iso = datetime.datetime.now().isoformat(timespec="seconds")
    meta = vmeta or {}
    with get_db() as conn:
        cur = conn.execute(
            "UPDATE media_health SET status='Successfully recovered', recovered_path=?, checked_at=?, "
            "ffmpeg_ok=1, error_detail='' WHERE path=?",
            (recovered_path, now_iso, rel_path),
        )
        if cur.rowcount == 0:
            conn.execute(
                "INSERT OR REPLACE INTO media_health"
                "(path, media_kind, status, codec, container, duration, width, height, rotation, "
                "opencv_ok, ffmpeg_ok, error_detail, recovered_path, checked_at) "
                "VALUES(?, 'video', 'Successfully recovered', ?, ?, ?, ?, ?, 0, 0, 1, '', ?, ?)",
                (
                    rel_path,
                    str(meta.get("codec", "")),
                    str(meta.get("container", "mp4")),
                    float(meta.get("duration", 0.0)),
                    int(meta.get("width", 0)),
                    int(meta.get("height", 0)),
                    recovered_path,
                    now_iso,
                ),
            )


def get_media_health_summary() -> Dict[str, Any]:
    with get_db(readonly=True) as conn:
        rows = conn.execute(
            "SELECT status, COUNT(*) FROM media_health GROUP BY status"
        ).fetchall()
        pending_unr = conn.execute(
            "SELECT COUNT(DISTINCT path) FROM person_scan_results WHERE match_status='unreadable' "
            "AND NOT EXISTS (SELECT 1 FROM media_health mh WHERE mh.path = person_scan_results.path)"
        ).fetchone()[0]
    counts = {r[0]: int(r[1]) for r in rows}
    return {
        "total_checked": sum(counts.values()),
        "healthy": counts.get("Healthy", 0),
        "unsupported": counts.get("Unsupported codec", 0) + counts.get("Unsupported container", 0) + counts.get("Missing decoder", 0),
        "corrupted": counts.get("Confirmed corruption", 0) + counts.get("Incomplete file", 0),
        "recoverable": counts.get("Successfully recovered", 0),
        "missing": counts.get("Missing file", 0),
        "pending_checks": int(pending_unr or 0),
        "by_status": counts,
    }


def map_health_status(raw_status: Optional[str]) -> str:
    """Normalize media_health.status strings to frontend MediaItem.healthStatus tokens."""
    if not raw_status:
        return "unchecked"
    low = raw_status.strip().lower()
    if low == "healthy":
        return "ok"
    if low == "successfully recovered":
        return "recovered"
    if low == "missing file":
        return "missing"
    if low in ("unsupported codec", "unsupported container", "missing decoder", "encrypted media"):
        return "unsupported"
    if low in ("confirmed corruption", "incomplete file", "suspected corruption", "damaged metadata"):
        return "corrupted"
    if low in ("permission denied", "temporary processing failure"):
        return "unreadable"
    return "unchecked"


_SCAN_LOCK = threading.Lock()
_SCAN_CANCEL = threading.Event()
_SCAN_STATE: Dict[str, Any] = {
    "running": False,
    "cancelling": False,
    "scope": "unchecked",
    "scanned": 0,
    "total": 0,
    "current_file": "",
    "healthy": 0,
    "corrupted": 0,
    "missing": 0,
    "unsupported": 0,
    "failed": 0,
    "started_at": None,
    "finished_at": None,
    "cancelled": False,
    "last_error": "",
}


def get_media_health_scan_state(issue_offset: int = 0) -> Dict[str, Any]:
    with _SCAN_LOCK:
        state = dict(_SCAN_STATE)
    summary = get_media_health_summary()
    with get_db(readonly=True) as conn:
        counts = dict(conn.execute(
            "SELECT mh.status, COUNT(*) FROM media_health mh JOIN media m ON m.path=mh.path "
            "WHERE m.hidden=0 AND m.trash_date IS NULL GROUP BY mh.status"
        ).fetchall())
        active_total = int(
            conn.execute("SELECT COUNT(*) FROM media WHERE hidden=0 AND trash_date IS NULL").fetchone()[0]
        )
        issue_rows = conn.execute(
            "SELECT mh.path, mh.media_kind, mh.status, mh.codec, mh.container, mh.duration, "
            "mh.width, mh.height, mh.opencv_ok, mh.ffmpeg_ok, mh.error_detail, mh.recovered_path, mh.checked_at "
            "FROM media_health mh JOIN media m ON m.path=mh.path "
            "WHERE m.hidden=0 AND m.trash_date IS NULL "
            "AND mh.status NOT IN ('Healthy', 'Successfully recovered') "
            "ORDER BY mh.checked_at DESC, mh.path LIMIT 500 OFFSET ?",
            (max(0, int(issue_offset)),),
        ).fetchall()
    keys = ("path", "media_kind", "status", "codec", "container", "duration", "width", "height",
            "opencv_ok", "ffmpeg_ok", "error_detail", "recovered_path", "checked_at")
    rows = [dict(zip(keys, row)) for row in issue_rows]
    summary.update({
        "total_checked": sum(counts.values()),
        "healthy": counts.get("Healthy", 0),
        "recoverable": counts.get("Successfully recovered", 0),
        "unsupported": sum(counts.get(s, 0) for s in ("Unsupported codec", "Unsupported container", "Missing decoder")),
        "corrupted": sum(counts.get(s, 0) for s in ("Confirmed corruption", "Incomplete file")),
        "missing": counts.get("Missing file", 0),
        "by_status": counts,
    })
    summary["issues"] = summary["total_checked"] - summary["healthy"] - summary["recoverable"]
    summary["active_total"] = active_total
    summary["unchecked"] = max(0, active_total - summary["total_checked"])
    return {"scan": state, "summary": summary, "rows": rows}


def cancel_media_health_scan() -> Dict[str, Any]:
    with _SCAN_LOCK:
        if not _SCAN_STATE["running"]:
            return {"ok": True, "cancelled": False, "running": False}
        _SCAN_CANCEL.set()
        _SCAN_STATE["cancelling"] = True
        return {"ok": True, "cancelled": True, "running": True}


def _run_media_health_scan_worker(scope: str, limit: int) -> None:
    batch: List[Dict[str, Any]] = []
    try:
        # A zero limit means the complete active library; explicit limits remain bounded.
        sql_limit = min(limit, 50000) if limit > 0 else -1
        with get_db(readonly=True) as conn:
            if scope == "all":
                targets = conn.execute(
                    "SELECT path, COALESCE(kind, 'photo') FROM media WHERE hidden=0 AND trash_date IS NULL LIMIT ?",
                    (sql_limit,),
                ).fetchall()
            else:
                targets = conn.execute(
                    "SELECT m.path, COALESCE(m.kind, 'photo') FROM media m "
                    "WHERE m.hidden=0 AND m.trash_date IS NULL "
                    "AND NOT EXISTS (SELECT 1 FROM media_health mh WHERE mh.path = m.path) "
                    "LIMIT ?",
                    (sql_limit,),
                ).fetchall()

        with _SCAN_LOCK:
            _SCAN_STATE["total"] = len(targets)

        for idx, (rel_path, kind) in enumerate(targets):
            if _SCAN_CANCEL.is_set():
                with _SCAN_LOCK:
                    _SCAN_STATE["cancelled"] = True
                break
            with _SCAN_LOCK:
                _SCAN_STATE["current_file"] = Path(rel_path).name
            try:
                diag = diagnose_media_file(rel_path, kind)
            except Exception as exc:
                now_iso = datetime.datetime.now().isoformat(timespec="seconds")
                diag = {
                    "path": rel_path,
                    "media_kind": kind,
                    "status": "Temporary processing failure",
                    "codec": "",
                    "container": "",
                    "duration": 0.0,
                    "width": 0,
                    "height": 0,
                    "rotation": 0,
                    "opencv_ok": 0,
                    "ffmpeg_ok": 0,
                    "error_detail": str(exc)[:300],
                    "recovered_path": "",
                    "checked_at": now_iso,
                }
            batch.append(diag)
            st = map_health_status(diag["status"])
            with _SCAN_LOCK:
                _SCAN_STATE["scanned"] = idx + 1
                if st == "ok":
                    _SCAN_STATE["healthy"] += 1
                elif st == "corrupted":
                    _SCAN_STATE["corrupted"] += 1
                elif st == "missing":
                    _SCAN_STATE["missing"] += 1
                elif st == "unsupported":
                    _SCAN_STATE["unsupported"] += 1
                else:
                    _SCAN_STATE["failed"] += 1

            # Persist in small batches so progress survives cancellation and bounds memory
            if len(batch) >= 20:
                save_media_health_rows(batch)
                batch.clear()

        if batch:
            save_media_health_rows(batch)
            batch.clear()
    except Exception as exc:
        with _SCAN_LOCK:
            _SCAN_STATE["last_error"] = str(exc)[:300]
    finally:
        with _SCAN_LOCK:
            _SCAN_STATE["running"] = False
            _SCAN_STATE["cancelling"] = False
            _SCAN_STATE["current_file"] = ""
            _SCAN_STATE["finished_at"] = datetime.datetime.now().isoformat(timespec="seconds")


def start_media_health_scan(scope: str = "unchecked", limit: int = 0) -> Dict[str, Any]:
    """Start a cancellable background scan; optional explicit limits are bounded."""
    norm_scope = "all" if scope == "all" else "unchecked"
    with _SCAN_LOCK:
        if _SCAN_STATE["running"]:
            return {"ok": True, "already_running": True, "scan": dict(_SCAN_STATE)}
        _SCAN_CANCEL.clear()
        _SCAN_STATE.update({
            "running": True,
            "cancelling": False,
            "scope": norm_scope,
            "scanned": 0,
            "total": 0,
            "current_file": "",
            "healthy": 0,
            "corrupted": 0,
            "missing": 0,
            "unsupported": 0,
            "failed": 0,
            "started_at": datetime.datetime.now().isoformat(timespec="seconds"),
            "finished_at": None,
            "cancelled": False,
            "last_error": "",
        })
        snap = dict(_SCAN_STATE)
    t = threading.Thread(target=_run_media_health_scan_worker, args=(norm_scope, limit), daemon=True)
    t.start()
    return {"ok": True, "already_running": False, "scan": snap}


def get_media_health_rows(status_filter: str = "all", limit: int = 500) -> List[Dict[str, Any]]:
    with get_db(readonly=True) as conn:
        if status_filter == "all":
            rows = conn.execute(
                "SELECT path, media_kind, status, codec, container, duration, width, height, "
                "opencv_ok, ffmpeg_ok, error_detail, recovered_path, checked_at "
                "FROM media_health ORDER BY checked_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT path, media_kind, status, codec, container, duration, width, height, "
                "opencv_ok, ffmpeg_ok, error_detail, recovered_path, checked_at "
                "FROM media_health WHERE status = ? ORDER BY checked_at DESC LIMIT ?",
                (status_filter, limit),
            ).fetchall()
    keys = [
        "path", "media_kind", "status", "codec", "container", "duration",
        "width", "height", "opencv_ok", "ffmpeg_ok", "error_detail", "recovered_path", "checked_at",
    ]
    return [dict(zip(keys, r)) for r in rows]
