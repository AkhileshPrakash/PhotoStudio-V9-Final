"""Global Pending Review Manager Dialog (People, AI Face & Task Manager)."""
from __future__ import annotations

import threading
from pathlib import Path
from typing import Any, Dict, List, Optional

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from ...services.review_and_scope_service import (
    export_review_summary,
    get_global_pending_review_summary,
    reject_pending_for_people,
    reset_pending_decisions,
    undo_review_action,
)


class _BulkBridge(QObject):
    done = Signal(str, object)


class GlobalPendingReviewDialog(QDialog):
    """Global Pending Review Manager across all people and groups."""

    open_person_review = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Global Pending Review Manager")
        self.resize(980, 580)
        self._rows: List[Dict[str, Any]] = []
        self._last_audit_id: Optional[str] = None
        self._bridge = _BulkBridge(self)
        self._bridge.done.connect(self._on_async_done)
        self._setup_ui()
        self.refresh()

    def _setup_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        root.setSpacing(8)

        hdr = QHBoxLayout()
        lbl = QLabel("Global Pending Review Manager")
        lbl.setStyleSheet("font-size: 17px; font-weight: 700;")
        hdr.addWidget(lbl, 1)
        b_sel_all = QPushButton("Select All")
        b_sel_all.clicked.connect(lambda: self._table.selectAll())
        b_ref = QPushButton("Refresh")
        b_ref.clicked.connect(self.refresh)
        b_undo = QPushButton("↶ Undo Last Reject")
        b_undo.clicked.connect(self._undo_last)
        for b in (b_sel_all, b_ref, b_undo):
            hdr.addWidget(b)
        root.addLayout(hdr)

        self._table = QTableWidget(0, 7)
        self._table.setHorizontalHeaderLabels([
            "Person", "Pending", "Newly Discovered", "High Confidence",
            "Ambiguous", "Failed Verification", "Last Scan",
        ])
        self._table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self._table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        root.addWidget(self._table, 1)

        self._status_lbl = QLabel("")
        self._status_lbl.setStyleSheet("font-size: 12px; color: #BDB76B;")
        root.addWidget(self._status_lbl)

        btns = QHBoxLayout()
        b_rev = QPushButton("Review Selected Person")
        b_rev.setObjectName("primary")
        b_rev.clicked.connect(self._review_selected)
        b_recheck = QPushButton("Recheck Selected Pending")
        b_recheck.clicked.connect(self._recheck_selected)
        b_rej = QPushButton("Reject All Pending (Selected)…")
        b_rej.clicked.connect(self._reject_selected)
        b_rst = QPushButton("Reset Pending Decisions")
        b_rst.clicked.connect(self._reset_selected)
        b_exp = QPushButton("Export Review Summary…")
        b_exp.clicked.connect(self._export_summary)
        for b in (b_rev, b_recheck, b_rej, b_rst, b_exp):
            btns.addWidget(b)
        root.addLayout(btns)

    def refresh(self):
        self._rows = get_global_pending_review_summary()
        self._table.setRowCount(len(self._rows))
        tot_p = 0
        for r, item in enumerate(self._rows):
            tot_p += item["pending_count"]
            vals = [
                item["person_name"],
                str(item["pending_count"]),
                str(item["newly_discovered"]),
                str(item["high_confidence"]),
                str(item["ambiguous"]),
                str(item["failed_verification"]),
                item["last_scan_date"],
            ]
            for c, v in enumerate(vals):
                self._table.setItem(r, c, QTableWidgetItem(v))
        self._status_lbl.setText(f"People: {len(self._rows)}  |  Total Pending Associations: {tot_p}")

    def _selected_people(self) -> List[str]:
        rows = sorted({i.row() for i in self._table.selectedIndexes()})
        return [self._rows[r]["person_name"] for r in rows if 0 <= r < len(self._rows)]

    def _review_selected(self):
        people = self._selected_people()
        if not people:
            return
        self.open_person_review.emit(people[0])

    def _recheck_selected(self):
        people = self._selected_people()
        if not people:
            return
        self._status_lbl.setText(f"Rechecking pending matches for {len(people)} person(s)…")
        def _run():
            from ...services.profile_repair_service import recheck_person_album
            done_cnt = 0
            for p in people:
                try:
                    recheck_person_album(p)
                    done_cnt += 1
                except Exception:
                    pass
            self._bridge.done.emit("recheck", {"count": done_cnt})
        threading.Thread(target=_run, daemon=True).start()

    def _reject_selected(self):
        people = self._selected_people()
        if not people:
            return
        preview = reject_pending_for_people(people, dry_run=True)
        cnt = preview["affected_count"]
        if cnt == 0:
            QMessageBox.information(self, "Reject Pending", "No pending matches found for selected people.")
            return
        msg = (
            f"Reject {cnt} pending review association(s) across {len(people)} person(s)?\n\n"
            "• Original photographs and videos will NOT be deleted.\n"
            "• Confirmed album matches and other people's associations will NOT be changed.\n"
            "• Action is reversible via Undo Last Reject."
        )
        if QMessageBox.question(self, "Confirm Pending Rejection", msg) == QMessageBox.StandardButton.Yes:
            self._status_lbl.setText(f"Rejecting {cnt} pending associations…")
            def _run():
                res = reject_pending_for_people(people, dry_run=False)
                self._bridge.done.emit("reject", res)
            threading.Thread(target=_run, daemon=True).start()

    def _reset_selected(self):
        people = self._selected_people()
        if not people:
            return
        if QMessageBox.question(
            self, "Reset Pending Decisions",
            f"Reset pending and rejected scan decisions for {len(people)} person(s) so they can be rescanned?",
        ) == QMessageBox.StandardButton.Yes:
            res = reset_pending_decisions(people)
            QMessageBox.information(self, "Reset Complete", f"Reset {res['reset_count']} decision row(s).")
            self.refresh()

    def _undo_last(self):
        if not self._last_audit_id:
            QMessageBox.information(self, "Undo", "No bulk rejection in this session.")
            return
        res = undo_review_action(self._last_audit_id)
        self._last_audit_id = None
        QMessageBox.information(self, "Undo Complete", f"Restored {res['restored_count']} pending association(s).")
        self.refresh()

    def _export_summary(self):
        people = self._selected_people() or None
        path, _ = QFileDialog.getSaveFileName(self, "Export Review Summary", "pending_review_summary.json", "JSON (*.json)")
        if path:
            export_review_summary(people, Path(path))
            QMessageBox.information(self, "Exported", f"Saved review summary to:\n{path}")

    def _on_async_done(self, kind: str, res: Any):
        if kind == "reject":
            self._last_audit_id = res.get("audit_id")
            QMessageBox.information(self, "Rejected", f"Rejected {res.get('affected_count', 0)} pending association(s).")
        elif kind == "recheck":
            QMessageBox.information(self, "Recheck Complete", f"Rechecked {res.get('count', 0)} person(s).")
        self.refresh()
