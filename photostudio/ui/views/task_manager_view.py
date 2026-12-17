"""Redesigned Responsive Local AI Task Manager (Card View + Detailed Table View + Settings)."""
from __future__ import annotations

import datetime
from typing import Any, Dict, List, Optional

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDateTimeEdit,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ...core.config import Settings
from ...core.database import get_db
from ...services.person_ai_service import get_all_people_profile_summaries, get_person_dashboard_stats
from ...services.task_scheduler_service import get_task_scheduler


_TASK_BADGE_COLORS = {
    "Running": "#3b82f6",
    "Preparing": "#D4AF37",
    "Paused": "#eab308",
    "Cooling Break": "#06b6d4",
    "Queued": "#f59e0b",
    "Scheduled": "#8b5cf6",
    "Completed": "#22c55e",
    "Completed with Pending Review": "#10b981",
    "Awaiting Profile Verification": "#eab308",
    "Interrupted": "#f43f5e",
    "Failed": "#ef4444",
    "Cancelled": "#64748b",
}


class ConsolidatedReviewDialog(QDialog):
    """Consolidated Morning Review Centre showing all completed/pending people in one place."""

    open_person_review = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("PhotoStudio — Consolidated Morning Review Centre")
        self.setWindowFlags(
            Qt.WindowType.Window
            | Qt.WindowType.WindowMinMaxButtonsHint
            | Qt.WindowType.WindowCloseButtonHint
        )
        self.resize(1040, 620)
        self._people: List[str] = []
        self._setup_ui()

    def _setup_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        root.setSpacing(10)

        hdr = QHBoxLayout()
        title = QLabel("🌅 Consolidated Morning Review Centre")
        title.setStyleSheet("font-size: 18px; font-weight: bold; color: #f1f5f9;")
        hdr.addWidget(title)
        hdr.addStretch()

        self._open_btn = QPushButton("👁 Open Review Queue for Selected")
        self._open_btn.setObjectName("primary")
        self._open_btn.clicked.connect(self._open_selected)
        hdr.addWidget(self._open_btn)
        root.addLayout(hdr)

        cols = [
            "Person", "Last Scan", "Auto-Assigned (90%+)",
            "Pending Review (70-89%)", "Confirmed", "Rejected",
            "Remaining Unprocessed", "Verified Refs",
        ]
        self._table = QTableWidget(0, len(cols))
        self._table.setHorizontalHeaderLabels(cols)
        self._table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self._table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self._table.doubleClicked.connect(self._open_selected)
        root.addWidget(self._table, 1)

    def refresh(self):
        with get_db(readonly=True) as conn:
            people = [
                r[0] for r in conn.execute(
                    "SELECT DISTINCT person_name FROM person_scan_results ORDER BY person_name COLLATE NOCASE"
                ).fetchall()
            ]
        self._people = people
        self._table.setRowCount(len(people))
        for r, pname in enumerate(people):
            st = get_person_dashboard_stats(pname)
            vals = [
                pname,
                str(st.get("last_scan_at") or "—")[:16],
                str(st.get("total_auto_assigned", 0)),
                str(st.get("total_pending", 0)),
                str(st.get("total_confirmed", 0)),
                str(st.get("rejected", 0)),
                str(st.get("remaining_unprocessed", 0)),
                str(st.get("usable_refs", 0)),
            ]
            for c, val in enumerate(vals):
                self._table.setItem(r, c, QTableWidgetItem(val))

    def _open_selected(self):
        rows = sorted({i.row() for i in self._table.selectedIndexes()})
        if not rows:
            return
        pname = self._people[rows[0]]
        self.open_person_review.emit(pname)
        from ..dialogs.person_scan_dialog import PersonAIScanDialog
        dlg = PersonAIScanDialog(pname, parent=None)
        dlg.assignments_changed.connect(self.refresh)
        dlg.show()
        self._child_dlg = dlg


class TaskCard(QFrame):
    """User-friendly task card hiding technical IDs/checkpoints in an expandable Details section."""

    action_open_gallery = Signal(str)
    action_open_scan = Signal(str)
    action_review_pending = Signal(str)
    action_pause_resume = Signal(str, str)  # task_id, current_status
    action_cancel = Signal(str)
    action_retry = Signal(str)
    action_move = Signal(str, int)
    action_priority = Signal(str)
    action_migrate = Signal(str)
    action_logs = Signal(str)
    action_return_auto = Signal(str)
    action_repair_profile = Signal(str)
    action_failed_files = Signal(str)
    action_export_logs = Signal(str)

    def __init__(self, task: Dict[str, Any], live: Optional[Dict[str, Any]], total_pending: int, parent=None):
        super().__init__(parent)
        self.task = dict(task)
        self._live = dict(live or {})
        self._total_pending = total_pending
        self._details_visible = False

        self.setObjectName("card")
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 10, 14, 10)
        root.setSpacing(6)

        # Header Row: Person, Queue Pos, Status Badge, Quick Controls
        hdr = QHBoxLayout()
        hdr.setSpacing(8)
        pname = task["person_name"]
        pos = task.get("queue_pos", 0)
        st = task.get("status", "Queued")

        title_lbl = QLabel(f"#{pos}  {pname}")
        title_lbl.setStyleSheet("font-size: 15px; font-weight: 700; border: none;")
        hdr.addWidget(title_lbl)

        badge = QLabel(st)
        bg = _TASK_BADGE_COLORS.get(st, "#64748b")
        badge.setStyleSheet(
            f"background: {bg}; color: #ffffff; font-size: 11px; font-weight: bold; "
            "padding: 2px 8px; border-radius: 4px; border: none;"
        )
        hdr.addWidget(badge)

        pol = str(task.get("assignment_policy") or "automatic")
        dev_lbl = QLabel(f"Device: {task.get('execution_device', 'automatic')} [{pol}]")
        dev_lbl.setStyleSheet("color: #BDB76B; font-size: 12px; border: none;")
        hdr.addWidget(dev_lbl)
        hdr.addStretch()

        if st in ("Running", "Preparing", "Paused", "Cooling Break"):
            b_pr = QPushButton("▶ Resume" if st == "Paused" else "⏸ Pause")
            b_pr.clicked.connect(lambda: self.action_pause_resume.emit(task["task_id"], st))
            hdr.addWidget(b_pr)
            b_can = QPushButton("✕ Cancel")
            b_can.clicked.connect(lambda: self.action_cancel.emit(task["task_id"]))
            hdr.addWidget(b_can)
        elif st in ("Queued", "Scheduled"):
            b_up = QPushButton("▲")
            b_up.setFixedWidth(28)
            b_up.setToolTip("Move Up")
            b_up.clicked.connect(lambda: self.action_move.emit(task["task_id"], -1))
            hdr.addWidget(b_up)
            b_dn = QPushButton("▼")
            b_dn.setFixedWidth(28)
            b_dn.setToolTip("Move Down")
            b_dn.clicked.connect(lambda: self.action_move.emit(task["task_id"], 1))
            hdr.addWidget(b_dn)
            b_pri = QPushButton(f"P{task.get('priority', 5)}")
            b_pri.setToolTip("Change Priority")
            b_pri.clicked.connect(lambda: self.action_priority.emit(task["task_id"]))
            hdr.addWidget(b_pri)
            b_can = QPushButton("✕ Cancel")
            b_can.clicked.connect(lambda: self.action_cancel.emit(task["task_id"]))
            hdr.addWidget(b_can)
        elif st in ("Failed", "Interrupted", "Cancelled", "Awaiting Profile Verification"):
            b_ret = QPushButton("↻ Resume / Retry")
            b_ret.clicked.connect(lambda: self.action_retry.emit(task["task_id"]))
            hdr.addWidget(b_ret)
            if task.get("error_info"):
                b_err = QPushButton("⚠ Error Details")
                b_err.clicked.connect(lambda: QMessageBox.warning(
                    self, f"Task Error — {pname}",
                    f"Task ID: {task['task_id']}\nDevice: {task.get('execution_device')}\n"
                    f"Retries: {task.get('retry_count', 0)}\nCheckpoint: {task.get('last_checkpoint') or '—'}\n\n"
                    f"Error:\n{task.get('error_info')}\n\n"
                    "Suggested Action: Click Resume / Retry, Return to Automatic, or Repair AI Profile.",
                ))
                hdr.addWidget(b_err)
            b_rec = QPushButton("⋯ Recovery")
            rec_menu = QMenu(b_rec)
            rec_menu.addAction("🔄 Retry on Another Device…", lambda: self.action_migrate.emit(task["task_id"]))
            rec_menu.addAction("↺ Return to Automatic", lambda: self.action_return_auto.emit(task["task_id"]))
            rec_menu.addAction("🩺 Repair AI Profile", lambda: self.action_repair_profile.emit(pname))
            rec_menu.addSeparator()
            rec_menu.addAction("📄 View Failed / Corrupted Files", lambda: self.action_failed_files.emit(task["task_id"]))
            rec_menu.addAction("💾 Export Diagnostic Logs…", lambda: self.action_export_logs.emit(task["task_id"]))
            b_rec.setMenu(rec_menu)
            hdr.addWidget(b_rec)
        root.addLayout(hdr)

        # Progress bar
        tot = int(self._live.get("total_to_scan") or task.get("total_work") or 0)
        done = int(self._live.get("scanned") or task.get("completed_work") or 0)
        rem = max(0, tot - done) if tot > 0 else 0
        self._prog = QProgressBar()
        self._prog.setFixedHeight(12)
        if tot > 0:
            self._prog.setRange(0, tot)
            self._prog.setValue(min(done, tot))
            pct = int((done / tot) * 100)
            self._prog.setFormat(f"{done} / {tot} files ({pct}%)")
        else:
            self._prog.setRange(0, 1)
            self._prog.setValue(1 if st in ("Completed", "Completed with Pending Review") else 0)
            self._prog.setFormat(st)
        root.addWidget(self._prog)

        # Metrics row (clean, human-readable)
        new_pend = int(self._live.get("new_pending_this_task", task.get("pending_review_count", 0)) or 0)
        auto_cnt = int(self._live.get("auto_assigned", 0) or 0)
        rej_cnt = int(self._live.get("rejected", 0) or 0)
        unr_cnt = int(self._live.get("unreadable", task.get("failed_work", 0)) or 0)
        spd = float(self._live.get("speed_fps", 0.0) or 0.0)
        el = float(self._live.get("elapsed_sec", 0.0) or 0.0)
        eta = self._live.get("eta_sec")
        stage = self._live.get("stage", st)

        eta_txt = f"{eta:.0f}s" if isinstance(eta, (int, float)) and eta > 0 else ("Done" if st in ("Completed", "Completed with Pending Review") else "Calculating")
        self._metrics_lbl = QLabel(
            f"Stage: {stage}  ·  Remaining: {rem}  ·  Auto: {auto_cnt}  ·  "
            f"New Pending: {new_pend}  ·  Total Pending Review: {total_pending}  ·  "
            f"Rejected: {rej_cnt}  ·  Unreadable: {unr_cnt}  ·  "
            f"Speed: {spd:.1f}/s  ·  Elapsed: {el:.1f}s  ·  ETA: {eta_txt}"
        )
        self._metrics_lbl.setWordWrap(True)
        self._metrics_lbl.setStyleSheet("font-size: 12px; opacity: 0.88; border: none;")
        root.addWidget(self._metrics_lbl)

        # Action links row
        act = QHBoxLayout()
        act.setSpacing(6)
        for label, cb in (
            ("🖼 Person Gallery", lambda: self.action_open_gallery.emit(pname)),
            ("🧠 Active Scan / AI Profile", lambda: self.action_open_scan.emit(pname)),
            (f"👁 Review Pending ({total_pending})", lambda: self.action_review_pending.emit(pname)),
            ("⇄ Move to Device", lambda: self.action_migrate.emit(task["task_id"])),
            ("📋 Logs", lambda: self.action_logs.emit(task["task_id"])),
        ):
            btn = QPushButton(label)
            btn.setStyleSheet("font-size: 11px; padding: 3px 8px;")
            btn.clicked.connect(cb)
            act.addWidget(btn)

        self._det_btn = QPushButton("▸ Details")
        self._det_btn.setStyleSheet("font-size: 11px; padding: 3px 8px;")
        self._det_btn.clicked.connect(self._toggle_details)
        act.addWidget(self._det_btn)
        act.addStretch()
        root.addLayout(act)

        # Expandable technical diagnostics (hidden by default)
        self._diag_lbl = QLabel(
            f"Task ID: {task['task_id']}  |  Mode: {task.get('task_type', 'person_scan')}  |  "
            f"Profile v{task.get('profile_version', 1)}  |  Model: {task.get('model_version', '')}\n"
            f"Checkpoint: {task.get('last_checkpoint') or '—'}\n"
            f"Error/Info: {task.get('error_info') or 'None'}"
        )
        self._diag_lbl.setWordWrap(True)
        self._diag_lbl.setStyleSheet("color: #94a3b8; font-size: 10px; background: #10141d; padding: 6px; border-radius: 4px; border: none;")
        self._diag_lbl.hide()
        root.addWidget(self._diag_lbl)

    def _toggle_details(self):
        self._details_visible = not self._details_visible
        self._diag_lbl.setVisible(self._details_visible)
        self._det_btn.setText("▾ Details" if self._details_visible else "▸ Details")

    def mouseDoubleClickEvent(self, event):
        st = self.task.get("status", "")
        pname = self.task["person_name"]
        if st in ("Running", "Preparing", "Paused", "Cooling Break"):
            self.action_open_scan.emit(pname)
        elif st in ("Completed", "Completed with Pending Review") and self._total_pending > 0:
            self.action_review_pending.emit(pname)
        else:
            self.action_open_gallery.emit(pname)
        super().mouseDoubleClickEvent(event)


class TaskManagerView(QWidget):
    """Responsive Local AI Task Manager with Card View, Optional Table View & Shared Control."""

    status_message = Signal(str)
    open_person_gallery = Signal(str)
    open_active_scan = Signal(str)
    open_pending_review = Signal(str)
    open_online_tm = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._scheduler = get_task_scheduler()
        self._settings = Settings.load()
        self._tasks: List[Dict[str, Any]] = []
        self._view_mode = "cards"  # 'cards' (default) | 'table'

        self._scheduler.signals.queue_changed.connect(self.refresh)
        self._scheduler.signals.task_progress.connect(self._on_task_progress)
        self._scheduler.signals.review_changed.connect(lambda *_: self.refresh())
        self._scheduler.signals.break_tick.connect(self._on_break_tick)
        self._scheduler.signals.break_ended.connect(self._on_break_ended)
        self._scheduler.signals.status_message.connect(self.status_message.emit)

        self._refresh_timer = QTimer(self)
        self._refresh_timer.setInterval(400)
        self._refresh_timer.setSingleShot(True)
        self._refresh_timer.timeout.connect(self.refresh)

        self._setup_ui()

    def _setup_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 10, 14, 10)
        root.setSpacing(8)

        # Header + Dashboard Summary Pills
        hdr = QHBoxLayout()
        title = QLabel("AI Task Manager")
        title.setStyleSheet("font-size: 22px; font-weight: 700;")
        hdr.addWidget(title)
        hdr.addStretch()
        btn_online_tm = QPushButton("Online Task Manager")
        btn_online_tm.clicked.connect(self.open_online_tm.emit)
        hdr.addWidget(btn_online_tm)
        self._summary_lbl = QLabel("")
        self._summary_lbl.setStyleSheet("color: #BDB76B; font-size: 12px;")
        hdr.addWidget(self._summary_lbl)
        root.addLayout(hdr)

        # Clean Responsive Primary Toolbar (fits cleanly at 1366x768!)
        tb = QHBoxLayout()
        tb.setSpacing(6)
        self._btn_add = QPushButton("➕ Add Task")
        self._btn_add.clicked.connect(self._add_single_task)
        tb.addWidget(self._btn_add)

        self._btn_add_multi = QPushButton("👥 Add Multiple")
        self._btn_add_multi.clicked.connect(self._add_multiple_tasks)
        tb.addWidget(self._btn_add_multi)

        self._btn_add_ready = QPushButton("⚡ Add Ready")
        self._btn_add_ready.clicked.connect(self._add_all_ready)
        tb.addWidget(self._btn_add_ready)

        self._btn_start = QPushButton("▶ Start Queue")
        self._btn_start.setObjectName("primary")
        self._btn_start.clicked.connect(self._start_queue)
        tb.addWidget(self._btn_start)

        self._btn_pause = QPushButton("⏸ Pause")
        self._btn_pause.clicked.connect(self._scheduler.pause_queue)
        tb.addWidget(self._btn_pause)

        self._btn_resume = QPushButton("▶ Resume")
        self._btn_resume.clicked.connect(self._scheduler.resume_queue)
        tb.addWidget(self._btn_resume)

        tb.addStretch()

        self._btn_view_toggle = QPushButton("☰ Table View")
        self._btn_view_toggle.clicked.connect(self._toggle_view_mode)
        tb.addWidget(self._btn_view_toggle)

        self._btn_settings = QPushButton("⚙ Settings")
        self._btn_settings.setCheckable(True)
        self._btn_settings.toggled.connect(self._toggle_settings_panel)
        tb.addWidget(self._btn_settings)

        self._btn_more = QPushButton("More Actions ▾")
        more_menu = QMenu(self)
        more_menu.addAction("🕒 Schedule Start", self._schedule_start)
        more_menu.addAction("▲ Move Selected Up", lambda: self._move_selected(-1))
        more_menu.addAction("▼ Move Selected Down", lambda: self._move_selected(1))
        more_menu.addSeparator()
        more_menu.addAction("↻ Retry Failed", self._retry_failed)
        more_menu.addAction("✕ Cancel Selected", self._cancel_selected)
        more_menu.addAction("🗑 Remove Selected", self._remove_selected)
        more_menu.addAction("🧹 Clear Completed History", self._clear_completed)
        more_menu.addSeparator()
        more_menu.addAction("📋 View Task Logs", self._view_logs)
        more_menu.addAction("🌅 Morning Review Centre", self._open_morning_review)
        more_menu.addAction("📄 Overnight Report", self._show_overnight_report)
        more_menu.addSeparator()
        more_menu.addAction("🩺 Recheck All People (Background)", self._start_recheck_all_people)
        more_menu.addAction("🔍 Preview & Clean Recheck Results…", self._preview_recheck_cleanup)
        more_menu.addAction("🧩 Unresolved Detections Review…", self._open_unresolved_review_dialog)
        more_menu.addAction("👥 Scan Multiple People (Batched)…", self._open_multi_person_scan_dialog)
        more_menu.addSeparator()
        more_menu.addAction("⚖ Auto Assign All / Rebalance Queued", self._rebalance_queued)
        more_menu.addAction("↺ Return Selected to Automatic", self._return_selected_auto)
        more_menu.addAction("🔍 Global Pending Review Manager…", self._open_global_review_mgr)
        more_menu.addAction("⚙ Scan Configuration…", self._open_scan_config_dlg)
        more_menu.addAction("⚡ Operations Center & Diagnostics…", self._open_ops_center)
        more_menu.addSeparator()
        more_menu.addAction("🌐 Online Task Manager…", self._open_online_tm_dialog)
        self._btn_more.setMenu(more_menu)
        tb.addWidget(self._btn_more)
        root.addLayout(tb)

        # Distributed Cluster Overview Banner
        cluster_card = QFrame()
        cluster_card.setObjectName("card")
        c_lay = QVBoxLayout(cluster_card)
        c_lay.setContentsMargins(12, 8, 12, 8)
        c_lay.setSpacing(2)
        self._cluster_lbl = QLabel("Cluster: Loading…")
        self._cluster_lbl.setWordWrap(True)
        self._cluster_lbl.setStyleSheet("font-size: 12px; color: #FDFBD4;")
        self._cluster_devs_lbl = QLabel("")
        self._cluster_devs_lbl.setWordWrap(True)
        self._cluster_devs_lbl.setStyleSheet("font-size: 11px; color: #BDB76B;")
        c_lay.addWidget(self._cluster_lbl)
        c_lay.addWidget(self._cluster_devs_lbl)
        root.addWidget(cluster_card)

        # Expandable Processing Settings Panel (hidden by default)
        self._settings_frame = QFrame()
        self._settings_frame.setObjectName("card")
        sf_lay = QHBoxLayout(self._settings_frame)
        sf_lay.setSpacing(8)
        sf_lay.addWidget(QLabel("Work (min):"))
        self._work_spin = QSpinBox()
        self._work_spin.setRange(5, 720)
        self._work_spin.setValue(self._settings.cooling_work_minutes)
        self._work_spin.valueChanged.connect(self._save_settings)
        sf_lay.addWidget(self._work_spin)

        sf_lay.addWidget(QLabel("Break (min):"))
        self._break_spin = QSpinBox()
        self._break_spin.setRange(1, 60)
        self._break_spin.setValue(self._settings.cooling_break_minutes)
        self._break_spin.valueChanged.connect(self._save_settings)
        sf_lay.addWidget(self._break_spin)

        self._chk_between = QCheckBox("Break between tasks")
        self._chk_between.setChecked(self._settings.break_between_tasks)
        self._chk_between.toggled.connect(self._save_settings)
        sf_lay.addWidget(self._chk_between)

        self._chk_inhibit = QCheckBox("Prevent sleep")
        self._chk_inhibit.setChecked(self._settings.prevent_sleep_during_tasks)
        self._chk_inhibit.toggled.connect(self._save_settings)
        sf_lay.addWidget(self._chk_inhibit)

        sf_lay.addWidget(QLabel("Simultaneous:"))
        self._conc_combo = QComboBox()
        self._conc_combo.addItem("1 task", 1)
        self._conc_combo.addItem("2 tasks", 2)
        self._conc_combo.addItem("3 tasks", 3)
        self._conc_combo.setCurrentIndex(max(0, min(2, self._settings.task_concurrency - 1)))
        self._conc_combo.currentIndexChanged.connect(self._save_settings)
        sf_lay.addWidget(self._conc_combo)

        hw_lbl = QLabel("Limits: i3-10100 · 8 GB RAM · 2-worker pool")
        hw_lbl.setStyleSheet("color: #64748b; font-size: 11px; border: none;")
        sf_lay.addWidget(hw_lbl)
        sf_lay.addStretch()
        self._settings_frame.hide()
        root.addWidget(self._settings_frame)

        # Cooling Break Banner
        self._break_frame = QFrame()
        self._break_frame.setStyleSheet(
            "QFrame { background: #1e293b; border: 1px solid #38bdf8; border-radius: 6px; padding: 6px; }"
        )
        bf_lay = QHBoxLayout(self._break_frame)
        self._break_lbl = QLabel("❄ Cooling Break Active")
        self._break_lbl.setStyleSheet("color: #bae6fd; font-weight: bold; border: none;")
        bf_lay.addWidget(self._break_lbl)
        b_skip = QPushButton("⏭ Skip Break")
        b_skip.clicked.connect(self._scheduler.skip_break)
        bf_lay.addWidget(b_skip)
        b_ext = QPushButton("+5m Extend Break")
        b_ext.clicked.connect(lambda: self._scheduler.extend_break(300))
        bf_lay.addWidget(b_ext)
        bf_lay.addStretch()
        self._break_frame.hide()
        root.addWidget(self._break_frame)

        # Card View (Default)
        self._cards_scroll = QScrollArea()
        self._cards_scroll.setWidgetResizable(True)
        self._cards_scroll.setStyleSheet("border: none; background: transparent;")
        self._cards_container = QWidget()
        self._cards_layout = QVBoxLayout(self._cards_container)
        self._cards_layout.setContentsMargins(2, 2, 2, 2)
        self._cards_layout.setSpacing(8)
        self._cards_scroll.setWidget(self._cards_container)
        root.addWidget(self._cards_scroll, 1)

        # Optional Detailed Table View
        cols = [
            "#", "Person", "Priority", "Status", "Progress",
            "Pending (Task / Total)", "Scheduled", "Device",
        ]
        self._table = QTableWidget(0, len(cols))
        self._table.setHorizontalHeaderLabels(cols)
        self._table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self._table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self._table.doubleClicked.connect(self._on_table_double_click)
        self._table.hide()
        root.addWidget(self._table, 1)

    def _toggle_settings_panel(self, checked: bool):
        self._settings_frame.setVisible(checked)

    def _toggle_view_mode(self):
        if self._view_mode == "cards":
            self._view_mode = "table"
            self._btn_view_toggle.setText("🗂 Card View")
            self._cards_scroll.hide()
            self._table.show()
        else:
            self._view_mode = "cards"
            self._btn_view_toggle.setText("☰ Table View")
            self._table.hide()
            self._cards_scroll.show()
        self.refresh()

    def _save_settings(self):
        self._settings.cooling_work_minutes = self._work_spin.value()
        self._settings.cooling_break_minutes = self._break_spin.value()
        self._settings.break_between_tasks = self._chk_between.isChecked()
        self._settings.prevent_sleep_during_tasks = self._chk_inhibit.isChecked()
        self._settings.task_concurrency = int(self._conc_combo.currentData() or 1)
        self._settings.save()

    def refresh(self):
        self._tasks = self._scheduler.get_all_tasks()
        pend_map = self._scheduler.get_all_pending_counts()

        running = sum(1 for t in self._tasks if t["status"] in ("Running", "Preparing", "Paused", "Cooling Break"))
        queued = sum(1 for t in self._tasks if t["status"] in ("Queued", "Scheduled"))
        done = sum(1 for t in self._tasks if t["status"] in ("Completed", "Completed with Pending Review"))
        awaiting = sum(1 for t in self._tasks if t["status"] == "Awaiting Profile Verification")
        failed = sum(1 for t in self._tasks if t["status"] in ("Failed", "Interrupted"))
        tot_pend = sum(pend_map.values())

        self._summary_lbl.setText(
            f"Total: {len(self._tasks)}  |  Running: {running}  |  Queued: {queued}  |  "
            f"Completed: {done}  |  Awaiting Verification: {awaiting}  |  "
            f"Failed/Int: {failed}  |  Total Pending Review: {tot_pend}"
        )

        try:
            from ...services.distributed_scheduler_service import get_distributed_overview
            ov = get_distributed_overview()
            eta_s = f"{ov['estimated_queue_eta_sec']:.0f}s" if ov["estimated_queue_eta_sec"] > 0 else "—"
            self._cluster_lbl.setText(
                f"Computers: {ov['total_computers']}  ·  Free Slots: {ov['free_slots']}/{ov['total_slots']}  ·  "
                f"Busy: {ov['busy_computers']}  ·  Idle: {ov['idle_computers']}  ·  "
                f"Cooling: {ov['cooling_computers']}  ·  Offline: {ov['offline_computers']}  ·  "
                f"Speed: {ov['combined_speed_fps']:.1f}/s  ·  Queue ETA: {eta_s}"
            )
            d_parts = []
            for d in ov["devices"]:
                cool = f" (Cooling {d['cooling_remaining_sec']}s)" if d["cooling_remaining_sec"] > 0 else ""
                d_parts.append(f"{d['device_name']}: {d['state']}{cool} [Now: {d['current_task']} | Next: {d['next_task']}]")
            self._cluster_devs_lbl.setText("   •   ".join(d_parts))
        except Exception:
            pass

        if self._view_mode == "cards":
            self._rebuild_cards(pend_map)
        else:
            self._rebuild_table(pend_map)

    def _rebuild_cards(self, pend_map: Dict[str, int]):
        if not hasattr(self, "_expanded_task_ids"):
            self._expanded_task_ids = set()
        for i in range(self._cards_layout.count()):
            w = self._cards_layout.itemAt(i).widget()
            if w is not None and hasattr(w, "task_id"):
                if getattr(w, "_details_expanded", False):
                    self._expanded_task_ids.add(w.task_id)
                else:
                    self._expanded_task_ids.discard(w.task_id)
        while self._cards_layout.count():
            it = self._cards_layout.takeAt(0)
            w = it.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()

        sections = [
            ("⚡ Active Tasks", [t for t in self._tasks if t["status"] in ("Running", "Preparing", "Paused", "Cooling Break")]),
            ("📋 Queued Tasks", [t for t in self._tasks if t["status"] in ("Queued", "Scheduled")]),
            ("✅ Completed Tasks", [t for t in self._tasks if t["status"] in ("Completed", "Completed with Pending Review")]),
            ("⚠ Failed or Interrupted Tasks", [t for t in self._tasks if t["status"] in ("Failed", "Interrupted", "Awaiting Profile Verification", "Cancelled")]),
        ]
        for sec_title, items in sections:
            if not items:
                continue
            lbl = QLabel(f"{sec_title} ({len(items)})")
            lbl.setStyleSheet("font-size: 13px; font-weight: bold; color: #93c5fd; margin-top: 4px;")
            self._cards_layout.addWidget(lbl)
            for t in items:
                live = self._scheduler.get_live_task_stats(t["task_id"])
                card = TaskCard(t, live, pend_map.get(t["person_name"], 0))
                card.action_open_gallery.connect(self.open_person_gallery.emit)
                card.action_open_scan.connect(self.open_active_scan.emit)
                card.action_review_pending.connect(self.open_pending_review.emit)
                card.action_pause_resume.connect(self._on_card_pause_resume)
                card.action_cancel.connect(self._scheduler.cancel_task)
                card.action_retry.connect(self._scheduler.retry_task)
                card.action_move.connect(self._scheduler.move_task)
                card.action_priority.connect(self._change_task_priority)
                card.action_migrate.connect(self._migrate_task_dialog)
                card.action_logs.connect(self._view_logs_for)
                card.action_return_auto.connect(self._return_task_auto)
                card.action_repair_profile.connect(self._repair_person_profile)
                card.action_failed_files.connect(self._view_failed_files)
                card.action_export_logs.connect(self._export_diagnostic_logs)
                self._cards_layout.addWidget(card)

        if not self._tasks:
            empty = QLabel("No AI tasks queued. Click 'Add Task' or 'Add Ready' to start.")
            empty.setStyleSheet("color: #64748b; font-size: 13px; padding: 24px;")
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self._cards_layout.addWidget(empty)
        self._cards_layout.addStretch()

    def _rebuild_table(self, pend_map: Dict[str, int]):
        self._table.setRowCount(len(self._tasks))
        for r, t in enumerate(self._tasks):
            tot = t["total_work"] or 0
            done = t["completed_work"] or 0
            prog_txt = f"{done}/{tot} ({int(done * 100 / tot)}%)" if tot > 0 else "—"
            tot_p = pend_map.get(t["person_name"], 0)
            vals = [
                str(t["queue_pos"]), t["person_name"], str(t["priority"]), t["status"],
                prog_txt, f"{t['pending_review_count']} / {tot_p}",
                t["scheduled_start"] or "Immediate", t["execution_device"],
            ]
            for c, v in enumerate(vals):
                self._table.setItem(r, c, QTableWidgetItem(v))

    def _on_task_progress(self, tid: str, d: dict):
        if not self._refresh_timer.isActive():
            self._refresh_timer.start()

    def _on_card_pause_resume(self, tid: str, status: str):
        if status == "Paused":
            self._scheduler.resume_task(tid)
        else:
            self._scheduler.pause_task(tid)

    def _change_task_priority(self, tid: str):
        pri, ok = QInputDialog.getInt(self, "Task Priority", "Priority (1 = highest, 10 = lowest):", 5, 1, 10)
        if ok:
            self._scheduler.set_task_priority(tid, pri)

    def _migrate_task_dialog(self, tid: str):
        from ...services.device_manager_service import get_device_manager
        dm = get_device_manager()
        devs = [d for d in dm.get_all_devices() if d.get("status") == "Online" and int(d.get("enabled", 1)) == 1]
        if not devs:
            QMessageBox.information(self, "No Devices", "No online devices available.")
            return
        labels = [f"{d['device_name']} ({d['device_id']})" for d in devs]
        choice, ok = QInputDialog.getItem(self, "Move Task to Device", "Target Device:", labels, 0, False)
        if ok and choice:
            idx = labels.index(choice)
            self._scheduler.migrate_task_to_device(tid, devs[idx]["device_id"])

    def _on_table_double_click(self):
        rows = sorted({i.row() for i in self._table.selectedIndexes()})
        if not rows:
            return
        t = self._tasks[rows[0]]
        if t["status"] in ("Running", "Preparing", "Paused", "Cooling Break"):
            self.open_active_scan.emit(t["person_name"])
        else:
            self.open_person_gallery.emit(t["person_name"])

    def _selected_task_ids(self) -> List[str]:
        rows = sorted({i.row() for i in self._table.selectedIndexes()})
        return [self._tasks[r]["task_id"] for r in rows if 0 <= r < len(self._tasks)]

    def _add_single_task(self):
        from ...services.distributed_scheduler_service import get_distributed_overview
        summaries = get_all_people_profile_summaries()
        names = [s["person_name"] for s in summaries if (s["photos"] + s["videos"]) > 0]
        if not names:
            return
        ov = get_distributed_overview()
        dlg = QDialog(self)
        dlg.setWindowTitle("Add AI Task")
        dlg.resize(420, 260)
        lay = QVBoxLayout(dlg)
        lay.addWidget(QLabel("Person:"))
        cb_p = QComboBox()
        cb_p.addItems(names)
        lay.addWidget(cb_p)
        lay.addWidget(QLabel("Assign Device:"))
        cb_d = QComboBox()
        cb_d.addItem("Automatic — Best Available Device", "automatic")
        for d in ov["devices"]:
            cb_d.addItem(f"{d['device_name']} ({d['state']}, {d['slots_used']}/{d['slots_total']})", d["device_id"])
        lay.addWidget(cb_d)
        lay.addWidget(QLabel("Assignment Policy:"))
        cb_pol = QComboBox()
        cb_pol.addItem("Automatic (Any eligible device)", "automatic")
        cb_pol.addItem("Preferred Device (Fallback if offline)", "preferred")
        cb_pol.addItem("Locked Device (Strict)", "locked")
        lay.addWidget(cb_pol)
        btns = QHBoxLayout()
        b_ok = QPushButton("Add to Queue")
        b_ok.setObjectName("primary")
        b_can = QPushButton("Cancel")
        btns.addStretch()
        btns.addWidget(b_ok)
        btns.addWidget(b_can)
        lay.addLayout(btns)
        b_ok.clicked.connect(dlg.accept)
        b_can.clicked.connect(dlg.reject)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            did = cb_d.currentData()
            pol = "automatic" if did == "automatic" else cb_pol.currentData()
            self._scheduler.enqueue_task(
                cb_p.currentText(),
                assignment_policy=pol,
                preferred_device_id=None if did == "automatic" else did,
            )

    def _rebalance_queued(self):
        from ...services.distributed_scheduler_service import rebalance_queued_tasks
        cnt = rebalance_queued_tasks()
        self.refresh()
        QMessageBox.information(self, "Queue Rebalanced", f"Returned {cnt} non-locked queued task(s) to Automatic allocation.")

    def _return_selected_auto(self):
        from ...services.distributed_scheduler_service import set_task_assignment
        tids = self._selected_task_ids()
        for tid in tids:
            set_task_assignment(tid, policy="automatic")
        self.refresh()

    def _open_global_review_mgr(self):
        from ..dialogs.pending_review_manager_dialog import GlobalPendingReviewDialog
        dlg = GlobalPendingReviewDialog(self)
        dlg.open_person_review.connect(lambda p: (dlg.accept(), self.open_pending_review.emit(p)))
        dlg.exec()
        self.refresh()

    def _open_ops_center(self):
        from ..dialogs.operations_center_dialog import OperationsCenterDialog
        dlg = OperationsCenterDialog(self)
        dlg.show()
        self._ops_dlg = dlg

    def _open_scan_config_dlg(self):
        from ..dialogs.scan_config_dialog import ScanConfigDialog
        summaries = get_all_people_profile_summaries()
        names = [s["person_name"] for s in summaries if (s["photos"] + s["videos"]) > 0]
        if not names:
            return
        choice, ok = QInputDialog.getItem(self, "Scan Configuration", "Person:", names, 0, False)
        if not ok or not choice:
            return
        dlg = ScanConfigDialog(choice, self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            cfg = dlg.get_config()
            self._scheduler.enqueue_task(
                choice,
                priority=cfg["priority"],
                assignment_policy=cfg["assignment_policy"],
                preferred_device_id=cfg["preferred_device_id"],
            )
            self._scheduler.start_queue()
            self.refresh()

    def _return_task_auto(self, tid: str):
        from ...services.distributed_scheduler_service import set_task_assignment
        set_task_assignment(tid, policy="automatic")
        self._scheduler.retry_task(tid)
        self.refresh()

    def _repair_person_profile(self, person_name: str):
        from ..dialogs.profile_health_dialog import ProfileHealthDialog
        dlg = ProfileHealthDialog(person_name, self)
        dlg.exec()
        self.refresh()

    def _view_failed_files(self, tid: str):
        from ...core.database import get_db
        with get_db(readonly=True) as conn:
            corrupt = conn.execute(
                "SELECT path, status, error_detail, checked_at FROM media_health "
                "WHERE status IN ('Confirmed corruption', 'Suspected corruption', 'Missing') "
                "ORDER BY checked_at DESC LIMIT 100"
            ).fetchall()
            logs = conn.execute(
                "SELECT started_at, error_summary FROM ai_task_logs WHERE task_id = ? AND error_summary IS NOT NULL ORDER BY started_at DESC LIMIT 20",
                (tid,),
            ).fetchall()
        lines = [f"Task {tid} — Task Errors & Library Media Health Report", "=" * 54]
        if logs:
            lines.append("\nTask Error Summaries:")
            for r in logs:
                lines.append(f"  [{r[0]}] {r[1]}")
        if corrupt:
            lines.append("\nLibrary-Wide Media Health Issues (across library):")
        lines.append(f"\nMedia Health Issues ({len(corrupt)}):")
        if corrupt:
            for p, st, err, ts in corrupt:
                lines.append(f"  - [{st}] {p} ({ts}): {err or 'unreadable'}")
        else:
            lines.append("  None recorded.")
        dlg = QDialog(self)
        dlg.setWindowTitle(f"Failed & Corrupted Files — {tid}")
        dlg.resize(740, 440)
        lay = QVBoxLayout(dlg)
        te = QTextEdit()
        te.setReadOnly(True)
        te.setPlainText("\n".join(lines))
        lay.addWidget(te)
        b_ok = QPushButton("Close")
        b_ok.clicked.connect(dlg.accept)
        lay.addWidget(b_ok)
        dlg.exec()

    def _export_diagnostic_logs(self, tid: str):
        import json
        from ...core.database import get_db
        path, _ = QFileDialog.getSaveFileName(
            self, "Export Diagnostic Logs", f"photostudio_diag_{tid}.txt", "Text Files (*.txt);;All Files (*)"
        )
        if not path:
            return
        with get_db(readonly=True) as conn:
            t_row = conn.execute("SELECT * FROM ai_tasks WHERE task_id = ?", (tid,)).fetchone()
            logs = conn.execute("SELECT * FROM ai_task_logs WHERE task_id = ? ORDER BY started_at DESC LIMIT 50", (tid,)).fetchall()
            health = conn.execute(
                "SELECT path, status, error_detail, checked_at FROM media_health "
                "WHERE status != 'Healthy' ORDER BY checked_at DESC LIMIT 100"
            ).fetchall()
        payload = {
            "task": list(t_row) if t_row else None,
            "logs": [list(r) for r in logs],
            "media_health_issues": [list(r) for r in health],
        }
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(json.dumps(payload, indent=2, default=str))
        QMessageBox.information(self, "Diagnostic Logs Exported", f"Saved to:\n{path}")

    def _add_multiple_tasks(self):
        summaries = get_all_people_profile_summaries()
        dlg = QDialog(self)
        dlg.setWindowTitle("Add Multiple People to Queue")
        dlg.resize(420, 480)
        l = QVBoxLayout(dlg)
        lw = QListWidget()
        lw.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        for s in summaries:
            if (s["photos"] + s["videos"]) > 0:
                it = QListWidgetItem(f"{s['person_name']}  [{s['status']} · {s['photos']}p/{s['videos']}v]")
                it.setData(Qt.ItemDataRole.UserRole, s["person_name"])
                lw.addItem(it)
        l.addWidget(lw, 1)
        b = QPushButton("Add Selected to Queue")
        b.setObjectName("primary")
        b.clicked.connect(dlg.accept)
        l.addWidget(b)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            chosen = [it.data(Qt.ItemDataRole.UserRole) for it in lw.selectedItems()]
            if chosen:
                self._scheduler.enqueue_multiple(chosen)

    def _add_all_ready(self):
        tids = self._scheduler.enqueue_all_ready()
        QMessageBox.information(self, "Queue Updated", f"Queued {len(tids)} ready person profile(s).")

    def _schedule_start(self):
        summaries = get_all_people_profile_summaries()
        names = [s["person_name"] for s in summaries if (s["photos"] + s["videos"]) > 0]
        if not names:
            return
        dlg = QDialog(self)
        dlg.setWindowTitle("Schedule Future AI Task")
        l = QVBoxLayout(dlg)
        cb = QComboBox()
        cb.addItems(names)
        l.addWidget(QLabel("Person:"))
        l.addWidget(cb)
        dt = QDateTimeEdit(datetime.datetime.now() + datetime.timedelta(minutes=30))
        dt.setCalendarPopup(True)
        l.addWidget(QLabel("Start Time:"))
        l.addWidget(dt)
        b = QPushButton("Schedule Task")
        b.setObjectName("primary")
        b.clicked.connect(dlg.accept)
        l.addWidget(b)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            iso = dt.dateTime().toPython().isoformat(timespec="seconds")
            self._scheduler.enqueue_task(cb.currentText(), scheduled_start=iso)

    def _start_queue(self):
        self._save_settings()
        self._scheduler.start_queue()

    def _move_selected(self, delta: int):
        for tid in self._selected_task_ids():
            self._scheduler.move_task(tid, delta)

    def _cancel_selected(self):
        for tid in self._selected_task_ids():
            self._scheduler.cancel_task(tid)

    def _retry_failed(self):
        for t in self._tasks:
            if t["status"] in ("Failed", "Interrupted", "Cancelled", "Awaiting Profile Verification"):
                self._scheduler.retry_task(t["task_id"])

    def _remove_selected(self):
        for tid in self._selected_task_ids():
            self._scheduler.remove_task(tid)

    def _clear_completed(self):
        n = self._scheduler.clear_completed_tasks()
        self.status_message.emit(f"Cleared {n} completed task history row(s); pending review preserved.")

    def _view_logs_for(self, tid: str):
        logs = self._scheduler.get_task_logs(task_id=tid, limit=50)
        self._show_logs_dialog(logs)

    def _view_logs(self):
        tids = self._selected_task_ids()
        logs = self._scheduler.get_task_logs(task_id=tids[0] if tids else None, limit=50)
        self._show_logs_dialog(logs)

    def _show_logs_dialog(self, logs: List[Dict[str, Any]]):
        dlg = QDialog(self)
        dlg.setWindowTitle("AI Task Logs")
        dlg.resize(760, 460)
        l = QVBoxLayout(dlg)
        te = QTextEdit()
        te.setReadOnly(True)
        lines = [
            f"[{x['started_at']}] {x['person_name']} ({x['task_id']}): "
            f"files={x['files_processed']} (cached={x['cached_reused']}, new={x['newly_extracted']}), "
            f"auto={x['auto_assigned']}, review={x['pending_review']}, fail={x['failures']}, "
            f"RAM={x['peak_ram_mb']}MB, dur={x['duration_sec']}s  {x['recovery_event'] or x['error_summary'] or ''}"
            for x in logs
        ]
        te.setPlainText("\n".join(lines) or "No task logs yet.")
        l.addWidget(te, 1)
        b = QPushButton("Close")
        b.clicked.connect(dlg.accept)
        l.addWidget(b)
        dlg.exec()

    def _open_morning_review(self):
        dlg = ConsolidatedReviewDialog(parent=None)
        dlg.open_person_review.connect(self.open_pending_review.emit)
        dlg.show()
        self._morning_dlg = dlg

    def _start_recheck_all_people(self):
        res = self._scheduler.start_recheck_all_people(priority=2)
        self.refresh()
        QMessageBox.information(
            self,
            "Global Recheck Scheduled",
            f"Background task '{res.get('task_id')}' ({res.get('status')}) is auditing profiles and rechecking all albums.",
        )

    def _open_multi_person_scan_dialog(self):
        with get_db(readonly=True) as conn:
            people = [
                r[0] for r in conn.execute(
                    "SELECT DISTINCT person_name FROM person_face_refs WHERE status='verified' ORDER BY person_name COLLATE NOCASE"
                ).fetchall()
            ]
        if not people:
            QMessageBox.information(self, "No Verified Profiles", "Verify at least one person profile first.")
            return
        dlg = QDialog(self)
        dlg.setWindowTitle("Scan Multiple People (Unified Batched Scan)")
        dlg.resize(420, 480)
        lay = QVBoxLayout(dlg)
        lay.addWidget(QLabel("Select verified people to scan together in a single library pass:"))
        lst = QListWidget()
        lst.setSelectionMode(QAbstractItemView.SelectionMode.MultiSelection)
        for p in people:
            lst.addItem(p)
        lay.addWidget(lst, 1)
        row = QHBoxLayout()
        b_all = QPushButton("Select All")
        b_all.clicked.connect(lst.selectAll)
        b_go = QPushButton("Start Batched Scan")
        b_go.setObjectName("primary")
        b_cancel = QPushButton("Cancel")
        row.addWidget(b_all)
        row.addStretch()
        row.addWidget(b_go)
        row.addWidget(b_cancel)
        lay.addLayout(row)

        def _go():
            sel = [it.text() for it in lst.selectedItems()]
            if not sel:
                QMessageBox.information(dlg, "Select People", "Select at least one person.")
                return
            res = self._scheduler.start_multi_person_scan(sel, priority=2)
            self.refresh()
            dlg.accept()
            QMessageBox.information(self, "Multi-Person Scan Started", f"Started batched task '{res.get('task_id')}' for {len(sel)} people.")

        b_go.clicked.connect(_go)
        b_cancel.clicked.connect(dlg.accept)
        dlg.exec()

    def _open_unresolved_review_dialog(self):
        from ...core.config import SOURCE_DIR
        from ...services.person_ai_service import _get_or_compute_media_faces_unlocked
        from ...services.profile_repair_service import get_unresolved_detections, safe_remove_album_associations
        from PySide6.QtGui import QPixmap

        rows = get_unresolved_detections(limit=300)
        dlg = QDialog(self)
        dlg.setWindowTitle("Unresolved Face Detections Review")
        dlg.resize(980, 560)
        lay = QVBoxLayout(dlg)
        lay.addWidget(QLabel(
            f"Showing {len(rows)} unresolved ('Face not detectable') associations. "
            "Never remove an association solely because detection failed — inspect original media first."
        ))
        mid = QHBoxLayout()
        tbl = QTableWidget(len(rows), 3)
        tbl.setHorizontalHeaderLabels(["Person", "File", "Last Checked"])
        tbl.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        for i, r in enumerate(rows):
            tbl.setItem(i, 0, QTableWidgetItem(r["person_name"]))
            tbl.setItem(i, 1, QTableWidgetItem(r["path"]))
            tbl.setItem(i, 2, QTableWidgetItem(r["checked_at"][:16]))
        tbl.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        mid.addWidget(tbl, 2)

        prev = QLabel("Select a row to inspect original media")
        prev.setAlignment(Qt.AlignmentFlag.AlignCenter)
        prev.setMinimumSize(300, 300)
        mid.addWidget(prev, 1)
        lay.addLayout(mid, 1)

        def _on_sel():
            sel = tbl.currentRow()
            if sel < 0 or sel >= len(rows):
                return
            p = SOURCE_DIR / rows[sel]["path"]
            if p.is_file():
                pm = QPixmap(str(p))
                if not pm.isNull():
                    prev.setPixmap(pm.scaled(290, 290, Qt.AspectRatioMode.KeepAspectRatio))
                else:
                    prev.setText(f"Video / Non-image file:\n{p.name}")

        tbl.itemSelectionChanged.connect(_on_sel)
        btns = QHBoxLayout()
        b_keep = QPushButton("Confirm & Keep Association")
        b_reproc = QPushButton("Reprocess Thoroughly")
        b_rm = QPushButton("Remove (Approval)")
        b_close = QPushButton("Close")
        btns.addWidget(b_keep)
        btns.addWidget(b_reproc)
        btns.addWidget(b_rm)
        btns.addStretch()
        btns.addWidget(b_close)
        lay.addLayout(btns)

        def _keep():
            sel = tbl.currentRow()
            if sel < 0:
                return
            it = rows[sel]
            with get_db() as conn:
                conn.execute(
                    "UPDATE album_recheck_results SET classification='Verified correct' WHERE person_name=? AND path=?",
                    (it["person_name"], it["path"]),
                )
            QMessageBox.information(dlg, "Kept", f"Confirmed {it['person_name']} association.")

        def _reproc():
            sel = tbl.currentRow()
            if sel < 0:
                return
            it = rows[sel]
            import threading
            from PySide6.QtCore import QTimer

            def _worker():
                try:
                    with get_db(readonly=True) as conn:
                        mr = conn.execute("SELECT id, kind, COALESCE(stamp,0), COALESCE(size,0) FROM media WHERE path=?", (it["path"],)).fetchone()
                    if mr:
                        faces, _ = _get_or_compute_media_faces_unlocked(mr[0], it["path"], mr[1], mr[2], mr[3], force_reextract=True)
                        usable = sum(1 for f in faces if f.get("quality_ok"))
                        QTimer.singleShot(0, lambda: QMessageBox.information(dlg, "Reprocessed", f"Found {len(faces)} face(s), {usable} usable."))
                except Exception as e:
                    QTimer.singleShot(0, lambda err=str(e): QMessageBox.warning(dlg, "Reprocess Failed", err))

            threading.Thread(target=_worker, daemon=True).start()

        def _rm():
            sel = tbl.currentRow()
            if sel < 0:
                return
            it = rows[sel]
            if QMessageBox.question(dlg, "Confirm Removal", f"Remove {it['person_name']} association for {it['path']}?") == QMessageBox.StandardButton.Yes:
                safe_remove_album_associations(it["person_name"], [it["path"]])
                tbl.removeRow(sel)

        b_keep.clicked.connect(_keep)
        b_reproc.clicked.connect(_reproc)
        b_rm.clicked.connect(_rm)
        b_close.clicked.connect(dlg.accept)
        dlg.exec()

    def _preview_recheck_cleanup(self):
        from ...core.config import SOURCE_DIR
        from ...services.profile_repair_service import (
            get_global_recheck_preview,
            reassign_album_association,
            safe_remove_album_associations,
            undo_album_association_removal,
        )
        from PySide6.QtGui import QPixmap

        rows = get_global_recheck_preview(limit=500)
        dlg = QDialog(self)
        dlg.setWindowTitle("Global Recheck Preview — Flagged Album Matches")
        dlg.resize(1040, 600)
        lay = QVBoxLayout(dlg)
        info = QLabel(
            f"Found {len(rows)} flagged album association(s). Click a row to preview original photo & detected face crop. "
            "Quarantine or reassign safely (originals are never deleted)."
        )
        info.setWordWrap(True)
        lay.addWidget(info)

        mid = QHBoxLayout()
        tbl = QTableWidget(len(rows), 5)
        tbl.setHorizontalHeaderLabels(["Person", "Classification", "Score", "Competing", "File"])
        tbl.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        tbl.setSelectionMode(QAbstractItemView.SelectionMode.MultiSelection)
        for i, r in enumerate(rows):
            tbl.setItem(i, 0, QTableWidgetItem(r["person_name"]))
            tbl.setItem(i, 1, QTableWidgetItem(r["classification"]))
            tbl.setItem(i, 2, QTableWidgetItem(f"{r['new_score']:.2f}"))
            tbl.setItem(i, 3, QTableWidgetItem(f"{r['competing_person']} ({r['competing_score']:.2f})" if r["competing_person"] else "—"))
            tbl.setItem(i, 4, QTableWidgetItem(r["path"]))
        tbl.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        mid.addWidget(tbl, 3)

        prev_box = QFrame()
        prev_box.setObjectName("card")
        prev_lay = QVBoxLayout(prev_box)
        orig_lbl = QLabel("Select a row to preview photo")
        orig_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        orig_lbl.setFixedSize(240, 200)
        crop_lbl = QLabel("Face crop")
        crop_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        crop_lbl.setFixedSize(140, 140)
        prev_lay.addWidget(QLabel("Original Photo:"))
        prev_lay.addWidget(orig_lbl)
        prev_lay.addWidget(QLabel("Detected Face Crop:"))
        prev_lay.addWidget(crop_lbl)
        prev_lay.addStretch()
        mid.addWidget(prev_box, 1)
        lay.addLayout(mid, 1)

        def _on_row_changed():
            sel = sorted({idx.row() for idx in tbl.selectedIndexes()})
            if not sel:
                return
            item = rows[sel[0]]
            p = SOURCE_DIR / item["path"]
            if p.is_file():
                pm = QPixmap(str(p))
                if not pm.isNull():
                    orig_lbl.setPixmap(pm.scaled(236, 196, Qt.AspectRatioMode.KeepAspectRatio))
            with get_db(readonly=True) as conn:
                crow = conn.execute(
                    "SELECT crop_path FROM face_embeddings WHERE path=? AND crop_path IS NOT NULL LIMIT 1",
                    (item["path"],),
                ).fetchone()
            from pathlib import Path
            if crow and crow[0] and Path(crow[0]).is_file():
                cpm = QPixmap(crow[0])
                if not cpm.isNull():
                    crop_lbl.setPixmap(cpm.scaled(136, 136, Qt.AspectRatioMode.KeepAspectRatio))
            else:
                crop_lbl.setText("No face crop cached")

        tbl.itemSelectionChanged.connect(_on_row_changed)

        btns = QHBoxLayout()
        b_rm = QPushButton("Quarantine Selected Matches")
        b_reassign = QPushButton("Reassign Selected…")
        b_undo = QPushButton("Undo Cleanup for Selected Person")
        b_close = QPushButton("Close")
        btns.addWidget(b_rm)
        btns.addWidget(b_reassign)
        btns.addWidget(b_undo)
        btns.addStretch()
        btns.addWidget(b_close)
        lay.addLayout(btns)

        def _do_remove():
            sel_rows = sorted({idx.row() for idx in tbl.selectedIndexes()})
            if not sel_rows:
                QMessageBox.information(dlg, "Select Rows", "Select one or more rows first.")
                return
            by_person: Dict[str, List[str]] = {}
            for r_i in sel_rows:
                item = rows[r_i]
                by_person.setdefault(item["person_name"], []).append(item["path"])
            total_rm = 0
            for pn, paths in by_person.items():
                res = safe_remove_album_associations(pn, paths)
                total_rm += int(res.get("removed", 0))
            QMessageBox.information(dlg, "Cleanup Complete", f"Safely quarantined {total_rm} association(s).")
            dlg.accept()

        def _do_reassign():
            sel_rows = sorted({idx.row() for idx in tbl.selectedIndexes()})
            if not sel_rows:
                QMessageBox.information(dlg, "Select Rows", "Select one or more rows first.")
                return
            suggested = rows[sel_rows[0]].get("competing_person") or ""
            target_p, ok = QInputDialog.getText(dlg, "Reassign to Person", "Target person name:", text=suggested)
            if not ok or not target_p.strip():
                return
            by_person: Dict[str, List[str]] = {}
            for r_i in sel_rows:
                item = rows[r_i]
                by_person.setdefault(item["person_name"], []).append(item["path"])
            total_mv = 0
            for pn, paths in by_person.items():
                res = reassign_album_association(pn, target_p.strip(), paths)
                total_mv += int(res.get("reassigned", 0))
            QMessageBox.information(dlg, "Reassigned", f"Reassigned {total_mv} association(s) to {target_p.strip()}.")
            dlg.accept()

        def _do_undo():
            sel_rows = sorted({idx.row() for idx in tbl.selectedIndexes()})
            if not sel_rows:
                QMessageBox.information(dlg, "Select Person", "Select any row for the person to undo.")
                return
            pn = rows[sel_rows[0]]["person_name"]
            res = undo_album_association_removal(pn)
            QMessageBox.information(dlg, "Undo Complete", f"Restored {res.get('restored', 0)} association(s) for {pn}.")

        b_rm.clicked.connect(_do_remove)
        b_reassign.clicked.connect(_do_reassign)
        b_undo.clicked.connect(_do_undo)
        b_close.clicked.connect(dlg.accept)
        dlg.exec()

    def _open_online_tm_dialog(self):
        from ...services.online_task_server import (
            configure_tailscale_serve,
            get_online_task_server,
            get_tailscale_status,
            has_online_tm_password,
            install_controller_systemd_service,
            set_online_tm_password,
        )
        import shutil
        import subprocess
        import urllib.request
        import ssl as _ssl

        srv = get_online_task_server()
        dlg = QDialog(self)
        dlg.setWindowTitle("Online Task Manager & Private Remote Access Wizard")
        dlg.resize(780, 620)
        lay = QVBoxLayout(dlg)
        lay.setSpacing(10)

        hdr = QLabel("🌐 Online Task Manager & Tailscale Private Access")
        hdr.setStyleSheet("font-size: 16px; font-weight: bold;")
        lay.addWidget(hdr)

        status_lbl = QLabel()
        status_lbl.setWordWrap(True)
        lay.addWidget(status_lbl)

        url_edit = QLineEdit()
        url_edit.setReadOnly(True)
        lay.addWidget(url_edit)

        # Password & Server Controls
        srv_row = QHBoxLayout()
        btn_toggle = QPushButton()
        btn_pw = QPushButton("🔑 Set / Change Password")
        btn_revoke = QPushButton("🚫 Revoke All Sessions")
        btn_test = QPushButton("🩺 Test Endpoint")
        srv_row.addWidget(btn_toggle)
        srv_row.addWidget(btn_pw)
        srv_row.addWidget(btn_revoke)
        srv_row.addWidget(btn_test)
        lay.addLayout(srv_row)

        # Options
        s = Settings.load()
        chk_autostart = QCheckBox("Auto-start Online Task Manager when PhotoStudio launches")
        chk_autostart.setChecked(bool(s.online_tm_enabled))
        chk_bg = QCheckBox("Keep Controller & Online Task Manager running in background when window closes")
        chk_bg.setChecked(bool(s.controller_run_in_background))
        lay.addWidget(chk_autostart)
        lay.addWidget(chk_bg)

        def _save_opts():
            cur = Settings.load()
            cur.online_tm_enabled = chk_autostart.isChecked()
            cur.controller_run_in_background = chk_bg.isChecked()
            cur.save()
            self._settings = cur

        chk_autostart.toggled.connect(_save_opts)
        chk_bg.toggled.connect(_save_opts)

        # Tailscale & Mobile Setup Panel
        ts_box = QTextEdit()
        ts_box.setReadOnly(True)
        ts_box.setMinimumHeight(210)
        lay.addWidget(ts_box, 1)

        qr_lbl = QLabel()
        qr_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        qr_lbl.setMaximumHeight(160)
        lay.addWidget(qr_lbl)

        ts_row = QHBoxLayout()
        btn_ts_refresh = QPushButton("↻ Check Tailscale")
        btn_ts_serve = QPushButton("🔒 Configure Tailscale Serve (HTTPS)")
        btn_systemd = QPushButton("⚙ Install Background Service (systemd)")
        btn_close = QPushButton("Close")
        ts_row.addWidget(btn_ts_refresh)
        ts_row.addWidget(btn_ts_serve)
        ts_row.addWidget(btn_systemd)
        ts_row.addStretch()
        ts_row.addWidget(btn_close)
        lay.addLayout(ts_row)

        def _refresh_wizard():
            running = srv.is_running()
            port = srv.port()
            pw_ok = has_online_tm_password()
            ts = get_tailscale_status()
            if ts.get("dns_name"):
                remote_url = f"https://{ts['dns_name']}"
            elif ts.get("tailscale_ip"):
                remote_url = f"https://{ts['tailscale_ip']}:{port}"
            else:
                remote_url = f"https://127.0.0.1:{port}"
            url_edit.setText(remote_url)

            status_lbl.setText(
                f"Server: {'RUNNING' if running else 'STOPPED'} on {Settings.load().online_tm_bind_host}:{port}  ·  "
                f"Password: {'Configured' if pw_ok else 'Not set'}  ·  "
                f"Tailscale: {'Connected (' + (ts.get('dns_name') or ts.get('tailscale_ip') or 'ready') + ')' if ts.get('connected') else ('Installed (not signed in)' if ts.get('installed') else 'Not installed')}"
            )
            btn_toggle.setText("⏹ Stop Online Task Manager" if running else "▶ Start Online Task Manager")

            lines = [
                "=== Tailscale Private Remote Access (Android / iPhone / Laptop) ===",
                f"1. Install Tailscale on this Ubuntu PC (if not installed):  {ts['install_cmd']}",
                f"2. Sign in on this PC:  {ts['up_cmd']}",
                f"3. Expose privately via Tailscale Serve (no router port forwarding):  sudo tailscale serve --bg --https=443 https+insecure://127.0.0.1:{port}",
                "4. On Android / iPhone: install the Tailscale app, sign in with the SAME Tailscale account, and open:",
                f"   {remote_url}",
                "",
                "Security: PBKDF2-HMAC-SHA256 password hash, HttpOnly TLS session cookie, CSRF token, rate limiting, and audit log.",
            ]
            ts_box.setPlainText("\n".join(lines))

            qr_bin = shutil.which("qrencode")
            if qr_bin:
                try:
                    from PySide6.QtGui import QPixmap
                    png_bytes = subprocess.check_output([qr_bin, "-o", "-", "-t", "PNG", "-s", "4", remote_url], timeout=3)
                    pm = QPixmap()
                    if pm.loadFromData(png_bytes, "PNG"):
                        qr_lbl.setPixmap(pm.scaled(140, 140, Qt.AspectRatioMode.KeepAspectRatio))
                        return
                except Exception:
                    pass
            qr_lbl.setText(f"📱 Mobile URL: {remote_url}")

        def _toggle_srv():
            if srv.is_running():
                srv.stop()
            else:
                if not has_online_tm_password():
                    from PySide6.QtWidgets import QLineEdit
                    pw, ok = QInputDialog.getText(
                        dlg, "Set Online Task Manager Password",
                        "Enter access password (min 6 chars) for remote web dashboard:",
                        QLineEdit.EchoMode.Password,
                    )
                    if not ok or len(pw) < 6:
                        return
                    set_online_tm_password(pw)
                srv.start()
            _refresh_wizard()

        def _change_pw():
            pw, ok = QInputDialog.getText(
                dlg, "Set / Change Online Task Manager Password",
                "Enter new access password (min 6 chars):",
            )
            if ok and len(pw) >= 6:
                set_online_tm_password(pw)
                _refresh_wizard()

        def _revoke():
            n = srv.revoke_all_sessions()
            QMessageBox.information(dlg, "Sessions Revoked", f"Invalidated {n} active web session(s).")

        def _test_ep():
            if not srv.is_running():
                QMessageBox.warning(dlg, "Not Running", "Start the Online Task Manager first.")
                return
            import threading
            from PySide6.QtCore import QTimer
            port = srv.port()

            def _worker():
                try:
                    ctx = _ssl._create_unverified_context()
                    req = urllib.request.Request(f"https://127.0.0.1:{port}/")
                    with urllib.request.urlopen(req, context=ctx, timeout=4) as resp:
                        st = resp.status
                    QTimer.singleShot(0, lambda: QMessageBox.information(dlg, "Endpoint Reachable", f"HTTPS self-test succeeded (HTTP {st})."))
                except Exception as exc:
                    QTimer.singleShot(0, lambda err=str(exc): QMessageBox.warning(dlg, "Endpoint Test Failed", err))

            threading.Thread(target=_worker, daemon=True).start()

        def _do_ts_serve():
            ok, msg = configure_tailscale_serve(srv.port())
            QMessageBox.information(dlg, "Tailscale Serve", msg if ok else f"Setup note:\n{msg}")
            _refresh_wizard()

        def _do_systemd():
            ok, path = install_controller_systemd_service()
            QMessageBox.information(
                dlg, "Background Service Installed",
                f"Installed systemd user unit:\n{path}\n\nEnable with:\nsystemctl --user enable --now photostudio-controller.service",
            )

        btn_toggle.clicked.connect(_toggle_srv)
        btn_pw.clicked.connect(_change_pw)
        btn_revoke.clicked.connect(_revoke)
        btn_test.clicked.connect(_test_ep)
        btn_ts_refresh.clicked.connect(_refresh_wizard)
        btn_ts_serve.clicked.connect(_do_ts_serve)
        btn_systemd.clicked.connect(_do_systemd)
        btn_close.clicked.connect(dlg.accept)

        _refresh_wizard()
        dlg.exec()

    def _show_overnight_report(self):
        txt = self._scheduler.generate_overnight_report()
        dlg = QDialog(self)
        dlg.setWindowTitle("Overnight AI Sorting Report")
        dlg.resize(700, 480)
        l = QVBoxLayout(dlg)
        te = QTextEdit()
        te.setReadOnly(True)
        te.setPlainText(txt)
        l.addWidget(te, 1)
        b = QPushButton("Close")
        b.clicked.connect(dlg.accept)
        l.addWidget(b)
        dlg.exec()

    def _on_break_tick(self, rem: int, total: int):
        mins, secs = divmod(max(0, rem), 60)
        self._break_lbl.setText(f"❄ Cooling Break active: {mins}:{secs:02d} remaining")
        self._break_frame.show()

    def _on_break_ended(self):
        self._break_frame.hide()
