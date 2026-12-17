"""Dedicated Mobile Devices & Local-Network Sync Management Page."""
from __future__ import annotations

import hashlib
import json
import socket
from typing import Any, Dict, List

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ...core.database import get_db
from ...services.controller_server import _ensure_tls_certs
from ...services.mobile_sync_service import (
    DEFAULT_MOBILE_PERMISSIONS,
    approve_mobile_device,
    create_mobile_pairing_code,
    list_mobile_devices,
    list_mobile_sync_rules,
    rename_mobile_device,
    revoke_mobile_device,
    set_mobile_permissions,
)


class MobileDevicesView(QWidget):
    """Manage paired Android devices, permission scopes, sync rules & transfer history."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._devices: List[Dict[str, Any]] = []
        self._setup_ui()
        self.refresh()

    def _setup_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 14, 20, 14)
        root.setSpacing(10)

        hdr = QHBoxLayout()
        tbox = QVBoxLayout()
        h1 = QLabel("Mobile Devices & Local Network Sync")
        h1.setStyleSheet("font-size: 22px; font-weight: 700;")
        sub = QLabel("PhotoStudio Mobile clients (separate from AI processing workers · local Wi-Fi only)")
        sub.setStyleSheet("font-size: 12px; color: #BDB76B;")
        tbox.addWidget(h1)
        tbox.addWidget(sub)
        hdr.addLayout(tbox, 1)

        b_pair = QPushButton("+ Pair Phone (QR / Code)")
        b_pair.setObjectName("primary")
        b_pair.clicked.connect(self._pair_phone)
        b_ref = QPushButton("Refresh")
        b_ref.clicked.connect(self.refresh)
        hdr.addWidget(b_pair)
        hdr.addWidget(b_ref)
        root.addLayout(hdr)

        tabs = QTabWidget()

        # Tab 1: Paired Mobile Devices
        w_dev = QWidget()
        dl = QVBoxLayout(w_dev)
        self._tbl_devs = QTableWidget(0, 7)
        self._tbl_devs.setHorizontalHeaderLabels([
            "Phone Name", "Model / OS", "Status", "IP Address", "Last Seen", "Private Auth", "Permissions",
        ])
        self._tbl_devs.horizontalHeader().setSectionResizeMode(6, QHeaderView.ResizeMode.Stretch)
        dl.addWidget(self._tbl_devs, 1)

        dbtns = QHBoxLayout()
        b_app = QPushButton("Approve Selected")
        b_app.setObjectName("primary")
        b_app.clicked.connect(self._approve_selected)
        b_ren = QPushButton("Rename…")
        b_ren.clicked.connect(self._rename_selected)
        b_perm = QPushButton("Edit Permissions…")
        b_perm.clicked.connect(self._edit_permissions)
        b_rev = QPushButton("Revoke / Disconnect")
        b_rev.clicked.connect(self._revoke_selected)
        for b in (b_app, b_ren, b_perm, b_rev):
            dbtns.addWidget(b)
        dbtns.addStretch()
        dl.addLayout(dbtns)
        tabs.addTab(w_dev, "Paired Mobile Devices")

        # Tab 2: Sync Rules
        w_rules = QWidget()
        rl = QVBoxLayout(w_rules)
        self._tbl_rules = QTableWidget(0, 6)
        self._tbl_rules.setHorizontalHeaderLabels([
            "Device ID", "Phone Folder", "PC Destination", "Sync Mode", "Enabled", "Last Sync",
        ])
        self._tbl_rules.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        rl.addWidget(self._tbl_rules, 1)
        tabs.addTab(w_rules, "Synchronization Rules")

        # Tab 3: Transfer History
        w_tr = QWidget()
        tl = QVBoxLayout(w_tr)
        self._tbl_tr = QTableWidget(0, 6)
        self._tbl_tr.setHorizontalHeaderLabels([
            "Transfer ID", "Direction", "Destination", "Progress", "Status", "Updated",
        ])
        self._tbl_tr.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        tl.addWidget(self._tbl_tr, 1)
        tabs.addTab(w_tr, "Transfer History")

        # Tab 4: Android APK Distribution
        w_apk = QWidget()
        al = QVBoxLayout(w_apk)
        ah = QHBoxLayout()
        ah.addWidget(QLabel("Package: com.photostudio.gallery (Min SDK 28 / Android 9+)"))
        ah.addStretch()
        b_imp_apk = QPushButton("Import Signed APK…")
        b_imp_apk.setObjectName("primary")
        b_imp_apk.clicked.connect(self._import_apk)
        ah.addWidget(b_imp_apk)
        al.addLayout(ah)
        self._tbl_apk = QTableWidget(0, 6)
        self._tbl_apk.setHorizontalHeaderLabels([
            "Channel", "Version", "Code", "Min SDK", "SHA-256", "Uploaded",
        ])
        self._tbl_apk.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        al.addWidget(self._tbl_apk, 1)
        tabs.addTab(w_apk, "Android APK Distribution")

        root.addWidget(tabs, 1)

    def refresh(self):
        self._devices = list_mobile_devices()
        self._tbl_devs.setRowCount(len(self._devices))
        for r, d in enumerate(self._devices):
            st = "Revoked" if d["revoked"] else ("Pending Approval" if d.get("approval_status") == "pending" else "Authorized")
            itype = "Secure Folder" if d.get("installation_type") == "secure_folder" else "Normal"
            perms_on = ", ".join(k for k, v in d["permissions"].items() if v)
            vals = [
                f"{d['device_name'] or d['device_id']} [{itype}]",
                f"{d['device_model'] or 'Android'} {d['os_version'] or ''} (APK {d.get('apk_version') or '?'})".strip(),
                st,
                d["ip_address"] or "—",
                d["last_seen"] or "—",
                "Yes" if d["private_authorized"] else "No (Excluded)",
                f"Dest: {d.get('backup_dest_dir') or '—'} | {perms_on}",
            ]
            for c, v in enumerate(vals):
                self._tbl_devs.setItem(r, c, QTableWidgetItem(v))

        rules = list_mobile_sync_rules()
        self._tbl_rules.setRowCount(len(rules))
        for r, ru in enumerate(rules):
            vals = [
                ru["device_id"], ru["phone_folder"], ru["pc_dest_folder"],
                ru["sync_mode"], "Yes" if ru["enabled"] else "No", ru["last_sync_at"] or "—",
            ]
            for c, v in enumerate(vals):
                self._tbl_rules.setItem(r, c, QTableWidgetItem(v))

        with get_db(readonly=True) as conn:
            trs = conn.execute(
                "SELECT transfer_id, direction, dest_path, bytes_transferred, file_size, status, updated_at "
                "FROM mobile_transfers ORDER BY updated_at DESC LIMIT 100"
            ).fetchall()
        self._tbl_tr.setRowCount(len(trs))
        for r, tr in enumerate(trs):
            tot = int(tr[4] or 0)
            done = int(tr[3] or 0)
            pct = f"{done}/{tot} B ({int(done*100/tot)}%)" if tot > 0 else f"{done} B"
            vals = [tr[0], tr[1], tr[2], pct, tr[5], tr[6]]
            for c, v in enumerate(vals):
                self._tbl_tr.setItem(r, c, QTableWidgetItem(str(v)))

        from ...services.mobile_extended_service import get_apk_manifest_with_history
        hist = get_apk_manifest_with_history().get("history", [])
        self._tbl_apk.setRowCount(len(hist))
        for r, rel in enumerate(hist):
            vals = [
                rel["channel"], rel["version_name"], str(rel["version_code"]),
                str(rel["min_sdk"]), rel["sha256"][:24] + "…", rel["created_at"],
            ]
            for c, v in enumerate(vals):
                self._tbl_apk.setItem(r, c, QTableWidgetItem(v))

    def _selected_device(self) -> Dict[str, Any] | None:
        rows = sorted({i.row() for i in self._tbl_devs.selectedIndexes()})
        if rows and 0 <= rows[0] < len(self._devices):
            return self._devices[rows[0]]
        return None

    def _edit_permissions(self):
        d = self._selected_device()
        if not d:
            return
        dlg = QDialog(self)
        dlg.setWindowTitle(f"Mobile Permissions — {d['device_name']}")
        lay = QVBoxLayout(dlg)
        form = QFormLayout()
        checks: Dict[str, QCheckBox] = {}
        for k in DEFAULT_MOBILE_PERMISSIONS:
            cb = QCheckBox()
            cb.setChecked(bool(d["permissions"].get(k, False)))
            checks[k] = cb
            form.addRow(k.replace("_", " ").title() + ":", cb)
        cb_priv = QCheckBox("Explicitly Authorize Private Collection Access")
        cb_priv.setChecked(bool(d["private_authorized"]))
        form.addRow("Private Media:", cb_priv)
        lay.addLayout(form)
        b_ok = QPushButton("Save Permissions")
        b_ok.setObjectName("primary")
        b_ok.clicked.connect(dlg.accept)
        lay.addWidget(b_ok)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            new_p = {k: cb.isChecked() for k, cb in checks.items()}
            set_mobile_permissions(d["device_id"], new_p, private_authorized=cb_priv.isChecked())
            self.refresh()

    def _revoke_selected(self):
        d = self._selected_device()
        if not d:
            return
        if QMessageBox.question(self, "Revoke Mobile Device", f"Revoke access for '{d['device_name']}'?") == QMessageBox.StandardButton.Yes:
            revoke_mobile_device(d["device_id"])
            self.refresh()

    def _approve_selected(self):
        d = self._selected_device()
        if not d:
            return
        approve_mobile_device(d["device_id"])
        self.refresh()

    def _rename_selected(self):
        from PySide6.QtWidgets import QInputDialog
        d = self._selected_device()
        if not d:
            return
        name, ok = QInputDialog.getText(self, "Rename Mobile Device", "Device Name:", text=d["device_name"] or "")
        if ok and name.strip():
            rename_mobile_device(d["device_id"], name.strip())
            self.refresh()

    def _import_apk(self):
        from pathlib import Path
        from PySide6.QtWidgets import QFileDialog, QInputDialog
        from ...services.mobile_extended_service import import_signed_apk
        fp, _ = QFileDialog.getOpenFileName(self, "Select Signed PhotoStudio APK", "", "Android APK (*.apk)")
        if not fp:
            return
        ch, ok = QInputDialog.getItem(self, "Release Channel", "Channel:", ["internal", "stable", "beta"], 0, False)
        if not ok:
            return
        vname, ok = QInputDialog.getText(self, "Version Name", "Version Name (e.g. 1.0.0):", text="1.0.0")
        if not ok or not vname.strip():
            return
        vcode, ok = QInputDialog.getInt(self, "Version Code", "Version Code:", 1, 1, 999999)
        if not ok:
            return
        import threading
        from PySide6.QtCore import QTimer

        def _worker():
            try:
                res = import_signed_apk(Path(fp), channel=ch, version_code=vcode, version_name=vname.strip())
                QTimer.singleShot(0, lambda: (
                    QMessageBox.information(self, "APK Registered", f"Registered {res['package_name']} v{res['version_name']} ({res['channel']})\nSHA-256: {res['sha256'][:24]}…"),
                    self.refresh(),
                ))
            except Exception as ex:
                QTimer.singleShot(0, lambda err=str(ex): QMessageBox.warning(self, "APK Import Failed", err))

        threading.Thread(target=_worker, daemon=True).start()

    def _pair_phone(self):
        info = create_mobile_pairing_code()
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect(("8.8.8.8", 80))
            ip = s.getsockname()[0]
            s.close()
        except Exception:
            ip = "127.0.0.1"
        cert_fp = ""
        try:
            cert_p, _ = _ensure_tls_certs()
            cert_fp = hashlib.sha256(cert_p.read_bytes()).hexdigest()[:24]
        except Exception:
            pass
        qr_payload = json.dumps({
            "service": "photostudio_mobile",
            "api_version": "v1",
            "host": ip,
            "port": 8765,
            "code": info["code"],
            "cert_sha256_prefix": cert_fp,
        }, indent=2)
        QMessageBox.information(
            self, "Pair PhotoStudio Mobile",
            f"Single-Use Code (expires {info['expires_at']}): {info['code']}\n"
            f"Controller: {ip}:8765\n\nQR / JSON Payload:\n{qr_payload}",
        )
