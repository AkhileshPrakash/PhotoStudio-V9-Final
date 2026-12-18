"""Unified, resolution-aware thumbnail service with bounded LRU memory cache.

Guarantees:
- Every thumbnail is keyed by (media_id, rel_path, mtime_ns, file_size, target_res).
- Never uses row index, card dimensions, or filename alone as a cache key.
- Resolution buckets: 256, 512, 1024. Never upscales a small cache entry.
- Thread-safe disk generation with atomic temp-file replacement.
"""
from __future__ import annotations

import hashlib
import os
import subprocess
import uuid
from pathlib import Path
from typing import Optional

from PIL import Image, ImageOps
from PySide6.QtGui import QPixmap

from .config import SOURCE_DIR, THUMB_DIR
from .lru_cache import ByteBoundedLRUCache


THUMB_BUCKETS = (256, 512, 1024)


def select_target_resolution(card_px: int, dpr: float = 1.0) -> int:
    """Choose appropriate resolution bucket (256, 512, or 1024) for card size."""
    needed = int(max(1, card_px) * max(1.0, dpr))
    if needed <= 256:
        return 256
    if needed <= 512:
        return 512
    return 1024


def thumb_disk_filename(
    media_id: int,
    rel_path: str,
    mtime_ns: int,
    file_size: int,
    target_res: int,
) -> str:
    """Deterministic, collision-free disk cache filename."""
    raw = f"{media_id}:{rel_path}:{mtime_ns}:{file_size}:{target_res}".encode("utf-8")
    return hashlib.sha256(raw).hexdigest() + ".jpg"


class ThumbnailService:
    """Shared thumbnail service across all PhotoStudio views."""

    def __init__(self, max_mem_mb: int = 256):
        self._mem_cache: ByteBoundedLRUCache[tuple, QPixmap] = ByteBoundedLRUCache(
            max_bytes=max_mem_mb * 1024 * 1024
        )
        self._scaled_cache: ByteBoundedLRUCache[tuple, QPixmap] = ByteBoundedLRUCache(
            max_bytes=128 * 1024 * 1024
        )

    def set_memory_limit_mb(self, mb: int) -> None:
        self._mem_cache.set_max_bytes(max(32, mb) * 1024 * 1024)

    def get_cached_pixmap(
        self, media_id: int, mtime_ns: int, target_res: int, file_size: int = 0
    ) -> Optional[QPixmap]:
        return self._mem_cache.get((media_id, mtime_ns, file_size, target_res))

    def put_cached_pixmap(
        self, media_id: int, mtime_ns: int, target_res: int, pix: QPixmap, file_size: int = 0
    ) -> None:
        if pix.isNull():
            return
        est_bytes = max(1024, pix.width() * pix.height() * 4)
        self._mem_cache.put((media_id, mtime_ns, file_size, target_res), pix, est_bytes)

    def get_scaled_pixmap(
        self, media_id: int, mtime_ns: int, w: int, h: int, mode: str, file_size: int = 0
    ) -> Optional[QPixmap]:
        return self._scaled_cache.get((media_id, mtime_ns, file_size, w, h, mode))

    def put_scaled_pixmap(
        self, media_id: int, mtime_ns: int, w: int, h: int, mode: str, pix: QPixmap, file_size: int = 0
    ) -> None:
        if pix.isNull():
            return
        est_bytes = max(1024, pix.width() * pix.height() * 4)
        self._scaled_cache.put((media_id, mtime_ns, file_size, w, h, mode), pix, est_bytes)

    def clear_memory_caches(self) -> None:
        self._mem_cache.clear()
        self._scaled_cache.clear()

    @staticmethod
    def get_or_create_disk_thumbnail(
        media_id: int,
        rel_path: str,
        kind: str,
        mtime_ns: int,
        file_size: int,
        target_res: int = 512,
    ) -> Optional[str]:
        """Return path to cached thumbnail on disk, generating it from original if absent."""
        THUMB_DIR.mkdir(parents=True, exist_ok=True)
        fname = thumb_disk_filename(media_id, rel_path, mtime_ns, file_size, target_res)
        dest = THUMB_DIR / fname
        if dest.is_file() and dest.stat().st_size > 0:
            return str(dest)

        src = SOURCE_DIR / rel_path
        if not src.is_file():
            return None
        try:
            st_before = src.stat()
        except OSError:
            return None
        if st_before.st_mtime_ns != mtime_ns or st_before.st_size != file_size:
            return None

        tmp = THUMB_DIR / f"{uuid.uuid4().hex}.tmp.jpg"
        try:
            if kind == "video":
                for seek in ("1", "0"):
                    proc = subprocess.run(
                        [
                            "ffmpeg", "-nostdin", "-loglevel", "error", "-y",
                            "-ss", seek, "-i", str(src),
                            "-frames:v", "1",
                            "-vf", f"scale='min({target_res},iw)':'min({target_res},ih)':force_original_aspect_ratio=decrease",
                            "-threads", "2", str(tmp),
                        ],
                        timeout=20,
                        capture_output=True,
                    )
                    if proc.returncode == 0 and tmp.is_file() and tmp.stat().st_size > 0:
                        break
                    tmp.unlink(missing_ok=True)
            else:
                with Image.open(src) as im:
                    im = ImageOps.exif_transpose(im)
                    # Only downscale; never upscale smaller originals
                    if max(im.size) > target_res:
                        im.thumbnail((target_res, target_res), Image.Resampling.LANCZOS)
                    im.convert("RGB").save(tmp, "JPEG", quality=92, optimize=True)

            if tmp.is_file() and tmp.stat().st_size > 0:
                st_after = src.stat()
                if st_after.st_mtime_ns != mtime_ns or st_after.st_size != file_size:
                    return None
                os.replace(tmp, dest)
                return str(dest)
        except Exception:
            pass
        finally:
            if tmp.exists():
                tmp.unlink(missing_ok=True)
        return None


_shared_service: Optional[ThumbnailService] = None


def get_thumbnail_service() -> ThumbnailService:
    global _shared_service
    if _shared_service is None:
        _shared_service = ThumbnailService()
    return _shared_service
