"""Intelligent Local AI Task Scheduler, Cooling Breaks, Power Inhibitor & Crash Recovery."""
from __future__ import annotations

import datetime
import gc
import json
import os
import subprocess
import threading
import time
import uuid
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from PySide6.QtCore import QObject, Signal

from ..core.config import AI_FACE_REPORTS_V3_DIR, AI_MODEL_VERSION, Settings
from ..core.database import get_db, get_person_id
from .person_ai_service import (
    build_person_references,
    ensure_ai_face_dirs,
    get_all_people_profile_summaries,
    get_person_dashboard_stats,
    scan_library_for_person,
)


def _rss_mb() -> float:
    try:
        with open("/proc/self/status") as f:
            for line in f:
                if line.startswith("VmRSS:"):
                    return int(line.split()[1]) / 1024.0
    except Exception:
        pass
    return 0.0


def _available_ram_mb() -> float:
    try:
        with open("/proc/meminfo") as f:
            for line in f:
                if line.startswith("MemAvailable:"):
                    return int(line.split()[1]) / 1024.0
    except Exception:
        pass
    return 4096.0


def _cpu_load_pct() -> float:
    try:
        l1, _, _ = os.getloadavg()
        cores = max(1, os.cpu_count() or 4)
        return round(min(100.0, (l1 / cores) * 100.0), 1)
    except Exception:
        return 0.0


class TaskExecutionBackend(ABC):
    """Abstract task execution interface (standalone local now, extensible for future accelerators)."""

    @abstractmethod
    def device_name(self) -> str:
        ...

    @abstractmethod
    def execute_person_scan(
        self,
        person_name: str,
        progress_cb: Callable[[Dict[str, Any]], None],
        cancel_check: Callable[[], bool],
        pause_check: Callable[[], bool],
        scan_mode: str = "new",
        scope_cfg: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        ...


class LocalTaskBackend(TaskExecutionBackend):
    """Standalone single-PC execution backend using local YuNet + SFace."""

    def device_name(self) -> str:
        return "local_cpu"

    def execute_person_scan(
        self,
        person_name: str,
        progress_cb: Callable[[Dict[str, Any]], None],
        cancel_check: Callable[[], bool],
        pause_check: Callable[[], bool],
        scan_mode: str = "new",
        scope_cfg: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        progress_cb({
            "person_name": person_name,
            "stage": "Preparing AI Profile",
            "scanned": 0,
            "total_to_scan": 0,
            "remaining": 0,
            "auto_assigned": 0,
            "pending_review": 0,
            "unreadable": 0,
            "elapsed_sec": 0.0,
            "eta_sec": 0.0,
        })
        while pause_check() and not cancel_check():
            time.sleep(0.2)
        if cancel_check():
            return {"cancelled": True, "scanned": 0}
        ref_res = build_person_references(person_name, mode="quick_update", cancel_check=cancel_check, pause_check=pause_check)
        if cancel_check():
            return {"cancelled": True, "scanned": 0}
        if ref_res["usable_refs"] == 0:
            if ref_res.get("ambiguous_ref_photos"):
                raise ValueError("AWAITING_VERIFICATION: Multi-face reference photos require manual verification")
            raise ValueError("AWAITING_VERIFICATION: No usable verified reference faces found")
        res = scan_library_for_person(
            person_name,
            mode=scan_mode,
            progress_callback=progress_cb,
            cancel_check=cancel_check,
            pause_check=pause_check,
            scope_cfg=scope_cfg,
        )
        if not res.get("cancelled") and not cancel_check():
            progress_cb({
                "person_name": person_name,
                "stage": "Verifying matches",
                "scanned": res.get("scanned", 0),
                "total_to_scan": res.get("total_to_scan", 0),
                "remaining": 0,
                "auto_assigned": res.get("auto_assigned", 0),
                "pending_review": res.get("pending_review", 0),
                "unreadable": res.get("unreadable", 0),
                "elapsed_sec": res.get("elapsed_sec", 0.0),
                "eta_sec": 0.0,
            })
            progress_cb({
                "person_name": person_name,
                "stage": "Auditing automatic results",
                "scanned": res.get("scanned", 0),
                "total_to_scan": res.get("total_to_scan", 0),
                "remaining": 0,
                "auto_assigned": res.get("auto_assigned", 0),
                "pending_review": res.get("pending_review", 0),
                "unreadable": res.get("unreadable", 0),
                "elapsed_sec": res.get("elapsed_sec", 0.0),
                "eta_sec": 0.0,
            })
            from .profile_repair_service import verify_person_scan_auto_results
            audit_res = verify_person_scan_auto_results(person_name)
            flagged = int(audit_res.get("flagged_to_review", 0))
            res["post_scan_verified"] = int(audit_res.get("verified_count", 0))
            res["post_scan_flagged"] = flagged
            if flagged > 0:
                res["auto_assigned"] = max(0, int(res.get("auto_assigned", 0)) - flagged)
                res["pending_review"] = int(res.get("pending_review", 0)) + flagged
        return res


class TaskSchedulerSignals(QObject):
    queue_changed = Signal()
    task_progress = Signal(str, dict)      # task_id, progress dict
    review_changed = Signal(str)           # person_name
    break_tick = Signal(int, int)          # remaining_sec, total_sec
    break_ended = Signal()
    queue_finished = Signal()
    status_message = Signal(str)


class LocalTaskScheduler:
    """Persistent, crash-recoverable local AI task queue with cooling breaks & power inhibition."""

    def __init__(self, backend: Optional[TaskExecutionBackend] = None):
        self.backend = backend or LocalTaskBackend()
        self.signals = TaskSchedulerSignals()
        self._lock = threading.Lock()
        self._running = False
        self._paused = False
        self._in_break = False
        self._skip_break_ev = threading.Event()
        self._cancel_queue_ev = threading.Event()
        self._cancel_task_ids: set[str] = set()
        self._extra_break_sec = 0
        self._active_work_sec = 0.0
        self._inhibit_proc: Optional[subprocess.Popen] = None
        self._worker_thread: Optional[threading.Thread] = None
        self._active_task_id: Optional[str] = None
        self._active_person: Optional[str] = None
        self._active_workers: int = 0
        self._live_stats: Dict[str, Dict[str, Any]] = {}
        self.recover_interrupted_tasks()

    def get_active_worker_count(self) -> int:
        return self._active_workers

    def get_live_task_stats(self, task_id: str) -> Dict[str, Any]:
        return dict(self._live_stats.get(task_id, {}))

    def notify_review_changed(self, person_name: str) -> None:
        self.signals.review_changed.emit(person_name)
        self.signals.queue_changed.emit()

    def get_active_task_for_person(self, person_name: str) -> Optional[Dict[str, Any]]:
        """Return the active or queued task for person_name, enriched with live stats if running."""
        tasks = self.get_all_tasks()
        for status_group in (
            ("Running", "Preparing", "Paused", "Cooling Break"),
            ("Queued", "Scheduled"),
        ):
            for t in tasks:
                if t["person_name"] == person_name and t["status"] in status_group:
                    live = self._live_stats.get(t["task_id"])
                    if live:
                        t["live_stats"] = dict(live)
                    return t
        return None

    def get_all_pending_counts(self) -> Dict[str, int]:
        """Single-query lifetime pending_review count per person from person_scan_results."""
        with get_db(readonly=True) as conn:
            rows = conn.execute(
                "SELECT person_name, COUNT(*) FROM person_scan_results "
                "WHERE match_status = 'pending_review' GROUP BY person_name"
            ).fetchall()
        return {r[0]: int(r[1]) for r in rows}

    # ── Crash Recovery ────────────────────────────────────────────────

    def recover_interrupted_tasks(self) -> int:
        """Mark any tasks left Running/Preparing/Cooling Break from a crash as Interrupted."""
        with get_db() as conn:
            rows = conn.execute(
                "SELECT task_id, person_name FROM ai_tasks "
                "WHERE status IN ('Running', 'Preparing', 'Cooling Break')"
            ).fetchall()
            if not rows:
                return 0
            conn.execute(
                "UPDATE ai_tasks SET status = 'Interrupted', error_info = 'Recovered after restart' "
                "WHERE status IN ('Running', 'Preparing', 'Cooling Break')"
            )
            now_iso = datetime.datetime.now().isoformat(timespec="seconds")
            for tid, pname in rows:
                conn.execute(
                    "INSERT INTO ai_task_logs(task_id, person_name, started_at, finished_at, recovery_event) "
                    "VALUES(?, ?, ?, ?, 'recovered_after_restart')",
                    (tid, pname, now_iso, now_iso),
                )
        return len(rows)

    # ── Queue Management ──────────────────────────────────────────────

    def enqueue_task(
        self,
        person_name: str,
        priority: int = 5,
        scheduled_start: Optional[str] = None,
        scan_mode: str = "new",
        allow_duplicate: bool = False,
        assignment_policy: str = "automatic",
        preferred_device_id: Optional[str] = None,
        scope_cfg: Optional[Dict[str, Any]] = None,
    ) -> str:
        tid = f"task_{uuid.uuid4().hex[:10]}"
        now_iso = datetime.datetime.now().isoformat(timespec="seconds")
        status = "Scheduled" if scheduled_start else "Queued"
        task_type = f"person_scan:{scan_mode}" if scan_mode in ("new", "unprocessed", "all") else "person_scan:new"
        pol = assignment_policy if assignment_policy in ("automatic", "preferred", "locked") else "automatic"
        ex_dev = preferred_device_id if (pol != "automatic" and preferred_device_id) else "automatic"
        scope_json = json.dumps(scope_cfg, sort_keys=True) if scope_cfg else None
        with get_db() as conn:
            if not allow_duplicate:
                row = conn.execute(
                    "SELECT task_id FROM ai_tasks WHERE person_name = ? "
                    "AND COALESCE(scope_json, '') = COALESCE(?, '') "
                    "AND status IN ('Queued', 'Scheduled', 'Running', 'Preparing', 'Cooling Break', 'Paused') "
                    "LIMIT 1",
                    (person_name, scope_json),
                ).fetchone()
                if row is not None:
                    return row[0]
            pid = get_person_id(conn, person_name) or 0
            st_row = conn.execute(
                "SELECT ref_version FROM person_scan_state WHERE person_name=?", (person_name,)
            ).fetchone()
            prof_ver = int(st_row[0]) if st_row else 1
            max_pos = conn.execute("SELECT COALESCE(MAX(queue_pos), 0) FROM ai_tasks").fetchone()[0]
            conn.execute(
                "INSERT INTO ai_tasks"
                "(task_id, person_id, person_name, task_type, priority, queue_pos, created_at, "
                "scheduled_start, execution_device, assignment_policy, preferred_device_id, status, profile_version, model_version, scope_json) "
                "VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    tid, pid, person_name, task_type, int(priority), int(max_pos) + 1, now_iso,
                    scheduled_start, ex_dev, pol, preferred_device_id, status, prof_ver, AI_MODEL_VERSION, scope_json,
                ),
            )
        self.signals.queue_changed.emit()
        return tid

    def start_person_scan(
        self,
        person_name: str,
        mode: str = "new",
        priority: int = 2,
        scope_cfg: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Unified entry point for manual & scheduled scans. Prevents duplicate workers for identical scope."""
        scope_json = json.dumps(scope_cfg, sort_keys=True) if scope_cfg else None
        with self._lock:
            for t in self.get_all_tasks():
                if (
                    t["person_name"] == person_name
                    and (t.get("scope_json") or None) == scope_json
                    and t["status"] in ("Queued", "Scheduled", "Running", "Preparing", "Paused", "Cooling Break")
                ):
                    st = "attached" if t["status"] in ("Running", "Preparing", "Paused", "Cooling Break") else "queued_exists"
                    return {"status": st, "task": t, "task_id": t["task_id"], "deduplicated": True}

        tid = self.enqueue_task(person_name, priority=priority, scan_mode=mode, allow_duplicate=False, scope_cfg=scope_cfg)
        self.start_queue()
        return {"status": "started", "task_id": tid, "deduplicated": False}

    def enqueue_recheck_all_people(self, priority: int = 2) -> str:
        """Enqueue a background Global Recheck All People task (deduplicated)."""
        existing = self.get_active_task_for_person("All People")
        if existing is not None:
            return existing["task_id"]
        tid = f"task_{uuid.uuid4().hex[:10]}"
        now_iso = datetime.datetime.now().isoformat(timespec="seconds")
        with get_db() as conn:
            max_pos = conn.execute("SELECT COALESCE(MAX(queue_pos), 0) FROM ai_tasks").fetchone()[0]
            conn.execute(
                "INSERT INTO ai_tasks"
                "(task_id, person_id, person_name, task_type, priority, queue_pos, created_at, "
                "scheduled_start, execution_device, status, profile_version, model_version) "
                "VALUES(?, 0, 'All People', 'album_recheck', ?, ?, ?, NULL, ?, 'Queued', 1, ?)",
                (tid, int(priority), int(max_pos) + 1, now_iso, self.backend.device_name(), AI_MODEL_VERSION),
            )
        self.signals.queue_changed.emit()
        return tid

    def start_recheck_all_people(self, priority: int = 2) -> Dict[str, Any]:
        """Start or attach to the background Global Recheck All People task."""
        with self._lock:
            existing = self.get_active_task_for_person("All People")
            if existing is not None:
                return {"status": "attached", "task": existing, "task_id": existing["task_id"]}
        tid = self.enqueue_recheck_all_people(priority=priority)
        self.start_queue()
        return {"status": "started", "task_id": tid}

    def enqueue_multi_person_scan(
        self,
        person_names: List[str],
        priority: int = 2,
        scan_mode: str = "new",
        scope_cfg: Optional[Dict[str, Any]] = None,
    ) -> str:
        """Enqueue a unified batched multi-person scan task."""
        clean = [p for p in dict.fromkeys(person_names) if p]
        label = f"Multi-Scan ({len(clean)}): {', '.join(clean[:3])}" + ("…" if len(clean) > 3 else "")
        tid = f"task_{uuid.uuid4().hex[:10]}"
        now_iso = datetime.datetime.now().isoformat(timespec="seconds")
        scope_payload = dict(scope_cfg or {})
        if scan_mode and not scope_payload.get("scan_mode"):
            scope_payload["scan_mode"] = scan_mode
        scope_json = json.dumps(scope_payload, sort_keys=True) if scope_payload else None
        with get_db() as conn:
            max_pos = conn.execute("SELECT COALESCE(MAX(queue_pos), 0) FROM ai_tasks").fetchone()[0]
            conn.execute(
                "INSERT INTO ai_tasks"
                "(task_id, person_id, person_name, task_type, priority, queue_pos, created_at, "
                "scheduled_start, execution_device, status, last_checkpoint, profile_version, model_version, scope_json) "
                "VALUES(?, 0, ?, 'multi_person_scan', ?, ?, ?, NULL, ?, 'Queued', ?, 1, ?, ?)",
                (tid, label, int(priority), int(max_pos) + 1, now_iso, self.backend.device_name(), json.dumps(clean), AI_MODEL_VERSION, scope_json),
            )
        self.signals.queue_changed.emit()
        return tid

    def start_multi_person_scan(
        self,
        person_names: List[str],
        priority: int = 2,
        mode: str = "new",
        scope_cfg: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        tid = self.enqueue_multi_person_scan(person_names, priority=priority, scan_mode=mode, scope_cfg=scope_cfg)
        self.start_queue()
        return {"status": "started", "task_id": tid}

    def enqueue_recover_undetectable(self, priority: int = 3) -> str:
        existing = self.get_active_task_for_person("Undetectable Recovery")
        if existing is not None:
            return existing["task_id"]
        tid = f"task_{uuid.uuid4().hex[:10]}"
        now_iso = datetime.datetime.now().isoformat(timespec="seconds")
        with get_db() as conn:
            max_pos = conn.execute("SELECT COALESCE(MAX(queue_pos), 0) FROM ai_tasks").fetchone()[0]
            conn.execute(
                "INSERT INTO ai_tasks"
                "(task_id, person_id, person_name, task_type, priority, queue_pos, created_at, "
                "scheduled_start, execution_device, status, profile_version, model_version) "
                "VALUES(?, 0, 'Undetectable Recovery', 'recover_undetectable', ?, ?, ?, NULL, ?, 'Queued', 1, ?)",
                (tid, int(priority), int(max_pos) + 1, now_iso, self.backend.device_name(), AI_MODEL_VERSION),
            )
        self.signals.queue_changed.emit()
        return tid

    def start_recover_undetectable(self, priority: int = 3) -> Dict[str, Any]:
        tid = self.enqueue_recover_undetectable(priority=priority)
        self.start_queue()
        return {"status": "started", "task_id": tid}

    def promote_and_start_task(self, task_id: str) -> None:
        """Move a queued/scheduled task to front of queue and ensure scheduler is running."""
        with get_db() as conn:
            min_pos = conn.execute("SELECT COALESCE(MIN(queue_pos), 1) FROM ai_tasks").fetchone()[0]
            conn.execute(
                "UPDATE ai_tasks SET queue_pos = ?, priority = 1, status = 'Queued' "
                "WHERE task_id = ? AND status IN ('Queued', 'Scheduled', 'Interrupted', 'Paused')",
                (int(min_pos) - 1, task_id),
            )
        self.signals.queue_changed.emit()
        self.start_queue()

    def set_task_priority(self, task_id: str, priority: int) -> None:
        with get_db() as conn:
            conn.execute("UPDATE ai_tasks SET priority = ? WHERE task_id = ?", (int(priority), task_id))
        self.signals.queue_changed.emit()

    def migrate_task_to_device(self, task_id: str, target_device_id: str) -> None:
        """Migrate an unfinished task to another compatible device without repeating committed work."""
        from .device_manager_service import get_device_manager, log_device_event
        dm = get_device_manager()
        dev = dm.get_device(target_device_id)
        if not dev:
            raise ValueError(f"Unknown device: {target_device_id}")
        now_iso = datetime.datetime.now().isoformat(timespec="seconds")
        with get_db() as conn:
            row = conn.execute(
                "SELECT person_name, execution_device, status FROM ai_tasks WHERE task_id = ?",
                (task_id,),
            ).fetchone()
            if not row:
                return
            pname, old_dev, st = row
            # Reassign unfinished distributed batches to target device
            conn.execute(
                "UPDATE distributed_jobs SET status = 'Queued', assigned_device_id = ?, updated_at = ? "
                "WHERE task_id = ? AND acknowledged = 0",
                (target_device_id, now_iso, task_id),
            )
            conn.execute(
                "UPDATE ai_tasks SET execution_device = ? WHERE task_id = ?",
                (target_device_id, task_id),
            )
        log_device_event(
            target_device_id, "task_migrated",
            f"Task for {pname} migrated from {old_dev} -> {target_device_id} (acknowledged progress preserved)",
            task_id=task_id,
        )
        self.signals.queue_changed.emit()
        self.signals.status_message.emit(f"Migrated {pname} to {dev['device_name']}")

    def create_distributed_batches(self, task_id: str, person_name: str, media_paths: List[str], batch_size: int = 16) -> int:
        """Split missing media extraction into bounded distributed_jobs batches."""
        now_iso = datetime.datetime.now().isoformat(timespec="seconds")
        created = 0
        with get_db() as conn:
            for idx, start in enumerate(range(0, len(media_paths), max(1, batch_size))):
                chunk = media_paths[start:start + max(1, batch_size)]
                jid = f"job_{uuid.uuid4().hex[:10]}"
                conn.execute(
                    "INSERT INTO distributed_jobs(job_id, task_id, person_name, batch_index, status, media_paths_json, total_items, created_at, updated_at) "
                    "VALUES(?, ?, ?, ?, 'Queued', ?, ?, ?, ?)",
                    (jid, task_id, person_name, idx, json.dumps(chunk), len(chunk), now_iso, now_iso),
                )
                created += 1
        return created

    def pause_task(self, task_id: str) -> None:
        if self._active_task_id in (None, task_id):
            self._paused = True
        with get_db() as conn:
            conn.execute(
                "UPDATE ai_tasks SET status = 'Paused' WHERE task_id = ? AND status IN ('Running', 'Preparing', 'Cooling Break')",
                (task_id,),
            )
        if task_id in self._live_stats:
            self._live_stats[task_id]["paused"] = True
            self._live_stats[task_id]["stage"] = "Paused"
            self.signals.task_progress.emit(task_id, dict(self._live_stats[task_id]))
        self.signals.queue_changed.emit()
        self.signals.status_message.emit("Task paused")

    def resume_task(self, task_id: str) -> None:
        if self._active_task_id in (None, task_id):
            self._paused = False
        new_status = "Running" if self._active_task_id == task_id else "Queued"
        with get_db() as conn:
            conn.execute(
                "UPDATE ai_tasks SET status = ? WHERE task_id = ? AND status = 'Paused'",
                (new_status, task_id),
            )
        if task_id in self._live_stats:
            self._live_stats[task_id]["paused"] = False
            self._live_stats[task_id]["stage"] = "Scanning"
            self.signals.task_progress.emit(task_id, dict(self._live_stats[task_id]))
        self.signals.queue_changed.emit()
        if not self._running:
            self.start_queue()
        self.signals.status_message.emit("Task resumed")

    def enqueue_multiple(self, person_names: List[str], priority: int = 5, scheduled_start: Optional[str] = None) -> List[str]:
        tids = [self.enqueue_task(n, priority=priority, scheduled_start=scheduled_start) for n in person_names]
        return tids

    def enqueue_all_ready(self) -> List[str]:
        summaries = get_all_people_profile_summaries()
        ready = [s["person_name"] for s in summaries if s["status"] in ("Ready", "Update Available")]
        return self.enqueue_multiple(ready)

    def get_all_tasks(self) -> List[Dict[str, Any]]:
        with get_db(readonly=True) as conn:
            rows = conn.execute(
                "SELECT task_id, person_id, person_name, task_type, priority, queue_pos, "
                "created_at, scheduled_start, actual_start, completed_at, execution_device, status, "
                "total_work, completed_work, failed_work, pending_review_count, last_checkpoint, "
                "retry_count, error_info, profile_version, model_version, "
                "COALESCE(assignment_policy, 'automatic'), preferred_device_id, assigned_device_id, scope_json "
                "FROM ai_tasks ORDER BY priority ASC, queue_pos ASC, created_at ASC"
            ).fetchall()
        keys = [
            "task_id", "person_id", "person_name", "task_type", "priority", "queue_pos",
            "created_at", "scheduled_start", "actual_start", "completed_at", "execution_device", "status",
            "total_work", "completed_work", "failed_work", "pending_review_count", "last_checkpoint",
            "retry_count", "error_info", "profile_version", "model_version",
            "assignment_policy", "preferred_device_id", "assigned_device_id", "scope_json",
        ]
        out: List[Dict[str, Any]] = []
        for r in rows:
            d = dict(zip(keys, r))
            live = self._live_stats.get(d["task_id"])
            if live and d["status"] in ("Running", "Preparing", "Paused", "Cooling Break"):
                d["speed_fps"] = live.get("speed_fps", 0.0)
                d["eta_sec"] = live.get("eta_sec", 0.0)
                d["elapsed_sec"] = live.get("elapsed_sec", 0.0)
                d["stage"] = live.get("stage", d["status"])
                d["current_file"] = live.get("current_file", d.get("last_checkpoint", ""))
            out.append(d)
        return out

    def move_task(self, task_id: str, delta: int) -> None:
        tasks = self.get_all_tasks()
        idx = next((i for i, t in enumerate(tasks) if t["task_id"] == task_id), None)
        if idx is None:
            return
        new_idx = max(0, min(len(tasks) - 1, idx + delta))
        if new_idx == idx:
            return
        item = tasks.pop(idx)
        tasks.insert(new_idx, item)
        with get_db() as conn:
            for pos, t in enumerate(tasks, start=1):
                conn.execute("UPDATE ai_tasks SET queue_pos = ? WHERE task_id = ?", (pos, t["task_id"]))
        self.signals.queue_changed.emit()

    def reorder_tasks(self, ordered_task_ids: List[str]) -> None:
        with get_db() as conn:
            for pos, tid in enumerate(ordered_task_ids, start=1):
                conn.execute("UPDATE ai_tasks SET queue_pos = ? WHERE task_id = ?", (pos, tid))
        self.signals.queue_changed.emit()

    def remove_task(self, task_id: str) -> None:
        with get_db() as conn:
            conn.execute("DELETE FROM ai_tasks WHERE task_id = ? AND status != 'Running'", (task_id,))
        self.signals.queue_changed.emit()

    def cancel_task(self, task_id: str) -> None:
        self._cancel_task_ids.add(task_id)
        with get_db() as conn:
            conn.execute(
                "UPDATE ai_tasks SET status = 'Cancelled' WHERE task_id = ? AND status IN ('Queued', 'Scheduled', 'Paused', 'Interrupted')",
                (task_id,),
            )
        self.signals.queue_changed.emit()

    def retry_task(self, task_id: str) -> None:
        self._cancel_task_ids.discard(task_id)
        with get_db() as conn:
            conn.execute(
                "UPDATE ai_tasks SET status = 'Queued', retry_count = retry_count + 1, error_info = NULL "
                "WHERE task_id = ? AND status IN ('Failed', 'Interrupted', 'Cancelled', 'Awaiting Profile Verification')",
                (task_id,),
            )
        self.signals.queue_changed.emit()
        if not self._running:
            self.start_queue()

    def clear_completed_tasks(self) -> int:
        with get_db() as conn:
            cur = conn.execute(
                "DELETE FROM ai_tasks WHERE status IN ('Completed', 'Completed with Pending Review', 'Cancelled')"
            )
            n = cur.rowcount
        self.signals.queue_changed.emit()
        return n

    def get_task_logs(self, task_id: Optional[str] = None, limit: int = 100) -> List[Dict[str, Any]]:
        with get_db(readonly=True) as conn:
            if task_id:
                rows = conn.execute(
                    "SELECT task_id, person_name, started_at, finished_at, files_processed, "
                    "cached_reused, newly_extracted, auto_assigned, pending_review, rejections, "
                    "failures, error_summary, break_seconds, peak_ram_mb, cpu_pct, duration_sec, recovery_event "
                    "FROM ai_task_logs WHERE task_id = ? ORDER BY id DESC LIMIT ?",
                    (task_id, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT task_id, person_name, started_at, finished_at, files_processed, "
                    "cached_reused, newly_extracted, auto_assigned, pending_review, rejections, "
                    "failures, error_summary, break_seconds, peak_ram_mb, cpu_pct, duration_sec, recovery_event "
                    "FROM ai_task_logs ORDER BY id DESC LIMIT ?",
                    (limit,),
                ).fetchall()
        keys = [
            "task_id", "person_name", "started_at", "finished_at", "files_processed",
            "cached_reused", "newly_extracted", "auto_assigned", "pending_review", "rejections",
            "failures", "error_summary", "break_seconds", "peak_ram_mb", "cpu_pct", "duration_sec", "recovery_event",
        ]
        return [dict(zip(keys, r)) for r in rows]

    # ── Power Inhibition ──────────────────────────────────────────────

    def _acquire_power_inhibit(self):
        settings = Settings.load()
        if not settings.prevent_sleep_during_tasks or self._inhibit_proc is not None:
            return
        try:
            self._inhibit_proc = subprocess.Popen(
                [
                    "systemd-inhibit", "--what=idle:sleep",
                    "--who=PhotoStudio", "--why=AI Task Queue Running",
                    "sleep", "86400",
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except Exception:
            self._inhibit_proc = None

    def _release_power_inhibit(self):
        if self._inhibit_proc is not None:
            try:
                self._inhibit_proc.terminate()
                self._inhibit_proc.wait(timeout=2)
            except Exception:
                pass
            self._inhibit_proc = None

    # ── Queue Execution & Cooling Breaks ──────────────────────────────

    def is_running(self) -> bool:
        return self._running

    def is_paused(self) -> bool:
        return self._paused

    def is_in_break(self) -> bool:
        return self._in_break

    def start_queue(self) -> bool:
        with self._lock:
            if self._running:
                return False
            self._running = True
            self._paused = False
            self._cancel_queue_ev.clear()
            self._cancel_task_ids.clear()
            self._acquire_power_inhibit()
            self._worker_thread = threading.Thread(target=self._run_loop, daemon=True)
            self._worker_thread.start()
        return True

    def pause_queue(self):
        self._paused = True
        self.signals.status_message.emit("Task queue paused")

    def resume_queue(self):
        self._paused = False
        self.signals.status_message.emit("Task queue resumed")

    def cancel_queue(self):
        self._cancel_queue_ev.set()
        self._skip_break_ev.set()
        self._paused = False

    def skip_break(self):
        self._skip_break_ev.set()

    def extend_break(self, extra_seconds: int = 300):
        self._extra_break_sec += max(60, int(extra_seconds))

    def _run_cooling_break(self, break_seconds: int, active_tid: Optional[str] = None):
        if self._in_break or break_seconds <= 0 or self._cancel_queue_ev.is_set():
            return
        self._in_break = True
        self._skip_break_ev.clear()
        self._extra_break_sec = 0
        gc.collect()
        rem = break_seconds
        total = break_seconds
        if active_tid:
            with get_db() as conn:
                conn.execute("UPDATE ai_tasks SET status = 'Cooling Break' WHERE task_id = ?", (active_tid,))
            self.signals.queue_changed.emit()

        while rem > 0 and not self._cancel_queue_ev.is_set() and not self._skip_break_ev.is_set():
            if self._extra_break_sec > 0:
                rem += self._extra_break_sec
                total += self._extra_break_sec
                self._extra_break_sec = 0
            self.signals.break_tick.emit(rem, total)
            time.sleep(1.0)
            if not self._paused:
                rem -= 1

        self._in_break = False
        self._active_work_sec = 0.0
        self.signals.break_ended.emit()

    def _next_runnable_task(self) -> Optional[Dict[str, Any]]:
        now_iso = datetime.datetime.now().isoformat(timespec="seconds")
        tasks = self.get_all_tasks()
        for t in tasks:
            ex = str(t.get("execution_device") or "automatic")
            pol = str(t.get("assignment_policy") or "automatic")
            pref = str(t.get("preferred_device_id") or "")
            if pol == "locked" and pref not in ("local_main_pc", "local_cpu", "", None):
                continue
            if ex.startswith("wrk_"):
                continue
            if t["status"] in ("Queued", "Interrupted"):
                return t
            if t["status"] == "Scheduled" and (not t["scheduled_start"] or t["scheduled_start"] <= now_iso):
                return t
        return None

    def _run_loop(self):
        try:
            ensure_ai_face_dirs()
            self._active_work_sec = 0.0
            while not self._cancel_queue_ev.is_set():
                while self._paused and not self._cancel_queue_ev.is_set():
                    time.sleep(0.25)
                if self._cancel_queue_ev.is_set():
                    break

                task = self._next_runnable_task()
                if task is None:
                    # Check if future scheduled tasks remain
                    future = [t for t in self.get_all_tasks() if t["status"] == "Scheduled"]
                    if future:
                        time.sleep(1.0)
                        continue
                    break

                tid = task["task_id"]
                pname = task["person_name"]
                settings = Settings.load()

                # Check cooling break threshold before starting task
                if (
                    self._active_work_sec >= max(60, settings.cooling_work_minutes * 60)
                    or _available_ram_mb() < 450.0
                ):
                    self._run_cooling_break(max(5, settings.cooling_break_minutes * 60), active_tid=tid)
                    if self._cancel_queue_ev.is_set():
                        break

                t_start = time.time()
                start_iso = datetime.datetime.now().isoformat(timespec="seconds")
                self._active_task_id = tid
                self._active_person = pname
                self._active_workers = 1
                scan_mode = "new"
                if ":" in str(task.get("task_type", "")):
                    scan_mode = str(task["task_type"]).split(":", 1)[1] or "new"

                with get_db() as conn:
                    claim = conn.execute(
                        "UPDATE ai_tasks SET status = 'Running', actual_start = COALESCE(actual_start, ?) "
                        "WHERE task_id = ? AND status IN ('Queued', 'Scheduled') "
                        "AND COALESCE(execution_device, 'local_cpu') IN ('local_cpu', 'automatic', '')",
                        (start_iso, tid),
                    )
                    if claim.rowcount != 1:
                        continue
                    lifetime_pending_base = int(conn.execute(
                        "SELECT COUNT(*) FROM person_scan_results WHERE person_name=? AND match_status='pending_review'",
                        (pname,),
                    ).fetchone()[0] or 0)
                self.signals.queue_changed.emit()

                peak_ram = _rss_mb()
                last_db_flush = [0.0]
                last_sig_emit = [0.0]

                def on_prog(d: Dict[str, Any]):
                    nonlocal peak_ram
                    peak_ram = max(peak_ram, _rss_mb())
                    now_t = time.monotonic()
                    enriched = dict(d)
                    enriched["task_id"] = tid
                    enriched["execution_device"] = self.backend.device_name()
                    enriched["new_pending_this_task"] = d.get("pending_review", 0)
                    enriched["total_pending_review"] = lifetime_pending_base + int(d.get("pending_review", 0))
                    enriched["paused"] = self._paused
                    enriched.setdefault("stage", "Paused" if self._paused else "Scanning")
                    tot = max(0, int(d.get("total_to_scan", 0)))
                    sc = int(d.get("scanned", 0))
                    el = max(0.01, float(d.get("elapsed_sec", 0.0)))
                    enriched["speed_fps"] = round(sc / el, 2) if sc > 0 else 0.0
                    self._live_stats[tid] = enriched

                    is_final = (tot > 0 and sc >= tot)
                    if is_final or (now_t - last_db_flush[0]) >= 1.0:
                        last_db_flush[0] = now_t
                        with get_db() as conn:
                            if str(task.get("task_type", "")) == "multi_person_scan":
                                conn.execute(
                                    "UPDATE ai_tasks SET total_work=?, completed_work=?, failed_work=?, "
                                    "pending_review_count=? WHERE task_id=?",
                                    (tot, sc, d.get("unreadable", 0), d.get("pending_review", 0), tid),
                                )
                            else:
                                conn.execute(
                                    "UPDATE ai_tasks SET total_work=?, completed_work=?, failed_work=?, "
                                    "pending_review_count=?, last_checkpoint=? WHERE task_id=?",
                                    (
                                        tot, sc, d.get("unreadable", 0),
                                        d.get("pending_review", 0), d.get("current_file", ""), tid,
                                    ),
                                )
                    if is_final or (now_t - last_sig_emit[0]) >= 0.25:
                        last_sig_emit[0] = now_t
                        self.signals.task_progress.emit(tid, enriched)

                try:
                    ttype = str(task.get("task_type", ""))
                    if ttype == "album_recheck":
                        from .profile_repair_service import recheck_all_people
                        summary = recheck_all_people(
                            progress_cb=on_prog,
                            cancel_check=lambda: self._cancel_queue_ev.is_set() or (tid in self._cancel_task_ids),
                        )
                    elif ttype == "recover_undetectable":
                        from .profile_repair_service import recover_all_undetectable_associations
                        summary = recover_all_undetectable_associations(
                            progress_cb=on_prog,
                            cancel_check=lambda: self._cancel_queue_ev.is_set() or (tid in self._cancel_task_ids),
                            pause_check=lambda: self._paused,
                        )
                    elif ttype == "multi_person_scan":
                        from .person_ai_service import scan_multiple_people
                        try:
                            people_list = json.loads(str(task.get("last_checkpoint") or "[]"))
                        except Exception:
                            people_list = []
                        scope_cfg = None
                        if task.get("scope_json"):
                            try:
                                scope_cfg = json.loads(str(task["scope_json"]))
                            except Exception:
                                scope_cfg = None
                        scan_mode = str((scope_cfg or {}).get("scan_mode") or "new")
                        summary = scan_multiple_people(
                            people_list,
                            progress_callback=on_prog,
                            cancel_check=lambda: self._cancel_queue_ev.is_set() or (tid in self._cancel_task_ids),
                            pause_check=lambda: self._paused,
                            mode=scan_mode,
                            scope_cfg=scope_cfg,
                        )
                    else:
                        scope_cfg = None
                        if task.get("scope_json"):
                            try:
                                scope_cfg = json.loads(str(task["scope_json"]))
                            except Exception:
                                scope_cfg = None
                        summary = self.backend.execute_person_scan(
                            pname,
                            progress_cb=on_prog,
                            cancel_check=lambda: self._cancel_queue_ev.is_set() or (tid in self._cancel_task_ids),
                            pause_check=lambda: self._paused,
                            scan_mode=scan_mode,
                            scope_cfg=scope_cfg,
                        )
                    dur = round(time.time() - t_start, 2)
                    self._active_work_sec += dur
                    fin_iso = datetime.datetime.now().isoformat(timespec="seconds")

                    if summary.get("cancelled"):
                        final_status = "Cancelled"
                    elif summary.get("pending_review", 0) > 0:
                        final_status = "Completed with Pending Review"
                    else:
                        final_status = "Completed"

                    with get_db() as conn:
                        conn.execute(
                            "UPDATE ai_tasks SET status=?, completed_at=?, total_work=?, completed_work=?, "
                            "failed_work=?, pending_review_count=? WHERE task_id=?",
                            (
                                final_status, fin_iso, summary.get("total_to_scan", 0),
                                summary.get("scanned", 0), summary.get("unreadable", 0),
                                summary.get("pending_review", 0), tid,
                            ),
                        )
                        conn.execute(
                            "INSERT INTO ai_task_logs(task_id, person_name, started_at, finished_at, "
                            "files_processed, cached_reused, newly_extracted, auto_assigned, pending_review, "
                            "rejections, failures, peak_ram_mb, cpu_pct, duration_sec) "
                            "VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                            (
                                tid, pname, start_iso, fin_iso, summary.get("scanned", 0),
                                summary.get("reused_cached", 0), summary.get("newly_extracted", 0),
                                summary.get("auto_assigned", 0), summary.get("pending_review", 0),
                                summary.get("rejected", 0), summary.get("unreadable", 0),
                                round(max(peak_ram, _rss_mb()), 1), _cpu_load_pct(), dur,
                            ),
                        )
                    self._write_task_report(tid, pname, summary, dur)

                except Exception as exc:
                    err_str = str(exc)
                    dur = round(time.time() - t_start, 2)
                    fin_iso = datetime.datetime.now().isoformat(timespec="seconds")
                    status = "Awaiting Profile Verification" if err_str.startswith("AWAITING_VERIFICATION") else "Failed"
                    with get_db() as conn:
                        conn.execute(
                            "UPDATE ai_tasks SET status=?, completed_at=?, error_info=? WHERE task_id=?",
                            (status, fin_iso, err_str, tid),
                        )
                        conn.execute(
                            "INSERT INTO ai_task_logs(task_id, person_name, started_at, finished_at, "
                            "failures, error_summary, peak_ram_mb, cpu_pct, duration_sec) "
                            "VALUES(?, ?, ?, ?, 1, ?, ?, ?, ?)",
                            (tid, pname, start_iso, fin_iso, err_str, round(_rss_mb(), 1), _cpu_load_pct(), dur),
                        )

                self.signals.queue_changed.emit()

                # Optional brief cooling break between person tasks if configured
                if (
                    not self._cancel_queue_ev.is_set()
                    and settings.break_between_tasks
                    and self._next_runnable_task() is not None
                    and settings.cooling_break_minutes > 0
                ):
                    # Inter-task short cool-down (5s) or full break if work threshold reached
                    if self._active_work_sec >= max(60, settings.cooling_work_minutes * 60):
                        self._run_cooling_break(settings.cooling_break_minutes * 60)

        finally:
            self._release_power_inhibit()
            self._in_break = False
            self._active_task_id = None
            self._active_person = None
            self._active_workers = 0
            self._running = False
            self.signals.queue_changed.emit()
            self.signals.queue_finished.emit()

    @staticmethod
    def _write_task_report(tid: str, pname: str, summary: Dict[str, Any], dur: float):
        try:
            ensure_ai_face_dirs()
            safe = {k: v for k, v in summary.items() if k != "errors"}
            safe["task_id"] = tid
            safe["duration_sec"] = dur
            out = AI_FACE_REPORTS_V3_DIR / f"{tid}_{pname}.json"
            out.write_text(json.dumps(safe, indent=2))
        except Exception:
            pass

    def generate_overnight_report(self) -> str:
        logs = self.get_task_logs(limit=200)
        tasks = self.get_all_tasks()
        tot_files = sum(l["files_processed"] for l in logs)
        tot_cached = sum(l["cached_reused"] for l in logs)
        tot_new = sum(l["newly_extracted"] for l in logs)
        tot_auto = sum(l["auto_assigned"] for l in logs)
        tot_pend = sum(l["pending_review"] for l in logs)
        tot_fail = sum(l["failures"] for l in logs)
        lines = [
            "=== PhotoStudio Overnight AI Sorting Report ===",
            f"Generated: {datetime.datetime.now().isoformat(timespec='seconds')}",
            f"Queued/Tracked Tasks: {len(tasks)}  |  Logged Runs: {len(logs)}",
            f"Files Processed: {tot_files} (Cached Reused: {tot_cached}, Newly Extracted: {tot_new})",
            f"Auto-Assigned (90%+): {tot_auto}  |  Pending Review (70-89%): {tot_pend}  |  Failures: {tot_fail}",
            "",
            "Per-Task Summary:",
        ]
        for l in logs[:30]:
            lines.append(
                f"  [{l['task_id']}] {l['person_name']}: {l['files_processed']} files "
                f"(cached {l['cached_reused']}, new {l['newly_extracted']}), "
                f"auto={l['auto_assigned']}, review={l['pending_review']}, "
                f"RAM={l['peak_ram_mb']}MB, dur={l['duration_sec']}s"
            )
        txt = "\n".join(lines)
        try:
            ensure_ai_face_dirs()
            (AI_FACE_REPORTS_V3_DIR / "overnight_summary.txt").write_text(txt)
        except Exception:
            pass
        return txt


_scheduler: Optional[LocalTaskScheduler] = None


def get_task_scheduler() -> LocalTaskScheduler:
    global _scheduler
    if _scheduler is None:
        _scheduler = LocalTaskScheduler()
    return _scheduler
