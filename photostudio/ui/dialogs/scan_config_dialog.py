"""Common Scan Configuration Dialog (People, AI Face & Task Manager)."""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
)

from ...services.distributed_scheduler_service import get_distributed_overview
from ...services.person_group_service import list_person_groups
from ...services.review_and_scope_service import estimate_scan_scope


class ScanConfigDialog(QDialog):
    """Unified scan scope, recognition mode, pending policy & device assignment dialog."""

    def __init__(self, person_name: Optional[str] = None, parent=None):
        super().__init__(parent)
        self.person_name = person_name
        self.setWindowTitle(f"Scan Configuration{f' — {person_name}' if person_name else ''}")
        self.resize(520, 480)
        self._setup_ui()
        self._update_estimate()

    def _setup_ui(self):
        root = QVBoxLayout(self)
        form = QFormLayout()

        self._cb_scope = QComboBox()
        for label, key in [
            ("Entire Library", "entire_library"),
            ("Selected Folder(s) (comma-separated)", "folders"),
            ("Selected Album(s) (comma-separated)", "albums"),
            ("Existing Person Album", "person_album"),
            ("Entire Person Group", "person_group"),
            ("Selected Media Paths (comma-separated)", "selected_media"),
            ("Newly Imported / Unprocessed Only", "unprocessed"),
            ("Pending Review Media Only", "pending_review"),
            ("Previously Failed Media Only", "failed_media"),
        ]:
            self._cb_scope.addItem(label, key)
        self._cb_scope.currentIndexChanged.connect(self._on_scope_changed)
        form.addRow("Scan Scope:", self._cb_scope)

        self._ed_targets = QLineEdit()
        self._ed_targets.setPlaceholderText("Optional: folder prefix, album name, or group ID")
        self._ed_targets.textChanged.connect(self._update_estimate)
        form.addRow("Target(s):", self._ed_targets)

        self._cb_group = QComboBox()
        for g in list_person_groups():
            self._cb_group.addItem(f"{g['name']} ({len(g['members'])} members)", g["group_id"])
        self._cb_group.setVisible(False)
        self._cb_group.currentIndexChanged.connect(self._update_estimate)
        form.addRow("Person Group:", self._cb_group)

        self._chk_sub = QCheckBox("Include Subfolders")
        self._chk_sub.setChecked(True)
        self._chk_sub.toggled.connect(self._update_estimate)
        form.addRow("", self._chk_sub)

        self._cb_kind = QComboBox()
        self._cb_kind.addItem("Both Photos & Videos", "both")
        self._cb_kind.addItem("Photographs Only", "photo")
        self._cb_kind.addItem("Videos Only", "video")
        self._cb_kind.currentIndexChanged.connect(self._update_estimate)
        form.addRow("Media Types:", self._cb_kind)

        self._cb_mode = QComboBox()
        self._cb_mode.addItem("Balanced (Recommended — >= 98% Precision)", "balanced")
        self._cb_mode.addItem("Strict (Highest Precision)", "strict")
        self._cb_mode.addItem("Discovery (Route to Pending Review)", "discovery")
        form.addRow("Recognition Mode:", self._cb_mode)

        self._cb_pending = QComboBox()
        self._cb_pending.addItem("Keep Existing Pending Reviews", "keep")
        self._cb_pending.addItem("Recheck All Pending Files", "recheck")
        self._cb_pending.addItem("Reject All Pending Files First", "reject_all")
        self._cb_pending.addItem("Reset Pending Decisions & Rescan", "reset_rescan")
        form.addRow("Pending Policy:", self._cb_pending)

        self._cb_qual = QComboBox()
        self._cb_qual.addItem("Standard (Fast)", "standard")
        self._cb_qual.addItem("High (2x2 Tiling + Thorough Video)", "high")
        form.addRow("Scan Quality:", self._cb_qual)

        self._sp_pri = QSpinBox()
        self._sp_pri.setRange(1, 10)
        self._sp_pri.setValue(5)
        form.addRow("Task Priority (1=Highest):", self._sp_pri)

        self._cb_dev = QComboBox()
        self._cb_dev.addItem("Automatic — Best Available Device", "automatic")
        try:
            for d in get_distributed_overview()["devices"]:
                self._cb_dev.addItem(f"{d['device_name']} ({d['state']})", d["device_id"])
        except Exception:
            pass
        form.addRow("Device Assignment:", self._cb_dev)

        root.addLayout(form)

        self._est_lbl = QLabel("Estimating…")
        self._est_lbl.setStyleSheet("color: #D4AF37; font-weight: 600; padding: 6px 0;")
        root.addWidget(self._est_lbl)

        btns = QHBoxLayout()
        btns.addStretch()
        b_ok = QPushButton("Start / Queue Scan")
        b_ok.setObjectName("primary")
        b_ok.clicked.connect(self.accept)
        b_can = QPushButton("Cancel")
        b_can.clicked.connect(self.reject)
        btns.addWidget(b_ok)
        btns.addWidget(b_can)
        root.addLayout(btns)

    def _on_scope_changed(self):
        st = self._cb_scope.currentData()
        self._cb_group.setVisible(st == "person_group")
        self._ed_targets.setVisible(st != "person_group")
        self._update_estimate()

    def get_config(self) -> Dict[str, Any]:
        st = self._cb_scope.currentData()
        if st == "person_group":
            gid = self._cb_group.currentData()
            targets = [gid] if gid else []
        else:
            raw = self._ed_targets.text().strip()
            targets = [x.strip() for x in raw.split(",") if x.strip()] if raw else []
        did = self._cb_dev.currentData()
        return {
            "scope_type": st,
            "targets": targets,
            "include_subfolders": self._chk_sub.isChecked(),
            "media_kind": self._cb_kind.currentData(),
            "recognition_mode": self._cb_mode.currentData(),
            "pending_policy": self._cb_pending.currentData(),
            "scan_quality": self._cb_qual.currentData(),
            "priority": self._sp_pri.value(),
            "assignment_policy": "automatic" if did == "automatic" else "preferred",
            "preferred_device_id": None if did == "automatic" else did,
        }

    def _update_estimate(self):
        try:
            est = estimate_scan_scope(self.get_config(), person_name=self.person_name)
            self._est_lbl.setText(
                f"Estimated Scope: {est['total_files']} file(s) ({est['photos']} photos, {est['videos']} videos)"
            )
        except Exception as ex:
            self._est_lbl.setText(f"Estimate unavailable: {ex}")
