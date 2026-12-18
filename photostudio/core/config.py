"""Application configuration and path management."""
import os
import sys
import json
import subprocess
from pathlib import Path
from typing import Optional
from dataclasses import dataclass, field, asdict

BUILD_VERSION = '7.0.0'
PROTOCOL_VERSION = '1.0'
AI_MODEL_VERSION = 'yunet_2023mar+sface_2021dec_v1'


def get_git_commit() -> str:
    """Return short git commit ID for the source/installed build."""
    pkg_root = Path(__file__).resolve().parents[2]
    try:
        out = subprocess.check_output(
            ['git', '-C', str(pkg_root), 'rev-parse', '--short', 'HEAD'],
            stderr=subprocess.DEVNULL, text=True, timeout=2
        ).strip()
        if out:
            return out
    except Exception:
        pass
    version_file = pkg_root / 'BUILD_INFO'
    if version_file.is_file():
        return version_file.read_text().strip()
    return 'unknown'


# ── Drive & directory constants ──────────────────────────────────────
_DATA_DIR_ENV = os.environ.get('PHOTOSTUDIO_DATA_DIR', '').strip()
_DRIVE_ENV = os.environ.get('PHOTOSTUDIO_DRIVE', '').strip()
_MODEL_DIR_ENV = os.environ.get('PHOTOSTUDIO_MODEL_DIR', '').strip()
_LEGACY_THUMB_ENV = os.environ.get('PHOTOSTUDIO_LEGACY_THUMB_DIR', '').strip()

if _DATA_DIR_ENV:
    APP_DIR = Path(_DATA_DIR_ENV).expanduser().resolve()
    DRIVE_ROOT = Path(_DRIVE_ENV).expanduser().resolve() if _DRIVE_ENV else (APP_DIR / 'library')
    SOURCE_DIR = DRIVE_ROOT
else:
    DRIVE_ROOT = Path(_DRIVE_ENV or '/run/media/akhilesh/AKHILESH')
    SOURCE_DIR = DRIVE_ROOT / 'm51'
    APP_DIR = SOURCE_DIR / 'PhotoStudio'

LEGACY_THUMB_DIR: Optional[Path] = Path(_LEGACY_THUMB_ENV).expanduser().resolve() if _LEGACY_THUMB_ENV else None
V9_TEST_OUTPUT_DIR = APP_DIR / 'v9_test_outputs'


_FUNCTIONAL_TEST_MODE_ACTIVE = False


def is_isolated_data_dir() -> bool:
    """Return True when APP_DIR is isolated outside SOURCE_DIR (e.g. ~/.local/share/photostudio-v9-isolated)."""
    if not _DATA_DIR_ENV:
        return False
    try:
        app_r = APP_DIR.resolve()
        src_r = SOURCE_DIR.resolve()
        return app_r != src_r and src_r not in app_r.parents
    except Exception:
        return bool(_DATA_DIR_ENV)


def is_functional_test_mode() -> bool:
    """Return True only when isolated Functional Test Mode (Mode B) has been verified & activated."""
    return bool(_FUNCTIONAL_TEST_MODE_ACTIVE)


def set_functional_test_mode(enabled: bool) -> None:
    global _FUNCTIONAL_TEST_MODE_ACTIVE
    _FUNCTIONAL_TEST_MODE_ACTIVE = bool(enabled)


def is_safe_preview_mode() -> bool:
    """Return True when running in read-only personal-library safe preview mode (Mode A)."""
    if _FUNCTIONAL_TEST_MODE_ACTIVE:
        return False
    return os.environ.get('PHOTOSTUDIO_SAFE_PREVIEW_MODE', '0').strip() in ('1', 'true', 'yes')


def is_external_media_mutation_forbidden() -> bool:
    """Always forbid moving/deleting/overwriting original media on external/isolated drives."""
    src_str = str(SOURCE_DIR.resolve()) if SOURCE_DIR.exists() else str(SOURCE_DIR)
    if src_str.startswith(('/run/media/', '/media/')):
        return True
    if is_safe_preview_mode():
        return True
    if is_functional_test_mode() and os.environ.get('PHOTOSTUDIO_ALLOW_SYNTHETIC_MEDIA_WRITES', '0').strip() == '1':
        return False
    if is_functional_test_mode() or is_isolated_data_dir():
        return True
    return False


def get_legacy_thumb_dir() -> Optional[Path]:
    raw = os.environ.get('PHOTOSTUDIO_LEGACY_THUMB_DIR', '').strip()
    if raw:
        return Path(raw).expanduser().resolve()
    return LEGACY_THUMB_DIR


LEGACY_AI_FACE_DIR = SOURCE_DIR / 'AI_Face'
if _DATA_DIR_ENV:
    FACE_SORTED_DIR = V9_TEST_OUTPUT_DIR / 'Face_Sorted'
    AI_WORKSPACE_DIR = APP_DIR / 'ai_face_workspace'
    AI_FACE_DIR = APP_DIR / 'ai_face'
else:
    FACE_SORTED_DIR = DRIVE_ROOT / 'Face_Sorted'
    AI_WORKSPACE_DIR = DRIVE_ROOT / 'AI_Face_Workspace'
    AI_FACE_DIR = LEGACY_AI_FACE_DIR
LEGACY_WORKSPACE = SOURCE_DIR / 'Face_Workspace'
LEGACY_DB_PATH = LEGACY_WORKSPACE / 'organizer.db'
HAARCASCADES_DIR = Path('/usr/share/opencv4/haarcascades')

# App subdirectories (on external drive or isolated data dir)
DB_DIR = APP_DIR / 'database'
CACHE_DIR = APP_DIR / 'cache'
THUMB_DIR = APP_DIR / 'thumbnails'
EDITED_DIR = APP_DIR / 'edited'
PRIVATE_DIR = APP_DIR / 'private'
BACKUP_DIR = APP_DIR / 'backups'
LOG_DIR = APP_DIR / 'logs'
CONFIG_DIR = APP_DIR / 'config'
MODEL_DIR = Path(_MODEL_DIR_ENV).expanduser().resolve() if _MODEL_DIR_ENV else (APP_DIR / 'models')
_USER_SHARED_MODEL_DIR = Path.home() / '.local' / 'share' / 'photostudio' / 'models'


def _resolve_model_path(filename: str, fallback: Optional[Path] = None) -> Path:
    candidates = [MODEL_DIR / filename, _USER_SHARED_MODEL_DIR / filename]
    if fallback is not None:
        candidates.append(fallback)
    for cand in candidates:
        if cand.is_file():
            return cand
    return candidates[0]


YUNET_MODEL_PATH = _resolve_model_path(
    'face_detection_yunet_2023mar.onnx',
    fallback=LEGACY_WORKSPACE / 'face_detection_yunet_2023mar.onnx',
)
SFACE_MODEL_PATH = _resolve_model_path('face_recognition_sface_2021dec.onnx')

# AI Face Workspace subdirectories
AI_FACE_CROPS_DIR = AI_WORKSPACE_DIR / 'crops'
AI_FACE_REPORTS_DIR = AI_WORKSPACE_DIR / 'reports'
AI_FACE_EMBEDDINGS_DIR = AI_FACE_DIR / 'embeddings'
AI_FACE_REVIEW_DIR = AI_FACE_DIR / 'review'
AI_FACE_REPORTS_V3_DIR = AI_FACE_DIR / 'reports'

DB_PATH = DB_DIR / 'photostudio.db'
CONFIG_PATH = CONFIG_DIR / 'settings.json'

# ── Supported formats ────────────────────────────────────────────────
PHOTO_EXTS = frozenset({'.jpg', '.jpeg', '.png', '.webp', '.gif', '.bmp',
                         '.tif', '.tiff', '.heic', '.heif', '.avif'})
VIDEO_EXTS = frozenset({'.mp4', '.mov', '.mkv', '.avi', '.webm', '.3gp', '.m4v'})
ALL_MEDIA_EXTS = PHOTO_EXTS | VIDEO_EXTS

# ── Directories to skip during scan ─────────────────────────────────
SKIP_DIRS = frozenset({
    'Android', 'Face_Workspace', 'PhotoStudio', 'PhotoStudioComplete',
    'PhotoStudioAIStudio', 'DigiKam_Workspace', '.dtrash', '__pycache__', '.git',
    'AI_Face_Workspace', 'AI_Face', 'Face_Sorted',
})

# ── Performance defaults ─────────────────────────────────────────────
@dataclass
class Settings:
    """Persistent user settings."""
    theme: str = 'dark'
    thumbnail_size: int = 220
    thumbnail_workers: int = 4
    ai_threads: int = 2
    pixmap_cache_mb: int = 512
    page_size: int = 100
    auto_scan_on_start: bool = False
    sidebar_collapsed: bool = False
    window_width: int = 1250
    window_height: int = 820
    grid_columns: int = 0  # 0 = auto
    display_mode: str = 'fill'  # 'fill' | 'fit'
    slideshow_interval: int = 3
    trash_retention_days: int = 30
    # Task Scheduler & Cooling Break settings
    task_concurrency: int = 1
    cooling_work_minutes: int = 180
    cooling_break_minutes: int = 10
    break_between_tasks: bool = True
    video_quality: str = 'balanced'  # 'fast' | 'balanced' | 'thorough'
    recognition_profile: str = 'strict'  # 'strict' | 'balanced' | 'discovery'
    # V4 Multi-Device Distributed Processing settings (standalone-first)
    processing_mode: str = 'local_preferred'  # 'local_only' | 'local_preferred' | 'automatic' | 'manual' | 'distributed'
    controller_port: int = 8765
    controller_bind_host: str = '0.0.0.0'
    restrict_private_to_local: bool = True
    worker_auto_update_policy: str = 'ask'  # 'ask' | 'auto' | 'manual'
    # V5.0 Online Task Manager & Persistent Controller settings (optional, disabled by default)
    online_tm_enabled: bool = False
    online_tm_persistent: bool = True
    online_tm_port: int = 8770
    online_tm_bind_host: str = '127.0.0.1'
    controller_run_in_background: bool = False
    prevent_sleep_during_tasks: bool = True

    def save(self):
        import tempfile
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(prefix=".settings_", suffix=".tmp", dir=str(CONFIG_DIR))
        try:
            with os.fdopen(fd, 'w', encoding='utf-8') as f:
                json.dump(asdict(self), f, indent=2)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp_name, CONFIG_PATH)
        except Exception:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
            raise

    @classmethod
    def load(cls) -> 'Settings':
        settings = cls()
        if CONFIG_PATH.is_file():
            try:
                with open(CONFIG_PATH) as f:
                    data = json.load(f)
                known = {f.name for f in cls.__dataclass_fields__.values()}
                settings = cls(**{k: v for k, v in data.items() if k in known})
            except Exception as exc:
                print(f"[Settings.load] Failed to load {CONFIG_PATH}: {exc}", file=sys.stderr)
        env_host = os.environ.get('PHOTOSTUDIO_CONTROLLER_HOST', '').strip()
        if env_host:
            settings.controller_bind_host = env_host
        env_port = os.environ.get('PHOTOSTUDIO_CONTROLLER_PORT', '').strip()
        if env_port.isdigit():
            settings.controller_port = int(env_port)
        env_otm_port = os.environ.get('PHOTOSTUDIO_ONLINE_TM_PORT', '').strip()
        if env_otm_port.isdigit():
            settings.online_tm_port = int(env_otm_port)
        settings.online_tm_bind_host = '127.0.0.1'
        return settings


def is_external_library_mounted() -> bool:
    """Check whether SOURCE_DIR (including subdirectories on /run/media or /media mounts) is currently mounted & readable."""
    src_str = str(SOURCE_DIR)
    if not SOURCE_DIR.is_dir():
        return False
    if src_str.startswith(('/run/media/', '/media/')):
        cur = SOURCE_DIR
        while cur != cur.parent:
            if os.path.ismount(cur):
                return True
            cur = cur.parent
        return False
    return True


def is_drive_mounted() -> bool:
    """Check if the active app storage is mounted (isolated internal ext4 data dir or mounted external drive)."""
    if os.path.ismount(DRIVE_ROOT):
        return True
    drive_str = str(DRIVE_ROOT)
    is_removable_path = drive_str.startswith('/run/media/') or drive_str.startswith('/media/')
    if _DATA_DIR_ENV and not str(APP_DIR).startswith(('/run/media/', '/media/')):
        return True
    if os.environ.get('PHOTOSTUDIO_TEST_DB', '').strip() and not is_removable_path and DRIVE_ROOT.is_dir():
        return True
    return False


def ensure_dirs():
    """Create app directories on the external drive."""
    if not is_drive_mounted():
        raise RuntimeError(
            f'External drive not mounted at {DRIVE_ROOT}\n'
            'Please connect your drive and try again.'
        )
    for d in (APP_DIR, DB_DIR, CACHE_DIR, THUMB_DIR, EDITED_DIR,
              PRIVATE_DIR, BACKUP_DIR, LOG_DIR, CONFIG_DIR, MODEL_DIR):
        d.mkdir(parents=True, exist_ok=True)
