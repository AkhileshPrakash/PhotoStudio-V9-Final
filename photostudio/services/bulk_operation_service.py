"""Centralized Asynchronous Bulk Operation Engine & Transactional Operation Journal."""
from __future__ import annotations

import datetime
import json
import os
import shutil
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from ..core.config import SOURCE_DIR
from ..core.database import get_db
from .diagnostics_service import record_operation_metric, register_active_op, unregister_active_op


def _now_iso() -> str:
    return datetime.datetime.now().isoformat(timespec="seconds")


def _collision_safe(dest: Path) -> Path:
    if not dest.exists():
        return dest
    stem, suffix = dest.stem, dest.suffix
    idx = 1
    while True:
        cand = dest.with_name(f"{stem}_{idx}{suffix}")
        if not cand.exists():
            return cand
        idx += 1


def _publish_exclusive(tmp_target: Path, target_fn) -> Path:
    """Publish tmp_target to a collision-safe destination without overwriting existing files.

    Uses atomic os.link where supported (NTFS/ext4) and falls back to
    O_CREAT | O_EXCL exclusive file creation on FAT32/exFAT where hard links are unsupported.
    """
    import errno
    while True:
        target = target_fn()
        try:
            os.link(tmp_target, target)
            tmp_target.unlink(missing_ok=True)
            return target
        except FileExistsError:
            continue
        except OSError as exc:
            if exc.errno not in (errno.EPERM, errno.EOPNOTSUPP, errno.ENOTSUP, errno.EXDEV, errno.EINVAL):
                raise
            # Hard links unsupported (e.g. FAT32/exFAT): use atomic O_CREAT | O_EXCL
            try:
                fd = os.open(str(target), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o666)
            except FileExistsError:
                continue
            try:
                with os.fdopen(fd, "wb") as dst_f, open(tmp_target, "rb") as src_f:
                    shutil.copyfileobj(src_f, dst_f)
                try:
                    shutil.copystat(tmp_target, target)
                except OSError:
                    pass
                tmp_target.unlink(missing_ok=True)
                return target
            except Exception:
                target.unlink(missing_ok=True)
                raise


class BulkOperationEngine:
    """Bounded asynchronous engine for all bulk DB & filesystem mutations."""

    def __init__(self, max_workers: int = 2):
        self._exec = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="BulkOp")
        self._lock = threading.RLock()
        self._ops: Dict[str, Dict[str, Any]] = {}
        self._cancel_flags: Dict[str, threading.Event] = {}
        self._pause_flags: Dict[str, threading.Event] = {}
        self._listeners: List[Callable[[str, Dict[str, Any]], None]] = []
        self._idempotency_keys: Dict[str, str] = {}

    def subscribe(self, cb: Callable[[str, Dict[str, Any]], None]) -> None:
        with self._lock:
            if cb not in self._listeners:
                self._listeners.append(cb)

    def _emit(self, op_id: str) -> None:
        with self._lock:
            snap = dict(self._ops.get(op_id, {}))
            cbs = list(self._listeners)
        for cb in cbs:
            try:
                cb(op_id, snap)
            except Exception:
                pass

    def list_operations(self) -> List[Dict[str, Any]]:
        with self._lock:
            return [dict(v) for v in reversed(list(self._ops.values()))]

    def get_operation(self, op_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            v = self._ops.get(op_id)
            return dict(v) if v else None

    def cancel_operation(self, op_id: str) -> None:
        with self._lock:
            ev = self._cancel_flags.get(op_id)
            if ev:
                ev.set()

    def pause_operation(self, op_id: str, paused: bool) -> None:
        with self._lock:
            ev = self._pause_flags.get(op_id)
            if ev:
                if paused:
                    ev.set()
                else:
                    ev.clear()

    SUPPORTED_OP_TYPES = {
        "assign_person",
        "add_to_album",
        "remove_from_album",
        "trash_media",
        "restore_media",
        "toggle_favourite",
        "copy_files",
        "move_files",
        "export_files",
    }

    def submit(
        self,
        op_type: str,
        paths: List[str],
        params: Optional[Dict[str, Any]] = None,
        idempotency_key: Optional[str] = None,
        on_done: Optional[Callable[[Dict[str, Any]], None]] = None,
    ) -> str:
        """Submit a bulk operation asynchronously without blocking the UI thread."""
        if op_type not in self.SUPPORTED_OP_TYPES:
            raise ValueError(f"Unsupported bulk operation: {op_type}")
        clean_paths = list(dict.fromkeys(p for p in paths if p))
        with self._lock:
            if idempotency_key and idempotency_key in self._idempotency_keys:
                existing = self._idempotency_keys[idempotency_key]
                if existing in self._ops and self._ops[existing]["status"] in ("Queued", "Running"):
                    return existing

            op_id = f"op_{uuid.uuid4().hex[:10]}"
            if idempotency_key:
                self._idempotency_keys[idempotency_key] = op_id
            now = _now_iso()
            self._ops[op_id] = {
                "op_id": op_id,
                "op_type": op_type,
                "total": len(clean_paths),
                "completed": 0,
                "failed": 0,
                "remaining": len(clean_paths),
                "stage": "Queued",
                "status": "Queued",
                "speed_ips": 0.0,
                "elapsed_sec": 0.0,
                "error": None,
                "undo_available": op_type in ("trash_media", "restore_media", "assign_person", "add_to_album", "copy_files"),
                "created_at": now,
            }
            self._cancel_flags[op_id] = threading.Event()
            self._pause_flags[op_id] = threading.Event()

        self._emit(op_id)
        self._exec.submit(self._run_op, op_id, op_type, clean_paths, params or {}, on_done)
        return op_id

    def _run_op(
        self,
        op_id: str,
        op_type: str,
        paths: List[str],
        params: Dict[str, Any],
        on_done: Optional[Callable[[Dict[str, Any]], None]],
    ) -> None:
        t0 = time.perf_counter()
        register_active_op(op_id, op_type, "Running")
        cancel_ev = self._cancel_flags[op_id]
        pause_ev = self._pause_flags[op_id]
        now = _now_iso()

        try:
            with get_db() as conn:
                conn.execute(
                    "INSERT OR REPLACE INTO operation_journal"
                    "(op_id, op_type, total_items, completed_items, failed_items, status, payload_json, created_at, updated_at) "
                    "VALUES(?, ?, ?, 0, 0, 'Running', ?, ?, ?)",
                    (op_id, op_type, len(paths), json.dumps({"paths_count": len(paths), "params": params}), now, now),
                )
        except Exception as exc:
            with self._lock:
                self._ops[op_id]["status"] = "Failed"
                self._ops[op_id]["error"] = f"Journal creation failed: {exc}"
            self._emit(op_id)
            return

        with self._lock:
            self._ops[op_id]["status"] = "Running"
            self._ops[op_id]["stage"] = f"Executing {op_type}"
        self._emit(op_id)

        undo_records: List[Any] = []
        completed = 0
        failed = 0
        chunk_size = 500

        try:
            if op_type in ("assign_person", "add_to_album", "remove_from_album", "trash_media", "restore_media", "toggle_favourite"):
                for i in range(0, len(paths), chunk_size):
                    if cancel_ev.is_set():
                        break
                    while pause_ev.is_set() and not cancel_ev.is_set():
                        time.sleep(0.1)
                    if cancel_ev.is_set():
                        break
                    chunk = paths[i : i + chunk_size]
                    with get_db() as conn:
                        if op_type == "assign_person":
                            pname = str(params["person_name"])
                            placeholders = ",".join("?" * len(chunk))
                            existing = {
                                r[0]
                                for r in conn.execute(
                                    f"SELECT path FROM person_media WHERE name = ? AND path IN ({placeholders})",
                                    [pname, *chunk],
                                ).fetchall()
                            }
                            conn.executemany(
                                "INSERT OR IGNORE INTO person_media(path, name) VALUES(?, ?)",
                                [(p, pname) for p in chunk],
                            )
                            undo_records.extend([(p, pname) for p in chunk if p not in existing])
                        elif op_type == "add_to_album":
                            aid = int(params["album_id"])
                            placeholders = ",".join("?" * len(chunk))
                            existing = {
                                r[0]
                                for r in conn.execute(
                                    f"SELECT path FROM album_media WHERE album_id = ? AND path IN ({placeholders})",
                                    [aid, *chunk],
                                ).fetchall()
                            }
                            conn.executemany(
                                "INSERT OR IGNORE INTO album_media(album_id, path) VALUES(?, ?)",
                                [(aid, p) for p in chunk],
                            )
                            undo_records.extend([(aid, p) for p in chunk if p not in existing])
                        elif op_type == "remove_from_album":
                            aid = int(params["album_id"])
                            conn.executemany(
                                "DELETE FROM album_media WHERE album_id = ? AND path = ?",
                                [(aid, p) for p in chunk],
                            )
                        elif op_type == "trash_media":
                            ts = _now_iso()
                            conn.executemany("UPDATE media SET hidden = 1 WHERE path = ?", [(p,) for p in chunk])
                            conn.executemany(
                                "INSERT OR REPLACE INTO trash(path, original_loc, deleted_at) VALUES(?, ?, ?)",
                                [(p, str(SOURCE_DIR / p), ts) for p in chunk],
                            )
                            undo_records.extend(chunk)
                        elif op_type == "restore_media":
                            conn.executemany("UPDATE media SET hidden = 0 WHERE path = ?", [(p,) for p in chunk])
                            conn.executemany("DELETE FROM trash WHERE path = ?", [(p,) for p in chunk])
                            undo_records.extend(chunk)
                        elif op_type == "toggle_favourite":
                            conn.executemany("UPDATE media SET fav = 1 - fav WHERE path = ?", [(p,) for p in chunk])
                        conn.execute(
                            "UPDATE operation_journal SET completed_items=?, undo_json=?, updated_at=? WHERE op_id=?",
                            (completed + len(chunk), json.dumps(undo_records), _now_iso(), op_id),
                        )
                    completed += len(chunk)
                    el = max(0.001, time.perf_counter() - t0)
                    with self._lock:
                        st = self._ops[op_id]
                        st["completed"] = completed
                        st["remaining"] = max(0, len(paths) - completed - failed)
                        st["elapsed_sec"] = round(el, 2)
                        st["speed_ips"] = round(completed / el, 1)
                    self._emit(op_id)

            elif op_type in ("copy_files", "move_files", "export_files"):
                dest_dir = Path(str(params["dest_dir"]))
                dest_dir.mkdir(parents=True, exist_ok=True)
                for p in paths:
                    if cancel_ev.is_set():
                        break
                    while pause_ev.is_set() and not cancel_ev.is_set():
                        time.sleep(0.1)
                    if cancel_ev.is_set():
                        break
                    src = SOURCE_DIR / p
                    if not src.is_file():
                        failed += 1
                    else:
                        tmp_target = None
                        try:
                            target = _collision_safe(dest_dir / src.name)
                            tmp_target = target.with_name(f".{target.name}.tmp_{op_id}")
                            shutil.copy2(src, tmp_target)
                            if tmp_target.stat().st_size != src.stat().st_size:
                                raise IOError("Copied file size verification failed")
                            target = _publish_exclusive(tmp_target, lambda: _collision_safe(dest_dir / src.name))
                            tmp_target = None
                            if op_type == "move_files":
                                try:
                                    src.unlink()
                                except Exception:
                                    target.unlink(missing_ok=True)
                                    raise
                            st_t = target.stat()
                            undo_records.append({
                                "path": str(target),
                                "size": st_t.st_size,
                                "mtime_ns": st_t.st_mtime_ns,
                            })
                            completed += 1
                            with get_db() as conn:
                                conn.execute(
                                    "UPDATE operation_journal SET completed_items=?, failed_items=?, undo_json=?, updated_at=? WHERE op_id=?",
                                    (completed, failed, json.dumps(undo_records), _now_iso(), op_id),
                                )
                        except Exception:
                            failed += 1
                        finally:
                            if tmp_target is not None:
                                tmp_target.unlink(missing_ok=True)
                    el = max(0.001, time.perf_counter() - t0)
                    with self._lock:
                        st = self._ops[op_id]
                        st["completed"] = completed
                        st["failed"] = failed
                        st["remaining"] = max(0, len(paths) - completed - failed)
                        st["elapsed_sec"] = round(el, 2)
                        st["speed_ips"] = round(completed / el, 1)
                    self._emit(op_id)

            final_status = "Cancelled" if cancel_ev.is_set() else ("Completed with Errors" if failed > 0 else "Completed")
            el = round(time.perf_counter() - t0, 3)
            with self._lock:
                st = self._ops[op_id]
                st["status"] = final_status
                st["stage"] = final_status
                st["elapsed_sec"] = el
            with get_db() as conn:
                conn.execute(
                    "UPDATE operation_journal SET completed_items=?, failed_items=?, status=?, undo_json=?, updated_at=? WHERE op_id=?",
                    (completed, failed, final_status, json.dumps(undo_records), _now_iso(), op_id),
                )
            record_operation_metric(op_id, f"bulk_{op_type}", el * 1000.0, status=final_status)
        except Exception as exc:
            el = round(time.perf_counter() - t0, 3)
            with self._lock:
                st = self._ops[op_id]
                st["status"] = "Failed"
                st["stage"] = "Failed"
                st["error"] = str(exc)
            try:
                with get_db() as conn:
                    conn.execute(
                        "UPDATE operation_journal SET status='Failed', error_detail=?, updated_at=? WHERE op_id=?",
                        (str(exc), _now_iso(), op_id),
                    )
            except Exception:
                pass
        finally:
            unregister_active_op(op_id)
            self._emit(op_id)
            if on_done:
                try:
                    on_done(self.get_operation(op_id) or {})
                except Exception:
                    pass


_BULK_ENGINE = BulkOperationEngine()


def get_bulk_engine() -> BulkOperationEngine:
    return _BULK_ENGINE


def undo_journal_operation(op_id: str) -> Dict[str, Any]:
    with get_db() as conn:
        row = conn.execute(
            "SELECT op_type, undo_json, status FROM operation_journal WHERE op_id = ?",
            (op_id,),
        ).fetchone()
        if not row:
            raise ValueError(f"Operation {op_id} not found")
        op_type, undo_raw, status = row
        if status == "Undone":
            return {"op_id": op_id, "undone_count": 0, "already_undone": True}
        items = json.loads(undo_raw or "[]")
        if op_type == "trash_media":
            conn.executemany("UPDATE media SET hidden = 0 WHERE path = ?", [(p,) for p in items])
            conn.executemany("DELETE FROM trash WHERE path = ?", [(p,) for p in items])
        elif op_type == "restore_media":
            ts = _now_iso()
            conn.executemany("UPDATE media SET hidden = 1 WHERE path = ?", [(p,) for p in items])
            conn.executemany(
                "INSERT OR REPLACE INTO trash(path, original_loc, deleted_at) VALUES(?, ?, ?)",
                [(p, str(SOURCE_DIR / p), ts) for p in items],
            )
        elif op_type == "assign_person":
            conn.executemany("DELETE FROM person_media WHERE path = ? AND name = ?", [(p, n) for p, n in items])
        elif op_type == "add_to_album":
            conn.executemany("DELETE FROM album_media WHERE album_id = ? AND path = ?", [(a, p) for a, p in items])
        elif op_type == "copy_files":
            for rec in items:
                if isinstance(rec, dict):
                    fp = Path(rec["path"])
                    if fp.is_file():
                        st = fp.stat()
                        if st.st_size == rec.get("size") and st.st_mtime_ns == rec.get("mtime_ns"):
                            fp.unlink(missing_ok=True)
                else:
                    Path(rec).unlink(missing_ok=True)
        else:
            raise ValueError(f"Operation type {op_type} does not support undo")
        conn.execute("UPDATE operation_journal SET status = 'Undone', updated_at = ? WHERE op_id = ?", (_now_iso(), op_id))
    return {"op_id": op_id, "undone_count": len(items)}


def recover_interrupted_operations() -> int:
    """Mark any stale Running operations in operation_journal as Interrupted on startup."""
    with get_db() as conn:
        cur = conn.execute(
            "UPDATE operation_journal SET status = 'Interrupted', updated_at = ? WHERE status = 'Running'",
            (_now_iso(),),
        )
        return cur.rowcount
