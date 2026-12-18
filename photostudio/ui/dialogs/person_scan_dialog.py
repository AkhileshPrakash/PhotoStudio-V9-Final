"""Person-Specific AI Scan & Virtualized Review Dashboard (Zero UI-thread blocking)."""
from __future__ import annotations

import threading
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from PySide6.QtCore import (
    QAbstractListModel,
    QCoreApplication,
    QModelIndex,
    QObject,
    QRectF,
    QRunnable,
    QSize,
    Qt,
    QThreadPool,
    QTimer,
    Signal,
)
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDialog,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QListView,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSplitter,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QVBoxLayout,
)
import shiboken6

from ...core.config import SOURCE_DIR
from ...core.lru_cache import ByteBoundedLRUCache
from ...core.thumbnail_service import ThumbnailService
from ...services.person_ai_service import (
    backup_person_ai_profile,
    build_person_references,
    bulk_confirm_candidates,
    bulk_reject_candidates,
    bulk_trash_candidates,
    get_pending_candidates_page,
    get_person_dashboard_stats,
    get_provisional_references,
    promote_provisional_references,
    reevaluate_unresolved_candidates_bg,
    restore_person_ai_profile,
    scan_library_for_person,
    select_reference_faces,
)
from ..views.sorting_view import _person_color
from .reference_face_picker import ReferenceFacePickerDialog


class _AsyncSignals(QObject):
    # kind ('ref'|'crop'|'orig'), key, pixmap_path, generation_id
    thumb_ready = Signal(str, str, str, int)
    scan_progress = Signal(dict)
    scan_finished = Signal(dict)
    scan_error = Signal(str)
    refs_ready = Signal(dict)
    op_progress = Signal(int, int, int, int)  # completed, remaining, failed, total
    op_finished = Signal(str, dict)            # op_name, result
    op_error = Signal(str)
    reeval_done = Signal(int)


class _DashboardThumbJob(QRunnable):
    """Background thumbnail loader/generator for the AI Review Dashboard."""

    def __init__(
        self,
        kind: str,
        key: str,
        src_path: str,
        media_id: int,
        stamp: int,
        size_bytes: int,
        gen_id: int,
        gen_fn,
        signals: _AsyncSignals,
    ):
        super().__init__()
        self.kind = kind
        self.key = key
        self.src_path = src_path
        self.media_id = media_id
        self.stamp = stamp
        self.size_bytes = size_bytes
        self.gen_id = gen_id
        self.gen_fn = gen_fn
        self.signals = signals
        self.setAutoDelete(True)

    def run(self):
        if self.gen_id != self.gen_fn():
            return
        out_path = ""
        try:
            if self.kind == "crop":
                if self.src_path and Path(self.src_path).is_file():
                    out_path = self.src_path
            elif self.kind == "ref":
                # Absolute path in Face_Sorted or library
                p = Path(self.src_path)
                if p.is_file():
                    # Generate/use cached 256px thumbnail via ThumbnailService using relative or pseudo-path
                    try:
                        rel = str(p.relative_to(SOURCE_DIR))
                        out_path = ThumbnailService.get_or_create_disk_thumbnail(
                            self.media_id, rel, "photo", self.stamp, self.size_bytes, target_res=256
                        ) or ""
                    except ValueError:
                        # Outside SOURCE_DIR (e.g. Face_Sorted): cache under THUMB_DIR by hash
                        from ...core.config import THUMB_DIR
                        import hashlib, uuid, os
                        from PIL import Image, ImageOps
                        THUMB_DIR.mkdir(parents=True, exist_ok=True)
                        h = hashlib.sha256(f"ref:{self.src_path}:{self.stamp}".encode()).hexdigest() + ".jpg"
                        dest = THUMB_DIR / h
                        if dest.is_file() and dest.stat().st_size > 0:
                            out_path = str(dest)
                        else:
                            tmp = THUMB_DIR / f"{uuid.uuid4().hex}.tmp.jpg"
                            try:
                                with Image.open(p) as im:
                                    im = ImageOps.exif_transpose(im)
                                    im.thumbnail((256, 256), Image.Resampling.LANCZOS)
                                    im.convert("RGB").save(tmp, "JPEG", quality=88)
                                if tmp.is_file() and tmp.stat().st_size > 0:
                                    os.replace(tmp, dest)
                                    out_path = str(dest)
                            finally:
                                if tmp.exists():
                                    tmp.unlink(missing_ok=True)
            else:  # 'orig'
                out_path = ThumbnailService.get_or_create_disk_thumbnail(
                    self.media_id, self.src_path, "photo", self.stamp, self.size_bytes, target_res=256
                ) or ""
        except Exception:
            out_path = ""

        if (
            shiboken6.isValid(self.signals)
            and QCoreApplication.instance() is not None
            and self.gen_id == self.gen_fn()
        ):
            try:
                self.signals.thumb_ready.emit(self.kind, self.key, out_path, self.gen_id)
            except RuntimeError:
                pass


class RefListModel(QAbstractListModel):
    """Virtualized model for 1,000+ reference photos with async thumbnail loading."""

    def __init__(self, thumb_pool: QThreadPool, signals: _AsyncSignals, mem_cache: ByteBoundedLRUCache, parent=None):
        super().__init__(parent)
        self._paths: List[Path] = []
        self._pool = thumb_pool
        self._signals = signals
        self._cache = mem_cache
        self._pending: Set[str] = set()
        self._gen = 0
        self._dirty: Set[int] = set()
        self._timer = QTimer(self)
        self._timer.setInterval(40)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._flush)

    def current_gen(self) -> int:
        return self._gen

    def set_paths(self, paths: List[Path]):
        self.beginResetModel()
        self._gen += 1
        self._paths = list(paths)
        self._pending.clear()
        self._dirty.clear()
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self._paths)

    def data(self, index: QModelIndex, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid() or not (0 <= index.row() < len(self._paths)):
            return None
        p = self._paths[index.row()]
        key = str(p)
        if role == Qt.ItemDataRole.DisplayRole:
            return p.name
        if role == Qt.ItemDataRole.DecorationRole:
            pix = self._cache.get(("ref", key))
            if pix is not None:
                return pix
            if key not in self._pending and len(self._pending) < 60:
                self._pending.add(key)
                job = _DashboardThumbJob(
                    "ref", key, key, abs(hash(key)), 0, 0,
                    self._gen, self.current_gen, self._signals,
                )
                self._pool.start(job)
            return None
        return None

    def on_thumb_ready(self, kind: str, key: str, out_path: str, gen_id: int):
        if kind != "ref" or gen_id != self._gen:
            return
        self._pending.discard(key)
        if out_path:
            pix = QPixmap(out_path)
            if not pix.isNull():
                self._cache.put(("ref", key), pix, max(1024, pix.width() * pix.height() * 4))
            else:
                if not hasattr(self, "_failed"):
                    self._failed = set()
                self._failed.add(key)
        else:
            if not hasattr(self, "_failed"):
                self._failed = set()
            self._failed.add(key)
        for i, p in enumerate(self._paths):
            if str(p) == key:
                self._dirty.add(i)
                break
        if self._dirty and not self._timer.isActive():
            self._timer.start()

    def _flush(self):
        if not self._dirty:
            return
        lo, hi = min(self._dirty), max(self._dirty)
        self._dirty.clear()
        if hi < len(self._paths):
            self.dataChanged.emit(self.index(lo), self.index(hi), [Qt.ItemDataRole.DecorationRole])


class RefThumbDelegate(QStyledItemDelegate):
    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index):
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(option.rect).adjusted(2, 2, -2, -2)
        bg = QPainterPath()
        bg.addRoundedRect(r, 6, 6)
        painter.fillPath(bg, QColor("#121622"))
        pix = index.data(Qt.ItemDataRole.DecorationRole)
        if isinstance(pix, QPixmap) and not pix.isNull():
            scaled = pix.scaled(
                r.size().toSize(),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            dx = r.left() + (r.width() - scaled.width()) / 2
            dy = r.top() + (r.height() - scaled.height()) / 2
            painter.setClipPath(bg)
            painter.drawPixmap(int(dx), int(dy), scaled)
            painter.setClipping(False)
        painter.restore()

    def sizeHint(self, option, index):
        return QSize(92, 92)


class CandidateListModel(QAbstractListModel):
    """Virtualized model for pending review candidates with incremental removal & refill."""

    def __init__(self, thumb_pool: QThreadPool, signals: _AsyncSignals, mem_cache: ByteBoundedLRUCache, parent=None):
        super().__init__(parent)
        self._items: List[Dict[str, Any]] = []
        self._path_to_row: Dict[str, int] = {}
        self._pool = thumb_pool
        self._signals = signals
        self._cache = mem_cache
        self._pending: Set[Tuple[str, str]] = set()
        self._gen = 0
        self._dirty: Set[int] = set()
        self._timer = QTimer(self)
        self._timer.setInterval(40)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._flush)

    def current_gen(self) -> int:
        return self._gen

    def set_items(self, items: List[Dict[str, Any]]):
        self.beginResetModel()
        self._gen += 1
        self._items = list(items)
        self._path_to_row = {it["path"]: i for i, it in enumerate(self._items)}
        self._pending.clear()
        self._dirty.clear()
        self.endResetModel()

    def remove_paths_and_refill(self, paths_to_remove: Set[str], replacement_items: List[Dict[str, Any]]):
        """Incrementally update model without resetting scroll or reloading entire dashboard."""
        self.beginResetModel()
        self._items = list(replacement_items)
        self._path_to_row = {it["path"]: i for i, it in enumerate(self._items)}
        self._pending.clear()
        self._dirty.clear()
        self.endResetModel()

    def all_items(self) -> List[Dict[str, Any]]:
        return self._items

    def item_at(self, row: int) -> Optional[Dict[str, Any]]:
        if 0 <= row < len(self._items):
            return self._items[row]
        return None

    def rowCount(self, parent=QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self._items)

    def data(self, index: QModelIndex, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid() or not (0 <= index.row() < len(self._items)):
            return None
        it = self._items[index.row()]
        path = it["path"]
        if role == Qt.ItemDataRole.UserRole:
            crop_pix = self._cache.get(("crop", path))
            if crop_pix is None and ("crop", path) not in self._pending and len(self._pending) < 80:
                cp = it.get("crop_path") or ""
                if cp:
                    self._pending.add(("crop", path))
                    self._pool.start(_DashboardThumbJob(
                        "crop", path, cp, it["media_id"], it["stamp"], it["size"],
                        self._gen, self.current_gen, self._signals,
                    ))
            orig_pix = self._cache.get(("orig", path))
            if orig_pix is None and ("orig", path) not in self._pending and len(self._pending) < 80:
                self._pending.add(("orig", path))
                self._pool.start(_DashboardThumbJob(
                    "orig", path, path, it["media_id"], it["stamp"], it["size"],
                    self._gen, self.current_gen, self._signals,
                ))
            return {
                "item": it,
                "crop_pix": crop_pix,
                "orig_pix": orig_pix,
            }
        if role == Qt.ItemDataRole.ToolTipRole:
            pct = int(round(it["confidence"] * 100))
            return f"{path}\nConfidence: {pct}%"
        return None

    def on_thumb_ready(self, kind: str, key: str, out_path: str, gen_id: int):
        if kind not in ("crop", "orig") or gen_id != self._gen:
            return
        self._pending.discard((kind, key))
        if out_path:
            pix = QPixmap(out_path)
            if not pix.isNull():
                self._cache.put((kind, key), pix, max(1024, pix.width() * pix.height() * 4))
        row = self._path_to_row.get(key)
        if row is not None and row < len(self._items):
            self._dirty.add(row)
            if not self._timer.isActive():
                self._timer.start()

    def _flush(self):
        if not self._dirty:
            return
        lo, hi = min(self._dirty), max(self._dirty)
        self._dirty.clear()
        if hi < len(self._items):
            self.dataChanged.emit(self.index(lo), self.index(hi), [Qt.ItemDataRole.UserRole])


class CandidateDelegate(QStyledItemDelegate):
    """Lightweight delegate rendering face crop + original preview + calibrated score."""

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index):
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        card = QRectF(option.rect).adjusted(4, 4, -4, -4)
        is_sel = bool(option.state & QStyle.StateFlag.State_Selected)
        is_hov = bool(option.state & QStyle.StateFlag.State_MouseOver)

        bg = QPainterPath()
        bg.addRoundedRect(card, 8, 8)
        painter.fillPath(bg, QColor("#182032" if is_sel else "#181c26"))

        payload = index.data(Qt.ItemDataRole.UserRole)
        if payload:
            it = payload["item"]
            crop_pix = payload["crop_pix"]
            orig_pix = payload["orig_pix"]
            pct = int(round(it["confidence"] * 100))

            # Top badge: confidence %
            badge_col = QColor("#22c55e") if pct >= 70 else (QColor("#f59e0b") if pct >= 60 else QColor("#94a3b8"))
            painter.setPen(badge_col)
            f = painter.font()
            f.setPointSize(9)
            f.setBold(True)
            painter.setFont(f)
            painter.drawText(QRectF(card.left() + 8, card.top() + 5, card.width() - 16, 16),
                             Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                             f"{pct}% match" + ("  ✓" if is_sel else ""))

            # Split previews: crop (left) & original (right)
            img_top = card.top() + 24
            img_h = card.height() - 48
            half_w = (card.width() - 18) / 2
            left_rect = QRectF(card.left() + 6, img_top, half_w, img_h)
            right_rect = QRectF(card.left() + 12 + half_w, img_top, half_w, img_h)

            for rect, pix in ((left_rect, crop_pix), (right_rect, orig_pix)):
                p = QPainterPath()
                p.addRoundedRect(rect, 5, 5)
                painter.fillPath(p, QColor("#0e111a"))
                if isinstance(pix, QPixmap) and not pix.isNull():
                    scaled = pix.scaled(
                        rect.size().toSize(),
                        Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation,
                    )
                    dx = rect.left() + (rect.width() - scaled.width()) / 2
                    dy = rect.top() + (rect.height() - scaled.height()) / 2
                    painter.drawPixmap(int(dx), int(dy), scaled)

            # Bottom filename
            painter.setPen(QColor("#94a3b8"))
            f.setBold(False)
            f.setPointSize(8)
            painter.setFont(f)
            fn = Path(it["path"]).name
            elided = painter.fontMetrics().elidedText(fn, Qt.TextElideMode.ElideRight, int(card.width() - 16))
            painter.drawText(QRectF(card.left() + 8, card.bottom() - 20, card.width() - 16, 16),
                             Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, elided)

        if is_sel:
            painter.setPen(QPen(QColor("#22c55e"), 2.5))
            painter.drawRoundedRect(card, 8, 8)
        elif is_hov:
            painter.setPen(QPen(QColor("#6c82ff"), 1.5))
            painter.drawRoundedRect(card, 8, 8)
        else:
            painter.setPen(QPen(QColor("#282e40"), 1))
            painter.drawRoundedRect(card, 8, 8)
        painter.restore()

    def sizeHint(self, option, index):
        return QSize(224, 196)


class PersonAIScanDialog(QDialog):
    """Virtualized, non-blocking Person AI Scan & Continuous Review Dashboard."""

    assignments_changed = Signal()

    def __init__(self, person_name: str, worker_pool=None, parent=None):
        super().__init__(parent)
        self.person_name = person_name
        self.worker_pool = worker_pool
        self._cancel_scan_ev = threading.Event()
        self._pause_scan_ev = threading.Event()
        self._cancel_op_ev = threading.Event()
        self._is_scanning = False
        self._op_in_progress = False
        self._page = 0
        self._page_size = 100
        self._conf_filter = "all"
        self._last_failed_items: List[Tuple[str, int]] = []
        self._last_failed_count = 0
        self._skipped_count = 0

        self._thumb_pool = QThreadPool(self)
        self._thumb_pool.setMaxThreadCount(3)  # Bounded for i3-10100 + external drive
        self._mem_cache: ByteBoundedLRUCache = ByteBoundedLRUCache(max_bytes=128 * 1024 * 1024)

        self._signals = _AsyncSignals(self)
        self._signals.scan_progress.connect(self._on_scan_progress)
        self._signals.scan_finished.connect(self._on_scan_finished)
        self._signals.scan_error.connect(self._on_scan_error)
        self._signals.refs_ready.connect(self._on_refs_built)
        self._signals.op_progress.connect(self._on_op_progress)
        self._signals.op_finished.connect(self._on_op_finished)
        self._signals.op_error.connect(self._on_op_error)
        self._signals.reeval_done.connect(self._on_reeval_done)

        self._ref_model = RefListModel(self._thumb_pool, self._signals, self._mem_cache, self)
        self._cand_model = CandidateListModel(self._thumb_pool, self._signals, self._mem_cache, self)
        self._signals.thumb_ready.connect(self._ref_model.on_thumb_ready)
        self._signals.thumb_ready.connect(self._cand_model.on_thumb_ready)

        self._attached_task_id: Optional[str] = None
        self._last_total_pending_seen = -1

        self.setWindowTitle(f"AI Face Scan & Review — {person_name}")
        self.setWindowFlags(
            Qt.WindowType.Window
            | Qt.WindowType.WindowMinMaxButtonsHint
            | Qt.WindowType.WindowCloseButtonHint
        )
        self.resize(1180, 780)
        self._setup_ui()
        self._connect_scheduler()
        QTimer.singleShot(20, self._refresh_dashboard)

    def _setup_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        root.setSpacing(10)

        color = _person_color(self.person_name)
        hdr = QHBoxLayout()
        title = QLabel(f"🧠 AI Scan & Review: {self.person_name}")
        title.setStyleSheet(f"font-size: 18px; font-weight: bold; color: {color};")
        hdr.addWidget(title)
        hdr.addStretch()

        self._mode_combo = QComboBox()
        self._mode_combo.addItem("Scan New / Modified Files", "new")
        self._mode_combo.addItem("Scan Unprocessed Files", "unprocessed")
        self._mode_combo.addItem("Full Rescan (Optional)", "all")
        hdr.addWidget(self._mode_combo)

        self._profile_btn = QPushButton("📊 AI Profile")
        self._profile_btn.clicked.connect(self._show_ai_profile_dialog)
        hdr.addWidget(self._profile_btn)

        self._promo_btn = QPushButton("⭐ Auto Matches")
        self._promo_btn.clicked.connect(self._show_provisional_dialog)
        hdr.addWidget(self._promo_btn)

        self._reeval_btn = QPushButton("↻ Reevaluate")
        self._reeval_btn.setToolTip("Reevaluate cached face embeddings without rescanning files")
        self._reeval_btn.clicked.connect(self._trigger_reeval)
        hdr.addWidget(self._reeval_btn)

        self._unreadable_btn = QPushButton("⚠ Unreadable")
        self._unreadable_btn.setToolTip("View unreadable media report (source files are never deleted)")
        self._unreadable_btn.clicked.connect(self._show_unreadable_report)
        hdr.addWidget(self._unreadable_btn)

        self._start_btn = QPushButton("▶ AI Scan Library")
        self._start_btn.setObjectName("primary")
        self._start_btn.clicked.connect(self._start_workflow)
        hdr.addWidget(self._start_btn)

        self._pause_btn = QPushButton("⏸ Pause")
        self._pause_btn.setEnabled(False)
        self._pause_btn.clicked.connect(self._toggle_pause)
        hdr.addWidget(self._pause_btn)

        self._cancel_btn = QPushButton("✕ Cancel Scan")
        self._cancel_btn.setEnabled(False)
        self._cancel_btn.clicked.connect(self._cancel_scan)
        hdr.addWidget(self._cancel_btn)
        root.addLayout(hdr)

        self._metrics_lbl = QLabel("Loading statistics…")
        self._metrics_lbl.setStyleSheet(
            "background: #141824; border: 1px solid #262d40; border-radius: 6px; "
            "padding: 8px 12px; color: #cbd5e1; font-size: 12px;"
        )
        self._metrics_lbl.setWordWrap(True)
        root.addWidget(self._metrics_lbl)

        self._progress = QProgressBar()
        self._progress.setFixedHeight(8)
        if not getattr(self, "_is_scanning", False):
            self._progress.hide()
        root.addWidget(self._progress)

        self._op_status_row = QHBoxLayout()
        self._op_lbl = QLabel("")
        self._op_lbl.setStyleSheet("font-size: 12px; color: #93c5fd; font-weight: bold;")
        self._op_lbl.hide()
        self._op_status_row.addWidget(self._op_lbl)
        self._op_cancel_btn = QPushButton("Cancel Operation")
        self._op_cancel_btn.hide()
        self._op_cancel_btn.clicked.connect(self._cancel_bulk_op)
        self._op_status_row.addWidget(self._op_cancel_btn)
        self._op_status_row.addStretch()
        root.addLayout(self._op_status_row)

        splitter = QSplitter(Qt.Orientation.Horizontal)

        # Left: Virtualized Reference Gallery
        ref_box = QGroupBox("Verified Reference Photos")
        ref_l = QVBoxLayout(ref_box)
        self._ref_view = QListView()
        self._ref_view.setViewMode(QListView.ViewMode.IconMode)
        self._ref_view.setResizeMode(QListView.ResizeMode.Adjust)
        self._ref_view.setLayoutMode(QListView.LayoutMode.Batched)
        self._ref_view.setBatchSize(40)
        self._ref_view.setUniformItemSizes(True)
        self._ref_view.setModel(self._ref_model)
        self._ref_view.setItemDelegate(RefThumbDelegate(self._ref_view))
        ref_l.addWidget(self._ref_view)
        splitter.addWidget(ref_box)

        # Right: Virtualized Continuous Pending Review Gallery
        cand_box = QGroupBox("Continuous Pending Review Queue")
        cand_l = QVBoxLayout(cand_box)

        # Filter + Pagination bar
        filt_row = QHBoxLayout()
        filt_row.addWidget(QLabel("Score Filter:"))
        self._filter_combo = QComboBox()
        self._filter_combo.addItem("All Pending (70–89%)", "all")
        self._filter_combo.addItem("80–89% (High)", "80_89")
        self._filter_combo.addItem("70–79% (Review)", "70_79")
        self._filter_combo.currentIndexChanged.connect(self._on_filter_changed)
        filt_row.addWidget(self._filter_combo)

        filt_row.addWidget(QLabel("Per page:"))
        self._page_size_combo = QComboBox()
        self._page_size_combo.addItem("100", 100)
        self._page_size_combo.addItem("50", 50)
        self._page_size_combo.addItem("200", 200)
        self._page_size_combo.currentIndexChanged.connect(self._on_page_size_changed)
        filt_row.addWidget(self._page_size_combo)

        filt_row.addStretch()
        self._prev_btn = QPushButton("◀ Prev")
        self._prev_btn.clicked.connect(lambda: self._change_page(-1))
        filt_row.addWidget(self._prev_btn)

        self._page_lbl = QLabel("Page 1")
        filt_row.addWidget(self._page_lbl)

        self._next_btn = QPushButton("Next ▶")
        self._next_btn.clicked.connect(lambda: self._change_page(1))
        filt_row.addWidget(self._next_btn)
        cand_l.addLayout(filt_row)

        # Bulk action bar
        bulk_row = QHBoxLayout()
        self._sel_all_btn = QPushButton("Select All")
        self._sel_all_btn.clicked.connect(lambda: self._cand_view.selectAll())
        bulk_row.addWidget(self._sel_all_btn)

        self._clr_sel_btn = QPushButton("Clear")
        self._clr_sel_btn.clicked.connect(lambda: self._cand_view.clearSelection())
        bulk_row.addWidget(self._clr_sel_btn)

        self._confirm_btn = QPushButton("✓ Confirm Selected")
        self._confirm_btn.setObjectName("success")
        self._confirm_btn.clicked.connect(self._bulk_confirm)
        bulk_row.addWidget(self._confirm_btn)

        self._reject_btn = QPushButton("✕ Reject Selected")
        self._reject_btn.clicked.connect(self._bulk_reject)
        bulk_row.addWidget(self._reject_btn)

        self._trash_btn = QPushButton("🗑 Delete to Trash")
        self._trash_btn.clicked.connect(self._bulk_trash)
        bulk_row.addWidget(self._trash_btn)

        self._retry_btn = QPushButton("↻ Retry Failed")
        self._retry_btn.hide()
        self._retry_btn.clicked.connect(self._retry_failed)
        bulk_row.addWidget(self._retry_btn)

        bulk_row.addStretch()
        self._sel_lbl = QLabel("Selected: 0")
        self._sel_lbl.setStyleSheet("color: #94a3b8; font-weight: bold;")
        bulk_row.addWidget(self._sel_lbl)
        cand_l.addLayout(bulk_row)

        self._cand_view = QListView()
        self._cand_view.setViewMode(QListView.ViewMode.IconMode)
        self._cand_view.setResizeMode(QListView.ResizeMode.Adjust)
        self._cand_view.setLayoutMode(QListView.LayoutMode.Batched)
        self._cand_view.setBatchSize(50)
        self._cand_view.setUniformItemSizes(True)
        self._cand_view.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self._cand_view.setModel(self._cand_model)
        self._cand_view.setItemDelegate(CandidateDelegate(self._cand_view))
        self._cand_view.selectionModel().selectionChanged.connect(self._on_sel_changed)
        self._cand_view.doubleClicked.connect(self._open_full_preview)
        cand_l.addWidget(self._cand_view, 1)

        splitter.addWidget(cand_box)
        splitter.setSizes([310, 850])
        root.addWidget(splitter, 1)

    def _refresh_dashboard(self, reload_refs: bool = True):
        stats = get_person_dashboard_stats(self.person_name)
        self._stats = stats
        if reload_refs:
            self._ref_model.set_paths(stats["ref_photos"])

        # Update filter counts
        self._filter_combo.blockSignals(True)
        self._filter_combo.setItemText(0, f"All Pending ({stats['total_pending']})")
        self._filter_combo.setItemText(1, f"80–89% ({stats['pending_80_89']})")
        self._filter_combo.setItemText(2, f"70–79% ({stats['pending_70_79']})")
        self._filter_combo.blockSignals(False)

        tot_elig = max(1, stats['total_eligible'])
        scanned_est = stats['auto_assigned'] + stats['confirmed'] + stats['rejected'] + stats['total_pending']
        scan_pct = min(100, int(round((scanned_est / tot_elig) * 100)))
        rev_total = max(1, stats['reviewed'] + stats['total_pending'])
        rev_pct = int(round((stats['reviewed'] / rev_total) * 100)) if (stats['reviewed'] + stats['total_pending']) > 0 else 100

        self._metrics_lbl.setText(
            f"Person: {self.person_name} (ID {stats['person_id']})  |  "
            f"Refs: {stats['verified_photos']}P / {stats['verified_videos']}V ({stats['usable_refs']} verified, {stats['provisional_refs']} auto)  |  "
            f"Cached Media: {stats['cached_media']}  |  Auto-Assigned (90-100%): {stats['auto_assigned']}  |  "
            f"Confirmed: {stats['confirmed']}  |  Rejected: {stats['rejected']}  |  "
            f"Pending (70-89%): {stats['total_pending']}  |  Scan: {scan_pct}%  |  Review: {rev_pct}%"
        )

        self._load_current_candidate_page()

    def _load_current_candidate_page(self):
        offset = self._page * self._page_size
        items = get_pending_candidates_page(
            self.person_name, self._conf_filter, limit=self._page_size, offset=offset
        )
        # If current page became empty after bulk processing, step back until non-empty or page 0
        while not items and self._page > 0:
            self._page = max(0, self._page - 1)
            offset = self._page * self._page_size
            items = get_pending_candidates_page(
                self.person_name, self._conf_filter, limit=self._page_size, offset=offset
            )
        self._cand_model.set_items(items)
        self._page_lbl.setText(f"Page {self._page + 1} ({len(items)} shown)")
        self._prev_btn.setEnabled(self._page > 0)
        self._next_btn.setEnabled(len(items) == self._page_size)
        self._on_sel_changed()

    def _on_sel_changed(self):
        cnt = len(self._cand_view.selectedIndexes())
        self._sel_lbl.setText(f"Selected: {cnt}")

    def _on_filter_changed(self):
        self._conf_filter = self._filter_combo.currentData() or "all"
        self._page = 0
        self._load_current_candidate_page()

    def _on_page_size_changed(self):
        self._page_size = int(self._page_size_combo.currentData() or 100)
        self._page = 0
        self._load_current_candidate_page()

    def _change_page(self, delta: int):
        new_p = max(0, self._page + delta)
        if new_p != self._page:
            self._page = new_p
            self._load_current_candidate_page()

    def _open_full_preview(self, index: QModelIndex):
        it = self._cand_model.item_at(index.row())
        if not it:
            return
        from .viewer import MediaViewer
        row = (it["path"], "photo", "", it["stamp"], it["size"], 0, 0, None, "", it["media_id"])
        dlg = MediaViewer(self, [row], 0)
        dlg.exec()

    # ── Background Bulk Operations ────────────────────────────────────

    def _selected_items(self) -> List[Dict[str, Any]]:
        rows = sorted({idx.row() for idx in self._cand_view.selectedIndexes()})
        out = []
        for r in rows:
            it = self._cand_model.item_at(r)
            if it:
                out.append(it)
        return out

    def _set_bulk_buttons_enabled(self, enabled: bool):
        for b in (self._confirm_btn, self._reject_btn, self._trash_btn, self._sel_all_btn, self._clr_sel_btn):
            b.setEnabled(enabled)

    def _start_bulk_op(self, op_name: str, worker_fn):
        if self._op_in_progress:
            return
        self._op_in_progress = True
        self._cancel_op_ev.clear()
        self._set_bulk_buttons_enabled(False)
        self._progress.setRange(0, 100)
        self._progress.setValue(0)
        self._progress.show()
        self._op_lbl.setText(f"{op_name}: starting…")
        self._op_lbl.show()
        self._op_cancel_btn.show()

        def run():
            try:
                res = worker_fn()
                self._signals.op_finished.emit(op_name, res)
            except Exception as e:
                self._signals.op_error.emit(str(e))

        threading.Thread(target=run, daemon=True).start()

    def _bulk_confirm(self):
        items = self._selected_items()
        if not items:
            return
        pairs = [(it["path"], int(it.get("face_idx", 0))) for it in items]
        self._start_bulk_op(
            "Confirming",
            lambda: bulk_confirm_candidates(
                self.person_name,
                pairs,
                progress_cb=lambda c, r, f, t: self._signals.op_progress.emit(c, r, f, t),
                cancel_check=self._cancel_op_ev.is_set,
            ),
        )

    def _bulk_reject(self):
        items = self._selected_items()
        if not items:
            return
        paths = [it["path"] for it in items]
        self._start_bulk_op(
            "Rejecting",
            lambda: bulk_reject_candidates(
                self.person_name,
                paths,
                progress_cb=lambda c, r, f, t: self._signals.op_progress.emit(c, r, f, t),
                cancel_check=self._cancel_op_ev.is_set,
            ),
        )

    def _bulk_trash(self):
        items = self._selected_items()
        if not items:
            return
        reply = QMessageBox.question(
            self,
            "Move to Trash",
            f"Move {len(items)} selected photo(s) to recoverable Trash?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        paths = [it["path"] for it in items]
        self._start_bulk_op(
            "Moving to Trash",
            lambda: bulk_trash_candidates(
                self.person_name,
                paths,
                progress_cb=lambda c, r, f, t: self._signals.op_progress.emit(c, r, f, t),
                cancel_check=self._cancel_op_ev.is_set,
            ),
        )

    def _cancel_bulk_op(self):
        self._cancel_op_ev.set()

    def _on_op_progress(self, completed: int, remaining: int, failed: int, total: int):
        self._progress.setRange(0, max(1, total))
        self._progress.setValue(completed + failed)
        self._op_lbl.setText(
            f"Completed: {completed}  |  Remaining: {remaining}  |  Failed: {failed}  |  Total: {total}"
        )

    def _on_op_finished(self, op_name: str, res: dict):
        self._op_in_progress = False
        self._set_bulk_buttons_enabled(True)
        if not getattr(self, "_is_scanning", False):
            self._progress.hide()
        self._op_lbl.hide()
        self._op_cancel_btn.hide()

        self._last_failed_items = list(res.get("failed_items", []))
        self._last_failed_count = len(self._last_failed_items)
        self._retry_btn.setVisible(bool(self._last_failed_items))

        # Incremental update & auto-refill from continuous pending queue (do NOT rebuild ref gallery)
        self._refresh_dashboard(reload_refs=(op_name == "Confirming" and res.get("completed", 0) > 0))
        if res.get("completed", 0) > 0:
            self.assignments_changed.emit()

        # If manual confirmation added verified references, re-score unresolved items in background
        if op_name == "Confirming" and res.get("completed", 0) > 0:
            def bg_reeval():
                try:
                    n = reevaluate_unresolved_candidates_bg(self.person_name)
                    if shiboken6.isValid(self._signals):
                        self._signals.reeval_done.emit(n)
                except Exception:
                    pass
            threading.Thread(target=bg_reeval, daemon=True).start()

        if res.get("errors"):
            QMessageBox.warning(
                self,
                f"{op_name} Partial Errors",
                f"Completed: {res['completed']}, Failed: {res['failed']}\n\n" + "\n".join(res["errors"][:5]),
            )

    def _on_op_error(self, err: str):
        self._op_in_progress = False
        self._set_bulk_buttons_enabled(True)
        if not getattr(self, "_is_scanning", False):
            self._progress.hide()
        self._op_lbl.hide()
        self._op_cancel_btn.hide()
        QMessageBox.critical(self, "Operation Error", err)

    def _retry_failed(self):
        if not self._last_failed_items or self._op_in_progress:
            return
        pairs = list(self._last_failed_items)
        self._start_bulk_op(
            "Confirming",
            lambda: bulk_confirm_candidates(
                self.person_name,
                pairs,
                progress_cb=lambda c, r, f, t: self._signals.op_progress.emit(c, r, f, t),
                cancel_check=self._cancel_op_ev.is_set,
            ),
        )

    def _on_reeval_done(self, updated_count: int):
        self._op_lbl.hide()
        if updated_count > 0 and not self._op_in_progress:
            self._refresh_dashboard(reload_refs=False)

    # ── AI Scan Workflow ──────────────────────────────────────────────

    def _start_workflow(self):
        from ...services.task_scheduler_service import get_task_scheduler
        sched = get_task_scheduler()
        mode = self._mode_combo.currentData() or "new"
        res = sched.start_person_scan(self.person_name, mode=mode, priority=2)
        if res["status"] == "attached":
            self._attached_task_id = res["task_id"]
            self._sync_with_scheduler()
            return
        if res["status"] == "queued_exists":
            ans = QMessageBox.question(
                self,
                "Task Already Queued",
                f"{self.person_name} already has a queued task ({res['task_id']}).\n"
                "Move it to the front of the queue and start now?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if ans == QMessageBox.StandardButton.Yes:
                sched.promote_and_start_task(res["task_id"])
            self._sync_with_scheduler()
            return
        self._attached_task_id = res["task_id"]
        self._sync_with_scheduler()

    def _connect_scheduler(self):
        from ...services.task_scheduler_service import get_task_scheduler
        sched = get_task_scheduler()
        sched.signals.task_progress.connect(self._on_sched_progress)
        sched.signals.queue_changed.connect(self._sync_with_scheduler)
        sched.signals.review_changed.connect(self._on_external_review_changed)
        self._sync_with_scheduler()

    def _on_external_review_changed(self, pname: str):
        if pname == self.person_name and not self._op_in_progress:
            self._refresh_dashboard(reload_refs=False)

    def _sync_with_scheduler(self):
        from ...services.task_scheduler_service import get_task_scheduler
        sched = get_task_scheduler()
        t = sched.get_active_task_for_person(self.person_name)
        if t and t["status"] in ("Running", "Preparing", "Paused", "Cooling Break"):
            self._attached_task_id = t["task_id"]
            self._is_scanning = True
            self._start_btn.setText("⚡ Active Scan Running")
            self._start_btn.setEnabled(False)
            self._pause_btn.setEnabled(True)
            self._pause_btn.setText("▶ Resume" if t["status"] == "Paused" else "⏸ Pause")
            self._cancel_btn.setEnabled(True)
            self._progress.show()
            live = t.get("live_stats")
            if live:
                self._on_sched_progress(t["task_id"], live)
            else:
                tot = max(1, int(t.get("total_work") or 1))
                done = int(t.get("completed_work") or 0)
                self._progress.setRange(0, tot)
                self._progress.setValue(done)
        elif t and t["status"] in ("Queued", "Scheduled"):
            self._attached_task_id = t["task_id"]
            self._is_scanning = False
            self._start_btn.setText("📋 Queued (Run Now)")
            self._start_btn.setEnabled(True)
            self._pause_btn.setEnabled(False)
            self._cancel_btn.setEnabled(True)
            if not getattr(self, "_is_scanning", False):
                self._progress.hide()
        else:
            was_scanning = self._is_scanning
            self._attached_task_id = None
            self._is_scanning = False
            self._start_btn.setText("▶ AI Scan Library")
            self._start_btn.setEnabled(True)
            self._pause_btn.setEnabled(False)
            self._pause_btn.setText("⏸ Pause")
            self._cancel_btn.setEnabled(False)
            if not getattr(self, "_is_scanning", False):
                self._progress.hide()
            if was_scanning:
                self._refresh_dashboard(reload_refs=True)
                self.assignments_changed.emit()

    def _on_sched_progress(self, tid: str, d: dict):
        if d.get("person_name") != self.person_name and tid != self._attached_task_id:
            return
        self._attached_task_id = tid
        self._is_scanning = True
        self._progress.show()
        tot = max(1, int(d.get("total_to_scan", 0) or 1))
        sc = int(d.get("scanned", 0))
        self._progress.setRange(0, tot if d.get("total_to_scan", 0) > 0 else 0)
        if d.get("total_to_scan", 0) > 0:
            self._progress.setValue(min(sc, tot))
        stage = d.get("stage", "Scanning")
        dev = d.get("execution_device", "local_cpu")
        new_pend = d.get("new_pending_this_task", d.get("pending_review", 0))
        tot_pend = d.get("total_pending_review", new_pend)
        self._metrics_lbl.setText(
            f"Person: {self.person_name}  |  Stage: {stage}  |  Device: {dev}  |  "
            f"Scanned: {sc}/{d.get('total_to_scan', 0)} (Remaining: {d.get('remaining', 0)})  |  "
            f"Auto: {d.get('auto_assigned', 0)}  |  New Pending This Task: {new_pend}  |  "
            f"Total Pending Review: {tot_pend}  |  Unreadable: {d.get('unreadable', 0)}  |  "
            f"Speed: {d.get('speed_fps', 0.0):.1f}/s  |  Elapsed: {d.get('elapsed_sec', 0.0):.1f}s"
        )
        if tot_pend != self._last_total_pending_seen and tot_pend > self._last_total_pending_seen:
            self._last_total_pending_seen = tot_pend
        self._pause_btn.setEnabled(True)
        self._pause_btn.setText("▶ Resume" if d.get("paused") else "⏸ Pause")
        self._cancel_btn.setEnabled(True)

    def _show_unreadable_report(self):
        from ...services.person_ai_service import get_unreadable_media_report
        from PySide6.QtWidgets import QTextEdit
        rows = get_unreadable_media_report(self.person_name)
        dlg = QDialog(self)
        dlg.setWindowTitle(f"Unreadable Media Report — {self.person_name}")
        dlg.resize(700, 440)
        l = QVBoxLayout(dlg)
        l.addWidget(QLabel(f"Found {len(rows)} unreadable item(s) for {self.person_name}. Source files are never deleted."))
        te = QTextEdit()
        te.setReadOnly(True)
        te.setPlainText("\n".join(f"[{r['media_kind']}] {r['rel_path']}  —  {r['reason']}" for r in rows) or "No unreadable items.")
        l.addWidget(te, 1)
        b = QPushButton("Close")
        b.clicked.connect(dlg.accept)
        l.addWidget(b)
        dlg.exec()

    def _on_refs_built(self, res: dict):
        if self._cancel_scan_ev.is_set():
            self._reset_scan_buttons()
            return

        completed_refs = 0
        skipped_refs = 0
        for amb in res.get("ambiguous_ref_photos", []):
            dlg = ReferenceFacePickerDialog(
                self.person_name,
                amb["source_path"],
                amb["faces"],
                preselected=amb.get("preselected"),
                photo_num=amb.get("photo_num", 1),
                total_photos=amb.get("total_photos", 1),
                completed_photos=completed_refs,
                skipped_photos=skipped_refs,
                parent=None,
            )
            rc = dlg.exec()
            if rc == QDialog.DialogCode.Accepted and dlg.selected_faces:
                select_reference_faces(self.person_name, amb["source_path"], dlg.selected_faces)
                completed_refs += 1
            elif rc == 2:
                skipped_refs += 1
            elif rc == QDialog.DialogCode.Rejected:
                self._reset_scan_buttons()
                return

        mode = self._mode_combo.currentData() or "new"

        def run_scan():
            try:
                summary = scan_library_for_person(
                    self.person_name,
                    mode=mode,
                    progress_callback=lambda d: self._signals.scan_progress.emit(d),
                    cancel_check=self._cancel_scan_ev.is_set,
                    pause_check=self._pause_scan_ev.is_set,
                )
                self._signals.scan_finished.emit(summary)
            except Exception as e:
                self._signals.scan_error.emit(str(e))

        threading.Thread(target=run_scan, daemon=True).start()

    def _on_scan_progress(self, d: dict):
        tot = max(1, d.get("total_to_scan", 1))
        self._progress.setRange(0, tot)
        self._progress.setValue(d.get("scanned", 0))
        self._metrics_lbl.setText(
            f"Person: {d['person_name']}  |  Refs: {d['verified_photos']} photos ({d['usable_refs']} faces)  |  "
            f"Scanned: {d['scanned']}/{tot} (Remaining: {d['remaining']})  |  "
            f"Auto-Assigned: {d['auto_assigned']}  |  Review: {d['pending_review']}  |  "
            f"Rejected: {d['rejected']}  |  Unreadable: {d['unreadable']}  |  "
            f"Elapsed: {d['elapsed_sec']:.1f}s  |  ETA: {d['eta_sec']:.1f}s"
        )

    def _on_scan_finished(self, s: dict):
        self._reset_scan_buttons()
        self._refresh_dashboard(reload_refs=True)
        self.assignments_changed.emit()
        status = "Cancelled" if s.get("cancelled") else "Complete"
        msg = (
            f"Scan {status} for {s['person_name']}\n\n"
            f"Scanned: {s['scanned']} / {s['total_to_scan']}\n"
            f"Reused Cached Media: {s.get('reused_cached', 0)}\n"
            f"Newly Extracted Media: {s.get('newly_extracted', 0)}\n"
            f"Auto-Assigned (90-100%): {s['auto_assigned']}\n"
            f"Pending Review (70-89%): {s['pending_review']}\n"
            f"Unreadable: {s['unreadable']}\n"
            f"Elapsed: {s['elapsed_sec']:.1f}s"
        )
        if s.get("errors"):
            msg += f"\n\nErrors ({len(s['errors'])}):\n" + "\n".join(s["errors"][:5])
        QMessageBox.information(self, "AI Scan Report", msg)

    def _trigger_reeval(self):
        if self._op_in_progress or self._is_scanning:
            return
        self._op_lbl.setText("Reevaluating cached embeddings…")
        self._op_lbl.show()
        def run():
            try:
                n = reevaluate_unresolved_candidates_bg(self.person_name)
                if shiboken6.isValid(self._signals):
                    self._signals.reeval_done.emit(n)
            except Exception as e:
                if shiboken6.isValid(self._signals):
                    QTimer.singleShot(0, lambda err=str(e): (
                        self._op_lbl.setText(f"Reevaluation failed: {err}"),
                    ))
        threading.Thread(target=run, daemon=True).start()

    def _show_ai_profile_dialog(self):
        from PySide6.QtWidgets import QFileDialog
        st = get_person_dashboard_stats(self.person_name)
        ori = st.get("orientation_coverage", {})
        ori_str = ", ".join(f"{k}: {v}" for k, v in sorted(ori.items())) or "None yet"

        dlg = QDialog(self)
        dlg.setWindowTitle(f"AI Profile — {self.person_name}")
        dlg.resize(560, 440)
        l = QVBoxLayout(dlg)
        info = QLabel(
            f"<b>Person:</b> {st['person_name']} (Stable ID: {st['person_id']})<br>"
            f"<b>Model Version:</b> {st['model_version']} (Pretrained YuNet + SFace, Incremental Reference Learning)<br>"
            f"<b>Sorted Media:</b> {st['verified_photos']} photos, {st['verified_videos']} videos<br>"
            f"<b>Verified Reference Faces:</b> {st['usable_refs']}<br>"
            f"<b>Provisional Automatic References (90%+):</b> {st['provisional_refs']}<br>"
            f"<b>Rejected Candidates:</b> {st['rejected']}<br>"
            f"<b>Global Cached Media / Faces:</b> {st['cached_media']} media / {st['total_detected_faces']} faces<br>"
            f"<b>Pending Review (70-89%):</b> {st['total_pending']}<br>"
            f"<b>Remaining Unprocessed:</b> {st['remaining_unprocessed']}<br>"
            f"<b>Orientation Coverage:</b> {ori_str}<br>"
            f"<b>Last Profile Update:</b> {st['updated_at'] or 'N/A'}<br>"
            f"<b>Last Library Scan:</b> {st['last_scan_at'] or 'N/A'}"
        )
        info.setWordWrap(True)
        info.setStyleSheet("background: #141824; border: 1px solid #262d40; border-radius: 8px; padding: 12px; font-size: 12px;")
        l.addWidget(info)

        btns = QHBoxLayout()
        b_bak = QPushButton("💾 Backup AI Profile")
        def do_bak():
            p = backup_person_ai_profile(self.person_name)
            QMessageBox.information(dlg, "Backup Saved", f"AI Profile saved to:\n{p}")
        b_bak.clicked.connect(do_bak)
        btns.addWidget(b_bak)

        b_res = QPushButton("📥 Restore AI Profile")
        def do_res():
            fp, _ = QFileDialog.getOpenFileName(dlg, "Restore AI Profile", "", "JSON (*.json)")
            if fp:
                msg = restore_person_ai_profile(Path(fp))
                QMessageBox.information(dlg, "Restored", msg)
                self._refresh_dashboard(reload_refs=True)
                dlg.accept()
        b_res.clicked.connect(do_res)
        btns.addWidget(b_res)

        btns.addStretch()
        b_close = QPushButton("Close")
        b_close.clicked.connect(dlg.accept)
        btns.addWidget(b_close)
        l.addLayout(btns)
        dlg.exec()

    def _show_provisional_dialog(self):
        from PySide6.QtWidgets import QListWidget, QListWidgetItem
        prov = get_provisional_references(self.person_name)
        dlg = QDialog(self)
        dlg.setWindowTitle(f"Automatic Provisional Matches (90%+) — {self.person_name}")
        dlg.resize(620, 440)
        l = QVBoxLayout(dlg)
        l.addWidget(QLabel(
            f"{len(prov)} provisional automatic reference(s). Select any to promote to trusted Verified References:"
        ))
        lw = QListWidget()
        lw.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        for p in prov:
            it = QListWidgetItem(
                f"{Path(p['source_path']).name}  |  Score: {int(p['match_score']*100)}%  |  Angle: {p['orientation']}"
            )
            it.setData(Qt.ItemDataRole.UserRole, p["id"])
            lw.addItem(it)
        l.addWidget(lw, 1)

        row = QHBoxLayout()
        promo_btn = QPushButton("✓ Promote Selected to Verified")
        promo_btn.setObjectName("success")
        def do_promo():
            ids = [it.data(Qt.ItemDataRole.UserRole) for it in lw.selectedItems()]
            if ids:
                n = promote_provisional_references(self.person_name, ids)
                QMessageBox.information(dlg, "Promoted", f"Promoted {n} automatic references to Verified.")
                self._refresh_dashboard(reload_refs=True)
                dlg.accept()
        promo_btn.clicked.connect(do_promo)
        row.addWidget(promo_btn)
        row.addStretch()
        c_btn = QPushButton("Close")
        c_btn.clicked.connect(dlg.accept)
        row.addWidget(c_btn)
        l.addLayout(row)
        dlg.exec()

    def _on_scan_error(self, err: str):
        self._reset_scan_buttons()
        QMessageBox.critical(self, "AI Scan Error", err)

    def _reset_scan_buttons(self):
        self._is_scanning = False
        self._start_btn.setEnabled(True)
        self._pause_btn.setEnabled(False)
        self._pause_btn.setText("⏸ Pause")
        self._cancel_btn.setEnabled(False)
        if not getattr(self, "_is_scanning", False):
            self._progress.hide()

    def _toggle_pause(self):
        from ...services.task_scheduler_service import get_task_scheduler
        sched = get_task_scheduler()
        tid = self._attached_task_id
        if not tid:
            return
        if sched.is_paused():
            sched.resume_task(tid)
        else:
            sched.pause_task(tid)

    def _cancel_scan(self):
        from ...services.task_scheduler_service import get_task_scheduler
        if self._attached_task_id:
            get_task_scheduler().cancel_task(self._attached_task_id)

    def closeEvent(self, event):
        # Closing the dialog MUST NOT cancel or restart the background scheduler task!
        self._cancel_op_ev.set()
        self._thumb_pool.clear()
        self._thumb_pool.waitForDone(1500)
        super().closeEvent(event)
