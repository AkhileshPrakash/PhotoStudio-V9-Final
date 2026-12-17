"""Unified Pending Review Management & Scan Scope Resolution Service (Desktop, AI Face & Mobile)."""
from __future__ import annotations

import datetime
import json
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from ..core.database import get_db


def _now_iso() -> str:
    return datetime.datetime.now().isoformat(timespec="seconds")


def get_global_pending_review_summary() -> List[Dict[str, Any]]:
    """Return per-person pending review statistics across all people."""
    with get_db(readonly=True) as conn:
        rows = conn.execute(
            """
            SELECT
                p.name AS person_name,
                SUM(CASE WHEN psr.match_status = 'pending_review' THEN 1 ELSE 0 END) AS pending_count,
                SUM(CASE WHEN psr.match_status = 'pending_review' AND COALESCE(psr.confidence, 0.0) >= 0.85 THEN 1 ELSE 0 END) AS high_confidence,
                SUM(CASE WHEN psr.match_status = 'pending_review' AND COALESCE(psr.confidence, 0.0) >= 0.70 AND COALESCE(psr.confidence, 0.0) < 0.85 THEN 1 ELSE 0 END) AS ambiguous,
                SUM(CASE WHEN psr.match_status = 'unreadable' THEN 1 ELSE 0 END) AS failed_verification,
                MAX(psr.updated_at) AS last_dt
            FROM people p
            LEFT JOIN person_scan_results psr ON psr.person_name = p.name
                AND EXISTS (SELECT 1 FROM media m WHERE m.path = psr.path AND m.hidden = 0)
            GROUP BY p.name
            ORDER BY p.name ASC
            """
        ).fetchall()
    out: List[Dict[str, Any]] = []
    for r in rows:
        pending_cnt = int(r[1] or 0)
        last_dt = str(r[5] or "")
        out.append({
            "person_name": r[0],
            "pending_count": pending_cnt,
            "newly_discovered": pending_cnt,
            "high_confidence": int(r[2] or 0),
            "ambiguous": int(r[3] or 0),
            "failed_verification": int(r[4] or 0),
            "last_scan_date": last_dt[:19] if last_dt and last_dt != "Never" else "Never",
        })
    return out


def reject_pending_for_people(person_names: List[str], dry_run: bool = False) -> Dict[str, Any]:
    """Reject ONLY pending_review proposals for the given people.

    Never deletes original media, never touches confirmed person_media, and records Undo audit log.
    """
    clean_names = [p.strip() for p in person_names if p and p.strip()]
    if not clean_names:
        return {"affected_count": 0, "audit_id": None}

    placeholders = ",".join("?" for _ in clean_names)
    query_sql = (
        f"SELECT psr.person_name, psr.path, psr.confidence FROM person_scan_results psr "
        f"JOIN media m ON m.path = psr.path AND m.hidden = 0 "
        f"WHERE psr.person_name IN ({placeholders}) AND psr.match_status = 'pending_review'"
    )
    if dry_run:
        with get_db(readonly=True) as conn:
            rows = conn.execute(query_sql, clean_names).fetchall()
        return {"affected_count": len(rows), "people": clean_names, "dry_run": True}

    with get_db() as conn:
        rows = conn.execute(query_sql, clean_names).fetchall()
        affected = [(r[0], r[1], float(r[2] or 0.0)) for r in rows]

        audit_id = f"rev_{uuid.uuid4().hex[:10]}"
        now = _now_iso()
        for pname, path, sim in affected:
            conn.execute(
                "UPDATE person_scan_results SET match_status = 'rejected', updated_at = ? "
                "WHERE person_name = ? AND path = ? AND match_status = 'pending_review'",
                (now, pname, path),
            )
            conn.execute(
                "INSERT OR IGNORE INTO person_rejections(person_name, path, rejected_at) "
                "VALUES(?, ?, ?)",
                (pname, path, now),
            )
        conn.execute(
            "INSERT INTO review_audit_log(audit_id, person_name, action_type, affected_count, affected_items_json, undone, created_at) "
            "VALUES(?, ?, 'reject_pending', ?, ?, 0, ?)",
            (audit_id, ",".join(clean_names), len(affected), json.dumps(affected), now),
        )
        return {"affected_count": len(affected), "audit_id": audit_id, "people": clean_names}


def undo_review_action(audit_id: str) -> Dict[str, Any]:
    """Restore prior state (pending_review / skipped / confirmed / rejected) from review_audit_log."""
    with get_db() as conn:
        row = conn.execute(
            "SELECT action_type, affected_items_json, undone FROM review_audit_log WHERE audit_id = ?",
            (audit_id,),
        ).fetchone()
        if not row:
            raise ValueError(f"Audit ID {audit_id} not found")
        if int(row[2]) == 1:
            return {"ok": True, "audit_id": audit_id, "restored_count": 0, "already_undone": True}
        items = json.loads(row[1] or "[]")
        now = _now_iso()
        restored = 0
        restored_items: List[Dict[str, Any]] = []
        for entry in items:
            if isinstance(entry, dict):
                pname = str(entry.get("person_name", ""))
                path = str(entry.get("path", ""))
                face_idx = int(entry.get("face_idx", 0))
                review_id = entry.get("review_id")
                prev_status = str(entry.get("prev_status") or "pending_review")
                had_pm = bool(entry.get("had_person_media", False))
                had_rej = bool(entry.get("had_rejection", False))
                existed = bool(entry.get("row_existed", True))
                if not existed and review_id is not None:
                    cur = conn.execute("DELETE FROM person_scan_results WHERE rowid = ?", (int(review_id),))
                elif review_id is not None:
                    cur = conn.execute(
                        "UPDATE person_scan_results SET match_status = ?, updated_at = ? WHERE rowid = ?",
                        (prev_status, now, int(review_id)),
                    )
                else:
                    cur = conn.execute(
                        "UPDATE person_scan_results SET match_status = ?, updated_at = ? "
                        "WHERE person_name = ? AND path = ? AND COALESCE(face_idx, 0) = ?",
                        (prev_status, now, pname, path, face_idx),
                    )
                restored += max(1, cur.rowcount or 0)
                if had_pm:
                    conn.execute("INSERT OR IGNORE INTO people(name) VALUES(?)", (pname,))
                    conn.execute("INSERT OR IGNORE INTO person_media(path, name) VALUES(?, ?)", (path, pname))
                else:
                    other_conf = conn.execute(
                        "SELECT 1 FROM person_scan_results WHERE person_name = ? AND path = ? "
                        "AND match_status IN ('confirmed', 'auto_assigned') LIMIT 1",
                        (pname, path),
                    ).fetchone()
                    if not other_conf:
                        conn.execute("DELETE FROM person_media WHERE name = ? AND path = ?", (pname, path))
                if had_rej:
                    conn.execute("INSERT OR IGNORE INTO person_rejections(person_name, path, rejected_at) VALUES(?, ?, ?)", (pname, path, now))
                else:
                    conn.execute("DELETE FROM person_rejections WHERE person_name = ? AND path = ?", (pname, path))
                restored_items.append({"review_id": review_id, "person_name": pname, "path": path, "face_idx": face_idx, "restored_status": prev_status})
            else:
                pname, path, _sim = entry
                cur = conn.execute(
                    "UPDATE person_scan_results SET match_status = 'pending_review', updated_at = ? "
                    "WHERE person_name = ? AND path = ? AND match_status = 'rejected'",
                    (now, pname, path),
                )
                if cur.rowcount > 0:
                    restored += cur.rowcount
                    conn.execute(
                        "DELETE FROM person_rejections WHERE person_name = ? AND path = ?",
                        (pname, path),
                    )
                    restored_items.append({"person_name": pname, "path": path, "restored_status": "pending_review"})
        conn.execute("UPDATE review_audit_log SET undone = 1 WHERE audit_id = ?", (audit_id,))
    return {"ok": True, "audit_id": audit_id, "restored_count": restored, "restored_items": restored_items}


def reset_pending_decisions(person_names: List[str]) -> Dict[str, Any]:
    """Reset pending_review and rejected decisions so selected people can be rescanned cleanly."""
    clean_names = [p.strip() for p in person_names if p and p.strip()]
    if not clean_names:
        return {"reset_count": 0}
    with get_db() as conn:
        ph = ",".join("?" for _ in clean_names)
        cur = conn.execute(
            f"DELETE FROM person_scan_results WHERE person_name IN ({ph}) AND match_status IN ('pending_review', 'rejected')",
            clean_names,
        )
        conn.execute(
            f"DELETE FROM person_rejections WHERE person_name IN ({ph})",
            clean_names,
        )
        return {"reset_count": cur.rowcount, "people": clean_names}


def export_review_summary(person_names: Optional[List[str]], out_path: Path) -> Path:
    summary = get_global_pending_review_summary()
    if person_names:
        s = set(person_names)
        summary = [x for x in summary if x["person_name"] in s]
    out_path.write_text(json.dumps({"generated_at": _now_iso(), "people": summary}, indent=2), encoding="utf-8")
    return out_path


def resolve_scan_scope_paths(scope_cfg: Dict[str, Any], person_name: Optional[str] = None) -> List[Tuple[int, str, str, int, int]]:
    """Resolve ScanScopeConfig into eligible (media_id, path, kind, stamp, size) rows."""
    scope_type = str(scope_cfg.get("scope_type") or "entire_library")
    targets = [str(t) for t in (scope_cfg.get("targets") or [])]
    include_sub = bool(scope_cfg.get("include_subfolders", True))
    media_kind = str(scope_cfg.get("media_kind") or "both")  # both | photo | video

    if scope_type not in ("entire_library", "rescan_all", "unprocessed", "pending_review", "failed_media"):
        if scope_type == "person_album":
            if not targets and not person_name:
                return []
        elif not targets:
            return []

    with get_db(readonly=True) as conn:
        base_sql = "SELECT m.id, m.path, m.kind, COALESCE(m.stamp, 0), COALESCE(m.size, 0) FROM media m WHERE m.hidden = 0"
        params: List[Any] = []
        if media_kind in ("photo", "video"):
            base_sql += " AND m.kind = ?"
            params.append(media_kind)

        rows = conn.execute(base_sql + " ORDER BY m.date DESC", params).fetchall()

        if scope_type == "folders" and targets:
            norm_targets = [t.strip("/") for t in targets]
            filtered = []
            for r in rows:
                p = str(r[1]).strip("/")
                parent = str(Path(p).parent).replace("\\", "/")
                if include_sub:
                    if any(p == t or p.startswith(t + "/") for t in norm_targets):
                        filtered.append(r)
                else:
                    if parent in norm_targets:
                        filtered.append(r)
            rows = filtered
        elif scope_type == "albums" and targets:
            ph = ",".join("?" for _ in targets)
            alb_paths = {
                r[0]
                for r in conn.execute(
                    f"SELECT am.path FROM album_media am "
                    f"LEFT JOIN albums a ON a.id = am.album_id "
                    f"WHERE a.name IN ({ph}) OR CAST(am.album_id AS TEXT) IN ({ph})",
                    targets + targets,
                ).fetchall()
            }
            rows = [r for r in rows if r[1] in alb_paths]
        elif scope_type == "person_album" and (targets or person_name):
            pnames = targets or ([person_name] if person_name else [])
            ph = ",".join("?" for _ in pnames)
            pm_paths = {r[0] for r in conn.execute(f"SELECT path FROM person_media WHERE name IN ({ph})", pnames).fetchall()}
            rows = [r for r in rows if r[1] in pm_paths]
        elif scope_type == "person_group" and targets:
            ph = ",".join("?" for _ in targets)
            mem_rows = conn.execute(
                f"SELECT member_type, member_name, is_private FROM person_group_members WHERE group_id IN ({ph})",
                targets,
            ).fetchall()
            g_paths = set()
            for mtype, mname, is_priv in mem_rows:
                if is_priv:
                    continue
                if mtype == "person":
                    g_paths.update(r[0] for r in conn.execute("SELECT path FROM person_media WHERE name = ?", (mname,)).fetchall())
                else:
                    g_paths.update(
                        r[0]
                        for r in conn.execute(
                            "SELECT am.path FROM album_media am LEFT JOIN albums a ON a.id = am.album_id WHERE a.name = ? OR CAST(am.album_id AS TEXT) = ?",
                            (mname, mname),
                        ).fetchall()
                    )
            rows = [r for r in rows if r[1] in g_paths]
        elif scope_type == "selected_media" and targets:
            tset = set(targets)
            rows = [r for r in rows if r[1] in tset]
        elif scope_type == "unprocessed" and person_name:
            done = {r[0] for r in conn.execute("SELECT path FROM person_scan_results WHERE person_name = ?", (person_name,)).fetchall()}
            rows = [r for r in rows if r[1] not in done]
        elif scope_type == "pending_review" and person_name:
            pend = {
                r[0] for r in conn.execute(
                    "SELECT path FROM person_scan_results WHERE person_name = ? AND match_status = 'pending_review'",
                    (person_name,),
                ).fetchall()
            }
            rows = [r for r in rows if r[1] in pend]
        elif scope_type == "failed_media":
            bad = {
                r[0] for r in conn.execute(
                    "SELECT path FROM media_health WHERE status IN ('Suspected corruption', 'Confirmed corruption')"
                ).fetchall()
            }
            rows = [r for r in rows if r[1] in bad]

        return [(int(r[0]), str(r[1]), str(r[2]), int(r[3]), int(r[4])) for r in rows]


def estimate_scan_scope(scope_cfg: Dict[str, Any], person_name: Optional[str] = None) -> Dict[str, int]:
    rows = resolve_scan_scope_paths(scope_cfg, person_name=person_name)
    photos = sum(1 for r in rows if r[2] != "video")
    videos = sum(1 for r in rows if r[2] == "video")
    return {"total_files": len(rows), "photos": photos, "videos": videos}
