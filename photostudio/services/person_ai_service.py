"""Person-Specific Persistent Incremental AI Face Learning & Smart Library Scanning."""
from __future__ import annotations

import datetime
import json
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import cv2
import numpy as np

from ..ai.face_engine import (
    DetectedFace,
    get_face_engine,
    score_face_against_references,
    select_active_references,
)
from ..core import config as _cfg
from ..core.config import (
    AI_FACE_DIR,
    AI_FACE_EMBEDDINGS_DIR,
    AI_FACE_REPORTS_V3_DIR,
    AI_FACE_REVIEW_DIR,
    AI_MODEL_VERSION,
    FACE_SORTED_DIR,
    PHOTO_EXTS,
    SOURCE_DIR,
    Settings,
    VIDEO_EXTS,
    is_drive_mounted,
)
from ..core.database import get_db, get_person_id
from ..core.media import copy_to_face_sorted


def ensure_ai_face_dirs() -> None:
    if _cfg.is_drive_mounted():
        for d in (
            _cfg.AI_FACE_DIR,
            _cfg.AI_FACE_EMBEDDINGS_DIR,
            _cfg.AI_FACE_REVIEW_DIR,
            _cfg.AI_FACE_REPORTS_V3_DIR,
            _cfg.AI_FACE_DIR / "backups",
        ):
            d.mkdir(parents=True, exist_ok=True)


def _save_face_crop(
    aligned_bgr: Optional[np.ndarray], src_path: Path, face: DetectedFace, out_path: Path
) -> Optional[str]:
    try:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        if out_path.is_file() and out_path.stat().st_size > 0:
            if not src_path.is_file() or out_path.stat().st_mtime_ns >= src_path.stat().st_mtime_ns:
                return str(out_path)
        if aligned_bgr is not None and aligned_bgr.size > 0:
            cv2.imwrite(str(out_path), aligned_bgr, [cv2.IMWRITE_JPEG_QUALITY, 92])
            return str(out_path)
        bgr, _ = get_face_engine().load_bgr_with_exif(src_path, max_dim=1400)
        if bgr is None:
            return None
        ih, iw = bgr.shape[:2]
        x1 = max(0, face.x - int(face.w * 0.2))
        y1 = max(0, face.y - int(face.h * 0.2))
        x2 = min(iw, face.x + face.w + int(face.w * 0.2))
        y2 = min(ih, face.y + face.h + int(face.h * 0.2))
        crop = bgr[y1:y2, x1:x2]
        if crop.size > 0:
            cv2.imwrite(str(out_path), crop, [cv2.IMWRITE_JPEG_QUALITY, 92])
            return str(out_path)
    except Exception:
        pass
    return None


def _get_or_init_scan_state(conn, person_name: str, person_id: int) -> int:
    row = conn.execute(
        "SELECT ref_version FROM person_scan_state WHERE person_name = ?",
        (person_name,),
    ).fetchone()
    if row:
        return int(row[0])
    now_iso = datetime.datetime.now().isoformat(timespec="seconds")
    conn.execute(
        "INSERT OR IGNORE INTO person_scan_state(person_name, person_id, ref_version, created_at, updated_at) "
        "VALUES(?, ?, 1, ?, ?)",
        (person_name, person_id, now_iso, now_iso),
    )
    return 1


def _bump_ref_version(conn, person_name: str, person_id: int) -> int:
    cur = _get_or_init_scan_state(conn, person_name, person_id)
    nxt = cur + 1
    now_iso = datetime.datetime.now().isoformat(timespec="seconds")
    conn.execute(
        "UPDATE person_scan_state SET ref_version = ?, updated_at = ? WHERE person_name = ?",
        (nxt, now_iso, person_name),
    )
    return nxt


def _save_person_npy_cache(person_id: int, embeddings: List[np.ndarray]) -> None:
    try:
        ensure_ai_face_dirs()
        npy_path = AI_FACE_EMBEDDINGS_DIR / f"person_{person_id}.npy"
        if embeddings:
            np.save(npy_path, np.vstack(embeddings).astype(np.float32))
        elif npy_path.exists():
            npy_path.unlink(missing_ok=True)
    except Exception:
        pass


def extract_video_face_samples(
    video_path: Path,
    max_frames: int = 8,
    interval_sec: float = 2.0,
    quality_mode: str = "balanced",
    cancel_check: Optional[Callable[[], bool]] = None,
) -> List[Tuple[float, DetectedFace]]:
    """Extract representative frames at adaptive intervals and deduplicate near-identical faces."""
    if quality_mode == "fast":
        max_frames, interval_sec = 5, 2.5
    elif quality_mode == "thorough":
        max_frames, interval_sec = 12, 1.5

    from ..ai.face_engine import get_thread_face_engine
    from .media_health_service import decode_video_frame_ffmpeg
    engine = get_thread_face_engine()
    engine._ensure_models()
    cap = cv2.VideoCapture(str(video_path), cv2.CAP_FFMPEG)
    if not cap.isOpened():
        cap = cv2.VideoCapture(str(video_path))
    use_ffmpeg_fallback = not cap.isOpened()

    samples: List[Tuple[float, DetectedFace]] = []
    kept_embs: List[np.ndarray] = []
    try:
        fps = (cap.get(cv2.CAP_PROP_FPS) or 25.0) if not use_ffmpeg_fallback else 25.0
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0) if not use_ffmpeg_fallback else 0
        duration = (total_frames / fps) if (fps > 0 and total_frames > 0) else 0.0

        if duration > 0:
            step = max(interval_sec, duration / max(1, max_frames))
            timestamps = [min(duration - 0.1, i * step) for i in range(max_frames) if i * step < duration]
        else:
            timestamps = [0.0, 2.0, 4.0]

        for ts in timestamps:
            if cancel_check and cancel_check():
                break
            frame = None
            if not use_ffmpeg_fallback:
                cap.set(cv2.CAP_PROP_POS_MSEC, max(0.0, ts) * 1000.0)
                ok, frame = cap.read()
                if not ok or frame is None:
                    frame = decode_video_frame_ffmpeg(video_path, ts)
            else:
                frame = decode_video_frame_ffmpeg(video_path, ts)
            if frame is None:
                continue
            # Cheap blank/uniform frame rejection before running YuNet
            if float(frame[::8, ::8].std()) < 8.0:
                continue
            h, w = frame.shape[:2]
            scale = min(1.0, 1200.0 / max(1, max(h, w)))
            if scale < 1.0:
                frame = cv2.resize(frame, (max(1, int(w * scale)), max(1, int(h * scale))), interpolation=cv2.INTER_AREA)
            faces = engine.detect_and_embed_bgr(frame, inv_scale=(1.0 / scale if scale > 0 else 1.0))
            for f in faces:
                if not f.quality_ok or f.embedding is None:
                    continue
                # Deduplicate nearly identical tracking frames (cosine >= 0.92)
                if kept_embs and float(np.max(np.vstack(kept_embs) @ f.embedding)) >= 0.92:
                    continue
                kept_embs.append(f.embedding)
                samples.append((round(ts, 2), f))
    finally:
        cap.release()
    return samples


def get_person_reference_media_items(person_name: str) -> List[Dict[str, Any]]:
    """Return deduplicated reference media dicts for a person.

    Deduplicates sorted copies in Face_Sorted/<person_name> against originals in person_media/media
    by (filename_lower, file_size) and rel_path so identical files are never processed twice.
    """
    items: List[Dict[str, Any]] = []
    seen_abs = set()
    seen_name_size = set()
    seen_stem_size = set()

    with get_db(readonly=True) as conn:
        rows = conn.execute(
            "SELECT m.id, m.path, m.kind, COALESCE(m.stamp, 0), COALESCE(m.size, 0) "
            "FROM person_media pm JOIN media m ON pm.path = m.path "
            "WHERE pm.name = ? AND m.hidden = 0 ORDER BY m.date DESC",
            (person_name,),
        ).fetchall()
        for mid, rel_path, kind, m_stamp, m_size in rows:
            full = SOURCE_DIR / rel_path
            if full.is_file():
                sfull = str(full)
                if sfull in seen_abs:
                    continue
                seen_abs.add(sfull)
                sz = int(m_size or 0)
                if sz <= 0:
                    try:
                        sz = int(full.stat().st_size)
                    except OSError:
                        sz = 0
                seen_name_size.add((full.name.lower(), sz))
                seen_stem_size.add((full.stem.lower(), sz))
                items.append({
                    "kind": "video" if kind == "video" else "photo",
                    "path": full,
                    "rel_path": rel_path,
                    "media_id": int(mid or 0),
                    "db_stamp": int(m_stamp or 0),
                    "db_size": sz,
                })

        # Add any Face_Sorted files not already represented in person_media
        for sub, kind, exts in (
            ("Photos", "photo", PHOTO_EXTS),
            ("Videos", "video", VIDEO_EXTS),
        ):
            d = FACE_SORTED_DIR / person_name / sub
            if not d.is_dir():
                continue
            for p in sorted(d.iterdir()):
                if not p.is_file() or p.suffix.lower() not in exts:
                    continue
                sp = str(p)
                if sp in seen_abs:
                    continue
                try:
                    st = p.stat()
                    sz = int(st.st_size)
                except OSError:
                    continue
                base_stem = p.stem.rsplit("_", 1)[0].lower() if "_" in p.stem else p.stem.lower()
                if (p.name.lower(), sz) in seen_name_size or (base_stem, sz) in seen_stem_size or (p.stem.lower(), sz) in seen_stem_size:
                    continue
                seen_abs.add(sp)
                seen_name_size.add((p.name.lower(), sz))
                seen_stem_size.add((p.stem.lower(), sz))
                # Try matching an existing media row by size & basename for global cache sharing
                m_row = conn.execute(
                    "SELECT id, path, COALESCE(stamp, 0) FROM media WHERE size = ? AND path LIKE ? LIMIT 1",
                    (sz, f"%/{p.name}"),
                ).fetchone()
                if not m_row:
                    m_row = conn.execute(
                        "SELECT id, path, COALESCE(stamp, 0) FROM media WHERE size = ? AND path = ? LIMIT 1",
                        (sz, p.name),
                    ).fetchone()
                items.append({
                    "kind": kind,
                    "path": p,
                    "rel_path": m_row[1] if m_row else f"Face_Sorted/{person_name}/{sub}/{p.name}",
                    "media_id": int(m_row[0]) if m_row else 0,
                    "db_stamp": int(m_row[2]) if m_row else int(st.st_mtime_ns),
                    "db_size": sz,
                })
    return items


def get_person_reference_media(person_name: str) -> Tuple[List[Path], List[Path]]:
    """Return deduplicated (photo_paths, video_paths) for a person."""
    items = get_person_reference_media_items(person_name)
    photos = [it["path"] for it in items if it["kind"] == "photo"]
    videos = [it["path"] for it in items if it["kind"] == "video"]
    return photos, videos


def get_person_reference_photos(person_name: str) -> List[Path]:
    photos, _ = get_person_reference_media(person_name)
    return photos


def _batched_load_global_cache(conn, cache_keys: List[str]) -> Dict[str, List[Dict[str, Any]]]:
    """Load cached face_embeddings rows for many paths in bounded SQLite chunks."""
    out: Dict[str, List[Dict[str, Any]]] = {}
    unique_keys = [k for k in dict.fromkeys(cache_keys) if k]
    for i in range(0, len(unique_keys), 400):
        chunk = unique_keys[i:i + 400]
        ph = ",".join("?" * len(chunk))
        rows = conn.execute(
            f"SELECT path, face_idx, x, y, w, h, det_score, quality_ok, embedding, crop_path, "
            f"COALESCE(stamp, 0), COALESCE(file_size, 0), COALESCE(model_version, ''), "
            f"COALESCE(quality_score, 0.7), COALESCE(orientation, 'front'), COALESCE(video_timestamp, 0.0), "
            f"landmarks_json "
            f"FROM face_embeddings WHERE path IN ({ph}) ORDER BY path, face_idx",
            chunk,
        ).fetchall()
        for r in rows:
            emb = np.frombuffer(r[8], dtype=np.float32) if r[8] else None
            if emb is not None and len(emb) != 128:
                emb = None
            out.setdefault(r[0], []).append({
                "face_idx": int(r[1] or 0),
                "x": int(r[2] or 0), "y": int(r[3] or 0),
                "w": int(r[4] or 0), "h": int(r[5] or 0),
                "det_score": float(r[6] or 0.0),
                "quality_ok": bool(r[7]),
                "embedding": emb,
                "crop_path": r[9],
                "stamp": int(r[10] or 0),
                "file_size": int(r[11] or 0),
                "model_version": str(r[12] or ""),
                "quality_score": float(r[13] or 0.7),
                "orientation": str(r[14] or "front"),
                "video_timestamp": float(r[15] or 0.0),
                "landmarks": json.loads(r[16]) if r[16] else [],
            })
    return out


def build_person_references(
    person_name: str,
    progress_callback: Optional[Callable[[int, int, str], None]] = None,
    cancel_check: Optional[Callable[[], bool]] = None,
    mode: str = "quick_update",
    detail_callback: Optional[Callable[[Dict[str, Any]], None]] = None,
    pause_check: Optional[Callable[[], bool]] = None,
    video_quality: str = "balanced",
) -> Dict[str, Any]:
    """Incrementally build/update SFace references for a person with global cache reuse & 2-worker pool.

    Modes:
    - 'quick_update' / 'create_missing': Reuses unchanged person_profile_files + person_face_refs and
      global face_embeddings cache. Unchanged media incurs ZERO face detection/extraction.
    - 'rebuild': Forces fresh face detection/extraction for this person while preserving rejections.
    """
    import concurrent.futures
    from ..ai.face_engine import get_thread_face_engine

    t_start = time.perf_counter()
    ensure_ai_face_dirs()

    def _emit_detail(stage: str, total_files: int, total_photos: int, total_videos: int,
                     prev_proc: int, cache_reused: int, new_req: int,
                     completed: int, newly_gen: int, failed: int, cur_name: str = ""):
        elapsed = max(0.001, time.perf_counter() - t_start)
        processed_now = max(0, completed - prev_proc)
        speed = completed / elapsed if elapsed > 0.05 else 0.0
        rem = max(0, total_files - completed)
        eta = (rem / (processed_now / elapsed)) if (processed_now >= 2 and elapsed > 0.2) else None
        if progress_callback:
            progress_callback(completed, max(1, total_files), cur_name or stage)
        if detail_callback:
            detail_callback({
                "person_name": person_name,
                "stage": stage,
                "total_files": total_files,
                "total_photos": total_photos,
                "total_videos": total_videos,
                "previously_processed": prev_proc,
                "cache_reused": cache_reused,
                "new_required": new_req,
                "current_file_num": completed,
                "completed_files": completed,
                "remaining_files": rem,
                "newly_generated": newly_gen,
                "failed_files": failed,
                "speed_fps": round(speed, 2),
                "elapsed_sec": round(elapsed, 2),
                "eta_sec": round(eta, 1) if eta is not None else None,
                "current_filename": cur_name,
            })

    with get_db() as conn:
        person_id = get_person_id(conn, person_name)
        if person_id is None:
            raise ValueError(f"Unknown person: {person_name}")
        ref_version = _get_or_init_scan_state(conn, person_name, person_id)
        if mode == "rebuild":
            conn.execute("DELETE FROM person_profile_files WHERE person_name = ?", (person_name,))
            conn.execute("DELETE FROM person_face_refs WHERE person_name = ?", (person_name,))
        existing_fp: Dict[str, Tuple[int, int, str]] = {}
        for r in conn.execute(
            "SELECT source_path, stamp, file_size, model_version FROM person_face_refs WHERE person_name = ?",
            (person_name,),
        ).fetchall():
            existing_fp[r[0]] = (int(r[1] or 0), int(r[2] or 0), str(r[3] or ""))
        profile_files_fp: Dict[str, Tuple[int, int, str, str]] = {}
        for r in conn.execute(
            "SELECT source_path, stamp, file_size, model_version, status FROM person_profile_files WHERE person_name = ?",
            (person_name,),
        ).fetchall():
            profile_files_fp[r[0]] = (int(r[1] or 0), int(r[2] or 0), str(r[3] or ""), str(r[4] or ""))
        _vrows = conn.execute(
            "SELECT embedding FROM person_face_refs WHERE person_name=? AND status='verified'",
            (person_name,),
        ).fetchall()
        _verified_vecs = [np.frombuffer(r[0], dtype=np.float32) for r in _vrows if r[0] and len(r[0]) == 512]
        _verified_mat = np.vstack(_verified_vecs) if len(_verified_vecs) >= 3 else None
        existing_verified_refs = len(_verified_vecs)

    items = get_person_reference_media_items(person_name)
    total_photos = sum(1 for it in items if it["kind"] == "photo")
    total_videos = sum(1 for it in items if it["kind"] == "video")
    total_files = len(items)

    _emit_detail("Checking Fingerprint & Global Cache", total_files, total_photos, total_videos, 0, 0, 0, 0, 0, 0)

    # Batch-check global face_embeddings cache for all candidate rel_paths + source_paths
    all_cache_keys = []
    for it in items:
        all_cache_keys.append(it["rel_path"])
        all_cache_keys.append(str(it["path"]))
    with get_db(readonly=True) as conn:
        global_cache = _batched_load_global_cache(conn, all_cache_keys) if mode != "rebuild" else {}

    unchanged_items = []
    cache_hit_items = []
    miss_items = []

    for it in items:
        mpath: Path = it["path"]
        src_key = str(mpath)
        rel_key = it["rel_path"]
        try:
            st = mpath.stat()
            cur_stamp, cur_size = int(st.st_mtime_ns), int(st.st_size)
        except OSError:
            continue
        it["cur_stamp"] = cur_stamp
        it["cur_size"] = cur_size

        if mode != "rebuild":
            pf = profile_files_fp.get(src_key) or profile_files_fp.get(rel_key)
            if pf is not None and pf[0] == cur_stamp and pf[1] == cur_size and pf[2] == AI_MODEL_VERSION and pf[3] not in ("error", "unreadable", "failed"):
                unchanged_items.append(it)
                continue
            rf = existing_fp.get(src_key) or existing_fp.get(rel_key)
            if rf is not None and (
                (rf[0] == cur_stamp and rf[1] == cur_size and rf[2] == AI_MODEL_VERSION)
                or (rf[0] == 0 and rf[2] in ("", None))
            ):
                unchanged_items.append(it)
                continue

            # Check global face_embeddings cache (shared across all 58 people & sorted copies)
            cached_faces = global_cache.get(rel_key) or global_cache.get(src_key)
            if cached_faces:
                c0 = cached_faces[0]
                fp_ok = (c0["stamp"] == cur_stamp and c0["file_size"] == cur_size and c0["model_version"] == AI_MODEL_VERSION)
                legacy_ok = (c0["stamp"] == 0 and c0["model_version"] == "")
                if fp_ok or legacy_ok:
                    it["cached_faces"] = cached_faces
                    cache_hit_items.append(it)
                    continue

        miss_items.append(it)

    skipped_unchanged = len(unchanged_items)
    cache_reused = 0
    added_count = 0
    newly_generated = 0
    failed_files = 0
    completed = skipped_unchanged
    ambiguous_ref_photos: List[Dict[str, Any]] = []
    now_iso = datetime.datetime.now().isoformat(timespec="seconds")

    _emit_detail(
        "Reusing Cached Embeddings", total_files, total_photos, total_videos,
        skipped_unchanged, 0, len(miss_items), completed, 0, 0,
    )

    # Record legacy unchanged items into person_profile_files in one batch so future checks are O(1)
    pending_pf_rows = []
    pending_ref_rows = []
    pending_fe_rows = []

    for it in unchanged_items:
        src_key = str(it["path"])
        if src_key not in profile_files_fp:
            pending_pf_rows.append((
                person_name, src_key, it["media_id"], it["kind"],
                it["cur_stamp"], it["cur_size"], AI_MODEL_VERSION, 1, "verified", now_iso,
            ))

    def _flush_batches(conn):
        nonlocal ref_version
        if pending_fe_rows:
            paths_del = list({r[1] for r in pending_fe_rows})
            for p_del in paths_del:
                conn.execute("DELETE FROM face_embeddings WHERE path = ?", (p_del,))
            conn.executemany(
                "INSERT OR REPLACE INTO face_embeddings"
                "(media_id, path, face_idx, x, y, w, h, det_score, quality_ok, embedding, crop_path, "
                "stamp, file_size, landmarks_json, quality_score, orientation, video_timestamp, model_version) "
                "VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                pending_fe_rows,
            )
            pending_fe_rows.clear()
        if pending_ref_rows:
            conn.executemany(
                "INSERT OR REPLACE INTO person_face_refs"
                "(person_id, person_name, source_path, face_idx, embedding, status, ref_version, "
                "stamp, file_size, x, y, w, h, landmarks_json, quality_score, orientation, video_timestamp, model_version, updated_at) "
                "VALUES(?, ?, ?, ?, ?, 'verified', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [(r[0], r[1], r[2], r[3], r[4], ref_version, *r[5:]) for r in pending_ref_rows],
            )
            ref_version = _bump_ref_version(conn, person_name, person_id)
            pending_ref_rows.clear()
        if pending_pf_rows:
            conn.executemany(
                "INSERT OR REPLACE INTO person_profile_files"
                "(person_name, source_path, media_id, media_kind, stamp, file_size, model_version, face_count, status, updated_at) "
                "VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                pending_pf_rows,
            )
            pending_pf_rows.clear()

    # Process global cache hits (ZERO face detection / embedding extraction)
    for it in cache_hit_items:
        if cancel_check and cancel_check():
            break
        while pause_check and pause_check():
            if cancel_check and cancel_check():
                break
            time.sleep(0.1)

        src_key = str(it["path"])
        usable = [
            f for f in it["cached_faces"]
            if f.get("quality_ok") and f.get("embedding") is not None
        ]
        if len(usable) == 1:
            f = usable[0]
            # Contamination guard during quick_update: if person already has >=3 verified refs,
            # reject solo faces that strongly diverge from the verified centroid.
            allow_provisional = True
            if _verified_mat is not None and existing_verified_refs >= 3 and f.get("embedding") is not None:
                _sims = _verified_mat @ f["embedding"]
                if float(np.max(_sims)) < 0.40:
                    allow_provisional = False
            if allow_provisional:
                pending_ref_rows.append((
                    person_id, person_name, src_key, f["face_idx"], f["embedding"].tobytes(),
                    it["cur_stamp"], it["cur_size"], f["x"], f["y"], f["w"], f["h"],
                    json.dumps(f.get("landmarks", [])), f["quality_score"], f["orientation"],
                    f["video_timestamp"], AI_MODEL_VERSION, now_iso,
                ))
                pending_pf_rows.append((
                    person_name, src_key, it["media_id"], it["kind"],
                    it["cur_stamp"], it["cur_size"], AI_MODEL_VERSION, 1, "verified", now_iso,
                ))
                added_count += 1
            else:
                pending_pf_rows.append((
                    person_name, src_key, it["media_id"], it["kind"],
                    it["cur_stamp"], it["cur_size"], AI_MODEL_VERSION, 1, "ambiguous_pending", now_iso,
                ))
        elif len(usable) > 1:
            face_choices = []
            for ci, f in enumerate(usable):
                crop_path = f.get("crop_path")
                if not crop_path or not Path(crop_path).is_file():
                    crop_out = AI_FACE_REVIEW_DIR / f"ref_{person_id}_{abs(hash(src_key)) % 10**8}_f{ci}.jpg"
                    df_tmp = DetectedFace(
                        face_idx=f["face_idx"], x=f["x"], y=f["y"], w=f["w"], h=f["h"],
                        det_score=f["det_score"], landmarks=f.get("landmarks", []),
                        quality_ok=True, quality_reason="ok", quality_score=f["quality_score"],
                        orientation=f["orientation"], embedding=f["embedding"],
                    )
                    crop_path = _save_face_crop(None, it["path"], df_tmp, crop_out)
                face_choices.append({
                    "face_idx": ci if it["kind"] == "video" else f["face_idx"],
                    "crop_path": crop_path,
                    "embedding": f["embedding"],
                    "box": (f["x"], f["y"], f["w"], f["h"]),
                    "landmarks": f.get("landmarks", []),
                    "quality_score": f["quality_score"],
                    "orientation": f["orientation"],
                    "video_timestamp": f["video_timestamp"],
                })
            pending_pf_rows.append((
                person_name, src_key, it["media_id"], it["kind"],
                it["cur_stamp"], it["cur_size"], AI_MODEL_VERSION, len(usable), "ambiguous_pending", now_iso,
            ))
            ambiguous_ref_photos.append({
                "source_path": src_key, "filename": it["path"].name, "media_kind": it["kind"],
                "stamp": it["cur_stamp"], "file_size": it["cur_size"],
                "faces": face_choices, "preselected": set(),
                "photo_num": completed + 1, "total_photos": total_files,
            })
        else:
            pending_pf_rows.append((
                person_name, src_key, it["media_id"], it["kind"],
                it["cur_stamp"], it["cur_size"], AI_MODEL_VERSION, 0, "no_usable_faces", now_iso,
            ))

        cache_reused += 1
        completed += 1
        _emit_detail(
            "Reusing Global Cache", total_files, total_photos, total_videos,
            skipped_unchanged, cache_reused, len(miss_items),
            completed, newly_generated, failed_files, it["path"].name,
        )

    if pending_pf_rows or pending_ref_rows:
        with get_db() as conn:
            _flush_batches(conn)

    # Process true cache misses with bounded 2-worker pool (benchmarked fastest on i3-10100)
    if miss_items and not (cancel_check and cancel_check()):
        def _extract_worker(it: Dict[str, Any]) -> Tuple[Dict[str, Any], List[Tuple[float, DetectedFace]], Optional[str]]:
            if cancel_check and cancel_check():
                return it, [], "cancelled"
            while pause_check and pause_check():
                if cancel_check and cancel_check():
                    return it, [], "cancelled"
                time.sleep(0.1)
            try:
                eng = get_thread_face_engine()
                eng._ensure_models()
                if it["kind"] == "video":
                    extracted = extract_video_face_samples(
                        it["path"], quality_mode=video_quality, cancel_check=cancel_check
                    )
                else:
                    faces = eng.detect_and_embed(it["path"])
                    extracted = [(0.0, f) for f in faces]
                return it, extracted, None
            except Exception as exc:
                return it, [], str(exc)

        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(_extract_worker, it) for it in miss_items]
            for fut in concurrent.futures.as_completed(futures):
                if cancel_check and cancel_check():
                    break
                it, extracted, err = fut.result()
                mpath = it["path"]
                src_key = str(mpath)
                rel_key = it["rel_path"]
                completed += 1

                if err == "cancelled":
                    continue
                if err is not None:
                    failed_files += 1
                    pending_pf_rows.append((
                        person_name, src_key, it["media_id"], it["kind"],
                        it["cur_stamp"], it["cur_size"], AI_MODEL_VERSION, 0, "failed", now_iso,
                    ))
                else:
                    # Save ALL extracted faces into global face_embeddings cache (including 0-face sentinel)
                    if not extracted:
                        pending_fe_rows.append((
                            it["media_id"], rel_key, -1, 0, 0, 0, 0, 0.0,
                            0, b"", None,
                            it["cur_stamp"], it["cur_size"], "[]",
                            0.0, "front", 0.0, AI_MODEL_VERSION,
                        ))
                    for pos_idx, (ts, f) in enumerate(extracted):
                        f_idx = pos_idx if it["kind"] == "video" else f.face_idx
                        crop_out = AI_FACE_REVIEW_DIR / f"m{it['media_id']}_f{f_idx}.jpg"
                        crop_path = _save_face_crop(f.aligned_bgr, mpath, f, crop_out) if f.quality_ok else None
                        emb_blob = f.embedding.tobytes() if f.embedding is not None else b""
                        pending_fe_rows.append((
                            it["media_id"], rel_key, f_idx, f.x, f.y, f.w, f.h, f.det_score,
                            1 if f.quality_ok else 0, emb_blob, crop_path,
                            it["cur_stamp"], it["cur_size"], json.dumps(f.landmarks),
                            f.quality_score, f.orientation, ts, AI_MODEL_VERSION,
                        ))

                    usable = [(ts, f) for ts, f in extracted if f.quality_ok and f.embedding is not None]
                    newly_generated += len(usable)
                    if len(usable) == 1:
                        ts, f = usable[0]
                        is_contaminated = (
                            _verified_mat is not None
                            and float(np.max(_verified_mat @ f.embedding)) < 0.42
                        )
                        if is_contaminated:
                            pending_pf_rows.append((
                                person_name, src_key, it["media_id"], it["kind"],
                                it["cur_stamp"], it["cur_size"], AI_MODEL_VERSION, 1, "needs_verification", now_iso,
                            ))
                        else:
                            pending_ref_rows.append((
                                person_id, person_name, src_key, f.face_idx, f.embedding.tobytes(),
                                it["cur_stamp"], it["cur_size"], f.x, f.y, f.w, f.h,
                                json.dumps(f.landmarks), f.quality_score, f.orientation, ts, AI_MODEL_VERSION, now_iso,
                            ))
                            pending_pf_rows.append((
                                person_name, src_key, it["media_id"], it["kind"],
                                it["cur_stamp"], it["cur_size"], AI_MODEL_VERSION, 1, "verified", now_iso,
                            ))
                            added_count += 1
                    elif len(usable) > 1:
                        face_choices = []
                        for ci, (ts, f) in enumerate(usable):
                            crop_out = AI_FACE_REVIEW_DIR / f"ref_{person_id}_{abs(hash(src_key)) % 10**8}_f{ci}.jpg"
                            crop_path = _save_face_crop(f.aligned_bgr, mpath, f, crop_out)
                            face_choices.append({
                                "face_idx": ci if it["kind"] == "video" else f.face_idx,
                                "crop_path": crop_path,
                                "embedding": f.embedding,
                                "box": (f.x, f.y, f.w, f.h),
                                "landmarks": f.landmarks,
                                "quality_score": f.quality_score,
                                "orientation": f.orientation,
                                "video_timestamp": ts,
                            })
                        pending_pf_rows.append((
                            person_name, src_key, it["media_id"], it["kind"],
                            it["cur_stamp"], it["cur_size"], AI_MODEL_VERSION, len(usable), "ambiguous_pending", now_iso,
                        ))
                        ambiguous_ref_photos.append({
                            "source_path": src_key, "filename": mpath.name, "media_kind": it["kind"],
                            "stamp": it["cur_stamp"], "file_size": it["cur_size"],
                            "faces": face_choices, "preselected": set(),
                            "photo_num": completed, "total_photos": total_files,
                        })
                    else:
                        pending_pf_rows.append((
                            person_name, src_key, it["media_id"], it["kind"],
                            it["cur_stamp"], it["cur_size"], AI_MODEL_VERSION, 0, "no_usable_faces", now_iso,
                        ))

                if len(pending_pf_rows) >= 15:
                    with get_db() as conn:
                        _flush_batches(conn)

                _emit_detail(
                    "Extracting Faces (2 Workers)", total_files, total_photos, total_videos,
                    skipped_unchanged, cache_reused, len(miss_items),
                    completed, newly_generated, failed_files, mpath.name,
                )

    if pending_fe_rows or pending_ref_rows or pending_pf_rows:
        with get_db() as conn:
            _flush_batches(conn)

    with get_db(readonly=True) as conn:
        verified_rows = conn.execute(
            "SELECT embedding FROM person_face_refs WHERE person_name = ? AND status = 'verified'",
            (person_name,),
        ).fetchall()
        prov_count = conn.execute(
            "SELECT COUNT(*) FROM person_face_refs WHERE person_name = ? AND status = 'provisional'",
            (person_name,),
        ).fetchone()[0]
        cur_ver = _get_or_init_scan_state(conn, person_name, person_id)

    embs = [np.frombuffer(r[0], dtype=np.float32) for r in verified_rows if r[0]]
    _save_person_npy_cache(person_id, embs)
    _emit_detail(
        "Completed", total_files, total_photos, total_videos,
        skipped_unchanged, cache_reused, len(miss_items),
        completed, newly_generated, failed_files,
    )

    return {
        "person_id": person_id,
        "person_name": person_name,
        "verified_photos": total_photos,
        "verified_videos": total_videos,
        "usable_refs": len(embs),
        "provisional_refs": prov_count,
        "added_now": added_count,
        "skipped_unchanged": skipped_unchanged,
        "cache_reused": cache_reused,
        "newly_generated": newly_generated,
        "failed_files": failed_files,
        "unchanged_reprocessed": 0,
        "ambiguous_ref_photos": ambiguous_ref_photos,
        "ref_version": cur_ver,
        "elapsed_sec": round(time.perf_counter() - t_start, 3),
    }


def select_reference_face(person_name: str, source_path: str, face_idx: int, embedding: np.ndarray) -> int:
    return select_reference_faces(
        person_name, source_path, [{"face_idx": face_idx, "embedding": embedding}]
    )


def select_reference_faces(
    person_name: str,
    source_path: str,
    selected: List[Any],
    replace_existing: bool = True,
) -> int:
    """Save one or more user-selected faces (from photo, collage, or video) as verified refs."""
    p = Path(source_path)
    cur_stamp, cur_size = (int(p.stat().st_mtime_ns), int(p.stat().st_size)) if p.is_file() else (0, 0)
    now_iso = datetime.datetime.now().isoformat(timespec="seconds")

    with get_db() as conn:
        person_id = get_person_id(conn, person_name)
        if person_id is None:
            raise ValueError(f"Unknown person: {person_name}")
        ref_ver = _bump_ref_version(conn, person_name, person_id)
        if replace_existing:
            conn.execute(
                "DELETE FROM person_face_refs WHERE person_name = ? AND source_path = ?",
                (person_name, source_path),
            )
        for item in selected:
            if isinstance(item, dict):
                fidx = int(item["face_idx"])
                emb = item["embedding"]
                box = item.get("box", (0, 0, 0, 0))
                lm = json.dumps(item.get("landmarks", []))
                qs = float(item.get("quality_score", 0.8))
                ori = str(item.get("orientation", "front"))
                ts = float(item.get("video_timestamp", 0.0))
            else:
                fidx, emb = int(item[0]), item[1]
                box, lm, qs, ori, ts = (0, 0, 0, 0), "[]", 0.8, "front", 0.0
            conn.execute(
                "INSERT OR REPLACE INTO person_face_refs"
                "(person_id, person_name, source_path, face_idx, embedding, status, ref_version, "
                "stamp, file_size, x, y, w, h, landmarks_json, quality_score, orientation, video_timestamp, "
                "model_version, updated_at, face_uid, provenance, quarantined) "
                "VALUES(?, ?, ?, ?, ?, 'verified', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'manual_selection', 0)",
                (
                    person_id, person_name, source_path, fidx, emb.astype(np.float32).tobytes(), ref_ver,
                    cur_stamp, cur_size, box[0], box[1], box[2], box[3], lm, qs, ori, ts,
                    AI_MODEL_VERSION, now_iso, f"{p.name}#f{fidx}",
                ),
            )
        conn.execute(
            "INSERT OR REPLACE INTO person_profile_files"
            "(person_name, source_path, media_id, media_kind, stamp, file_size, model_version, face_count, status, updated_at) "
            "VALUES(?, ?, 0, 'photo', ?, ?, ?, ?, 'verified', ?)",
            (person_name, source_path, cur_stamp, cur_size, AI_MODEL_VERSION, len(selected), now_iso),
        )
        rows = conn.execute(
            "SELECT embedding FROM person_face_refs WHERE person_name = ? AND status = 'verified'",
            (person_name,),
        ).fetchall()
    _save_person_npy_cache(person_id, [np.frombuffer(r[0], dtype=np.float32) for r in rows if r[0]])
    return ref_ver


def _load_target_and_competing_refs(person_name: str) -> Tuple[int, int, np.ndarray, Dict[str, np.ndarray]]:
    """Load active diverse verified references for target person and all other known people."""
    with get_db() as conn:
        person_id = get_person_id(conn, person_name)
        if person_id is None:
            raise ValueError(f"Unknown person: {person_name}")
        ref_version = _get_or_init_scan_state(conn, person_name, person_id)
        rows = conn.execute(
            "SELECT person_name, embedding, COALESCE(quality_score, 0.7), COALESCE(orientation, 'front') "
            "FROM person_face_refs WHERE status = 'verified'"
        ).fetchall()

    t_embs, t_quals, t_oris = [], [], []
    comp_map: Dict[str, List[np.ndarray]] = {}
    for p_name, blob, q, ori in rows:
        if not blob:
            continue
        vec = np.frombuffer(blob, dtype=np.float32)
        if len(vec) != 128:
            continue
        if p_name == person_name:
            t_embs.append(vec)
            t_quals.append(float(q or 0.7))
            t_oris.append(str(ori or "front"))
        else:
            comp_map.setdefault(p_name, []).append(vec)

    target_mat = select_active_references(t_embs, t_quals, t_oris, max_active=120)
    competing_mats = {k: np.vstack(v[:60]) for k, v in comp_map.items() if v}
    return person_id, ref_version, target_mat, competing_mats


def _get_or_compute_media_faces_unlocked(
    media_id: int, rel_path: str, kind: str, cur_stamp: int, cur_size: int, force_reextract: bool = False
) -> Tuple[List[Dict[str, Any]], bool]:
    """Check global cache read-only, extract outside DB lock, then commit briefly."""
    if not force_reextract:
        with get_db(readonly=True) as conn:
            cached = conn.execute(
                "SELECT face_idx, x, y, w, h, det_score, quality_ok, embedding, crop_path, "
                "COALESCE(stamp, 0), COALESCE(file_size, 0), COALESCE(model_version, ''), "
                "COALESCE(quality_score, 0.7), COALESCE(orientation, 'front'), COALESCE(video_timestamp, 0.0) "
                "FROM face_embeddings WHERE path = ? ORDER BY face_idx",
                (rel_path,),
            ).fetchall()

        if cached:
            c_stamp, c_size, c_ver = int(cached[0][9]), int(cached[0][10]), str(cached[0][11])
            if (c_stamp == cur_stamp and c_size == cur_size and c_ver == AI_MODEL_VERSION) or (c_stamp == 0 and c_ver == ""):
                return [
                    {
                        "face_idx": r[0], "x": r[1], "y": r[2], "w": r[3], "h": r[4],
                        "det_score": r[5], "quality_ok": bool(r[6]),
                        "embedding": np.frombuffer(r[7], dtype=np.float32) if r[7] else None,
                        "crop_path": r[8],
                        "quality_score": float(r[12]),
                        "orientation": str(r[13]),
                        "video_timestamp": float(r[14]),
                    }
                    for r in cached
                ], True

    # Skip confirmed-corrupted media without repeated decoding attempts
    with get_db(readonly=True) as conn:
        mh_row = conn.execute(
            "SELECT status FROM media_health WHERE path = ? LIMIT 1", (rel_path,)
        ).fetchone()
    if mh_row and mh_row[0] == "Confirmed corruption":
        return [], True

    # Extract completely outside any SQLite write lock
    src_path = SOURCE_DIR / rel_path
    from ..ai.face_engine import get_thread_face_engine
    engine = get_thread_face_engine()
    if kind == "video":
        samples = extract_video_face_samples(
            src_path, quality_mode="thorough" if force_reextract else "balanced"
        )
        extracted = [(ts, f) for ts, f in samples]
    else:
        faces = engine.detect_and_embed(src_path, fallback_tiling=True)
        extracted = [(0.0, f) for f in faces]

    rows_to_insert = []
    out = []
    for idx_pos, (ts, f) in enumerate(extracted):
        f_idx = idx_pos if kind == "video" else f.face_idx
        crop_out = AI_FACE_REVIEW_DIR / f"m{media_id}_f{f_idx}.jpg"
        crop_path = _save_face_crop(f.aligned_bgr, src_path, f, crop_out) if f.quality_ok else None
        emb_blob = f.embedding.tobytes() if f.embedding is not None else b""
        rows_to_insert.append((
            media_id, rel_path, f_idx, f.x, f.y, f.w, f.h, f.det_score,
            1 if f.quality_ok else 0, emb_blob, crop_path,
            cur_stamp, cur_size, json.dumps(f.landmarks), f.quality_score, f.orientation, ts, AI_MODEL_VERSION,
        ))
        out.append({
            "face_idx": f_idx, "x": f.x, "y": f.y, "w": f.w, "h": f.h,
            "det_score": f.det_score, "quality_ok": f.quality_ok,
            "embedding": f.embedding, "crop_path": crop_path,
            "quality_score": f.quality_score, "orientation": f.orientation, "video_timestamp": ts,
        })

    if not rows_to_insert:
        rows_to_insert.append((
            media_id, rel_path, -1, 0, 0, 0, 0, 0.0,
            0, b"", None, cur_stamp, cur_size, "[]", 0.0, "front", 0.0, AI_MODEL_VERSION,
        ))

    with get_db() as conn:
        conn.execute("DELETE FROM face_embeddings WHERE path = ?", (rel_path,))
        conn.executemany(
            "INSERT OR REPLACE INTO face_embeddings"
            "(media_id, path, face_idx, x, y, w, h, det_score, quality_ok, embedding, crop_path, "
            "stamp, file_size, landmarks_json, quality_score, orientation, video_timestamp, model_version) "
            "VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            rows_to_insert,
        )
        conn.execute("UPDATE media SET faces = ? WHERE path = ?", (len(out), rel_path))
    return out, False


def scan_library_for_person(
    person_name: str,
    mode: str = "new",  # "new" (smart incremental) | "unprocessed" | "all" (full rescan)
    progress_callback: Optional[Callable[[Dict[str, Any]], None]] = None,
    cancel_check: Optional[Callable[[], bool]] = None,
    pause_check: Optional[Callable[[], bool]] = None,
    scope_cfg: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Smart incremental library scan with 90%+ auto-assign, 70-89% review, <70% no-match."""
    ensure_ai_face_dirs()
    get_face_engine()._ensure_models()

    person_id, ref_version, target_mat, competing_mats = _load_target_and_competing_refs(person_name)
    if len(target_mat) == 0:
        raise RuntimeError(
            f"No usable verified reference faces found for '{person_name}'. "
            "Please add or verify at least 1 clear reference photo/video first."
        )

    effective_mode = str((scope_cfg or {}).get("scan_mode") or mode or "new")
    scoped_rows: Optional[List[Tuple[int, str, str, int, int]]] = None
    if scope_cfg:
        from .review_and_scope_service import resolve_scan_scope_paths
        scoped_rows = resolve_scan_scope_paths(scope_cfg, person_name=person_name)

    with get_db(readonly=True) as conn:
        photos_cnt, videos_cnt = [len(x) for x in get_person_reference_media(person_name)]
        if scoped_rows is not None:
            assigned_set = {
                r[0]
                for r in conn.execute("SELECT path FROM person_media WHERE name = ?", (person_name,)).fetchall()
            }
            rejected_set = {
                r[0]
                for r in conn.execute("SELECT path FROM person_rejections WHERE person_name = ?", (person_name,)).fetchall()
            }
            all_eligible = [
                r for r in scoped_rows if r[1] not in assigned_set and r[1] not in rejected_set
            ]
        else:
            all_eligible = conn.execute(
                """
                SELECT m.id, m.path, m.kind, COALESCE(m.stamp, 0), COALESCE(m.size, 0)
                FROM media m
                WHERE m.hidden = 0
                  AND NOT EXISTS (SELECT 1 FROM person_media pm WHERE pm.path = m.path AND pm.name = ?)
                  AND NOT EXISTS (SELECT 1 FROM person_rejections pr WHERE pr.path = m.path AND pr.person_name = ?)
                ORDER BY m.date DESC
                """,
                (person_name, person_name),
            ).fetchall()

        if effective_mode == "new":
            already_scanned = {
                r[0]
                for r in conn.execute(
                    "SELECT path FROM person_scan_results WHERE person_name = ? AND ref_version >= ?",
                    (person_name, ref_version),
                ).fetchall()
            }
            scan_queue = [r for r in all_eligible if r[1] not in already_scanned]
        elif effective_mode == "unprocessed":
            already_any = {
                r[0]
                for r in conn.execute(
                    "SELECT path FROM person_scan_results WHERE person_name = ?",
                    (person_name,),
                ).fetchall()
            }
            scan_queue = [r for r in all_eligible if r[1] not in already_any]
        else:
            scan_queue = list(all_eligible)

        rejected_count = conn.execute(
            "SELECT COUNT(*) FROM person_rejections WHERE person_name = ?",
            (person_name,),
        ).fetchone()[0]

    total_eligible = len(all_eligible)
    total_to_scan = len(scan_queue)
    t_start = time.time()

    scanned = 0
    auto_assigned = 0
    pending_review = 0
    unreadable = 0
    reused_cached = 0
    newly_extracted = 0
    errors: List[str] = []
    now_iso = datetime.datetime.now().isoformat(timespec="seconds")

    for media_id, rel_path, mkind, cur_stamp, cur_size in scan_queue:
        if cancel_check and cancel_check():
            break
        while pause_check and pause_check():
            time.sleep(0.15)
            if cancel_check and cancel_check():
                break
        if cancel_check and cancel_check():
            break

        src_path = SOURCE_DIR / rel_path
        if not src_path.is_file():
            unreadable += 1
            scanned += 1
            continue

        try:
            faces, from_cache = _get_or_compute_media_faces_unlocked(
                media_id, rel_path, mkind, cur_stamp, cur_size
            )
            if from_cache:
                reused_cached += 1
            else:
                newly_extracted += 1
        except Exception as e:
            unreadable += 1
            scanned += 1
            errors.append(f"{rel_path}: {e}")
            with get_db() as conn:
                conn.execute(
                    "INSERT OR REPLACE INTO person_scan_results"
                    "(person_name, path, ref_version, match_status, confidence, face_idx, media_kind) "
                    "VALUES(?, ?, ?, 'unreadable', 0.0, 0, ?)",
                    (person_name, rel_path, ref_version, mkind),
                )
            continue

        best_conf = 0.0
        best_face: Optional[Dict[str, Any]] = None
        for f in faces:
            if not f["quality_ok"] or f["embedding"] is None or len(f["embedding"]) != 128:
                continue
            conf, _, _, _, _ = score_face_against_references(
                f["embedding"], target_mat, competing_mats,
                profile=Settings.load().recognition_profile,
            )
            if conf > best_conf:
                best_conf = conf
                best_face = f

        with get_db() as conn:
            if best_face is not None and best_conf >= 0.90:
                copy_to_face_sorted(src_path, person_name)
                conn.execute(
                    "INSERT OR IGNORE INTO person_media(path, name) VALUES(?, ?)",
                    (rel_path, person_name),
                )
                conn.execute(
                    "INSERT OR IGNORE INTO person_face_refs"
                    "(person_id, person_name, source_path, face_idx, embedding, status, ref_version, "
                    "media_id, stamp, file_size, x, y, w, h, quality_score, orientation, video_timestamp, match_score, model_version, updated_at) "
                    "VALUES(?, ?, ?, ?, ?, 'provisional', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        person_id, person_name, str(src_path), best_face["face_idx"],
                        best_face["embedding"].tobytes(), ref_version,
                        media_id, cur_stamp, cur_size, best_face["x"], best_face["y"], best_face["w"], best_face["h"],
                        best_face.get("quality_score", 0.7), best_face.get("orientation", "front"),
                        best_face.get("video_timestamp", 0.0), best_conf, AI_MODEL_VERSION, now_iso,
                    ),
                )
                conn.execute(
                    "INSERT OR REPLACE INTO person_scan_results"
                    "(person_name, path, ref_version, match_status, confidence, face_idx, x, y, w, h, crop_path, media_kind, video_timestamp, orientation) "
                    "VALUES(?, ?, ?, 'auto_assigned', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        person_name, rel_path, ref_version, best_conf, best_face["face_idx"],
                        best_face["x"], best_face["y"], best_face["w"], best_face["h"],
                        best_face["crop_path"], mkind, best_face.get("video_timestamp", 0.0),
                        best_face.get("orientation", "front"),
                    ),
                )
                auto_assigned += 1
            elif best_face is not None and best_conf >= 0.70:
                conn.execute(
                    "INSERT OR REPLACE INTO person_scan_results"
                    "(person_name, path, ref_version, match_status, confidence, face_idx, x, y, w, h, crop_path, media_kind, video_timestamp, orientation) "
                    "VALUES(?, ?, ?, 'pending_review', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        person_name, rel_path, ref_version, best_conf, best_face["face_idx"],
                        best_face["x"], best_face["y"], best_face["w"], best_face["h"],
                        best_face["crop_path"], mkind, best_face.get("video_timestamp", 0.0),
                        best_face.get("orientation", "front"),
                    ),
                )
                pending_review += 1
            else:
                conn.execute(
                    "INSERT OR REPLACE INTO person_scan_results"
                    "(person_name, path, ref_version, match_status, confidence, face_idx, media_kind) "
                    "VALUES(?, ?, ?, 'no_match', ?, 0, ?)",
                    (person_name, rel_path, ref_version, best_conf, mkind),
                )

        scanned += 1
        elapsed = time.time() - t_start
        rate = scanned / elapsed if elapsed > 0.1 else 0.0
        remaining = total_to_scan - scanned
        eta = (remaining / rate) if rate > 0.01 else 0.0

        if progress_callback and (scanned % 3 == 0 or scanned == total_to_scan):
            progress_callback({
                "person_name": person_name,
                "verified_photos": photos_cnt,
                "verified_videos": videos_cnt,
                "usable_refs": len(target_mat),
                "total_eligible": total_eligible,
                "total_to_scan": total_to_scan,
                "scanned": scanned,
                "remaining": remaining,
                "auto_assigned": auto_assigned,
                "pending_review": pending_review,
                "rejected": rejected_count,
                "unreadable": unreadable,
                "reused_cached": reused_cached,
                "newly_extracted": newly_extracted,
                "elapsed_sec": elapsed,
                "eta_sec": eta,
                "current_file": rel_path,
            })

    elapsed = time.time() - t_start
    summary = {
        "person_name": person_name,
        "verified_photos": photos_cnt,
        "verified_videos": videos_cnt,
        "usable_refs": len(target_mat),
        "total_eligible": total_eligible,
        "total_to_scan": total_to_scan,
        "scanned": scanned,
        "remaining": total_to_scan - scanned,
        "auto_assigned": auto_assigned,
        "pending_review": pending_review,
        "rejected": rejected_count,
        "unreadable": unreadable,
        "reused_cached": reused_cached,
        "newly_extracted": newly_extracted,
        "elapsed_sec": elapsed,
        "cancelled": bool(cancel_check and cancel_check()),
        "errors": errors,
    }
    with get_db() as conn:
        conn.execute(
            "UPDATE person_scan_state SET last_scan_at = ?, last_scan_stats_json = ?, updated_at = ? "
            "WHERE person_name = ?",
            (
                datetime.datetime.now().isoformat(timespec="seconds"),
                json.dumps({k: v for k, v in summary.items() if k != "errors"}),
                datetime.datetime.now().isoformat(timespec="seconds"),
                person_name,
            ),
        )
    return summary


def confirm_candidate(person_name: str, rel_path: str, face_idx: int = 0) -> int:
    res = bulk_confirm_candidates(person_name, [(rel_path, face_idx)])
    if res["failed"] > 0 and res["errors"]:
        raise IOError(res["errors"][0])
    with get_db(readonly=True) as conn:
        r = conn.execute("SELECT ref_version FROM person_scan_state WHERE person_name=?", (person_name,)).fetchone()
        return int(r[0]) if r else 1


def reject_candidate(person_name: str, rel_path: str) -> None:
    bulk_reject_candidates(person_name, [rel_path])


def _notify_review_changed(person_name: str) -> None:
    try:
        from . import task_scheduler_service as tss
        if tss._scheduler is not None:
            tss._scheduler.notify_review_changed(person_name)
    except Exception:
        pass


def get_unreadable_media_report(person_name: str, limit: int = 500) -> List[Dict[str, Any]]:
    """Return unreadable media entries for a person without deleting any source files."""
    with get_db(readonly=True) as conn:
        rows = conn.execute(
            "SELECT path, COALESCE(media_kind, 'photo'), COALESCE(updated_at, '') "
            "FROM person_scan_results WHERE person_name = ? AND match_status = 'unreadable' "
            "ORDER BY updated_at DESC LIMIT ?",
            (person_name, limit),
        ).fetchall()
    out = []
    for rel_path, kind, updated_at in rows:
        full = SOURCE_DIR / rel_path
        out.append({
            "rel_path": rel_path,
            "full_path": str(full),
            "exists": full.is_file(),
            "media_kind": kind,
            "updated_at": updated_at,
            "reason": "File missing on disk" if not full.is_file() else "Corrupt or unsupported media format",
        })
    return out


def remove_person_assignment(person_name: str, rel_path: str) -> None:
    src_path = str(SOURCE_DIR / rel_path)
    with get_db() as conn:
        person_id = get_person_id(conn, person_name)
        conn.execute("DELETE FROM person_media WHERE name = ? AND path = ?", (person_name, rel_path))
        conn.execute("DELETE FROM person_face_refs WHERE person_name = ? AND source_path = ?", (person_name, src_path))
        conn.execute("DELETE FROM person_scan_results WHERE person_name = ? AND path = ?", (person_name, rel_path))
        if person_id is not None:
            _bump_ref_version(conn, person_name, person_id)
            rows = conn.execute(
                "SELECT embedding FROM person_face_refs WHERE person_name = ? AND status = 'verified'",
                (person_name,),
            ).fetchall()
            _save_person_npy_cache(person_id, [np.frombuffer(r[0], dtype=np.float32) for r in rows if r[0]])
    _notify_review_changed(person_name)


def _conf_filter_sql(conf_filter: str) -> str:
    if conf_filter == "80_89":
        return "AND r.confidence >= 0.80 AND r.confidence < 0.90"
    if conf_filter == "70_79":
        return "AND r.confidence >= 0.70 AND r.confidence < 0.80"
    return "AND r.confidence >= 0.70 AND r.confidence < 0.90"


def get_person_dashboard_stats(person_name: str) -> Dict[str, Any]:
    """Return accurate, DB-backed dashboard & AI profile statistics for `person_name`."""
    photos, videos = get_person_reference_media(person_name)
    with get_db(readonly=True) as conn:
        person_id = get_person_id(conn, person_name)
        usable_refs = conn.execute(
            "SELECT COUNT(*) FROM person_face_refs WHERE person_name = ? AND status = 'verified'",
            (person_name,),
        ).fetchone()[0]
        prov_refs = conn.execute(
            "SELECT COUNT(*) FROM person_face_refs WHERE person_name = ? AND status = 'provisional'",
            (person_name,),
        ).fetchone()[0]
        ori_rows = conn.execute(
            "SELECT COALESCE(orientation, 'front'), COUNT(*) FROM person_face_refs "
            "WHERE person_name = ? AND status = 'verified' GROUP BY COALESCE(orientation, 'front')",
            (person_name,),
        ).fetchall()
        orientation_cov = {str(o): int(c) for o, c in ori_rows}

        total_eligible = conn.execute(
            "SELECT COUNT(*) FROM media m WHERE m.hidden=0 "
            "AND NOT EXISTS (SELECT 1 FROM person_media pm WHERE pm.path=m.path AND pm.name=?) "
            "AND NOT EXISTS (SELECT 1 FROM person_rejections pr WHERE pr.path=m.path AND pr.person_name=?)",
            (person_name, person_name),
        ).fetchone()[0]
        auto_cnt = conn.execute(
            "SELECT COUNT(*) FROM person_scan_results WHERE person_name=? AND match_status='auto_assigned'",
            (person_name,),
        ).fetchone()[0]
        confirmed_cnt = conn.execute(
            "SELECT COUNT(*) FROM person_scan_results WHERE person_name=? AND match_status='confirmed'",
            (person_name,),
        ).fetchone()[0]
        rej_cnt = conn.execute(
            "SELECT COUNT(*) FROM person_rejections WHERE person_name=?",
            (person_name,),
        ).fetchone()[0]
        total_pending = conn.execute(
            "SELECT COUNT(*) FROM person_scan_results WHERE person_name=? AND match_status='pending_review' "
            "AND confidence >= 0.70 AND confidence < 0.90",
            (person_name,),
        ).fetchone()[0]
        p_80_89 = conn.execute(
            "SELECT COUNT(*) FROM person_scan_results WHERE person_name=? AND match_status='pending_review' "
            "AND confidence >= 0.80 AND confidence < 0.90",
            (person_name,),
        ).fetchone()[0]
        p_70_79 = conn.execute(
            "SELECT COUNT(*) FROM person_scan_results WHERE person_name=? AND match_status='pending_review' "
            "AND confidence >= 0.70 AND confidence < 0.80",
            (person_name,),
        ).fetchone()[0]
        cached_media = conn.execute("SELECT COUNT(DISTINCT path) FROM face_embeddings").fetchone()[0]
        total_detected_faces = conn.execute("SELECT COUNT(*) FROM face_embeddings").fetchone()[0]
        scanned_for_person = conn.execute(
            "SELECT COUNT(*) FROM person_scan_results WHERE person_name=?",
            (person_name,),
        ).fetchone()[0]

        st_row = conn.execute(
            "SELECT ref_version, last_scan_at, updated_at, last_scan_stats_json "
            "FROM person_scan_state WHERE person_name=?",
            (person_name,),
        ).fetchone()
        ref_ver = int(st_row[0]) if st_row and st_row[0] else 1
        last_scan_at = st_row[1] if st_row else None
        updated_at = st_row[2] if st_row else None
        last_stats = json.loads(st_row[3]) if st_row and st_row[3] else {}

    return {
        "person_id": person_id,
        "person_name": person_name,
        "verified_photos": len(photos),
        "verified_videos": len(videos),
        "usable_refs": usable_refs,
        "provisional_refs": prov_refs,
        "orientation_coverage": orientation_cov,
        "total_eligible": total_eligible,
        "remaining_unprocessed": max(0, total_eligible - scanned_for_person),
        "auto_assigned": auto_cnt,
        "confirmed": confirmed_cnt,
        "rejected": rej_cnt,
        "reviewed": confirmed_cnt + rej_cnt,
        "total_pending": total_pending,
        "pending_80_89": p_80_89,
        "pending_70_79": p_70_79,
        "cached_media": cached_media,
        "total_detected_faces": total_detected_faces,
        "ref_version": ref_ver,
        "last_scan_at": last_scan_at,
        "updated_at": updated_at,
        "last_scan_stats": last_stats,
        "model_version": AI_MODEL_VERSION,
        "ref_photos": photos,
    }


def get_pending_candidates_page(
    person_name: str,
    conf_filter: str = "all",
    limit: int = 100,
    offset: int = 0,
) -> List[Dict[str, Any]]:
    """Fetch paginated 70-89% pending review candidates, highest-scoring first."""
    filt_sql = _conf_filter_sql(conf_filter)
    with get_db(readonly=True) as conn:
        rows = conn.execute(
            f"""
            SELECT r.path, r.confidence, r.face_idx, r.crop_path,
                   COALESCE(m.id, 0), COALESCE(m.stamp, 0), COALESCE(m.size, 0),
                   COALESCE(r.media_kind, 'photo'), COALESCE(r.orientation, 'front'),
                   COALESCE(r.video_timestamp, 0.0)
            FROM person_scan_results r
            LEFT JOIN media m ON m.path = r.path
            WHERE r.person_name = ?
              AND r.match_status = 'pending_review'
              AND (m.hidden IS NULL OR m.hidden = 0)
              {filt_sql}
            ORDER BY r.confidence DESC, r.path ASC
            LIMIT ? OFFSET ?
            """,
            (person_name, int(limit), int(offset)),
        ).fetchall()
    return [
        {
            "path": r[0], "confidence": float(r[1] or 0.0), "face_idx": int(r[2] or 0),
            "crop_path": r[3], "media_id": int(r[4] or abs(hash(r[0]))),
            "stamp": int(r[5] or 0), "size": int(r[6] or 0),
            "media_kind": str(r[7]), "orientation": str(r[8]), "video_timestamp": float(r[9]),
        }
        for r in rows
    ]


def get_provisional_references(person_name: str, limit: int = 200) -> List[Dict[str, Any]]:
    with get_db(readonly=True) as conn:
        rows = conn.execute(
            "SELECT id, source_path, face_idx, COALESCE(match_score, 0.9), COALESCE(orientation, 'front'), COALESCE(video_timestamp, 0.0) "
            "FROM person_face_refs WHERE person_name = ? AND status = 'provisional' ORDER BY id DESC LIMIT ?",
            (person_name, int(limit)),
        ).fetchall()
    return [
        {"id": r[0], "source_path": r[1], "face_idx": r[2], "match_score": r[3], "orientation": r[4], "video_timestamp": r[5]}
        for r in rows
    ]


def promote_provisional_references(person_name: str, ref_ids: List[int]) -> int:
    """Promote reviewed provisional automatic matches into trusted verified references."""
    if not ref_ids:
        return 0
    now_iso = datetime.datetime.now().isoformat(timespec="seconds")
    with get_db() as conn:
        person_id = get_person_id(conn, person_name)
        if person_id is None:
            return 0
        ref_ver = _bump_ref_version(conn, person_name, person_id)
        for rid in ref_ids:
            conn.execute(
                "UPDATE person_face_refs SET status = 'verified', ref_version = ?, updated_at = ? "
                "WHERE id = ? AND person_name = ?",
                (ref_ver, now_iso, int(rid), person_name),
            )
        rows = conn.execute(
            "SELECT embedding FROM person_face_refs WHERE person_name = ? AND status = 'verified'",
            (person_name,),
        ).fetchall()
    _save_person_npy_cache(person_id, [np.frombuffer(r[0], dtype=np.float32) for r in rows if r[0]])
    return len(ref_ids)


def backup_person_ai_profile(person_name: str, dest_path: Optional[Path] = None) -> Path:
    """Export a person's complete persistent AI profile (refs, rejections, scan state) to JSON."""
    ensure_ai_face_dirs()
    if dest_path is None:
        ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        dest_path = AI_FACE_DIR / "backups" / f"ai_profile_{person_name}_{ts}.json"
    with get_db(readonly=True) as conn:
        person_id = get_person_id(conn, person_name)
        refs = conn.execute(
            "SELECT source_path, face_idx, embedding, status, ref_version, stamp, file_size, "
            "x, y, w, h, landmarks_json, quality_score, orientation, video_timestamp, match_score, model_version "
            "FROM person_face_refs WHERE person_name = ?",
            (person_name,),
        ).fetchall()
        rejs = [r[0] for r in conn.execute("SELECT path FROM person_rejections WHERE person_name=?", (person_name,)).fetchall()]
        st = conn.execute("SELECT ref_version, last_scan_at, last_scan_stats_json FROM person_scan_state WHERE person_name=?", (person_name,)).fetchone()

    payload = {
        "person_name": person_name,
        "person_id": person_id,
        "model_version": AI_MODEL_VERSION,
        "exported_at": datetime.datetime.now().isoformat(timespec="seconds"),
        "scan_state": {"ref_version": st[0], "last_scan_at": st[1], "stats": st[2]} if st else {},
        "rejections": rejs,
        "references": [
            {
                "source_path": r[0], "face_idx": r[1],
                "embedding_hex": r[2].hex() if r[2] else "",
                "status": r[3], "ref_version": r[4], "stamp": r[5], "file_size": r[6],
                "box": [r[7], r[8], r[9], r[10]], "landmarks_json": r[11],
                "quality_score": r[12], "orientation": r[13], "video_timestamp": r[14],
                "match_score": r[15], "model_version": r[16],
            }
            for r in refs
        ],
    }
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    dest_path.write_text(json.dumps(payload, indent=2))
    return dest_path


def restore_person_ai_profile(backup_path: Path) -> str:
    """Restore a person's AI profile from a JSON backup."""
    data = json.loads(backup_path.read_text())
    person_name = data["person_name"]
    now_iso = datetime.datetime.now().isoformat(timespec="seconds")
    with get_db() as conn:
        conn.execute("INSERT OR IGNORE INTO people(name) VALUES(?)", (person_name,))
        person_id = get_person_id(conn, person_name)
        for p in data.get("rejections", []):
            conn.execute("INSERT OR IGNORE INTO person_rejections(person_name, path) VALUES(?, ?)", (person_name, p))
        for ref in data.get("references", []):
            emb = bytes.fromhex(ref["embedding_hex"]) if ref.get("embedding_hex") else b""
            box = ref.get("box", [0, 0, 0, 0])
            conn.execute(
                "INSERT OR REPLACE INTO person_face_refs"
                "(person_id, person_name, source_path, face_idx, embedding, status, ref_version, "
                "stamp, file_size, x, y, w, h, landmarks_json, quality_score, orientation, video_timestamp, match_score, model_version, updated_at) "
                "VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    person_id, person_name, ref["source_path"], ref["face_idx"], emb, ref.get("status", "verified"),
                    ref.get("ref_version", 1), ref.get("stamp", 0), ref.get("file_size", 0),
                    box[0], box[1], box[2], box[3], ref.get("landmarks_json", "[]"),
                    ref.get("quality_score", 0.7), ref.get("orientation", "front"),
                    ref.get("video_timestamp", 0.0), ref.get("match_score", 1.0),
                    ref.get("model_version", AI_MODEL_VERSION), now_iso,
                ),
            )
        rows = conn.execute(
            "SELECT embedding FROM person_face_refs WHERE person_name = ? AND status = 'verified'",
            (person_name,),
        ).fetchall()
    _save_person_npy_cache(person_id, [np.frombuffer(r[0], dtype=np.float32) for r in rows if r[0]])
    return f"Restored {len(data.get('references', []))} references for {person_name}"


def bulk_confirm_candidates(
    person_name: str,
    items: List[Tuple[str, int]],
    progress_cb: Optional[Callable[[int, int, int, int], None]] = None,
    cancel_check: Optional[Callable[[], bool]] = None,
) -> Dict[str, Any]:
    total = len(items)
    completed = 0
    failed = 0
    succeeded_paths: List[str] = []
    failed_items: List[Tuple[str, int]] = []
    errors: List[str] = []

    if total == 0:
        return {"completed": 0, "failed": 0, "total": 0, "succeeded_paths": [], "failed_items": [], "errors": [], "cancelled": False}

    with get_db(readonly=True) as conn:
        person_id = get_person_id(conn, person_name)
    if person_id is None:
        raise ValueError(f"Unknown person: {person_name}")

    BATCH_SIZE = 20
    pending_db: List[Tuple[str, int, str, int, int]] = []
    now_iso = datetime.datetime.now().isoformat(timespec="seconds")

    def _flush_batch():
        if not pending_db:
            return
        with get_db() as conn:
            ref_ver = _get_or_init_scan_state(conn, person_name, person_id)
            for rel_path, face_idx, src_str, c_stamp, c_size in pending_db:
                conn.execute("INSERT OR IGNORE INTO person_media(path, name) VALUES(?, ?)", (rel_path, person_name))
                conn.execute(
                    "UPDATE person_scan_results SET match_status = 'confirmed' WHERE person_name = ? AND path = ?",
                    (person_name, rel_path),
                )
                emb_row = conn.execute(
                    "SELECT embedding, x, y, w, h, landmarks_json, quality_score, orientation, video_timestamp "
                    "FROM face_embeddings WHERE path = ? AND face_idx = ?",
                    (rel_path, face_idx),
                ).fetchone()
                if emb_row and emb_row[0]:
                    other_owner = conn.execute(
                        "SELECT person_name FROM person_face_refs "
                        "WHERE source_path = ? AND face_idx = ? AND status = 'verified' AND person_name != ?",
                        (src_str, face_idx, person_name),
                    ).fetchone()
                    if not other_owner:
                        conn.execute(
                            "INSERT OR REPLACE INTO person_face_refs"
                            "(person_id, person_name, source_path, face_idx, embedding, status, ref_version, "
                            "stamp, file_size, x, y, w, h, landmarks_json, quality_score, orientation, video_timestamp, "
                            "model_version, updated_at, face_uid, provenance, quarantined) "
                            "VALUES(?, ?, ?, ?, ?, 'verified', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'manual_review_confirm', 0)",
                            (
                                person_id, person_name, src_str, face_idx, emb_row[0], ref_ver,
                                c_stamp, c_size, emb_row[1] or 0, emb_row[2] or 0, emb_row[3] or 0, emb_row[4] or 0,
                                emb_row[5] or "[]", emb_row[6] or 0.7, emb_row[7] or "front", emb_row[8] or 0.0,
                                AI_MODEL_VERSION, now_iso, f"{Path(rel_path).name}#f{face_idx}",
                            ),
                        )
        pending_db.clear()

    for idx, (rel_path, face_idx) in enumerate(items):
        if cancel_check and cancel_check():
            break
        src_path = SOURCE_DIR / rel_path
        try:
            if not src_path.is_file():
                raise FileNotFoundError(f"Missing source: {rel_path}")
            st = src_path.stat()
            copy_to_face_sorted(src_path, person_name)
            pending_db.append((rel_path, int(face_idx), str(src_path), int(st.st_mtime_ns), int(st.st_size)))
            succeeded_paths.append(rel_path)
            if len(pending_db) >= BATCH_SIZE:
                _flush_batch()
        except Exception as e:
            failed += 1
            failed_items.append((rel_path, int(face_idx)))
            errors.append(f"{rel_path}: {e}")

        if progress_cb and ((idx + 1) % 2 == 0 or (idx + 1) == total):
            progress_cb(completed, total - (completed + failed), failed, total)

    _flush_batch()
    if completed > 0:
        with get_db() as conn:
            _bump_ref_version(conn, person_name, person_id)
            rows = conn.execute(
                "SELECT embedding FROM person_face_refs WHERE person_name = ? AND status = 'verified'",
                (person_name,),
            ).fetchall()
        _save_person_npy_cache(person_id, [np.frombuffer(r[0], dtype=np.float32) for r in rows if r[0]])

    if completed > 0:
        _notify_review_changed(person_name)
    return {
        "completed": completed, "failed": failed, "total": total,
        "succeeded_paths": succeeded_paths, "failed_items": failed_items,
        "errors": errors, "cancelled": bool(cancel_check and cancel_check()),
    }


def bulk_reject_candidates(
    person_name: str,
    paths: List[str],
    progress_cb: Optional[Callable[[int, int, int, int], None]] = None,
    cancel_check: Optional[Callable[[], bool]] = None,
) -> Dict[str, Any]:
    total = len(paths)
    completed = 0
    succeeded_paths: List[str] = []
    if total == 0:
        return {"completed": 0, "failed": 0, "total": 0, "succeeded_paths": [], "errors": [], "cancelled": False}

    BATCH_SIZE = 100
    for start in range(0, total, BATCH_SIZE):
        if cancel_check and cancel_check():
            break
        chunk = paths[start:start + BATCH_SIZE]
        with get_db() as conn:
            for rel_path in chunk:
                src_str = str(SOURCE_DIR / rel_path)
                conn.execute("INSERT OR IGNORE INTO person_rejections(person_name, path) VALUES(?, ?)", (person_name, rel_path))
                conn.execute("UPDATE person_scan_results SET match_status = 'rejected' WHERE person_name = ? AND path = ?", (person_name, rel_path))
                conn.execute("DELETE FROM person_face_refs WHERE person_name = ? AND source_path = ? AND status = 'provisional'", (person_name, src_str))
                succeeded_paths.append(rel_path)
                completed += 1
        if progress_cb:
            progress_cb(completed, total - completed, 0, total)

    if completed > 0:
        _notify_review_changed(person_name)
    return {"completed": completed, "failed": 0, "total": total, "succeeded_paths": succeeded_paths, "errors": [], "cancelled": bool(cancel_check and cancel_check())}


def bulk_trash_candidates(
    person_name: str,
    paths: List[str],
    progress_cb: Optional[Callable[[int, int, int, int], None]] = None,
    cancel_check: Optional[Callable[[], bool]] = None,
) -> Dict[str, Any]:
    total = len(paths)
    completed = 0
    succeeded_paths: List[str] = []
    if total == 0:
        return {"completed": 0, "failed": 0, "total": 0, "succeeded_paths": [], "errors": [], "cancelled": False}

    now_iso = datetime.datetime.now().isoformat(timespec="seconds")
    auto_del = (datetime.datetime.now() + datetime.timedelta(days=30)).isoformat(timespec="seconds")
    BATCH_SIZE = 100
    for start in range(0, total, BATCH_SIZE):
        if cancel_check and cancel_check():
            break
        chunk = paths[start:start + BATCH_SIZE]
        with get_db() as conn:
            for rel_path in chunk:
                conn.execute("UPDATE media SET hidden = 1, trash_date = ? WHERE path = ?", (now_iso, rel_path))
                conn.execute("INSERT OR REPLACE INTO trash(path, original_loc, deleted_at, auto_delete) VALUES(?, ?, ?, ?)", (rel_path, str(SOURCE_DIR / rel_path), now_iso, auto_del))
                conn.execute("UPDATE person_scan_results SET match_status = 'rejected' WHERE person_name = ? AND path = ?", (person_name, rel_path))
                succeeded_paths.append(rel_path)
                completed += 1
        if progress_cb:
            progress_cb(completed, total - completed, 0, total)

    if completed > 0:
        _notify_review_changed(person_name)
    return {"completed": completed, "failed": 0, "total": total, "succeeded_paths": succeeded_paths, "errors": [], "cancelled": bool(cancel_check and cancel_check())}


def _normalize_review_status(decision: Any) -> str:
    if isinstance(decision, bool):
        return "confirmed" if decision else "rejected"
    val = str(decision or "").strip().lower()
    if val in ("confirm", "confirmed"):
        return "confirmed"
    if val in ("reject", "rejected"):
        return "rejected"
    if val in ("skip", "skipped"):
        return "skipped"
    raise ValueError("decision must be 'confirmed', 'rejected', or 'skipped'")


def _apply_review_row_in_conn(
    conn,
    *,
    person_name: str,
    rel_path: str,
    target_status: str,
    face_idx: Optional[int],
    review_id: Optional[int],
    now_iso: str,
) -> Tuple[Optional[Dict[str, Any]], bool]:
    """Mutate a single face row safely inside an open write transaction, returning (audit_entry, idempotent)."""
    row = None
    if review_id is not None:
        row = conn.execute(
            "SELECT rowid, person_name, path, COALESCE(face_idx, 0), match_status FROM person_scan_results WHERE rowid = ?",
            (int(review_id),),
        ).fetchone()
        if not row:
            raise ValueError(f"Review item id={review_id} not found")
        person_name = str(row[1])
        rel_path = str(row[2])
        actual_face_idx = int(row[3])
        prev_status = str(row[4])
    elif face_idx is not None:
        row = conn.execute(
            "SELECT rowid, person_name, path, COALESCE(face_idx, 0), match_status "
            "FROM person_scan_results WHERE person_name = ? AND path = ? AND COALESCE(face_idx, 0) = ?",
            (person_name, rel_path, int(face_idx)),
        ).fetchone()
        actual_face_idx = int(face_idx)
        prev_status = str(row[4]) if row else "pending_review"
    else:
        row = conn.execute(
            "SELECT rowid, person_name, path, COALESCE(face_idx, 0), match_status "
            "FROM person_scan_results WHERE person_name = ? AND path = ? ORDER BY confidence DESC, rowid ASC LIMIT 1",
            (person_name, rel_path),
        ).fetchone()
        actual_face_idx = int(row[3]) if row else 0
        prev_status = str(row[4]) if row else "pending_review"

    if row and prev_status == target_status:
        return None, True

    had_pm = bool(
        conn.execute("SELECT 1 FROM person_media WHERE name = ? AND path = ?", (person_name, rel_path)).fetchone()
    )
    had_rej = bool(
        conn.execute("SELECT 1 FROM person_rejections WHERE person_name = ? AND path = ?", (person_name, rel_path)).fetchone()
    )
    row_existed = row is not None
    actual_rowid = int(row[0]) if row else None

    if row_existed:
        conn.execute(
            "UPDATE person_scan_results SET match_status = ?, updated_at = ? WHERE rowid = ?",
            (target_status, now_iso, actual_rowid),
        )
    else:
        cur = conn.execute(
            "INSERT INTO person_scan_results(person_name, path, ref_version, match_status, face_idx, updated_at) "
            "VALUES(?, ?, 1, ?, ?, ?)",
            (person_name, rel_path, target_status, actual_face_idx, now_iso),
        )
        actual_rowid = int(cur.lastrowid) if cur.lastrowid else None

    if target_status == "confirmed":
        # Strict manual-only profile protection: never auto-insert person_face_refs or merge profiles here.
        conn.execute("INSERT OR IGNORE INTO people(name) VALUES(?)", (person_name,))
        conn.execute("INSERT OR IGNORE INTO person_media(path, name) VALUES(?, ?)", (rel_path, person_name))
        conn.execute("DELETE FROM person_rejections WHERE person_name = ? AND path = ?", (person_name, rel_path))
    elif target_status == "rejected":
        other_confirmed = conn.execute(
            "SELECT 1 FROM person_scan_results WHERE person_name = ? AND path = ? AND COALESCE(face_idx, 0) != ? "
            "AND match_status IN ('confirmed', 'auto_assigned') LIMIT 1",
            (person_name, rel_path, actual_face_idx),
        ).fetchone()
        if not other_confirmed:
            conn.execute(
                "INSERT OR IGNORE INTO person_rejections(person_name, path, rejected_at) VALUES(?, ?, ?)",
                (person_name, rel_path, now_iso),
            )
            conn.execute("DELETE FROM person_media WHERE name = ? AND path = ?", (person_name, rel_path))
    # For 'skipped': leave person_media & person_rejections untouched so user can revisit later.

    audit_entry = {
        "review_id": actual_rowid,
        "person_name": person_name,
        "path": rel_path,
        "face_idx": actual_face_idx,
        "prev_status": prev_status,
        "new_status": target_status,
        "had_person_media": had_pm,
        "had_rejection": had_rej,
        "row_existed": row_existed,
    }
    return audit_entry, False


def apply_review_decision(
    person_name: str,
    rel_path: str,
    decision: Any,
    *,
    face_idx: Optional[int] = None,
    review_id: Optional[int] = None,
    record_audit: bool = True,
) -> Dict[str, Any]:
    """Apply a single face-isolated review decision ('confirmed', 'rejected', or 'skipped') with undo audit."""
    import uuid as _uuid
    if review_id is None and (not person_name or not rel_path):
        raise ValueError("review_id or (person_name and path) is required")
    target_status = _normalize_review_status(decision)
    now_iso = datetime.datetime.now().isoformat(timespec="seconds")

    with get_db() as conn:
        entry, idemp = _apply_review_row_in_conn(
            conn,
            person_name=str(person_name or "").strip(),
            rel_path=str(rel_path or "").strip(),
            target_status=target_status,
            face_idx=face_idx,
            review_id=review_id,
            now_iso=now_iso,
        )
        if idemp or entry is None:
            return {
                "ok": True,
                "review_id": review_id,
                "person_name": person_name,
                "path": rel_path,
                "face_idx": int(face_idx or 0),
                "status": target_status,
                "idempotent": True,
            }
        audit_id = None
        if record_audit:
            audit_id = f"rev_{_uuid.uuid4().hex[:10]}"
            conn.execute(
                "INSERT INTO review_audit_log(audit_id, person_name, action_type, affected_count, affected_items_json, undone, created_at) "
                "VALUES(?, ?, ?, 1, ?, 0, ?)",
                (audit_id, entry["person_name"], f"single_{target_status}", json.dumps([entry]), now_iso),
            )
    _notify_review_changed(entry["person_name"])
    return {
        "ok": True,
        "review_id": entry["review_id"],
        "person_name": entry["person_name"],
        "path": entry["path"],
        "face_idx": entry["face_idx"],
        "status": target_status,
        "prev_status": entry["prev_status"],
        "audit_id": audit_id,
        "idempotent": False,
    }


def bulk_apply_review_decisions(
    decision: str,
    *,
    items: Optional[List[Dict[str, Any]]] = None,
    filter_scope: Optional[Dict[str, Any]] = None,
    limit: int = 5000,
) -> Dict[str, Any]:
    """Apply confirm/reject/skip across selected review items or a verified filter scope in one transaction."""
    import uuid as _uuid
    target_status = _normalize_review_status(decision)
    now_iso = datetime.datetime.now().isoformat(timespec="seconds")
    safe_limit = max(1, min(10000, int(limit)))

    audit_entries: List[Dict[str, Any]] = []
    people_touched: set[str] = set()

    with get_db() as conn:
        resolved_targets: List[Tuple[Optional[int], str, str, Optional[int]]] = []
        if items:
            for it in items:
                if not isinstance(it, dict):
                    continue
                rid = int(it["review_id"]) if it.get("review_id") is not None else (int(it["id"]) if it.get("id") is not None else None)
                pname = str(it.get("person_name") or it.get("personName") or "").strip()
                rpath = str(it.get("path") or "").strip()
                fidx = int(it["face_idx"]) if it.get("face_idx") is not None else (int(it["faceIdx"]) if it.get("faceIdx") is not None else None)
                if rid is not None or (pname and rpath):
                    resolved_targets.append((rid, pname, rpath, fidx))
        elif filter_scope:
            person_f = str(filter_scope.get("person") or "").strip()
            status_f = str(filter_scope.get("status") or "pending_review").strip()
            media_kind_f = str(filter_scope.get("media_kind") or "all").strip().lower()
            lo = max(0.0, min(1.0, float(filter_scope.get("min_conf", 0.0))))
            hi = max(lo, min(1.0, float(filter_scope.get("max_conf", 1.0))))
            wheres = ["COALESCE(psr.confidence, 0.75) BETWEEN ? AND ?"]
            params: List[Any] = [lo, hi]
            if status_f and status_f != "all":
                wheres.append("psr.match_status = ?")
                params.append(status_f)
            if person_f and person_f.lower() != "all":
                wheres.append("psr.person_name = ?")
                params.append(person_f)
            if media_kind_f in ("photo", "video"):
                wheres.append("COALESCE(psr.media_kind, m.kind, 'photo') = ?")
                params.append(media_kind_f)
            q_rows = conn.execute(
                f"SELECT psr.rowid, psr.person_name, psr.path, COALESCE(psr.face_idx, 0) "
                f"FROM person_scan_results psr LEFT JOIN media m ON m.path = psr.path "
                f"WHERE {' AND '.join(wheres)} ORDER BY psr.confidence DESC, psr.rowid DESC LIMIT ?",
                params + [safe_limit],
            ).fetchall()
            for r in q_rows:
                resolved_targets.append((int(r[0]), str(r[1]), str(r[2]), int(r[3])))

        if not resolved_targets:
            return {"ok": True, "affected_count": 0, "affected_ids": [], "decision": target_status, "audit_id": None}

        for rid, pname, rpath, fidx in resolved_targets:
            entry, idemp = _apply_review_row_in_conn(
                conn,
                person_name=pname,
                rel_path=rpath,
                target_status=target_status,
                face_idx=fidx,
                review_id=rid,
                now_iso=now_iso,
            )
            if not idemp and entry is not None:
                audit_entries.append(entry)
                people_touched.add(entry["person_name"])

        audit_id: Optional[str] = None
        if audit_entries:
            audit_id = f"rev_{_uuid.uuid4().hex[:10]}"
            label = ",".join(sorted(people_touched)[:5])
            conn.execute(
                "INSERT INTO review_audit_log(audit_id, person_name, action_type, affected_count, affected_items_json, undone, created_at) "
                "VALUES(?, ?, ?, ?, ?, 0, ?)",
                (audit_id, label, f"bulk_{target_status}", len(audit_entries), json.dumps(audit_entries), now_iso),
            )

    for pname in people_touched:
        _notify_review_changed(pname)
    return {
        "ok": True,
        "audit_id": audit_id,
        "decision": target_status,
        "affected_count": len(audit_entries),
        "affected_ids": [e["review_id"] for e in audit_entries if e.get("review_id") is not None],
    }


def prepare_media_reference_faces(rel_path: str) -> List[Dict[str, Any]]:
    """Detect reference candidates for an active photo in an isolated writable workspace."""
    if _cfg.is_safe_preview_mode() or not _cfg.is_isolated_data_dir():
        raise PermissionError("Reference detection requires an isolated writable workspace")
    clean = str(rel_path or "").strip()
    with get_db(readonly=True) as conn:
        row = conn.execute(
            "SELECT COALESCE(m.id, m.rowid), m.kind FROM media m "
            "WHERE m.path=? AND m.hidden=0 AND m.trash_date IS NULL "
            "AND NOT EXISTS (SELECT 1 FROM private_media p WHERE p.path=m.path)",
            (clean,),
        ).fetchone()
    if not row or row[1] != "photo":
        raise ValueError("Select an active library photo")
    source = (SOURCE_DIR / clean).resolve()
    if not source.is_relative_to(SOURCE_DIR.resolve()) or not source.is_file():
        raise ValueError("Photo is unavailable in the library")
    stat = source.stat()
    ensure_ai_face_dirs()
    _get_or_compute_media_faces_unlocked(int(row[0]), clean, "photo", stat.st_mtime_ns, stat.st_size)
    return get_media_detected_faces(clean)


def get_media_detected_faces(rel_path: str) -> List[Dict[str, Any]]:
    """Return cached YuNet detected faces for a single media path for explicit manual ref assignment."""
    clean_path = str(rel_path or "").strip()
    if not clean_path:
        return []
    with get_db(readonly=True) as conn:
        rows = conn.execute(
            "SELECT face_idx, COALESCE(x,0), COALESCE(y,0), COALESCE(w,0), COALESCE(h,0), "
            "COALESCE(quality_score,0.7), COALESCE(orientation,'front'), COALESCE(quality_ok,1) "
            "FROM face_embeddings WHERE path = ? ORDER BY face_idx ASC",
            (clean_path,),
        ).fetchall()
    return [
        {
            "faceIdx": int(r[0]),
            "bbox": {"x": int(r[1]), "y": int(r[2]), "w": int(r[3]), "h": int(r[4])},
            "qualityScore": round(float(r[5]), 3),
            "orientation": str(r[6]),
            "qualityOk": bool(r[7]),
        }
        for r in rows
    ]


def reevaluate_unresolved_candidates_bg(
    person_name: str,
    cancel_check: Optional[Callable[[], bool]] = None,
) -> int:
    """Incrementally re-score cached face embeddings for unresolved items at older ref_version."""
    person_id, ref_version, target_mat, competing_mats = _load_target_and_competing_refs(person_name)
    if len(target_mat) == 0:
        return 0

    with get_db(readonly=True) as conn:
        stale_rows = conn.execute(
            """
            SELECT r.path, fe.face_idx, fe.x, fe.y, fe.w, fe.h, fe.embedding, fe.crop_path,
                   COALESCE(r.media_kind, 'photo'), COALESCE(fe.orientation, 'front'), COALESCE(fe.video_timestamp, 0.0)
            FROM person_scan_results r
            JOIN face_embeddings fe ON fe.path = r.path
            WHERE r.person_name = ?
              AND r.match_status IN ('no_match', 'pending_review')
              AND r.ref_version < ?
              AND fe.quality_ok = 1
              AND NOT EXISTS (SELECT 1 FROM person_rejections pr WHERE pr.person_name = r.person_name AND pr.path = r.path)
            LIMIT 1000
            """,
            (person_name, ref_version),
        ).fetchall()

    if not stale_rows:
        return 0

    best_by_path: Dict[str, tuple] = {}
    for rel_path, fidx, fx, fy, fw, fh, emb_blob, crop_path, mkind, ori, ts in stale_rows:
        if cancel_check and cancel_check():
            return 0
        if not emb_blob:
            continue
        vec = np.frombuffer(emb_blob, dtype=np.float32)
        if len(vec) != 128:
            continue
        conf, _, _, _, _ = score_face_against_references(
            vec, target_mat, competing_mats,
            profile=Settings.load().recognition_profile,
        )
        prev = best_by_path.get(rel_path)
        if prev is None or conf > prev[0]:
            best_by_path[rel_path] = (conf, int(fidx or 0), int(fx or 0), int(fy or 0), int(fw or 0), int(fh or 0), crop_path, mkind, ori, ts)

    updated = 0
    with get_db() as conn:
        for rel_path, (conf, fidx, fx, fy, fw, fh, crop_path, mkind, ori, ts) in best_by_path.items():
            status = "pending_review" if conf >= 0.70 else "no_match"
            conn.execute(
                "INSERT INTO person_scan_results"
                "(person_name, path, ref_version, match_status, confidence, face_idx, x, y, w, h, crop_path, media_kind, orientation, video_timestamp) "
                "VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(person_name, path, face_idx) DO UPDATE SET "
                "ref_version=excluded.ref_version, match_status=excluded.match_status, confidence=excluded.confidence, "
                "face_idx=excluded.face_idx, x=excluded.x, y=excluded.y, w=excluded.w, h=excluded.h, "
                "crop_path=excluded.crop_path, media_kind=excluded.media_kind, orientation=excluded.orientation, "
                "video_timestamp=excluded.video_timestamp "
                "WHERE person_scan_results.match_status NOT IN ('confirmed', 'rejected', 'auto_assigned')",
                (person_name, rel_path, ref_version, status, conf, fidx, fx, fy, fw, fh, crop_path, mkind, ori, ts),
            )
            updated += 1
    return updated


def _find_sorted_copies(src_path: Path, person_name: str) -> List[Path]:
    """Locate sorted copy/copies for `src_path` inside Face_Sorted/<person_name>/Photos|Videos."""
    from ..core.media import file_digest
    ext = src_path.suffix.lower()
    subfolder = "Photos" if ext in PHOTO_EXTS else "Videos"
    dest_dir = FACE_SORTED_DIR / person_name / subfolder
    if not dest_dir.is_dir():
        return []
    matches: List[Path] = []
    try:
        src_hash = file_digest(src_path)
        exact = dest_dir / f"{src_path.stem}_{src_hash[:16]}{src_path.suffix}"
        if exact.is_file():
            matches.append(exact)
            return matches
    except Exception:
        pass
    # Fallback: check stem-prefixed or exact filename in person's folder if hash matches
    for cand in dest_dir.glob(f"{src_path.stem}_*{src_path.suffix}"):
        if cand.is_file():
            matches.append(cand)
    legacy = dest_dir / src_path.name
    if legacy.is_file() and legacy not in matches:
        matches.append(legacy)
    return matches


def bulk_remove_person_assignments(
    person_name: str,
    rel_paths: List[str],
    mark_incorrect_ai: bool = False,
    progress_cb: Optional[Callable[[int, int, int, int], None]] = None,
    cancel_check: Optional[Callable[[], bool]] = None,
) -> Dict[str, Any]:
    """Safely remove selected media from `person_name` without touching originals or other people.

    - Verifies original exists before removing sorted copy in Face_Sorted/<person_name>.
    - If original cannot be verified, preserves the sorted copy and records a warning.
    - Removes associated embeddings from person_face_refs incrementally (never rebuilds all refs).
    - Preserves global face_embeddings cache for matching other people.
    - If mark_incorrect_ai=True, records rejection for this person & matched face only.
    - Returns undo_records so Undo can restore everything.
    """
    total = len(rel_paths)
    completed = 0
    failed = 0
    succeeded_paths: List[str] = []
    preserved_missing_originals: List[str] = []
    errors: List[str] = []
    undo_records: List[Dict[str, Any]] = []

    if total == 0:
        return {
            "person_name": person_name, "completed": 0, "failed": 0, "total": 0,
            "succeeded_paths": [], "preserved_missing_originals": [], "errors": [],
            "undo_records": [], "cancelled": False,
        }

    with get_db(readonly=True) as conn:
        person_id = get_person_id(conn, person_name)

    BATCH_SIZE = 50
    for start in range(0, total, BATCH_SIZE):
        if cancel_check and cancel_check():
            break
        chunk = rel_paths[start:start + BATCH_SIZE]
        with get_db() as conn:
            for rel_path in chunk:
                if cancel_check and cancel_check():
                    break
                src_path = SOURCE_DIR / rel_path
                src_str = str(src_path)
                original_verified = src_path.is_file()

                try:
                    # Capture AI refs before removing so Undo can restore them cleanly
                    ref_rows = conn.execute(
                        "SELECT person_id, person_name, source_path, face_idx, embedding, status, ref_version, "
                        "media_id, stamp, file_size, x, y, w, h, landmarks_json, quality_score, orientation, "
                        "video_timestamp, match_score, model_version, updated_at "
                        "FROM person_face_refs WHERE person_name = ? AND source_path IN (?, ?)",
                        (person_name, src_str, rel_path),
                    ).fetchall()

                    # Remove only this person's assignment
                    conn.execute(
                        "DELETE FROM person_media WHERE name = ? AND path = ?",
                        (person_name, rel_path),
                    )
                    conn.execute(
                        "DELETE FROM person_face_refs WHERE person_name = ? AND source_path IN (?, ?)",
                        (person_name, src_str, rel_path),
                    )

                    if mark_incorrect_ai:
                        conn.execute(
                            "INSERT OR IGNORE INTO person_rejections(person_name, path) VALUES(?, ?)",
                            (person_name, rel_path),
                        )
                        conn.execute(
                            "UPDATE person_scan_results SET match_status = 'rejected' "
                            "WHERE person_name = ? AND path = ?",
                            (person_name, rel_path),
                        )
                    else:
                        conn.execute(
                            "DELETE FROM person_scan_results WHERE person_name = ? AND path = ? "
                            "AND match_status IN ('auto_assigned', 'confirmed')",
                            (person_name, rel_path),
                        )

                    # Safely remove sorted copy ONLY if original exists & is verified
                    removed_sorted_copy = False
                    if original_verified:
                        for sc in _find_sorted_copies(src_path, person_name):
                            try:
                                sc.unlink()
                                removed_sorted_copy = True
                            except OSError as oe:
                                errors.append(f"{rel_path} sorted copy: {oe}")
                    else:
                        preserved_missing_originals.append(rel_path)

                    undo_records.append({
                        "person_name": person_name,
                        "rel_path": rel_path,
                        "mark_incorrect_ai": mark_incorrect_ai,
                        "removed_sorted_copy": removed_sorted_copy,
                        "ref_rows": [list(r) for r in ref_rows],
                    })
                    succeeded_paths.append(rel_path)
                    completed += 1
                except Exception as e:
                    failed += 1
                    errors.append(f"{rel_path}: {e}")

        if progress_cb:
            progress_cb(completed, total - (completed + failed), failed, total)

    # Incremental AI profile update (only once for the whole batch)
    if completed > 0 and person_id is not None:
        with get_db() as conn:
            _bump_ref_version(conn, person_name, person_id)
            rows = conn.execute(
                "SELECT embedding FROM person_face_refs WHERE person_name = ? AND status = 'verified'",
                (person_name,),
            ).fetchall()
        _save_person_npy_cache(person_id, [np.frombuffer(r[0], dtype=np.float32) for r in rows if r[0]])

    if completed > 0:
        _notify_review_changed(person_name)
    return {
        "person_name": person_name,
        "completed": completed,
        "failed": failed,
        "total": total,
        "succeeded_paths": succeeded_paths,
        "preserved_missing_originals": preserved_missing_originals,
        "errors": errors,
        "undo_records": undo_records,
        "cancelled": bool(cancel_check and cancel_check()),
    }


def undo_remove_person_assignments(undo_records: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Restore removed person assignments, sorted copies, and AI reference embeddings."""
    if not undo_records:
        return {"restored": 0, "person_name": ""}

    person_name = undo_records[0]["person_name"]
    restored = 0
    with get_db() as conn:
        person_id = get_person_id(conn, person_name)
        for rec in undo_records:
            rel_path = rec["rel_path"]
            src_path = SOURCE_DIR / rel_path
            conn.execute(
                "INSERT OR IGNORE INTO person_media(path, name) VALUES(?, ?)",
                (rel_path, person_name),
            )
            if rec.get("mark_incorrect_ai"):
                conn.execute(
                    "DELETE FROM person_rejections WHERE person_name = ? AND path = ?",
                    (person_name, rel_path),
                )
                conn.execute(
                    "UPDATE person_scan_results SET match_status = 'confirmed' WHERE person_name = ? AND path = ?",
                    (person_name, rel_path),
                )
            if rec.get("removed_sorted_copy") and src_path.is_file():
                copy_to_face_sorted(src_path, person_name)
            for rr in rec.get("ref_rows", []):
                conn.execute(
                    "INSERT OR REPLACE INTO person_face_refs"
                    "(person_id, person_name, source_path, face_idx, embedding, status, ref_version, "
                    "media_id, stamp, file_size, x, y, w, h, landmarks_json, quality_score, orientation, "
                    "video_timestamp, match_score, model_version, updated_at) "
                    "VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    tuple(rr),
                )
            restored += 1

        if person_id is not None:
            _bump_ref_version(conn, person_name, person_id)
            rows = conn.execute(
                "SELECT embedding FROM person_face_refs WHERE person_name = ? AND status = 'verified'",
                (person_name,),
            ).fetchall()
            _save_person_npy_cache(person_id, [np.frombuffer(r[0], dtype=np.float32) for r in rows if r[0]])

    return {"restored": restored, "person_name": person_name}


def get_unverified_ref_candidates(person_name: str, limit: int = 50) -> List[Dict[str, Any]]:
    """Load pending multi-face reference photos/videos from global cache without re-running detection."""
    with get_db(readonly=True) as conn:
        person_id = get_person_id(conn, person_name)
        if person_id is None:
            return []
        rows = conn.execute(
            "SELECT source_path, media_id, media_kind, stamp, file_size FROM person_profile_files "
            "WHERE person_name = ? AND status = 'ambiguous_pending' LIMIT ?",
            (person_name, limit),
        ).fetchall()
        if not rows:
            return []
        items = get_person_reference_media_items(person_name)
        src_to_rel = {str(it["path"]): it["rel_path"] for it in items}
        keys = [src_to_rel.get(r[0], r[0]) for r in rows] + [r[0] for r in rows]
        cache = _batched_load_global_cache(conn, keys)
        pre_rows = conn.execute(
            "SELECT source_path, face_idx FROM person_face_refs WHERE person_name = ? AND status = 'verified'",
            (person_name,),
        ).fetchall()
    pre_map: Dict[str, set] = {}
    for sp, fidx in pre_rows:
        pre_map.setdefault(sp, set()).add(int(fidx or 0))

    out: List[Dict[str, Any]] = []
    for idx, (src_path, mid, mkind, stamp, fsize) in enumerate(rows):
        rel_key = src_to_rel.get(src_path, src_path)
        faces = [f for f in (cache.get(rel_key) or cache.get(src_path) or []) if f.get("quality_ok") and f.get("embedding") is not None]
        if len(faces) <= 1:
            continue
        p = Path(src_path)
        face_choices = []
        for ci, f in enumerate(faces):
            crop_path = f.get("crop_path")
            if not crop_path or not Path(crop_path).is_file():
                crop_out = AI_FACE_REVIEW_DIR / f"ref_{person_id}_{abs(hash(src_path)) % 10**8}_f{ci}.jpg"
                df_tmp = DetectedFace(
                    face_idx=f["face_idx"], x=f["x"], y=f["y"], w=f["w"], h=f["h"],
                    det_score=f["det_score"], landmarks=f.get("landmarks", []),
                    quality_ok=True, quality_reason="ok", quality_score=f["quality_score"],
                    orientation=f["orientation"], embedding=f["embedding"],
                )
                crop_path = _save_face_crop(None, p, df_tmp, crop_out)
            face_choices.append({
                "face_idx": ci if mkind == "video" else f["face_idx"],
                "crop_path": crop_path,
                "embedding": f["embedding"],
                "box": (f["x"], f["y"], f["w"], f["h"]),
                "landmarks": f.get("landmarks", []),
                "quality_score": f["quality_score"],
                "orientation": f["orientation"],
                "video_timestamp": f["video_timestamp"],
            })
        out.append({
            "source_path": src_path,
            "filename": p.name,
            "media_kind": mkind,
            "stamp": int(stamp or 0),
            "file_size": int(fsize or 0),
            "faces": face_choices,
            "preselected": pre_map.get(src_path, set()),
            "photo_num": idx + 1,
            "total_photos": len(rows),
        })
    return out


def get_all_people_profile_summaries() -> List[Dict[str, Any]]:
    """Fast single-pass summary of AI profiles for all people in the database."""
    with get_db(readonly=True) as conn:
        people = conn.execute(
            "SELECT name, COALESCE(person_id, rowid) FROM people ORDER BY name COLLATE NOCASE"
        ).fetchall()
        pm_counts = {
            r[0]: (int(r[1] or 0), int(r[2] or 0))
            for r in conn.execute(
                "SELECT pm.name, "
                "SUM(CASE WHEN m.kind='photo' THEN 1 ELSE 0 END), "
                "SUM(CASE WHEN m.kind='video' THEN 1 ELSE 0 END) "
                "FROM person_media pm JOIN media m ON pm.path = m.path "
                "WHERE m.hidden=0 GROUP BY pm.name"
            ).fetchall()
        }
        ref_counts: Dict[str, Dict[str, Any]] = {}
        for pname, status, cnt, avg_q, measured_cnt, distinct_src in conn.execute(
            "SELECT person_name, status, COUNT(*), "
            "AVG(CASE WHEN quality_score > 0.0 THEN quality_score ELSE NULL END), "
            "SUM(CASE WHEN quality_score > 0.0 THEN 1 ELSE 0 END), "
            "COUNT(DISTINCT source_path) "
            "FROM person_face_refs GROUP BY person_name, status"
        ).fetchall():
            d = ref_counts.setdefault(pname, {
                "verified": 0, "provisional": 0, "avg_q": None,
                "measured_q": 0, "verified_files": 0,
            })
            if status == "verified":
                d["verified"] = int(cnt)
                d["avg_q"] = round(float(avg_q), 2) if avg_q is not None else None
                d["measured_q"] = int(measured_cnt or 0)
                d["verified_files"] = int(distinct_src or 0)
            elif status == "provisional":
                d["provisional"] = int(cnt)

        pf_counts: Dict[str, Tuple[int, int]] = {}
        for pname, tot_pf, amb_pf in conn.execute(
            "SELECT person_name, COUNT(*), "
            "SUM(CASE WHEN status = 'ambiguous_pending' THEN 1 ELSE 0 END) "
            "FROM person_profile_files GROUP BY person_name"
        ).fetchall():
            pf_counts[pname] = (int(tot_pf or 0), int(amb_pf or 0))

        ori_map: Dict[str, Dict[str, int]] = {}
        for pname, ori, cnt in conn.execute(
            "SELECT person_name, COALESCE(orientation, 'front'), COUNT(*) "
            "FROM person_face_refs WHERE status='verified' GROUP BY person_name, COALESCE(orientation, 'front')"
        ).fetchall():
            ori_map.setdefault(pname, {})[str(ori)] = int(cnt)
        rej_counts = {
            r[0]: int(r[1])
            for r in conn.execute("SELECT person_name, COUNT(*) FROM person_rejections GROUP BY person_name").fetchall()
        }
        state_map = {
            r[0]: (int(r[1] or 1), r[2], r[3])
            for r in conn.execute("SELECT person_name, ref_version, updated_at, last_scan_at FROM person_scan_state").fetchall()
        }

    out: List[Dict[str, Any]] = []
    for pname, pid in people:
        p_cnt, v_cnt = pm_counts.get(pname, (0, 0))
        # Also count physical Face_Sorted files only if person_media has 0 (avoids double-counting sorted copies)
        if (p_cnt + v_cnt) == 0:
            p_dir = FACE_SORTED_DIR / pname / "Photos"
            v_dir = FACE_SORTED_DIR / pname / "Videos"
            if p_dir.is_dir():
                p_cnt = sum(1 for f in p_dir.iterdir() if f.is_file())
            if v_dir.is_dir():
                v_cnt = sum(1 for f in v_dir.iterdir() if f.is_file())

        total_media = int(p_cnt + v_cnt)
        rc = ref_counts.get(pname, {"verified": 0, "provisional": 0, "avg_q": None, "measured_q": 0, "verified_files": 0})
        ver_cnt = rc["verified"]
        prov_cnt = rc["provisional"]
        rej_cnt = rej_counts.get(pname, 0)
        pf_tot, amb_cnt = pf_counts.get(pname, (0, 0))
        processed_files = max(pf_tot, rc["verified_files"])
        unprocessed = max(0, total_media - processed_files)
        st = state_map.get(pname, (1, None, None))
        oris = ori_map.get(pname, {})
        ori_str = ", ".join(f"{k}:{v}" for k, v in sorted(oris.items())) or "—"

        if ver_cnt == 0 and total_media == 0:
            status = "Not Created"
            readiness = "Needs Media"
        elif ver_cnt == 0 and amb_cnt > 0:
            status = "Verification Needed"
            readiness = f"Review {amb_cnt} Unverified"
        elif ver_cnt == 0 and total_media > 0:
            status = "Not Created"
            readiness = "Needs Profile Creation"
        elif unprocessed > 0:
            status = "Update Available"
            readiness = f"Ready (+{unprocessed} new)"
        elif amb_cnt > 0:
            status = "Ready"
            readiness = f"Ready ({amb_cnt} multi-face)"
        else:
            status = "Ready"
            readiness = "Ready"

        avg_q = rc["avg_q"]
        out.append({
            "person_id": int(pid),
            "person_name": pname,
            "photos": int(p_cnt),
            "videos": int(v_cnt),
            "verified_refs": ver_cnt,
            "provisional_refs": prov_cnt,
            "rejected": rej_cnt,
            "unverified_pending": amb_cnt,
            "unprocessed_media": unprocessed,
            "orientations": ori_str,
            "avg_quality": avg_q if avg_q is not None else 0.0,
            "avg_quality_display": f"{avg_q:.2f}" if avg_q is not None else "N/A (Legacy)",
            "measured_quality_count": rc["measured_q"],
            "last_update": st[1] or "—",
            "last_scan": st[2] or "—",
            "ref_version": st[0],
            "status": status,
            "readiness": readiness,
        })
    return out


def scan_multiple_people(
    person_names: List[str],
    progress_callback: Optional[Callable[[Dict[str, Any]], None]] = None,
    cancel_check: Optional[Callable[[], bool]] = None,
    pause_check: Optional[Callable[[], bool]] = None,
    limit_media: Optional[int] = None,
    mode: str = "new",
    scope_cfg: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Unified multi-person scan: decode/extract each media once, match faces in batch.

    Enforces strict face-level identity (each detected face maps to at most one person),
    uses only verified references, and never promotes auto-matches to trusted references.
    """
    ensure_ai_face_dirs()
    profile_mode = Settings.load().recognition_profile
    clean_people = [p for p in dict.fromkeys(person_names) if p]
    if not clean_people:
        return {"scanned": 0, "people": [], "per_person": {}, "cached_hits": 0, "newly_extracted": 0, "elapsed_sec": 0.0}

    effective_mode = str((scope_cfg or {}).get("scan_mode") or mode or "new").strip().lower()
    target_mats: Dict[str, np.ndarray] = {}
    ref_versions: Dict[str, int] = {}
    existing_done: Dict[str, set] = {p: set() for p in clean_people}
    centroids: Dict[str, np.ndarray] = {}

    with get_db(readonly=True) as conn:
        for pname in clean_people:
            rrows = conn.execute(
                "SELECT embedding, COALESCE(quality_score, 0.7), COALESCE(orientation, 'front') "
                "FROM person_face_refs WHERE person_name = ? AND status = 'verified'",
                (pname,),
            ).fetchall()
            embs = [np.frombuffer(r[0], dtype=np.float32) for r in rrows if r[0] and len(r[0]) == 512]
            quals = [float(r[1] or 0.7) for r in rrows if r[0] and len(r[0]) == 512]
            oris = [str(r[2] or "front") for r in rrows if r[0] and len(r[0]) == 512]
            mat = select_active_references(embs, quals, oris, max_active=120)
            if len(mat) > 0:
                target_mats[pname] = mat
                m = np.mean(mat, axis=0)
                n = np.linalg.norm(m)
                if n > 1e-6:
                    centroids[pname] = (m / n).astype(np.float32)
            st_r = conn.execute("SELECT ref_version FROM person_scan_state WHERE person_name=?", (pname,)).fetchone()
            ref_versions[pname] = int(st_r[0]) if st_r else 1
            if effective_mode != "all":
                for (rel,) in conn.execute("SELECT path FROM person_scan_results WHERE person_name=?", (pname,)).fetchall():
                    existing_done[pname].add(rel)

        if scope_cfg:
            from .review_and_scope_service import resolve_scan_scope_paths
            media_rows = resolve_scan_scope_paths(scope_cfg)
        else:
            media_rows = conn.execute(
                "SELECT id, path, kind, COALESCE(stamp, 0), COALESCE(size, 0) FROM media WHERE hidden = 0 ORDER BY date DESC"
            ).fetchall()

    active_people = [p for p in clean_people if p in target_mats]
    if not active_people:
        return {"scanned": 0, "people": [], "per_person": {}, "cached_hits": 0, "newly_extracted": 0, "elapsed_sec": 0.0}
    if limit_media:
        media_rows = media_rows[:int(limit_media)]

    per_person = {p: {"auto_assigned": 0, "pending_review": 0, "no_match": 0} for p in active_people}
    t0 = time.time()
    cached_hits = 0
    newly_extracted = 0
    pending_db_rows = []
    pending_pm_rows = []

    for idx, (mid, rel, kind, st, sz) in enumerate(media_rows):
        if cancel_check and cancel_check():
            break
        while pause_check and pause_check():
            if cancel_check and cancel_check():
                break
            time.sleep(0.15)

        need_people = [p for p in active_people if rel not in existing_done[p]]
        if not need_people:
            continue

        try:
            faces, was_cached = _get_or_compute_media_faces_unlocked(mid, rel, kind, st, sz)
            if was_cached:
                cached_hits += 1
            else:
                newly_extracted += 1
        except Exception:
            continue

        usable = [f for f in faces if f.get("quality_ok") and f.get("embedding") is not None]
        if not usable:
            continue

        # Strict face-level identity: each face selects at most ONE best person
        best_for_person: Dict[str, Tuple[float, Dict[str, Any]]] = {}
        for f in usable:
            best_p = None
            best_conf = 0.0
            for pname in need_people:
                comp = {k: v.reshape(1, -1) for k, v in centroids.items() if k != pname}
                conf, _, _, _, _ = score_face_against_references(
                    f["embedding"], target_mats[pname], comp, profile=profile_mode
                )
                if conf >= 0.70 and conf > best_conf:
                    best_conf = conf
                    best_p = pname
            if best_p is not None:
                prev = best_for_person.get(best_p)
                if prev is None or best_conf > prev[0]:
                    best_for_person[best_p] = (best_conf, f)

        now_iso = datetime.datetime.now().isoformat(timespec="seconds")
        for pname in need_people:
            if pname in best_for_person:
                conf, f = best_for_person[pname]
                st_str = "auto_assigned" if conf >= 0.90 else "pending_review"
                per_person[pname][st_str] += 1
                pending_db_rows.append((
                    pname, rel, ref_versions[pname], st_str, round(conf, 4),
                    int(f["face_idx"]), int(f["x"]), int(f["y"]), int(f["w"]), int(f["h"]),
                    f.get("crop_path"), kind, float(f.get("video_timestamp", 0.0)), str(f.get("orientation", "front")), now_iso,
                ))
                if st_str == "auto_assigned":
                    pending_pm_rows.append((pname, rel))
            else:
                per_person[pname]["no_match"] += 1
                pending_db_rows.append((
                    pname, rel, ref_versions[pname], "no_match", 0.0,
                    -1, 0, 0, 0, 0,
                    None, kind, 0.0, "front", now_iso,
                ))

        if progress_callback and (idx % 50 == 0 or idx + 1 == len(media_rows)):
            progress_callback({
                "person_name": f"Multi-Scan ({len(active_people)} people)",
                "stage": "Batched Identity Matching",
                "scanned": idx + 1,
                "total_to_scan": len(media_rows),
                "elapsed_sec": round(time.time() - t0, 2),
            })

    if pending_db_rows:
        with get_db() as conn:
            conn.executemany(
                "INSERT OR REPLACE INTO person_scan_results"
                "(person_name, path, ref_version, match_status, confidence, face_idx, x, y, w, h, crop_path, media_kind, video_timestamp, orientation, updated_at) "
                "VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                pending_db_rows,
            )
            if pending_pm_rows:
                conn.executemany("INSERT OR IGNORE INTO person_media(name, path) VALUES(?, ?)", pending_pm_rows)

    return {
        "scanned": len(media_rows),
        "people": active_people,
        "cached_hits": cached_hits,
        "newly_extracted": newly_extracted,
        "elapsed_sec": round(time.time() - t0, 2),
        "per_person": per_person,
    }
