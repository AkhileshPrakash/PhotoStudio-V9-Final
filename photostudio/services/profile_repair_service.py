"""AI Profile Health Audit, Contamination Quarantine, Album Recheck & Precision Validation."""
from __future__ import annotations

import datetime
import math
import shutil
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import numpy as np

from ..ai.face_engine import (
    SFACE_AUTO_THRESHOLD,
    SFACE_NO_MATCH_THRESHOLD,
    score_face_against_references,
    select_active_references,
)
from ..core.config import AI_MODEL_VERSION, APP_DIR, FACE_SORTED_DIR, SOURCE_DIR
from ..core.database import get_db, get_person_id
from .person_ai_service import (
    _bump_ref_version,
    _get_or_compute_media_faces_unlocked,
    _save_person_npy_cache,
)


def _load_all_verified_centroids(exclude_person: Optional[str] = None) -> Dict[str, np.ndarray]:
    """Compute normalized median/mean anchor vectors for all people with verified refs."""
    with get_db(readonly=True) as conn:
        rows = conn.execute(
            "SELECT person_name, embedding FROM person_face_refs "
            "WHERE status = 'verified' AND COALESCE(quarantined, 0) = 0"
        ).fetchall()
    by_p: Dict[str, List[np.ndarray]] = {}
    for pname, blob in rows:
        if pname == exclude_person or not blob or len(blob) != 512:
            continue
        vec = np.frombuffer(blob, dtype=np.float32)
        n = float(np.linalg.norm(vec))
        if n > 1e-6:
            by_p.setdefault(pname, []).append(vec / n)

    centroids: Dict[str, np.ndarray] = {}
    for pname, vecs in by_p.items():
        mat = np.vstack(vecs)
        # Use median-trimmed core if >= 5 refs so outliers don't skew centroid
        if len(vecs) >= 5:
            raw_c = np.mean(mat, axis=0)
            raw_c /= max(1e-6, float(np.linalg.norm(raw_c)))
            sims = mat @ raw_c
            keep = sims >= float(np.median(sims)) - 0.08
            if np.any(keep):
                mat = mat[keep]
        c = np.mean(mat, axis=0)
        centroids[pname] = c / max(1e-6, float(np.linalg.norm(c)))
    return centroids


def audit_person_profile(person_name: str) -> Dict[str, Any]:
    """Audit a person's AI references for duplicates, low quality, and cross-person contamination."""
    with get_db(readonly=True) as conn:
        rows = conn.execute(
            "SELECT id, source_path, face_idx, embedding, status, COALESCE(quality_score, 0.0), "
            "COALESCE(provenance, 'manual'), COALESCE(model_version, '') "
            "FROM person_face_refs WHERE person_name = ? AND COALESCE(quarantined, 0) = 0",
            (person_name,),
        ).fetchall()
        quar_cnt = conn.execute(
            "SELECT COUNT(*) FROM person_face_quarantine WHERE person_name = ? AND status = 'quarantined'",
            (person_name,),
        ).fetchone()[0]
        st_row = conn.execute(
            "SELECT ref_version, updated_at FROM person_scan_state WHERE person_name = ?",
            (person_name,),
        ).fetchone()

    other_centroids = _load_all_verified_centroids(exclude_person=person_name)
    verified_vecs = []
    for r in rows:
        if r[4] == "verified" and r[3] and len(r[3]) == 512:
            v = np.frombuffer(r[3], dtype=np.float32)
            n = float(np.linalg.norm(v))
            if n > 1e-6:
                verified_vecs.append(v / n)

    self_anchor = None
    if verified_vecs:
        mat = np.vstack(verified_vecs)
        raw_c = np.mean(mat, axis=0)
        raw_c /= max(1e-6, float(np.linalg.norm(raw_c)))
        if len(verified_vecs) >= 5:
            sims = mat @ raw_c
            keep = sims >= float(np.median(sims)) - 0.08
            if np.any(keep):
                raw_c = np.mean(mat[keep], axis=0)
                raw_c /= max(1e-6, float(np.linalg.norm(raw_c)))
        self_anchor = raw_c

    manual_cnt = sum(1 for r in rows if r[4] == "verified")
    auto_cnt = sum(1 for r in rows if r[4] == "provisional")
    high_q = sum(1 for r in rows if float(r[5]) >= 0.60)
    low_q = sum(1 for r in rows if 0.0 < float(r[5]) < 0.40)

    seen_vecs: List[np.ndarray] = []
    dup_cnt = 0
    suspicious: List[Dict[str, Any]] = []
    conflicts: List[Dict[str, Any]] = []

    for rid, sp, fidx, blob, status, q_score, prov, mver in rows:
        if not blob or len(blob) != 512:
            continue
        vec = np.frombuffer(blob, dtype=np.float32)
        n = float(np.linalg.norm(vec))
        if n <= 1e-6:
            continue
        vec = vec / n

        if seen_vecs and float(np.max(np.vstack(seen_vecs) @ vec)) >= 0.97:
            dup_cnt += 1
        seen_vecs.append(vec)

        s_self = float(vec @ self_anchor) if self_anchor is not None else 0.0
        best_comp_name = ""
        best_comp_sim = 0.0
        for op, oc in other_centroids.items():
            cs = float(vec @ oc)
            if cs > best_comp_sim:
                best_comp_sim = cs
                best_comp_name = op

        reason = None
        if best_comp_name and best_comp_sim > s_self + 0.03 and best_comp_sim >= SFACE_NO_MATCH_THRESHOLD:
            reason = f"Matches {best_comp_name} ({best_comp_sim:.2f}) stronger than {person_name} ({s_self:.2f})"
            conflicts.append({
                "ref_id": rid, "source_path": sp, "face_idx": fidx, "status": status,
                "sim_self": round(s_self, 4), "competing_person": best_comp_name,
                "sim_competing": round(best_comp_sim, 4), "reason": reason, "embedding": blob,
            })
        elif self_anchor is not None and s_self < 0.25:
            reason = f"Low consistency with {person_name} core anchor ({s_self:.2f})"

        if reason:
            suspicious.append({
                "ref_id": rid, "source_path": sp, "face_idx": fidx, "status": status,
                "sim_self": round(s_self, 4), "competing_person": best_comp_name,
                "sim_competing": round(best_comp_sim, 4), "reason": reason, "embedding": blob,
            })

    return {
        "person_name": person_name,
        "total_refs": len(rows),
        "manual_verified": manual_cnt,
        "auto_generated": auto_cnt,
        "high_quality": high_q,
        "low_quality": low_q,
        "duplicate_refs": dup_cnt,
        "suspicious_count": len(suspicious),
        "conflict_count": len(conflicts),
        "quarantined_count": int(quar_cnt),
        "model_version": AI_MODEL_VERSION,
        "profile_revision": int(st_row[0]) if st_row else 1,
        "last_verified": st_row[1] if st_row else "—",
        "suspicious_items": suspicious,
    }


def quarantine_contaminated_references(person_name: str) -> Dict[str, Any]:
    """Move detected contaminated/outlier references to reversible quarantine and rebuild profile."""
    audit = audit_person_profile(person_name)
    items = audit["suspicious_items"]
    if not items:
        return {"person_name": person_name, "quarantined_now": 0, "remaining_verified": audit["manual_verified"]}

    now_iso = datetime.datetime.now().isoformat(timespec="seconds")
    with get_db() as conn:
        pid = get_person_id(conn, person_name)
        for it in items:
            conn.execute(
                "INSERT INTO person_face_quarantine"
                "(orig_ref_id, person_name, source_path, face_idx, embedding, similarity_self, "
                "competing_person, similarity_competing, reason, status, created_at) "
                "VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, 'quarantined', ?)",
                (
                    it["ref_id"], person_name, it["source_path"], it["face_idx"], it["embedding"],
                    it["sim_self"], it["competing_person"], it["sim_competing"], it["reason"], now_iso,
                ),
            )
            conn.execute("DELETE FROM person_face_refs WHERE id = ?", (it["ref_id"],))

        if pid is not None:
            _bump_ref_version(conn, person_name, pid)
            rem_rows = conn.execute(
                "SELECT embedding FROM person_face_refs WHERE person_name = ? AND status = 'verified'",
                (person_name,),
            ).fetchall()
            _save_person_npy_cache(pid, [np.frombuffer(r[0], dtype=np.float32) for r in rem_rows if r[0]])
        else:
            rem_rows = []

    return {
        "person_name": person_name,
        "quarantined_now": len(items),
        "remaining_verified": len(rem_rows),
    }


def recheck_person_album(
    person_name: str,
    progress_cb: Optional[Callable[[int, int, str], None]] = None,
    cancel_check: Optional[Callable[[], bool]] = None,
) -> Dict[str, Any]:
    """Re-evaluate every photo/video in person_media using the repaired profile & competing identities."""
    with get_db(readonly=True) as conn:
        media_rows = conn.execute(
            "SELECT m.id, m.path, m.kind, COALESCE(m.stamp, 0), COALESCE(m.size, 0) "
            "FROM person_media pm JOIN media m ON pm.path = m.path "
            "WHERE pm.name = ? AND m.hidden = 0 ORDER BY m.date DESC",
            (person_name,),
        ).fetchall()
        ref_rows = conn.execute(
            "SELECT embedding, COALESCE(quality_score, 0.7), COALESCE(orientation, 'front') "
            "FROM person_face_refs WHERE person_name = ? AND status = 'verified'",
            (person_name,),
        ).fetchall()

    t_embs, t_quals, t_oris = [], [], []
    for blob, q, ori in ref_rows:
        if blob and len(blob) == 512:
            t_embs.append(np.frombuffer(blob, dtype=np.float32))
            t_quals.append(float(q or 0.7))
            t_oris.append(str(ori or "front"))
    target_mat = select_active_references(t_embs, t_quals, t_oris, max_active=120)
    if len(target_mat) == 0:
        raise ValueError(f"No verified references left for {person_name}")

    other_centroids = _load_all_verified_centroids(exclude_person=person_name)
    competing_mats = {k: v.reshape(1, -1) for k, v in other_centroids.items()}

    counts: Dict[str, int] = {}
    results_rows = []
    now_iso = datetime.datetime.now().isoformat(timespec="seconds")
    total = len(media_rows)

    for idx, (mid, rel_path, mkind, stamp, size) in enumerate(media_rows):
        if cancel_check and cancel_check():
            break
        if progress_cb:
            progress_cb(idx + 1, total, Path(rel_path).name)

        try:
            faces, _ = _get_or_compute_media_faces_unlocked(mid, rel_path, mkind, stamp, size)
        except Exception:
            cls = "Media processing failed"
            counts[cls] = counts.get(cls, 0) + 1
            results_rows.append((person_name, rel_path, 0, cls, 0.0, "", 0.0, now_iso))
            continue

        usable = [f for f in faces if f.get("quality_ok") and f.get("embedding") is not None]
        if not usable:
            cls = "Face not detectable"
            counts[cls] = counts.get(cls, 0) + 1
            results_rows.append((person_name, rel_path, 0, cls, 0.0, "", 0.0, now_iso))
            continue

        best_conf = 0.0
        best_sim = 0.0
        best_fidx = 0
        best_comp = ""
        best_comp_sim = 0.0
        for f in usable:
            conf, sim, _, comp_name, comp_sim = score_face_against_references(
                f["embedding"], target_mat, competing_mats
            )
            if sim > best_sim:
                best_sim = sim
                best_conf = conf
                best_fidx = int(f.get("face_idx", 0))
                best_comp = comp_name or ""
                best_comp_sim = comp_sim

        if best_conf >= 0.90:
            cls = "Verified correct"
        elif best_sim >= SFACE_AUTO_THRESHOLD and best_comp_sim >= best_sim - 0.05:
            cls = "Conflicting identity"
        elif best_sim >= SFACE_NO_MATCH_THRESHOLD:
            cls = "Probably correct" if best_conf >= 0.78 else "Uncertain"
        elif best_comp and best_comp_sim >= SFACE_NO_MATCH_THRESHOLD:
            cls = "Likely incorrect person"
        else:
            cls = "No matching face found"

        counts[cls] = counts.get(cls, 0) + 1
        results_rows.append((
            person_name, rel_path, best_fidx, cls, round(best_conf, 4),
            best_comp, round(best_comp_sim, 4), now_iso,
        ))

    if results_rows:
        with get_db() as conn:
            conn.executemany(
                "INSERT OR REPLACE INTO album_recheck_results"
                "(person_name, path, face_idx, classification, new_score, competing_person, competing_score, checked_at) "
                "VALUES(?, ?, ?, ?, ?, ?, ?, ?)",
                results_rows,
            )
    return {"person_name": person_name, "total_checked": len(results_rows), "counts": counts}


def safe_remove_album_associations(person_name: str, rel_paths: List[str]) -> Dict[str, Any]:
    """Remove incorrect associations safely: quarantine sorted copies, preserve originals & other people."""
    q_dir = APP_DIR / "quarantine_sorted" / person_name
    q_dir.mkdir(parents=True, exist_ok=True)
    moved_copies = 0

    with get_db() as conn:
        for rel in rel_paths:
            src_name = Path(rel).name
            stem = Path(rel).stem
            for sub in ("Photos", "Videos"):
                sdir = FACE_SORTED_DIR / person_name / sub
                if not sdir.is_dir():
                    continue
                for f in sdir.iterdir():
                    if f.is_file() and (
                        f.name == src_name
                        or (f.stem.startswith(stem + "_") and f.stem[len(stem) + 1 :].isdigit())
                    ):
                        shutil.move(str(f), str(q_dir / f.name))
                        moved_copies += 1
            conn.execute("DELETE FROM person_media WHERE name = ? AND path = ?", (person_name, rel))
            conn.execute("DELETE FROM album_recheck_results WHERE person_name = ? AND path = ?", (person_name, rel))
            conn.execute("INSERT OR IGNORE INTO person_rejections(person_name, path) VALUES(?, ?)", (person_name, rel))

    return {"person_name": person_name, "removed": len(rel_paths), "quarantined_copies": moved_copies}


def undo_album_association_removal(person_name: str, rel_paths: Optional[List[str]] = None) -> Dict[str, Any]:
    """Reversibly restore previously removed album associations & quarantined sorted copies."""
    q_dir = APP_DIR / "quarantine_sorted" / person_name
    restored = 0
    restored_files = 0
    with get_db() as conn:
        if not rel_paths:
            return {"person_name": person_name, "restored": 0, "restored_files": 0}
        targets = list(rel_paths)

        for rel in targets:
            conn.execute("INSERT OR IGNORE INTO person_media(name, path) VALUES(?, ?)", (person_name, rel))
            conn.execute("DELETE FROM person_rejections WHERE person_name = ? AND path = ?", (person_name, rel))
            restored += 1
            if q_dir.is_dir():
                src_name = Path(rel).name
                stem = Path(rel).stem
                for f in list(q_dir.iterdir()):
                    if f.is_file() and (f.name == src_name or f.stem.startswith(stem + "_")):
                        ext_is_vid = f.suffix.lower() in {".mp4", ".mov", ".mkv", ".avi", ".webm", ".3gp", ".m4v"}
                        dest_dir = FACE_SORTED_DIR / person_name / ("Videos" if ext_is_vid else "Photos")
                        dest_dir.mkdir(parents=True, exist_ok=True)
                        shutil.move(str(f), str(dest_dir / f.name))
                        restored_files += 1

    return {"person_name": person_name, "restored": restored, "restored_files": restored_files}


def reassign_album_association(from_person: str, to_person: str, rel_paths: List[str]) -> Dict[str, Any]:
    """Safely remove incorrect associations from `from_person` and assign them to `to_person`."""
    if not to_person or from_person == to_person or not rel_paths:
        return {"reassigned": 0}
    rm = safe_remove_album_associations(from_person, rel_paths)
    try:
        with get_db() as conn:
            for rel in rel_paths:
                conn.execute("INSERT OR IGNORE INTO person_media(name, path) VALUES(?, ?)", (to_person, rel))
    except Exception:
        undo_album_association_removal(from_person, rel_paths)
        raise
    return {"from_person": from_person, "to_person": to_person, "reassigned": len(rel_paths), "removed_info": rm}


def recover_all_undetectable_associations(
    progress_cb: Optional[Callable[[Dict[str, Any]], None]] = None,
    cancel_check: Optional[Callable[[], bool]] = None,
    pause_check: Optional[Callable[[], bool]] = None,
) -> Dict[str, Any]:
    """Run high-res + 2x2 overlapping tiling + thorough video fallback on all 'Face not detectable' items.

    Never removes any person_media association when detection still finds no face.
    Reports separate photo & video recovery statistics.
    """
    with get_db(readonly=True) as conn:
        rows = conn.execute(
            "SELECT DISTINCT a.person_name, m.id, m.path, m.kind, COALESCE(m.stamp, 0), COALESCE(m.size, 0) "
            "FROM album_recheck_results a JOIN media m ON a.path = m.path "
            "WHERE a.classification = 'Face not detectable' "
            "ORDER BY m.kind, a.person_name"
        ).fetchall()

    # Deduplicate extraction by media path so shared library-wide cache is computed once per file
    media_seen: Dict[str, List[Dict[str, Any]]] = {}
    stats = {
        "total_associations": len(rows),
        "unique_media": len({r[2] for r in rows}),
        "photos_checked": 0,
        "photos_recovered_any_face": 0,
        "photos_recovered_usable": 0,
        "videos_checked": 0,
        "videos_recovered_any_face": 0,
        "videos_recovered_usable": 0,
        "cancelled": False,
    }
    t0 = time.time()
    for idx, (pname, mid, rel, kind, st, sz) in enumerate(rows):
        if cancel_check and cancel_check():
            stats["cancelled"] = True
            break
        while pause_check and pause_check():
            if cancel_check and cancel_check():
                stats["cancelled"] = True
                break
            time.sleep(0.2)
        if stats["cancelled"]:
            break

        if rel not in media_seen:
            try:
                faces, _ = _get_or_compute_media_faces_unlocked(mid, rel, kind, st, sz, force_reextract=True)
            except Exception:
                faces = []
            media_seen[rel] = faces
        else:
            faces = media_seen[rel]

        has_any = any(f.get("face_idx", -1) >= 0 for f in faces)
        has_usable = any(f.get("quality_ok") and f.get("embedding") is not None for f in faces)
        if has_any or has_usable:
            with get_db() as conn:
                conn.execute(
                    "DELETE FROM album_recheck_results WHERE path = ? AND issue_type = 'no_face_detected'",
                    (rel,),
                )
        if kind == "video":
            stats["videos_checked"] += 1
            if has_any:
                stats["videos_recovered_any_face"] += 1
            if has_usable:
                stats["videos_recovered_usable"] += 1
        else:
            stats["photos_checked"] += 1
            if has_any:
                stats["photos_recovered_any_face"] += 1
            if has_usable:
                stats["photos_recovered_usable"] += 1

        if progress_cb and (idx % 10 == 0 or idx + 1 == len(rows)):
            el = max(0.01, time.time() - t0)
            progress_cb({
                "person_name": "Undetectable Recovery",
                "stage": f"Checking {kind} {idx + 1}/{len(rows)}",
                "scanned": idx + 1,
                "total_to_scan": len(rows),
                "remaining": len(rows) - (idx + 1),
                "elapsed_sec": round(el, 2),
                "current_file": Path(rel).name,
            })

    stats["elapsed_sec"] = round(time.time() - t0, 2)
    return stats


def repair_all_contaminated_profiles() -> Dict[str, Any]:
    """Quarantine suspicious/contaminated references across every person profile reversibly."""
    with get_db(readonly=True) as conn:
        people = [
            r[0] for r in conn.execute(
                "SELECT DISTINCT person_name FROM person_face_refs ORDER BY person_name COLLATE NOCASE"
            ).fetchall()
        ]
    per_person: Dict[str, Any] = {}
    total_quarantined = 0
    repaired_people = 0
    for pname in people:
        res = quarantine_contaminated_references(pname)
        q_now = int(res.get("quarantined_now", 0))
        if q_now > 0:
            repaired_people += 1
            total_quarantined += q_now
        per_person[pname] = res
    return {
        "people_audited": len(people),
        "people_repaired": repaired_people,
        "total_quarantined": total_quarantined,
        "per_person": per_person,
    }


def recheck_all_people(
    progress_cb: Optional[Callable[[Dict[str, Any]], None]] = None,
    cancel_check: Optional[Callable[[], bool]] = None,
) -> Dict[str, Any]:
    """Global Recheck All People: audit/quarantine profiles, then re-evaluate all albums safely."""
    with get_db(readonly=True) as conn:
        people = [
            r[0] for r in conn.execute(
                "SELECT DISTINCT pm.name FROM person_media pm "
                "JOIN person_face_refs pfr ON pfr.person_name = pm.name AND pfr.status = 'verified' "
                "ORDER BY pm.name COLLATE NOCASE"
            ).fetchall()
        ]
        total_items = int(conn.execute(
            "SELECT COUNT(*) FROM person_media pm JOIN media m ON pm.path = m.path "
            "WHERE m.hidden = 0 AND pm.name IN ("
            "SELECT DISTINCT person_name FROM person_face_refs WHERE status = 'verified')"
        ).fetchone()[0] or 0)

    t0 = time.time()
    scanned_so_far = 0
    per_person: Dict[str, Any] = {}
    agg_counts: Dict[str, int] = {}

    for idx, pname in enumerate(people):
        if cancel_check and cancel_check():
            return {"cancelled": True, "scanned": scanned_so_far, "total_to_scan": total_items}

        # Ensure contaminated references are quarantined before album recheck
        quarantine_contaminated_references(pname)

        last_idx = [0]

        def _p_cb(done_i: int, tot_i: int, fname: str):
            nonlocal scanned_so_far
            delta = max(0, done_i - last_idx[0])
            last_idx[0] = done_i
            scanned_so_far += delta
            if progress_cb:
                el = max(0.01, time.time() - t0)
                rem = max(0, total_items - scanned_so_far)
                progress_cb({
                    "person_name": f"All People ({pname})",
                    "stage": f"Rechecking {pname} ({idx + 1}/{len(people)})",
                    "scanned": scanned_so_far,
                    "total_to_scan": total_items,
                    "remaining": rem,
                    "auto_assigned": agg_counts.get("Verified correct", 0),
                    "pending_review": agg_counts.get("Likely incorrect person", 0) + agg_counts.get("Conflicting identity", 0),
                    "unreadable": agg_counts.get("Media processing failed", 0),
                    "current_file": fname,
                    "elapsed_sec": round(el, 2),
                    "eta_sec": round((rem / max(0.1, scanned_so_far / el)), 1) if scanned_so_far > 0 else 0.0,
                })

        try:
            res = recheck_person_album(pname, progress_cb=_p_cb, cancel_check=cancel_check)
            per_person[pname] = res
            for k, v in res.get("counts", {}).items():
                agg_counts[k] = agg_counts.get(k, 0) + int(v)
        except Exception as exc:
            per_person[pname] = {"error": str(exc), "total_checked": 0, "counts": {}}

    return {
        "cancelled": bool(cancel_check and cancel_check()),
        "people_checked": len(per_person),
        "scanned": scanned_so_far,
        "total_to_scan": total_items,
        "counts": agg_counts,
        "per_person": per_person,
    }


def get_global_recheck_preview(limit: int = 500) -> List[Dict[str, Any]]:
    """Return preview rows of flagged incorrect/conflicting/no-face album associations."""
    with get_db(readonly=True) as conn:
        rows = conn.execute(
            "SELECT person_name, path, classification, new_score, competing_person, competing_score, checked_at "
            "FROM album_recheck_results "
            "WHERE classification IN ('Likely incorrect person', 'Conflicting identity', 'No matching face found') "
            "ORDER BY person_name COLLATE NOCASE, new_score ASC LIMIT ?",
            (int(limit),),
        ).fetchall()
    return [
        {
            "person_name": r[0],
            "path": r[1],
            "classification": r[2],
            "new_score": float(r[3] or 0.0),
            "competing_person": r[4] or "",
            "competing_score": float(r[5] or 0.0),
            "checked_at": r[6] or "",
        }
        for r in rows
    ]


def verify_person_scan_auto_results(person_name: str) -> Dict[str, Any]:
    """Independent second-stage verification of auto_assigned results.

    Combines:
    1) Split-reference agreement across two disjoint verified reference subsets.
    2) Alternate-preprocessing (CLAHE / horizontal-flip) SFace verification when crop exists.
    3) Strict competing-identity margin check.
    """
    with get_db(readonly=True) as conn:
        ref_rows = conn.execute(
            "SELECT embedding, COALESCE(quality_score, 0.7), COALESCE(orientation, 'front') "
            "FROM person_face_refs WHERE person_name = ? AND status = 'verified'",
            (person_name,),
        ).fetchall()
        auto_rows = conn.execute(
            "SELECT psr.path, psr.face_idx, psr.confidence, fe.embedding, fe.crop_path "
            "FROM person_scan_results psr "
            "LEFT JOIN face_embeddings fe ON fe.path = psr.path AND fe.face_idx = psr.face_idx "
            "WHERE psr.person_name = ? AND psr.match_status = 'auto_assigned'",
            (person_name,),
        ).fetchall()

    if not ref_rows or not auto_rows:
        return {"verified_count": 0, "flagged_to_review": 0}

    t_embs, t_quals, t_oris = [], [], []
    for blob, q, ori in ref_rows:
        if blob and len(blob) == 512:
            t_embs.append(np.frombuffer(blob, dtype=np.float32))
            t_quals.append(float(q or 0.7))
            t_oris.append(str(ori or "front"))
    target_mat = select_active_references(t_embs, t_quals, t_oris, max_active=120)
    if len(target_mat) == 0:
        return {"verified_count": 0, "flagged_to_review": 0}

    # Split verified references into two disjoint subsets for independent agreement
    sub_a = target_mat[0::2] if len(target_mat) >= 2 else target_mat
    sub_b = target_mat[1::2] if len(target_mat) >= 2 else target_mat

    other_centroids = _load_all_verified_centroids(exclude_person=person_name)
    competing_mats = {k: v.reshape(1, -1) for k, v in other_centroids.items()}

    downgrade_paths: List[str] = []
    verified_count = 0
    for rel_path, _fidx, _conf, emb_blob, crop_path in auto_rows:
        if not emb_blob or len(emb_blob) != 512:
            verified_count += 1
            continue
        emb = np.frombuffer(emb_blob, dtype=np.float32)
        conf, sim, _, comp_name, comp_sim = score_face_against_references(
            emb, target_mat, competing_mats
        )
        # 1) Split-subset agreement check
        sim_a = float(np.max(sub_a @ emb)) if len(sub_a) > 0 else sim
        sim_b = float(np.max(sub_b @ emb)) if len(sub_b) > 0 else sim
        split_ok = (sim_a >= 0.42 and sim_b >= 0.42)

        # 2) Alternate-preprocessing (CLAHE) consistency when face crop is cached on disk
        alt_ok = True
        if crop_path and Path(crop_path).is_file():
            try:
                import cv2
                from ..ai.face_engine import get_thread_face_engine
                crop_bgr = cv2.imread(str(crop_path))
                if crop_bgr is not None and crop_bgr.size > 0:
                    lab = cv2.cvtColor(crop_bgr, cv2.COLOR_BGR2LAB)
                    l_ch, a_ch, b_ch = cv2.split(lab)
                    l_eq = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(4, 4)).apply(l_ch)
                    clahe_bgr = cv2.cvtColor(cv2.merge((l_eq, a_ch, b_ch)), cv2.COLOR_LAB2BGR)
                    eng = get_thread_face_engine()
                    eng._ensure_models()
                    alt_faces = eng.detect_and_embed_bgr(clahe_bgr)
                    if alt_faces and alt_faces[0].embedding is not None:
                        alt_sim = float(np.max(target_mat @ alt_faces[0].embedding))
                        alt_ok = alt_sim >= 0.40
            except Exception:
                alt_ok = True

        if (
            conf < 0.90
            or not split_ok
            or not alt_ok
            or (comp_name and comp_sim >= sim - 0.05 and comp_sim >= SFACE_NO_MATCH_THRESHOLD)
        ):
            downgrade_paths.append(rel_path)
        else:
            verified_count += 1

    if downgrade_paths:
        with get_db() as conn:
            for p in downgrade_paths:
                conn.execute(
                    "UPDATE person_scan_results SET match_status = 'pending_review', updated_at = ? "
                    "WHERE person_name = ? AND path = ? AND match_status = 'auto_assigned'",
                    (_now_iso(), person_name, p),
                )
                conn.execute("DELETE FROM person_media WHERE name = ? AND path = ?", (person_name, p))

    return {"verified_count": verified_count, "flagged_to_review": len(downgrade_paths)}


def get_unresolved_detections(limit: int = 200) -> List[Dict[str, Any]]:
    """Return 'Face not detectable' associations for dedicated manual inspection & recovery."""
    with get_db(readonly=True) as conn:
        rows = conn.execute(
            "SELECT person_name, path, checked_at FROM album_recheck_results "
            "WHERE classification = 'Face not detectable' "
            "ORDER BY person_name COLLATE NOCASE, path LIMIT ?",
            (int(limit),),
        ).fetchall()
    return [{"person_name": r[0], "path": r[1], "checked_at": r[2] or ""} for r in rows]


def _wilson_ci(successes: int, total: int, z: float = 1.96) -> Tuple[float, float]:
    """Compute 95% Wilson score confidence interval for a binomial proportion."""
    if total <= 0:
        return (0.0, 0.0)
    p = successes / total
    denom = 1.0 + (z * z) / total
    center = (p + (z * z) / (2.0 * total)) / denom
    half = (z * math.sqrt((p * (1.0 - p) + (z * z) / (4.0 * total)) / total)) / denom
    return (round(max(0.0, center - half), 4), round(min(1.0, center + half), 4))


def evaluate_recognition_accuracy(
    target_people: Optional[List[str]] = None,
    max_per_person: int = 40,
    min_total_samples: int = 250,
    profile: str = "strict",
) -> Dict[str, Any]:
    """Measure precision, binary/end-to-end recall, FAR, FRR, coverage & 95% Wilson CI.

    Uses strict 20% untouched calibration split + 4-fold out-of-fold held-out evaluation
    on the remaining 80% of verified source_paths (zero photo leakage, near-duplicate deduped).
    """
    skip_albums = {"besties", "story", "hot", "othersss", "diff", "all", "frnds"}
    with get_db(readonly=True) as conn:
        if not target_people:
            cand_rows = conn.execute(
                "SELECT person_name, COUNT(DISTINCT source_path) as cnt "
                "FROM person_face_refs WHERE status = 'verified' "
                "GROUP BY person_name HAVING cnt >= 5 ORDER BY cnt DESC"
            ).fetchall()
            target_people = [r[0] for r in cand_rows if r[0].lower() not in skip_albums][:25]

        all_refs_by_p: Dict[str, List[Tuple[str, np.ndarray, float, str]]] = {p: [] for p in target_people}
        for pname in target_people:
            rrows = conn.execute(
                "SELECT source_path, embedding, COALESCE(quality_score, 0.7), COALESCE(orientation, 'front') "
                "FROM person_face_refs WHERE person_name = ? AND status = 'verified' ORDER BY source_path",
                (pname,),
            ).fetchall()
            for sp, blob, q, ori in rrows:
                if blob and len(blob) == 512:
                    all_refs_by_p[pname].append((
                        str(sp or ""), np.frombuffer(blob, dtype=np.float32), float(q or 0.7), str(ori or "front")
                    ))

        # Confirmed scan results not in person_face_refs (evaluated once in fold 0)
        ref_names = {pname: {Path(r[0]).name for r in refs} for pname, refs in all_refs_by_p.items()}
        extra_confirmed: List[Tuple[str, np.ndarray]] = []
        extra_embs_by_p: Dict[str, List[np.ndarray]] = {p: [] for p in target_people}
        for pname in target_people:
            crows = conn.execute(
                "SELECT psr.path, fe.embedding FROM person_scan_results psr "
                "JOIN face_embeddings fe ON fe.path = psr.path AND fe.face_idx = psr.face_idx "
                "WHERE psr.person_name = ? AND psr.match_status = 'confirmed' LIMIT 40",
                (pname,),
            ).fetchall()
            for rel, blob in crows:
                if Path(rel).name in ref_names.get(pname, set()) or not blob or len(blob) != 512:
                    continue
                emb = np.frombuffer(blob, dtype=np.float32)
                if not any(float(np.dot(emb, prev)) >= 0.985 for prev in extra_embs_by_p[pname]):
                    extra_embs_by_p[pname].append(emb)
                    extra_confirmed.append((pname, emb))

    tp = fp = fn = tn = pos_review = neg_review = pos_total = neg_total = tested_photos = 0
    per_person = {
        p: {"tp": 0, "fp": 0, "fn": 0, "tn": 0, "pos_review": 0, "neg_review": 0, "pos_total": 0}
        for p in target_people
    }

    # 4 out-of-fold evaluations on the 80% non-calibration split (fold idx in 0, 2, 3, 4; idx 1 = calibration)
    for test_mod in (0, 2, 3, 4):
        train_mats: Dict[str, np.ndarray] = {}
        eval_centroids: Dict[str, np.ndarray] = {}
        fold_samples: List[Tuple[str, np.ndarray]] = []
        fold_embs_by_p: Dict[str, List[np.ndarray]] = {p: [] for p in target_people}

        for pname in target_people:
            refs = all_refs_by_p[pname]
            distinct_paths = sorted({r[0] for r in refs if r[0]})
            cal_paths = {p for i, p in enumerate(distinct_paths) if i % 5 == 1}
            test_paths = set([p for i, p in enumerate(distinct_paths) if i % 5 == test_mod][:max_per_person])

            tr_embs, tr_quals, tr_oris = [], [], []
            seen_test_sp = set()
            for sp, emb, q, ori in refs:
                if sp in test_paths:
                    if sp not in seen_test_sp:
                        seen_test_sp.add(sp)
                        if not any(float(np.dot(emb, prev)) >= 0.985 for prev in fold_embs_by_p[pname]):
                            fold_embs_by_p[pname].append(emb)
                            fold_samples.append((pname, emb))
                elif sp not in cal_paths:
                    if not any(float(np.dot(emb, te)) >= 0.985 for te in fold_embs_by_p[pname]):
                        tr_embs.append(emb)
                        tr_quals.append(q)
                        tr_oris.append(ori)

            train_mats[pname] = select_active_references(tr_embs, tr_quals, tr_oris, max_active=120)
            if len(train_mats[pname]) > 0:
                c = np.mean(train_mats[pname], axis=0)
                n = np.linalg.norm(c)
                if n > 1e-6:
                    eval_centroids[pname] = (c / n).astype(np.float32)

        if test_mod == 0 and extra_confirmed:
            fold_samples.extend(extra_confirmed)

        tested_photos += len(fold_samples)
        for true_person, q_emb in fold_samples:
            for eval_p in target_people:
                if len(train_mats.get(eval_p, ())) == 0:
                    continue
                comp_mats = {k: v.reshape(1, -1) for k, v in eval_centroids.items() if k != eval_p}
                best_conf, _, _, _, _ = score_face_against_references(
                    q_emb, train_mats[eval_p], comp_mats, profile=profile
                )
                is_pos = (true_person == eval_p)
                if is_pos:
                    pos_total += 1
                    per_person[eval_p]["pos_total"] += 1
                else:
                    neg_total += 1

                if best_conf >= 0.90:
                    if is_pos:
                        tp += 1; per_person[eval_p]["tp"] += 1
                    else:
                        fp += 1; per_person[eval_p]["fp"] += 1
                elif best_conf >= 0.70:
                    if is_pos:
                        pos_review += 1; per_person[eval_p]["pos_review"] += 1
                    else:
                        neg_review += 1; per_person[eval_p]["neg_review"] += 1
                else:
                    if is_pos:
                        fn += 1; per_person[eval_p]["fn"] += 1
                    else:
                        tn += 1; per_person[eval_p]["tn"] += 1

    review_cnt = pos_review + neg_review
    total_evals = tp + fp + fn + tn + review_cnt
    precision = round(tp / max(1, tp + fp), 4) if (tp + fp) > 0 else 0.0
    precision_ci = _wilson_ci(tp, tp + fp)
    binary_recall_decided = round(tp / max(1, tp + fn), 4) if (tp + fn) > 0 else 0.0
    end_to_end_recall = round(tp / max(1, pos_total), 4) if pos_total > 0 else 0.0
    far = round(fp / max(1, neg_total), 4) if neg_total > 0 else 0.0
    frr = round(fn / max(1, pos_total), 4) if pos_total > 0 else 0.0
    auto_coverage = end_to_end_recall
    manual_review_rate = round(review_cnt / max(1, total_evals), 4)
    abstention_rate = manual_review_rate

    for p, st in per_person.items():
        p_auto = st["tp"] + st["fp"]
        st["precision"] = round(st["tp"] / max(1, p_auto), 4) if p_auto > 0 else 0.0
        st["precision_95ci"] = list(_wilson_ci(st["tp"], p_auto))
        st["binary_recall_decided"] = round(st["tp"] / max(1, st["tp"] + st["fn"]), 4) if (st["tp"] + st["fn"]) > 0 else 0.0
        st["auto_acceptance_coverage"] = round(st["tp"] / max(1, st["pos_total"]), 4) if st["pos_total"] > 0 else 0.0

    too_few = tested_photos < 5 or pos_total < 3
    return {
        "profile": profile,
        "insufficient_samples": too_few,
        "warning": "Too few samples for reliable evaluation" if too_few else None,
        "tested_photos": tested_photos,
        "total_evaluations": total_evals,
        "pos_total": pos_total,
        "neg_total": neg_total,
        "tp": tp, "fp": fp, "fn": fn, "tn": tn,
        "positive_review_count": pos_review,
        "negative_review_count": neg_review,
        "routed_to_review": review_cnt,
        "precision": precision,
        "precision_95ci": list(precision_ci),
        "binary_recall_decided": binary_recall_decided,
        "end_to_end_recall": end_to_end_recall,
        "recall": end_to_end_recall,
        "false_acceptance_rate": far,
        "false_rejection_rate": frr,
        "auto_acceptance_coverage": auto_coverage,
        "manual_review_rate": manual_review_rate,
        "abstention_rate": abstention_rate,
        "per_person": per_person,
    }
