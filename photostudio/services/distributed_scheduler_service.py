"""Intelligent Distributed Task Allocation, Capacity Scoring, Job Batching & Cooling Manager."""
from __future__ import annotations

import datetime
import json
import threading
import time
import uuid
from typing import Any, Dict, List, Optional, Tuple

from ..core.config import AI_MODEL_VERSION, BUILD_VERSION, Settings
from ..core.database import get_db
from .device_manager_service import LOCAL_DEVICE_ID, get_device_manager, log_device_event

_ALLOC_LOCK = threading.RLock()
BATCH_SIZE = 24
HEARTBEAT_TIMEOUT_SEC = 55
LEASE_TIMEOUT_SEC = 120


def _parse_iso(ts: Optional[str]) -> Optional[datetime.datetime]:
    if not ts:
        return None
    try:
        return datetime.datetime.fromisoformat(str(ts)[:19])
    except Exception:
        return None


def get_device_runtime_state(dev: Dict[str, Any], now: Optional[datetime.datetime] = None) -> Dict[str, Any]:
    """Evaluate live availability, cooling remaining seconds, and capacity score for a device."""
    now = now or datetime.datetime.now()
    is_local = int(dev.get("is_local") or 0) == 1
    revoked = int(dev.get("revoked") or 0) == 1
    archived = int(dev.get("archived") or 0) == 1
    raw_enabled = dev.get("enabled")
    enabled = (int(raw_enabled) == 1) if raw_enabled is not None else True
    paused = int(dev.get("paused") or 0) == 1
    trust = str(dev.get("trust_policy") or "always_trust")
    op_mode = str(dev.get("operating_mode") or "balanced")

    if revoked or archived or not enabled or trust in ("blocked", "disabled"):
        return {"eligible": False, "state": "Disabled", "cooling_remaining_sec": 0, "score": -1.0}

    if paused or op_mode == "paused":
        return {"eligible": False, "state": "Paused", "cooling_remaining_sec": 0, "score": -1.0}

    # Heartbeat check for remote workers
    hb_dt = _parse_iso(dev.get("last_heartbeat"))
    hb_age = (now - hb_dt).total_seconds() if hb_dt else 999999.0
    if not is_local and (str(dev.get("status") or "") == "Offline" or hb_age > HEARTBEAT_TIMEOUT_SEC):
        return {"eligible": False, "state": "Offline", "cooling_remaining_sec": 0, "score": -1.0}

    # Independent per-device cooling check
    cool_dt = _parse_iso(dev.get("cooling_until"))
    if cool_dt and cool_dt > now:
        rem = int((cool_dt - now).total_seconds())
        return {"eligible": False, "state": "Cooling", "cooling_remaining_sec": rem, "score": -1.0}

    # Trust authorization check for remote workers
    if not is_local:
        if trust == "ask_every_time" or trust == "manual_only":
            return {"eligible": False, "state": "Awaiting Approval", "cooling_remaining_sec": 0, "score": -1.0}
        if trust == "trust_24h":
            exp = _parse_iso(dev.get("trust_expires_at"))
            if not exp or exp < now:
                return {"eligible": False, "state": "Awaiting Approval", "cooling_remaining_sec": 0, "score": -1.0}

    # Resource checks
    cpu = float(dev.get("cpu_usage_pct") or 0.0)
    cpu_lim = float(dev.get("cpu_limit_pct") or 85.0)
    avail_ram = float(dev.get("avail_ram_mb") or 0.0)
    if op_mode == "idle_only" and cpu > 35.0:
        return {"eligible": False, "state": "Active Use", "cooling_remaining_sec": 0, "score": -1.0}
    if cpu > max(92.0, cpu_lim + 10.0):
        return {"eligible": False, "state": "Overloaded", "cooling_remaining_sec": 0, "score": -1.0}
    if avail_ram > 0 and avail_ram < 500.0:
        return {"eligible": False, "state": "Low RAM", "cooling_remaining_sec": 0, "score": -1.0}

    # Capacity score (hardware + RAM + headroom + version match)
    cores = max(1, int(dev.get("physical_cores") or 2))
    bench = float(dev.get("benchmark_score") or 0.0)
    ram_bonus = min(4.0, (avail_ram / 1024.0)) if avail_ram > 0 else 2.0
    cpu_headroom = max(0.1, (100.0 - cpu) / 100.0)
    ver_bonus = 1.5 if str(dev.get("worker_version") or "") == BUILD_VERSION else 0.5
    mode_mult = 1.25 if op_mode == "max_performance" else (0.75 if op_mode == "background" else 1.0)
    score = (cores * 2.0 + bench * 0.1 + ram_bonus + ver_bonus) * cpu_headroom * mode_mult
    return {
        "eligible": op_mode != "manual_only",
        "manual_eligible": True,
        "state": "Busy" if dev.get("current_task_id") else "Idle",
        "cooling_remaining_sec": 0,
        "score": round(score, 2),
    }


def get_distributed_overview() -> Dict[str, Any]:
    """Return live cluster capacity, device slots, running/queued tasks, and ETA summary."""
    now = datetime.datetime.now()
    dm = get_device_manager()
    dm.ensure_local_device()
    devs = [
        d for d in dm.get_all_devices()
        if not int(d.get("archived") or 0) and not int(d.get("revoked") or 0)
    ]

    with get_db(readonly=True) as conn:
        running_rows = conn.execute(
            "SELECT task_id, person_name, execution_device, COALESCE(assigned_device_id, execution_device), "
            "total_work, completed_work, status, COALESCE(assignment_policy, 'automatic') "
            "FROM ai_tasks WHERE status IN ('Running', 'Preparing', 'Cooling Break')"
        ).fetchall()
        queued_rows = conn.execute(
            "SELECT task_id, person_name, priority, execution_device, COALESCE(assignment_policy, 'automatic'), "
            "COALESCE(preferred_device_id, ''), created_at "
            "FROM ai_tasks WHERE status = 'Queued' ORDER BY priority ASC, queue_pos ASC"
        ).fetchall()
        log_spd = conn.execute(
            "SELECT AVG(spd) FROM ("
            "  SELECT CAST(files_processed AS REAL) / MAX(0.1, duration_sec) AS spd "
            "  FROM ai_task_logs WHERE files_processed > 0 AND duration_sec > 0.5 ORDER BY id DESC LIMIT 10"
            ")"
        ).fetchone()[0]

    busy_by_dev: Dict[str, int] = {}
    task_by_dev: Dict[str, str] = {}
    for tid, pname, ex_dev, as_dev, tot, done, st, pol in running_rows:
        key = LOCAL_DEVICE_ID if ex_dev in ("local_cpu", LOCAL_DEVICE_ID, "", None) else ex_dev
        busy_by_dev[key] = busy_by_dev.get(key, 0) + 1
        task_by_dev[key] = f"{pname} ({done}/{tot})"

    total_slots = 0
    free_slots = 0
    busy_cnt = 0
    idle_cnt = 0
    cooling_cnt = 0
    offline_cnt = 0
    device_cards: List[Dict[str, Any]] = []

    for d in devs:
        did = d["device_id"]
        rt = get_device_runtime_state(d, now=now)
        lim = max(1, int(d.get("concurrency_limit") or 1))
        used = busy_by_dev.get(did, 0)
        st = rt["state"]
        if st == "Offline":
            offline_cnt += 1
        elif st == "Cooling":
            cooling_cnt += 1
        elif used >= lim:
            busy_cnt += 1
        elif rt["eligible"] or rt.get("manual_eligible"):
            idle_cnt += 1

        if rt["eligible"] and st not in ("Offline", "Disabled", "Paused", "Cooling"):
            total_slots += lim
            free_slots += max(0, lim - used)

        # Find next eligible queued task for this device
        next_task = "—"
        for q_tid, q_p, _pri, _ex, q_pol, q_pref, _ca in queued_rows:
            if q_pol == "locked" and q_pref != did:
                continue
            if q_pol == "preferred" and q_pref == did:
                next_task = q_p
                break
            if q_pol in ("automatic", "preferred"):
                next_task = q_p
                break

        device_cards.append({
            "device_id": did,
            "device_name": d.get("device_name", did),
            "is_local": int(d.get("is_local") or 0) == 1,
            "state": "Busy" if used >= lim and st not in ("Offline", "Cooling", "Paused") else st,
            "cooling_remaining_sec": rt["cooling_remaining_sec"],
            "slots_used": used,
            "slots_total": lim,
            "score": rt["score"],
            "current_task": task_by_dev.get(did) or d.get("current_person") or "Idle",
            "next_task": next_task,
            "operating_mode": d.get("operating_mode") or "balanced",
            "cpu_usage_pct": float(d.get("cpu_usage_pct") or 0.0),
            "avail_ram_mb": float(d.get("avail_ram_mb") or 0.0),
        })

    rem_work = sum(max(0, int(r[4] or 0) - int(r[5] or 0)) for r in running_rows)
    comb_speed = round(float(log_spd or 1.5) * max(1, busy_cnt + min(1, free_slots)), 2)
    eta_sec = round(rem_work / max(0.5, comb_speed), 0) if rem_work > 0 else 0

    return {
        "total_computers": len(devs),
        "total_slots": total_slots,
        "free_slots": free_slots,
        "busy_computers": busy_cnt,
        "idle_computers": idle_cnt,
        "cooling_computers": cooling_cnt,
        "offline_computers": offline_cnt,
        "running_tasks": len(running_rows),
        "queued_tasks": len(queued_rows),
        "combined_speed_fps": comb_speed,
        "estimated_queue_eta_sec": eta_sec,
        "devices": device_cards,
    }


def _select_best_device_for_task(
    task: Dict[str, Any],
    eligible_devs: List[Tuple[Dict[str, Any], Dict[str, Any]]],
    free_slots_map: Dict[str, int],
    local_cache_ratio: float,
    uncached_count: int = 0,
) -> Optional[str]:
    """Choose best available device respecting policy ('automatic'|'preferred'|'locked')."""
    pol = str(task.get("assignment_policy") or "automatic")
    pref = str(task.get("preferred_device_id") or "")
    if not pref and task.get("execution_device") not in (None, "", "local_cpu", "automatic"):
        # Legacy explicit assignment on queued tasks
        pref = str(task["execution_device"])

    avail = [(d, rt) for d, rt in eligible_devs if free_slots_map.get(d["device_id"], 0) > 0]
    if not avail:
        return None

    if pol == "locked":
        for d, rt in avail:
            if d["device_id"] == pref and rt.get("manual_eligible"):
                return d["device_id"]
        return None

    if pol == "preferred" and pref:
        for d, rt in avail:
            if d["device_id"] == pref and (rt["eligible"] or rt.get("manual_eligible")):
                return d["device_id"]

    # Automatic (or preferred fallback): score eligible devices
    auto_cands = [(d, rt) for d, rt in avail if rt["eligible"]]
    if not auto_cands:
        return None

    # For small workloads (<= 40 uncached items), local execution avoids remote lease/transfer overhead
    if uncached_count > 0 and uncached_count <= 40:
        for d, _rt in auto_cands:
            if d["device_id"] == LOCAL_DEVICE_ID:
                return LOCAL_DEVICE_ID

    def _eff_score(pair):
        d, rt = pair
        sc = rt["score"]
        # Prefer local_main_pc if >= 80% embeddings are already cached locally (avoid network transfer)
        if d["device_id"] == LOCAL_DEVICE_ID and local_cache_ratio >= 0.80:
            sc += 50.0
        # For remote workers, factor in benchmark throughput vs network overhead
        bench = float(d.get("benchmark_score") or 0.0)
        if d["device_id"] != LOCAL_DEVICE_ID and bench > 0:
            sc += min(5.0, bench * 0.05)
        return sc

    best_dev, _ = max(auto_cands, key=_eff_score)
    return best_dev["device_id"]


def _create_remote_batches_for_task(conn, task_id: str, person_name: str, device_id: str) -> Tuple[int, int]:
    """Create distributed_jobs batches for uncached media; return (total_eligible, created_batches)."""
    settings = Settings.load()
    existing_jobs = conn.execute(
        "SELECT COUNT(*) FROM distributed_jobs WHERE task_id = ?", (task_id,)
    ).fetchone()[0]
    if existing_jobs > 0:
        # Re-assign any un-completed queued jobs for this task to device_id
        conn.execute(
            "UPDATE distributed_jobs SET assigned_device_id = ? WHERE task_id = ? AND status = 'Queued'",
            (device_id, task_id),
        )
        tot = conn.execute("SELECT COALESCE(SUM(total_items), 0) FROM distributed_jobs WHERE task_id = ?", (task_id,)).fetchone()[0]
        return int(tot), int(existing_jobs)

    # Find photos not yet in person_scan_results and not yet cached in face_embeddings
    priv_sql = "AND m.hidden = 0 " if settings.restrict_private_to_local else ""
    uncached_rows = conn.execute(
        f"SELECT m.path FROM media m "
        f"WHERE m.kind = 'photo' {priv_sql}"
        f"AND NOT EXISTS (SELECT 1 FROM person_scan_results psr WHERE psr.person_name = ? AND psr.path = m.path) "
        f"AND NOT EXISTS (SELECT 1 FROM face_embeddings fe WHERE fe.path = m.path AND fe.model_version = ?) "
        f"ORDER BY m.date DESC",
        (person_name, AI_MODEL_VERSION),
    ).fetchall()
    paths = [r[0] for r in uncached_rows]
    if not paths:
        return 0, 0

    now_iso = datetime.datetime.now().isoformat(timespec="seconds")
    dyn_batch = 10 if len(paths) <= 120 else BATCH_SIZE
    batches = [paths[i:i + dyn_batch] for i in range(0, len(paths), dyn_batch)]
    for b_idx, b_paths in enumerate(batches):
        jid = f"job_{uuid.uuid4().hex[:10]}"
        conn.execute(
            "INSERT INTO distributed_jobs"
            "(job_id, task_id, person_name, batch_index, assigned_device_id, status, media_paths_json, total_items, created_at, updated_at) "
            "VALUES(?, ?, ?, ?, ?, 'Queued', ?, ?, ?, ?)",
            (jid, task_id, person_name, b_idx, device_id, json.dumps(b_paths), len(b_paths), now_iso, now_iso),
        )
    return len(paths), len(batches)


def recover_stale_leases_and_cooling() -> Dict[str, int]:
    """Recover expired job leases, offline worker tasks, and expired cooling timers."""
    now = datetime.datetime.now()
    now_iso = now.isoformat(timespec="seconds")
    recovered_jobs = 0
    cleared_devices = 0

    with get_db() as conn:
        # 1. Clear expired cooling timers
        conn.execute(
            "UPDATE connected_devices SET cooling_until = NULL, work_started_at = ? "
            "WHERE cooling_until IS NOT NULL AND cooling_until <= ?",
            (now_iso, now_iso),
        )

        # 2. Enforce independent 180-min work -> 10-min cooling for busy devices
        settings = Settings.load()
        work_limit_sec = max(60, int(settings.cooling_work_minutes) * 60)
        break_sec = max(60, int(settings.cooling_break_minutes) * 60)
        busy_devs = conn.execute(
            "SELECT device_id, work_started_at FROM connected_devices "
            "WHERE current_task_id IS NOT NULL AND work_started_at IS NOT NULL AND cooling_until IS NULL"
        ).fetchall()
        for did, ws in busy_devs:
            ws_dt = _parse_iso(ws)
            if ws_dt and (now - ws_dt).total_seconds() >= work_limit_sec:
                c_until = (now + datetime.timedelta(seconds=break_sec)).isoformat(timespec="seconds")
                conn.execute(
                    "UPDATE connected_devices SET cooling_until = ?, work_started_at = NULL WHERE device_id = ?",
                    (c_until, did),
                )

        # 3. Mark stale remote workers Offline & recover expired leases
        cutoff = (now - datetime.timedelta(seconds=HEARTBEAT_TIMEOUT_SEC)).isoformat(timespec="seconds")
        stale_devs = [
            r[0] for r in conn.execute(
                "SELECT device_id FROM connected_devices WHERE is_local = 0 AND status != 'Offline' "
                "AND (last_heartbeat IS NULL OR last_heartbeat < ?)",
                (cutoff,),
            ).fetchall()
        ]
        for did in stale_devs:
            conn.execute(
                "UPDATE connected_devices SET status = 'Offline', current_task_id = NULL, current_person = NULL WHERE device_id = ?",
                (did,),
            )
            cleared_devices += 1

        # 4. Recover expired Leased jobs (preserve Completed batches & embeddings!)
        exp_jobs = conn.execute(
            "SELECT dj.job_id, dj.task_id, COALESCE(at.assignment_policy, 'automatic') "
            "FROM distributed_jobs dj LEFT JOIN ai_tasks at ON dj.task_id = at.task_id "
            "WHERE dj.status = 'Leased' AND dj.lease_expires_at < ?",
            (now_iso,),
        ).fetchall()
        for jid, tid, pol in exp_jobs:
            if pol == "locked":
                conn.execute(
                    "UPDATE distributed_jobs SET status = 'Queued', lease_expires_at = NULL, retry_count = retry_count + 1, updated_at = ? WHERE job_id = ?",
                    (now_iso, jid),
                )
            else:
                conn.execute(
                    "UPDATE distributed_jobs SET status = 'Queued', assigned_device_id = NULL, lease_expires_at = NULL, retry_count = retry_count + 1, updated_at = ? WHERE job_id = ?",
                    (now_iso, jid),
                )
            recovered_jobs += 1

    return {"recovered_jobs": recovered_jobs, "stale_devices_marked_offline": cleared_devices}


def finalize_distributed_task_if_complete(task_id: str) -> bool:
    """When all distributed_jobs for task_id are Completed, score cached embeddings & run post-scan verification."""
    with get_db(readonly=True) as conn:
        trow = conn.execute(
            "SELECT person_name, status, execution_device FROM ai_tasks WHERE task_id = ?", (task_id,)
        ).fetchone()
        if not trow or trow[1] != "Running":
            return False
        rem = conn.execute(
            "SELECT COUNT(*) FROM distributed_jobs WHERE task_id = ? AND status != 'Completed'", (task_id,)
        ).fetchone()[0]
        tot_jobs = conn.execute("SELECT COUNT(*) FROM distributed_jobs WHERE task_id = ?", (task_id,)).fetchone()[0]
    if tot_jobs == 0 or rem > 0:
        return False

    with get_db() as conn:
        claim = conn.execute(
            "UPDATE ai_tasks SET status='Finalizing' WHERE task_id=? AND status='Running'",
            (task_id,),
        )
        if claim.rowcount != 1:
            return False

    pname = trow[0]
    ex_dev = trow[2]
    # Run local matching + second-stage verification on all newly cached embeddings (fast!)
    from .task_scheduler_service import LocalTaskBackend
    try:
        summary = LocalTaskBackend().execute_person_scan(
            pname,
            progress_cb=lambda _d: None,
            cancel_check=lambda: False,
            pause_check=lambda: False,
            scan_mode="new",
        )
        fin_iso = datetime.datetime.now().isoformat(timespec="seconds")
        final_status = "Completed with Pending Review" if summary.get("pending_review", 0) > 0 else "Completed"
        with get_db() as conn:
            conn.execute(
                "UPDATE ai_tasks SET status=?, completed_at=?, pending_review_count=? WHERE task_id=?",
                (final_status, fin_iso, summary.get("pending_review", 0), task_id),
            )
            conn.execute(
                "UPDATE connected_devices SET current_task_id = NULL, current_person = NULL WHERE device_id = ? AND current_task_id = ?",
                (ex_dev, task_id),
            )
        log_device_event(ex_dev, "task_completed", f"Completed distributed task {task_id} ({pname})", task_id=task_id)
        return True
    except Exception as exc:
        with get_db() as conn:
            conn.execute(
                "UPDATE ai_tasks SET status='Awaiting Profile Verification', error_info=? WHERE task_id=?",
                (str(exc), task_id),
            )
            conn.execute(
                "UPDATE connected_devices SET current_task_id = NULL, current_person = NULL WHERE device_id = ? AND current_task_id = ?",
                (ex_dev, task_id),
            )
        return False


def run_allocator_tick(start_local_fn=None) -> Dict[str, Any]:
    """Single authoritative tick: recover stale leases, finalize finished remote tasks, and assign next queued tasks."""
    with _ALLOC_LOCK:
        rec = recover_stale_leases_and_cooling()
        now = datetime.datetime.now()
        now_iso = now.isoformat(timespec="seconds")
        dm = get_device_manager()
        dm.ensure_local_device()

        devs = [
            d for d in dm.get_all_devices()
            if not int(d.get("archived") or 0) and not int(d.get("revoked") or 0)
        ]
        elig_pairs: List[Tuple[Dict[str, Any], Dict[str, Any]]] = []
        for d in devs:
            rt = get_device_runtime_state(d, now=now)
            if rt["eligible"] or rt.get("manual_eligible"):
                elig_pairs.append((d, rt))

        with get_db(readonly=True) as conn:
            running_rows = conn.execute(
                "SELECT task_id, execution_device FROM ai_tasks WHERE status IN ('Running', 'Preparing', 'Cooling Break')"
            ).fetchall()
            queued_rows = conn.execute(
                "SELECT task_id, person_name, task_type, priority, queue_pos, created_at, execution_device, "
                "COALESCE(assignment_policy, 'automatic'), COALESCE(preferred_device_id, '') "
                "FROM ai_tasks WHERE status = 'Queued' "
                "ORDER BY priority ASC, queue_pos ASC"
            ).fetchall()
            total_media = max(1, int(conn.execute("SELECT COUNT(*) FROM media WHERE hidden = 0 AND kind = 'photo'").fetchone()[0] or 1))
            cached_cnt = int(conn.execute("SELECT COUNT(DISTINCT path) FROM face_embeddings WHERE model_version = ?", (AI_MODEL_VERSION,)).fetchone()[0] or 0)

        # Finalize any remote Running tasks whose distributed_jobs are all done
        for r_tid, r_dev in running_rows:
            if r_dev not in ("local_cpu", LOCAL_DEVICE_ID, "", None):
                finalize_distributed_task_if_complete(r_tid)

        # Recompute free slots per device
        busy_counts: Dict[str, int] = {}
        for _tid, ex_dev in running_rows:
            key = LOCAL_DEVICE_ID if ex_dev in ("local_cpu", LOCAL_DEVICE_ID, "", None) else ex_dev
            busy_counts[key] = busy_counts.get(key, 0) + 1

        free_slots: Dict[str, int] = {}
        for d, _rt in elig_pairs:
            did = d["device_id"]
            lim = max(1, int(d.get("concurrency_limit") or 1))
            free_slots[did] = max(0, lim - busy_counts.get(did, 0))

        # Anti-starvation aging: boost queued tasks waiting > 30 min
        def _eff_pri(r):
            pri = int(r[3] or 5)
            cdt = _parse_iso(r[5])
            if cdt and (now - cdt).total_seconds() > 1800:
                pri = max(1, pri - 1)
            return (pri, int(r[4] or 0))

        queued_sorted = sorted(queued_rows, key=_eff_pri)
        local_cache_ratio = cached_cnt / total_media
        dispatched: List[Dict[str, str]] = []

        for q in queued_sorted:
            tid, pname, ttype, pri, qpos, _ca, ex_dev, pol, pref = q
            if not str(ttype).startswith("person_scan"):
                # Non-scan system tasks run locally
                if free_slots.get(LOCAL_DEVICE_ID, 0) > 0:
                    free_slots[LOCAL_DEVICE_ID] -= 1
                    if start_local_fn:
                        start_local_fn()
                continue

            task_dict = {
                "task_id": tid,
                "person_name": pname,
                "execution_device": ex_dev,
                "assignment_policy": pol,
                "preferred_device_id": pref,
            }
            chosen_did = _select_best_device_for_task(task_dict, elig_pairs, free_slots, local_cache_ratio)
            if not chosen_did:
                continue

            if chosen_did == LOCAL_DEVICE_ID:
                free_slots[chosen_did] -= 1
                with get_db() as conn:
                    conn.execute(
                        "UPDATE ai_tasks SET execution_device = ?, assigned_device_id = ? WHERE task_id = ?",
                        (LOCAL_DEVICE_ID, LOCAL_DEVICE_ID, tid),
                    )
                if start_local_fn:
                    start_local_fn()
                dispatched.append({"task_id": tid, "person_name": pname, "device_id": LOCAL_DEVICE_ID})
            else:
                # Dispatch batches into distributed_jobs for the remote Windows/Ubuntu worker
                with get_db() as conn:
                    tot_items, n_batches = _create_remote_batches_for_task(conn, tid, pname, chosen_did)
                    if n_batches > 0:
                        free_slots[chosen_did] -= 1
                        conn.execute(
                            "UPDATE ai_tasks SET status = 'Running', actual_start = COALESCE(actual_start, ?), "
                            "execution_device = ?, assigned_device_id = ?, total_work = ? WHERE task_id = ?",
                            (now_iso, chosen_did, chosen_did, tot_items, tid),
                        )
                        conn.execute(
                            "UPDATE connected_devices SET current_task_id = ?, current_person = ?, "
                            "work_started_at = COALESCE(work_started_at, ?) WHERE device_id = ?",
                            (tid, pname, now_iso, chosen_did),
                        )
                        dispatched.append({"task_id": tid, "person_name": pname, "device_id": chosen_did})
                    else:
                        # All media already cached in face_embeddings -> run fast local matching without consuming remote slot
                        conn.execute(
                            "UPDATE ai_tasks SET execution_device = ?, assigned_device_id = ? WHERE task_id = ?",
                            (LOCAL_DEVICE_ID, LOCAL_DEVICE_ID, tid),
                        )
                        if start_local_fn:
                            start_local_fn()
                        dispatched.append({"task_id": tid, "person_name": pname, "device_id": LOCAL_DEVICE_ID})

        return {"recovered": rec, "dispatched": dispatched}


def set_task_assignment(
    task_id: str,
    policy: str = "automatic",
    device_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Assign or migrate a task using 'automatic' | 'preferred' | 'locked' policy."""
    pol = policy if policy in ("automatic", "preferred", "locked") else "automatic"
    now_iso = datetime.datetime.now().isoformat(timespec="seconds")
    with get_db() as conn:
        row = conn.execute("SELECT status, execution_device FROM ai_tasks WHERE task_id = ?", (task_id,)).fetchone()
        if not row:
            return {"ok": False, "error": "Task not found"}
        st, _old_dev = row
        if pol == "automatic":
            conn.execute(
                "UPDATE ai_tasks SET assignment_policy='automatic', preferred_device_id=NULL WHERE task_id=?",
                (task_id,),
            )
            if st == "Queued":
                conn.execute("UPDATE ai_tasks SET execution_device='automatic', assigned_device_id=NULL WHERE task_id=?", (task_id,))
        else:
            target = device_id or LOCAL_DEVICE_ID
            conn.execute(
                "UPDATE ai_tasks SET assignment_policy=?, preferred_device_id=?, execution_device=?, assigned_device_id=? WHERE task_id=?",
                (pol, target, target, target, task_id),
            )
            if st == "Running":
                if target == LOCAL_DEVICE_ID:
                    conn.execute(
                        "UPDATE ai_tasks SET status='Queued', execution_device='local_cpu', assigned_device_id=?, updated_at=? WHERE task_id=?",
                        (LOCAL_DEVICE_ID, now_iso, task_id),
                    )
                    conn.execute(
                        "UPDATE distributed_jobs SET status='Cancelled', lease_expires_at=NULL, updated_at=? "
                        "WHERE task_id=? AND status IN ('Queued', 'Leased')",
                        (now_iso, task_id),
                    )
                else:
                    conn.execute(
                        "UPDATE distributed_jobs SET assigned_device_id=?, status='Queued', lease_expires_at=NULL, updated_at=? "
                        "WHERE task_id=? AND status IN ('Queued', 'Leased')",
                        (target, now_iso, task_id),
                    )
    return {"ok": True, "task_id": task_id, "policy": pol, "device_id": device_id}


def rebalance_queued_tasks() -> int:
    """Reset non-locked queued tasks to automatic so the allocator assigns them to best available devices."""
    with get_db() as conn:
        cur = conn.execute(
            "UPDATE ai_tasks SET execution_device='automatic', assigned_device_id=NULL "
            "WHERE status='Queued' AND COALESCE(assignment_policy, 'automatic') != 'locked'"
        )
        cnt = cur.rowcount
    run_allocator_tick()
    return int(cnt)
