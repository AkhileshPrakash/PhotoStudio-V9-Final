"""Connected Devices & Multi-Device Distributed Worker Dashboard (V5.3 Golden Taupe)."""
from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any, Dict, List

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMenu,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ...core.config import BUILD_VERSION, PROTOCOL_VERSION, Settings
from ...services.controller_server import (
    get_authoritative_controller_status,
    get_controller_server,
)
from ...services.device_manager_service import (
    LOCAL_DEVICE_ID,
    get_device_manager,
)
from ...services.worker_package_service import export_worker_packages_to_folder


class DeviceCard(QFrame):
    """Compact, non-clipped Golden Taupe card for a single registered device."""

    def __init__(self, dev: Dict[str, Any], on_refresh, parent=None):
        super().__init__(parent)
        self.setObjectName("card")
        self._dev = dev
        self._on_refresh = on_refresh
        self._dm = get_device_manager()
        self._build_ui()

    def _build_ui(self):
        d = self._dev
        did = d["device_id"]
        is_local = int(d.get("is_local") or 0) == 1
        revoked = int(d.get("revoked") or 0) == 1
        archived = int(d.get("archived") or 0) == 1
        blocked = d.get("trust_policy") == "blocked"
        status = str(d.get("status") or "Offline")
        is_online = is_local or (status in ("Online", "Processing", "Idle") and not revoked and not archived and not blocked)

        if blocked:
            disp_status = "Blocked"
            st_color = "#C94A4A"
        elif revoked:
            disp_status = "Revoked"
            st_color = "#C94A4A"
        elif archived:
            disp_status = "Archived"
            st_color = "#96947C"
        elif d.get("current_task_id"):
            disp_status = "Processing"
            st_color = "#D4AF37"
        elif is_online:
            disp_status = "Online"
            st_color = "#2E9E5B"
        else:
            disp_status = "Offline"
            st_color = "#D98A1C"

        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 10, 14, 10)
        lay.setSpacing(6)

        # Row 1: Name + Status + Version + Trust
        r1 = QHBoxLayout()
        r1.setSpacing(8)
        name_lbl = QLabel(f"{d.get('device_name', did)}" + ("  [Main Controller]" if is_local else ""))
        name_lbl.setStyleSheet("font-size: 15px; font-weight: 700;")
        r1.addWidget(name_lbl, 1)

        st_lbl = QLabel(f"● {disp_status}")
        st_lbl.setStyleSheet(f"color: {st_color}; font-weight: 700; font-size: 12px;")
        r1.addWidget(st_lbl)

        wver = str(d.get("worker_version") or "?")
        upd_avail = (not is_local) and (wver != BUILD_VERSION) and (not revoked) and (not archived)
        ver_lbl = QLabel(f"v{wver}" + (" (Update Available)" if upd_avail else ""))
        ver_lbl.setStyleSheet("color: #D98A1C; font-weight: 600; font-size: 12px;" if upd_avail else "color: #BDB76B; font-size: 12px;")
        r1.addWidget(ver_lbl)
        lay.addLayout(r1)

        # Row 2: Compact wrapped specs
        os_str = f"{d.get('os_name', '?')} {d.get('os_version', '')}".strip()
        ip_str = str(d.get("ip_address") or "—")
        cpu = float(d.get("cpu_usage_pct") or 0.0)
        avail_ram = float(d.get("avail_ram_mb") or 0.0)
        tot_ram = float(d.get("total_ram_mb") or 0.0)
        trust = str(d.get("trust_policy") or "always_trust")
        auto_rec = "On" if int(d.get("auto_connect") or 1) else "Off"
        last_seen = str(d.get("last_heartbeat") or "Never")[:19]
        cur_task = str(d.get("current_person") or d.get("current_task_id") or "Idle")

        ustatus = str(d.get("update_status") or "Up to date")
        uerr = str(d.get("update_error") or "")
        meta = QLabel(
            f"OS: {os_str}  ·  IP: {ip_str}  ·  CPU: {cpu:.0f}%  ·  "
            f"RAM: {avail_ram/1024:.1f}/{tot_ram/1024:.1f} GB  ·  Task: {cur_task}\n"
            f"Trust: {trust}  ·  Auto-Reconnect: {auto_rec}  ·  Last Seen: {last_seen}  ·  Update: {ustatus}"
            + (f" ({uerr})" if uerr else "")
        )
        meta.setWordWrap(True)
        meta.setStyleSheet("font-size: 12px; opacity: 0.85;")
        lay.addWidget(meta)

        if d.get("error_info"):
            err = QLabel(f"Note: {d['error_info']}")
            err.setWordWrap(True)
            err.setStyleSheet("color: #D98A1C; font-size: 11px;")
            lay.addWidget(err)

        # Row 3: Context-aware actions
        if not is_local:
            act = QHBoxLayout()
            act.setSpacing(6)

            if not archived and not blocked and not revoked:
                btn_pause = QPushButton("Disconnect Temp" if is_online else "Allow Reconnect")
                btn_pause.clicked.connect(
                    lambda: (self._dm.disconnect_temporarily(did) if is_online else self._dm.resume_device(did), self._on_refresh())
                )
                act.addWidget(btn_pause)

                btn_bench = QPushButton("Check Health")
                btn_bench.setEnabled(is_online)
                btn_bench.setToolTip("Requires live worker connection" if not is_online else "Inspect worker logs & health")
                btn_bench.clicked.connect(lambda: self._show_logs(did))
                act.addWidget(btn_bench)

                if upd_avail or int(d.get("update_requested") or 0):
                    btn_upd = QPushButton("Update Worker")
                    btn_upd.setObjectName("primary")
                    btn_upd.clicked.connect(lambda: (self._dm.trigger_worker_update(did), self._on_refresh()))
                    act.addWidget(btn_upd)

            if archived:
                btn_res = QPushButton("Restore")
                btn_res.setObjectName("primary")
                btn_res.clicked.connect(lambda: (self._dm.restore_device(did), self._on_refresh()))
                act.addWidget(btn_res)

            if blocked or revoked:
                btn_unb = QPushButton("Unblock / Re-authorize")
                btn_unb.clicked.connect(lambda: (self._dm.unblock_device(did), self._dm.restore_device(did), self._on_refresh()))
                act.addWidget(btn_unb)

            btn_logs = QPushButton("Logs")
            btn_logs.clicked.connect(lambda: self._show_logs(did))
            act.addWidget(btn_logs)

            btn_more = QPushButton("Manage ▾")
            menu = QMenu(btn_more)
            menu.addAction("Rename Device…", lambda: self._rename(did, d.get("device_name", did)))
            menu.addAction(
                "Disable Auto-Reconnect" if int(d.get("auto_connect") or 1) else "Enable Auto-Reconnect",
                lambda: (self._dm.set_auto_connect(did, not bool(int(d.get("auto_connect") or 1))), self._on_refresh()),
            )
            trust_menu = menu.addMenu("Trust Policy")
            for tp_lbl, tp_val in (
                ("Always Trust", "always_trust"),
                ("Trust 24 Hours", "trust_24h"),
                ("Ask Every Time", "ask_every_time"),
                ("Block", "blocked"),
            ):
                trust_menu.addAction(tp_lbl, lambda v=tp_val: (self._dm.set_trust_policy(did, v), self._on_refresh()))
            menu.addSeparator()
            if not archived:
                menu.addAction("Archive Device", lambda: (self._dm.archive_device(did), self._on_refresh()))
            menu.addAction("Revoke Authorization", lambda: self._confirm_revoke(did))
            menu.addAction("Forget Device (Keep Task History)", lambda: self._confirm_forget(did))
            menu.addAction("Remove Device Record Permanently", lambda: self._confirm_remove(did))
            btn_more.setMenu(menu)
            act.addWidget(btn_more)
            act.addStretch()
            lay.addLayout(act)

    def _rename(self, did: str, cur_name: str):
        name, ok = QInputDialog.getText(self, "Rename Device", "Device display name:", text=cur_name)
        if ok and name.strip():
            self._dm.rename_device(did, name.strip())
            self._on_refresh()

    def _confirm_revoke(self, did: str):
        if QMessageBox.question(self, "Revoke Authorization", "Revoke this worker's authentication token?") == QMessageBox.StandardButton.Yes:
            self._dm.revoke_device(did)
            self._on_refresh()

    def _confirm_forget(self, did: str):
        if QMessageBox.question(self, "Forget Device", "Forget this paired device? Historical task results will be preserved.") == QMessageBox.StandardButton.Yes:
            self._dm.forget_device(did)
            self._on_refresh()

    def _confirm_remove(self, did: str):
        if QMessageBox.question(self, "Remove Device", "Permanently delete this device record and its connection logs?") == QMessageBox.StandardButton.Yes:
            self._dm.remove_device(did)
            self._on_refresh()

    def _show_logs(self, did: str):
        logs = self._dm.get_device_logs(did, limit=80)
        dlg = QDialog(self)
        dlg.setWindowTitle(f"Connection Logs — {did}")
        dlg.resize(680, 420)
        l = QVBoxLayout(dlg)
        te = QTextEdit()
        te.setReadOnly(True)
        te.setPlainText("\n".join(f"[{r['created_at']}] [{r['level']}] {r['event_type']}: {r['message']}" for r in logs) or "No logs recorded.")
        l.addWidget(te, 1)
        b = QPushButton("Close")
        b.clicked.connect(dlg.accept)
        l.addWidget(b)
        dlg.exec()


class ConnectedDevicesView(QWidget):
    """Redesigned Connected Devices workspace with authoritative controller status & categorized tabs."""

    status_message = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._dm = get_device_manager()
        self._setup_ui()

        self._poll = QTimer(self)
        self._poll.setInterval(4000)
        self._poll.timeout.connect(lambda: self.refresh() if self.isVisible() else None)
        self._poll.start()

    def _setup_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 14, 20, 14)
        root.setSpacing(10)

        # Header + Actions
        hdr = QHBoxLayout()
        tbox = QVBoxLayout()
        tbox.setSpacing(2)
        h1 = QLabel("Connected Devices & Distributed Workers")
        h1.setStyleSheet("font-size: 22px; font-weight: 700;")
        self._ctrl_lbl = QLabel("Checking controller status…")
        self._ctrl_lbl.setStyleSheet("font-size: 12px; color: #BDB76B;")
        tbox.addWidget(h1)
        tbox.addWidget(self._ctrl_lbl)
        hdr.addLayout(tbox, 1)

        btn_pair = QPushButton("+ Pair Worker")
        btn_pair.setObjectName("primary")
        btn_pair.clicked.connect(self._pair_worker_dialog)
        btn_pair_mob = QPushButton("+ Pair Mobile")
        btn_pair_mob.clicked.connect(self._pair_mobile_dialog)
        btn_export = QPushButton("Export Worker Packages")
        btn_export.clicked.connect(self._export_workers)
        btn_upd_all = QPushButton("Update All Workers")
        btn_upd_all.clicked.connect(self._update_all_workers)
        btn_clean = QPushButton("Clean Obsolete Test Records")
        btn_clean.clicked.connect(self._cleanup_test_records)
        btn_ref = QPushButton("Refresh")
        btn_ref.clicked.connect(self.refresh)
        for b in (btn_pair, btn_pair_mob, btn_export, btn_upd_all, btn_clean, btn_ref):
            hdr.addWidget(b)
        root.addLayout(hdr)

        # Summary Stats Row
        stats_row = QHBoxLayout()
        stats_row.setSpacing(8)
        self._stat_labels: Dict[str, QLabel] = {}
        for key, title in (
            ("registered", "Registered"),
            ("online", "Online"),
            ("offline", "Offline"),
            ("approvals", "Pending Approvals"),
            ("processing", "Processing"),
            ("updates", "Updates Available"),
        ):
            card = QFrame()
            card.setObjectName("card")
            cl = QVBoxLayout(card)
            cl.setContentsMargins(12, 8, 12, 8)
            cl.setSpacing(2)
            t = QLabel(title)
            t.setStyleSheet("font-size: 11px; color: #BDB76B;")
            v = QLabel("0")
            v.setStyleSheet("font-size: 18px; font-weight: 700; color: #D4AF37;")
            cl.addWidget(t)
            cl.addWidget(v)
            self._stat_labels[key] = v
            stats_row.addWidget(card, 1)
        root.addLayout(stats_row)

        # Search & Sort Bar
        fbar = QHBoxLayout()
        self._search = QLineEdit()
        self._search.setPlaceholderText("Filter devices by name, IP, or OS…")
        self._search.textChanged.connect(self.refresh)
        self._sort_cb = QComboBox()
        self._sort_cb.addItems(["Sort: Online First", "Sort: Name", "Sort: Last Seen"])
        self._sort_cb.currentIndexChanged.connect(self.refresh)
        fbar.addWidget(self._search, 1)
        fbar.addWidget(self._sort_cb)
        root.addLayout(fbar)

        # Categorized Tabs
        self._tabs = QTabWidget()
        self._tab_lists: Dict[str, QVBoxLayout] = {}
        for tab_key, tab_label in (
            ("overview", "Overview"),
            ("online", "Online"),
            ("offline", "Offline"),
            ("approvals", "Pending Approvals"),
            ("updates", "Updates Available"),
            ("mobile", "Mobile Devices"),
            ("archived", "Archived"),
            ("blocked", "Blocked / Revoked"),
        ):
            sc = QScrollArea()
            sc.setWidgetResizable(True)
            sc.setFrameShape(QFrame.Shape.NoFrame)
            w = QWidget()
            vl = QVBoxLayout(w)
            vl.setContentsMargins(8, 8, 8, 8)
            vl.setSpacing(8)
            vl.addStretch()
            sc.setWidget(w)
            self._tab_lists[tab_key] = vl
            self._tabs.addTab(sc, tab_label)
        root.addWidget(self._tabs, 1)

    def refresh(self):
        st = get_authoritative_controller_status()
        if st.get("running"):
            mode_lbl = "Background Service" if st.get("mode") == "service" else "Desktop Controller"
            self._ctrl_lbl.setText(
                f"Controller: Running ({mode_lbl}, PID {st.get('pid')}, port {st.get('port')})  ·  "
                f"Online Task Manager: {'Running' if st.get('online_tm_running') else 'Stopped'}"
            )
            self._ctrl_lbl.setStyleSheet("font-size: 12px; color: #2E9E5B; font-weight: 600;")
        else:
            self._ctrl_lbl.setText("Controller: Stopped — click Pair Worker or enable photostudio-controller.service")
            self._ctrl_lbl.setStyleSheet("font-size: 12px; color: #D98A1C; font-weight: 600;")

        all_devs = self._dm.get_all_devices()
        approvals = self._dm.list_pending_approvals()
        q = self._search.text().strip().lower()
        if q:
            all_devs = [
                d for d in all_devs
                if q in str(d.get("device_name", "")).lower()
                or q in str(d.get("ip_address", "")).lower()
                or q in str(d.get("os_name", "")).lower()
            ]

        def _is_online(d):
            return int(d.get("is_local") or 0) == 1 or (
                str(d.get("status", "")) in ("Online", "Processing", "Idle")
                and not int(d.get("revoked") or 0)
                and not int(d.get("archived") or 0)
                and d.get("trust_policy") != "blocked"
            )

        sort_idx = self._sort_cb.currentIndex()
        if sort_idx == 1:
            all_devs.sort(key=lambda d: str(d.get("device_name", "")).lower())
        elif sort_idx == 2:
            all_devs.sort(key=lambda d: str(d.get("last_heartbeat") or ""), reverse=True)
        else:
            all_devs.sort(key=lambda d: (0 if _is_online(d) else 1, 0 if int(d.get("is_local") or 0) else 1, str(d.get("device_name", "")).lower()))

        active_devs = [d for d in all_devs if not int(d.get("archived") or 0) and not int(d.get("revoked") or 0) and d.get("trust_policy") != "blocked"]
        online_devs = [d for d in active_devs if _is_online(d)]
        offline_devs = [d for d in active_devs if not _is_online(d)]
        update_devs = [d for d in active_devs if not int(d.get("is_local") or 0) and str(d.get("worker_version") or "") != BUILD_VERSION]
        archived_devs = [d for d in all_devs if int(d.get("archived") or 0) == 1]
        blocked_devs = [d for d in all_devs if (int(d.get("revoked") or 0) == 1 or d.get("trust_policy") == "blocked") and not int(d.get("archived") or 0)]
        proc_devs = [d for d in online_devs if d.get("current_task_id")]

        self._stat_labels["registered"].setText(str(len(active_devs)))
        self._stat_labels["online"].setText(str(len(online_devs)))
        self._stat_labels["offline"].setText(str(len(offline_devs)))
        self._stat_labels["approvals"].setText(str(len(approvals)))
        self._stat_labels["processing"].setText(str(len(proc_devs)))
        self._stat_labels["updates"].setText(str(len(update_devs)))

        self._populate_tab("overview", active_devs)
        self._populate_tab("online", online_devs)
        self._populate_tab("offline", offline_devs)
        self._populate_tab("updates", update_devs)
        self._populate_tab("archived", archived_devs)
        self._populate_tab("blocked", blocked_devs)
        self._populate_approvals_tab(approvals)
        self._populate_mobile_tab()

    def _clear_layout(self, vl: QVBoxLayout):
        while vl.count() > 1:
            it = vl.takeAt(0)
            if it.widget():
                it.widget().deleteLater()

    def _populate_tab(self, tab_key: str, devs: List[Dict[str, Any]]):
        vl = self._tab_lists[tab_key]
        self._clear_layout(vl)
        if not devs:
            vl.insertWidget(0, QLabel("No devices in this category."))
            return
        for idx, d in enumerate(devs):
            vl.insertWidget(idx, DeviceCard(d, self.refresh))

    def _populate_approvals_tab(self, approvals: List[Dict[str, Any]]):
        vl = self._tab_lists["approvals"]
        self._clear_layout(vl)
        if not approvals:
            vl.insertWidget(0, QLabel("No pending connection approval requests."))
            return
        for idx, apr in enumerate(approvals):
            card = QFrame()
            card.setObjectName("card")
            r = QHBoxLayout(card)
            r.addWidget(QLabel(f"{apr['device_name']} ({apr['ip_address']}) — expires {apr['expires_at']}"), 1)
            for lbl, dec in (("Approve Once", "approve_once"), ("24 Hours", "approve_24h"), ("Always Trust", "always_trust"), ("Block", "block")):
                b = QPushButton(lbl)
                b.clicked.connect(lambda _, rid=apr["request_id"], d=dec: (self._dm.decide_connection_approval(rid, d, actor="connected_devices"), self.refresh()))
                r.addWidget(b)
            vl.insertWidget(idx, card)

    def _pair_worker_dialog(self):
        st = get_authoritative_controller_status()
        if not st.get("running"):
            get_controller_server().start()
        code = self._dm.generate_pairing_code(ttl_seconds=300)
        QMessageBox.information(
            self, "Pair New Worker",
            f"Enter this 8-digit Pairing Code in PhotoStudio Worker:\n\n"
            f"Code: {code['code']}\nPort: {st.get('port', 8765)}\nExpires: {code['expires_at']}",
        )
        self.refresh()

    def _export_workers(self):
        import threading
        from PySide6.QtCore import QTimer

        def _worker():
            try:
                res = export_worker_packages_to_folder()
                QTimer.singleShot(0, lambda: QMessageBox.information(
                    self, "Worker Packages Exported",
                    f"Exported V{res['version']} worker packages:\n"
                    f"Windows: {res['windows']}\nUbuntu: {res['ubuntu']}",
                ))
            except Exception as e:
                QTimer.singleShot(0, lambda err=str(e): QMessageBox.warning(self, "Export Failed", err))

        threading.Thread(target=_worker, daemon=True).start()

    def _update_all_workers(self):
        import threading
        from PySide6.QtCore import QTimer

        def _worker():
            try:
                res = self._dm.trigger_worker_update(None)
                QTimer.singleShot(0, lambda: (
                    self.refresh(),
                    QMessageBox.information(
                        self,
                        "Worker Updates Queued",
                        f"Queued signed update v{res['target_version']} for {res['workers_queued']} worker(s).\n"
                        "Connected workers will download, verify Ed25519 signature, finish active batch, update and restart automatically.",
                    ),
                ))
            except Exception as e:
                QTimer.singleShot(0, lambda err=str(e): QMessageBox.warning(self, "Update Failed", err))

        threading.Thread(target=_worker, daemon=True).start()

    def _cleanup_test_records(self):
        if QMessageBox.question(
            self, "Confirm Cleanup",
            "Remove obsolete test and revoked archived device records?",
        ) != QMessageBox.StandardButton.Yes:
            return
        removed = self._dm.cleanup_obsolete_test_devices()
        QMessageBox.information(self, "Cleanup Complete", f"Removed {removed} obsolete test/revoked archived device record(s).")
        self.refresh()

    def _populate_mobile_tab(self):
        from ...services.mobile_sync_service import list_mobile_devices, revoke_mobile_device
        vl = self._tab_lists.get("mobile")
        if vl is None:
            return
        self._clear_layout(vl)
        mobs = list_mobile_devices()
        if not mobs:
            lbl = QLabel("No mobile devices paired yet. Click '+ Pair Mobile' to pair PhotoStudio Mobile over local Wi-Fi.")
            lbl.setStyleSheet("color: #BDB76B; padding: 16px;")
            vl.insertWidget(0, lbl)
            return
        for m in mobs:
            card = QFrame()
            card.setObjectName("card")
            cl = QVBoxLayout(card)
            st = "Revoked" if m["revoked"] else "Authorized (Mobile — Not an AI Worker)"
            cl.addWidget(QLabel(f"<b>{m['device_name']}</b> ({m['device_model'] or 'Android'}) — {st}"))
            perms_on = [k for k, v in m["permissions"].items() if v]
            cl.addWidget(QLabel(f"IP: {m['ip_address'] or '—'}  ·  Last Seen: {m['last_seen'] or '—'}  ·  Private Auth: {m['private_authorized']}"))
            cl.addWidget(QLabel(f"Permissions: {', '.join(perms_on)}"))
            if not m["revoked"]:
                b_rev = QPushButton("Revoke Mobile Session")
                did = m["device_id"]
                b_rev.clicked.connect(lambda _=False, d=did: (revoke_mobile_device(d), self.refresh()))
                cl.addWidget(b_rev)
            vl.insertWidget(vl.count() - 1, card)

    def _build_mobile_pairing_payload(self, info: dict) -> tuple[str, int, str]:
        import json as _json
        import socket as _sock
        from ...services.controller_server import _ensure_tls_certs, get_controller_server
        import hashlib as _hl
        try:
            s = _sock.socket(_sock.AF_INET, _sock.SOCK_DGRAM)
            s.connect(("8.8.8.8", 80))
            ip = s.getsockname()[0]
            s.close()
        except Exception:
            ip = "127.0.0.1"
        port = get_controller_server().status().get("port", 8765)
        cert_fp = ""
        try:
            cert_p, _ = _ensure_tls_certs()
            cert_fp = _hl.sha256(cert_p.read_bytes()).hexdigest()[:24]
        except Exception:
            pass
        qr_payload = _json.dumps({
            "service": "photostudio_mobile",
            "api_version": "v1",
            "host": ip,
            "port": port,
            "code": info["code"],
            "cert_sha256_prefix": cert_fp,
        }, indent=2)
        return ip, port, qr_payload

    def _pair_mobile_dialog(self):
        from ...services.mobile_sync_service import create_mobile_pairing_code
        info = create_mobile_pairing_code()
        ip, port, qr_payload = self._build_mobile_pairing_payload(info)
        QMessageBox.information(
            self, "Pair PhotoStudio Mobile",
            f"Single-Use Mobile Pairing Code (expires {info['expires_at']}):\n\n"
            f"Code: {info['code']}\nController: {ip}:{port}\n\n"
            f"QR / JSON Payload:\n{qr_payload}",
        )
