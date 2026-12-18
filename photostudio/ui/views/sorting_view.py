"""Sorting workspace — reimplements the V5.5 organizer workflow."""
import copy
import os
from pathlib import Path
from typing import Optional, List, Set, Dict
from collections import OrderedDict

from PySide6.QtCore import Qt, Signal, QTimer, QSize
from PySide6.QtGui import QPixmap, QColor, QFont, QCursor, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QScrollArea, QGridLayout, QFrame, QComboBox, QLineEdit,
    QInputDialog, QMessageBox, QSpinBox, QSizePolicy, QMenu,
    QApplication, QProgressBar,
)

from ...core.config import SOURCE_DIR, FACE_SORTED_DIR, PHOTO_EXTS, is_drive_mounted
from ...core.database import get_db
from ...core.media import copy_to_face_sorted, file_digest
from ...core.thumbnail_service import get_thumbnail_service, select_target_resolution


def _person_color(name: str) -> str:
    """Generate a consistent HSL color for a person name."""
    if name.lower() == 'roopa':
        return '#2563eb'
    if name.lower() == 'janani':
        return '#dc2626'
    h = 0
    for ch in name.lower():
        h = ((h * 31) + ord(ch)) & 0xFFFFFFFF
    return f'hsl({h % 360}, 65%, 34%)'


class PersonChip(QPushButton):
    """Colour-coded person button."""

    def __init__(self, name: str, color: str, parent=None):
        super().__init__(name, parent)
        self.person_name = name
        self.person_color = color
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.update_chip_style()

    def update_chip_style(self):
        color = self.person_color
        if self.isChecked():
            self.setStyleSheet(f"""
                QPushButton {{
                    background: {color};
                    color: #ffffff;
                    border: 3px solid #ffffff;
                    border-radius: 6px;
                    padding: 5px 12px;
                    font-size: 13px;
                    font-weight: 800;
                    min-width: 60px;
                }}
            """)
        else:
            self.setStyleSheet(f"""
                QPushButton {{
                    background: {color};
                    color: #ffffff;
                    border: 1px solid rgba(255, 255, 255, 0.25);
                    border-radius: 6px;
                    padding: 6px 12px;
                    font-size: 12px;
                    font-weight: 600;
                    min-width: 60px;
                }}
                QPushButton:hover {{
                    border: 2px solid #ffffff;
                }}
            """)


class MediaTile(QFrame):
    """Single selectable media tile in the sorting grid."""

    clicked = Signal(str, bool)  # path, is_selected
    preview_requested = Signal(str) # path
    delete_requested = Signal(str)  # path
    skip_requested = Signal(str)    # path

    def __init__(self, row: tuple, thumb_size: int = 150, parent=None):
        super().__init__(parent)
        self.row = row
        self.path = row[0]
        self.kind = row[1]
        self.is_selected = False
        self._draft_names: Set[str] = set()

        self.setFixedSize(thumb_size + 20, thumb_size + 70)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setStyleSheet("""
            MediaTile {
                background: #1e2436;
                border: 2px solid transparent;
                border-radius: 8px;
            }
        """)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(3)

        # Thumbnail
        self.thumb_label = QLabel()
        self.thumb_label.setFixedSize(thumb_size, thumb_size)
        self.thumb_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.thumb_label.setStyleSheet('background: #141822; border-radius: 6px;')
        layout.addWidget(self.thumb_label)

        # Video indicator
        if self.kind == 'video':
            vid_badge = QLabel('▶ Video')
            vid_badge.setStyleSheet(
                'color: #9cd0ff; font-size: 10px; font-weight: 600;'
            )
            layout.addWidget(vid_badge)

        # Filename
        name = Path(self.path).name
        if len(name) > 20:
            name = name[:17] + '…'
        name_label = QLabel(name)
        name_label.setStyleSheet('color: #8890b0; font-size: 10px;')
        name_label.setWordWrap(True)
        layout.addWidget(name_label)

        # Draft tags container
        self.tags_container = QWidget()
        self.tags_layout = QHBoxLayout(self.tags_container)
        self.tags_layout.setContentsMargins(0, 0, 0, 0)
        self.tags_layout.setSpacing(2)
        layout.addWidget(self.tags_container)

    def set_thumbnail(self, pixmap: QPixmap):
        scaled = pixmap.scaled(
            self.thumb_label.size(),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation
        )
        self.thumb_label.setPixmap(scaled)

    def set_selected(self, selected: bool):
        self.is_selected = selected
        if selected:
            self.setStyleSheet("""
                MediaTile {
                    background: #1e2436;
                    border: 2px solid #fff;
                    border-radius: 8px;
                }
            """)
        else:
            # Color border by first draft name if any
            if self._draft_names:
                color = _person_color(next(iter(self._draft_names)))
                self.setStyleSheet(f"""
                    MediaTile {{
                        background: #1e2436;
                        border: 2px solid {color};
                        border-radius: 8px;
                    }}
                """)
            else:
                self.setStyleSheet("""
                    MediaTile {
                        background: #1e2436;
                        border: 2px solid transparent;
                        border-radius: 8px;
                    }
                """)

    def set_draft_names(self, names: Set[str]):
        self._draft_names = names
        # Clear old tags
        while self.tags_layout.count():
            child = self.tags_layout.takeAt(0)
            if child.widget():
                child.widget().deleteLater()
        # Add new tags
        for name in sorted(names):
            tag = QLabel(name)
            color = _person_color(name)
            tag.setStyleSheet(
                f'background: {color}; color: white; border-radius: 4px; '
                f'padding: 2px 6px; font-size: 9px; font-weight: 600;'
            )
            self.tags_layout.addWidget(tag)
        # Update border
        self.set_selected(self.is_selected)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.is_selected = not self.is_selected
            self.set_selected(self.is_selected)
            self.clicked.emit(self.path, self.is_selected)
        elif event.button() == Qt.MouseButton.RightButton:
            menu = QMenu(self)
            prev_act = menu.addAction("🔍 Full Preview")
            skip_act = menu.addAction("↷ Skip")
            del_act = menu.addAction("🗑 Delete")
            act = menu.exec(event.globalPos())
            if act == prev_act:
                self.preview_requested.emit(self.path)
            elif act == skip_act:
                self.skip_requested.emit(self.path)
            elif act == del_act:
                self.delete_requested.emit(self.path)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.preview_requested.emit(self.path)


class SortingWorkspace(QWidget):
    """The dedicated sorting workspace, matching V5.5 workflow.

    Features:
    - Unsorted-first ordering
    - Pending/sorted/all filters
    - 100 items per page (adjustable)
    - Persistent colour-coded person chips
    - Click-to-select thumbnails
    - Multiple-person assignments
    - Add new person without clearing selection
    - Persistent drafts
    - Undo support
    - Progress counts
    """

    status_message = Signal(str)
    preview_requested = Signal(str) # rel_path

    def __init__(self, worker_pool, parent=None):
        super().__init__(parent)
        self._worker_pool = worker_pool
        self._current_person: Optional[str] = None
        self._page = 0
        self._page_size = 100
        self._filter_mode = 'pending'  # Show pending / unsorted media by default!
        self._tiles: Dict[str, MediaTile] = {}
        self._selections: Set[str] = set()
        self._drafts: Dict[str, Set[str]] = {}  # path -> set of person names
        self._undo_stack: List[Dict[str, Set[str]]] = []
        self._redo_stack: List[Dict[str, Set[str]]] = []
        self._rows: List[tuple] = []
        self._lookup: Dict[str, int] = {}
        self._id_to_row: Dict[int, int] = {}
        self._generation_id = 0
        self._person_chips: Dict[str, PersonChip] = {}
        self._thumb_svc = get_thumbnail_service()

        self._setup_ui()
        self._setup_shortcuts()
        self._load_people()
        self._load_drafts()
        self.refresh()

    def _setup_shortcuts(self):
        QShortcut(QKeySequence('Ctrl+A'), self, self._select_all)
        QShortcut(QKeySequence('Ctrl+Z'), self, self._undo)
        QShortcut(QKeySequence('Ctrl+Y'), self, self._redo)
        QShortcut(QKeySequence('Ctrl+S'), self, lambda: self._save_all_drafts(False))

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # ── Top bar: filter controls ──
        top_bar = QWidget()
        top_bar.setStyleSheet('background: #191d26; border-bottom: 1px solid #252a36;')
        top_bar.setFixedHeight(52)
        tl = QHBoxLayout(top_bar)
        tl.setContentsMargins(16, 8, 16, 8)

        # Filter buttons
        for label, mode in [('Pending only', 'pending'), ('All media', 'all'),
                            ('Sorted only', 'sorted')]:
            btn = QPushButton(label)
            btn.setCheckable(True)
            btn.setChecked(mode == 'pending')
            btn.clicked.connect(lambda _, m=mode: self._set_filter(m))
            tl.addWidget(btn)
            if mode == 'pending':
                self._filter_pending_btn = btn
            elif mode == 'all':
                self._filter_all_btn = btn
            else:
                self._filter_sorted_btn = btn

        tl.addStretch()

        # Page controls
        tl.addWidget(QLabel('Page size:'))
        self._page_size_spin = QSpinBox()
        self._page_size_spin.setRange(20, 500)
        self._page_size_spin.setValue(self._page_size)
        self._page_size_spin.valueChanged.connect(self._on_page_size_changed)
        tl.addWidget(self._page_size_spin)

        self._prev_btn = QPushButton('◀ Prev')
        self._prev_btn.clicked.connect(lambda: self._change_page(-1))
        tl.addWidget(self._prev_btn)

        self._page_label = QLabel('Page 1')
        self._page_label.setStyleSheet('font-weight: 600;')
        tl.addWidget(self._page_label)

        self._next_btn = QPushButton('Next ▶')
        self._next_btn.clicked.connect(lambda: self._change_page(1))
        tl.addWidget(self._next_btn)

        layout.addWidget(top_bar)

        # ── Person chips bar ──
        self._person_bar = QWidget()
        self._person_bar.setStyleSheet(
            'background: #191d26; border-bottom: 1px solid #252a36;'
        )
        person_outer = QVBoxLayout(self._person_bar)
        person_outer.setContentsMargins(12, 8, 12, 8)
        person_outer.setSpacing(6)

        # Active person display + searchable person filter
        active_row = QHBoxLayout()
        active_row.addWidget(QLabel('Active person:'))
        self._active_label = QLabel('None')
        self._active_label.setStyleSheet(
            'font-weight: 700; font-size: 14px; color: #a8bbff;'
        )
        active_row.addWidget(self._active_label)

        self._person_filter = QLineEdit()
        self._person_filter.setPlaceholderText('Filter people...')
        self._person_filter.setMaximumWidth(180)
        self._person_filter.setClearButtonEnabled(True)
        self._person_filter.textChanged.connect(self._filter_people_chips)
        active_row.addWidget(self._person_filter)

        active_row.addStretch()

        self._selected_count = QLabel('Selected: 0')
        self._selected_count.setStyleSheet('color: #8890b0;')
        active_row.addWidget(self._selected_count)

        self._draft_count = QLabel('Queued: 0')
        self._draft_count.setStyleSheet('color: #8890b0;')
        active_row.addWidget(self._draft_count)

        person_outer.addLayout(active_row)

        # Chip scroll area with wrapping grid layout so all people are accessible
        self._chip_scroll = QScrollArea()
        self._chip_scroll.setWidgetResizable(True)
        self._chip_scroll.setFixedHeight(145)
        self._chip_scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        self._chip_scroll.setVerticalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded
        )
        self._chip_scroll.setStyleSheet("""
            QScrollArea {
                border: 1px solid #232838;
                border-radius: 8px;
                background: #10131c;
            }
            QScrollBar:vertical {
                background: #141722;
                width: 12px;
                border-radius: 6px;
                margin: 2px 2px 2px 2px;
            }
            QScrollBar::handle:vertical {
                background: #4a547a;
                border-radius: 4px;
                min-height: 24px;
            }
            QScrollBar::handle:vertical:hover {
                background: #6c82ff;
            }
        """)

        self._chip_container = QWidget()
        self._chip_layout = QGridLayout(self._chip_container)
        self._chip_layout.setContentsMargins(4, 4, 4, 4)
        self._chip_layout.setSpacing(6)
        self._chip_scroll.setWidget(self._chip_container)
        person_outer.addWidget(self._chip_scroll)

        # Action buttons
        actions_row = QHBoxLayout()

        self._add_name_input = QLineEdit()
        self._add_name_input.setPlaceholderText('New person name')
        self._add_name_input.setMaximumWidth(200)
        self._add_name_input.returnPressed.connect(self._add_person)
        actions_row.addWidget(self._add_name_input)

        add_btn = QPushButton('Add name')
        add_btn.clicked.connect(self._add_person)
        actions_row.addWidget(add_btn)

        actions_row.addStretch()

        select_all_btn = QPushButton('Select all')
        select_all_btn.clicked.connect(self._select_all)
        actions_row.addWidget(select_all_btn)

        clear_btn = QPushButton('Clear selection')
        clear_btn.clicked.connect(self._clear_selection)
        actions_row.addWidget(clear_btn)

        assign_btn = QPushButton('Assign selected')
        assign_btn.setObjectName('primary')
        assign_btn.clicked.connect(self._assign_selected)
        actions_row.addWidget(assign_btn)

        save_btn = QPushButton('💾 Save all')
        save_btn.setObjectName('success')
        save_btn.clicked.connect(lambda: self._save_all_drafts(False))
        actions_row.addWidget(save_btn)

        save_next_btn = QPushButton('💾 Save & Next ▶')
        save_next_btn.setObjectName('primary')
        save_next_btn.clicked.connect(lambda: self._save_all_drafts(True))
        actions_row.addWidget(save_next_btn)

        undo_btn = QPushButton('↶ Undo')
        undo_btn.clicked.connect(self._undo)
        actions_row.addWidget(undo_btn)

        redo_btn = QPushButton('↷ Redo')
        redo_btn.clicked.connect(self._redo)
        actions_row.addWidget(redo_btn)

        person_outer.addLayout(actions_row)

        layout.addWidget(self._person_bar)

        # ── Stats bar ──
        self._stats_bar = QLabel()
        self._stats_bar.setStyleSheet(
            'background: #161a22; color: #6b7394; font-size: 12px; padding: 6px 16px;'
        )
        layout.addWidget(self._stats_bar)

        # ── Grid area ──
        self._grid_scroll = QScrollArea()
        self._grid_scroll.setWidgetResizable(True)
        self._grid_scroll.setStyleSheet('border: none;')

        self._grid_container = QWidget()
        self._grid_layout = QGridLayout(self._grid_container)
        self._grid_layout.setContentsMargins(12, 12, 12, 12)
        self._grid_layout.setSpacing(8)
        self._grid_scroll.setWidget(self._grid_container)

        layout.addWidget(self._grid_scroll, 1)

        # ── Progress bar (hidden by default) ──
        self._progress = QProgressBar()
        self._progress.setFixedHeight(4)
        self._progress.setTextVisible(False)
        self._progress.hide()
        layout.addWidget(self._progress)

    def _load_people(self):
        """Load all people and create chips in a clean wrapping grid."""
        # Clear existing chips
        while self._chip_layout.count():
            child = self._chip_layout.takeAt(0)
            if child.widget():
                child.widget().deleteLater()

        self._person_chips: Dict[str, PersonChip] = {}

        with get_db(readonly=True) as conn:
            people = conn.execute(
                'SELECT name, color FROM people ORDER BY name COLLATE NOCASE'
            ).fetchall()

        # Calculate columns based on width
        cols = max(4, (self.width() - 40) // 130) if self.width() > 100 else 8

        for idx, (name, color) in enumerate(people):
            if not color:
                color = _person_color(name)
            chip = PersonChip(name, color)
            chip.clicked.connect(lambda checked, n=name: self._select_person(n))
            r, c = divmod(idx, cols)
            self._chip_layout.addWidget(chip, r, c)
            self._person_chips[name] = chip

    def resizeEvent(self, event):
        super().resizeEvent(event)
        # Re-layout chips on window resize if width changed significantly
        if hasattr(self, '_person_chips') and self._person_chips:
            cols = max(4, (self.width() - 40) // 130)
            for idx, (name, chip) in enumerate(self._person_chips.items()):
                r, c = divmod(idx, cols)
                self._chip_layout.addWidget(chip, r, c)

    def _load_drafts(self):
        """Load persistent drafts from database."""
        self._drafts.clear()
        with get_db(readonly=True) as conn:
            for path, name in conn.execute('SELECT path, name FROM sorting_drafts'):
                if path not in self._drafts:
                    self._drafts[path] = set()
                self._drafts[path].add(name)

    def _save_draft_to_db(self):
        """Persist current drafts to the database asynchronously with executemany."""
        import threading as _th
        snap = [(path, name) for path, names in self._drafts.items() for name in names]
        def _bg():
            try:
                with get_db() as conn:
                    conn.execute('DELETE FROM sorting_drafts')
                    if snap:
                        conn.executemany(
                            'INSERT OR IGNORE INTO sorting_drafts(path, name) VALUES(?, ?)',
                            snap,
                        )
            except Exception as exc:
                from PySide6.QtCore import QTimer
                QTimer.singleShot(0, lambda err=str(exc): QMessageBox.warning(
                    self, 'Draft Save Failed', f'Could not persist sorting drafts:\n{err}'
                ))
        if not hasattr(self, '_draft_save_lock'):
            self._draft_save_lock = _th.Lock()

        def _locked_bg():
            with self._draft_save_lock:
                _bg()

        _th.Thread(target=_locked_bg, daemon=True, name='SortingDraftSave').start()

    def refresh(self):
        """Reload the grid with current filter and page."""
        self._load_data()
        self._rebuild_grid()
        self._update_stats()

    def _filter_people_chips(self, text: str):
        """Filter visible person chips dynamically without losing selection."""
        q = text.strip().lower()
        cols = max(4, (self.width() - 40) // 130) if self.width() > 100 else 8
        vis_idx = 0
        for name, chip in self._person_chips.items():
            visible = (not q) or (q in name.lower())
            chip.setVisible(visible)
            if visible:
                r, c = divmod(vis_idx, cols)
                self._chip_layout.addWidget(chip, r, c)
                vis_idx += 1

    def _load_data(self):
        """Load media rows from the database with current filter and rebuild lookups."""
        with get_db(readonly=True) as conn:
            if self._filter_mode == 'pending':
                rows = conn.execute(
                    'SELECT m.path, m.kind, m.date, m.stamp, m.size, m.fav, '
                    'm.hidden, m.duration, m.id '
                    'FROM media m WHERE m.hidden = 0 '
                    'AND NOT EXISTS (SELECT 1 FROM person_media pm WHERE pm.path = m.path) '
                    'ORDER BY m.date DESC '
                    'LIMIT ? OFFSET ?',
                    (self._page_size, self._page * self._page_size)
                ).fetchall()
            elif self._filter_mode == 'sorted':
                rows = conn.execute(
                    'SELECT m.path, m.kind, m.date, m.stamp, m.size, m.fav, '
                    'm.hidden, m.duration, m.id '
                    'FROM media m WHERE m.hidden = 0 '
                    'AND EXISTS (SELECT 1 FROM person_media pm WHERE pm.path = m.path) '
                    'ORDER BY m.date DESC '
                    'LIMIT ? OFFSET ?',
                    (self._page_size, self._page * self._page_size)
                ).fetchall()
            else:
                rows = conn.execute(
                    'SELECT m.path, m.kind, m.date, m.stamp, m.size, m.fav, '
                    'm.hidden, m.duration, m.id '
                    'FROM media m WHERE m.hidden = 0 '
                    'ORDER BY '
                    'CASE WHEN EXISTS (SELECT 1 FROM person_media pm WHERE pm.path = m.path) '
                    'THEN 1 ELSE 0 END, m.date DESC '
                    'LIMIT ? OFFSET ?',
                    (self._page_size, self._page * self._page_size)
                ).fetchall()

        self._generation_id += 1
        self._rows = rows
        self._lookup = {r[0]: i for i, r in enumerate(rows)}
        self._id_to_row = {int(r[8]): i for i, r in enumerate(rows) if len(r) > 8 and r[8] is not None}

    def _rebuild_grid(self):
        """Rebuild the tile grid."""
        # Clear existing tiles
        self._tiles.clear()
        while self._grid_layout.count():
            child = self._grid_layout.takeAt(0)
            if child.widget():
                child.widget().deleteLater()

        if not self._rows:
            empty = QLabel('No media to display')
            empty.setStyleSheet('color: #6b7394; font-size: 16px;')
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self._grid_layout.addWidget(empty, 0, 0)
            return

        cols = max(1, (self._grid_scroll.viewport().width() - 24) // 180)

        for i, row in enumerate(self._rows):
            tile = MediaTile(row, thumb_size=150)
            tile.clicked.connect(self._on_tile_clicked)
            tile.preview_requested.connect(self.preview_requested.emit)
            tile.skip_requested.connect(self._on_tile_skip)
            tile.delete_requested.connect(self._on_tile_delete)

            # Set draft tags if any
            draft_names = self._drafts.get(row[0], set())
            if draft_names:
                tile.set_draft_names(draft_names)

            # Restore selection state
            if row[0] in self._selections:
                tile.set_selected(True)

            # Load thumbnail
            self._load_tile_thumb(tile, row)

            r, c = divmod(i, cols)
            self._grid_layout.addWidget(tile, r, c)
            self._tiles[row[0]] = tile

    def _load_tile_thumb(self, tile: MediaTile, row: tuple):
        """Load thumbnail for a tile asynchronously via unified ThumbnailService."""
        path = row[0]
        kind = row[1]
        stamp = int(row[3] or 0)
        file_size = int(row[4] or 0)
        media_id = int(row[8]) if len(row) > 8 and row[8] is not None else abs(hash(path))
        target_res = select_target_resolution(150, 1.0)

        pix = self._thumb_svc.get_cached_pixmap(media_id, stamp, target_res)
        if pix and not pix.isNull():
            tile.set_thumbnail(pix)
            return

        if self._worker_pool is not None and hasattr(self._worker_pool, 'request_thumbnail'):
            self._worker_pool.request_thumbnail(
                media_id, path, kind, stamp, file_size, target_res, self._generation_id
            )

    def on_thumbnail_ready(
        self,
        media_id: int,
        rel_path: str,
        thumb_path: str,
        target_res: int,
        generation_id: int,
    ):
        """Accept thumbnail ONLY if generation_id and media_id match current state."""
        if generation_id != self._generation_id:
            return
        idx = self._id_to_row.get(media_id)
        if idx is None or idx >= len(self._rows):
            return
        row = self._rows[idx]
        if row[0] != rel_path:
            return
        if thumb_path and rel_path in self._tiles:
            pix = QPixmap(thumb_path)
            if not pix.isNull():
                stamp = int(row[3] or 0)
                self._thumb_svc.put_cached_pixmap(media_id, stamp, target_res, pix)
                self._tiles[rel_path].set_thumbnail(pix)

    def _on_tile_clicked(self, path: str, selected: bool):
        if selected:
            self._selections.add(path)
        else:
            self._selections.discard(path)
        self._update_selection_count()

    def _select_person(self, name: str):
        self._current_person = name
        self._active_label.setText(name)
        color = _person_color(name)
        self._active_label.setStyleSheet(
            f'font-weight: 700; font-size: 15px; color: {color}; padding: 2px 8px; '
            f'border: 1px solid {color}; border-radius: 4px; background: rgba(255,255,255,0.06);'
        )
        # Update chip states
        for n, chip in self._person_chips.items():
            chip.setChecked(n == name)
            chip.update_chip_style()

    def _add_person(self, auto_assign_selected: bool = False):
        """Add a new person name without clearing selections."""
        name = self._add_name_input.text().strip()
        if not name:
            return
        if any(c in name for c in '/\\:*?"<>|'):
            QMessageBox.warning(self, 'Invalid name',
                                'Name contains invalid characters.')
            return

        # Save to database
        color = _person_color(name)
        with get_db() as conn:
            conn.execute(
                'INSERT OR IGNORE INTO people(name, color) VALUES(?, ?)',
                (name, color)
            )

        # Add chip (preserve current selections!)
        if name not in self._person_chips:
            cols = max(4, (self.width() - 40) // 130) if self.width() > 100 else 8
            idx = len(self._person_chips)
            chip = PersonChip(name, color)
            chip.clicked.connect(lambda checked, n=name: self._select_person(n))
            r, c = divmod(idx, cols)
            self._chip_layout.addWidget(chip, r, c)
            self._person_chips[name] = chip

        # Auto-select the new person
        self._select_person(name)
        self._add_name_input.clear()

        # If user explicitly wants auto-assign or answers dialog
        if auto_assign_selected and self._selections:
            self._assign_selected()

        self.status_message.emit(f'Person "{name}" added. Selections preserved.')

    def _assign_selected(self):
        """Assign selected media to the current person as drafts."""
        if not self._current_person:
            QMessageBox.information(self, 'No person',
                                    'Select a person first.')
            return
        if not self._selections:
            QMessageBox.information(self, 'No selection',
                                    'Select photos to assign.')
            return

        # Push undo state & clear redo stack
        self._undo_stack.append(copy.deepcopy(self._drafts))
        self._redo_stack.clear()
        if len(self._undo_stack) > 50:
            self._undo_stack.pop(0)

        # Add drafts
        for path in self._selections:
            if path not in self._drafts:
                self._drafts[path] = set()
            self._drafts[path].add(self._current_person)

        # Save to DB
        self._save_draft_to_db()

        # Update tile visuals
        for path in self._selections:
            if path in self._tiles:
                self._tiles[path].set_draft_names(self._drafts.get(path, set()))

        count = len(self._selections)
        self.status_message.emit(
            f'Assigned {count} items to "{self._current_person}" (draft)'
        )
        self._update_stats()

    def _save_all_drafts(self, advance_page: bool = False):
        """Save all draft assignments: copy files with verification and write to DB."""
        if not self._drafts:
            if advance_page:
                self._change_page(1)
            else:
                QMessageBox.information(self, 'No drafts', 'Nothing to save.')
            return

        if not is_drive_mounted():
            QMessageBox.critical(self, 'Drive disconnected',
                                 'Cannot save: external drive is disconnected.')
            return

        total = sum(len(names) for names in self._drafts.values())
        reply = QMessageBox.question(
            self, 'Save assignments',
            f'Save {total} assignments ({len(self._drafts)} items)?\n'
            'Files will be copied to Face_Sorted folders and verified.',
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        self._progress.setRange(0, total)
        self._progress.setValue(0)
        self._progress.show()

        saved = 0
        errors = []
        drafts_snapshot = copy.deepcopy(self._drafts)

        def do_save():
            nonlocal saved
            # Perform all slow file copy I/O OUTSIDE the database write lock/transaction!
            committed_pairs = []
            for path, names in list(drafts_snapshot.items()):
                for name in list(names):
                    try:
                        if not name or name in ('.', '..') or any(c in name for c in '/\\:*?"<>|'):
                            continue
                        src = SOURCE_DIR / path
                        if not src.is_file():
                            errors.append(f'Missing: {path}')
                            continue
                        dest = copy_to_face_sorted(src, name)
                        if not dest.is_file():
                            raise IOError(f'Destination missing after copy: {dest}')
                        committed_pairs.append((path, name))
                        drafts_snapshot[path].discard(name)
                        if not drafts_snapshot[path]:
                            del drafts_snapshot[path]
                        saved += 1
                    except Exception as e:
                        errors.append(f'{path} → {name}: {e}')

            remaining_rows = [
                (path, name)
                for path, names in drafts_snapshot.items()
                for name in names
            ]
            with get_db() as conn:
                if committed_pairs:
                    conn.executemany(
                        'INSERT OR IGNORE INTO person_media(path, name) VALUES(?, ?)',
                        committed_pairs,
                    )
                conn.execute('DELETE FROM sorting_drafts')
                if remaining_rows:
                    conn.executemany(
                        'INSERT INTO sorting_drafts(path, name) VALUES(?, ?)',
                        remaining_rows,
                    )
            return saved, errors, drafts_snapshot

        if self._worker_pool is not None and hasattr(self._worker_pool, 'run_task'):
            if getattr(self, '_save_in_progress', False):
                return
            self._save_in_progress = True

            def _on_done(tid, res):
                if tid != 'sorting_save':
                    return
                try:
                    self._worker_pool.signals.finished.disconnect(_on_done)
                    self._worker_pool.signals.error.disconnect(_on_err)
                except Exception:
                    pass
                self._save_in_progress = False
                self._progress.hide()
                s_cnt, errs, rem = res
                # Preserve any drafts added while Save all was running
                merged = dict(rem)
                for p_k, names_v in self._drafts.items():
                    if p_k not in merged:
                        merged[p_k] = names_v
                self._drafts = merged
                msg = f'Saved {s_cnt} verified assignments.'
                if errs:
                    msg += f'\n{len(errs)} errors:\n' + '\n'.join(errs[:10])
                QMessageBox.information(self, 'Save complete', msg)
                self._selections.clear()
                if advance_page and self._filter_mode != 'pending':
                    self._page += 1
                self.refresh()

            def _on_err(tid, err):
                if tid != 'sorting_save':
                    return
                try:
                    self._worker_pool.signals.finished.disconnect(_on_done)
                    self._worker_pool.signals.error.disconnect(_on_err)
                except Exception:
                    pass
                self._save_in_progress = False
                self._progress.hide()
                QMessageBox.critical(self, 'Save error', str(err))

            self._worker_pool.signals.finished.connect(_on_done)
            self._worker_pool.signals.error.connect(_on_err)
            self._worker_pool.run_task('sorting_save', do_save)
            return

        try:
            saved, errors, remaining_drafts = do_save()
            self._drafts = remaining_drafts
        except Exception as e:
            self._progress.hide()
            QMessageBox.critical(self, 'Save error', str(e))
            return
        self._progress.hide()

        msg = f'Saved {saved} verified assignments.'
        if errors:
            msg += f'\n{len(errors)} errors:\n' + '\n'.join(errors[:10])
        QMessageBox.information(self, 'Save complete', msg)

        self._selections.clear()
        if advance_page and self._filter_mode != 'pending':
            self._page += 1
        self.refresh()

    def _on_tile_skip(self, path: str):
        """Skip media from current sorting view."""
        self._selections.discard(path)
        if path in self._tiles:
            self._tiles[path].hide()
        self.status_message.emit(f"Skipped {Path(path).name}")

    def _on_tile_delete(self, path: str):
        """Move media to trash."""
        reply = QMessageBox.question(
            self, "Move to Trash",
            f"Move '{Path(path).name}' to Trash?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if reply == QMessageBox.StandardButton.Yes:
            with get_db() as conn:
                conn.execute("UPDATE media SET hidden=1 WHERE path=?", (path,))
            self._selections.discard(path)
            self._drafts.pop(path, None)
            self.refresh()
            self.status_message.emit(f"Moved {Path(path).name} to Trash")

    def _undo(self):
        """Undo last assignment operation."""
        if not self._undo_stack:
            self.status_message.emit('Nothing to undo')
            return
        self._redo_stack.append(copy.deepcopy(self._drafts))
        self._drafts = self._undo_stack.pop()
        self._save_draft_to_db()
        self.refresh()
        self.status_message.emit('Undone last assignment')

    def _redo(self):
        """Redo last undone assignment operation."""
        if not self._redo_stack:
            self.status_message.emit('Nothing to redo')
            return
        self._undo_stack.append(copy.deepcopy(self._drafts))
        self._drafts = self._redo_stack.pop()
        self._save_draft_to_db()
        self.refresh()
        self.status_message.emit('Redone assignment')

    def _select_all(self):
        """Select all tiles on current page."""
        for path, tile in self._tiles.items():
            tile.set_selected(True)
            self._selections.add(path)
        self._update_selection_count()

    def _clear_selection(self):
        """Clear all selections."""
        for tile in self._tiles.values():
            tile.set_selected(False)
        self._selections.clear()
        self._update_selection_count()

    def _set_filter(self, mode: str):
        self._filter_mode = mode
        self._page = 0
        self._filter_all_btn.setChecked(mode == 'all')
        self._filter_pending_btn.setChecked(mode == 'pending')
        self._filter_sorted_btn.setChecked(mode == 'sorted')
        self.refresh()

    def _change_page(self, delta: int):
        new_page = self._page + delta
        if new_page < 0:
            return
        self._page = new_page
        self.refresh()

    def _on_page_size_changed(self, size: int):
        self._page_size = size
        self._page = 0
        self.refresh()

    def _update_selection_count(self):
        self._selected_count.setText(f'Selected: {len(self._selections)}')
        total_drafts = sum(len(n) for n in self._drafts.values())
        self._draft_count.setText(f'Queued: {total_drafts}')

    def _update_stats(self):
        """Update the stats bar."""
        with get_db(readonly=True) as conn:
            total = conn.execute('SELECT COUNT(*) FROM media WHERE hidden=0').fetchone()[0]
            sorted_count = conn.execute(
                'SELECT COUNT(DISTINCT pm.path) FROM person_media pm '
                'JOIN media m ON m.path = pm.path WHERE m.hidden = 0'
            ).fetchone()[0]
            draft_count = conn.execute(
                'SELECT COUNT(DISTINCT path) FROM sorting_drafts'
            ).fetchone()[0]

        pending = max(0, total - sorted_count)
        if self._filter_mode == 'pending':
            filtered_total = pending
        elif self._filter_mode == 'sorted':
            filtered_total = sorted_count
        elif self._filter_mode == 'drafts':
            filtered_total = draft_count
        else:
            filtered_total = total
        total_pages = max(1, (filtered_total + self._page_size - 1) // self._page_size)
        if self._page >= total_pages:
            self._page = max(0, total_pages - 1)

        self._page_label.setText(f'Page {self._page + 1} / {total_pages}')
        self._stats_bar.setText(
            f'Total: {total:,}  ·  Pending: {pending:,}  ·  '
            f'Sorted: {sorted_count:,}  ·  Drafts: {draft_count:,}  ·  '
            f'Showing {len(self._rows)} items'
        )
        self._update_selection_count()
