"""Unified Background Operations Center & Freeze Diagnostics Dialog."""
from __future__ import annotations

import json
from typing import Any, Dict, List

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ...core.database import run_wal_checkpoint
from ...services.bulk_operation_service import get_bulk_engine, undo_journal_operation
from ...services.diagnostics_service import get_diagnostics_summary
from ...services.resource_manager_service import get_resource_manager


class OperationsCenterDialog(QDialog):
    """Non-modal unified Background Operations & Watchdog Diagnostics dashboard."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Background Operations Center & Freeze Diagnostics")
        self.resize(960, 580)
        self._ops: List[Dict[str, Any]] = []
        self._setup_ui()
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.refresh)
        self._timer.start(1000)
        self.refresh()

    def _setup_ui(self):
        root = QVBoxLayout(self)
        tabs = QTabWidget()

        # Tab 1: Unified Operations
        w_ops = QWidget()
        ol = QVBoxLayout(w_ops)
        self._tbl_ops = QTableWidget(0, 8)
        self._tbl_ops.setHorizontalHeaderLabels([
            "Operation ID", "Type", "Status", "Stage", "Progress", "Failed", "Speed", "Elapsed",
        ])
        self._tbl_ops.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        ol.addWidget(self._tbl_ops, 1)

        ob = QHBoxLayout()
        b_can = QPushButton("Cancel Selected")
        b_can.clicked.connect(self._cancel_selected)
        b_undo = QPushButton("↶ Undo Selected")
        b_undo.clicked.connect(self._undo_selected)
        b_ref = QPushButton("Refresh")
        b_ref.clicked.connect(self.refresh)
        for b in (b_can, b_undo, b_ref):
            ob.addWidget(b)
        ob.addStretch()
        ol.addLayout(ob)
        tabs.addTab(w_ops, "Background Operations")

        # Tab 2: Diagnostics & Resource Manager
        w_diag = QWidget()
        dl = QVBoxLayout(w_diag)
        top_d = QHBoxLayout()
        self._lbl_res = QLabel("Loading…")
        top_d.addWidget(self._lbl_res, 1)
        top_d.addWidget(QLabel("Mode:"))
        self._cb_mode = QComboBox()
        for m in ("balanced", "performance", "low_resource", "background"):
            self._cb_mode.addItem(m, m)
        self._cb_mode.setCurrentText(get_resource_manager().mode)
        self._cb_mode.currentIndexChanged.connect(lambda: get_resource_manager().set_mode(self._cb_mode.currentData()))
        top_d.addWidget(self._cb_mode)
        b_wal = QPushButton("Run WAL Checkpoint")
        b_wal.clicked.connect(self._run_wal)
        top_d.addWidget(b_wal)
        dl.addLayout(top_d)

        self._txt_diag = QTextEdit()
        self._txt_diag.setReadOnly(True)
        dl.addWidget(self._txt_diag, 1)
        tabs.addTab(w_diag, "Freeze Watchdog & Diagnostics")

        root.addWidget(tabs, 1)

    def refresh(self):
        self._ops = get_bulk_engine().list_operations()
        self._tbl_ops.setRowCount(len(self._ops))
        for r, op in enumerate(self._ops):
            tot = op["total"] or 0
            done = op["completed"] or 0
            pct = int(done * 100 / tot) if tot else 0
            vals = [
                op["op_id"], op["op_type"], op["status"], op["stage"],
                f"{done}/{tot} ({pct}%)", str(op["failed"]),
                f"{op['speed_ips']}/s", f"{op['elapsed_sec']}s",
            ]
            for c, v in enumerate(vals):
                self._tbl_ops.setItem(r, c, QTableWidgetItem(v))

        diag = get_diagnostics_summary()
        bud = get_resource_manager().get_budget()
        self._lbl_res.setText(
            f"RAM: {diag['ram_mb']} MB  |  CPU: {diag['cpu_pct']:.0f}%  |  "
            f"UI p95 Latency: {diag['ui_p95_latency_ms']} ms  |  "
            f"Stalls: {len(diag['recent_stalls'])}  |  Disk Free: {bud['disk_free_gb']} GB"
        )
        self._txt_diag.setPlainText(json.dumps({
            "resource_budget": bud,
            "active_operations": diag["active_operations"],
            "recent_stalls": diag["recent_stalls"][-10:],
            "slow_operations": diag["slow_operations"][-15:],
        }, indent=2))

    def _selected_op_id(self) -> str | None:
        rows = sorted({i.row() for i in self._tbl_ops.selectedIndexes()})
        if rows and 0 <= rows[0] < len(self._ops):
            return self._ops[rows[0]]["op_id"]
        return None

    def _cancel_selected(self):
        oid = self._selected_op_id()
        if oid:
            get_bulk_engine().cancel_operation(oid)
            self.refresh()

    def _undo_selected(self):
        oid = self._selected_op_id()
        if oid:
            try:
                res = undo_journal_operation(oid)
                QMessageBox.information(self, "Undone", f"Undone {res['undone_count']} item(s).")
                self.refresh()
            except Exception as ex:
                QMessageBox.warning(self, "Undo", str(ex))

    def _run_wal(self):
        import threading
        import shiboken6
        from PySide6.QtCore import QTimer

        def _worker():
            try:
                busy, log_p, chk_p = run_wal_checkpoint("PASSIVE")
                QTimer.singleShot(0, lambda: (
                    QMessageBox.information(
                        self, "WAL Checkpoint", f"busy={busy}, log_frames={log_p}, checkpointed={chk_p}"
                    ) if shiboken6.isValid(self) else None
                ))
            except Exception as ex:
                QTimer.singleShot(0, lambda err=str(ex): (
                    QMessageBox.warning(self, "WAL Checkpoint Failed", err) if shiboken6.isValid(self) else None
                ))

        threading.Thread(target=_worker, daemon=True).start()
