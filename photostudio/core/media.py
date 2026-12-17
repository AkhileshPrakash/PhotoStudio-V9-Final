"""Media scanning, thumbnail generation, and file operations."""
import os
import hashlib
import shutil
import uuid
import datetime
import subprocess
import sqlite3
from pathlib import Path
from typing import Optional, Callable, Tuple, List

from PIL import Image, ImageOps

from .config import (
    SOURCE_DIR, THUMB_DIR, EDITED_DIR, FACE_SORTED_DIR,
    PHOTO_EXTS, VIDEO_EXTS, SKIP_DIRS, is_drive_mounted, DRIVE_ROOT,
)
from .database import get_db

# Try HEIF support
try:
    from pillow_heif import register_heif_opener
    register_heif_opener()
    HEIF_SUPPORT = True
except ImportError:
    HEIF_SUPPORT = False


def file_digest(path: Path) -> str:
    """SHA-256 digest of a file."""
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


def thumb_cache_key(rel_path: str, mtime_ns: int, size: int = 512) -> str:
    """Deterministic cache filename from path, mtime, and target size."""
    raw = f'{rel_path}:{mtime_ns}:{size}'.encode()
    return hashlib.sha256(raw).hexdigest() + '.jpg'


def get_exif_date(path: Path) -> Optional[str]:
    """Extract capture date from EXIF data."""
    try:
        with Image.open(path) as im:
            exif = im.getexif()
            ifd = exif.get_ifd(0x8769)  # ExifIFD
            raw = ifd.get(36867) or ifd.get(36868) or exif.get(306)
            if raw:
                dt = datetime.datetime.strptime(raw, '%Y:%m:%d %H:%M:%S')
                return dt.isoformat()
    except Exception:
        pass
    return None


def get_video_metadata(path: Path) -> Tuple[Optional[str], Optional[float]]:
    """Get video creation date and duration using ffprobe."""
    try:
        result = subprocess.run(
            ['ffprobe', '-v', 'quiet', '-print_format', 'json',
             '-show_entries', 'format=duration:format_tags=creation_time',
             str(path)],
            capture_output=True, text=True, timeout=10
        )
        if result.returncode == 0:
            import json
            data = json.loads(result.stdout)
            fmt = data.get('format', {})
            duration = None
            date = None
            if 'duration' in fmt:
                try:
                    duration = float(fmt['duration'])
                except (ValueError, TypeError):
                    pass
            tags = fmt.get('tags', {})
            ct = tags.get('creation_time', '')
            if ct:
                try:
                    dt = datetime.datetime.fromisoformat(ct.replace('Z', '+00:00'))
                    date = dt.isoformat(timespec='seconds')
                except Exception:
                    pass
            return date, duration
    except Exception:
        pass
    return None, None


def generate_photo_thumbnail(src: Path, dest: Path, size: int = 512) -> bool:
    """Generate a photo thumbnail using high-quality Lanczos downsampling at 512px target."""
    tmp = dest.parent / (uuid.uuid4().hex + '.tmp.jpg')
    try:
        with Image.open(src) as im:
            im = ImageOps.exif_transpose(im)
            # High-quality Lanczos scaling at 512px target
            im.thumbnail((size, size), Image.Resampling.LANCZOS)
            im.convert('RGB').save(tmp, 'JPEG', quality=90, optimize=True)
        if tmp.exists() and tmp.stat().st_size > 0:
            os.replace(tmp, dest)
            return True
    except Exception:
        pass
    finally:
        if tmp.exists():
            tmp.unlink(missing_ok=True)
    return False


def generate_video_thumbnail(src: Path, dest: Path, size: int = 512) -> bool:
    """Generate a video thumbnail using FFmpeg at 512px target."""
    tmp = dest.parent / (uuid.uuid4().hex + '.tmp.jpg')
    try:
        for seek in ('1', '0'):
            subprocess.run(
                ['ffmpeg', '-nostdin', '-loglevel', 'error', '-y',
                 '-ss', seek, '-i', str(src),
                 '-frames:v', '1',
                 '-vf', f'scale={size}:{size}:force_original_aspect_ratio=decrease',
                 '-threads', '2', str(tmp)],
                timeout=20, capture_output=True
            )
            if tmp.exists() and tmp.stat().st_size > 0:
                break
        if tmp.exists() and tmp.stat().st_size > 0:
            os.replace(tmp, dest)
            return True
    except Exception:
        pass
    finally:
        if tmp.exists():
            tmp.unlink(missing_ok=True)
    return False


def get_or_create_thumbnail(rel_path: str, kind: str, mtime_ns: int,
                             size: int = 512) -> Optional[str]:
    """Get cached thumbnail or generate one. Returns absolute path or None."""
    THUMB_DIR.mkdir(parents=True, exist_ok=True)
    cache_name = thumb_cache_key(rel_path, mtime_ns, size)
    dest = THUMB_DIR / cache_name

    if dest.exists():
        return str(dest)

    src = SOURCE_DIR / rel_path
    if not src.is_file():
        return None

    if kind == 'photo':
        ok = generate_photo_thumbnail(src, dest, size)
    else:
        ok = generate_video_thumbnail(src, dest, size)

    return str(dest) if ok else None


def compute_dhash(path: Path, hash_size: int = 8) -> Optional[str]:
    """Compute a 64-bit difference hash (dHash) for visually similar image matching."""
    try:
        with Image.open(path) as im:
            im = ImageOps.exif_transpose(im).convert('L').resize(
                (hash_size + 1, hash_size), Image.Resampling.BILINEAR
            )
            pixels = list(im.getdata())
            bits = 0
            for row in range(hash_size):
                offset = row * (hash_size + 1)
                for col in range(hash_size):
                    bits = (bits << 1) | (1 if pixels[offset + col] > pixels[offset + col + 1] else 0)
            return f'{bits:016x}'
    except Exception:
        return None


def _scandir_files(base_dir: Path, cancel_check: Optional[Callable] = None):
    """Fast recursive directory traversal using os.scandir()."""
    stack = [base_dir]
    while stack:
        if cancel_check and cancel_check():
            return
        current = stack.pop()
        try:
            with os.scandir(current) as it:
                for entry in it:
                    name = entry.name
                    if name.startswith('.'):
                        continue
                    try:
                        if entry.is_dir(follow_symlinks=False):
                            if name not in SKIP_DIRS:
                                stack.append(Path(entry.path))
                        elif entry.is_file(follow_symlinks=False):
                            yield entry
                    except OSError:
                        continue
        except OSError:
            continue


def scan_media(progress_callback: Optional[Callable] = None,
               cancel_check: Optional[Callable] = None) -> str:
    """Scan SOURCE_DIR for new/changed media files.

    Incremental and fast:
    - Uses os.scandir() for high-speed directory traversal on external drives.
    - Tracks (path, st_mtime_ns, st_size) to skip unchanged files.
    - Avoids deep decoding (dimensions, heavy video probes) during library discovery.
    - Uses batch inserts inside a single database transaction.
    - Supports cancellation at any point.
    """
    if not is_drive_mounted():
        raise RuntimeError('External drive disconnected')

    count_new = 0
    count_updated = 0
    count_total = 0

    with get_db(readonly=True) as conn:
        # Build lookup of existing records (path -> (stamp, size))
        existing = {
            path: (stamp, size)
            for path, stamp, size in conn.execute('SELECT path, stamp, size FROM media')
        }

    def _flush_batch(rows):
        if not rows:
            return
        with get_db() as conn:
            conn.executemany(
                'INSERT INTO media(path, kind, date, stamp, size) '
                'VALUES(?, ?, ?, ?, ?) '
                'ON CONFLICT(path) DO UPDATE SET '
                'kind=excluded.kind, date=excluded.date, '
                'stamp=excluded.stamp, size=excluded.size',
                rows,
            )

    batch = []
    BATCH_SIZE = 250

    for base_dir in (SOURCE_DIR, EDITED_DIR):
        if not base_dir.exists():
            continue
        for entry in _scandir_files(base_dir, cancel_check=cancel_check):
            if cancel_check and cancel_check():
                _flush_batch(batch)
                return f'Scan cancelled. {count_new} new, {count_updated} updated'

            name = entry.name
            ext = os.path.splitext(name)[1].lower()
            if ext not in PHOTO_EXTS and ext not in VIDEO_EXTS:
                continue

            filepath = Path(entry.path)
            try:
                st = entry.stat(follow_symlinks=False)
                try:
                    rel = str(filepath.relative_to(SOURCE_DIR))
                except ValueError:
                    rel = 'edited/' + str(filepath.relative_to(EDITED_DIR))

                kind = 'photo' if ext in PHOTO_EXTS else 'video'
                count_total += 1

                prev = existing.get(rel)
                if prev is not None and prev[0] == st.st_mtime_ns and prev[1] == st.st_size:
                    continue

                # Default date from modification timestamp
                date = datetime.datetime.fromtimestamp(
                    st.st_mtime
                ).isoformat(timespec='seconds')

                # Extract EXIF date for photos quickly if present
                if kind == 'photo':
                    exif_date = get_exif_date(filepath)
                    if exif_date:
                        date = exif_date

                is_new = rel not in existing
                if is_new:
                    count_new += 1
                else:
                    count_updated += 1

                batch.append((rel, kind, date, st.st_mtime_ns, st.st_size))

                if len(batch) >= BATCH_SIZE:
                    _flush_batch(batch)
                    batch.clear()

                if progress_callback and count_total % 250 == 0:
                    progress_callback(count_total, count_new, count_updated)

            except OSError:
                continue

        if cancel_check and cancel_check():
            _flush_batch(batch)
            return f'Scan cancelled. {count_new} new, {count_updated} updated'

    if batch:
        _flush_batch(batch)
        batch.clear()

    return f'Scan complete: {count_new} new, {count_updated} updated, {count_total} total'


def copy_to_face_sorted(src_path: Path, person_name: str) -> Path:
    """Copy a media file to Face_Sorted/person/Photos or Videos.

    In isolated/safe preview/functional-test modes, never writes to external/original storage;
    confines any output directory strictly inside writable isolated test outputs.
    """
    from . import config as _cfg
    if not is_drive_mounted():
        raise RuntimeError('External drive disconnected')
    if _cfg.is_safe_preview_mode():
        raise PermissionError('Safe Preview Mode: physical Face_Sorted file copy disabled')
    if _cfg.is_isolated_data_dir() or _cfg.is_functional_test_mode():
        # Preserve original media without duplicating gigabytes onto disk during functional test scans
        return _cfg.FACE_SORTED_DIR / person_name / ('Photos' if src_path.suffix.lower() in PHOTO_EXTS else 'Videos') / src_path.name

    ext = src_path.suffix.lower()
    subfolder = 'Photos' if ext in PHOTO_EXTS else 'Videos'
    dest_dir = FACE_SORTED_DIR / person_name / subfolder
    dest_dir.mkdir(parents=True, exist_ok=True)

    src_hash = file_digest(src_path)
    target = dest_dir / f'{src_path.stem}_{src_hash[:16]}{src_path.suffix}'

    if target.exists():
        if file_digest(target) == src_hash:
            return target  # Already copied correctly
        else:
            raise IOError(f'Filename collision at {target}')

    # Atomic copy via temp file
    tmp = dest_dir / (uuid.uuid4().hex + '.partial')
    try:
        shutil.copy2(src_path, tmp)
        if file_digest(tmp) != src_hash:
            raise IOError('Copy verification failed')
        os.replace(tmp, target)
    except Exception:
        if tmp.exists():
            tmp.unlink(missing_ok=True)
        raise

    return target


def create_editable_copy(rel_path: str) -> Path:
    """Create an editable copy in the edited directory."""
    src = SOURCE_DIR / rel_path
    if not src.is_file():
        raise FileNotFoundError(f'Source file not found: {src}')

    EDITED_DIR.mkdir(parents=True, exist_ok=True)
    suffix = src.suffix
    stem = src.stem
    unique = uuid.uuid4().hex[:8]
    dest = EDITED_DIR / f'{stem}_{unique}{suffix}'

    tmp = EDITED_DIR / f'.{stem}_{unique}{suffix}.tmp'
    try:
        shutil.copy2(src, tmp)
        os.replace(tmp, dest)
    except Exception:
        tmp.unlink(missing_ok=True)
        raise
    return dest


def get_video_duration_str(seconds: Optional[float]) -> str:
    """Format video duration as mm:ss or h:mm:ss."""
    if seconds is None:
        return ''
    s = int(seconds)
    if s < 3600:
        return f'{s // 60}:{s % 60:02d}'
    return f'{s // 3600}:{(s % 3600) // 60:02d}:{s % 60:02d}'
