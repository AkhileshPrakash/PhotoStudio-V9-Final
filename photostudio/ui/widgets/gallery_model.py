"""Gallery model for QListView — generation-safe, media_id-mapped, and virtualized."""
from typing import List, Optional, Dict
from pathlib import Path
import zlib

from PySide6.QtCore import (
    Qt, QAbstractListModel, QModelIndex, Signal, QTimer,
)
from PySide6.QtGui import QPixmap

from ...core.thumbnail_service import get_thumbnail_service, select_target_resolution

# Column indices from DB query
# path, kind, date, stamp, size, fav, hidden, duration, extra, media_id
COL_PATH = 0
COL_KIND = 1
COL_DATE = 2
COL_STAMP = 3
COL_SIZE = 4
COL_FAV = 5
COL_HIDDEN = 6
COL_DURATION = 7
COL_EXTRA = 8
COL_MEDIA_ID = 9


def _row_media_id(row: tuple) -> int:
    if len(row) > COL_MEDIA_ID and row[COL_MEDIA_ID] is not None:
        return int(row[COL_MEDIA_ID])
    return zlib.crc32(row[COL_PATH].encode("utf-8"))


class GalleryModel(QAbstractListModel):
    """High-performance virtualized model with strict generation & media_id verification."""

    # media_id, path, kind, mtime_ns, file_size, target_res, generation_id
    thumbnail_needed = Signal(int, str, str, object, object, int, int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._rows: List[tuple] = []
        self._id_to_row: Dict[int, int] = {}
        self._path_to_row: Dict[str, int] = {}
        self._pending: set[tuple[int, int]] = set()
        self._failed: set[tuple[int, int]] = set()
        self._thumb_size = 220
        self._dpr = 1.0
        self._generation_id = 0
        self._placeholder: Optional[QPixmap] = None
        self._dirty_indices: set[int] = set()
        self._batch_timer = QTimer(self)
        self._batch_timer.setInterval(40)
        self._batch_timer.setSingleShot(True)
        self._batch_timer.timeout.connect(self._flush_batch_updates)
        self._thumb_svc = get_thumbnail_service()

    @property
    def generation_id(self) -> int:
        return self._generation_id

    @property
    def thumb_size(self) -> int:
        return self._thumb_size

    @thumb_size.setter
    def thumb_size(self, size: int):
        self._thumb_size = max(80, min(800, int(size)))

    def set_dpr(self, dpr: float):
        self._dpr = max(1.0, float(dpr))

    def set_placeholder(self, pixmap: QPixmap):
        self._placeholder = pixmap

    def rowCount(self, parent=QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self._rows)

    def reset_data(self, rows: List[tuple], generation_id: Optional[int] = None):
        """Replace all data and increment generation ID to discard stale async results."""
        self.beginResetModel()
        self._batch_timer.stop()
        self._dirty_indices.clear()
        self._pending.clear()
        self._failed.clear()
        self._generation_id = (
            generation_id if generation_id is not None else self._generation_id + 1
        )
        self._rows = list(rows)
        self._id_to_row = {}
        self._path_to_row = {}
        for i, r in enumerate(self._rows):
            mid = _row_media_id(r)
            self._id_to_row[mid] = i
            self._path_to_row[r[COL_PATH]] = i
        self.endResetModel()

    def get_row(self, index: QModelIndex) -> Optional[tuple]:
        if not index.isValid():
            return None
        r = index.row()
        if 0 <= r < len(self._rows):
            return self._rows[r]
        return None

    def get_rows_for_indexes(self, indexes: List[QModelIndex]) -> List[tuple]:
        seen = set()
        out = []
        for idx in indexes:
            if idx.isValid() and idx.row() not in seen:
                seen.add(idx.row())
                row = self.get_row(idx)
                if row is not None:
                    out.append(row)
        return out

    def all_rows(self) -> List[tuple]:
        return self._rows

    def index_of_path(self, path: str) -> int:
        return self._path_to_row.get(path, -1)

    def data(self, index: QModelIndex, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        r = index.row()
        if r < 0 or r >= len(self._rows):
            return None
        row = self._rows[r]
        path = row[COL_PATH]

        if role == Qt.ItemDataRole.DisplayRole:
            name = Path(path).name
            if len(name) > 24:
                name = name[:21] + "…"
            parts = [name]
            date_str = (row[COL_DATE] or "")[:10]
            if date_str:
                parts.append(date_str)
            extra = row[COL_EXTRA] if len(row) > COL_EXTRA else ""
            if extra:
                parts.append(extra)
            return "\n".join(parts)

        elif role == Qt.ItemDataRole.ToolTipRole:
            info = [path]
            if row[COL_DATE]:
                info.append(f"Date: {row[COL_DATE]}")
            if row[COL_SIZE]:
                info.append(f"Size: {row[COL_SIZE] / (1024 * 1024):.1f} MB")
            if row[COL_KIND] == "video" and row[COL_DURATION]:
                info.append(f"Duration: {int(row[COL_DURATION])}s")
            extra = row[COL_EXTRA] if len(row) > COL_EXTRA else ""
            if extra:
                info.append(f"Tags: {extra}")
            return "\n".join(info)

        elif role == Qt.ItemDataRole.DecorationRole:
            media_id = _row_media_id(row)
            stamp = int(row[COL_STAMP] or 0)
            file_size = int(row[COL_SIZE] or 0)
            target_res = select_target_resolution(self._thumb_size, self._dpr)

            pix = self._thumb_svc.get_cached_pixmap(media_id, stamp, target_res)
            if pix is not None and not pix.isNull():
                return pix

            req_key = (media_id, target_res)
            if req_key not in self._pending and req_key not in self._failed and len(self._pending) < 80:
                self._pending.add(req_key)
                self.thumbnail_needed.emit(
                    media_id, path, row[COL_KIND], stamp, file_size, target_res, self._generation_id
                )

            return None

        elif role == Qt.ItemDataRole.UserRole:
            return row

        return None

    def on_thumbnail_ready(
        self,
        media_id: int,
        rel_path: str,
        thumb_path: str,
        target_res: int,
        generation_id: int,
    ):
        """Accept thumbnail ONLY if generation_id and media_id match current model state."""
        if generation_id != self._generation_id:
            return

        req_key = (media_id, target_res)
        self._pending.discard(req_key)

        idx = self._id_to_row.get(media_id)
        if idx is None or idx >= len(self._rows):
            return
        row = self._rows[idx]
        if row[COL_PATH] != rel_path:
            return

        if not thumb_path:
            self._failed.add(req_key)
        else:
            stamp = int(row[COL_STAMP] or 0)
            pix = QPixmap(thumb_path)
            if not pix.isNull():
                self._thumb_svc.put_cached_pixmap(media_id, stamp, target_res, pix)
            else:
                self._failed.add(req_key)

        self._dirty_indices.add(idx)
        if not self._batch_timer.isActive():
            self._batch_timer.start()

    def _flush_batch_updates(self):
        if not self._dirty_indices:
            return
        min_idx = min(self._dirty_indices)
        max_idx = max(self._dirty_indices)
        self._dirty_indices.clear()
        if min_idx < len(self._rows) and max_idx < len(self._rows):
            self.dataChanged.emit(
                self.index(min_idx), self.index(max_idx), [Qt.ItemDataRole.DecorationRole]
            )

    def path_at(self, index: QModelIndex) -> Optional[str]:
        row = self.get_row(index)
        return row[COL_PATH] if row else None

    def remove_paths(self, paths_to_remove: set) -> int:
        """Incrementally remove rows matching `paths_to_remove` without re-querying DB."""
        if not paths_to_remove:
            return 0
        new_rows = [r for r in self._rows if r[COL_PATH] not in paths_to_remove]
        removed = len(self._rows) - len(new_rows)
        if removed > 0:
            self.beginResetModel()
            self._dirty_indices.clear()
            self._rows = new_rows
            self._id_to_row = { _row_media_id(r): i for i, r in enumerate(self._rows) }
            self._path_to_row = { r[COL_PATH]: i for i, r in enumerate(self._rows) }
            self.endResetModel()
        return removed

    def update_extra_for_paths(self, path_to_extra: dict) -> None:
        """Update COL_EXTRA tags for affected rows in-place."""
        if not path_to_extra:
            return
        dirty = []
        for path, new_extra in path_to_extra.items():
            idx = self._path_to_row.get(path)
            if idx is not None and idx < len(self._rows):
                r = list(self._rows[idx])
                while len(r) <= COL_EXTRA:
                    r.append("")
                r[COL_EXTRA] = new_extra
                self._rows[idx] = tuple(r)
                dirty.append(idx)
        if dirty:
            self.dataChanged.emit(
                self.index(min(dirty)),
                self.index(max(dirty)),
                [Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.ToolTipRole, Qt.ItemDataRole.UserRole],
            )
