"""Database layer: schema, migrations, connections, and query helpers."""
import os
import sqlite3
import shutil
import datetime
import threading
import time
from pathlib import Path
from contextlib import contextmanager
from typing import Optional, List, Tuple, Any

from . import config as _cfg
from .config import is_drive_mounted

SCHEMA_VERSION = 15


def _active_db_path() -> Path:
    """Return active SQLite DB path (supports isolated PHOTOSTUDIO_TEST_DB for tests)."""
    test_db = os.environ.get("PHOTOSTUDIO_TEST_DB", "").strip()
    return Path(test_db).expanduser().resolve() if test_db else _cfg.DB_PATH

# ── Schema DDL ───────────────────────────────────────────────────────
_SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT
);

CREATE TABLE IF NOT EXISTS media (
    path      TEXT PRIMARY KEY,
    kind      TEXT NOT NULL,       -- 'photo' | 'video'
    date      TEXT,                -- ISO-8601 capture date
    stamp     INTEGER,             -- st_mtime_ns for change detection
    size      INTEGER,
    width     INTEGER,
    height    INTEGER,
    duration  REAL,                -- video duration in seconds
    fav       INTEGER DEFAULT 0,
    hidden    INTEGER DEFAULT 0,
    trash_date TEXT,               -- when moved to trash
    hash      TEXT,
    faces     INTEGER,
    reviewed  INTEGER DEFAULT 0,
    exif_json TEXT,                -- cached EXIF data
    id        INTEGER,             -- persistent unique media_id
    phash     TEXT                 -- perceptual hash (dhash hex)
);

CREATE TABLE IF NOT EXISTS albums (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT UNIQUE NOT NULL,
    description TEXT DEFAULT '',
    cover_path  TEXT,
    created     TEXT,
    position    INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS album_media (
    album_id  INTEGER NOT NULL,
    path      TEXT NOT NULL,
    position  INTEGER DEFAULT 0,
    PRIMARY KEY (album_id, path),
    FOREIGN KEY (album_id) REFERENCES albums(id) ON DELETE CASCADE,
    FOREIGN KEY (path) REFERENCES media(path) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS people (
    name       TEXT PRIMARY KEY,
    cover_path TEXT,
    color      TEXT,
    person_id  INTEGER             -- persistent unique database ID
);

CREATE TABLE IF NOT EXISTS person_media (
    path  TEXT NOT NULL,
    name  TEXT NOT NULL,
    PRIMARY KEY (path, name),
    FOREIGN KEY (path) REFERENCES media(path) ON DELETE CASCADE,
    FOREIGN KEY (name) REFERENCES people(name) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS sorting_drafts (
    path  TEXT NOT NULL,
    name  TEXT NOT NULL,
    PRIMARY KEY (path, name)
);

CREATE TABLE IF NOT EXISTS duplicate_groups (
    group_id  INTEGER,
    path      TEXT NOT NULL,
    is_kept   INTEGER DEFAULT 0,
    ignored   INTEGER DEFAULT 0,
    PRIMARY KEY (group_id, path)
);

CREATE TABLE IF NOT EXISTS face_regions (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    path    TEXT NOT NULL,
    x       INTEGER,
    y       INTEGER,
    w       INTEGER,
    h       INTEGER,
    confidence REAL,
    person_name TEXT,
    quality_status TEXT DEFAULT 'ok',   -- 'ok', 'unclear', 'no_face'
    review_status  TEXT DEFAULT 'pending', -- 'pending', 'confirmed', 'rejected', 'skipped'
    FOREIGN KEY (path) REFERENCES media(path) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS edit_history (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    path     TEXT NOT NULL,
    action   TEXT,
    params   TEXT,
    result   TEXT,
    created  TEXT
);

CREATE TABLE IF NOT EXISTS trash (
    path         TEXT PRIMARY KEY,
    original_loc TEXT,
    deleted_at   TEXT,
    auto_delete  TEXT
);

CREATE TABLE IF NOT EXISTS private_media (
    path      TEXT PRIMARY KEY,
    encrypted BLOB,
    salt      BLOB,
    nonce     BLOB,
    added_at  TEXT
);

CREATE TABLE IF NOT EXISTS person_rejections (
    person_name TEXT NOT NULL,
    path TEXT NOT NULL,
    rejected_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY(person_name, path)
);

CREATE TABLE IF NOT EXISTS person_references (
    person_name TEXT NOT NULL,
    path TEXT NOT NULL,
    added_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY(person_name, path)
);

CREATE TABLE IF NOT EXISTS face_embeddings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    media_id INTEGER NOT NULL,
    path TEXT NOT NULL,
    face_idx INTEGER NOT NULL DEFAULT 0,
    x INTEGER,
    y INTEGER,
    w INTEGER,
    h INTEGER,
    det_score REAL,
    quality_ok INTEGER DEFAULT 1,
    embedding BLOB NOT NULL,
    crop_path TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(path, face_idx)
);

CREATE TABLE IF NOT EXISTS person_face_refs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    person_id INTEGER NOT NULL,
    person_name TEXT NOT NULL,
    source_path TEXT NOT NULL,
    face_idx INTEGER DEFAULT 0,
    embedding BLOB NOT NULL,
    status TEXT DEFAULT 'verified',     -- 'verified' | 'provisional' | 'removed'
    ref_version INTEGER DEFAULT 1,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(person_name, source_path, face_idx)
);

CREATE TABLE IF NOT EXISTS person_profile_files (
    person_name TEXT NOT NULL,
    source_path TEXT NOT NULL,
    media_id INTEGER DEFAULT 0,
    media_kind TEXT DEFAULT 'photo',
    stamp INTEGER DEFAULT 0,
    file_size INTEGER DEFAULT 0,
    model_version TEXT,
    face_count INTEGER DEFAULT 0,
    status TEXT DEFAULT 'processed',    -- 'verified' | 'ambiguous_pending' | 'no_usable_faces' | 'failed' | 'processed'
    updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY(person_name, source_path)
);

CREATE TABLE IF NOT EXISTS person_scan_state (
    person_name TEXT PRIMARY KEY,
    person_id INTEGER NOT NULL,
    ref_version INTEGER DEFAULT 1,
    last_scan_at TEXT
);

CREATE TABLE IF NOT EXISTS person_scan_results (
    person_name TEXT NOT NULL,
    path TEXT NOT NULL,
    ref_version INTEGER NOT NULL,
    match_status TEXT NOT NULL,         -- 'auto_assigned' | 'pending_review' | 'confirmed' | 'rejected' | 'skipped' | 'no_match' | 'unreadable'
    confidence REAL DEFAULT 0.0,
    face_idx INTEGER DEFAULT 0,
    x INTEGER DEFAULT 0,
    y INTEGER DEFAULT 0,
    w INTEGER DEFAULT 0,
    h INTEGER DEFAULT 0,
    crop_path TEXT,
    updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY(person_name, path, face_idx)
);

CREATE TABLE IF NOT EXISTS ai_tasks (
    task_id TEXT PRIMARY KEY,
    person_id INTEGER NOT NULL,
    person_name TEXT NOT NULL,
    task_type TEXT DEFAULT 'person_scan',
    priority INTEGER DEFAULT 5,
    queue_pos INTEGER DEFAULT 0,
    created_at TEXT NOT NULL,
    scheduled_start TEXT,
    actual_start TEXT,
    completed_at TEXT,
    execution_device TEXT DEFAULT 'local_cpu',
    status TEXT DEFAULT 'Queued',
    total_work INTEGER DEFAULT 0,
    completed_work INTEGER DEFAULT 0,
    failed_work INTEGER DEFAULT 0,
    pending_review_count INTEGER DEFAULT 0,
    last_checkpoint TEXT,
    retry_count INTEGER DEFAULT 0,
    error_info TEXT,
    profile_version INTEGER DEFAULT 1,
    model_version TEXT
);

CREATE TABLE IF NOT EXISTS ai_task_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id TEXT NOT NULL,
    person_name TEXT NOT NULL,
    started_at TEXT,
    finished_at TEXT,
    files_processed INTEGER DEFAULT 0,
    cached_reused INTEGER DEFAULT 0,
    newly_extracted INTEGER DEFAULT 0,
    auto_assigned INTEGER DEFAULT 0,
    pending_review INTEGER DEFAULT 0,
    rejections INTEGER DEFAULT 0,
    failures INTEGER DEFAULT 0,
    error_summary TEXT,
    break_seconds INTEGER DEFAULT 0,
    peak_ram_mb REAL DEFAULT 0.0,
    cpu_pct REAL DEFAULT 0.0,
    duration_sec REAL DEFAULT 0.0,
    recovery_event TEXT
);

CREATE INDEX IF NOT EXISTS idx_ai_tasks_status ON ai_tasks(status, queue_pos);
CREATE INDEX IF NOT EXISTS idx_ai_task_logs_tid ON ai_task_logs(task_id);

CREATE TABLE IF NOT EXISTS connected_devices (
    device_id TEXT PRIMARY KEY,
    device_name TEXT NOT NULL,
    is_local INTEGER DEFAULT 0,
    os_name TEXT,
    os_version TEXT,
    cpu_vendor TEXT,
    cpu_model TEXT,
    cpu_gen TEXT,
    physical_cores INTEGER DEFAULT 1,
    logical_threads INTEGER DEFAULT 1,
    arch TEXT,
    instruction_sets_json TEXT,
    total_ram_mb REAL DEFAULT 0.0,
    avail_ram_mb REAL DEFAULT 0.0,
    gpu_model TEXT,
    accel_backends_json TEXT,
    storage_type TEXT,
    storage_free_gb REAL DEFAULT 0.0,
    worker_version TEXT,
    protocol_version TEXT,
    status TEXT DEFAULT 'Offline',
    readiness TEXT DEFAULT 'Available',
    paused INTEGER DEFAULT 0,
    enabled INTEGER DEFAULT 1,
    priority INTEGER DEFAULT 5,
    concurrency_limit INTEGER DEFAULT 1,
    cooling_work_min INTEGER DEFAULT 180,
    cooling_break_min INTEGER DEFAULT 10,
    ac_power_only INTEGER DEFAULT 0,
    min_battery_pct INTEGER DEFAULT 20,
    pause_on_active_use INTEGER DEFAULT 0,
    cpu_limit_pct INTEGER DEFAULT 85,
    ram_limit_mb INTEGER DEFAULT 4096,
    cpu_usage_pct REAL DEFAULT 0.0,
    worker_ram_mb REAL DEFAULT 0.0,
    temperature_c REAL,
    net_mbps REAL DEFAULT 0.0,
    benchmark_score REAL DEFAULT 0.0,
    benchmark_json TEXT,
    current_task_id TEXT,
    current_person TEXT,
    last_heartbeat TEXT,
    last_connected_at TEXT,
    ip_address TEXT,
    auth_token_hash TEXT,
    revoked INTEGER DEFAULT 0,
    error_info TEXT,
    created_at TEXT
);

CREATE TABLE IF NOT EXISTS pairing_tokens (
    code TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    used INTEGER DEFAULT 0,
    used_by_device_id TEXT
);

CREATE TABLE IF NOT EXISTS distributed_jobs (
    job_id TEXT PRIMARY KEY,
    task_id TEXT NOT NULL,
    person_name TEXT NOT NULL,
    batch_index INTEGER DEFAULT 0,
    assigned_device_id TEXT,
    status TEXT DEFAULT 'Queued',
    media_paths_json TEXT NOT NULL,
    total_items INTEGER DEFAULT 0,
    completed_items INTEGER DEFAULT 0,
    failed_items INTEGER DEFAULT 0,
    lease_expires_at TEXT,
    retry_count INTEGER DEFAULT 0,
    acknowledged INTEGER DEFAULT 0,
    created_at TEXT,
    updated_at TEXT
);

CREATE TABLE IF NOT EXISTS device_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    device_id TEXT NOT NULL,
    task_id TEXT,
    job_id TEXT,
    level TEXT DEFAULT 'INFO',
    event_type TEXT,
    message TEXT,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_dist_jobs_task ON distributed_jobs(task_id, status);
CREATE INDEX IF NOT EXISTS idx_dist_jobs_dev ON distributed_jobs(assigned_device_id, status);
CREATE INDEX IF NOT EXISTS idx_device_logs_dev ON device_logs(device_id, id DESC);

CREATE TABLE IF NOT EXISTS media_health (
    path TEXT PRIMARY KEY,
    media_kind TEXT DEFAULT 'video',
    status TEXT NOT NULL,
    codec TEXT,
    container TEXT,
    duration REAL DEFAULT 0.0,
    width INTEGER DEFAULT 0,
    height INTEGER DEFAULT 0,
    rotation INTEGER DEFAULT 0,
    opencv_ok INTEGER DEFAULT 0,
    ffmpeg_ok INTEGER DEFAULT 0,
    error_detail TEXT,
    recovered_path TEXT,
    checked_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_media_health_status ON media_health(status);

CREATE TABLE IF NOT EXISTS person_face_quarantine (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    orig_ref_id INTEGER,
    person_name TEXT NOT NULL,
    source_path TEXT NOT NULL,
    face_idx INTEGER DEFAULT 0,
    embedding BLOB,
    similarity_self REAL DEFAULT 0.0,
    competing_person TEXT,
    similarity_competing REAL DEFAULT 0.0,
    reason TEXT,
    status TEXT DEFAULT 'quarantined',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS album_recheck_results (
    person_name TEXT NOT NULL,
    path TEXT NOT NULL,
    face_idx INTEGER DEFAULT 0,
    classification TEXT NOT NULL,
    new_score REAL DEFAULT 0.0,
    competing_person TEXT,
    competing_score REAL DEFAULT 0.0,
    checked_at TEXT NOT NULL,
    PRIMARY KEY(person_name, path)
);

CREATE TABLE IF NOT EXISTS connection_approvals (
    request_id TEXT PRIMARY KEY,
    device_id TEXT NOT NULL,
    device_name TEXT,
    ip_address TEXT,
    status TEXT DEFAULT 'Pending',
    approved_by TEXT,
    policy_granted TEXT,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    decided_at TEXT
);

CREATE TABLE IF NOT EXISTS online_audit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    actor TEXT,
    action TEXT NOT NULL,
    target TEXT,
    ip_address TEXT,
    created_at TEXT NOT NULL
);

-- Indexes for performance
CREATE INDEX IF NOT EXISTS idx_media_date ON media(date DESC);
CREATE INDEX IF NOT EXISTS idx_media_kind ON media(kind);
CREATE INDEX IF NOT EXISTS idx_media_hidden ON media(hidden);
CREATE INDEX IF NOT EXISTS idx_media_fav ON media(fav);
CREATE INDEX IF NOT EXISTS idx_media_hash ON media(hash);
CREATE INDEX IF NOT EXISTS idx_person_media_name ON person_media(name);
CREATE INDEX IF NOT EXISTS idx_person_media_path ON person_media(path);
CREATE INDEX IF NOT EXISTS idx_sorting_drafts_name ON sorting_drafts(name);
CREATE INDEX IF NOT EXISTS idx_sorting_drafts_path ON sorting_drafts(path);
CREATE INDEX IF NOT EXISTS idx_album_media_album ON album_media(album_id);
CREATE INDEX IF NOT EXISTS idx_face_regions_path ON face_regions(path);
CREATE INDEX IF NOT EXISTS idx_trash_deleted ON trash(deleted_at);
CREATE INDEX IF NOT EXISTS idx_face_embeddings_path ON face_embeddings(path);
CREATE INDEX IF NOT EXISTS idx_face_embeddings_media_id ON face_embeddings(media_id);
CREATE INDEX IF NOT EXISTS idx_person_face_refs_name ON person_face_refs(person_name, status);
CREATE INDEX IF NOT EXISTS idx_person_face_refs_src ON person_face_refs(person_name, source_path);
CREATE INDEX IF NOT EXISTS idx_person_profile_files_name ON person_profile_files(person_name, status);
CREATE INDEX IF NOT EXISTS idx_person_scan_results_status ON person_scan_results(person_name, match_status);
CREATE INDEX IF NOT EXISTS idx_person_media_name_path ON person_media(name, path);
CREATE INDEX IF NOT EXISTS idx_ai_tasks_status_pos ON ai_tasks(status, queue_pos);
CREATE INDEX IF NOT EXISTS idx_album_recheck_person_cls ON album_recheck_results(person_name, classification);
CREATE INDEX IF NOT EXISTS idx_face_embeddings_quality ON face_embeddings(path, quality_ok);
"""


def _apply_schema(conn: sqlite3.Connection):
    """Create or update schema safely, migrating existing tables without data loss."""
    conn.executescript(_SCHEMA)

    # Safe column migrations for existing V1/V2 databases
    media_cols = {r[1] for r in conn.execute("PRAGMA table_info(media)").fetchall()}
    if 'id' not in media_cols:
        conn.execute("ALTER TABLE media ADD COLUMN id INTEGER")
    if 'phash' not in media_cols:
        conn.execute("ALTER TABLE media ADD COLUMN phash TEXT")
    conn.execute("UPDATE media SET id = rowid WHERE id IS NULL")
    conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_media_id ON media(id)")
    conn.execute("DROP TRIGGER IF EXISTS trg_media_assign_id")
    conn.execute("""
        CREATE TRIGGER IF NOT EXISTS trg_media_assign_id
        AFTER INSERT ON media
        WHEN NEW.id IS NULL
        BEGIN
            UPDATE media SET id = MAX(
                COALESCE((SELECT CAST(value AS INTEGER) FROM meta WHERE key='next_media_id'), 1),
                COALESCE((SELECT MAX(id) + 1 FROM media), 1)
            ) WHERE rowid = NEW.rowid;
            INSERT OR REPLACE INTO meta(key, value)
            VALUES('next_media_id', CAST((SELECT id + 1 FROM media WHERE rowid = NEW.rowid) AS TEXT));
        END;
    """)

    people_cols = {r[1] for r in conn.execute("PRAGMA table_info(people)").fetchall()}
    if 'person_id' not in people_cols:
        conn.execute("ALTER TABLE people ADD COLUMN person_id INTEGER")
    conn.execute("UPDATE people SET person_id = rowid WHERE person_id IS NULL")
    conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_people_person_id ON people(person_id)")
    conn.execute("DROP TRIGGER IF EXISTS trg_people_assign_id")
    conn.execute("""
        CREATE TRIGGER IF NOT EXISTS trg_people_assign_id
        AFTER INSERT ON people
        WHEN NEW.person_id IS NULL
        BEGIN
            UPDATE people SET person_id = MAX(
                COALESCE((SELECT CAST(value AS INTEGER) FROM meta WHERE key='next_person_id'), 1),
                COALESCE((SELECT MAX(person_id) + 1 FROM people), 1)
            ) WHERE rowid = NEW.rowid;
            INSERT OR REPLACE INTO meta(key, value)
            VALUES('next_person_id', CAST((SELECT person_id + 1 FROM people WHERE rowid = NEW.rowid) AS TEXT));
        END;
    """)

    # V4 AI Profile & global embedding cache metadata migrations
    def _add_col_if_missing(table: str, col: str, col_def: str):
        existing = {r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}
        if col not in existing:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {col_def}")

    for col, cdef in [
        ("stamp", "INTEGER DEFAULT 0"),
        ("file_size", "INTEGER DEFAULT 0"),
        ("landmarks_json", "TEXT"),
        ("quality_score", "REAL DEFAULT 0.0"),
        ("orientation", "TEXT DEFAULT 'front'"),
        ("video_timestamp", "REAL DEFAULT 0.0"),
        ("model_version", "TEXT"),
    ]:
        _add_col_if_missing("face_embeddings", col, cdef)

    for col, cdef in [
        ("media_id", "INTEGER"),
        ("stamp", "INTEGER DEFAULT 0"),
        ("file_size", "INTEGER DEFAULT 0"),
        ("x", "INTEGER DEFAULT 0"),
        ("y", "INTEGER DEFAULT 0"),
        ("w", "INTEGER DEFAULT 0"),
        ("h", "INTEGER DEFAULT 0"),
        ("landmarks_json", "TEXT"),
        ("quality_score", "REAL DEFAULT 0.0"),
        ("orientation", "TEXT DEFAULT 'front'"),
        ("video_timestamp", "REAL DEFAULT 0.0"),
        ("match_score", "REAL DEFAULT 1.0"),
        ("model_version", "TEXT"),
        ("updated_at", "TEXT"),
    ]:
        _add_col_if_missing("person_face_refs", col, cdef)

    for col, cdef in [
        ("last_scan_stats_json", "TEXT"),
        ("created_at", "TEXT"),
        ("updated_at", "TEXT"),
    ]:
        _add_col_if_missing("person_scan_state", col, cdef)

    for col, cdef in [
        ("media_kind", "TEXT DEFAULT 'photo'"),
        ("video_timestamp", "REAL DEFAULT 0.0"),
        ("orientation", "TEXT DEFAULT 'front'"),
    ]:
        _add_col_if_missing("person_scan_results", col, cdef)

    for col, cdef in [
        ("face_uid", "TEXT"),
        ("provenance", "TEXT DEFAULT 'manual'"),
        ("quarantined", "INTEGER DEFAULT 0"),
    ]:
        _add_col_if_missing("person_face_refs", col, cdef)

    for col, cdef in [
        ("trust_policy", "TEXT DEFAULT 'always_trust'"),
        ("trust_expires_at", "TEXT"),
        ("mac_address", "TEXT"),
        ("wol_supported", "INTEGER DEFAULT 0"),
        ("auto_connect", "INTEGER DEFAULT 1"),
        ("auto_action", "TEXT DEFAULT 'connect_accept'"),
        ("archived", "INTEGER DEFAULT 0"),
        ("is_test_device", "INTEGER DEFAULT 0"),
        ("notes", "TEXT DEFAULT ''"),
        ("operating_mode", "TEXT DEFAULT 'balanced'"),
        ("work_started_at", "TEXT"),
        ("cooling_until", "TEXT"),
        ("update_status", "TEXT DEFAULT 'Up to date'"),
        ("update_target_version", "TEXT"),
        ("update_requested", "INTEGER DEFAULT 0"),
        ("update_error", "TEXT"),
        ("worker_state", "TEXT DEFAULT 'Idle'"),
        ("last_submit_at", "TEXT"),
    ]:
        _add_col_if_missing("connected_devices", col, cdef)

    for col, cdef in [
        ("assignment_policy", "TEXT DEFAULT 'automatic'"),
        ("preferred_device_id", "TEXT"),
        ("assigned_device_id", "TEXT"),
        ("scan_scope_json", "TEXT"),
    ]:
        _add_col_if_missing("ai_tasks", col, cdef)

    conn.executescript("""
        CREATE TABLE IF NOT EXISTS person_groups (
            group_id TEXT PRIMARY KEY,
            name TEXT NOT NULL UNIQUE,
            cover_media_path TEXT,
            shared_ai_approved INTEGER DEFAULT 0,
            shared_ai_person_id INTEGER,
            created_at TEXT,
            updated_at TEXT
        );
        CREATE TABLE IF NOT EXISTS person_group_members (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            group_id TEXT NOT NULL,
            member_type TEXT NOT NULL,
            member_name TEXT NOT NULL,
            sort_order INTEGER DEFAULT 0,
            is_private INTEGER DEFAULT 0,
            added_at TEXT,
            UNIQUE(group_id, member_type, member_name)
        );
        CREATE TABLE IF NOT EXISTS folder_org_history (
            op_id TEXT PRIMARY KEY,
            group_id TEXT,
            actions_json TEXT,
            undone INTEGER DEFAULT 0,
            created_at TEXT
        );
        CREATE TABLE IF NOT EXISTS review_audit_log (
            audit_id TEXT PRIMARY KEY,
            person_name TEXT,
            action_type TEXT,
            affected_count INTEGER DEFAULT 0,
            affected_items_json TEXT,
            undone INTEGER DEFAULT 0,
            created_at TEXT
        );
        CREATE TABLE IF NOT EXISTS mobile_devices (
            device_id TEXT PRIMARY KEY,
            device_name TEXT,
            device_model TEXT,
            os_version TEXT,
            auth_token_hash TEXT,
            permissions_json TEXT,
            private_authorized INTEGER DEFAULT 0,
            approved_networks_json TEXT,
            ip_address TEXT,
            last_seen TEXT,
            revoked INTEGER DEFAULT 0,
            created_at TEXT
        );
        CREATE TABLE IF NOT EXISTS mobile_pairing_tokens (
            code TEXT PRIMARY KEY,
            expires_at TEXT,
            used INTEGER DEFAULT 0,
            created_at TEXT
        );
        CREATE TABLE IF NOT EXISTS mobile_sync_rules (
            rule_id TEXT PRIMARY KEY,
            device_id TEXT,
            phone_folder TEXT,
            pc_dest_folder TEXT,
            sync_mode TEXT DEFAULT 'phone_to_pc',
            enabled INTEGER DEFAULT 1,
            exclude_private INTEGER DEFAULT 1,
            last_sync_at TEXT
        );
        CREATE TABLE IF NOT EXISTS mobile_transfers (
            transfer_id TEXT PRIMARY KEY,
            device_id TEXT,
            direction TEXT,
            source_path TEXT,
            dest_path TEXT,
            file_size INTEGER DEFAULT 0,
            sha256 TEXT,
            bytes_transferred INTEGER DEFAULT 0,
            status TEXT,
            error_detail TEXT,
            created_at TEXT,
            updated_at TEXT
        );
        CREATE TABLE IF NOT EXISTS operation_journal (
            op_id TEXT PRIMARY KEY,
            op_type TEXT NOT NULL,
            total_items INTEGER DEFAULT 0,
            completed_items INTEGER DEFAULT 0,
            failed_items INTEGER DEFAULT 0,
            status TEXT NOT NULL,
            payload_json TEXT,
            undo_json TEXT,
            error_detail TEXT,
            created_at TEXT,
            updated_at TEXT
        );
        CREATE TABLE IF NOT EXISTS mobile_change_log (
            seq INTEGER PRIMARY KEY AUTOINCREMENT,
            entity_type TEXT NOT NULL,
            entity_id TEXT NOT NULL,
            action TEXT NOT NULL,
            changed_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS sync_cursors (
            device_id TEXT PRIMARY KEY,
            last_seq INTEGER DEFAULT 0,
            updated_at TEXT
        );
        CREATE TABLE IF NOT EXISTS sync_tombstones (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            device_id TEXT NOT NULL,
            rel_path TEXT NOT NULL,
            sha256 TEXT,
            created_at TEXT,
            UNIQUE(device_id, rel_path)
        );
        CREATE TABLE IF NOT EXISTS apk_releases (
            release_id TEXT PRIMARY KEY,
            channel TEXT NOT NULL,
            package_name TEXT NOT NULL,
            version_code INTEGER NOT NULL,
            version_name TEXT NOT NULL,
            min_sdk INTEGER DEFAULT 28,
            sha256 TEXT NOT NULL,
            cert_sha256 TEXT,
            changelog TEXT,
            apk_path TEXT NOT NULL,
            file_size INTEGER DEFAULT 0,
            created_at TEXT
        );
        CREATE TABLE IF NOT EXISTS people_subscriptions (
            device_id TEXT NOT NULL,
            person_name TEXT NOT NULL,
            auto_download INTEGER DEFAULT 1,
            updated_at TEXT,
            PRIMARY KEY (device_id, person_name)
        );
        CREATE INDEX IF NOT EXISTS idx_media_hidden_date_path ON media(hidden, date DESC, path);
        CREATE INDEX IF NOT EXISTS idx_media_kind_hidden_date ON media(hidden, kind, date DESC, path);
        CREATE INDEX IF NOT EXISTS idx_media_fav_hidden_date ON media(hidden, fav, date DESC, path);
        CREATE INDEX IF NOT EXISTS idx_psr_match_status ON person_scan_results(match_status, path);
        CREATE INDEX IF NOT EXISTS idx_psr_summary_cover ON person_scan_results(person_name, match_status, confidence, updated_at);
        CREATE INDEX IF NOT EXISTS idx_psr_status_conf ON person_scan_results(match_status, confidence DESC, updated_at DESC);
        CREATE INDEX IF NOT EXISTS idx_psr_person_status_conf ON person_scan_results(person_name, match_status, confidence DESC);
        CREATE INDEX IF NOT EXISTS idx_person_face_refs_name_qual ON person_face_refs(person_name, status, quality_score DESC);
        CREATE INDEX IF NOT EXISTS idx_person_media_path_name ON person_media(path, name);
    """)

    for col, cdef in [
        ("installation_id", "TEXT"),
        ("installation_type", "TEXT DEFAULT 'normal'"),
        ("apk_version", "TEXT"),
        ("backup_dest_dir", "TEXT"),
        ("upload_speed_kbps", "REAL DEFAULT 0.0"),
        ("download_speed_kbps", "REAL DEFAULT 0.0"),
        ("storage_free_mb", "REAL DEFAULT 0.0"),
        ("approval_status", "TEXT DEFAULT 'approved'"),
    ]:
        _add_col_if_missing("mobile_devices", col, cdef)

    _add_col_if_missing("ai_tasks", "scope_json", "TEXT")

    # Set schema version
    conn.execute(
        "INSERT OR REPLACE INTO meta(key, value) VALUES('schema_version', ?)",
        (str(SCHEMA_VERSION),)
    )


def _get_version(conn: sqlite3.Connection) -> int:
    """Get current schema version."""
    try:
        row = conn.execute(
            "SELECT value FROM meta WHERE key='schema_version'"
        ).fetchone()
        return int(row[0]) if row else 0
    except sqlite3.OperationalError:
        return 0


_DB_WRITE_LOCK = threading.RLock()
_RO_POOL_LOCK = threading.Lock()
_RO_POOL: List[Tuple[Tuple[str, Optional[int]], sqlite3.Connection]] = []
_RO_POOL_MAX = 4


def _drain_ro_pool() -> None:
    with _RO_POOL_LOCK:
        items = list(_RO_POOL)
        _RO_POOL.clear()
    for _, c in items:
        try:
            c.close()
        except Exception:
            pass


def _close_ro_tls_conn() -> None:
    _drain_ro_pool()


@contextmanager
def get_db(readonly: bool = False):
    """Context manager for database connections.

    Uses WAL mode + centrally coordinated write lock + BEGIN IMMEDIATE with bounded retries
    to prevent 'database is locked' errors during concurrent scan & manual review.
    Read-only connections share a bounded 4-slot LIFO pool to cap per-thread cache bloat.
    """
    if not os.environ.get("PHOTOSTUDIO_TEST_DB", "").strip() and not is_drive_mounted():
        _drain_ro_pool()
        raise RuntimeError('External drive disconnected')

    dbp = _active_db_path()
    dbp.parent.mkdir(parents=True, exist_ok=True)
    if not dbp.is_file():
        with _DB_WRITE_LOCK:
            if not dbp.is_file():
                init_db()

    dbp_str = str(dbp)
    uri = dbp.as_uri()
    if readonly:
        uri += '?mode=ro'

    lock_acquired = False
    lock_wait_ms = 0.0
    if not readonly:
        t_lk = time.perf_counter()
        _DB_WRITE_LOCK.acquire()
        lock_wait_ms = (time.perf_counter() - t_lk) * 1000.0
        lock_acquired = True
        if lock_wait_ms >= 100.0:
            try:
                from ..services.diagnostics_service import record_operation_metric
                record_operation_metric("db_lock", "db_write_lock_wait", lock_wait_ms, lock_wait_ms=lock_wait_ms)
            except Exception:
                pass

    conn = None
    db_key: Tuple[str, Optional[int]] = (dbp_str, None)
    pool_eligible = readonly
    stale_to_close: List[sqlite3.Connection] = []
    try:
        if readonly:
            try:
                db_ino = dbp.stat().st_ino
            except OSError:
                db_ino = None
            db_key = (dbp_str, db_ino)
            with _RO_POOL_LOCK:
                while _RO_POOL:
                    ckey, cand = _RO_POOL.pop()
                    if ckey == db_key:
                        try:
                            if not cand.in_transaction:
                                conn = cand
                                break
                        except Exception:
                            pass
                    stale_to_close.append(cand)
            for sc in stale_to_close:
                try:
                    sc.close()
                except Exception:
                    pass

        if conn is None:
            conn = sqlite3.connect(
                uri if readonly else dbp_str,
                uri=readonly,
                timeout=30,
                isolation_level=None,
                check_same_thread=False,
            )
            conn.execute("PRAGMA busy_timeout=30000")
            if not readonly:
                conn.execute("PRAGMA journal_mode=WAL")
                conn.execute("PRAGMA synchronous=NORMAL")
                conn.execute("PRAGMA wal_autocheckpoint=1000")
                conn.execute("PRAGMA cache_size=-4000")
            else:
                conn.execute("PRAGMA cache_size=-2000")
            conn.execute("PRAGMA foreign_keys=ON")
            conn.execute("PRAGMA temp_store=MEMORY")

        begin_sql = "BEGIN" if readonly else "BEGIN IMMEDIATE"
        for attempt in range(6):
            try:
                conn.execute(begin_sql)
                break
            except sqlite3.OperationalError as exc:
                if ("locked" in str(exc).lower() or "busy" in str(exc).lower()) and attempt < 5:
                    time.sleep(0.05 * (attempt + 1))
                    continue
                raise

        yield conn
        conn.execute("COMMIT")
    except Exception:
        pool_eligible = False
        if conn is not None:
            try:
                conn.execute("ROLLBACK")
            except Exception:
                pass
            try:
                conn.close()
            except Exception:
                pass
            conn = None
        if readonly and not is_drive_mounted():
            _drain_ro_pool()
        raise
    finally:
        if conn is not None:
            returned = False
            if pool_eligible and not conn.in_transaction:
                with _RO_POOL_LOCK:
                    if len(_RO_POOL) < _RO_POOL_MAX:
                        _RO_POOL.append((db_key, conn))
                        returned = True
            if not returned:
                try:
                    conn.close()
                except Exception:
                    pass
        if lock_acquired:
            _DB_WRITE_LOCK.release()


@contextmanager
def get_legacy_db():
    """Read-only connection to the V5.5 organizer database."""
    if not _cfg.LEGACY_DB_PATH.is_file():
        raise FileNotFoundError(f'Legacy database not found: {_cfg.LEGACY_DB_PATH}')

    conn = sqlite3.connect(
        _cfg.LEGACY_DB_PATH.as_uri() + '?mode=ro',
        uri=True, timeout=30
    )
    try:
        yield conn
    finally:
        conn.close()


def init_db():
    """Initialize or migrate the database."""
    _drain_ro_pool()
    dbp = _active_db_path()
    dbp.parent.mkdir(parents=True, exist_ok=True)

    # Backup before migration if DB exists
    if dbp.is_file():
        ver = 0
        try:
            c = sqlite3.connect(str(dbp), timeout=10)
            ver = _get_version(c)
            c.close()
        except Exception:
            pass
        if ver > SCHEMA_VERSION:
            raise RuntimeError(
                f"Database schema version {ver} is newer than supported version {SCHEMA_VERSION}"
            )
        if ver < SCHEMA_VERSION and (ver > 0 or dbp == _cfg.DB_PATH):
            backup_db(dbp, label=f"pre_v{ver}_to_v{SCHEMA_VERSION}")

    conn = sqlite3.connect(str(dbp), timeout=30)
    try:
        conn.execute("PRAGMA journal_mode=WAL")
        _apply_schema(conn)
        conn.commit()
    finally:
        conn.close()


def ensure_performance_indexes() -> None:
    """Idempotently ensure V9 query-plan indexes exist on the active database."""
    stmts = (
        "CREATE INDEX IF NOT EXISTS idx_psr_status_conf ON person_scan_results(match_status, confidence DESC, updated_at DESC)",
        "CREATE INDEX IF NOT EXISTS idx_psr_person_status_conf ON person_scan_results(person_name, match_status, confidence DESC)",
        "CREATE INDEX IF NOT EXISTS idx_person_face_refs_name_qual ON person_face_refs(person_name, status, quality_score DESC)",
        "CREATE INDEX IF NOT EXISTS idx_person_media_path_name ON person_media(path, name)",
    )
    with get_db() as conn:
        for sql in stmts:
            try:
                conn.execute(sql)
            except sqlite3.OperationalError:
                pass
        conn.execute("ANALYZE")


def _file_sha256(path: Path) -> str:
    import hashlib
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_backup(backup_path: Path) -> Tuple[bool, str]:
    """Verify a SQLite backup file using PRAGMA quick_check and optional .meta.json SHA-256 sidecar."""
    bp = Path(backup_path)
    if not bp.is_file():
        return False, f"Backup file not found: {bp}"
    meta_path = bp.with_suffix(bp.suffix + ".meta.json")
    if meta_path.is_file():
        import json
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            expected_sha = str(meta.get("sha256") or "").lower()
            if expected_sha and _file_sha256(bp).lower() != expected_sha:
                return False, "Backup SHA-256 checksum mismatch"
        except Exception as exc:
            return False, f"Invalid backup metadata: {exc}"
    try:
        conn = sqlite3.connect(f"file:{bp}?mode=ro", uri=True, timeout=10)
        try:
            res = str(conn.execute("PRAGMA quick_check").fetchone()[0]).lower()
            if res != "ok":
                return False, f"SQLite quick_check failed: {res}"
        finally:
            conn.close()
    except Exception as exc:
        return False, f"SQLite integrity check error: {exc}"
    return True, "ok"


def backup_db(db_path: Optional[Path] = None, label: str = "") -> Optional[Path]:
    """Create and verify a timestamped SQLite backup with SHA-256 metadata sidecar."""
    import json
    src_path = Path(db_path) if db_path is not None else _active_db_path()
    if not src_path.is_file():
        return None
    _cfg.BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.datetime.now().strftime('%Y%m%d_%H%M%S_%f')
    suffix = f"_{label}" if label else ""
    dest = _cfg.BACKUP_DIR / f'photostudio_{ts}{suffix}.db'
    tmp_dest = _cfg.BACKUP_DIR / f'.photostudio_{ts}{suffix}.db.tmp'
    src_c = sqlite3.connect(str(src_path), timeout=30)
    dst_c = sqlite3.connect(str(tmp_dest))
    try:
        src_c.backup(dst_c)
        dst_c.commit()
        check = str(dst_c.execute("PRAGMA quick_check").fetchone()[0]).lower()
        if check != "ok":
            raise RuntimeError(f"Backup integrity check failed: {check}")
        schema_ver = _get_version(dst_c)
        counts = {}
        for tbl in ("media", "people", "albums", "person_face_refs"):
            try:
                counts[tbl] = int(dst_c.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0])
            except sqlite3.OperationalError:
                pass
        dst_c.close()
        src_c.close()
        os.replace(tmp_dest, dest)
        meta = {
            "source_db": str(src_path),
            "backup_file": str(dest),
            "created_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "schema_version": schema_ver,
            "sha256": _file_sha256(dest),
            "size_bytes": dest.stat().st_size,
            "row_counts": counts,
            "label": label,
        }
        meta_path = dest.with_suffix(dest.suffix + ".meta.json")
        meta_tmp = meta_path.with_suffix(meta_path.suffix + ".tmp")
        meta_tmp.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
        os.replace(meta_tmp, meta_path)
    except Exception:
        try:
            dst_c.close()
        except Exception:
            pass
        try:
            src_c.close()
        except Exception:
            pass
        tmp_dest.unlink(missing_ok=True)
        raise
    return dest


def restore_db_backup(backup_path: Path, target_db_path: Optional[Path] = None) -> dict:
    """Safely restore a verified SQLite backup with automatic pre-rollback snapshot."""
    bp = Path(backup_path)
    ok, reason = verify_backup(bp)
    if not ok:
        raise ValueError(f"Backup verification failed: {reason}")
    target = Path(target_db_path) if target_db_path is not None else _active_db_path()
    _drain_ro_pool()
    safety_backup = None
    if target.is_file():
        safety_backup = backup_db(target, label="pre_rollback")
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp_restore = target.parent / f".{target.name}.restore.tmp"
    shutil.copy2(bp, tmp_restore)
    chk_ok, chk_reason = verify_backup(tmp_restore)
    if not chk_ok:
        tmp_restore.unlink(missing_ok=True)
        raise RuntimeError(f"Staged restore copy failed verification: {chk_reason}")
    with _DB_WRITE_LOCK:
        for suffix in ("-wal", "-shm"):
            Path(str(target) + suffix).unlink(missing_ok=True)
        os.replace(tmp_restore, target)
    return {
        "ok": True,
        "restored_from": str(bp),
        "target_db": str(target),
        "safety_backup": str(safety_backup) if safety_backup else None,
        "verified": True,
    }


def run_wal_checkpoint(mode: str = "PASSIVE") -> Tuple[int, int, int]:
    """Run a controlled WAL checkpoint (PASSIVE, FULL, or TRUNCATE) outside a transaction."""
    if mode not in ("PASSIVE", "FULL", "TRUNCATE"):
        mode = "PASSIVE"
    if not os.environ.get("PHOTOSTUDIO_TEST_DB", "").strip() and not is_drive_mounted():
        raise RuntimeError('External drive disconnected')
    dbp = _active_db_path()
    if not dbp.is_file():
        return (0, 0, 0)
    with _DB_WRITE_LOCK:
        conn = sqlite3.connect(str(dbp), timeout=30, isolation_level=None)
        try:
            row = conn.execute(f"PRAGMA wal_checkpoint({mode})").fetchone()
            return (int(row[0]), int(row[1]), int(row[2])) if row else (0, 0, 0)
        finally:
            conn.close()


def import_legacy_data():
    """Import people and labels from the V5.5 organizer database.

    This is read-only: we never modify the legacy database.
    Returns a summary string.
    """
    if not _cfg.LEGACY_DB_PATH.is_file():
        return 'No legacy database found'

    imported_people = 0
    imported_labels = 0

    with get_legacy_db() as legacy:
        with get_db() as db:
            # Import people
            for (name,) in legacy.execute('SELECT name FROM people'):
                # Generate a consistent color
                h = 0
                for ch in name.lower():
                    h = ((h * 31) + ord(ch)) & 0xFFFFFFFF
                color = f'hsl({h % 360}, 65%, 34%)'
                db.execute(
                    'INSERT OR IGNORE INTO people(name, color) VALUES(?, ?)',
                    (name, color)
                )
                imported_people += 1

            # Import confirmed labels (sorted items)
            for (media_path, person_name) in legacy.execute(
                'SELECT m.path, l.name FROM media m '
                'JOIN labels l ON m.id = l.id '
                'WHERE m.state = "sorted"'
            ):
                db.execute(
                    'INSERT OR IGNORE INTO people(name) VALUES(?)',
                    (person_name,)
                )
                # Only import if media record exists
                exists = db.execute(
                    'SELECT 1 FROM media WHERE path = ?', (media_path,)
                ).fetchone()
                if exists:
                    db.execute(
                        'INSERT OR IGNORE INTO person_media(path, name) VALUES(?, ?)',
                        (media_path, person_name)
                    )
                    imported_labels += 1

            # Ensure default folder albums exist
            folders = db.execute('''
                SELECT DISTINCT
                    CASE
                        WHEN INSTR(path, '/') > 0 THEN SUBSTR(path, 1, INSTR(path, '/') - 1)
                        ELSE 'Root'
                    END as album_name
                FROM media WHERE hidden=0
            ''').fetchall()
            for (name,) in folders:
                db.execute('INSERT OR IGNORE INTO albums(name, description) VALUES(?, ?)', (name, f'Folder album {name}'))
                album_id = db.execute('SELECT id FROM albums WHERE name=?', (name,)).fetchone()[0]
                if name == 'Root':
                    db.execute('''
                        INSERT OR IGNORE INTO album_media(album_id, path)
                        SELECT ?, path FROM media WHERE hidden=0 AND INSTR(path, '/') = 0
                    ''', (album_id,))
                else:
                    db.execute('''
                        INSERT OR IGNORE INTO album_media(album_id, path)
                        SELECT ?, path FROM media WHERE hidden=0 AND INSTR(path, '/') > 0 AND SUBSTR(path, 1, INSTR(path, '/') - 1) = ?
                    ''', (album_id, name))

    return f'Imported {imported_people} people, {imported_labels} assignments'


def integrity_check() -> str:
    """Run SQLite integrity check on the active database without creating a file."""
    dbp = _active_db_path()
    if not dbp.is_file():
        return 'missing'
    conn = sqlite3.connect(f"{dbp.as_uri()}?mode=ro", uri=True, timeout=30)
    try:
        result = conn.execute("PRAGMA integrity_check").fetchone()
        return result[0] if result else 'unknown'
    finally:
        conn.close()


# ── Query helpers ────────────────────────────────────────────────────

def get_media_count(conn: sqlite3.Connection, kind: str = None,
                    hidden: bool = False) -> int:
    """Count media records."""
    q = 'SELECT COUNT(*) FROM media WHERE hidden = ?'
    args: list = [int(hidden)]
    if kind:
        q += ' AND kind = ?'
        args.append(kind)
    return conn.execute(q, args).fetchone()[0]


def get_people(conn: sqlite3.Connection) -> List[Tuple[str, str, int]]:
    """Get all people with colors and counts."""
    return conn.execute(
        'SELECT p.name, p.color, '
        '(SELECT COUNT(*) FROM person_media pm WHERE pm.name = p.name) '
        'FROM people p ORDER BY p.name COLLATE NOCASE'
    ).fetchall()


def get_person_media_count(conn: sqlite3.Connection, name: str) -> int:
    """Count media for a person."""
    row = conn.execute(
        'SELECT COUNT(*) FROM person_media WHERE name = ?', (name,)
    ).fetchone()
    return row[0] if row else 0


def get_person_id(conn: sqlite3.Connection, name: str) -> Optional[int]:
    """Return persistent unique person_id for a person name."""
    row = conn.execute(
        'SELECT person_id FROM people WHERE name = ?', (name,)
    ).fetchone()
    if row and row[0] is not None:
        return int(row[0])
    return None


def get_media_id(conn: sqlite3.Connection, path: str) -> Optional[int]:
    """Return persistent unique media_id for a media path."""
    row = conn.execute(
        'SELECT id FROM media WHERE path = ?', (path,)
    ).fetchone()
    if row and row[0] is not None:
        return int(row[0])
    return None
