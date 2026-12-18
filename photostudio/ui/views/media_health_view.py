"""Media Health & Safe Video Recovery Dashboard."""
from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any, Dict, List

from PySide6.QtCore import QObject, Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ...core.config import SOURCE_DIR
from ...services.media_health_service import (
    diagnose_media_file,
    get_media_health_rows,
    get_media_health_summary,
    recheck_flagged_unreadable,
    recover_video_safe,
    save_media_health_rows,
)


class _HealthBridge(QObject):
    progress = Signal(int, int, str)
    done = Signal(dict)


class MediaHealthView(QWidget):
    """Dedicated dashboard for diagnosing, classifying, and safely recovering media."""

    status_message = Signal(str)
    open_media_viewer = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._rows: List[Dict[str, Any]] = []
        self._cancel_ev = threading.Event()
        self._bridge = _HealthBridge(self)
        self._bridge.progress.connect(self._on_progress)
        self._bridge.done.connect(self._on_recheck_done)
        self._setup_ui()

    def _setup_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 10, 14, 10)
        root.setSpacing(8)

        hdr = QHBoxLayout()
        title = QLabel("Media Health & Safe Video Recovery")
        title.setStyleSheet("font-size: 18px; font-weight: bold;")
        hdr.addWidget(title)
        hdr.addStretch()
        self._summary_lbl = QLabel("Loading…")
        self._summary_lbl.setStyleSheet("font-size: 12px;")
        hdr.addWidget(self._summary_lbl)
        root.addLayout(hdr)

        bar = QHBoxLayout()
        bar.setSpacing(6)
        self._filter_combo = QComboBox()
        for st in (
            "all", "Healthy", "Confirmed corruption", "Incomplete file",
            "Unsupported codec", "Missing file", "Successfully recovered",
        ):
            self._filter_combo.addItem(f"Filter: {st}", st)
        self._filter_combo.currentIndexChanged.connect(self.refresh)
        bar.addWidget(self._filter_combo)

        b_recheck_all = QPushButton("Recheck All Flagged")
        b_recheck_all.setObjectName("primary")
        b_recheck_all.clicked.connect(self._recheck_all_flagged)
        bar.addWidget(b_recheck_all)

        b_recheck_sel = QPushButton("Recheck Selected")
        b_recheck_sel.clicked.connect(self._recheck_selected)
        bar.addWidget(b_recheck_sel)

        b_recover = QPushButton("Attempt Safe Recovery")
        b_recover.clicked.connect(self._recover_selected)
        bar.addWidget(b_recover)

        b_play = QPushButton("Play Original")
        b_play.clicked.connect(self._play_selected)
        bar.addWidget(b_play)

        b_loc = QPushButton("Open Location")
        b_loc.clicked.connect(self._open_location)
        bar.addWidget(b_loc)

        b_det = QPushButton("Technical Details")
        b_det.clicked.connect(self._show_details)
        bar.addWidget(b_det)

        b_exp = QPushButton("Export Report")
        b_exp.clicked.connect(self._export_report)
        bar.addWidget(b_exp)

        bar.addStretch()
        root.addLayout(bar)

        self._prog = QProgressBar()
        self._prog.setFixedHeight(10)
        self._prog.hide()
        root.addWidget(self._prog)

        cols = [
            "Path", "Type", "Status", "Codec", "Container",
            "Duration (s)", "Resolution", "OpenCV", "FFmpeg", "Detail",
        ]
        self._table = QTableWidget(0, len(cols))
        self._table.setHorizontalHeaderLabels(cols)
        self._table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self._table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        root.addWidget(self._table, 1)

    def refresh(self):
        s = get_media_health_summary()
        self._summary_lbl.setText(
            f"Checked: {s['total_checked']}  |  Healthy: {s['healthy']}  |  "
            f"Unsupported: {s['unsupported']}  |  Corrupted: {s['corrupted']}  |  "
            f"Recovered: {s['recoverable']}  |  Missing: {s['missing']}  |  Pending: {s['pending_checks']}"
        )
        flt = str(self._filter_combo.currentData() or "all")
        self._rows = get_media_health_rows(flt, limit=500)
        self._table.setRowCount(len(self._rows))
        for r, row in enumerate(self._rows):
            res = f"{row['width']}x{row['height']}" if row["width"] else "—"
            vals = [
                row["path"], row["media_kind"], row["status"], row["codec"] or "—",
                row["container"] or "—", f"{row['duration']:.1f}", res,
                "OK" if row["opencv_ok"] else "Fail",
                "OK" if row["ffmpeg_ok"] else "Fail",
                row["error_detail"] or "",
            ]
            for c, v in enumerate(vals):
                self._table.setItem(r, c, QTableWidgetItem(v))

    def _selected_rows(self) -> List[Dict[str, Any]]:
        idxs = sorted({i.row() for i in self._table.selectedIndexes()})
        return [self._rows[i] for i in idxs if 0 <= i < len(self._rows)]

    def _recheck_all_flagged(self):
        if getattr(self, "_recheck_active", False):
            return
        self._recheck_active = True
        self._cancel_ev.clear()
        self._prog.setRange(0, 100)
        self._prog.setValue(0)
        self._prog.show()

        def run():
            try:
                res = recheck_flagged_unreadable(
                    progress_cb=lambda c, t, n: self._bridge.progress.emit(c, t, n),
                    cancel_check=self._cancel_ev.is_set,
                )
            except Exception as e:
                res = {"total": 0, "healthy": 0, "corrupted": 0, "unsupported": 0, "missing": 0, "error": str(e)}
            self._bridge.done.emit(res)

        threading.Thread(target=run, daemon=True).start()

    def _on_progress(self, cur: int, tot: int, name: str):
        self._prog.setRange(0, max(1, tot))
        self._prog.setValue(cur)
        self.status_message.emit(f"Diagnosing ({cur}/{tot}): {name}")

    def _on_recheck_done(self, res: dict):
        self._recheck_active = False
        self._prog.hide()
        if res.get("error"):
            QMessageBox.warning(self, "Media Health Recheck Failed", res["error"])
            return
        self.refresh()
        QMessageBox.information(
            self, "Media Health Recheck Complete",
            f"Checked: {res['total']}\n"
            f"Healthy (false-positive cleared): {res['healthy']}\n"
            f"Confirmed Corrupted: {res['corrupted']}\n"
            f"Unsupported: {res['unsupported']}\n"
            f"Missing: {res['missing']}",
        )

    def _recheck_selected(self):
        sel = self._selected_rows()
        if not sel:
            return
        from PySide6.QtCore import QTimer

        def _worker():
            try:
                updated = [diagnose_media_file(r["path"], r["media_kind"]) for r in sel]
                save_media_health_rows(updated)
                QTimer.singleShot(0, self.refresh)
            except Exception as e:
                QTimer.singleShot(0, lambda err=str(e): QMessageBox.warning(self, "Recheck Failed", err))

        threading.Thread(target=_worker, daemon=True).start()

    def _recover_selected(self):
        sel = self._selected_rows()
        if not sel:
            return
        from PySide6.QtCore import QTimer
        target_path = sel[0]["path"]

        def _worker():
            try:
                res = recover_video_safe(target_path)
                QTimer.singleShot(0, lambda: self._on_recover_done(res))
            except Exception as e:
                QTimer.singleShot(0, lambda err=str(e): QMessageBox.warning(self, "Recovery Failed", err))

        threading.Thread(target=_worker, daemon=True).start()

    def _on_recover_done(self, res: dict):
        self.refresh()
        if res["ok"]:
            QMessageBox.information(
                self, "Video Recovered Safely",
                f"Recovered via {res['method']} (original preserved):\n{res['recovered_path']}",
            )
        else:
            QMessageBox.warning(self, "Recovery Failed", res.get("error", "Unable to recover file"))

    def _play_selected(self):
        sel = self._selected_rows()
        if sel:
            self.open_media_viewer.emit(sel[0]["path"])

    def _open_location(self):
        sel = self._selected_rows()
        if sel:
            fp = SOURCE_DIR / sel[0]["path"]
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(fp.parent)))

    def _show_details(self):
        sel = self._selected_rows()
        if sel:
            QMessageBox.information(self, "Technical Details", json.dumps(sel[0], indent=2))

    def _export_report(self):
        fp, _ = QFileDialog.getSaveFileName(self, "Export Media Health Report", "media_health_report.json", "JSON (*.json)")
        if fp:
            data = {"summary": get_media_health_summary(), "rows": get_media_health_rows("all", limit=2000)}
            Path(fp).write_text(json.dumps(data, indent=2))
            self.status_message.emit(f"Exported Media Health report to {fp}")
