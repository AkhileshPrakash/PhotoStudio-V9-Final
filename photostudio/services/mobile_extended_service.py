"""Extended Mobile API Services: Albums, People/AI, Signed APK Distribution, SSE Events & Security."""
from __future__ import annotations

import datetime
import hashlib
import hmac
import json
import secrets
import shutil
import threading
import time
import uuid
import zipfile
from collections import deque
from pathlib import Path
from typing import Any, Deque, Dict, List, Optional

from ..core import config as _cfg
from ..core.config import BUILD_VERSION
from ..core.database import get_db
from .mobile_sync_service import _collision_safe_path, is_private_media, record_mobile_change, safe_resolve_source_path


def _resolve_person_name(person_name: str = "", person_id: Optional[int] = None) -> str:
    clean = str(person_name or "").strip()
    if clean:
        return clean
    if person_id is not None:
        with get_db(readonly=True) as conn:
            row = conn.execute(
                "SELECT name FROM people WHERE COALESCE(person_id, rowid) = ? OR rowid = ? LIMIT 1",
                (int(person_id), int(person_id)),
            ).fetchone()
            if row and row[0]:
                return str(row[0])
    return ""


def _resolve_media_paths(paths: List[str], media_ids: Optional[List[int]] = None) -> List[str]:
    out = [str(p) for p in (paths or []) if p]
    if media_ids:
        clean_ids = [int(mid) for mid in media_ids if mid is not None]
        if clean_ids:
            ph = ",".join("?" for _ in clean_ids)
            with get_db(readonly=True) as conn:
                rows = conn.execute(f"SELECT path FROM media WHERE id IN ({ph})", clean_ids).fetchall()
            out.extend(str(r[0]) for r in rows if r and r[0])
    return list(dict.fromkeys(out))


def _now_iso() -> str:
    return datetime.datetime.now().isoformat(timespec="seconds")


# ── Bounded Live Event Buffer (SSE + Cursor Fallback) ───────────────────────

_EVENT_LOCK = threading.Lock()
_EVENT_SEQ = 0
_EVENT_RING: Deque[Dict[str, Any]] = deque(maxlen=500)


def publish_mobile_event(event_type: str, data: Dict[str, Any]) -> int:
    """Publish a lightweight, non-private delta event into the bounded ring buffer."""
    global _EVENT_SEQ
    with _EVENT_LOCK:
        _EVENT_SEQ += 1
        ev = {
            "seq": _EVENT_SEQ,
            "event": event_type,
            "ts": _now_iso(),
            "data": data,
        }
        _EVENT_RING.append(ev)
        return _EVENT_SEQ


def get_events_since(last_seq: int = 0) -> List[Dict[str, Any]]:
    with _EVENT_LOCK:
        ls = int(last_seq)
        if ls > 0 and _EVENT_RING and ls < _EVENT_RING[0]["seq"] - 1:
            return [{
                "seq": _EVENT_SEQ,
                "event": "resync_required",
                "ts": _now_iso(),
                "data": {"min_seq": _EVENT_RING[0]["seq"], "requested_seq": ls},
            }]
        return [dict(e) for e in _EVENT_RING if e["seq"] > ls]


# ── Per-Device Rate Limiter & Short-Lived Private Unlock Sessions ───────────

_RATE_LOCK = threading.Lock()
_RATE_WINDOWS: Dict[str, Deque[float]] = {}
_PRIVATE_SESSIONS: Dict[str, tuple[str, float]] = {}  # device_id -> (token_hash, exp_monotonic)


def check_mobile_rate_limit(device_id: str, max_reqs: int = 120, window_sec: float = 5.0) -> bool:
    effective_max = max(max_reqs, 2400) if device_id == "desktop_local_ui" else max_reqs
    now = time.monotonic()
    with _RATE_LOCK:
        dq = _RATE_WINDOWS.setdefault(device_id, deque())
        while dq and (now - dq[0]) > window_sec:
            dq.popleft()
        if len(dq) >= effective_max:
            return False
        dq.append(now)
        return True


def create_private_unlock_session(device_id: str, ttl_sec: int = 300) -> Dict[str, Any]:
    tok = secrets.token_urlsafe(24)
    tok_h = hashlib.sha256(tok.encode("utf-8")).hexdigest()
    exp = time.monotonic() + ttl_sec
    with _RATE_LOCK:
        _PRIVATE_SESSIONS[device_id] = (tok_h, exp)
    return {"private_session_token": tok, "expires_in_sec": ttl_sec}


def verify_private_unlock_session(device_id: str, token: str) -> bool:
    if not token:
        return False
    tok_h = hashlib.sha256(token.encode("utf-8")).hexdigest()
    with _RATE_LOCK:
        entry = _PRIVATE_SESSIONS.get(device_id)
        if not entry:
            return False
        if time.monotonic() > entry[1]:
            _PRIVATE_SESSIONS.pop(device_id, None)
            return False
        return hmac.compare_digest(entry[0], tok_h)


# ── Albums, Folders, People Groups, AI References & Subscriptions ───────────

def mobile_album_items(
    action: str,
    album_name: str = "",
    paths: Optional[List[str]] = None,
    album_id: Optional[int] = None,
    media_ids: Optional[List[int]] = None,
) -> Dict[str, Any]:
    """Add or remove media from a logical album without deleting original files."""
    clean_album = str(album_name or "").strip()
    with get_db() as conn:
        if album_id is not None and not clean_album:
            r_alb = conn.execute("SELECT id, name FROM albums WHERE id = ?", (int(album_id),)).fetchone()
            if r_alb:
                clean_album = str(r_alb[1])
            elif action == "add":
                raise ValueError(f"Album ID {album_id} not found")
        if not clean_album:
            raise ValueError("Album name or album_id required")
        resolved_paths = _resolve_media_paths(list(paths or []), media_ids=media_ids)
        clean_paths = [p for p in resolved_paths if p and not is_private_media(p)]
        if action == "add":
            conn.execute("INSERT OR IGNORE INTO albums(name) VALUES(?)", (clean_album,))
        row = conn.execute("SELECT id FROM albums WHERE name = ?", (clean_album,)).fetchone()
        if not row:
            return {"status": "ok", "ok": True, "album_id": int(album_id or 0), "album": clean_album, "item_count": 0, "updated_count": 0, "affected": 0}
        aid = int(row[0])
        if action == "add":
            conn.executemany(
                "INSERT OR IGNORE INTO album_media(album_id, path) VALUES(?, ?)",
                [(aid, p) for p in clean_paths],
            )
        elif action == "remove":
            conn.executemany(
                "DELETE FROM album_media WHERE album_id = ? AND path = ?",
                [(aid, p) for p in clean_paths],
            )
        else:
            raise ValueError("action must be 'add' or 'remove'")
        cnt_row = conn.execute("SELECT COUNT(*) FROM album_media WHERE album_id = ?", (aid,)).fetchone()
        total_cnt = int(cnt_row[0] or 0) if cnt_row else 0
    record_mobile_change("album", clean_album, action)
    publish_mobile_event("sync_change", {"entity": "album", "name": clean_album, "action": action, "count": len(clean_paths)})
    return {
        "status": "ok",
        "ok": True,
        "album_id": aid,
        "album": clean_album,
        "action": action,
        "item_count": total_cnt,
        "updated_count": len(clean_paths),
        "count": len(clean_paths),
    }


def mobile_move_media(
    paths: Optional[List[str]] = None,
    dest_folder: str = "",
    media_ids: Optional[List[int]] = None,
) -> Dict[str, Any]:
    """Safely move authorized non-private media into dest_folder under SOURCE_DIR."""
    clean_dest = str(dest_folder or "").strip().strip("/")
    resolved_paths = _resolve_media_paths(list(paths or []), media_ids=media_ids)
    dest_root = safe_resolve_source_path(clean_dest)
    dest_root.mkdir(parents=True, exist_ok=True)
    moved_pairs = []
    try:
        for rel in resolved_paths:
            if is_private_media(rel):
                continue
            src = safe_resolve_source_path(rel)
            if not src.is_file():
                continue
            target = _collision_safe_path(dest_root / src.name)
            shutil.move(str(src), str(target))
            new_rel = str(target.relative_to(_cfg.SOURCE_DIR)).replace("\\", "/")
            moved_pairs.append((rel, new_rel, src, target))
    except Exception:
        for _, _, orig_src, cur_target in reversed(moved_pairs):
            try:
                if cur_target.exists():
                    shutil.move(str(cur_target), str(orig_src))
            except Exception:
                pass
        raise
    moved = [(a, b) for a, b, _, _ in moved_pairs]
    if moved:
        with get_db() as conn:
            for old_r, new_r in moved:
                conn.execute("UPDATE media SET path = ? WHERE path = ?", (new_r, old_r))
                conn.execute("UPDATE person_media SET path = ? WHERE path = ?", (new_r, old_r))
                conn.execute("UPDATE album_media SET path = ? WHERE path = ?", (new_r, old_r))
                for tbl in ("face_embeddings", "pending_reviews"):
                    try:
                        conn.execute(f"UPDATE {tbl} SET path = ? WHERE path = ?", (new_r, old_r))
                    except Exception:
                        pass
            try:
                conn.execute(
                    "INSERT INTO audit_log(actor, action, target, detail, created_at) VALUES(?, ?, ?, ?, ?)",
                    ("mobile", "media_moved", clean_dest, json.dumps([{"from": a, "to": b} for a, b in moved]), _now_iso()),
                )
            except Exception:
                pass
        publish_mobile_event("sync_change", {"entity": "media", "action": "moved", "count": len(moved)})
    return {
        "status": "ok",
        "ok": True,
        "moved": len(moved),
        "moved_items": [{"from": a, "to": b} for a, b in moved],
        "target_folder": clean_dest,
    }


def _resolve_group_string_id(group_id_val: Any) -> str:
    raw = str(group_id_val or "").strip()
    if raw.isdigit():
        with get_db(readonly=True) as conn:
            row = conn.execute("SELECT group_id FROM person_groups WHERE rowid = ?", (int(raw),)).fetchone()
            if row:
                return str(row[0])
    return raw


def mobile_list_person_groups() -> List[Dict[str, Any]]:
    from . import person_group_service as pgs
    groups = pgs.list_person_groups()
    with get_db(readonly=True) as conn:
        gid_to_rowid = {r[0]: int(r[1]) for r in conn.execute("SELECT group_id, rowid FROM person_groups").fetchall()}
        pname_to_pid = {r[0]: int(r[1]) for r in conn.execute("SELECT name, COALESCE(person_id, rowid) FROM people").fetchall()}
    out = []
    for g in groups:
        gd = dict(g)
        gid = str(gd.get("group_id") or "")
        members = gd.get("members") or []
        pids = [pname_to_pid[m["member_name"]] for m in members if m.get("member_type") == "person" and m.get("member_name") in pname_to_pid]
        sub_cnt = sum(1 for m in members if m.get("member_type") == "album")
        gd["id"] = gid_to_rowid.get(gid, 0)
        gd["person_ids"] = pids
        gd["sub_album_count"] = sub_cnt
        out.append(gd)
    return out


def mobile_manage_person_groups(action: str, body: Dict[str, Any]) -> Dict[str, Any]:
    from . import person_group_service as pgs
    if action == "list":
        return {"groups": mobile_list_person_groups()}
    if action == "create":
        res = pgs.create_person_group(str(body.get("name", "")), body.get("cover_media_path"))
        gid = str(res["group_id"])
        pids: List[int] = []
        for raw_p in (body.get("person_ids") or []):
            if raw_p is None:
                continue
            sval = str(raw_p).strip()
            if not sval:
                continue
            if sval.isdigit():
                pid = int(sval)
                pname = _resolve_person_name("", person_id=pid)
                pids.append(pid)
            else:
                pname = _resolve_person_name(sval)
            if pname:
                pgs.add_member_to_group(gid, "person", pname, False)
        for item in mobile_list_person_groups():
            if item.get("group_id") == gid:
                return item
        return {"id": 0, "name": res["name"], "person_ids": pids, "sub_album_count": 0, **res}
    if action == "rename":
        gid = _resolve_group_string_id(body.get("group_id"))
        new_n = str(body.get("new_name") or body.get("name") or "")
        pgs.rename_person_group(gid, new_n)
        for item in mobile_list_person_groups():
            if item.get("group_id") == gid:
                return {"ok": True, **item}
        return {"ok": True, "id": 0, "name": new_n, "person_ids": [], "sub_album_count": 0}
    if action == "assign":
        gid = _resolve_group_string_id(body.get("group_id"))
        pids = []
        for raw_p in (body.get("person_ids") or []):
            if raw_p is None:
                continue
            sval = str(raw_p).strip()
            if not sval:
                continue
            if sval.isdigit():
                pid = int(sval)
                pname = _resolve_person_name("", person_id=pid)
                pids.append(pid)
            else:
                pname = _resolve_person_name(sval)
            if pname:
                pgs.add_member_to_group(gid, "person", pname, False)
        for item in mobile_list_person_groups():
            if item.get("group_id") == gid:
                return {"ok": True, **item}
        return {"ok": True, "id": 0, "name": str(body.get("name") or ""), "person_ids": pids, "sub_album_count": 0}
    if action == "add_member":
        return pgs.add_member_to_group(_resolve_group_string_id(body["group_id"]), str(body["member_type"]), str(body["member_name"]), bool(body.get("is_private", False)))
    if action == "remove_member":
        pgs.remove_member_from_group(_resolve_group_string_id(body["group_id"]), str(body["member_type"]), str(body["member_name"]))
        return {"ok": True}
    if action == "create_sub_album":
        return pgs.create_sub_album_in_group(_resolve_group_string_id(body["group_id"]), str(body["album_name"]), bool(body.get("is_private", False)))
    if action in ("ungroup", "delete"):
        gid = _resolve_group_string_id(body["group_id"])
        pgs.ungroup_person_group(gid)
        return {"ok": True, "id": 0, "name": "", "person_ids": [], "sub_album_count": 0}
    raise ValueError(f"Unsupported group action: {action}")


def mobile_list_person_references(person_name: str = "", person_id: Optional[int] = None) -> List[Dict[str, Any]]:
    pname = _resolve_person_name(person_name, person_id=person_id)
    if not pname:
        return []
    with get_db(readonly=True) as conn:
        p_row = conn.execute("SELECT COALESCE(person_id, rowid) FROM people WHERE name = ?", (pname,)).fetchone()
        pid = int(p_row[0]) if p_row and p_row[0] is not None else int(person_id or 0)
        rows = conn.execute(
            "SELECT r.id, r.source_path, r.face_idx, r.x, r.y, r.w, r.h, r.quality_score, r.status, r.created_at, "
            "COALESCE(r.media_id, (SELECT m.id FROM media m WHERE m.path = r.source_path LIMIT 1), 0), COALESCE(r.quarantined, 0) "
            "FROM person_face_refs r "
            "WHERE r.person_name = ? "
            "AND NOT EXISTS (SELECT 1 FROM private_media pm WHERE pm.path = r.source_path) "
            "ORDER BY r.id DESC LIMIT 300",
            (pname,),
        ).fetchall()
    return [
        {
            "ref_id": r[0],
            "reference_id": r[0],
            "person_id": pid,
            "media_id": int(r[10] or 0),
            "source_path": r[1],
            "face_idx": r[2],
            "box": [r[3], r[4], r[5], r[6]],
            "quality_score": r[7],
            "confidence": float(r[7] or 0.0),
            "verified": str(r[8]) == "verified",
            "quarantined": bool(r[11]) or str(r[8]) == "quarantined",
            "status": r[8],
            "created_at": r[9],
        }
        for r in rows
    ]


def mobile_manage_person_reference(action: str, body: Dict[str, Any]) -> Dict[str, Any]:
    """Add exact face_idx from a group photo or quarantine/remove a reference (never learns all faces)."""
    person_name = _resolve_person_name(str(body.get("person_name", "")), body.get("person_id"))
    if not person_name:
        raise ValueError("person_name or person_id required")
    if action == "add":
        rel_path = str(body.get("source_path", "")).strip()
        if not rel_path and body.get("media_id") is not None:
            resolved = _resolve_media_paths([], [int(body["media_id"])])
            rel_path = resolved[0] if resolved else ""
        if is_private_media(rel_path):
            raise PermissionError("Private media cannot be added via standard mobile endpoint")
        face_idx = int(body.get("face_idx") if body.get("face_idx") is not None else 0)
        with get_db() as conn:
            p_row = conn.execute("SELECT COALESCE(person_id, rowid) FROM people WHERE name = ?", (person_name,)).fetchone()
            if not p_row:
                raise ValueError(f"Person '{person_name}' not found")
            fe = conn.execute(
                "SELECT x, y, w, h, landmarks_json, quality_score, orientation, video_timestamp, embedding, model_version, media_id "
                "FROM face_embeddings WHERE path = ? AND face_idx = ?",
                (rel_path, face_idx),
            ).fetchone()
            if not fe:
                raise ValueError(f"Detected face_idx={face_idx} not found in cache for {rel_path}")
            now_ts = _now_iso()
            conn.execute(
                "INSERT OR REPLACE INTO person_face_refs"
                "(person_id, person_name, source_path, face_idx, x, y, w, h, landmarks_json, "
                "quality_score, orientation, video_timestamp, match_score, embedding, status, "
                "model_version, created_at, updated_at, provenance, quarantined, media_id) "
                "VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1.0, ?, 'verified', ?, ?, ?, 'manual_picker', 0, ?)",
                (
                    p_row[0], person_name, rel_path, face_idx,
                    fe[0], fe[1], fe[2], fe[3], fe[4] or "[]",
                    fe[5], fe[6] or "front", fe[7] or 0.0, fe[8], fe[9] or "",
                    now_ts, now_ts, fe[10],
                ),
            )
            ref_row = conn.execute("SELECT last_insert_rowid()").fetchone()
            ref_id = int(ref_row[0]) if ref_row else 0
        return {
            "ok": True, "action": "added", "reference_id": ref_id, "ref_id": ref_id,
            "person_id": int(p_row[0]), "person_name": person_name,
            "media_id": int(fe[10] or body.get("media_id") or 0),
            "source_path": rel_path, "face_idx": face_idx, "verified": True, "quarantined": False,
        }
    if action in ("quarantine", "remove", "verify"):
        ref_id = int(body.get("reference_id") if body.get("reference_id") is not None else body["ref_id"])
        new_st = "quarantined" if action == "quarantine" else ("verified" if action == "verify" else "removed")
        with get_db() as conn:
            conn.execute(
                "UPDATE person_face_refs SET status = ?, quarantined = ? WHERE id = ? AND person_name = ?",
                (new_st, 1 if action == "quarantine" else 0, ref_id, person_name),
            )
            p_row = conn.execute("SELECT COALESCE(person_id, rowid) FROM people WHERE name = ?", (person_name,)).fetchone()
            r_row = conn.execute("SELECT COALESCE(media_id, 0), face_idx FROM person_face_refs WHERE id = ?", (ref_id,)).fetchone()
        return {
            "ok": True, "action": new_st, "reference_id": ref_id, "ref_id": ref_id,
            "person_id": int(p_row[0]) if p_row else 0,
            "media_id": int(r_row[0]) if r_row else 0,
            "face_idx": int(r_row[1]) if r_row else 0,
            "verified": new_st == "verified",
            "quarantined": new_st == "quarantined",
        }
    raise ValueError("action must be add, quarantine, verify, or remove")


def mobile_verify_person_profile(person_name: str = "", person_id: Optional[int] = None) -> Dict[str, Any]:
    pname = _resolve_person_name(person_name, person_id=person_id)
    if not pname:
        raise ValueError("person_name or person_id required")
    from .person_ai_service import build_person_references
    from .profile_repair_service import audit_person_profile, quarantine_contaminated_references
    q_res = quarantine_contaminated_references(pname)
    b_res = build_person_references(pname, mode="quick_update")
    aud = audit_person_profile(pname)
    with get_db(readonly=True) as conn:
        p_row = conn.execute("SELECT COALESCE(person_id, rowid) FROM people WHERE name = ?", (pname,)).fetchone()
    pid = int(p_row[0]) if p_row else int(person_id or 0)
    q_cnt = int(q_res.get("quarantined_now", 0))
    u_refs = int(b_res.get("usable_refs", 0))
    return {
        "status": "ok",
        "person_id": pid,
        "person_name": pname,
        "quarantined_now": q_cnt,
        "quarantined_count": q_cnt,
        "usable_refs": u_refs,
        "rebuilt_embeddings": u_refs,
        "suspicious_remaining": aud.get("suspicious_count", 0),
    }


def mobile_bulk_review(action: str, body: Dict[str, Any]) -> Dict[str, Any]:
    from .desktop_bridge import handle_desktop_review_bulk
    from .person_ai_service import apply_review_decision
    from .profile_repair_service import recheck_person_album
    from .review_and_scope_service import reject_pending_for_people, undo_review_action

    # Android BulkReviewRequest uses action ("confirm" | "reject" | "reject_all" | "recheck" | "undo") + review_ids/person_id
    if action in ("confirm", "reject", "skip") and body.get("review_ids"):
        res = handle_desktop_review_bulk({"reviewIds": list(body["review_ids"]), "action": action})
        aff = int(res.get("affected", 0))
        publish_mobile_event("pending_match", {"action": action, "affected": aff})
        return {"status": "ok", "ok": True, "affected": aff}
    if action in ("reject_pending", "reject_all"):
        people = list(body.get("people", []))
        if not people and body.get("person_id") is not None:
            pname = _resolve_person_name("", body.get("person_id"))
            if pname:
                people = [pname]
        res = reject_pending_for_people(people, dry_run=bool(body.get("dry_run", False)))
        aff = int(res.get("affected_count", 0))
        publish_mobile_event("pending_match", {"action": "bulk_reject", "affected": aff})
        return {"status": "ok", "affected": aff, **res}
    if action == "undo":
        return undo_review_action(str(body.get("audit_id", "")))
    if action == "confirm_batch":
        items = list(body.get("items", []))
        for it in items:
            if not isinstance(it, dict) or not str(it.get("person_name", "")).strip() or not str(it.get("path", "")).strip():
                raise ValueError("Invalid item in confirm_batch: person_name and path required")
        for it in items:
            apply_review_decision(str(it["person_name"]), str(it["path"]), True)
        return {"status": "ok", "ok": True, "confirmed": len(items), "affected": len(items)}
    if action == "recheck":
        pname = _resolve_person_name(str(body.get("person_name", "")), body.get("person_id"))
        if not pname:
            raise ValueError("person_name or person_id required")
        res = recheck_person_album(pname)
        return {"status": "ok", **res}
    raise ValueError(f"Unsupported bulk review action: {action}")


def get_people_subscriptions(device_id: str) -> List[Dict[str, Any]]:
    with get_db(readonly=True) as conn:
        rows = conn.execute(
            "SELECT ps.person_name, ps.auto_download, ps.updated_at, COALESCE(p.person_id, p.rowid, 0) "
            "FROM people_subscriptions ps LEFT JOIN people p ON p.name = ps.person_name "
            "WHERE ps.device_id = ? ORDER BY ps.person_name ASC",
            (device_id,),
        ).fetchall()
    return [
        {"person_id": int(r[3] or 0), "person_name": r[0], "auto_download": bool(r[1]), "wifi_only": True, "updated_at": r[2]}
        for r in rows
    ]


def set_people_subscription(device_id: str, person_name: str = "", auto_download: bool = True, person_id: Optional[int] = None) -> Dict[str, Any]:
    pname = _resolve_person_name(person_name, person_id=person_id)
    if not pname:
        raise ValueError("person_name or person_id required")
    now = _now_iso()
    with get_db() as conn:
        p_row = conn.execute("SELECT COALESCE(person_id, rowid) FROM people WHERE name = ?", (pname,)).fetchone()
        conn.execute(
            "INSERT OR REPLACE INTO people_subscriptions(device_id, person_name, auto_download, updated_at) VALUES(?, ?, ?, ?)",
            (device_id, pname, 1 if auto_download else 0, now),
        )
    return {
        "device_id": device_id,
        "person_id": int(p_row[0]) if p_row else int(person_id or 0),
        "person_name": pname,
        "auto_download": auto_download,
        "wifi_only": True,
        "updated_at": now,
    }


# ── Signed Android APK Distribution (com.photostudio.gallery) ───────────────

def _apk_dir(channel: str) -> Path:
    d = _cfg.SOURCE_DIR / ".photostudio_ai" / "apk_updates" / channel
    d.mkdir(parents=True, exist_ok=True)
    return d


def import_signed_apk(
    apk_path: Path,
    channel: str = "internal",
    package_name: str = "com.photostudio.gallery",
    version_code: int = 1,
    version_name: str = "1.0.0",
    min_sdk: int = 28,
    cert_sha256: str = "",
    changelog: str = "",
    is_test_artifact: bool = False,
) -> Dict[str, Any]:
    """Validate and register a signed Android APK (com.photostudio.gallery) for OTA distribution."""
    if channel not in ("internal", "stable", "beta"):
        raise ValueError("channel must be 'internal', 'stable', or 'beta'")
    if package_name != "com.photostudio.gallery":
        raise ValueError("Invalid package_name: must be com.photostudio.gallery")
    if int(min_sdk) < 28:
        raise ValueError("min_sdk must be >= 28 (Android 9)")
    with get_db(readonly=True) as conn:
        prev = conn.execute(
            "SELECT MAX(version_code) FROM apk_releases WHERE channel = ?",
            (channel,),
        ).fetchone()
    if prev and prev[0] is not None and int(version_code) <= int(prev[0]):
        raise ValueError(f"Conflicting or downgrade version_code rejected: version_code {version_code} <= current {prev[0]} on '{channel}'")
    if not apk_path.is_file() or not zipfile.is_zipfile(apk_path):
        raise ValueError("APK file must be a valid ZIP/APK archive")
    with zipfile.ZipFile(apk_path, "r") as zf:
        names = zf.namelist()
        if "AndroidManifest.xml" not in names:
            raise ValueError("Missing AndroidManifest.xml in APK")
        if not is_test_artifact:
            has_cert = any(n.startswith("META-INF/") and n.upper().endswith((".RSA", ".DSA", ".EC")) for n in names)
            has_sf = any(n.startswith("META-INF/") and n.upper().endswith(".SF") for n in names)
            if not (has_cert and has_sf):
                raise ValueError("Unsigned APK rejected: missing META-INF signing certificate")

    raw = apk_path.read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    dest = _apk_dir(channel) / f"PhotoStudio_{channel}_v{version_name}_{int(version_code)}_{sha[:8]}.apk"
    if dest.exists():
        raise ValueError(f"Immutable APK artifact already exists: {dest.name}")
    shutil.copy2(apk_path, dest)
    rid = f"apk_{uuid.uuid4().hex[:10]}"
    now = _now_iso()
    with get_db() as conn:
        conn.execute(
            "INSERT INTO apk_releases(release_id, channel, package_name, version_code, version_name, min_sdk, sha256, cert_sha256, changelog, apk_path, file_size, created_at) "
            "VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (rid, channel, package_name, int(version_code), version_name, int(min_sdk), sha, cert_sha256, changelog, str(dest), len(raw), now),
        )
    publish_mobile_event("apk_update", {"channel": channel, "version_code": int(version_code), "version_name": version_name, "is_test_artifact": is_test_artifact})
    return {
        "release_id": rid,
        "channel": channel,
        "package_name": package_name,
        "version_code": int(version_code),
        "version_name": version_name,
        "min_sdk": int(min_sdk),
        "sha256": sha,
        "cert_sha256": cert_sha256,
        "file_size": len(raw),
        "is_test_artifact": is_test_artifact,
    }


def get_apk_manifest_with_history(current_version_code: int = 0) -> Dict[str, Any]:
    channels: Dict[str, Any] = {}
    history: List[Dict[str, Any]] = []
    with get_db(readonly=True) as conn:
        rows = conn.execute(
            "SELECT release_id, channel, package_name, version_code, version_name, min_sdk, sha256, cert_sha256, changelog, file_size, created_at "
            "FROM apk_releases ORDER BY version_code DESC, created_at DESC"
        ).fetchall()
    for r in rows:
        item = {
            "release_id": r[0], "channel": r[1], "package_name": r[2],
            "version_code": r[3], "version_name": r[4], "min_sdk": r[5],
            "sha256": r[6], "cert_sha256": r[7], "changelog": r[8],
            "file_size": r[9], "created_at": r[10],
            "available": True,
            "update_available": int(r[3]) > int(current_version_code),
        }
        history.append(item)
        if r[1] not in channels:
            channels[r[1]] = item
    for ch in ("internal", "stable", "beta"):
        if ch not in channels:
            channels[ch] = {
                "channel": ch, "package_name": "com.photostudio.gallery",
                "version_code": 0, "version_name": "0.0.0", "min_sdk": 28,
                "sha256": "", "cert_sha256": "", "changelog": "No APK uploaded yet",
                "available": False, "update_available": False,
            }
    return {"controller_version": BUILD_VERSION, "package_name": "com.photostudio.gallery", "channels": channels, "history": history}


def get_apk_binary_path(channel: str) -> Optional[Path]:
    with get_db(readonly=True) as conn:
        row = conn.execute(
            "SELECT apk_path FROM apk_releases WHERE channel = ? ORDER BY version_code DESC, created_at DESC LIMIT 1",
            (channel,),
        ).fetchone()
    if row and Path(row[0]).is_file():
        return Path(row[0])
    return None


# ── Mobile Video-to-Picture (Reuses Desktop Extraction & Persistent Tasks) ──

_V2P_MOBILE_LOCK = threading.Lock()
_V2P_CANCEL_EVENTS: Dict[str, threading.Event] = {}


def _resolve_mobile_video_path(body: Dict[str, Any]) -> Tuple[str, Path]:
    rel = str(body.get("video_path") or "").strip().lstrip("/")
    if not rel and body.get("media_id") is not None:
        resolved = _resolve_media_paths([], [int(body["media_id"])])
        rel = resolved[0] if resolved else ""
    if not rel:
        raise ValueError("media_id or video_path is required")
    if is_private_media(rel):
        raise PermissionError("Private media cannot be inspected or extracted via standard mobile endpoints")
    abs_p = safe_resolve_source_path(rel)
    if not abs_p.is_file():
        raise FileNotFoundError(f"Video file not found: {rel}")
    return rel, abs_p


def _mobile_v2p_output_root() -> Path:
    if _cfg.is_safe_preview_mode() or _cfg.is_isolated_data_dir():
        root = (_cfg.V9_TEST_OUTPUT_DIR / "mobile_v2p").resolve()
    else:
        root = (_cfg.SOURCE_DIR / "Extracted_Frames").resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root


def mobile_v2p_inspect(body: Dict[str, Any]) -> Dict[str, Any]:
    from dataclasses import asdict
    from .desktop_bridge import _V2P_SERVICE
    from .video_to_picture_service import EXTRACTION_MODES
    rel, abs_p = _resolve_mobile_video_path(body)
    meta = _V2P_SERVICE.inspect_video(abs_p, compute_hash=bool(body.get("compute_hash", False)))
    out = asdict(meta)
    out["video_rel_path"] = rel
    out["hwaccels"] = _V2P_SERVICE.detect_hardware_acceleration()
    out["supported_modes"] = sorted(EXTRACTION_MODES)
    return out


def mobile_v2p_frame_preview(body: Dict[str, Any]) -> Dict[str, Any]:
    import base64 as _b64
    from dataclasses import asdict
    from .desktop_bridge import _V2P_SERVICE
    rel, abs_p = _resolve_mobile_video_path(body)
    ts = max(0.0, float(body.get("timestamp_sec", 0.0)))
    fmt = str(body.get("output_format", "jpg")).lower()
    if fmt not in ("jpg", "jpeg", "png", "webp"):
        fmt = "jpg"
    jpeg_q = max(40, min(100, int(body.get("jpeg_quality", 85))))
    max_w = max(160, min(1920, int(body.get("max_width", 960))))
    max_h = max(120, min(1080, int(body.get("max_height", 540))))
    meta = _V2P_SERVICE.inspect_video(abs_p, compute_hash=False)
    raw, metrics = _V2P_SERVICE.extract_preview_bytes(
        meta, ts, output_format=fmt, jpeg_quality=jpeg_q, max_width=max_w, max_height=max_h
    )
    mime = "image/png" if fmt == "png" else ("image/webp" if fmt == "webp" else "image/jpeg")
    return {
        "video_rel_path": rel,
        "timestamp_sec": metrics.timestamp_sec,
        "frame_number": metrics.frame_number,
        "output_format": fmt,
        "output_size_bytes": len(raw),
        "quality": asdict(metrics),
        "preview_b64": _b64.b64encode(raw).decode("ascii"),
        "preview_data_url": f"data:{mime};base64,{_b64.b64encode(raw).decode('ascii')}",
    }


def _run_mobile_v2p_job(
    task_id: str,
    rel_video: str,
    abs_video: Path,
    out_dir: Path,
    cfg_obj: Any,
    cancel_ev: threading.Event,
    device_id: str,
    index_in_library: bool,
) -> Dict[str, Any]:
    from .desktop_bridge import _V2P_SERVICE
    now_start = _now_iso()
    with get_db() as conn:
        conn.execute(
            "UPDATE ai_tasks SET status = 'Running', actual_start = ? WHERE task_id = ?",
            (now_start, task_id),
        )

    def _progress(done: int, total: int, _stage: str) -> None:
        with get_db() as conn:
            conn.execute(
                "UPDATE ai_tasks SET completed_work = ?, total_work = ? WHERE task_id = ?",
                (int(done), max(1, int(total)), task_id),
            )

    try:
        res = _V2P_SERVICE.run_extraction_job(
            abs_video,
            out_dir,
            cfg_obj,
            cancel_check=cancel_ev.is_set,
            progress_cb=_progress,
        )
    except Exception as exc:
        with get_db() as conn:
            conn.execute(
                "UPDATE ai_tasks SET status = 'Failed', error_info = ?, completed_at = ? WHERE task_id = ?",
                (str(exc)[:400], _now_iso(), task_id),
            )
        publish_mobile_event("v2p_task", {"task_id": task_id, "status": "Failed", "error": str(exc)})
        raise

    status_final = "Cancelled" if (cancel_ev.is_set() or res.get("status") == "Cancelled") else "Completed"
    items_out = []
    src_root = _cfg.SOURCE_DIR.resolve()
    now_end = _now_iso()
    with get_db() as conn:
        for item in res.get("extracted", []):
            p = Path(item["output_path"]).resolve()
            mid = None
            rel_out = p.name
            if index_in_library and p.is_file():
                try:
                    rel_out = str(p.relative_to(src_root)).replace("\\", "/")
                    prov = json.dumps({
                        "source_video_path": rel_video,
                        "source_timestamp_sec": item.get("timestamp_sec"),
                        "source_frame_number": item.get("frame_number"),
                        "extraction_mode": item.get("extraction_mode"),
                        "mobile_device_id": device_id,
                    })
                    conn.execute(
                        "INSERT OR IGNORE INTO media(path, kind, date, stamp, size, width, height, hidden, exif_json) "
                        "VALUES(?, 'photo', ?, ?, ?, ?, ?, 0, ?)",
                        (
                            rel_out,
                            now_end,
                            int(p.stat().st_mtime_ns),
                            int(item.get("output_size_bytes", 0)),
                            int(item.get("output_width", 0)),
                            int(item.get("output_height", 0)),
                            prov,
                        ),
                    )
                    rm = conn.execute("SELECT id FROM media WHERE path = ?", (rel_out,)).fetchone()
                    if rm:
                        mid = int(rm[0])
                except ValueError:
                    rel_out = p.name
            items_out.append({
                "filename": p.name,
                "rel_path": rel_out,
                "media_id": mid,
                "timestamp_sec": item.get("timestamp_sec"),
                "frame_number": item.get("frame_number"),
                "size_bytes": int(item.get("output_size_bytes", 0)),
                "width": int(item.get("output_width", 0)),
                "height": int(item.get("output_height", 0)),
                "download_url": f"/api/mobile/v1/v2p/download?task_id={task_id}&file={p.name}",
            })
        meta_json = json.dumps({
            "video_path": rel_video,
            "mode": cfg_obj.mode,
            "output_dir": str(out_dir),
            "results": items_out,
        })
        conn.execute(
            "UPDATE ai_tasks SET status = ?, completed_work = ?, total_work = ?, completed_at = ?, scan_scope_json = ? WHERE task_id = ?",
            (status_final, len(items_out), max(len(items_out), 1), now_end, meta_json, task_id),
        )
    publish_mobile_event("v2p_task", {"task_id": task_id, "status": status_final, "count": len(items_out)})
    return {
        "task_id": task_id,
        "status": status_final,
        "video_path": rel_video,
        "mode": cfg_obj.mode,
        "extracted_count": len(items_out),
        "results": items_out,
    }


def mobile_v2p_extract(device_id: str, body: Dict[str, Any]) -> Dict[str, Any]:
    from .video_to_picture_service import EXTRACTION_MODES, ExtractionJobConfig, validate_safe_output_dir
    rel_video, abs_video = _resolve_mobile_video_path(body)
    cfg_dict = dict(body.get("config") or {})
    alias_map = {
        "mode": "mode",
        "interval_sec": "interval_sec",
        "every_nth_frame": "frame_step",
        "frame_step": "frame_step",
        "fixed_count": "fixed_count",
        "start_sec": "range_start_sec",
        "range_start_sec": "range_start_sec",
        "end_sec": "range_end_sec",
        "range_end_sec": "range_end_sec",
        "scene_threshold": "scene_sensitivity",
        "scene_sensitivity": "scene_sensitivity",
        "best_count": "best_count",
        "output_format": "output_format",
        "quality": "jpeg_quality",
        "jpeg_quality": "jpeg_quality",
        "max_width": "max_width",
        "max_height": "max_height",
        "naming_template": "filename_pattern",
        "filename_pattern": "filename_pattern",
    }
    for src_k, dst_k in alias_map.items():
        if src_k in body and dst_k not in cfg_dict:
            cfg_dict[dst_k] = body[src_k]
    if "target_person" in body and "target_people" not in cfg_dict and body.get("target_person"):
        cfg_dict["target_people"] = [str(body["target_person"])]
    mode_aliases = {
        "interval": "time_interval",
        "every_nth_frame": "frame_interval",
        "time_range": "range",
        "people_based": "people",
    }
    if "mode" in cfg_dict and cfg_dict["mode"] in mode_aliases:
        cfg_dict["mode"] = mode_aliases[cfg_dict["mode"]]
    allowed_keys = set(ExtractionJobConfig.__dataclass_fields__.keys())
    clean_cfg = {k: v for k, v in cfg_dict.items() if k in allowed_keys}
    if "mode" in clean_cfg and clean_cfg["mode"] not in EXTRACTION_MODES:
        raise ValueError(f"Unsupported extraction mode: {clean_cfg['mode']}")
    cfg_obj = ExtractionJobConfig(**clean_cfg)

    task_id = f"v2p_mob_{uuid.uuid4().hex[:10]}"
    out_root = _mobile_v2p_output_root()
    out_dir = validate_safe_output_dir(out_root / task_id, allowed_parent=out_root)
    out_dir.mkdir(parents=True, exist_ok=True)
    now_iso = _now_iso()
    cancel_ev = threading.Event()
    with _V2P_MOBILE_LOCK:
        _V2P_CANCEL_EVENTS[task_id] = cancel_ev

    scope_init = json.dumps({"video_path": rel_video, "mode": cfg_obj.mode, "output_dir": str(out_dir), "results": []})
    with get_db() as conn:
        conn.execute(
            "INSERT INTO ai_tasks(task_id, person_id, person_name, task_type, priority, created_at, execution_device, status, total_work, completed_work, scan_scope_json) "
            "VALUES(?, 0, ?, 'video_to_picture', 4, ?, ?, 'Queued', 1, 0, ?)",
            (task_id, rel_video, now_iso, device_id, scope_init),
        )

    index_lib = bool(body.get("index_in_library", True)) and not _cfg.is_safe_preview_mode() and not _cfg.is_external_media_mutation_forbidden()
    if bool(body.get("async_mode", body.get("async", False))):
        t = threading.Thread(
            target=_run_mobile_v2p_job,
            args=(task_id, rel_video, abs_video, out_dir, cfg_obj, cancel_ev, device_id, index_lib),
            daemon=True,
        )
        t.start()
        return {"task_id": task_id, "status": "Queued", "video_path": rel_video, "mode": cfg_obj.mode, "results": []}
    return _run_mobile_v2p_job(task_id, rel_video, abs_video, out_dir, cfg_obj, cancel_ev, device_id, index_lib)


def mobile_v2p_list_tasks() -> List[Dict[str, Any]]:
    with get_db(readonly=True) as conn:
        rows = conn.execute(
            "SELECT task_id, person_name, status, total_work, completed_work, error_info, created_at, completed_at, scan_scope_json "
            "FROM ai_tasks WHERE task_type = 'video_to_picture' ORDER BY created_at DESC LIMIT 100"
        ).fetchall()
    out: List[Dict[str, Any]] = []
    for r in rows:
        meta = {}
        try:
            meta = json.loads(r[8] or "{}")
        except Exception:
            meta = {}
        out.append({
            "task_id": r[0],
            "video_path": meta.get("video_path") or r[1],
            "mode": meta.get("mode", "interval"),
            "status": r[2],
            "total_work": int(r[3] or 0),
            "completed_work": int(r[4] or 0),
            "error": r[5],
            "created_at": r[6],
            "completed_at": r[7],
            "results": meta.get("results", []),
        })
    return out


def mobile_v2p_cancel_task(task_id: str) -> Dict[str, Any]:
    clean_id = str(task_id or "").strip()
    if not clean_id:
        raise ValueError("task_id required")
    with _V2P_MOBILE_LOCK:
        ev = _V2P_CANCEL_EVENTS.get(clean_id)
        if ev is not None:
            ev.set()
    with get_db() as conn:
        cur = conn.execute(
            "UPDATE ai_tasks SET status = 'Cancelled', completed_at = COALESCE(completed_at, ?) "
            "WHERE task_id = ? AND task_type = 'video_to_picture'",
            (_now_iso(), clean_id),
        )
        if cur.rowcount == 0:
            raise FileNotFoundError(f"V2P task not found: {clean_id}")
    publish_mobile_event("v2p_task", {"task_id": clean_id, "status": "Cancelled"})
    return {"ok": True, "task_id": clean_id, "status": "Cancelled"}


def mobile_v2p_resolve_download(task_id: str, filename: str = "", media_id: Optional[int] = None) -> Path:
    if media_id is not None:
        resolved = _resolve_media_paths([], [int(media_id)])
        if not resolved or is_private_media(resolved[0]):
            raise PermissionError("Private or missing media")
        ap = safe_resolve_source_path(resolved[0])
        if not ap.is_file():
            raise FileNotFoundError("Extracted media not found on disk")
        return ap
    clean_tid = str(task_id or "").strip()
    raw_fn = str(filename or "").strip()
    if (
        not clean_tid
        or not raw_fn
        or ".." in clean_tid
        or "/" in clean_tid
        or "\\" in clean_tid
        or ".." in raw_fn
        or "/" in raw_fn
        or "\\" in raw_fn
    ):
        raise ValueError("Invalid task_id or filename")
    clean_fn = Path(raw_fn).name
    root = _mobile_v2p_output_root().resolve()
    cand = (root / clean_tid / clean_fn).resolve()
    if root not in cand.parents:
        raise ValueError("V2P download path escapes permitted directory")
    if not cand.is_file():
        raise FileNotFoundError(f"Extracted frame not found: {clean_fn}")
    return cand
