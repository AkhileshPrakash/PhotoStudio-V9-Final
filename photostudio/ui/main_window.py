"""Main application window — integrates all modules."""
import os
import sys
import shutil
import subprocess
import uuid
from pathlib import Path
from typing import Optional, List

from PySide6.QtCore import (
    Qt, QSize, QTimer, QUrl, Signal,
)
from PySide6.QtGui import (
    QPixmap, QPixmapCache, QColor, QDesktopServices, QIcon,
    QAction, QKeySequence,
)
from PySide6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QLineEdit, QComboBox, QListView, QMenu,
    QMessageBox, QInputDialog, QSplitter, QStackedWidget,
    QStatusBar, QApplication, QAbstractItemView, QSizePolicy,
    QProgressBar, QSpinBox, QSlider, QFileDialog, QGroupBox,
    QFormLayout, QCheckBox,
)

from ..core.config import (
    SOURCE_DIR, EDITED_DIR, DRIVE_ROOT, FACE_SORTED_DIR,
    Settings, ensure_dirs, is_drive_mounted, APP_DIR,
    BUILD_VERSION, get_git_commit,
)
from ..core.database import (
    get_db, init_db, import_legacy_data, backup_db,
)
from ..core.media import (
    scan_media, create_editable_copy, get_video_duration_str,
)
from ..core.workers import WorkerPool
from .widgets.gallery_model import GalleryModel, COL_PATH, COL_KIND, COL_STAMP, COL_DATE, COL_EXTRA
from .widgets.gallery_delegate import GalleryItemDelegate
from .widgets.sidebar import Sidebar
from .dialogs.viewer import MediaViewer
from .dialogs.editor import QuickEditor
from .theme import get_theme


class MainWindow(QMainWindow):
    """PhotoStudio main application window."""

    def __init__(self):
        super().__init__()

        self._settings = Settings.load()
        self._current_view = 'Home'
        self._active_person_gallery: Optional[str] = None
        self._nav_history: List[dict] = []
        self._nav_idx: int = -1
        self._restoring_nav: bool = False
        self._remove_undo_stack: List[list] = []
        self._remove_in_progress = False
        self._open_windows: set = set()
        self._active_person_scan_dlg = None
        self._search_timer = QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.setInterval(300)  # 300ms debounce
        self._search_timer.timeout.connect(self._do_refresh)

        # Worker pool
        self._workers = WorkerPool(
            thumb_threads=self._settings.thumbnail_workers,
            task_threads=2
        )
        self._workers.signals.thumbnail_ready.connect(self._on_thumbnail_ready)
        self._workers.signals.finished.connect(self._on_task_finished)
        self._workers.signals.error.connect(self._on_task_error)

        # Pixmap cache
        QPixmapCache.setCacheLimit(self._settings.pixmap_cache_mb * 1024)

        self._setup_ui()
        self._setup_shortcuts()
        self._push_nav_state()

        # Start independent UI Event-Loop Watchdog (50ms heartbeat)
        from ..services.diagnostics_service import get_ui_watchdog
        from ..services.bulk_operation_service import recover_interrupted_operations
        try:
            recover_interrupted_operations()
        except Exception:
            pass
        self._watchdog = get_ui_watchdog()
        self._watchdog.start()
        self._watchdog_timer = QTimer(self)
        self._watchdog_timer.timeout.connect(lambda: self._watchdog.ping_from_ui(50.0))
        self._watchdog_timer.start(50)

        # Initial load
        QTimer.singleShot(100, self._initial_load)

    def _setup_ui(self):
        self.setWindowTitle('PhotoStudio')
        self.resize(self._settings.window_width, self._settings.window_height)
        self.setMinimumSize(800, 500)

        # Central widget
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QHBoxLayout(central)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # Sidebar
        self._sidebar = Sidebar()
        self._sidebar.navigation_changed.connect(self._navigate)
        main_layout.addWidget(self._sidebar)

        # Content area
        content = QWidget()
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(0)

        # ── Top bar ──
        topbar = QWidget()
        topbar.setObjectName('topbar')
        topbar.setFixedHeight(60)
        tl = QHBoxLayout(topbar)
        tl.setContentsMargins(16, 10, 16, 10)
        tl.setSpacing(6)

        from .widgets.svg_icons import create_vector_icon
        from .theme import get_theme_tokens
        toks = get_theme_tokens(self._settings.theme)

        self._back_btn = QPushButton()
        self._back_btn.setToolTip('Back (Alt+Left)')
        self._back_btn.setFixedSize(32, 32)
        self._back_btn.setIcon(create_vector_icon('arrow_left', toks['text'], 18))
        self._back_btn.setIconSize(QSize(18, 18))
        self._back_btn.setStyleSheet("padding: 2px;")
        self._back_btn.setEnabled(False)
        self._back_btn.clicked.connect(self._nav_back)
        tl.addWidget(self._back_btn)

        self._fwd_btn = QPushButton()
        self._fwd_btn.setToolTip('Forward (Alt+Right)')
        self._fwd_btn.setFixedSize(32, 32)
        self._fwd_btn.setIcon(create_vector_icon('arrow_right', toks['text'], 18))
        self._fwd_btn.setIconSize(QSize(18, 18))
        self._fwd_btn.setStyleSheet("padding: 2px;")
        self._fwd_btn.setEnabled(False)
        self._fwd_btn.clicked.connect(self._nav_forward)
        tl.addWidget(self._fwd_btn)

        # Section heading
        self._heading = QLabel('Home')
        self._heading.setObjectName('heading')
        self._heading.setStyleSheet('min-width: 110px;')
        tl.addWidget(self._heading)

        # Navigation time scope: All, Years, Months, Days
        self._time_scope = 'all'
        self._scope_all_btn = QPushButton('All')
        self._scope_years_btn = QPushButton('Years')
        self._scope_months_btn = QPushButton('Months')
        self._scope_days_btn = QPushButton('Days')

        for b, scope in [(self._scope_all_btn, 'all'),
                         (self._scope_years_btn, 'years'),
                         (self._scope_months_btn, 'months'),
                         (self._scope_days_btn, 'days')]:
            b.setCheckable(True)
            b.setChecked(scope == 'all')
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _, s=scope: self._set_time_scope(s))
            tl.addWidget(b)

        tl.addSpacing(12)

        # Search
        self._search = QLineEdit()
        self._search.setPlaceholderText('🔍  Search library…')
        self._search.setMaximumWidth(300)
        self._search.textChanged.connect(self._on_search_text)
        tl.addWidget(self._search)

        self._theme_btn = QPushButton('🌓 Theme')
        self._theme_btn.setToolTip('Toggle Light/Dark Theme')
        self._theme_btn.clicked.connect(self._toggle_theme)
        tl.addWidget(self._theme_btn)

        # Scan button
        self._scan_btn = QPushButton('↻ Scan')
        self._scan_btn.setToolTip('Scan library for new files')
        self._scan_btn.clicked.connect(self._scan_library)
        tl.addWidget(self._scan_btn)

        content_layout.addWidget(topbar)

        # ── Breadcrumb bar ──
        self._breadcrumb_bar = QWidget()
        self._breadcrumb_bar.setFixedHeight(28)
        self._breadcrumb_bar.setStyleSheet('background: #1D1F19; border-bottom: 1px solid #3A3C31;')
        self._breadcrumb_layout = QHBoxLayout(self._breadcrumb_bar)
        self._breadcrumb_layout.setContentsMargins(20, 2, 20, 2)
        self._breadcrumb_layout.setSpacing(4)
        content_layout.addWidget(self._breadcrumb_bar)

        # ── Toolbar area (context-dependent) ──
        self._toolbar = QWidget()
        self._toolbar.setFixedHeight(48)
        self._toolbar_layout = QHBoxLayout(self._toolbar)
        self._toolbar_layout.setContentsMargins(20, 4, 20, 4)
        self._toolbar.hide()
        content_layout.addWidget(self._toolbar)

        # ── Info bar ──
        self._info_bar = QLabel()
        self._info_bar.setStyleSheet(
            'padding: 4px 20px; color: #6b7394; font-size: 12px;'
        )
        content_layout.addWidget(self._info_bar)

        # ── Stacked content ──
        self._stack = QStackedWidget()
        content_layout.addWidget(self._stack, 1)

        # Gallery view (used by most views)
        self._gallery_view = QListView()
        self._gallery_view.setViewMode(QListView.ViewMode.IconMode)
        self._gallery_view.setResizeMode(QListView.ResizeMode.Adjust)
        self._gallery_view.setLayoutMode(QListView.LayoutMode.Batched)
        self._gallery_view.setBatchSize(80)
        self._gallery_view.setUniformItemSizes(True)
        self._gallery_view.setSpacing(4)
        t_size = self._settings.thumbnail_size
        self._gallery_view.setIconSize(QSize(t_size, t_size))
        self._gallery_view.setGridSize(QSize(t_size + 8, t_size + 8))
        self._gallery_view.setSelectionMode(
            QAbstractItemView.SelectionMode.ExtendedSelection
        )
        self._gallery_view.setContextMenuPolicy(
            Qt.ContextMenuPolicy.CustomContextMenu
        )
        self._gallery_view.customContextMenuRequested.connect(self._on_context_menu)
        self._gallery_view.doubleClicked.connect(self._on_double_click)

        # Gallery model
        self._model = GalleryModel()
        self._placeholder = QPixmap(t_size, t_size)
        self._placeholder.fill(QColor('#181c26'))
        self._model.set_placeholder(self._placeholder)
        self._model.set_dpr(self.devicePixelRatioF())
        self._model.thumb_size = t_size
        self._model.thumbnail_needed.connect(self._request_thumbnail)
        self._gallery_view.setModel(self._model)
        self._gallery_delegate = GalleryItemDelegate(self._gallery_view)
        self._gallery_delegate.set_display_mode(self._settings.display_mode)
        self._gallery_view.setItemDelegate(self._gallery_delegate)
        self._gallery_view.viewport().installEventFilter(self)

        self._stack.addWidget(self._gallery_view)
        self._lazy_views: dict = {}

        # Placeholder views for Settings, Help, etc.
        self._info_view = QLabel()
        self._info_view.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._info_view.setWordWrap(True)
        self._info_view.setStyleSheet('font-size: 16px; color: #BDB76B; padding: 40px;')
        self._stack.addWidget(self._info_view)

        main_layout.addWidget(content, 1)

        # ── Status bar ──
        status = QStatusBar()
        self.setStatusBar(status)

        # ── Progress bar in status bar ──
        self._progress = QProgressBar()
        self._progress.setFixedWidth(200)
        self._progress.setFixedHeight(4)
        self._progress.setTextVisible(False)
        self._progress.hide()
        status.addPermanentWidget(self._progress)

    def _setup_shortcuts(self):
        shortcuts = [
            (QKeySequence('Ctrl+F'), lambda: self._search.setFocus()),
            (QKeySequence('Ctrl+A'), self._select_all),
            (QKeySequence('F5'), self._do_refresh),
            (QKeySequence('Ctrl+R'), self._scan_library),
            (QKeySequence('Ctrl+Z'), self._undo_person_removal),
            (QKeySequence('Alt+Left'), self._nav_back),
            (QKeySequence('Alt+Right'), self._nav_forward),
            (QKeySequence('Delete'), self._trash_selected),
        ]
        for seq, fn in shortcuts:
            action = QAction(self)
            action.setShortcut(seq)
            action.triggered.connect(fn)
            self.addAction(action)

    def _initial_load(self):
        """Initial loading after window is shown."""
        if not is_drive_mounted():
            QMessageBox.critical(
                self, 'Drive not found',
                f'External drive not mounted at:\n{DRIVE_ROOT}\n\n'
                'Please connect your drive and restart.'
            )
            return

        try:
            ensure_dirs()
            init_db()
        except Exception as e:
            QMessageBox.critical(self, 'Initialization error', str(e))
            return

        # Check if DB is empty
        try:
            with get_db(readonly=True) as conn:
                count = conn.execute('SELECT COUNT(*) FROM media').fetchone()[0]
        except Exception:
            count = 0

        if count == 0:
            self.statusBar().showMessage('First run — scanning library…')
            self._scan_library()
        else:
            self._do_refresh()
            self.statusBar().showMessage(f'Library loaded: {count:,} items')

        QTimer.singleShot(350, self._start_background_services)

    def _start_background_services(self):
        """Start distributed controller & optional Online Task Manager in background without blocking UI."""
        import threading

        def _bg():
            try:
                from ..services.controller_server import acquire_controller_lock, get_controller_server
                if not acquire_controller_lock():
                    # Another authoritative controller (e.g. systemd --controller-only) is already active
                    return
                get_controller_server().start()
            except Exception:
                pass
            try:
                from ..services.controller_server import get_controller_server
                from ..services.online_task_server import get_online_task_server, has_online_tm_password
                s = Settings.load()
                if get_controller_server().is_running() and s.online_tm_enabled and has_online_tm_password():
                    get_online_task_server().start()
            except Exception:
                pass

        threading.Thread(target=_bg, daemon=True, name="bg-services-init").start()

    def _set_time_scope(self, scope: str):
        """Set navigation scope: All, Years, Months, or Days."""
        self._time_scope = scope
        self._scope_all_btn.setChecked(scope == 'all')
        self._scope_years_btn.setChecked(scope == 'years')
        self._scope_months_btn.setChecked(scope == 'months')
        self._scope_days_btn.setChecked(scope == 'days')

        if hasattr(self, '_date_breadcrumb'):
            self._date_breadcrumb.setText('' if scope == 'all' else f'View: {scope.capitalize()}')

        # Adjust default size for scope
        if scope == 'years':
            self._on_thumb_size_changed(140)
            if hasattr(self, '_size_slider'): self._size_slider.setValue(140)
        elif scope == 'months':
            self._on_thumb_size_changed(180)
            if hasattr(self, '_size_slider'): self._size_slider.setValue(180)
        elif scope == 'days':
            self._on_thumb_size_changed(220)
            if hasattr(self, '_size_slider'): self._size_slider.setValue(220)
        else:
            self._on_thumb_size_changed(200)
            if hasattr(self, '_size_slider'): self._size_slider.setValue(200)

        self._do_refresh()

    def _select_date_group(self, date_prefix: str):
        """Drill down when clicking a year, month or day group."""
        if len(date_prefix) == 4:  # clicked year -> show months of that year
            self._search.setText(date_prefix)
            self._set_time_scope('months')
        elif len(date_prefix) == 7:  # clicked month -> show days of that month
            self._search.setText(date_prefix)
            self._set_time_scope('days')
        else:
            self._search.setText(date_prefix)
            self._set_time_scope('all')

    def _toggle_theme(self):
        cur = str(self._settings.theme or 'golden_dark').lower()
        nxt = 'golden_light' if cur in ('dark', 'golden_dark', 'midnight', 'slate') else ('system' if cur in ('light', 'golden_light') else 'golden_dark')
        self.apply_theme(nxt)

    def apply_theme(self, new_theme: str):
        from .design_system import get_palette
        from .widgets.svg_icons import create_vector_icon
        self._settings.theme = new_theme
        self._settings.save()
        toks = get_palette(new_theme)
        app = QApplication.instance()
        if app:
            app.setStyleSheet(get_theme(new_theme))
        if hasattr(self, '_sidebar'):
            self._sidebar.apply_theme_icons(toks['text_secondary'], toks['accent'])
        if hasattr(self, '_back_btn'):
            self._back_btn.setIcon(create_vector_icon('arrow_left', toks['text_primary'], 18))
            self._fwd_btn.setIcon(create_vector_icon('arrow_right', toks['text_primary'], 18))
        if hasattr(self, '_breadcrumb_bar'):
            self._breadcrumb_bar.setStyleSheet(
                f"background: {toks['bg_sidebar']}; border-bottom: 1px solid {toks['border']};"
            )
        self.statusBar().showMessage(f'Switched to {new_theme.replace("_", " ").title()} theme', 3000)

    def _set_gallery_controls_visible(self, visible: bool):
        for w in (
            self._scope_all_btn, self._scope_years_btn,
            self._scope_months_btn, self._scope_days_btn,
            self._search, self._scan_btn, self._info_bar,
        ):
            w.setVisible(visible)

    def _update_management_status_bar(self, section: str):
        self.statusBar().showMessage(section)
        import threading

        def _bg():
            try:
                from ..services.controller_server import get_authoritative_controller_status
                st = get_authoritative_controller_status()
                ctrl_txt = f"Controller: Running ({st.get('mode')}, port {st.get('port')})" if st.get('running') else "Controller: Stopped"
                otm_txt = f"Online TM: Running (:{st.get('online_tm_port')})" if st.get('online_tm_running') else "Online TM: Stopped"
                msg = f"{section}  ·  {ctrl_txt}  ·  {otm_txt}"
                QTimer.singleShot(0, lambda m=msg: self.statusBar().showMessage(m))
            except Exception:
                pass

        threading.Thread(target=_bg, daemon=True).start()

    # ── Lazy view properties (keep startup fast) ──────────────────────

    @property
    def _sorting_view(self):
        v = self._lazy_views.get('sorting')
        if v is None:
            from .views.sorting_view import SortingWorkspace
            v = SortingWorkspace(self._workers)
            v.status_message.connect(lambda msg: self.statusBar().showMessage(msg, 5000))
            v.preview_requested.connect(self._open_photo_by_path)
            self._stack.addWidget(v)
            self._lazy_views['sorting'] = v
        return v

    @property
    def _ai_face_view(self):
        v = self._lazy_views.get('ai_face')
        if v is None:
            from .views.ai_face_view import AIFaceWorkspaceView
            v = AIFaceWorkspaceView(self._workers)
            v.status_message.connect(lambda msg: self.statusBar().showMessage(msg, 5000))
            v.open_media_viewer.connect(self._open_photo_by_path)
            self._stack.addWidget(v)
            self._lazy_views['ai_face'] = v
        return v

    @property
    def _people_view(self):
        v = self._lazy_views.get('people')
        if v is None:
            from .views.people_workspace_view import PeopleWorkspaceView
            v = PeopleWorkspaceView()
            v.status_message.connect(lambda msg: self.statusBar().showMessage(msg, 5000))
            v.view_person_gallery.connect(self._drilldown_person_gallery)
            v.launch_person_ai_scan.connect(self._launch_person_ai_scan)
            v.review_person_pending.connect(self._open_person_pending_review)
            self._stack.addWidget(v)
            self._lazy_views['people'] = v
        return v

    @property
    def _task_manager_view(self):
        v = self._lazy_views.get('task_manager')
        if v is None:
            from .views.task_manager_view import TaskManagerView
            v = TaskManagerView()
            v.status_message.connect(lambda msg: self.statusBar().showMessage(msg, 5000))
            v.open_person_gallery.connect(self._drilldown_person_gallery)
            v.open_active_scan.connect(self._launch_person_ai_scan)
            v.open_pending_review.connect(self._open_person_pending_review)
            v.open_online_tm.connect(lambda: self._navigate('Online Task Manager'))
            self._stack.addWidget(v)
            self._lazy_views['task_manager'] = v
        return v

    @property
    def _online_tm_view(self):
        v = self._lazy_views.get('online_tm')
        if v is None:
            from .views.online_task_manager_view import OnlineTaskManagerView
            v = OnlineTaskManagerView()
            self._stack.addWidget(v)
            self._lazy_views['online_tm'] = v
        return v

    @property
    def _connected_devices_view(self):
        v = self._lazy_views.get('connected_devices')
        if v is None:
            from .views.connected_devices_view import ConnectedDevicesView
            v = ConnectedDevicesView()
            v.status_message.connect(lambda msg: self.statusBar().showMessage(msg, 5000))
            self._stack.addWidget(v)
            self._lazy_views['connected_devices'] = v
        return v

    @property
    def _mobile_devices_view(self):
        v = self._lazy_views.get('mobile_devices')
        if v is None:
            from .views.mobile_devices_view import MobileDevicesView
            v = MobileDevicesView()
            self._stack.addWidget(v)
            self._lazy_views['mobile_devices'] = v
        return v

    @property
    def _media_health_view(self):
        v = self._lazy_views.get('media_health')
        if v is None:
            from .views.media_health_view import MediaHealthView
            v = MediaHealthView()
            v.status_message.connect(lambda msg: self.statusBar().showMessage(msg, 5000))
            v.open_media_viewer.connect(self._open_photo_by_path)
            self._stack.addWidget(v)
            self._lazy_views['media_health'] = v
        return v

    @property
    def _storage_view(self):
        v = self._lazy_views.get('storage')
        if v is None:
            from .views.storage_view import StorageView
            v = StorageView()
            v.status_message.connect(lambda msg: self.statusBar().showMessage(msg, 5000))
            self._stack.addWidget(v)
            self._lazy_views['storage'] = v
        return v

    @property
    def _private_album_view(self):
        v = self._lazy_views.get('private_album')
        if v is None:
            from .views.private_album_view import PrivateAlbumView
            v = PrivateAlbumView()
            v.status_message.connect(lambda msg: self.statusBar().showMessage(msg, 5000))
            self._stack.addWidget(v)
            self._lazy_views['private_album'] = v
        return v

    # ── Navigation ───────────────────────────────────────────────

    def _capture_nav_state(self) -> dict:
        sel_paths = []
        if hasattr(self, '_gallery_view') and self._gallery_view.selectionModel():
            sel_paths = [
                r[COL_PATH] for r in self._get_selected_rows()
            ]
        return {
            'section': self._current_view,
            'person_gallery': self._active_person_gallery,
            'search': self._search.text() if hasattr(self, '_search') else '',
            'time_scope': getattr(self, '_time_scope', 'all'),
            'scroll': self._gallery_view.verticalScrollBar().value() if hasattr(self, '_gallery_view') else 0,
            'columns': self._settings.grid_columns,
            'thumb_size': self._settings.thumbnail_size,
            'selected_paths': sel_paths,
        }

    def _push_nav_state(self):
        if self._restoring_nav:
            return
        st = self._capture_nav_state()
        if 0 <= self._nav_idx < len(self._nav_history):
            cur = self._nav_history[self._nav_idx]
            if cur['section'] == st['section'] and cur['person_gallery'] == st['person_gallery'] and cur['search'] == st['search']:
                self._nav_history[self._nav_idx] = st
                self._update_nav_controls()
                return
        self._nav_history = self._nav_history[:self._nav_idx + 1]
        self._nav_history.append(st)
        if len(self._nav_history) > 50:
            self._nav_history.pop(0)
        self._nav_idx = len(self._nav_history) - 1
        self._update_nav_controls()

    def _update_nav_controls(self):
        if hasattr(self, '_back_btn'):
            self._back_btn.setEnabled(self._nav_idx > 0)
        if hasattr(self, '_fwd_btn'):
            self._fwd_btn.setEnabled(0 <= self._nav_idx < len(self._nav_history) - 1)
        self._update_breadcrumbs()

    def _update_breadcrumbs(self):
        if not hasattr(self, '_breadcrumb_layout'):
            return
        while self._breadcrumb_layout.count():
            w = self._breadcrumb_layout.takeAt(0).widget()
            if w:
                w.setParent(None)
                w.deleteLater()

        crumbs = [('Home', lambda: self._navigate('Home'))]
        if self._active_person_gallery:
            crumbs.append(('People', lambda: self._navigate('People')))
            pname = self._active_person_gallery
            crumbs.append((pname, lambda n=pname: self._drilldown_person_gallery(n)))
        elif self._current_view != 'Home':
            sec = self._current_view
            crumbs.append((sec, lambda s=sec: self._navigate(s)))

        for i, (label, cb) in enumerate(crumbs):
            if i > 0:
                sep = QLabel('›')
                sep.setStyleSheet('color: #5b6482; font-size: 12px;')
                self._breadcrumb_layout.addWidget(sep)
            btn = QPushButton(label)
            is_last = (i == len(crumbs) - 1)
            btn.setFlat(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setStyleSheet(
                f"QPushButton {{ border: none; background: transparent; padding: 1px 4px; font-size: 12px; "
                f"color: {'#e2e8f0' if is_last else '#7c93ff'}; font-weight: {'bold' if is_last else 'normal'}; }}"
                "QPushButton:hover { text-decoration: underline; }"
            )
            btn.clicked.connect(cb)
            self._breadcrumb_layout.addWidget(btn)
        self._breadcrumb_layout.addStretch()

    def _nav_back(self):
        if self._nav_idx <= 0:
            return
        # Save current scroll position before leaving
        if 0 <= self._nav_idx < len(self._nav_history):
            self._nav_history[self._nav_idx]['scroll'] = (
                self._gallery_view.verticalScrollBar().value() if hasattr(self, '_gallery_view') else 0
            )
        self._nav_idx -= 1
        self._restore_nav_state(self._nav_history[self._nav_idx])

    def _nav_forward(self):
        if self._nav_idx >= len(self._nav_history) - 1:
            return
        if 0 <= self._nav_idx < len(self._nav_history):
            self._nav_history[self._nav_idx]['scroll'] = (
                self._gallery_view.verticalScrollBar().value() if hasattr(self, '_gallery_view') else 0
            )
        self._nav_idx += 1
        self._restore_nav_state(self._nav_history[self._nav_idx])

    def _restore_nav_state(self, st: dict):
        self._restoring_nav = True
        try:
            self._settings.grid_columns = st.get('columns', self._settings.grid_columns)
            self._settings.thumbnail_size = st.get('thumb_size', self._settings.thumbnail_size)
            if st.get('person_gallery'):
                if st.get('search'):
                    self._search.blockSignals(True)
                    self._search.setText(st['search'])
                    self._search.blockSignals(False)
                self._drilldown_person_gallery(st['person_gallery'])
            else:
                self._navigate(st['section'])
                if st.get('search'):
                    self._search.blockSignals(True)
                    self._search.setText(st['search'])
                    self._search.blockSignals(False)
                    self._do_refresh()
            if hasattr(self, '_gallery_view'):
                self._gallery_view.verticalScrollBar().setValue(st.get('scroll', 0))
            if hasattr(self, '_sidebar'):
                self._sidebar.select_section(st['section'])
        finally:
            self._restoring_nav = False
            self._update_nav_controls()

    def _navigate(self, section: str):
        # Save scroll on current state before leaving
        if not self._restoring_nav and 0 <= self._nav_idx < len(self._nav_history):
            self._nav_history[self._nav_idx]['scroll'] = (
                self._gallery_view.verticalScrollBar().value() if hasattr(self, '_gallery_view') else 0
            )
        self._current_view = section
        self._active_person_gallery = None
        self._heading.setText(section)
        self._workers.bump_generation()

        # Reset search field and search timer when switching sidebar sections
        self._search_timer.stop()
        self._search.blockSignals(True)
        self._search.clear()
        self._search.blockSignals(False)

        # Clear toolbar
        while self._toolbar_layout.count():
            child = self._toolbar_layout.takeAt(0)
            w = child.widget()
            if w:
                w.setParent(None)
                w.deleteLater()

        is_gallery = section in ('Home', 'Photos', 'Videos', 'Albums', 'Favourites', 'Folders', 'Trash')
        self._set_gallery_controls_visible(is_gallery)
        if not is_gallery:
            self._update_management_status_bar(section)

        # Show appropriate view
        if section == 'Online Task Manager':
            self._stack.setCurrentWidget(self._online_tm_view)
            self._toolbar.hide()
            self._online_tm_view.refresh()
            self._push_nav_state()
            return

        if section == 'Sorting':
            self._stack.setCurrentWidget(self._sorting_view)
            self._toolbar.hide()
            self._sorting_view.refresh()
            self._push_nav_state()
            return

        if section == 'AI Face':
            self._stack.setCurrentWidget(self._ai_face_view)
            self._toolbar.hide()
            self._ai_face_view.refresh()
            self._push_nav_state()
            return

        if section == 'People':
            self._stack.setCurrentWidget(self._people_view)
            self._toolbar.hide()
            self._people_view.ensure_loaded()
            self._push_nav_state()
            return

        if section == 'Task Manager':
            self._stack.setCurrentWidget(self._task_manager_view)
            self._toolbar.hide()
            self._task_manager_view.refresh()
            self._push_nav_state()
            return

        if section == 'Connected Devices':
            self._stack.setCurrentWidget(self._connected_devices_view)
            self._toolbar.hide()
            self._connected_devices_view.refresh()
            self._push_nav_state()
            return

        if section == 'Mobile Devices':
            self._stack.setCurrentWidget(self._mobile_devices_view)
            self._toolbar.hide()
            self._mobile_devices_view.refresh()
            self._push_nav_state()
            return

        if section == 'Media Health':
            self._stack.setCurrentWidget(self._media_health_view)
            self._toolbar.hide()
            self._media_health_view.refresh()
            self._push_nav_state()
            return

        if section == 'Storage':
            self._stack.setCurrentWidget(self._storage_view)
            self._toolbar.hide()
            self._storage_view.refresh()
            self._push_nav_state()
            return

        if section == 'Private Album':
            self._stack.setCurrentWidget(self._private_album_view)
            self._toolbar.hide()
            self._private_album_view.refresh()
            self._push_nav_state()
            return

        if section in ('Settings', 'Help'):
            self._stack.setCurrentWidget(self._info_view)
            self._toolbar.hide()
            self._show_info_view(section)
            self._push_nav_state()
            return

        # Gallery-based views
        self._stack.setCurrentWidget(self._gallery_view)
        self._setup_toolbar(section)
        self._do_refresh()
        self._push_nav_state()

    def _setup_toolbar(self, section: str):
        """Setup context-dependent toolbar buttons."""
        self._toolbar.show()

        if section in ('People', 'Albums'):
            kind = 'person' if section == 'People' else 'album'
            self._filter_combo = QComboBox()
            self._filter_combo.addItem('All')
            with get_db(readonly=True) as conn:
                if kind == 'person':
                    names = [r[0] for r in conn.execute(
                        'SELECT name FROM people ORDER BY name COLLATE NOCASE'
                    )]
                else:
                    names = [r[0] for r in conn.execute(
                        'SELECT name FROM albums ORDER BY name'
                    )]
            self._filter_combo.addItems(names)
            self._filter_combo.currentTextChanged.connect(lambda: self._do_refresh())
            self._toolbar_layout.addWidget(self._filter_combo)

            new_btn = QPushButton('+ New')
            new_btn.clicked.connect(
                lambda: self._new_album() if section == 'Albums'
                else self._new_person()
            )
            self._toolbar_layout.addWidget(new_btn)

            assign_btn = QPushButton('Assign selected')
            assign_btn.clicked.connect(
                lambda: self._assign_selected(kind)
            )
            self._toolbar_layout.addWidget(assign_btn)

        elif section == 'Folders':
            self._filter_combo = QComboBox()
            self._filter_combo.addItem('All')
            with get_db(readonly=True) as conn:
                folders = sorted({
                    str(Path(r[0]).parent) for r in
                    conn.execute('SELECT path FROM media WHERE hidden=0')
                })
            self._filter_combo.addItems(folders)
            self._filter_combo.currentTextChanged.connect(lambda: self._do_refresh())
            self._toolbar_layout.addWidget(self._filter_combo)

        elif section == 'Duplicates':
            find_btn = QPushButton('🔍 Find exact duplicates')
            find_btn.clicked.connect(self._find_duplicates)
            self._toolbar_layout.addWidget(find_btn)

        elif section == 'AI Face':
            detect_btn = QPushButton('🧠 Detect faces in selected')
            detect_btn.clicked.connect(self._detect_faces)
            self._toolbar_layout.addWidget(detect_btn)

        elif section == 'Trash':
            restore_btn = QPushButton('↩ Restore selected')
            restore_btn.clicked.connect(self._restore_selected)
            self._toolbar_layout.addWidget(restore_btn)

        elif section == 'Editor':
            edit_btn = QPushButton('✏ Quick edit selected')
            edit_btn.clicked.connect(self._quick_edit_selected)
            self._toolbar_layout.addWidget(edit_btn)

            craft_btn = QPushButton('🎨 Edit in PhotoCraft')
            craft_btn.clicked.connect(self._photocraft_selected)
            self._toolbar_layout.addWidget(craft_btn)

        self._toolbar_layout.addStretch()

        # Columns selector
        col_label = QLabel('Columns:')
        self._toolbar_layout.addWidget(col_label)
        self._cols_combo = QComboBox()
        self._cols_combo.addItem('Auto', 0)
        for c in (2, 3, 4, 5, 6, 7, 8, 10, 12):
            self._cols_combo.addItem(str(c), c)
        idx = self._cols_combo.findData(self._settings.grid_columns)
        if idx >= 0:
            self._cols_combo.setCurrentIndex(idx)
        self._cols_combo.currentIndexChanged.connect(self._on_columns_changed)
        self._toolbar_layout.addWidget(self._cols_combo)

        # Fit / Fill toggle
        self._fit_fill_btn = QPushButton(
            'Fit' if self._settings.display_mode == 'fit' else 'Fill'
        )
        self._fit_fill_btn.setToolTip('Toggle between Fill (crop) and Fit (preserve full image)')
        self._fit_fill_btn.clicked.connect(self._toggle_display_mode)
        self._toolbar_layout.addWidget(self._fit_fill_btn)

        # Thumbnail size slider
        size_label = QLabel('Size:')
        self._toolbar_layout.addWidget(size_label)
        self._size_slider = QSlider(Qt.Orientation.Horizontal)
        self._size_slider.setRange(90, 420)
        self._size_slider.setValue(self._settings.thumbnail_size)
        self._size_slider.setFixedWidth(120)
        self._size_slider.valueChanged.connect(self._on_thumb_size_changed)
        self._toolbar_layout.addWidget(self._size_slider)

    # ── Data loading ─────────────────────────────────────────────

    def _on_search_text(self, text: str):
        """Debounced search."""
        self._search_timer.start()

    def _do_refresh(self):
        """Refresh the gallery with current filters."""
        section = self._current_view
        search = self._search.text().strip()

        if section == 'Sorting':
            self._sorting_view.refresh()
            return

        conditions = ['hidden = ?']
        args: list = [1 if section == 'Trash' else 0]
        if getattr(self, '_person_gallery_filter', None):
            conditions.append('path IN (SELECT path FROM person_media WHERE name = ?)')
            args.append(self._person_gallery_filter)
        order = 'date DESC, path'
        note = ''

        if search:
            conditions.append('(path LIKE ? OR date LIKE ?)')
            args.extend([f'%{search}%', f'%{search}%'])

        # Time scope grouping logic
        if section == 'Home':
            if getattr(self, '_time_scope', 'all') == 'years':
                query = (
                    f'SELECT path, kind, date, stamp, size, fav, hidden, duration, '
                    f'substr(date, 1, 4) || " (" || count(*) || " items)", id '
                    f'FROM media WHERE {" AND ".join(conditions)} '
                    f'GROUP BY substr(date, 1, 4) ORDER BY date DESC'
                )
                try:
                    with get_db(readonly=True) as conn:
                        rows = conn.execute(query, args).fetchall()
                except Exception:
                    rows = []
                gen = self._workers.bump_generation()
                self._model.reset_data(rows, generation_id=gen)
                self._info_bar.setText(f'{len(rows)} Years  ·  Click to drill down into months')
                return

            elif getattr(self, '_time_scope', 'all') == 'months':
                query = (
                    f'SELECT path, kind, date, stamp, size, fav, hidden, duration, '
                    f'substr(date, 1, 7) || " (" || count(*) || " items)", id '
                    f'FROM media WHERE {" AND ".join(conditions)} '
                    f'GROUP BY substr(date, 1, 7) ORDER BY date DESC'
                )
                try:
                    with get_db(readonly=True) as conn:
                        rows = conn.execute(query, args).fetchall()
                except Exception:
                    rows = []
                gen = self._workers.bump_generation()
                self._model.reset_data(rows, generation_id=gen)
                self._info_bar.setText(f'{len(rows)} Months  ·  Click to drill down into days')
                return

            elif getattr(self, '_time_scope', 'all') == 'days':
                query = (
                    f'SELECT path, kind, date, stamp, size, fav, hidden, duration, '
                    f'substr(date, 1, 10) || " (" || count(*) || " items)", id '
                    f'FROM media WHERE {" AND ".join(conditions)} '
                    f'GROUP BY substr(date, 1, 10) ORDER BY date DESC'
                )
                try:
                    with get_db(readonly=True) as conn:
                        rows = conn.execute(query, args).fetchall()
                except Exception:
                    rows = []
                gen = self._workers.bump_generation()
                self._model.reset_data(rows, generation_id=gen)
                self._info_bar.setText(f'{len(rows)} Days  ·  Click to view media')
                return

        if section in ('Photos', 'Editor', 'AI Face'):
            conditions.append("kind = 'photo'")
        elif section == 'Videos':
            conditions.append("kind = 'video'")
        elif section == 'Favourites':
            conditions.append('fav = 1')
        elif section in ('People', 'Albums'):
            kind = 'person' if section == 'People' else 'album'
            group = (self._filter_combo.currentText()
                     if hasattr(self, '_filter_combo') else 'All')
            if kind == 'person':
                if group == 'All':
                    conditions.append(
                        'EXISTS (SELECT 1 FROM person_media pm '
                        'WHERE pm.path = media.path)'
                    )
                else:
                    conditions.append(
                        'EXISTS (SELECT 1 FROM person_media pm '
                        'WHERE pm.path = media.path AND pm.name = ?)'
                    )
                    args.append(group)
            else:
                if group == 'All':
                    conditions.append(
                        'EXISTS (SELECT 1 FROM album_media am '
                        'WHERE am.path = media.path)'
                    )
                else:
                    conditions.append(
                        'EXISTS (SELECT 1 FROM album_media am '
                        'JOIN albums a ON am.album_id = a.id '
                        'WHERE am.path = media.path AND a.name = ?)'
                    )
                    args.append(group)
        elif section == 'Folders':
            folder = (self._filter_combo.currentText()
                      if hasattr(self, '_filter_combo') else 'All')
            if folder != 'All':
                if folder == '.':
                    conditions.append('path NOT LIKE ?')
                    args.append('%/%')
                else:
                    conditions.append('path LIKE ?')
                    args.append(folder + '/%')
        elif section == 'Duplicates':
            conditions.append(
                'hash IN (SELECT hash FROM media WHERE hash IS NOT NULL '
                'GROUP BY hash HAVING COUNT(*) > 1)'
            )
            order = 'hash, date DESC'
        elif section == 'Storage':
            self._show_storage()
            return
        elif section == 'Private Album':
            if getattr(self, '_private_album_view', None) is not None:
                self._private_album_view.refresh()
                self._stack.setCurrentWidget(self._private_album_view)
                return
            self._info_view.setText(
                '🔒 Private Album\n\n'
                'Encrypted vault not yet implemented.\n'
                'No files are hidden as a substitute.\n\n'
                'This feature will use authenticated encryption with\n'
                'password-derived keys. Coming soon.'
            )
            self._stack.setCurrentWidget(self._info_view)
            return

        where = ' AND '.join(conditions)
        query = (
            f'SELECT path, kind, date, stamp, size, fav, hidden, duration, '
            f'COALESCE((SELECT GROUP_CONCAT(name, ", ") '
            f'FROM person_media WHERE person_media.path = media.path), ""), '
            f'id '
            f'FROM media WHERE {where} ORDER BY {order}'
        )

        try:
            with get_db(readonly=True) as conn:
                rows = conn.execute(query, args).fetchall()
        except Exception as e:
            self.statusBar().showMessage(f'Query error: {e}')
            rows = []

        gen = self._workers.bump_generation()
        self._model.reset_data(rows, generation_id=gen)
        self._apply_column_layout()

        # Update info
        total = len(rows)
        self._info_bar.setText(f'{total:,} items  ·  {section}')

    # ── Thumbnail system ─────────────────────────────────────────

    def _request_thumbnail(
        self,
        media_id: int,
        path: str,
        kind: str,
        stamp: int,
        file_size: int,
        target_res: int,
        generation_id: int,
    ):
        """Handle thumbnail request from gallery model."""
        self._workers.request_thumbnail(
            media_id, path, kind, stamp, file_size, target_res, generation_id
        )

    def _on_thumbnail_ready(
        self,
        media_id: int,
        rel_path: str,
        thumb_path: str,
        target_res: int,
        generation_id: int,
    ):
        """Handle completed thumbnail safely across active views."""
        self._workers.clear_thumb(media_id, target_res, generation_id)
        if getattr(self, '_model', None) is not None:
            self._model.on_thumbnail_ready(
                media_id, rel_path, thumb_path, target_res, generation_id
            )
        sv = self.__dict__.get('_sorting_view')
        if sv is not None:
            sv.on_thumbnail_ready(
                media_id, rel_path, thumb_path, target_res, generation_id
            )

    # ── Background tasks ─────────────────────────────────────────

    def _scan_library(self):
        """Start a background library scan."""
        self._progress.setRange(0, 0)
        self._progress.show()
        self.statusBar().showMessage('Scanning library…')

        def do_scan():
            msg = scan_media()
            # Also import legacy data
            try:
                legacy_msg = import_legacy_data()
                return f'{msg}. {legacy_msg}'
            except Exception:
                return msg

        self._workers.run_task('scan', do_scan)

    def _find_duplicates(self):
        """Start duplicate finding."""
        self._progress.setRange(0, 0)
        self._progress.show()
        self.statusBar().showMessage('Finding duplicates…')

        def do_hash():
            from ..core.media import file_digest
            with get_db() as conn:
                paths = [r[0] for r in conn.execute(
                    'SELECT path FROM media WHERE hash IS NULL AND hidden = 0'
                ).fetchall()]
                for i, path in enumerate(paths):
                    try:
                        full = SOURCE_DIR / path
                        h = file_digest(full)
                        conn.execute(
                            'UPDATE media SET hash = ? WHERE path = ?',
                            (h, path)
                        )
                    except OSError:
                        pass
            return f'Hashed {len(paths)} files'

        self._workers.run_task('duplicates', do_hash)

    def _detect_faces(self):
        """Detect faces in selected photos."""
        selected = self._get_selected_rows()
        if not selected:
            QMessageBox.information(self, 'No selection',
                                    'Select photos first.')
            return

        photo_paths = [r[COL_PATH] for r in selected if r[COL_KIND] == 'photo']
        if not photo_paths:
            QMessageBox.information(self, 'No photos',
                                    'Select photo files for face detection.')
            return

        self._progress.setRange(0, len(photo_paths))
        self._progress.show()
        self.statusBar().showMessage(
            f'Detecting faces in {len(photo_paths)} photos…'
        )

        def do_detect():
            from ..ai.face_detection import detect_faces_batch
            return detect_faces_batch(photo_paths)

        self._workers.run_task('face_detect', do_detect)

    def _drilldown_person_gallery(self, person_name: str, media_filter: str = 'all'):
        """Switch from People Workspace cards to unified Person Workspace & gallery."""
        prev_restoring = self._restoring_nav
        self._restoring_nav = True
        try:
            self._navigate('Home')
        finally:
            self._restoring_nav = prev_restoring
        self._active_person_gallery = person_name
        self._heading.setText(f'People — {person_name}')
        self._search.blockSignals(True)
        self._search.setText(f'person:{person_name}')
        self._search.blockSignals(False)

        # Populate Unified Person Workspace tabs in toolbar
        while self._toolbar_layout.count():
            child = self._toolbar_layout.takeAt(0)
            if child.widget():
                child.widget().deleteLater()
        self._toolbar.show()

        from ..services.task_scheduler_service import get_task_scheduler
        sched = get_task_scheduler()
        pend_cnt = sched.get_all_pending_counts().get(person_name, 0)
        active_task = sched.get_active_task_for_person(person_name)

        tab_specs = [
            ('Overview', lambda: self._launch_person_ai_scan(person_name)),
            ('All Media', lambda: self._drilldown_person_gallery(person_name, 'all')),
            ('Photos', lambda: self._drilldown_person_gallery(person_name, 'photo')),
            ('Videos', lambda: self._drilldown_person_gallery(person_name, 'video')),
            ('AI Profile Health', lambda: self._open_profile_health(person_name)),
            ('AI Recheck Album', lambda: self._open_profile_health(person_name, auto_recheck=True)),
            (f"Active Scan ({active_task['status']})" if active_task else 'Active Scan',
             lambda: self._launch_person_ai_scan(person_name)),
            (f'Pending Review ({pend_cnt})', lambda: self._open_person_pending_review(person_name)),
            ('Auto Matches', lambda: self._open_person_provisional(person_name)),
            ('Task History', lambda: self._navigate('Task Manager')),
        ]
        for lbl, cb in tab_specs:
            b = QPushButton(lbl)
            b.setStyleSheet(
                "QPushButton { background: #1e2433; color: #e2e8f0; border: 1px solid #2e364d; "
                "border-radius: 5px; padding: 4px 8px; font-size: 11px; } "
                "QPushButton:hover { border-color: #6c82ff; background: #283147; }"
            )
            b.clicked.connect(cb)
            self._toolbar_layout.addWidget(b)
        self._toolbar_layout.addStretch()

        # Filter home gallery directly for this person
        kind_sql = " AND m.kind = ?" if media_filter in ('photo', 'video') else ""
        params = (person_name, media_filter) if kind_sql else (person_name,)
        with get_db(readonly=True) as conn:
            rows = conn.execute(f"""
                SELECT m.path, m.kind, m.date, m.stamp, m.size, m.fav, m.hidden, m.duration, pm.name, m.id
                FROM media m
                JOIN person_media pm ON m.path = pm.path
                WHERE pm.name = ? AND m.hidden = 0{kind_sql}
                ORDER BY m.date DESC
            """, params).fetchall()
        gen = self._workers.bump_generation()
        self._model.reset_data(rows, generation_id=gen)
        self._info_bar.setText(
            f"Person Workspace: {person_name}  ·  {len(rows)} items  ·  Pending Review: {pend_cnt}"
            + (f"  ·  Task: {active_task['status']} ({active_task.get('completed_work', 0)}/{active_task.get('total_work', 0)})" if active_task else "")
        )
        self._push_nav_state()

    def _open_person_pending_review(self, person_name: str):
        self._launch_person_ai_scan(person_name)

    def _open_profile_health(self, person_name: str, auto_recheck: bool = False):
        from .dialogs.profile_health_dialog import AIProfileHealthDialog
        dlg = AIProfileHealthDialog(person_name, parent=None)
        dlg.profile_repaired.connect(lambda *_: self._drilldown_person_gallery(person_name))
        self._register_window(dlg)
        dlg.show()
        if auto_recheck:
            dlg._start_album_recheck()

    def _open_person_ai_profile(self, person_name: str):
        self._launch_person_ai_scan(person_name)
        if self._active_person_scan_dlg is not None:
            self._active_person_scan_dlg._show_ai_profile_dialog()

    def _open_person_provisional(self, person_name: str):
        self._launch_person_ai_scan(person_name)
        if self._active_person_scan_dlg is not None:
            self._active_person_scan_dlg._show_provisional_dialog()

    def _register_window(self, win):
        win.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        self._open_windows.add(win)
        win.destroyed.connect(lambda *_: self._open_windows.discard(win))

    def _launch_person_ai_scan(self, person_name: str):
        """Open dedicated person AI Scan dialog modelessly so minimize/restore work independently."""
        from .dialogs.person_scan_dialog import PersonAIScanDialog
        if self._active_person_scan_dlg is not None:
            try:
                if self._active_person_scan_dlg.person_name == person_name:
                    self._active_person_scan_dlg.showNormal()
                    self._active_person_scan_dlg.raise_()
                    self._active_person_scan_dlg.activateWindow()
                    return
            except RuntimeError:
                self._active_person_scan_dlg = None

        dlg = PersonAIScanDialog(person_name, self._workers, parent=None)
        dlg.assignments_changed.connect(self._people_view.refresh)
        self._register_window(dlg)
        self._active_person_scan_dlg = dlg
        dlg.destroyed.connect(lambda *_, d=dlg: setattr(self, '_active_person_scan_dlg', None) if getattr(self, '_active_person_scan_dlg', None) is d else None)
        dlg.show()
        dlg.raise_()
        dlg.activateWindow()

    def _open_photo_by_path(self, rel_path: str):
        """Open viewer for specific photo from AI Face or other views."""
        with get_db(readonly=True) as conn:
            row = conn.execute("SELECT path, kind, date, stamp, size, fav, hidden, duration, '', id FROM media WHERE path=?", (rel_path,)).fetchone()
        if row:
            viewer = MediaViewer(None, [row], 0)
            self._register_window(viewer)
            viewer.showMaximized()
            viewer.raise_()
            viewer.activateWindow()

    def _on_task_finished(self, task_id: str, result):
        """Handle completed background task."""
        self._progress.hide()
        self.statusBar().showMessage(str(result), 10000)
        if hasattr(self, '_ai_face_view'):
            self._ai_face_view.on_task_finished(task_id, result)
        self._do_refresh()

    def _on_task_error(self, task_id: str, error: str):
        """Handle background task error."""
        self._progress.hide()
        self.statusBar().showMessage(f'Error: {error}', 10000)
        QMessageBox.warning(self, 'Task error', error)

    # ── Viewer ───────────────────────────────────────────────────

    def _on_double_click(self, index):
        """Open full-screen viewer or drill down into date groups."""
        try:
            row = self._model.get_row(index)
            if not row:
                return

            # If in date grouped view (Years, Months, Days), clicking drills down
            if (
                self._current_view == 'Home'
                and getattr(self, '_time_scope', 'all') != 'all'
                and not getattr(self, '_person_gallery_filter', None)
            ):
                extra = row[COL_EXTRA] if len(row) > COL_EXTRA else ''
                # Extract date prefix e.g. "2026", "2026-11", "2026-11-25"
                prefix = extra.split(' ')[0] if extra else (row[COL_DATE] or '')[:10]
                self._select_date_group(prefix)
                return

            # Normal full-screen viewer (modeless so minimize/restore/taskbar work)
            rows = self._model._rows
            viewer = MediaViewer(None, rows, index.row())
            viewer.favourite_toggled.connect(self._toggle_favourite)
            viewer.edit_requested.connect(lambda r: self._quick_edit(r[COL_PATH]))
            viewer.photocraft_requested.connect(
                lambda r: self._open_in_photocraft(r[COL_PATH])
            )
            self._register_window(viewer)
            viewer.showMaximized()
            viewer.raise_()
            viewer.activateWindow()
        except Exception as e:
            QMessageBox.warning(self, 'Viewer error', str(e))

    # ── Actions ──────────────────────────────────────────────────

    def _get_selected_rows(self) -> List[tuple]:
        return self._model.get_rows_for_indexes(
            self._gallery_view.selectedIndexes()
        )

    def _toggle_favourite(self, row: tuple):
        """Toggle favourite status asynchronously without blocking UI thread."""
        from ..services.bulk_operation_service import get_bulk_engine
        path = row[COL_PATH]
        get_bulk_engine().submit(
            "toggle_favourite",
            [path],
            on_done=lambda _res: QTimer.singleShot(0, self._do_refresh),
        )

    def _trash_selected(self):
        """Move selected items to trash asynchronously via BulkOperationEngine."""
        from ..services.bulk_operation_service import get_bulk_engine
        selected = self._get_selected_rows()
        if not selected:
            return

        if self._current_view == 'Trash':
            QMessageBox.information(
                self, 'Permanent deletion',
                'Permanent file deletion is not supported.\n'
                'Use "Restore" to bring items back to the gallery.\n'
                'Original files are never deleted.'
            )
            return

        reply = QMessageBox.question(
            self, 'Move to trash',
            f'Move {len(selected)} items to trash?\n'
            'Original files will NOT be deleted.',
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        paths = [r[COL_PATH] for r in selected]
        self.statusBar().showMessage(f'Moving {len(paths)} items to trash in background…')
        get_bulk_engine().submit(
            "trash_media",
            paths,
            on_done=lambda res: QTimer.singleShot(
                0, lambda: (self.statusBar().showMessage(f"{res.get('completed', 0)} items moved to trash"), self._do_refresh())
            ),
        )

    def _restore_selected(self):
        """Restore items from trash asynchronously via BulkOperationEngine."""
        from ..services.bulk_operation_service import get_bulk_engine
        selected = self._get_selected_rows()
        if not selected:
            return
        paths = [r[COL_PATH] for r in selected]
        self.statusBar().showMessage(f'Restoring {len(paths)} items in background…')
        get_bulk_engine().submit(
            "restore_media",
            paths,
            on_done=lambda res: QTimer.singleShot(
                0, lambda: (self.statusBar().showMessage(f"{res.get('completed', 0)} items restored"), self._do_refresh())
            ),
        )

    def _select_all(self):
        self._gallery_view.selectAll()

    def _invert_selection(self):
        from PySide6.QtCore import QItemSelectionModel
        sm = self._gallery_view.selectionModel()
        if not sm:
            return
        total = self._model.rowCount()
        for r in range(total):
            idx = self._model.index(r, 0)
            sm.select(idx, QItemSelectionModel.SelectionFlag.Toggle)

    def _clear_selection(self):
        self._gallery_view.clearSelection()

    def _new_person(self):
        name, ok = QInputDialog.getText(self, 'New person', 'Name:')
        name = name.strip()
        if not ok or not name:
            return
        if any(c in name for c in '/\\:*?"<>|'):
            QMessageBox.warning(self, 'Invalid name',
                                'Name contains invalid characters.')
            return
        from .views.sorting_view import _person_color
        color = _person_color(name)
        with get_db() as conn:
            conn.execute(
                'INSERT OR IGNORE INTO people(name, color) VALUES(?, ?)',
                (name, color)
            )
        self.statusBar().showMessage(f'Added person: {name}')
        self._do_refresh()

    def _new_album(self):
        name, ok = QInputDialog.getText(self, 'New album', 'Album name:')
        name = name.strip()
        if not ok or not name:
            return
        import datetime
        import threading
        from PySide6.QtCore import QTimer

        def _worker():
            with get_db() as conn:
                conn.execute(
                    'INSERT OR IGNORE INTO albums(name, created) VALUES(?, ?)',
                    (name, datetime.datetime.now().isoformat())
                )
            QTimer.singleShot(0, lambda: (
                self.statusBar().showMessage(f'Created album: {name}'),
                self._do_refresh(),
            ))

        threading.Thread(target=_worker, daemon=True).start()

    def _assign_selected(self, kind: str):
        """Assign selected media to a person or album asynchronously via BulkOperationEngine."""
        from ..services.bulk_operation_service import get_bulk_engine
        if not hasattr(self, '_filter_combo'):
            return
        name = self._filter_combo.currentText()
        if name == 'All':
            QMessageBox.information(self, 'Select', 'Select a specific person/album first.')
            return
        selected = self._get_selected_rows()
        if not selected:
            return
        paths = [r[COL_PATH] for r in selected]
        if kind == 'person':
            self.statusBar().showMessage(f'Assigning {len(paths)} items to {name}…')
            get_bulk_engine().submit(
                "assign_person",
                paths,
                params={"person_name": name},
                on_done=lambda res: QTimer.singleShot(
                    0, lambda: (self.statusBar().showMessage(f"Assigned {res.get('completed', 0)} items to {name}"), self._do_refresh())
                ),
            )
        else:
            with get_db(readonly=True) as conn:
                album_id = conn.execute('SELECT id FROM albums WHERE name = ?', (name,)).fetchone()
            if album_id:
                aid = int(album_id[0])
                self.statusBar().showMessage(f'Adding {len(paths)} items to album {name}…')
                get_bulk_engine().submit(
                    "add_to_album",
                    paths,
                    params={"album_id": aid},
                    on_done=lambda res: QTimer.singleShot(
                        0, lambda: (self.statusBar().showMessage(f"Added {res.get('completed', 0)} items to {name}"), self._do_refresh())
                    ),
                )

    def _quick_edit_selected(self):
        selected = self._get_selected_rows()
        if selected:
            self._quick_edit(selected[0][COL_PATH])

    def _quick_edit(self, rel_path: str):
        """Open quick editor modelessly."""
        try:
            editor = QuickEditor(rel_path, None)
            self._register_window(editor)
            editor.show()
            editor.raise_()
            editor.activateWindow()
        except Exception as e:
            QMessageBox.warning(self, 'Editor error', str(e))

    def _photocraft_selected(self):
        selected = self._get_selected_rows()
        if selected:
            self._open_in_photocraft(selected[0][COL_PATH])

    def _open_in_photocraft(self, rel_path: str):
        """Create editable copy and open in PhotoCraft."""
        try:
            copy_path = create_editable_copy(rel_path)
            subprocess.Popen([
                'flatpak', 'run', 'ai.storyteller.photocraft', str(copy_path)
            ])
            self.statusBar().showMessage(f'Opened in PhotoCraft: {copy_path.name}')
        except Exception as e:
            QMessageBox.warning(self, 'PhotoCraft error', str(e))

    # ── Context menu ─────────────────────────────────────────────

    def _build_context_menu(self, index) -> Optional[QMenu]:
        row = self._model.get_row(index)
        if not row:
            return None

        selected = self._get_selected_rows()
        if not selected or all(r[COL_PATH] != row[COL_PATH] for r in selected):
            target_rows = [row]
        else:
            target_rows = selected
        target_paths = [r[COL_PATH] for r in target_rows]

        menu = QMenu(self)

        menu.addAction('Open', lambda: self._on_double_click(index))
        menu.addSeparator()

        fav_text = 'Remove favourite' if row[COL_PATH] and row[5] else 'Add to favourites'
        menu.addAction(f'♥ {fav_text}', lambda: self._toggle_favourite(row))

        is_date_group = (
            self._current_view == 'Home'
            and getattr(self, '_time_scope', 'all') != 'all'
            and not getattr(self, '_person_gallery_filter', None)
        )
        if not is_date_group:
            if self._current_view == 'Trash':
                menu.addAction('↩ Restore', lambda: self._restore_item(row))
            else:
                menu.addAction('🗑 Move to trash', lambda: self._trash_item(row))

        menu.addSeparator()

        if row[COL_KIND] == 'photo':
            menu.addAction('✏ Quick edit', lambda: self._quick_edit(row[COL_PATH]))
            menu.addAction('🎨 Edit in PhotoCraft',
                           lambda: self._open_in_photocraft(row[COL_PATH]))
            menu.addSeparator()

        menu.addAction('📂 Open folder', lambda: QDesktopServices.openUrl(
            QUrl.fromLocalFile(str((SOURCE_DIR / row[COL_PATH]).parent))
        ))

        # Add to album submenu
        album_menu = menu.addMenu('Add to album')
        with get_db(readonly=True) as conn:
            albums = conn.execute('SELECT id, name FROM albums ORDER BY name').fetchall()
        for album_id, album_name in albums:
            album_menu.addAction(album_name, lambda aid=album_id, p=row[COL_PATH]:
                self._add_to_album(aid, p))

        # Assign to person submenu
        person_menu = menu.addMenu('Assign to person')
        with get_db(readonly=True) as conn:
            people = conn.execute(
                'SELECT name FROM people ORDER BY name COLLATE NOCASE'
            ).fetchall()
        for (pname,) in people:
            person_menu.addAction(pname, lambda n=pname, p=row[COL_PATH]:
                self._assign_to_person(n, p))

        # Remove from person directly below Assign to person
        if self._active_person_gallery:
            pname = self._active_person_gallery
            menu.addAction(
                f'Remove from {pname}',
                lambda n=pname, ps=list(target_paths): self._prompt_remove_from_person(n, ps),
            )
        else:
            placeholders = ','.join('?' for _ in target_paths)
            with get_db(readonly=True) as conn:
                assigned_people = [
                    r[0] for r in conn.execute(
                        f'SELECT DISTINCT name FROM person_media WHERE path IN ({placeholders}) ORDER BY name COLLATE NOCASE',
                        target_paths,
                    ).fetchall()
                ]
            if assigned_people:
                rem_menu = menu.addMenu('Remove from person')
                for ap in assigned_people:
                    rem_menu.addAction(
                        ap,
                        lambda n=ap, ps=list(target_paths): self._prompt_remove_from_person(n, ps),
                    )

        if self._remove_undo_stack:
            menu.addSeparator()
            last_p = self._remove_undo_stack[-1][0]['person_name']
            menu.addAction(f'↩ Undo remove from {last_p}', self._undo_person_removal)

        return menu

    def _on_context_menu(self, pos):
        index = self._gallery_view.indexAt(pos)
        if not index.isValid():
            return
        menu = self._build_context_menu(index)
        if menu:
            menu.exec(self._gallery_view.viewport().mapToGlobal(pos))

    def _prompt_remove_from_person(self, person_name: str, rel_paths: List[str]):
        if self._remove_in_progress:
            QMessageBox.information(self, 'Operation in progress', 'A removal operation is already running.')
            return
        if not rel_paths:
            return

        cnt = len(rel_paths)
        box = QMessageBox(self)
        box.setWindowTitle(f'Remove from {person_name}')
        box.setText(
            f'Remove {cnt} selected item(s) from "{person_name}"?\n\n'
            'Original media files will NOT be deleted. Assignments to other people will be preserved.'
        )
        btn_only = box.addButton('Remove assignment only', QMessageBox.ButtonRole.AcceptRole)
        btn_ai = box.addButton('Remove && mark as incorrect AI match', QMessageBox.ButtonRole.DestructiveRole)
        btn_cancel = box.addButton('Cancel', QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(btn_only)
        box.exec()

        clicked = box.clickedButton()
        if clicked == btn_cancel or clicked is None:
            return
        mark_incorrect = (clicked == btn_ai)
        self._start_remove_from_person(person_name, rel_paths, mark_incorrect)

    def _start_remove_from_person(self, person_name: str, rel_paths: List[str], mark_incorrect: bool):
        import threading
        from PySide6.QtCore import QObject, Signal
        from ..services.person_ai_service import bulk_remove_person_assignments

        self._remove_in_progress = True
        cancel_ev = getattr(self, '_remove_cancel_ev', None)
        if cancel_ev is None:
            cancel_ev = threading.Event()
            self._remove_cancel_ev = cancel_ev
        cancel_ev.clear()

        self._progress.setRange(0, len(rel_paths))
        self._progress.setValue(0)
        self._progress.show()
        self.statusBar().showMessage(f'Removing {len(rel_paths)} item(s) from {person_name}…')

        class _RemBridge(QObject):
            prog = Signal(int, int, int, int)
            done = Signal(dict)
            err = Signal(str)

        bridge = _RemBridge(self)
        self._rem_bridge = bridge

        def on_prog(comp, rem, fail, tot):
            self._progress.setRange(0, max(1, tot))
            self._progress.setValue(comp + fail)
            self.statusBar().showMessage(
                f'Removing from {person_name}: {comp}/{tot} done, {rem} remaining, {fail} failed'
            )

        def on_done(res):
            self._remove_in_progress = False
            self._progress.hide()
            removed_set = set(res.get('succeeded_paths', []))
            if res.get('undo_records'):
                self._remove_undo_stack.append(res['undo_records'])
                if len(self._remove_undo_stack) > 20:
                    self._remove_undo_stack.pop(0)

            if self._active_person_gallery == person_name:
                self._model.remove_paths(removed_set)
                self._info_bar.setText(
                    f'Person: {person_name}  ·  {self._model.rowCount()} items confirmed in Face_Sorted/{person_name}'
                )
            elif removed_set:
                placeholders = ','.join('?' for _ in removed_set)
                path_list = list(removed_set)
                with get_db(readonly=True) as conn:
                    rows = conn.execute(
                        f'SELECT path, COALESCE(GROUP_CONCAT(name, ", "), "") FROM person_media '
                        f'WHERE path IN ({placeholders}) GROUP BY path',
                        path_list,
                    ).fetchall()
                mapping = {p: '' for p in removed_set}
                for p, names in rows:
                    mapping[p] = names
                self._model.update_extra_for_paths(mapping)

            if hasattr(self, '_people_view'):
                self._people_view.refresh()

            msg = f"Removed {res['completed']} item(s) from {person_name}. (Ctrl+Z or right-click to Undo)"
            self.statusBar().showMessage(msg, 8000)

            if res.get('preserved_missing_originals'):
                QMessageBox.warning(
                    self,
                    'Original Media Not Verified',
                    f"{len(res['preserved_missing_originals'])} sorted copy file(s) were preserved because "
                    "the original media could not be located/verified:\n"
                    + '\n'.join(res['preserved_missing_originals'][:5]),
                )

        def on_err(e):
            self._remove_in_progress = False
            self._progress.hide()
            QMessageBox.critical(self, 'Removal Error', e)

        bridge.prog.connect(on_prog)
        bridge.done.connect(on_done)
        bridge.err.connect(on_err)

        def worker():
            try:
                res = bulk_remove_person_assignments(
                    person_name,
                    rel_paths,
                    mark_incorrect_ai=mark_incorrect,
                    progress_cb=lambda c, r, f, t: bridge.prog.emit(c, r, f, t),
                    cancel_check=cancel_ev.is_set,
                )
                bridge.done.emit(res)
            except Exception as exc:
                bridge.err.emit(str(exc))

        threading.Thread(target=worker, daemon=True).start()

    def _undo_person_removal(self):
        if not self._remove_undo_stack or self._remove_in_progress:
            return
        from ..services.person_ai_service import undo_remove_person_assignments
        recs = self._remove_undo_stack.pop()
        res = undo_remove_person_assignments(recs)
        pname = res.get('person_name', '')
        if self._active_person_gallery == pname:
            self._drilldown_person_gallery(pname)
        else:
            self._do_refresh()
        if hasattr(self, '_people_view'):
            self._people_view.refresh()
        self.statusBar().showMessage(f"Undone removal: restored {res['restored']} item(s) to {pname}", 5000)

    def _trash_item(self, row: tuple):
        import datetime
        with get_db() as conn:
            conn.execute('UPDATE media SET hidden = 1 WHERE path = ?', (row[COL_PATH],))
            conn.execute(
                'INSERT OR REPLACE INTO trash(path, original_loc, deleted_at) '
                'VALUES(?, ?, ?)',
                (row[COL_PATH], str(SOURCE_DIR / row[COL_PATH]),
                 datetime.datetime.now().isoformat())
            )
        self._do_refresh()

    def _restore_item(self, row: tuple):
        with get_db() as conn:
            conn.execute('UPDATE media SET hidden = 0 WHERE path = ?', (row[COL_PATH],))
            conn.execute('DELETE FROM trash WHERE path = ?', (row[COL_PATH],))
        self._do_refresh()

    def _add_to_album(self, album_id: int, path: str):
        with get_db() as conn:
            conn.execute(
                'INSERT OR IGNORE INTO album_media(album_id, path) VALUES(?, ?)',
                (album_id, path)
            )
        self.statusBar().showMessage('Added to album')

    def _assign_to_person(self, name: str, path: str):
        with get_db() as conn:
            conn.execute(
                'INSERT OR IGNORE INTO person_media(path, name) VALUES(?, ?)',
                (path, name)
            )
        self.statusBar().showMessage(f'Assigned to {name}')

    # ── Info views ───────────────────────────────────────────────

    def _show_storage(self):
        """Show storage information."""
        try:
            usage = shutil.disk_usage(DRIVE_ROOT)
            free_gb = usage.free / (1 << 30)
            total_gb = usage.total / (1 << 30)
            used_gb = usage.used / (1 << 30)

            with get_db(readonly=True) as conn:
                photo_count = conn.execute(
                    "SELECT COUNT(*) FROM media WHERE kind='photo' AND hidden=0"
                ).fetchone()[0]
                video_count = conn.execute(
                    "SELECT COUNT(*) FROM media WHERE kind='video' AND hidden=0"
                ).fetchone()[0]
                total_size = conn.execute(
                    'SELECT COALESCE(SUM(size), 0) FROM media WHERE hidden=0'
                ).fetchone()[0]
                trash_count = conn.execute(
                    'SELECT COUNT(*) FROM media WHERE hidden=1'
                ).fetchone()[0]

            # Cache size
            from ..core.config import THUMB_DIR
            cache_size = sum(
                f.stat().st_size for f in THUMB_DIR.iterdir() if f.is_file()
            ) if THUMB_DIR.exists() else 0

            text = (
                f'💾 Storage Overview\n\n'
                f'External Drive: {DRIVE_ROOT}\n'
                f'Total: {total_gb:.1f} GB\n'
                f'Used: {used_gb:.1f} GB\n'
                f'Free: {free_gb:.1f} GB\n\n'
                f'📊 Library Statistics\n'
                f'Photos: {photo_count:,}\n'
                f'Videos: {video_count:,}\n'
                f'Media size: {total_size / (1 << 30):.2f} GB\n'
                f'Thumbnail cache: {cache_size / (1 << 20):.1f} MB\n'
                f'Trash: {trash_count} items\n'
            )
            self._info_view.setText(text)
        except Exception as e:
            self._info_view.setText(f'Storage error: {e}')

        self._stack.setCurrentWidget(self._info_view)

    def _show_info_view(self, section: str):
        """Show info/placeholder for sections."""
        if section == 'Storage':
            self._show_storage()
        elif section == 'Private Album':
            self._info_view.setText(
                '🔒 Private Album\n\n'
                'Encrypted vault not yet implemented.\n'
                'No files are hidden as a substitute for real encryption.\n\n'
                'Planned: authenticated encryption with password-derived keys,\n'
                'no plaintext thumbnails, automatic locking.'
            )
        elif section == 'Settings':
            commit_id = get_git_commit()
            self._info_view.setText(
                f'⚙ Settings  ·  PhotoStudio v{BUILD_VERSION} ({commit_id})\n\n'
                f'Theme: {self._settings.theme}\n'
                f'Thumbnail size: {self._settings.thumbnail_size}px\n'
                f'Grid columns: {self._settings.grid_columns or "Auto"}\n'
                f'Display mode: {self._settings.display_mode}\n'
                f'Thumbnail workers: {self._settings.thumbnail_workers}\n'
                f'AI threads: {self._settings.ai_threads}\n'
                f'Cache limit: {self._settings.pixmap_cache_mb} MB\n'
                f'Page size: {self._settings.page_size}'
            )
        elif section == 'Help':
            commit_id = get_git_commit()
            self._info_view.setText(
                f'❓ PhotoStudio Help  ·  v{BUILD_VERSION} ({commit_id})\n\n'
                'Keyboard shortcuts:\n'
                '  Ctrl+F — Focus search\n'
                '  Ctrl+A — Select all\n'
                '  F5 — Refresh\n'
                '  Ctrl+R — Rescan library\n'
                '  Ctrl+Scroll — Adjust gallery columns / density\n'
                '  Delete — Move to trash\n\n'
                'Viewer shortcuts:\n'
                '  ← → — Previous/next\n'
                '  + - — Zoom in/out\n'
                '  0 — Fit to window\n'
                '  1 — Actual size\n'
                '  F — Toggle favourite\n'
                '  S — Start slideshow\n'
                '  Space — Play/pause video\n'
                '  Esc — Close viewer\n\n'
                'Double-click any item to open the viewer.\n'
                'Right-click for context menu.'
            )

    def _on_columns_changed(self, idx: int):
        cols = self._cols_combo.itemData(idx)
        self._settings.grid_columns = int(cols) if cols is not None else 0
        self._apply_column_layout()
        self._settings.save()

    def _toggle_display_mode(self):
        self._settings.display_mode = 'fit' if self._settings.display_mode == 'fill' else 'fill'
        self._gallery_delegate.set_display_mode(self._settings.display_mode)
        if hasattr(self, '_fit_fill_btn'):
            self._fit_fill_btn.setText('Fit' if self._settings.display_mode == 'fit' else 'Fill')
        self._gallery_view.viewport().update()
        self._settings.save()

    def _apply_column_layout(self):
        cols = self._settings.grid_columns
        if not hasattr(self, '_gallery_view'):
            return
        if cols > 0:
            vw = max(240, self._gallery_view.viewport().width() - 20)
            spacing = self._gallery_view.spacing()
            tile_w = max(80, (vw - spacing * (cols + 1)) // cols - 8)
            self._gallery_view.setIconSize(QSize(tile_w, tile_w))
            self._gallery_view.setGridSize(QSize(tile_w + 8, tile_w + 8))
            self._model.thumb_size = tile_w
            self._gallery_view.viewport().update()
        else:
            ts = self._settings.thumbnail_size
            self._gallery_view.setIconSize(QSize(ts, ts))
            self._gallery_view.setGridSize(QSize(ts + 8, ts + 8))
            self._model.thumb_size = ts
            self._gallery_view.viewport().update()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.BackButton:
            self._nav_back()
            return
        if event.button() == Qt.MouseButton.ForwardButton:
            self._nav_forward()
            return
        super().mousePressEvent(event)

    def eventFilter(self, obj, event):
        from PySide6.QtCore import QEvent
        if event.type() == QEvent.Type.MouseButtonPress:
            if event.button() == Qt.MouseButton.BackButton:
                self._nav_back()
                return True
            if event.button() == Qt.MouseButton.ForwardButton:
                self._nav_forward()
                return True
        if (
            hasattr(self, '_gallery_view')
            and obj is self._gallery_view.viewport()
            and event.type() == QEvent.Type.Wheel
            and (event.modifiers() & Qt.KeyboardModifier.ControlModifier)
        ):
            delta = event.angleDelta().y()
            if self._settings.grid_columns > 0:
                choices = [2, 3, 4, 5, 6, 7, 8, 10, 12]
                cur = self._settings.grid_columns
                idx = min(range(len(choices)), key=lambda i: abs(choices[i] - cur))
                new_idx = max(0, min(len(choices) - 1, idx + (-1 if delta > 0 else 1)))
                new_cols = choices[new_idx]
                self._settings.grid_columns = new_cols
                if hasattr(self, '_cols_combo'):
                    ci = self._cols_combo.findData(new_cols)
                    if ci >= 0:
                        self._cols_combo.setCurrentIndex(ci)
                self._apply_column_layout()
            else:
                step = 20 if delta > 0 else -20
                new_sz = max(90, min(420, self._settings.thumbnail_size + step))
                self._on_thumb_size_changed(new_sz)
                if hasattr(self, '_size_slider'):
                    self._size_slider.blockSignals(True)
                    self._size_slider.setValue(new_sz)
                    self._size_slider.blockSignals(False)
            return True
        return super().eventFilter(obj, event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self._settings.grid_columns > 0:
            self._apply_column_layout()

    def _on_thumb_size_changed(self, size: int):
        """Update thumbnail size dynamically without reloading model."""
        self._settings.thumbnail_size = size
        if self._settings.grid_columns > 0:
            self._settings.grid_columns = 0
            if hasattr(self, '_cols_combo'):
                self._cols_combo.blockSignals(True)
                self._cols_combo.setCurrentIndex(0)
                self._cols_combo.blockSignals(False)
        self._gallery_view.setIconSize(QSize(size, size))
        self._gallery_view.setGridSize(QSize(size + 8, size + 8))
        self._model.thumb_size = size
        self._gallery_view.viewport().update()
        self._settings.save()

    # ── Cleanup ──────────────────────────────────────────────────

    def _ensure_tray_icon(self):
        if hasattr(self, '_tray_icon') and self._tray_icon is not None:
            return
        from PySide6.QtWidgets import QSystemTrayIcon, QMenu
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        tray = QSystemTrayIcon(self.windowIcon(), self)
        tray.setToolTip("PhotoStudio — Background Controller Active")
        menu = QMenu()
        act_open = menu.addAction("Open PhotoStudio")
        act_open.triggered.connect(lambda: (self.showNormal(), self.raise_(), self.activateWindow()))
        act_quit = menu.addAction("Quit Completely")
        def _quit_all():
            self._force_quit = True
            self.close()
        act_quit.triggered.connect(_quit_all)
        tray.setContextMenu(menu)
        tray.show()
        self._tray_icon = tray

    def closeEvent(self, event):
        """Clean shutdown (or minimize to tray if controller_run_in_background is enabled)."""
        # Save window size
        self._settings.window_width = self.width()
        self._settings.window_height = self.height()
        self._settings.save()

        cur_settings = Settings.load()
        if cur_settings.controller_run_in_background and not getattr(self, '_force_quit', False):
            from PySide6.QtWidgets import QSystemTrayIcon
            if QSystemTrayIcon.isSystemTrayAvailable():
                self._ensure_tray_icon()
                self.hide()
                if hasattr(self, '_tray_icon') and self._tray_icon is not None:
                    self._tray_icon.showMessage(
                        "PhotoStudio",
                        "Controller & Online Task Manager continue running in the background.",
                    )
                event.ignore()
                return

        # Shutdown workers
        self._workers.shutdown()

        # Stop background servers only if owned in-process by this desktop window
        try:
            from ..services.controller_server import get_controller_server, release_controller_lock
            if get_controller_server().is_running():
                try:
                    from ..services.online_task_server import get_online_task_server
                    get_online_task_server().stop()
                except Exception:
                    pass
                get_controller_server().stop()
                release_controller_lock()
        except Exception:
            pass

        # Release AI models
        try:
            from ..ai.face_detection import release_detector
            release_detector()
        except Exception:
            pass

        event.accept()
