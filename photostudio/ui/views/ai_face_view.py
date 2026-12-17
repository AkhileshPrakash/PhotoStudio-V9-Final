"""AI Face Detection & Assisted Review Workspace."""
from __future__ import annotations

import csv
import time
from pathlib import Path
from typing import Optional, List, Dict, Any

from PySide6.QtCore import Qt, Signal, QSize, QTimer
from PySide6.QtGui import QPixmap, QColor, QFont
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QProgressBar, QGroupBox, QGridLayout, QScrollArea, QFrame,
    QComboBox, QMessageBox, QFileDialog, QSplitter,
)

from ...core.config import (
    SOURCE_DIR, AI_FACE_CROPS_DIR, AI_FACE_REPORTS_DIR, is_drive_mounted
)
from ...core.database import get_db
from ...services.ai_face_service import (
    get_ai_face_stats, scan_ai_face_batch, confirm_face_assignment,
    reject_face_assignment, skip_face_assignment
)


class FaceCard(QFrame):
    """Card showing detected face crop, original photo link, confidence, and action buttons."""

    confirmed = Signal(int, str)  # region_id, person_name
    rejected = Signal(int)       # region_id
    skipped = Signal(int)        # region_id
    open_original = Signal(str)  # rel_path

    def __init__(self, region: dict, people: List[str], parent=None):
        super().__init__(parent)
        self.region_id = region['id']
        self.rel_path = region['path']
        self.confidence = region['confidence']
        self.quality = region.get('quality_status', 'ok')

        self.setFixedSize(200, 260)
        self.setStyleSheet("""
            FaceCard {
                background: #181c26;
                border: 1px solid #282e40;
                border-radius: 8px;
            }
            FaceCard:hover {
                border-color: #5568b8;
            }
        """)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(4)

        # Crop thumbnail
        self.thumb_label = QLabel()
        self.thumb_label.setFixedSize(184, 130)
        self.thumb_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.thumb_label.setStyleSheet("background: #101218; border-radius: 6px;")
        layout.addWidget(self.thumb_label)

        # Load face crop
        crop_file = AI_FACE_CROPS_DIR / f'face_{self.region_id}.jpg'
        if crop_file.is_file():
            pix = QPixmap(str(crop_file)).scaled(184, 130, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            self.thumb_label.setPixmap(pix)
        else:
            self.thumb_label.setText("Face Region")

        # Info line: confidence & quality tag
        info_layout = QHBoxLayout()
        conf_lbl = QLabel(f"Score: {int(self.confidence * 100)}%")
        conf_lbl.setStyleSheet("font-size: 10px; color: #7990ff; font-weight: bold;")
        info_layout.addWidget(conf_lbl)

        if self.quality == 'unclear':
            tag_lbl = QLabel("Low Quality")
            tag_lbl.setStyleSheet("font-size: 9px; background: #6b3520; color: #ffb090; border-radius: 3px; padding: 1px 4px;")
            info_layout.addWidget(tag_lbl)

        info_layout.addStretch()
        layout.addLayout(info_layout)

        # Assign combo
        assign_row = QHBoxLayout()
        self.combo = QComboBox()
        self.combo.addItem("Select Person")
        self.combo.addItems(people)
        assign_row.addWidget(self.combo, 1)

        ok_btn = QPushButton("✓")
        ok_btn.setToolTip("Confirm and assign to person")
        ok_btn.setFixedSize(26, 26)
        ok_btn.setObjectName("success")
        ok_btn.clicked.connect(self._on_confirm)
        assign_row.addWidget(ok_btn)
        layout.addLayout(assign_row)

        # Bottom actions: Reject, Skip, Link to Photo
        btn_row = QHBoxLayout()
        rej_btn = QPushButton("✕ Reject")
        rej_btn.setFixedHeight(22)
        rej_btn.setStyleSheet("font-size: 10px; padding: 2px 6px;")
        rej_btn.clicked.connect(lambda: self.rejected.emit(self.region_id))
        btn_row.addWidget(rej_btn)

        skip_btn = QPushButton("↷ Skip")
        skip_btn.setFixedHeight(22)
        skip_btn.setStyleSheet("font-size: 10px; padding: 2px 6px;")
        skip_btn.clicked.connect(lambda: self.skipped.emit(self.region_id))
        btn_row.addWidget(skip_btn)

        link_btn = QPushButton("🔗 Photo")
        link_btn.setFixedHeight(22)
        link_btn.setStyleSheet("font-size: 10px; padding: 2px 6px;")
        link_btn.clicked.connect(lambda: self.open_original.emit(self.rel_path))
        btn_row.addWidget(link_btn)

        layout.addLayout(btn_row)

    def _on_confirm(self):
        name = self.combo.currentText()
        if name and name != "Select Person":
            self.confirmed.emit(self.region_id, name)


class AIFaceWorkspaceView(QWidget):
    """Full-featured AI Face detection, dashboard, and assisted review workspace."""

    status_message = Signal(str)
    open_media_viewer = Signal(str)

    def __init__(self, worker_pool, parent=None):
        super().__init__(parent)
        self.pool = worker_pool
        self._is_scanning = False
        self._is_paused = False
        self._current_filter = 'pending'  # 'pending', 'unclear', 'confirmed', 'no_face'

        self._setup_ui()
        self.refresh()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(12)

        # ── 1. Live Statistics Dashboard Card ──
        dash_box = QGroupBox("AI Face Live Dashboard")
        dl = QGridLayout(dash_box)
        dl.setHorizontalSpacing(20)
        dl.setVerticalSpacing(6)

        self.lbl_eligible = QLabel("Total Eligible Photos: --")
        self.lbl_scanned = QLabel("Scanned Photos: --")
        self.lbl_unscanned = QLabel("Unscanned Photos: --")
        self.lbl_faces = QLabel("Total Detected Faces: --")
        self.lbl_pending = QLabel("Pending Review: --")
        self.lbl_unclear = QLabel("Unclear Faces: --")
        self.lbl_confirmed = QLabel("Confirmed Assignments: --")
        self.lbl_no_face = QLabel("Photos without Face: --")

        for lbl in (self.lbl_eligible, self.lbl_scanned, self.lbl_unscanned, self.lbl_faces,
                    self.lbl_pending, self.lbl_unclear, self.lbl_confirmed, self.lbl_no_face):
            lbl.setStyleSheet("font-size: 12px; color: #b0b8d0;")

        dl.addWidget(self.lbl_eligible, 0, 0)
        dl.addWidget(self.lbl_scanned, 0, 1)
        dl.addWidget(self.lbl_unscanned, 0, 2)
        dl.addWidget(self.lbl_faces, 0, 3)

        dl.addWidget(self.lbl_pending, 1, 0)
        dl.addWidget(self.lbl_unclear, 1, 1)
        dl.addWidget(self.lbl_confirmed, 1, 2)
        dl.addWidget(self.lbl_no_face, 1, 3)

        layout.addWidget(dash_box)

        # ── 2. Scan Controls Toolbar ──
        ctrl_bar = QHBoxLayout()

        self.btn_scan_all = QPushButton("🧠 Scan All Pending")
        self.btn_scan_all.setObjectName("primary")
        self.btn_scan_all.clicked.connect(self._scan_all_pending)
        ctrl_bar.addWidget(self.btn_scan_all)

        self.btn_scan_new = QPushButton("↻ Scan New Media")
        self.btn_scan_new.clicked.connect(self._scan_new)
        ctrl_bar.addWidget(self.btn_scan_new)

        self.btn_pause = QPushButton("⏸ Pause")
        self.btn_pause.setEnabled(False)
        self.btn_pause.clicked.connect(self._toggle_pause)
        ctrl_bar.addWidget(self.btn_pause)

        self.btn_cancel = QPushButton("⏹ Cancel")
        self.btn_cancel.setEnabled(False)
        self.btn_cancel.clicked.connect(self._cancel_scan)
        ctrl_bar.addWidget(self.btn_cancel)

        self.btn_profiles = QPushButton("🧠 AI Profile Manager")
        self.btn_profiles.clicked.connect(self._open_profile_manager)
        ctrl_bar.addWidget(self.btn_profiles)

        self.btn_groups = QPushButton("👥 Groups…")
        self.btn_groups.clicked.connect(self._open_person_groups)
        ctrl_bar.addWidget(self.btn_groups)

        self.btn_review_mgr = QPushButton("🔍 Global Review…")
        self.btn_review_mgr.clicked.connect(self._open_global_review)
        ctrl_bar.addWidget(self.btn_review_mgr)

        self.btn_scan_cfg = QPushButton("⚙ Scan Scope…")
        self.btn_scan_cfg.clicked.connect(self._open_scan_config)
        ctrl_bar.addWidget(self.btn_scan_cfg)

        ctrl_bar.addSpacing(16)

        # Filter View Buttons
        self.filter_combo = QComboBox()
        self.filter_combo.addItem("Pending Review", "pending")
        self.filter_combo.addItem("Review Unclear Faces", "unclear")
        self.filter_combo.addItem("Review Completed", "confirmed")
        self.filter_combo.addItem("Review No-Face Photos", "no_face")
        self.filter_combo.currentIndexChanged.connect(self._on_filter_changed)
        ctrl_bar.addWidget(self.filter_combo)

        self.btn_report = QPushButton("📊 View / Export Report")
        self.btn_report.clicked.connect(self._view_latest_report)
        ctrl_bar.addWidget(self.btn_report)

        ctrl_bar.addStretch()
        layout.addLayout(ctrl_bar)

        # Live Progress & ETA Bar
        self.progress_container = QWidget()
        p_layout = QVBoxLayout(self.progress_container)
        p_layout.setContentsMargins(0, 0, 0, 0)
        self.lbl_progress_info = QLabel("Idle")
        self.lbl_progress_info.setStyleSheet("font-size: 11px; color: #8890b0;")
        p_layout.addWidget(self.lbl_progress_info)

        self.progress_bar = QProgressBar()
        self.progress_bar.setFixedHeight(8)
        self.progress_bar.setTextVisible(False)
        p_layout.addWidget(self.progress_bar)
        self.progress_container.hide()
        layout.addWidget(self.progress_container)

        # ── 3. Face Cards Review Area (Scrollable Flow Grid) ──
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setStyleSheet("border: 1px solid #202432; border-radius: 8px; background: #10121a;")

        self.cards_container = QWidget()
        self.cards_layout = QGridLayout(self.cards_container)
        self.cards_layout.setContentsMargins(12, 12, 12, 12)
        self.cards_layout.setSpacing(12)
        self.scroll.setWidget(self.cards_container)

        layout.addWidget(self.scroll, 1)

    def refresh(self):
        """Update live statistics and load review cards for current filter."""
        stats = get_ai_face_stats()
        self.lbl_eligible.setText(f"Eligible Photos: {stats['total_eligible']:,}")
        self.lbl_scanned.setText(f"Scanned Photos: {stats['scanned']:,}")
        self.lbl_unscanned.setText(f"Unscanned Photos: {stats['unscanned']:,}")
        self.lbl_faces.setText(f"Detected Faces: {stats['total_faces']:,}")
        self.lbl_pending.setText(f"Pending Review: {stats['pending_review']:,}")
        self.lbl_unclear.setText(f"Unclear Faces: {stats['unclear_faces']:,}")
        self.lbl_confirmed.setText(f"Confirmed: {stats['confirmed_assignments']:,}")
        self.lbl_no_face.setText(f"No Face: {stats['no_face_photos']:,}")

        self._load_cards()

    def _load_cards(self):
        """Populate face cards based on active filter."""
        # Clear layout
        while self.cards_layout.count():
            item = self.cards_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        # Query people list
        with get_db(readonly=True) as conn:
            people = [r[0] for r in conn.execute("SELECT name FROM people ORDER BY name COLLATE NOCASE").fetchall()]

            mode = self._current_filter
            if mode == 'pending':
                rows = conn.execute("""
                    SELECT id, path, x, y, w, h, confidence, quality_status, review_status
                    FROM face_regions
                    WHERE review_status='pending' AND quality_status='ok'
                    ORDER BY id DESC LIMIT 60
                """).fetchall()
            elif mode == 'unclear':
                rows = conn.execute("""
                    SELECT id, path, x, y, w, h, confidence, quality_status, review_status
                    FROM face_regions
                    WHERE review_status='pending' AND quality_status='unclear'
                    ORDER BY id DESC LIMIT 60
                """).fetchall()
            elif mode == 'confirmed':
                rows = conn.execute("""
                    SELECT id, path, x, y, w, h, confidence, quality_status, review_status
                    FROM face_regions
                    WHERE review_status='confirmed'
                    ORDER BY id DESC LIMIT 60
                """).fetchall()
            else:
                # No face photos
                rows = conn.execute("""
                    SELECT 0, path, 0, 0, 0, 0, 0.0, 'no_face', 'no_face'
                    FROM media
                    WHERE kind='photo' AND hidden=0
                      AND path NOT IN (SELECT DISTINCT path FROM face_regions)
                    ORDER BY date DESC LIMIT 60
                """).fetchall()

        if not rows:
            empty = QLabel("No items pending in this review category.")
            empty.setStyleSheet("color: #6b7394; font-size: 14px; margin: 40px;")
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.cards_layout.addWidget(empty, 0, 0)
            return

        cols = max(1, (self.scroll.viewport().width() - 30) // 215)
        for idx, r in enumerate(rows):
            region_dict = {
                'id': r[0], 'path': r[1], 'x': r[2], 'y': r[3], 'w': r[4], 'h': r[5],
                'confidence': r[6], 'quality_status': r[7], 'review_status': r[8]
            }
            card = FaceCard(region_dict, people)
            card.confirmed.connect(self._on_card_confirmed)
            card.rejected.connect(self._on_card_rejected)
            card.skipped.connect(self._on_card_skipped)
            card.open_original.connect(lambda p: self.open_media_viewer.emit(p))

            row_i, col_i = divmod(idx, cols)
            self.cards_layout.addWidget(card, row_i, col_i)

    def _on_filter_changed(self, idx: int):
        self._current_filter = str(self.filter_combo.currentData() or 'pending')
        self._load_cards()

    def _on_card_confirmed(self, region_id: int, person_name: str):
        import threading
        from PySide6.QtCore import QTimer

        def _worker():
            try:
                confirm_face_assignment(region_id, person_name)
                QTimer.singleShot(0, lambda: (
                    self.status_message.emit(f"Assigned face to {person_name} & updated album."),
                    self.refresh(),
                ))
            except Exception as e:
                QTimer.singleShot(0, lambda err=str(e): QMessageBox.critical(self, "Assignment Error", err))

        threading.Thread(target=_worker, daemon=True).start()

    def _on_card_rejected(self, region_id: int):
        import threading
        from PySide6.QtCore import QTimer

        def _worker():
            try:
                reject_face_assignment(region_id)
                QTimer.singleShot(0, lambda: (
                    self.status_message.emit("Face rejected."),
                    self.refresh(),
                ))
            except Exception as e:
                QTimer.singleShot(0, lambda err=str(e): QMessageBox.critical(self, "Reject Error", err))

        threading.Thread(target=_worker, daemon=True).start()

    def _on_card_skipped(self, region_id: int):
        import threading
        from PySide6.QtCore import QTimer

        def _worker():
            try:
                skip_face_assignment(region_id)
                QTimer.singleShot(0, lambda: (
                    self.status_message.emit("Face skipped."),
                    self.refresh(),
                ))
            except Exception as e:
                QTimer.singleShot(0, lambda err=str(e): QMessageBox.critical(self, "Skip Error", err))

        threading.Thread(target=_worker, daemon=True).start()

    def _scan_all_pending(self):
        """Scan all photos that haven't been scanned for faces yet."""
        if self._is_scanning:
            return

        with get_db(readonly=True) as conn:
            paths = [r[0] for r in conn.execute(
                "SELECT path FROM media WHERE kind='photo' AND hidden=0 AND faces IS NULL ORDER BY date DESC"
            ).fetchall()]

        if not paths:
            QMessageBox.information(self, "AI Face Scan", "All eligible photos have already been scanned.")
            return

        self._start_scan(paths)

    def _scan_new(self):
        self._scan_all_pending()

    def _start_scan(self, paths: List[str]):
        self._is_scanning = True
        self._is_paused = False
        self._cancel_requested = False

        self.btn_scan_all.setEnabled(False)
        self.btn_scan_new.setEnabled(False)
        self.btn_pause.setEnabled(True)
        self.btn_cancel.setEnabled(True)
        self.progress_container.show()
        self.progress_bar.setValue(0)

        def worker_fn():
            return scan_ai_face_batch(
                paths,
                progress_callback=self._on_scan_progress,
                cancel_check=lambda: self._cancel_requested,
                pause_check=lambda: self._is_paused,
            )

        self.pool.run_task("ai_face_scan", worker_fn)

    def _on_scan_progress(self, info: dict):
        self.progress_bar.setValue(info.get('pct', 0))
        speed = info.get('speed', 0.0)
        eta = int(info.get('eta_sec', 0))
        m, s = divmod(eta, 60)
        self.lbl_progress_info.setText(
            f"Scanning: {info.get('scanned', 0)} / {info.get('total', 0)}  ·  "
            f"Faces detected: {info.get('faces', 0)}  ·  "
            f"Speed: {speed:.1f} photos/s  ·  ETA: {m:02d}:{s:02d}"
        )

    def _toggle_pause(self):
        self._is_paused = not self._is_paused
        self.btn_pause.setText("▶ Resume" if self._is_paused else "⏸ Pause")

    def _cancel_scan(self):
        self._cancel_requested = True
        self.btn_cancel.setEnabled(False)

    def on_task_finished(self, task_id: str, result: Any):
        if task_id == "ai_face_scan":
            self._is_scanning = False
            self.btn_scan_all.setEnabled(True)
            self.btn_scan_new.setEnabled(True)
            self.btn_pause.setEnabled(False)
            self.btn_cancel.setEnabled(False)
            self.progress_container.hide()
            self.status_message.emit("Scan completed successfully.")
            self.refresh()
            self._show_report_dialog(result)

    def _show_report_dialog(self, report: dict):
        msg = (
            f"AI Face Detection Report\n\n"
            f"Files Scanned: {report.get('files_scanned', 0)}\n"
            f"Faces Detected: {report.get('faces_detected', 0)}\n"
            f"Photos without Face: {report.get('no_face_files', 0)}\n"
            f"Failed Files: {report.get('failed_files', 0)}\n"
            f"Total Processing Time: {report.get('total_time_sec', 0)}s\n"
        )
        QMessageBox.information(self, "Detection Report", msg)

    def _view_latest_report(self):
        """View or export the most recent scan report CSV."""
        if not AI_FACE_REPORTS_DIR.exists():
            QMessageBox.information(self, "Reports", "No scan reports generated yet.")
            return

        reports = sorted(list(AI_FACE_REPORTS_DIR.glob("scan_report_*.csv")), reverse=True)
        if not reports:
            QMessageBox.information(self, "Reports", "No scan reports found.")
            return

        latest = reports[0]
        text_content = latest.read_text(encoding='utf-8')

        reply = QMessageBox.question(
            self, f"Latest Report ({latest.name})",
            f"Report Content:\n\n{text_content}\n\nWould you like to export this CSV to another location?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if reply == QMessageBox.StandardButton.Yes:
            dest, _ = QFileDialog.getSaveFileName(self, "Export Report", f"~/Desktop/{latest.name}", "CSV (*.csv)")
            if dest:
                import shutil
                shutil.copy2(latest, dest)
                self.status_message.emit(f"Report exported to {dest}")

    def _open_profile_manager(self):
        from .ai_profile_manager_view import AIProfileManagerDialog
        dlg = AIProfileManagerDialog(parent=None)
        dlg.profiles_updated.connect(self.refresh)
        dlg.show()
        self._profile_mgr_dlg = dlg

    def _open_person_groups(self):
        from ..dialogs.person_groups_dialog import PersonGroupsDialog
        PersonGroupsDialog(self).exec()

    def _open_global_review(self):
        from ..dialogs.pending_review_manager_dialog import GlobalPendingReviewDialog
        GlobalPendingReviewDialog(self).exec()

    def _open_scan_config(self):
        from PySide6.QtWidgets import QDialog, QInputDialog
        from ..dialogs.scan_config_dialog import ScanConfigDialog
        from ...services.task_scheduler_service import get_task_scheduler
        with get_db(readonly=True) as conn:
            names = [r[0] for r in conn.execute("SELECT name FROM people ORDER BY name ASC").fetchall()]
        if not names:
            return
        choice, ok = QInputDialog.getItem(self, "Scan Person via Unified Scheduler", "Person:", names, 0, False)
        if not ok or not choice:
            return
        dlg = ScanConfigDialog(choice, self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            cfg = dlg.get_config()
            sched = get_task_scheduler()
            sched.enqueue_task(
                choice,
                priority=cfg["priority"],
                assignment_policy=cfg["assignment_policy"],
                preferred_device_id=cfg["preferred_device_id"],
            )
            sched.start_queue()
            QMessageBox.information(self, "Task Queued", f"Queued unified AI scan for '{choice}' in Task Manager.")
