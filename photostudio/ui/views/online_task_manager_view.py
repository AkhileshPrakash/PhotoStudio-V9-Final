"""Dedicated Online Task Manager Setup, Diagnostics & Remote Access Page."""
from __future__ import annotations

import shutil
import ssl
import subprocess
import urllib.request
import webbrowser
from typing import Any, Dict

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QGuiApplication, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ...core.config import Settings
from ...core.database import get_db
from ...services.controller_server import (
    control_online_task_manager,
    get_authoritative_controller_status,
)
from ...services.device_manager_service import get_device_manager
from ...services.online_task_server import (
    configure_tailscale_serve,
    get_tailscale_status,
    has_online_tm_password,
    install_controller_systemd_service,
    set_online_tm_password,
)


class OnlineTaskManagerView(QWidget):
    """Dedicated sidebar page for Online Task Manager, Controller Sync & Tailscale Remote Access."""

    status_changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._last_status: Dict[str, Any] = {}
        self._last_ts: Dict[str, Any] = {}
        self._setup_ui()

        self._poll_timer = QTimer(self)
        self._poll_timer.setInterval(5000)
        self._poll_timer.timeout.connect(self._poll_if_visible)
        self._poll_timer.start()

    def _poll_if_visible(self):
        if self.isVisible():
            self.refresh()

    def _setup_ui(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        inner = QWidget()
        root = QVBoxLayout(inner)
        root.setContentsMargins(20, 16, 20, 20)
        root.setSpacing(14)

        # Header
        hdr = QHBoxLayout()
        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        h1 = QLabel("Online Task Manager & Remote Access")
        h1.setStyleSheet("font-size: 22px; font-weight: 700;")
        sub = QLabel("Manage the local HTTPS web dashboard, background controller service, and private Tailscale remote access.")
        sub.setStyleSheet("font-size: 12px; opacity: 0.8;")
        title_box.addWidget(h1)
        title_box.addWidget(sub)
        hdr.addLayout(title_box, 1)

        self._btn_refresh = QPushButton("Refresh Status")
        self._btn_refresh.clicked.connect(self.refresh)
        hdr.addWidget(self._btn_refresh)
        root.addLayout(hdr)

        # Status Cards Grid
        grid = QGridLayout()
        grid.setSpacing(10)
        self._cards: Dict[str, QLabel] = {}
        card_defs = [
            ("controller", "Background Controller"),
            ("web", "Local Web Server"),
            ("cert", "HTTPS Certificate"),
            ("auth", "Authentication & Sessions"),
            ("tailscale", "Tailscale Installation"),
            ("remote", "Tailscale Login & Serve"),
        ]
        for idx, (key, label) in enumerate(card_defs):
            card = QFrame()
            card.setObjectName("card")
            cl = QVBoxLayout(card)
            cl.setContentsMargins(14, 10, 14, 10)
            cl.setSpacing(4)
            t = QLabel(label)
            t.setStyleSheet("font-size: 12px; font-weight: 600; color: #BDB76B;")
            v = QLabel("Checking…")
            v.setWordWrap(True)
            v.setStyleSheet("font-size: 13px; font-weight: 600;")
            cl.addWidget(t)
            cl.addWidget(v)
            self._cards[key] = v
            grid.addWidget(card, idx // 3, idx % 3)
        root.addLayout(grid)

        # Error Banner (hidden when clean)
        self._err_banner = QFrame()
        self._err_banner.setObjectName("card")
        self._err_banner.setStyleSheet("QFrame#card { border: 1px solid #C94A4A; }")
        ebl = QVBoxLayout(self._err_banner)
        self._err_lbl = QLabel()
        self._err_lbl.setWordWrap(True)
        self._err_lbl.setStyleSheet("color: #C94A4A; font-weight: 600;")
        ebl.addWidget(self._err_lbl)
        self._err_banner.hide()
        root.addWidget(self._err_banner)

        # Primary Server Controls Card
        ctrl_card = QFrame()
        ctrl_card.setObjectName("card")
        cc = QVBoxLayout(ctrl_card)
        cc.setContentsMargins(16, 14, 16, 14)
        cc.setSpacing(10)
        cc_hdr = QLabel("Web Dashboard Controls")
        cc_hdr.setStyleSheet("font-size: 16px; font-weight: 700; color: #D4AF37;")
        cc.addWidget(cc_hdr)

        row1 = QHBoxLayout()
        row1.setSpacing(8)
        self._btn_enable = QPushButton("Enable Online Task Manager")
        self._btn_enable.setObjectName("primary")
        self._btn_enable.clicked.connect(self._enable_tm)
        self._btn_disable = QPushButton("Disable")
        self._btn_disable.clicked.connect(self._disable_tm)
        self._btn_start = QPushButton("Start Web Server")
        self._btn_start.clicked.connect(lambda: self._tm_action("start"))
        self._btn_restart = QPushButton("Restart Web Server")
        self._btn_restart.clicked.connect(lambda: self._tm_action("restart"))
        self._btn_pw = QPushButton("Set / Change Password")
        self._btn_pw.clicked.connect(self._change_password)
        for b in (self._btn_enable, self._btn_disable, self._btn_start, self._btn_restart, self._btn_pw):
            row1.addWidget(b)
        row1.addStretch()
        cc.addLayout(row1)

        url_row = QHBoxLayout()
        url_row.addWidget(QLabel("Local URL:"))
        self._local_url = QLineEdit()
        self._local_url.setReadOnly(True)
        url_row.addWidget(self._local_url, 1)
        self._btn_open_local = QPushButton("Open Local Dashboard")
        self._btn_open_local.clicked.connect(self._open_local)
        self._btn_copy_local = QPushButton("Copy URL")
        self._btn_copy_local.clicked.connect(lambda: self._copy_text(self._local_url.text()))
        self._btn_test_local = QPushButton("Test Local Connection")
        self._btn_test_local.clicked.connect(self._test_local)
        url_row.addWidget(self._btn_open_local)
        url_row.addWidget(self._btn_copy_local)
        url_row.addWidget(self._btn_test_local)
        cc.addLayout(url_row)

        row2 = QHBoxLayout()
        self._chk_bg = QCheckBox("Keep Controller & Online Task Manager running in background (tray)")
        self._chk_bg.toggled.connect(self._save_bg_opt)
        self._chk_persistent = QCheckBox("Persistent Online Task Manager (auto-start with background service)")
        self._chk_persistent.toggled.connect(self._save_persistent_opt)
        self._btn_systemd = QPushButton("Enable Background Service (systemd)")
        self._btn_systemd.clicked.connect(self._enable_systemd)
        self._btn_revoke = QPushButton("Revoke All Sessions")
        self._btn_revoke.clicked.connect(lambda: self._tm_action("revoke_sessions"))
        self._btn_repair = QPushButton("Repair Configuration")
        self._btn_repair.clicked.connect(self._repair_config)
        self._btn_logs = QPushButton("View Logs")
        self._btn_logs.clicked.connect(self._view_logs)
        row2.addWidget(self._chk_bg)
        row2.addWidget(self._chk_persistent)
        row2.addStretch()
        row2.addWidget(self._btn_systemd)
        row2.addWidget(self._btn_repair)
        row2.addWidget(self._btn_logs)
        row2.addWidget(self._btn_revoke)
        cc.addLayout(row2)
        root.addWidget(ctrl_card)

        # Remote Access (Tailscale) Card
        ts_card = QFrame()
        ts_card.setObjectName("card")
        tc = QVBoxLayout(ts_card)
        tc.setContentsMargins(16, 14, 16, 14)
        tc.setSpacing(10)
        tc_hdr = QLabel("Private Remote Access (Tailscale Serve)")
        tc_hdr.setStyleSheet("font-size: 16px; font-weight: 700; color: #D4AF37;")
        tc.addWidget(tc_hdr)

        rem_row = QHBoxLayout()
        rem_row.addWidget(QLabel("Remote URL:"))
        self._remote_url = QLineEdit()
        self._remote_url.setReadOnly(True)
        self._remote_url.setPlaceholderText("Not configured — sign in to Tailscale and configure Serve first")
        rem_row.addWidget(self._remote_url, 1)
        self._btn_ts_login = QPushButton("Sign In to Tailscale")
        self._btn_ts_login.clicked.connect(self._sign_in_tailscale)
        self._btn_ts_serve = QPushButton("Configure Remote Access")
        self._btn_ts_serve.clicked.connect(self._configure_serve)
        self._btn_test_remote = QPushButton("Repair Connection Wizard…")
        self._btn_test_remote.clicked.connect(self._repair_connection_wizard)
        self._btn_qr = QPushButton("Show QR Code")
        self._btn_qr.clicked.connect(self._show_qr_dialog)
        for b in (self._btn_ts_login, self._btn_ts_serve, self._btn_test_remote, self._btn_qr):
            rem_row.addWidget(b)
        tc.addLayout(rem_row)

        self._ts_guide = QTextEdit()
        self._ts_guide.setReadOnly(True)
        self._ts_guide.setMaximumHeight(130)
        tc.addWidget(self._ts_guide)
        root.addWidget(ts_card)

        # Pending Approvals Card
        apr_card = QFrame()
        apr_card.setObjectName("card")
        ac = QVBoxLayout(apr_card)
        ac.setContentsMargins(16, 12, 16, 12)
        ac.setSpacing(8)
        ac_hdr = QLabel("Pending Worker Connection Approvals")
        ac_hdr.setStyleSheet("font-size: 15px; font-weight: 700; color: #D4AF37;")
        ac.addWidget(ac_hdr)
        self._apr_container = QVBoxLayout()
        ac.addLayout(self._apr_container)
        root.addWidget(apr_card)

        root.addStretch()
        scroll.setWidget(inner)
        outer.addWidget(scroll)

    def refresh(self):
        st = get_authoritative_controller_status()
        ts = get_tailscale_status()
        self._last_status = st
        self._last_ts = ts
        s = Settings.load()

        self._chk_bg.blockSignals(True)
        self._chk_bg.setChecked(bool(s.controller_run_in_background))
        self._chk_bg.blockSignals(False)

        self._chk_persistent.blockSignals(True)
        self._chk_persistent.setChecked(bool(st.get("online_tm_persistent", getattr(s, "online_tm_persistent", True))))
        self._chk_persistent.blockSignals(False)

        ctrl_running = bool(st.get("running"))
        ctrl_mode = st.get("mode", "none")
        self._cards["controller"].setText(
            f"Running ({ctrl_mode}, PID {st.get('pid')}, port {st.get('port')})"
            if ctrl_running else "Stopped"
        )

        web_running = bool(st.get("online_tm_running"))
        web_port = int(st.get("online_tm_port") or s.online_tm_port)
        self._cards["web"].setText(
            f"Running on port {web_port} (Enabled: {'Yes' if st.get('online_tm_enabled') else 'No'})"
            if web_running else f"Stopped (Enabled: {'Yes' if st.get('online_tm_enabled') else 'No'})"
        )

        cert = st.get("cert_status") or {}
        self._cards["cert"].setText("Valid TLS Certificate" if cert.get("ok") else f"Error: {cert.get('error', 'Missing')}")

        pw_ok = bool(st.get("online_tm_has_password"))
        sess_cnt = int(st.get("online_tm_sessions") or 0)
        self._cards["auth"].setText(f"Password: {'Configured' if pw_ok else 'Not Set'} · Active Sessions: {sess_cnt}")

        self._cards["tailscale"].setText("Installed" if ts.get("installed") else "Not Installed")
        if ts.get("connected"):
            self._cards["remote"].setText(f"Connected ({ts.get('dns_name') or ts.get('tailscale_ip')})")
        elif ts.get("installed"):
            self._cards["remote"].setText("Logged Out (Sign in required)")
        else:
            self._cards["remote"].setText("Unavailable")

        err = str(st.get("online_tm_error") or "").strip()
        if err:
            self._err_lbl.setText(f"Last Error: {err}\nResolution: Verify access password is set (>= 6 chars), port {web_port} is free, and click Repair Configuration.")
            self._err_banner.show()
        else:
            self._err_banner.hide()

        self._local_url.setText(f"https://127.0.0.1:{web_port}" if web_running else "")
        self._btn_open_local.setEnabled(web_running)
        self._btn_copy_local.setEnabled(web_running)
        self._btn_test_local.setEnabled(web_running)

        remote_ready = bool(ts.get("connected") and (ts.get("dns_name") or ts.get("tailscale_ip")) and web_running)
        if remote_ready:
            r_url = f"https://{ts['dns_name']}" if ts.get("dns_name") else f"https://{ts['tailscale_ip']}:{web_port}"
            self._remote_url.setText(r_url)
        else:
            self._remote_url.setText("")
        self._btn_test_remote.setEnabled(remote_ready)
        self._btn_qr.setEnabled(remote_ready)
        self._btn_ts_serve.setEnabled(bool(ts.get("installed") and ts.get("connected")))

        guide = [
            "1. Local Online Task Manager works without Tailscale once enabled and started above.",
            "2. For remote access from Android/iPhone over mobile data:",
            "   • Sign in to Tailscale on this Ubuntu PC (`sudo tailscale up`).",
            f"   • Configure private HTTPS proxy (`sudo tailscale serve --bg --https=443 https+insecure://127.0.0.1:{web_port}`).",
            "   • Install Tailscale on Android/iPhone, sign in with the same account, and open the Remote URL or QR code.",
            "   • Port 8765 (worker LAN port) and public Funnel remain disabled.",
        ]
        self._ts_guide.setPlainText("\n".join(guide))

        # Refresh pending approvals
        while self._apr_container.count():
            ch = self._apr_container.takeAt(0)
            if ch.widget():
                ch.widget().deleteLater()
        approvals = get_device_manager().list_pending_approvals()
        if not approvals:
            self._apr_container.addWidget(QLabel("No pending worker approval requests."))
        else:
            for apr in approvals:
                row = QHBoxLayout()
                row.addWidget(QLabel(f"{apr['device_name']} ({apr['ip_address']}) — expires {apr['expires_at']}"))
                for label, dec in (
                    ("Approve Once", "approve_once"),
                    ("24 Hours", "approve_24h"),
                    ("Always Trust", "always_trust"),
                    ("Block", "block"),
                ):
                    b = QPushButton(label)
                    b.clicked.connect(lambda _, rid=apr["request_id"], d=dec: self._decide_apr(rid, d))
                    row.addWidget(b)
                w = QWidget()
                w.setLayout(row)
                self._apr_container.addWidget(w)

    def _decide_apr(self, rid: str, dec: str):
        get_device_manager().decide_connection_approval(rid, dec, actor="online_tm_page")
        self.refresh()

    def _enable_tm(self):
        if not has_online_tm_password():
            pw, ok = QInputDialog.getText(
                self, "Set Online Task Manager Password",
                "Enter access password (minimum 6 characters):",
                QLineEdit.EchoMode.Password,
            )
            if not ok or len(pw) < 6:
                QMessageBox.warning(self, "Password Required", "A password of at least 6 characters is required before enabling.")
                return
            res = control_online_task_manager("enable", password=pw)
        else:
            res = control_online_task_manager("enable")
        if not res.get("ok"):
            QMessageBox.critical(self, "Enable Failed", f"Could not start Online Task Manager:\n{res.get('error')}")
        self.refresh()
        self.status_changed.emit()

    def _disable_tm(self):
        control_online_task_manager("disable")
        self.refresh()
        self.status_changed.emit()

    def _tm_action(self, action: str):
        res = control_online_task_manager(action)
        if not res.get("ok"):
            QMessageBox.warning(self, "Action Failed", str(res.get("error", "Unknown error")))
        elif action == "revoke_sessions":
            QMessageBox.information(self, "Sessions Revoked", f"Invalidated {res.get('revoked', 0)} active session(s).")
        self.refresh()
        self.status_changed.emit()

    def _save_persistent_opt(self, checked: bool):
        control_online_task_manager("persistent_on" if checked else "persistent_off")
        self.refresh()

    def _change_password(self):
        pw, ok = QInputDialog.getText(
            self, "Set / Change Password",
            "Enter new access password (minimum 6 characters):",
            QLineEdit.EchoMode.Password,
        )
        if ok and len(pw) >= 6:
            set_online_tm_password(pw)
            QMessageBox.information(self, "Password Updated", "Online Task Manager password updated.")
            self.refresh()

    def _open_local(self):
        u = self._local_url.text().strip()
        if u:
            webbrowser.open(u)

    def _copy_text(self, txt: str):
        if txt:
            QGuiApplication.clipboard().setText(txt)
            QMessageBox.information(self, "Copied", f"Copied URL to clipboard:\n{txt}")

    def _test_local(self):
        u = self._local_url.text().strip()
        if not u:
            return
        import threading
        from PySide6.QtCore import QTimer

        def _worker():
            try:
                ctx = ssl._create_unverified_context()
                with urllib.request.urlopen(urllib.request.Request(f"{u}/"), context=ctx, timeout=4) as r:
                    st = r.status
                QTimer.singleShot(0, lambda: QMessageBox.information(
                    self, "Local Connection OK", f"Local HTTPS dashboard responded with HTTP {st}."
                ))
            except Exception as exc:
                QTimer.singleShot(0, lambda err=str(exc): QMessageBox.critical(
                    self, "Local Connection Failed", f"Error connecting to {u}:\n{err}"
                ))

        threading.Thread(target=_worker, daemon=True).start()

    def _repair_connection_wizard(self):
        from ...services.online_task_server import diagnose_tailscale_connection
        import threading
        from PySide6.QtCore import QTimer
        port = Settings.load().online_tm_port

        def _worker():
            try:
                diag = diagnose_tailscale_connection(port=port)
                lines = "\n".join(f"[{st}] {name}: {detail}" for name, st, detail in diag["steps"])
                hints = "\n".join(diag["hints"])
                QTimer.singleShot(0, lambda: QMessageBox.information(
                    self,
                    "Online Task Manager — 7-Point Connection Diagnostics",
                    f"{lines}\n\nReconnection Workflow:\n{hints}",
                ))
            except Exception as exc:
                QTimer.singleShot(0, lambda err=str(exc): QMessageBox.warning(
                    self, "Diagnostics Failed", err
                ))

        threading.Thread(target=_worker, daemon=True).start()

    def _test_remote(self):
        u = self._remote_url.text().strip()
        if not u:
            return
        try:
            with urllib.request.urlopen(urllib.request.Request(f"{u}/"), timeout=6) as r:
                QMessageBox.information(self, "Remote Connection OK", f"Tailscale HTTPS endpoint responded with HTTP {r.status}.")
        except Exception as exc:
            QMessageBox.warning(self, "Remote Connection Check", f"Endpoint {u} returned:\n{exc}")

    def _sign_in_tailscale(self):
        ts_bin = shutil.which("tailscale")
        if not ts_bin:
            QMessageBox.information(
                self, "Tailscale Not Installed",
                "Install Tailscale first:\ncurl -fsSL https://tailscale.com/install.sh | sh",
            )
            return
        QMessageBox.information(
            self, "Tailscale Sign-In",
            "Run the following command in your Ubuntu terminal and open the authentication link in your browser:\n\n"
            "sudo tailscale up\n\nThen click Refresh Status.",
        )

    def _configure_serve(self):
        port = int(self._last_status.get("online_tm_port") or Settings.load().online_tm_port)
        ok, msg = configure_tailscale_serve(port)
        QMessageBox.information(self, "Tailscale Serve", msg if ok else f"Configuration note:\n{msg}")
        self.refresh()

    def _show_qr_dialog(self):
        u = self._remote_url.text().strip()
        if not u:
            return
        dlg = QDialog(self)
        dlg.setWindowTitle("Remote Dashboard QR Code")
        lay = QVBoxLayout(dlg)
        lbl = QLabel()
        lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        qr_bin = shutil.which("qrencode")
        if qr_bin:
            try:
                png = subprocess.check_output([qr_bin, "-o", "-", "-t", "PNG", "-s", "6", u], timeout=3)
                pm = QPixmap()
                if pm.loadFromData(png, "PNG"):
                    lbl.setPixmap(pm.scaled(240, 240, Qt.AspectRatioMode.KeepAspectRatio))
            except Exception:
                lbl.setText(u)
        else:
            lbl.setText(f"Remote URL (install `qrencode` for image QR):\n{u}")
        lay.addWidget(lbl)
        b = QPushButton("Close")
        b.clicked.connect(dlg.accept)
        lay.addWidget(b)
        dlg.exec()

    def _save_bg_opt(self, checked: bool):
        s = Settings.load()
        s.controller_run_in_background = checked
        s.save()

    def _enable_systemd(self):
        ok, path = install_controller_systemd_service()
        if ok:
            res = subprocess.run(
                ["systemctl", "--user", "enable", "--now", "photostudio-controller.service"],
                capture_output=True, text=True, check=False,
            )
            if res.returncode == 0:
                QMessageBox.information(self, "Background Service", f"Enabled systemd user service:\n{path}")
            else:
                err = (res.stderr or res.stdout or f"exit code {res.returncode}").strip()
                QMessageBox.warning(self, "Background Service Failed", f"Failed to enable systemd service:\n{err}")
        else:
            QMessageBox.warning(self, "Background Service Failed", f"Could not install systemd service:\n{path}")
        self.refresh()

    def _repair_config(self):
        from ...services.online_task_server import OnlineTaskServer
        cert = OnlineTaskServer.get_cert_status()
        if not cert.get("ok"):
            QMessageBox.warning(self, "Certificate Repair Failed", str(cert.get("error")))
            return
        res = control_online_task_manager("restart")
        QMessageBox.information(
            self, "Repair Complete",
            "TLS certificate verified and Online Task Manager restarted." if res.get("ok")
            else f"Certificate valid. Server status: {res.get('error', 'Stopped')}",
        )
        self.refresh()

    def _view_logs(self):
        with get_db(readonly=True) as conn:
            rows = conn.execute(
                "SELECT created_at, actor, action, target, ip_address FROM online_audit_logs ORDER BY id DESC LIMIT 100"
            ).fetchall()
        dlg = QDialog(self)
        dlg.setWindowTitle("Online Task Manager Audit Logs")
        dlg.resize(720, 440)
        lay = QVBoxLayout(dlg)
        te = QTextEdit()
        te.setReadOnly(True)
        te.setPlainText("\n".join(f"[{r[0]}] {r[1]} · {r[2]} · {r[3]} · {r[4]}" for r in rows) or "No audit events yet.")
        lay.addWidget(te, 1)
        b = QPushButton("Close")
        b.clicked.connect(dlg.accept)
        lay.addWidget(b)
        dlg.exec()
