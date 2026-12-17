"""AI Profile Health, Contamination Quarantine & AI Recheck Album Dialog."""
from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any, Dict, List

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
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

from ...core.database import get_db
from ...services.person_ai_service import build_person_references
from ...services.profile_repair_service import (
    audit_person_profile,
    evaluate_recognition_accuracy,
    quarantine_contaminated_references,
    recheck_person_album,
    safe_remove_album_associations,
)


class _RepairBridge(QObject):
    progress = Signal(int, int, str)
    recheck_done = Signal(dict)


class AIProfileHealthDialog(QDialog):
    """Per-person AI Profile Health, Contamination Quarantine & Album Recheck Center."""

    profile_repaired = Signal(str)

    def __init__(self, person_name: str, parent=None):
        super().__init__(parent)
        self.person_name = person_name
        self._audit: Dict[str, Any] = {}
        self._recheck_rows: List[tuple] = []
        self._bridge = _RepairBridge(self)
        self._bridge.progress.connect(self._on_progress)
        self._bridge.recheck_done.connect(self._on_recheck_done)
        self.setWindowTitle(f"AI Profile Health & Album Recheck — {person_name}")
        self.resize(1100, 700)
        self._setup_ui()
        self.run_audit()

    def _setup_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        root.setSpacing(8)

        self._hdr_lbl = QLabel(f"AI Profile Health: {self.person_name}")
        self._hdr_lbl.setStyleSheet("font-size: 16px; font-weight: bold;")
        root.addWidget(self._hdr_lbl)

        self._stats_lbl = QLabel("Auditing…")
        self._stats_lbl.setWordWrap(True)
        self._stats_lbl.setStyleSheet("padding: 8px; border: 1px solid #333333; border-radius: 6px; font-size: 12px;")
        root.addWidget(self._stats_lbl)

        bar = QHBoxLayout()
        for label, cb, primary in (
            ("Audit AI Profile", self.run_audit, False),
            ("Quarantine Contaminated Refs", self._quarantine_refs, True),
            ("Rebuild Clean Profile", self._rebuild_profile, False),
            ("AI Recheck Album", self._start_album_recheck, True),
            ("Remove Incorrect Matches", self._remove_incorrect, False),
            ("Test Recognition Accuracy", self._test_accuracy, False),
        ):
            b = QPushButton(label)
            if primary:
                b.setObjectName("primary")
            b.clicked.connect(cb)
            bar.addWidget(b)
        bar.addStretch()
        root.addLayout(bar)

        self._prog = QProgressBar()
        self._prog.setFixedHeight(10)
        self._prog.hide()
        root.addWidget(self._prog)

        cols = ["Item / Source", "Face #", "Self Sim", "Competing Person", "Competing Sim", "Reason / Classification"]
        self._table = QTableWidget(0, len(cols))
        self._table.setHorizontalHeaderLabels(cols)
        self._table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self._table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        root.addWidget(self._table, 1)

    def run_audit(self):
        a = audit_person_profile(self.person_name)
        self._audit = a
        self._stats_lbl.setText(
            f"Total Refs: {a['total_refs']}  |  Manually Verified: {a['manual_verified']}  |  "
            f"Auto Provisional: {a['auto_generated']}  |  High-Quality: {a['high_quality']}  |  "
            f"Low-Quality: {a['low_quality']}  |  Duplicates: {a['duplicate_refs']}  |  "
            f"Suspicious/Contaminated: {a['suspicious_count']}  |  Conflicts: {a['conflict_count']}  |  "
            f"Quarantined: {a['quarantined_count']}  |  Revision: v{a['profile_revision']}  |  "
            f"Model: {a['model_version']}"
        )
        items = a["suspicious_items"]
        self._table.setRowCount(len(items))
        for r, it in enumerate(items):
            vals = [
                Path(it["source_path"]).name, str(it["face_idx"]), f"{it['sim_self']:.3f}",
                it["competing_person"] or "—", f"{it['sim_competing']:.3f}", it["reason"],
            ]
            for c, v in enumerate(vals):
                self._table.setItem(r, c, QTableWidgetItem(v))

    def _quarantine_refs(self):
        res = quarantine_contaminated_references(self.person_name)
        self.run_audit()
        self.profile_repaired.emit(self.person_name)
        QMessageBox.information(
            self, "Profile Repaired",
            f"Quarantined {res['quarantined_now']} contaminated/outlier reference(s).\n"
            f"Remaining trusted verified references: {res['remaining_verified']}",
        )

    def _rebuild_profile(self):
        build_person_references(self.person_name, mode="quick_update")
        self.run_audit()
        self.profile_repaired.emit(self.person_name)

    def _start_album_recheck(self):
        if getattr(self, "_recheck_active", False):
            return
        self._recheck_active = True
        self._prog.setRange(0, 100)
        self._prog.setValue(0)
        self._prog.show()

        def run():
            try:
                res = recheck_person_album(
                    self.person_name,
                    progress_cb=lambda c, t, n: self._bridge.progress.emit(c, t, n),
                )
                with get_db(readonly=True) as conn:
                    rows = conn.execute(
                        "SELECT path, face_idx, new_score, competing_person, competing_score, classification "
                        "FROM album_recheck_results WHERE person_name = ? ORDER BY new_score ASC",
                        (self.person_name,),
                    ).fetchall()
                res["_rows"] = rows
            except Exception as e:
                res = {"counts": {}, "_rows": [], "error": str(e)}
            self._bridge.recheck_done.emit(res)

        threading.Thread(target=run, daemon=True).start()

    def _on_progress(self, cur: int, tot: int, name: str):
        self._prog.setRange(0, max(1, tot))
        self._prog.setValue(cur)

    def _on_recheck_done(self, res: dict):
        self._recheck_active = False
        self._prog.hide()
        if res.get("error"):
            QMessageBox.warning(self, "Album Recheck Failed", res["error"])
            return
        rows = res.get("_rows", [])
        self._recheck_rows = rows
        self._table.setRowCount(len(rows))
        for r, (p, fidx, ns, cp, cs, cls) in enumerate(rows):
            vals = [p, str(fidx), f"{ns:.2f}", cp or "—", f"{cs:.2f}", cls]
            for c, v in enumerate(vals):
                self._table.setItem(r, c, QTableWidgetItem(v))
        QMessageBox.information(self, "Album Recheck Complete", json.dumps(res["counts"], indent=2))

    def _remove_incorrect(self):
        with get_db(readonly=True) as conn:
            bad = [
                r[0] for r in conn.execute(
                    "SELECT path FROM album_recheck_results WHERE person_name = ? "
                    "AND classification IN ('Likely incorrect person', 'No matching face found', 'Conflicting identity')",
                    (self.person_name,),
                ).fetchall()
            ]
        if not bad:
            QMessageBox.information(self, "Clean", "No incorrect matches queued for removal. Run AI Recheck Album first.")
            return
        ans = QMessageBox.question(
            self, "Safe Album Cleanup",
            f"Safely remove {len(bad)} incorrect association(s) from {self.person_name}?\n"
            "Original media and other people's tags are preserved; sorted copies are moved to quarantine.",
        )
        if ans == QMessageBox.StandardButton.Yes:
            res = safe_remove_album_associations(self.person_name, bad)
            self.profile_repaired.emit(self.person_name)
            QMessageBox.information(self, "Cleanup Complete", f"Removed {res['removed']} association(s); quarantined {res['quarantined_copies']} sorted copies.")

    def _test_accuracy(self):
        ev = evaluate_recognition_accuracy([self.person_name, "javi", "aishu"], max_per_person=30)
        QMessageBox.information(
            self, "Validation Accuracy Report",
            f"Tested Held-Out Photos: {ev['tested_photos']}\n"
            f"Precision: {ev['precision']*100:.1f}%\n"
            f"Recall: {ev['recall']*100:.1f}%\n"
            f"False Acceptance Rate: {ev['false_acceptance_rate']*100:.2f}%\n"
            f"Routed to Manual Review: {ev['routed_to_review']}",
        )
