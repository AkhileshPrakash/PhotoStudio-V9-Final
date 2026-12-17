"""Persistent AI Profile Manager for preparing & verifying all people's AI profiles."""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from ...core.config import Settings
from ...core.database import get_db
from ...services.person_ai_service import (
    backup_person_ai_profile,
    build_person_references,
    get_all_people_profile_summaries,
    get_unverified_ref_candidates,
    restore_person_ai_profile,
    select_reference_faces,
)
from ..dialogs.reference_face_picker import ReferenceFacePickerDialog


_PERSISTENT_QUEUE_META_KEY = "ai_profile_manager_pending_queue"


class _ProfileBridge(QObject):
    queue_progress = Signal(int, int, str)
    file_detail = Signal(dict)
    person_done = Signal(str, dict)
    all_done = Signal(int, int, bool)
    error = Signal(str)


class AIProfileManagerDialog(QDialog):
    """Centralized AI Profile Manager supporting incremental updates, global cache reuse & live telemetry."""

    profiles_updated = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("PhotoStudio — Persistent AI Profile Manager")
        self.setWindowFlags(
            Qt.WindowType.Window
            | Qt.WindowType.WindowMinMaxButtonsHint
            | Qt.WindowType.WindowCloseButtonHint
        )
        self.resize(1240, 780)
        self._cancel_ev = threading.Event()
        self._pause_ev = threading.Event()
        self._building = False
        self._summaries: List[Dict[str, Any]] = []
        self._pending_ambiguous: List[tuple[str, dict]] = []
        self._settings = Settings.load()

        self._bridge = _ProfileBridge(self)
        self._bridge.queue_progress.connect(self._on_queue_progress)
        self._bridge.file_detail.connect(self._on_file_detail)
        self._bridge.person_done.connect(self._on_person_done)
        self._bridge.all_done.connect(self._on_all_done)
        self._bridge.error.connect(self._on_error)

        self._setup_ui()
        self.refresh()
        self._check_interrupted_queue()

    def _setup_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        root.setSpacing(8)

        hdr = QHBoxLayout()
        title = QLabel("🧠 Persistent AI Profile Manager")
        title.setStyleSheet("font-size: 18px; font-weight: bold; color: #f1f5f9;")
        hdr.addWidget(title)
        hdr.addStretch()
        hdr.addWidget(QLabel("AI Profile Mode:"))
        self._prof_combo = QComboBox()
        self._prof_combo.addItem("Strict Accuracy (>=98% Precision)", "strict")
        self._prof_combo.addItem("Balanced (High Coverage + Precision)", "balanced")
        self._prof_combo.addItem("Review Discovery (Manual Review Only)", "discovery")
        cur_prof = getattr(self._settings, "recognition_profile", "strict")
        idx_prof = max(0, self._prof_combo.findData(cur_prof))
        self._prof_combo.setCurrentIndex(idx_prof)
        self._prof_combo.currentIndexChanged.connect(self._on_prof_changed)
        hdr.addWidget(self._prof_combo)

        hdr.addWidget(QLabel("Video Quality:"))
        self._vq_combo = QComboBox()
        self._vq_combo.addItems(["fast", "balanced", "thorough"])
        self._vq_combo.setCurrentText(getattr(self._settings, "video_quality", "balanced"))
        self._vq_combo.currentTextChanged.connect(self._on_vq_changed)
        hdr.addWidget(self._vq_combo)
        self._summary_lbl = QLabel("Loading profiles…")
        self._summary_lbl.setStyleSheet("color: #94a3b8; font-size: 12px;")
        hdr.addWidget(self._summary_lbl)
        root.addLayout(hdr)

        # Separated profile operation controls
        bar = QHBoxLayout()
        self._btn_missing = QPushButton("⚡ Create Missing Profiles")
        self._btn_missing.setObjectName("primary")
        self._btn_missing.clicked.connect(self._create_all_missing)
        bar.addWidget(self._btn_missing)

        self._btn_quick = QPushButton("🔄 Quick Update Selected")
        self._btn_quick.clicked.connect(self._quick_update_selected)
        bar.addWidget(self._btn_quick)

        self._btn_review = QPushButton("👁 Review Unverified Faces")
        self._btn_review.clicked.connect(self._review_unverified)
        bar.addWidget(self._btn_review)

        self._btn_rebuild = QPushButton("🔨 Rebuild Profile")
        self._btn_rebuild.clicked.connect(self._rebuild_selected)
        bar.addWidget(self._btn_rebuild)

        self._btn_backup = QPushButton("💾 Backup Selected")
        self._btn_backup.clicked.connect(self._backup_selected)
        bar.addWidget(self._btn_backup)

        self._btn_restore = QPushButton("📥 Restore Profile")
        self._btn_restore.clicked.connect(self._restore_profile)
        bar.addWidget(self._btn_restore)

        bar.addStretch()
        self._btn_pause = QPushButton("⏸ Pause")
        self._btn_pause.setEnabled(False)
        self._btn_pause.clicked.connect(self._toggle_pause)
        bar.addWidget(self._btn_pause)

        self._btn_cancel = QPushButton("✕ Cancel")
        self._btn_cancel.setEnabled(False)
        self._btn_cancel.clicked.connect(self._cancel_ev.set)
        bar.addWidget(self._btn_cancel)
        root.addLayout(bar)

        # Real-time dual-progress & telemetry panel
        self._prog_frame = QFrame()
        self._prog_frame.setObjectName("card")
        pf_lay = QVBoxLayout(self._prog_frame)
        pf_lay.setSpacing(4)

        self._queue_lbl = QLabel("Queue: idle")
        self._queue_lbl.setStyleSheet("color: #e2e8f0; font-size: 12px; font-weight: bold; border: none;")
        pf_lay.addWidget(self._queue_lbl)

        self._queue_prog = QProgressBar()
        self._queue_prog.setFixedHeight(10)
        pf_lay.addWidget(self._queue_prog)

        self._file_lbl = QLabel("Current Person: —")
        self._file_lbl.setStyleSheet("color: #93c5fd; font-size: 12px; border: none;")
        pf_lay.addWidget(self._file_lbl)

        self._file_prog = QProgressBar()
        self._file_prog.setFixedHeight(10)
        pf_lay.addWidget(self._file_prog)

        self._detail_lbl = QLabel("")
        self._detail_lbl.setStyleSheet("color: #cbd5e1; font-size: 11px; border: none;")
        self._detail_lbl.setWordWrap(True)
        pf_lay.addWidget(self._detail_lbl)

        self._prog_frame.hide()
        root.addWidget(self._prog_frame)

        cols = [
            "Person", "ID", "Photos", "Videos", "Verified Faces",
            "Auto (Provisional)", "Rejected", "Orientations",
            "Avg Quality", "Status", "Readiness", "Last Update",
        ]
        self._table = QTableWidget(0, len(cols))
        self._table.setHorizontalHeaderLabels(cols)
        self._table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self._table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self._table.horizontalHeader().setSectionResizeMode(7, QHeaderView.ResizeMode.Stretch)
        root.addWidget(self._table, 1)

    def _on_vq_changed(self, text: str):
        self._settings.video_quality = text
        self._settings.save()

    def _on_prof_changed(self, _idx: int):
        prof = self._prof_combo.currentData() or "strict"
        self._settings.recognition_profile = prof
        self._settings.save()

    def refresh(self):
        self._summaries = get_all_people_profile_summaries()
        self._table.setRowCount(len(self._summaries))
        ready_cnt = sum(1 for s in self._summaries if s["status"] in ("Ready", "Update Available"))
        self._summary_lbl.setText(f"Total People: {len(self._summaries)}  |  Ready Profiles: {ready_cnt}")

        for r, s in enumerate(self._summaries):
            vals = [
                s["person_name"], str(s["person_id"]), str(s["photos"]), str(s["videos"]),
                str(s["verified_refs"]), str(s["provisional_refs"]), str(s["rejected"]),
                s["orientations"], s.get("avg_quality_display", f"{s['avg_quality']:.2f}"),
                s["status"], s["readiness"], str(s["last_update"])[:16],
            ]
            for c, val in enumerate(vals):
                it = QTableWidgetItem(val)
                if c == 9:
                    if val == "Ready":
                        it.setForeground(Qt.GlobalColor.green)
                    elif val in ("Update Available", "Verification Needed"):
                        it.setForeground(Qt.GlobalColor.yellow)
                    else:
                        it.setForeground(Qt.GlobalColor.lightGray)
                self._table.setItem(r, c, it)

    def _selected_people(self) -> List[str]:
        rows = sorted({idx.row() for idx in self._table.selectedIndexes()})
        return [self._summaries[r]["person_name"] for r in rows if 0 <= r < len(self._summaries)]

    def _save_persistent_queue(self, names: List[str], mode: str):
        try:
            with get_db() as conn:
                if names:
                    conn.execute(
                        "INSERT OR REPLACE INTO meta(key, value) VALUES(?, ?)",
                        (_PERSISTENT_QUEUE_META_KEY, json.dumps({"names": names, "mode": mode})),
                    )
                else:
                    conn.execute("DELETE FROM meta WHERE key = ?", (_PERSISTENT_QUEUE_META_KEY,))
        except Exception:
            pass

    def _check_interrupted_queue(self):
        try:
            with get_db(readonly=True) as conn:
                row = conn.execute(
                    "SELECT value FROM meta WHERE key = ?", (_PERSISTENT_QUEUE_META_KEY,)
                ).fetchone()
            if row and row[0]:
                data = json.loads(row[0])
                rem = data.get("names") or []
                if rem:
                    self._interrupted_queue = list(rem)
                    self._queue_lbl.setText(f"Interrupted queue found ({len(rem)} people remaining). Click Create Missing Profiles to resume.")
                    self._prog_frame.show()
        except Exception:
            pass

    def _quick_update_selected(self):
        names = self._selected_people()
        if not names:
            QMessageBox.information(self, "Select People", "Select one or more people first.")
            return
        self._start_batch(names, mode="quick_update")

    def _rebuild_selected(self):
        names = self._selected_people()
        if not names:
            QMessageBox.information(self, "Select People", "Select one or more people first.")
            return
        ans = QMessageBox.question(
            self,
            "Confirm Profile Rebuild",
            f"Rebuild AI profile(s) for {len(names)} selected person(s) from scratch?\n"
            "Existing rejection history will be preserved.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if ans == QMessageBox.StandardButton.Yes:
            self._start_batch(names, mode="rebuild")

    def _create_all_missing(self):
        interrupted = getattr(self, "_interrupted_queue", None)
        if interrupted:
            self._interrupted_queue = None
            self._start_batch(interrupted, mode="create_missing")
            return
        # Skip profiles that are already Ready and unchanged
        names = [
            s["person_name"]
            for s in self._summaries
            if s["status"] in ("Not Created", "Update Available") and (s["photos"] + s["videos"]) > 0
        ]
        if not names:
            threading.Thread(target=lambda: self._save_persistent_queue([], "create_missing"), daemon=True).start()
            QMessageBox.information(self, "All Ready", "All people with sorted media already have up-to-date AI profiles.")
            return
        self._start_batch(names, mode="create_missing")

    def _toggle_pause(self):
        if self._pause_ev.is_set():
            self._pause_ev.clear()
            self._btn_pause.setText("⏸ Pause")
        else:
            self._pause_ev.set()
            self._btn_pause.setText("▶ Resume")

    def _start_batch(self, names: List[str], mode: str = "quick_update"):
        if self._building:
            return
        self._building = True
        self._cancel_ev.clear()
        self._pause_ev.clear()
        self._pending_ambiguous.clear()
        self._btn_missing.setEnabled(False)
        self._btn_quick.setEnabled(False)
        self._btn_rebuild.setEnabled(False)
        self._btn_pause.setEnabled(True)
        self._btn_pause.setText("⏸ Pause")
        self._btn_cancel.setEnabled(True)

        self._queue_prog.setRange(0, max(1, len(names)))
        self._queue_prog.setValue(0)
        self._file_prog.setRange(0, 100)
        self._file_prog.setValue(0)
        self._queue_lbl.setText(f"Queue: 0 / {len(names)} people  |  Mode: {mode}")
        self._file_lbl.setText(f"Preparing {names[0]}…")
        self._detail_lbl.setText("Initializing…")
        self._prog_frame.show()

        vq = self._vq_combo.currentText()
        self._save_persistent_queue(names, mode)

        def worker():
            ok = 0
            remaining = list(names)
            for idx, pname in enumerate(names):
                if self._cancel_ev.is_set():
                    break
                while self._pause_ev.is_set() and not self._cancel_ev.is_set():
                    time.sleep(0.1)
                if self._cancel_ev.is_set():
                    break
                try:
                    self._bridge.queue_progress.emit(idx, len(names), pname)
                    res = build_person_references(
                        pname,
                        mode=mode,
                        cancel_check=self._cancel_ev.is_set,
                        pause_check=self._pause_ev.is_set,
                        detail_callback=self._bridge.file_detail.emit,
                        video_quality=vq,
                    )
                    self._bridge.person_done.emit(pname, res)
                    ok += 1
                    if pname in remaining:
                        remaining.remove(pname)
                    self._save_persistent_queue(remaining, mode)
                except Exception as e:
                    self._bridge.error.emit(f"{pname}: {e}")
            cancelled = self._cancel_ev.is_set()
            if not cancelled:
                self._save_persistent_queue([], mode)
            self._bridge.all_done.emit(ok, len(names), cancelled)

        threading.Thread(target=worker, daemon=True).start()

    def _on_queue_progress(self, idx: int, total: int, pname: str):
        self._queue_prog.setRange(0, max(1, total))
        self._queue_prog.setValue(idx)
        self._queue_lbl.setText(f"Queue: {idx} / {total} people completed  |  Active: {pname}")

    def _on_file_detail(self, d: Dict[str, Any]):
        tot = max(1, int(d.get("total_files", 0)))
        done = int(d.get("completed_files", 0))
        self._file_prog.setRange(0, tot)
        self._file_prog.setValue(min(done, tot))
        pct = int((done / tot) * 100) if tot else 100
        self._file_lbl.setText(
            f"Person: {d.get('person_name')}  |  Stage: {d.get('stage')}  |  "
            f"File {d.get('current_file_num', 0)}/{tot} ({pct}%)  {d.get('current_filename', '')}"
        )
        eta = d.get("eta_sec")
        eta_str = f"{eta:.1f}s" if eta is not None else "—"
        self._detail_lbl.setText(
            f"Media: {d.get('total_photos', 0)} photos, {d.get('total_videos', 0)} videos  |  "
            f"Prev Processed (Skipped): {d.get('previously_processed', 0)}  |  "
            f"Cache Reused: {d.get('cache_reused', 0)}  |  "
            f"New to Process: {d.get('new_required', 0)}  |  "
            f"Generated Embs: {d.get('newly_generated', 0)}  |  "
            f"Remaining: {d.get('remaining_files', 0)}  |  Failed: {d.get('failed_files', 0)}  |  "
            f"Speed: {d.get('speed_fps', 0.0):.1f} files/s  |  "
            f"Elapsed: {d.get('elapsed_sec', 0.0):.1f}s  |  ETA: {eta_str}"
        )

    def _on_person_done(self, pname: str, res: dict):
        for amb in res.get("ambiguous_ref_photos", []):
            self._pending_ambiguous.append((pname, amb))
        self.refresh()

    def _on_all_done(self, ok: int, total: int, cancelled: bool):
        self._building = False
        self._btn_missing.setEnabled(True)
        self._btn_quick.setEnabled(True)
        self._btn_rebuild.setEnabled(True)
        self._btn_pause.setEnabled(False)
        self._btn_pause.setText("⏸ Pause")
        self._btn_cancel.setEnabled(False)
        self._queue_prog.setValue(total if not cancelled else self._queue_prog.value())
        self._queue_lbl.setText(
            f"Queue {'Cancelled' if cancelled else 'Completed'}: {ok} / {total} people."
        )

        # Present verification queue for any multi-face reference photos/videos
        if self._pending_ambiguous and not cancelled:
            for pname, amb in self._pending_ambiguous:
                dlg = ReferenceFacePickerDialog(
                    pname,
                    amb["source_path"],
                    amb["faces"],
                    preselected=amb.get("preselected"),
                    photo_num=amb.get("photo_num", 1),
                    total_photos=amb.get("total_photos", 1),
                    parent=None,
                )
                rc = dlg.exec()
                if rc == QDialog.DialogCode.Accepted and dlg.selected_faces:
                    select_reference_faces(pname, amb["source_path"], dlg.selected_faces)
                elif rc == QDialog.DialogCode.Rejected:
                    break

        self.refresh()
        self.profiles_updated.emit()

    def _on_error(self, err: str):
        self._file_lbl.setText(f"Warning: {err}")

    def _review_unverified(self):
        names = self._selected_people()
        if not names:
            QMessageBox.information(self, "Select Person", "Select a person first.")
            return
        pname = names[0]
        pending = get_unverified_ref_candidates(pname)
        if pending:
            for amb in pending:
                dlg = ReferenceFacePickerDialog(
                    pname,
                    amb["source_path"],
                    amb["faces"],
                    preselected=amb.get("preselected"),
                    photo_num=amb.get("photo_num", 1),
                    total_photos=amb.get("total_photos", 1),
                    parent=None,
                )
                rc = dlg.exec()
                if rc == QDialog.DialogCode.Accepted and dlg.selected_faces:
                    select_reference_faces(pname, amb["source_path"], dlg.selected_faces)
                elif rc == QDialog.DialogCode.Rejected:
                    break
            self.refresh()
            self.profiles_updated.emit()
            return

        from ..dialogs.person_scan_dialog import PersonAIScanDialog
        dlg = PersonAIScanDialog(pname, parent=None)
        dlg.assignments_changed.connect(self.refresh)
        dlg.show()
        self._child_scan_dlg = dlg

    def _backup_selected(self):
        names = self._selected_people()
        if not names:
            return
        from PySide6.QtCore import QTimer

        def _worker():
            try:
                paths = [str(backup_person_ai_profile(n)) for n in names]
                QTimer.singleShot(0, lambda: QMessageBox.information(
                    self, "Backup Complete", f"Backed up {len(paths)} profile(s):\n" + "\n".join(paths[:5])
                ))
            except Exception as e:
                QTimer.singleShot(0, lambda err=str(e): QMessageBox.warning(self, "Backup Failed", err))

        threading.Thread(target=_worker, daemon=True).start()

    def _restore_profile(self):
        fp, _ = QFileDialog.getOpenFileName(self, "Restore AI Profile", "", "JSON (*.json)")
        if fp:
            from PySide6.QtCore import QTimer

            def _worker():
                try:
                    msg = restore_person_ai_profile(Path(fp))
                    QTimer.singleShot(0, lambda: (
                        self.refresh(),
                        self.profiles_updated.emit(),
                        QMessageBox.information(self, "Restore Complete", msg),
                    ))
                except Exception as e:
                    QTimer.singleShot(0, lambda err=str(e): QMessageBox.warning(self, "Restore Failed", err))

            threading.Thread(target=_worker, daemon=True).start()
