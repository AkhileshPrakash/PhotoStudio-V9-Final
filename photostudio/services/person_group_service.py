"""Optional Person Groups, Physical Folder Organization & Shared AI Identity Service."""
from __future__ import annotations

import datetime
import json
import shutil
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from ..core.config import SOURCE_DIR
from ..core.database import get_db


def _now_iso() -> str:
    return datetime.datetime.now().isoformat(timespec="seconds")


def create_person_group(name: str, cover_media_path: Optional[str] = None) -> Dict[str, Any]:
    """Explicitly create an optional Person Group (never auto-created by name/AI)."""
    clean = name.strip()
    if not clean:
        raise ValueError("Group name cannot be empty")
    gid = f"grp_{uuid.uuid4().hex[:10]}"
    now = _now_iso()
    with get_db() as conn:
        conn.execute(
            "INSERT INTO person_groups(group_id, name, cover_media_path, shared_ai_approved, created_at, updated_at) "
            "VALUES(?, ?, ?, 0, ?, ?)",
            (gid, clean, cover_media_path, now, now),
        )
    return {"group_id": gid, "name": clean, "cover_media_path": cover_media_path}


def rename_person_group(group_id: str, new_name: str) -> None:
    clean = new_name.strip()
    if not clean:
        raise ValueError("Group name cannot be empty")
    with get_db() as conn:
        conn.execute(
            "UPDATE person_groups SET name = ?, updated_at = ? WHERE group_id = ?",
            (clean, _now_iso(), group_id),
        )


def set_group_cover(group_id: str, cover_media_path: Optional[str]) -> None:
    with get_db() as conn:
        conn.execute(
            "UPDATE person_groups SET cover_media_path = ?, updated_at = ? WHERE group_id = ?",
            (cover_media_path, _now_iso(), group_id),
        )


def add_member_to_group(
    group_id: str,
    member_type: str,
    member_name: str,
    is_private: bool = False,
) -> Dict[str, Any]:
    if member_type not in ("person", "album"):
        raise ValueError("member_type must be 'person' or 'album'")
    clean = member_name.strip()
    now = _now_iso()
    with get_db() as conn:
        max_ord = conn.execute(
            "SELECT COALESCE(MAX(sort_order), -1) FROM person_group_members WHERE group_id = ?",
            (group_id,),
        ).fetchone()[0]
        conn.execute(
            "INSERT OR IGNORE INTO person_group_members(group_id, member_type, member_name, sort_order, is_private, added_at) "
            "VALUES(?, ?, ?, ?, ?, ?)",
            (group_id, member_type, clean, int(max_ord) + 1, 1 if is_private else 0, now),
        )
        conn.execute("UPDATE person_groups SET updated_at = ? WHERE group_id = ?", (now, group_id))
    return {"group_id": group_id, "member_type": member_type, "member_name": clean, "is_private": is_private}


def create_sub_album_in_group(group_id: str, album_name: str, is_private: bool = False) -> Dict[str, Any]:
    clean = album_name.strip()
    if not clean:
        raise ValueError("Album name cannot be empty")
    with get_db() as conn:
        conn.execute("INSERT OR IGNORE INTO albums(name) VALUES(?)", (clean,))
    return add_member_to_group(group_id, "album", clean, is_private=is_private)


def move_sub_album(member_id: int, target_group_id: str) -> None:
    now = _now_iso()
    with get_db() as conn:
        max_ord = conn.execute(
            "SELECT COALESCE(MAX(sort_order), -1) FROM person_group_members WHERE group_id = ?",
            (target_group_id,),
        ).fetchone()[0]
        conn.execute(
            "UPDATE person_group_members SET group_id = ?, sort_order = ? WHERE id = ?",
            (target_group_id, int(max_ord) + 1, member_id),
        )
        conn.execute("UPDATE person_groups SET updated_at = ? WHERE group_id = ?", (now, target_group_id))


def remove_member_from_group(group_id: str, member_type: str, member_name: str) -> None:
    with get_db() as conn:
        conn.execute(
            "DELETE FROM person_group_members WHERE group_id = ? AND member_type = ? AND member_name = ?",
            (group_id, member_type, member_name),
        )
        conn.execute("UPDATE person_groups SET updated_at = ? WHERE group_id = ?", (_now_iso(), group_id))


def ungroup_person_group(group_id: str) -> None:
    """Remove group and membership links without deleting any person, album, or media."""
    with get_db() as conn:
        conn.execute("DELETE FROM person_group_members WHERE group_id = ?", (group_id,))
        conn.execute("DELETE FROM person_groups WHERE group_id = ?", (group_id,))


def reorder_group_members(group_id: str, ordered_member_ids: List[int]) -> None:
    with get_db() as conn:
        for idx, mid in enumerate(ordered_member_ids):
            conn.execute(
                "UPDATE person_group_members SET sort_order = ? WHERE id = ? AND group_id = ?",
                (idx, int(mid), group_id),
            )
        conn.execute("UPDATE person_groups SET updated_at = ? WHERE group_id = ?", (_now_iso(), group_id))


def list_person_groups() -> List[Dict[str, Any]]:
    with get_db(readonly=True) as conn:
        groups = conn.execute(
            "SELECT group_id, name, cover_media_path, shared_ai_approved, shared_ai_person_id, created_at, updated_at "
            "FROM person_groups ORDER BY name ASC"
        ).fetchall()
        out = []
        for gid, name, cover, shared_ok, shared_pid, ca, ua in groups:
            members = conn.execute(
                "SELECT id, member_type, member_name, sort_order, is_private, added_at "
                "FROM person_group_members WHERE group_id = ? ORDER BY sort_order ASC, id ASC",
                (gid,),
            ).fetchall()
            out.append({
                "group_id": gid,
                "name": name,
                "cover_media_path": cover,
                "shared_ai_approved": bool(shared_ok),
                "shared_ai_person_id": shared_pid,
                "created_at": ca,
                "updated_at": ua,
                "members": [
                    {
                        "id": m[0],
                        "member_type": m[1],
                        "member_name": m[2],
                        "sort_order": m[3],
                        "is_private": bool(m[4]),
                        "added_at": m[5],
                    }
                    for m in members
                ],
            })
        return out


def get_group_combined_media(group_id: str, include_private: bool = False) -> List[Dict[str, Any]]:
    """Return combined media across group members, keeping private collections isolated unless authorized."""
    with get_db(readonly=True) as conn:
        members = conn.execute(
            "SELECT member_type, member_name, is_private FROM person_group_members WHERE group_id = ? ORDER BY sort_order ASC",
            (group_id,),
        ).fetchall()
        seen_paths = set()
        results = []
        for mtype, mname, is_priv in members:
            if is_priv and not include_private:
                continue
            if mtype == "person":
                rows = conn.execute(
                    "SELECT m.path, m.kind, m.date FROM person_media pm "
                    "JOIN media m ON m.path = pm.path WHERE pm.name = ? AND m.hidden = 0 ORDER BY m.date DESC",
                    (mname,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT m.path, m.kind, m.date FROM album_media am "
                    "JOIN media m ON m.path = am.path WHERE am.album = ? AND m.hidden = 0 ORDER BY m.date DESC",
                    (mname,),
                ).fetchall()
            for p, kind, dt in rows:
                if p not in seen_paths:
                    seen_paths.add(p)
                    results.append({"path": p, "kind": kind, "date": dt, "member_name": mname, "member_type": mtype})
        return results


def _collision_safe_dest(dest: Path) -> Path:
    if not dest.exists():
        return dest
    stem, suffix = dest.stem, dest.suffix
    idx = 1
    while True:
        cand = dest.with_name(f"{stem}_{idx}{suffix}")
        if not cand.exists():
            return cand
        idx += 1


def preview_group_folder_organization(
    group_id: str,
    base_dir: str = "Face_Sorted",
    include_private: bool = False,
) -> Dict[str, Any]:
    """Preview collision-safe physical folder organization without modifying files."""
    with get_db(readonly=True) as conn:
        grp = conn.execute("SELECT name FROM person_groups WHERE group_id = ?", (group_id,)).fetchone()
        if not grp:
            raise ValueError(f"Group {group_id} not found")
        gname = grp[0]
        members = conn.execute(
            "SELECT member_type, member_name, is_private FROM person_group_members WHERE group_id = ? ORDER BY sort_order ASC",
            (group_id,),
        ).fetchall()
        planned = []
        for mtype, mname, is_priv in members:
            if is_priv and not include_private:
                continue
            if mtype == "person":
                rows = conn.execute(
                    "SELECT m.path, m.kind FROM person_media pm JOIN media m ON m.path = pm.path WHERE pm.name = ? AND m.hidden = 0",
                    (mname,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT m.path, m.kind FROM album_media am JOIN media m ON m.path = am.path WHERE am.album = ? AND m.hidden = 0",
                    (mname,),
                ).fetchall()
            for rel_path, kind in rows:
                sub = "Videos" if kind == "video" else "Photos"
                safe_base = Path(base_dir).name or "Face_Sorted"
                safe_gname = Path(gname).name.replace("..", "_") or "Group"
                safe_mname = Path(mname).name.replace("..", "_") or "Member"
                safe_fname = Path(rel_path).name
                dst_rel = f"{safe_base}/{safe_gname}/{safe_mname}/{sub}/{safe_fname}"
                planned.append({
                    "source_rel": rel_path,
                    "dest_rel": dst_rel,
                    "member_name": mname,
                    "kind": kind,
                    "is_private": bool(is_priv),
                })
    return {"group_id": group_id, "group_name": gname, "planned_count": len(planned), "actions": planned}


def apply_group_folder_organization(
    group_id: str,
    base_dir: str = "Face_Sorted",
    include_private: bool = False,
) -> Dict[str, Any]:
    """Create collision-safe sorted copies under Face_Sorted/<Group>/<Member>/<Photos|Videos>, preserving originals with Undo."""
    prev = preview_group_folder_organization(group_id, base_dir=base_dir, include_private=include_private)
    op_id = f"org_{uuid.uuid4().hex[:10]}"
    executed = []
    try:
        for act in prev["actions"]:
            src = SOURCE_DIR / act["source_rel"]
            if not src.is_file():
                continue
            dst = _collision_safe_dest(SOURCE_DIR / act["dest_rel"])
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
            st_d = dst.stat()
            executed.append({
                "source_rel": act["source_rel"],
                "dest_rel": str(dst.relative_to(SOURCE_DIR)),
                "member_name": act["member_name"],
                "size": st_d.st_size,
                "mtime_ns": st_d.st_mtime_ns,
            })
    finally:
        if executed:
            with get_db() as conn:
                conn.execute(
                    "INSERT INTO folder_org_history(op_id, group_id, actions_json, undone, created_at) VALUES(?, ?, ?, 0, ?)",
                    (op_id, group_id, json.dumps(executed), _now_iso()),
                )
    return {"op_id": op_id, "copied_count": len(executed), "group_name": prev["group_name"]}


def undo_group_folder_organization(op_id: str) -> Dict[str, Any]:
    with get_db() as conn:
        row = conn.execute(
            "SELECT actions_json, undone FROM folder_org_history WHERE op_id = ?",
            (op_id,),
        ).fetchone()
        if not row:
            raise ValueError(f"Operation {op_id} not found")
        if int(row[1]) == 1:
            return {"op_id": op_id, "removed_count": 0, "already_undone": True}
        actions = json.loads(row[0] or "[]")
    removed = 0
    for act in actions:
        dst = SOURCE_DIR / act["dest_rel"]
        if dst.is_file():
            if "size" in act and "mtime_ns" in act:
                st_d = dst.stat()
                if st_d.st_size != act["size"] or st_d.st_mtime_ns != act["mtime_ns"]:
                    continue
            dst.unlink()
            removed += 1
    with get_db() as conn:
        conn.execute("UPDATE folder_org_history SET undone = 1 WHERE op_id = ?", (op_id,))
    return {"op_id": op_id, "removed_count": removed}


def preview_shared_ai_identity(group_id: str) -> Dict[str, Any]:
    """Audit all non-private person members in a group before optional shared AI identity merge."""
    from .profile_repair_service import audit_person_profile

    with get_db(readonly=True) as conn:
        members = conn.execute(
            "SELECT member_name, is_private FROM person_group_members "
            "WHERE group_id = ? AND member_type = 'person' ORDER BY sort_order ASC",
            (group_id,),
        ).fetchall()
    person_audits = []
    total_verified = 0
    total_suspicious = 0
    total_duplicates = 0
    for pname, is_priv in members:
        if is_priv:
            continue
        aud = audit_person_profile(pname)
        aud_clean = {k: v for k, v in aud.items() if k != "suspicious_items"}
        person_audits.append(aud_clean)
        total_verified += int(aud.get("manual_verified", 0))
        total_suspicious += int(aud.get("suspicious_count", 0))
        total_duplicates += int(aud.get("duplicate_refs", 0))
    return {
        "group_id": group_id,
        "member_audits": person_audits,
        "total_verified": total_verified,
        "total_suspicious": total_suspicious,
        "total_duplicates": total_duplicates,
    }


def approve_shared_ai_identity(group_id: str, primary_person_name: str) -> Dict[str, Any]:
    """Explicitly merge clean, verified, non-private embeddings into primary person after quarantining conflicts."""
    from .profile_repair_service import quarantine_contaminated_references

    with get_db(readonly=True) as conn:
        members = conn.execute(
            "SELECT member_name, is_private FROM person_group_members "
            "WHERE group_id = ? AND member_type = 'person'",
            (group_id,),
        ).fetchall()
        p_row = conn.execute("SELECT id FROM people WHERE name = ?", (primary_person_name,)).fetchone()
    if not p_row:
        raise ValueError(f"Primary person '{primary_person_name}' not found")
    if not any(pname == primary_person_name and not is_priv for pname, is_priv in members):
        raise ValueError(f"Primary person '{primary_person_name}' must be a non-private member of group '{group_id}'")
    primary_pid = int(p_row[0])

    quarantined_total = 0
    for pname, is_priv in members:
        if is_priv:
            continue
        qres = quarantine_contaminated_references(pname)
        quarantined_total += int(qres.get("quarantined_now", 0))

    merged_refs = 0
    skipped_dups = 0
    with get_db() as conn:
        existing_rows = conn.execute(
            "SELECT embedding FROM person_face_refs WHERE person_id = ? AND status = 'verified'",
            (primary_pid,),
        ).fetchall()
        existing_vecs = [np.frombuffer(r[0], dtype=np.float32) for r in existing_rows if r[0]]
        for pname, is_priv in members:
            if is_priv or pname == primary_person_name:
                continue
            src_rows = conn.execute(
                "SELECT source_path, media_kind, face_idx, x, y, w, h, det_score, quality_score, orientation, embedding, model_version "
                "FROM person_face_refs WHERE person_name = ? AND status = 'verified'",
                (pname,),
            ).fetchall()
            for sp, mk, fidx, x, y, w, h, ds, qs, ori, emb_b, mv in src_rows:
                if not emb_b:
                    continue
                vec = np.frombuffer(emb_b, dtype=np.float32)
                if existing_vecs and max(float(np.dot(vec, ev)) for ev in existing_vecs) >= 0.96:
                    skipped_dups += 1
                    continue
                cur = conn.execute(
                    "INSERT OR IGNORE INTO person_face_refs"
                    "(person_id, person_name, source_path, media_kind, face_idx, x, y, w, h, det_score, quality_score, orientation, embedding, status, model_version, created_at) "
                    "VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'verified', ?, ?)",
                    (primary_pid, primary_person_name, sp, mk, fidx, x, y, w, h, ds, qs, ori, emb_b, mv, _now_iso()),
                )
                if cur.rowcount == 1:
                    existing_vecs.append(vec)
                    merged_refs += 1
        conn.execute(
            "UPDATE person_groups SET shared_ai_approved = 1, shared_ai_person_id = ?, updated_at = ? WHERE group_id = ?",
            (primary_pid, _now_iso(), group_id),
        )
    return {
        "group_id": group_id,
        "primary_person": primary_person_name,
        "quarantined_before_merge": quarantined_total,
        "merged_refs": merged_refs,
        "skipped_duplicates": skipped_dups,
    }
