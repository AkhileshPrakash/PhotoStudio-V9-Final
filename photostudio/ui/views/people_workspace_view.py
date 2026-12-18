"""People Albums Workspace: individual person cards with live AI status, progress & pending review."""
from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any, Dict, List, Optional

from PySide6.QtCore import QObject, QRunnable, Qt, QThreadPool, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QPixmap
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ...core.config import FACE_SORTED_DIR, SOURCE_DIR, is_drive_mounted
from ...core.database import get_db
from ..views.sorting_view import _person_color


_STATUS_COLORS = {
    "Scanning": "#3b82f6",
    "Preparing": "#D4AF37",
    "Queued": "#f59e0b",
    "Paused": "#eab308",
    "Cooling Break": "#06b6d4",
    "Pending Review": "#f97316",
    "Completed": "#22c55e",
    "Interrupted": "#f43f5e",
    "Failed": "#ef4444",
    "Awaiting Reference Verification": "#eab308",
    "Profile Ready": "#10b981",
    "Profile Not Created": "#64748b",
}


class _PersonThumbSignals(QObject):
    ready = Signal(str)


class _PersonThumbRunnable(QRunnable):
    def __init__(self, cover_path: str, sig: _PersonThumbSignals):
        super().__init__()
        self._cover_path = cover_path
        self._sig = sig

    def run(self):
        try:
            from ...core.thumbnail_service import ThumbnailService
            thumb = ThumbnailService.get_or_create_disk_thumbnail(
                abs(hash(self._cover_path)), self._cover_path, "photo", 0, 0, target_res=256
            )
            if thumb and Path(thumb).is_file():
                self._sig.ready.emit(str(thumb))
        except Exception:
            pass


class PersonCard(QFrame):
    """Card for an individual person album with live AI scan progress & pending review badge."""

    open_album = Signal(str)
    ai_scan_album = Signal(str)
    review_pending_album = Signal(str)
    rename_album = Signal(str)
    merge_album = Signal(str)
    open_folder = Signal(str)

    def __init__(self, name: str, color: str, stats: dict, parent=None):
        super().__init__(parent)
        self.person_name = name
        self._color = color
        self.stats = dict(stats)

        self.setFixedSize(236, 340)
        self.setObjectName("card")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(4)

        # Cover Thumbnail (loaded asynchronously to prevent main-thread blocking)
        self.cover_label = QLabel(name[:1].upper() if name else "P")
        self.cover_label.setFixedSize(214, 126)
        self.cover_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.cover_label.setStyleSheet("background: #1E201A; color: #D4AF37; font-size: 28px; font-weight: 700; border-radius: 6px;")
        layout.addWidget(self.cover_label)

        cover_path = stats.get("cover")
        if cover_path:
            self._thumb_sig = _PersonThumbSignals(self)
            self._thumb_sig.ready.connect(self._on_thumb_ready)
            QThreadPool.globalInstance().start(_PersonThumbRunnable(cover_path, self._thumb_sig))

        # Name + Status Badge Row
        name_row = QHBoxLayout()
        name_lbl = QLabel(name)
        name_lbl.setStyleSheet(f"font-size: 14px; font-weight: bold; color: {color};")
        name_row.addWidget(name_lbl, 1)

        self._status_badge = QLabel()
        self._status_badge.setStyleSheet("font-size: 10px; font-weight: bold; padding: 2px 6px; border-radius: 4px;")
        name_row.addWidget(self._status_badge)
        layout.addLayout(name_row)

        # Media & AI stats
        self._stats_lbl = QLabel()
        self._stats_lbl.setStyleSheet("font-size: 12px; color: #BDB76B;")
        self._stats_lbl.setWordWrap(True)
        layout.addWidget(self._stats_lbl)

        # Live Progress Bar (visible when active/paused/queued)
        self._prog_bar = QProgressBar()
        self._prog_bar.setFixedHeight(12)
        self._prog_bar.setStyleSheet(
            "QProgressBar { background: #101218; border: 1px solid #2d3548; border-radius: 4px; font-size: 9px; color: #e2e8f0; text-align: center; }"
            "QProgressBar::chunk { background: #3b82f6; border-radius: 3px; }"
        )
        self._prog_bar.hide()
        layout.addWidget(self._prog_bar)

        # Pending Review Indicator Button
        self._review_btn = QPushButton()
        self._review_btn.setStyleSheet(
            "QPushButton { background: #7c2d12; color: #fed7aa; border: 1px solid #ea580c; border-radius: 4px; font-size: 11px; font-weight: bold; padding: 3px 6px; }"
            "QPushButton:hover { background: #9a3412; }"
        )
        self._review_btn.clicked.connect(lambda: self.review_pending_album.emit(name))
        self._review_btn.hide()
        layout.addWidget(self._review_btn)

        layout.addStretch()

        # Action Buttons
        btn_bar = QHBoxLayout()
        btn_bar.setSpacing(4)

        view_btn = QPushButton("Open")
        view_btn.setObjectName("primary")
        view_btn.clicked.connect(lambda: self.open_album.emit(name))
        btn_bar.addWidget(view_btn)

        self._scan_btn = QPushButton("🧠 Scan")
        self._scan_btn.setToolTip(f"AI Scan / Open Active Scan for {name}")
        self._scan_btn.setStyleSheet("font-size: 11px; padding: 4px 6px;")
        self._scan_btn.clicked.connect(lambda: self.ai_scan_album.emit(name))
        btn_bar.addWidget(self._scan_btn)

        folder_btn = QPushButton("📂")
        folder_btn.setToolTip("Open physical folder on external drive")
        folder_btn.setFixedSize(26, 26)
        folder_btn.clicked.connect(lambda: self.open_folder.emit(name))
        btn_bar.addWidget(folder_btn)

        merge_btn = QPushButton("⇄")
        merge_btn.setToolTip("Rename or merge into another person")
        merge_btn.setFixedSize(26, 26)
        merge_btn.clicked.connect(lambda: self.merge_album.emit(name))
        btn_bar.addWidget(merge_btn)

        layout.addLayout(btn_bar)
        self.apply_state(self.stats)

    def _on_thumb_ready(self, thumb_path: str):
        try:
            pix = QPixmap(thumb_path).scaled(
                214, 126,
                Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                Qt.TransformationMode.SmoothTransformation,
            )
            if not pix.isNull():
                self.cover_label.setPixmap(pix)
        except Exception:
            pass

    def mouseDoubleClickEvent(self, event):
        self.open_album.emit(self.person_name)
        super().mouseDoubleClickEvent(event)

    def apply_state(self, st: dict):
        self.stats.update(st)
        p_count = self.stats.get("photos", 0)
        v_count = self.stats.get("videos", 0)
        auto_cnt = self.stats.get("auto_assigned", 0)
        pend_cnt = self.stats.get("pending_review", 0)
        dev = self.stats.get("device", "local_cpu")
        last_scan = str(self.stats.get("last_scan") or "Never")[:16]
        status = self.stats.get("ai_status", "Profile Not Created")

        bg = _STATUS_COLORS.get(status, "#64748b")
        self._status_badge.setText(status)
        self._status_badge.setStyleSheet(
            f"font-size: 9px; font-weight: bold; padding: 2px 5px; border-radius: 4px; "
            f"background: {bg}; color: #ffffff;"
        )

        self._stats_lbl.setText(
            f"🖼 {p_count} photos  ·  🎬 {v_count} videos  ·  ⭐ Auto: {auto_cnt}\n"
            f"⚙ {dev}  ·  🕒 {last_scan}"
        )

        if pend_cnt > 0:
            self._review_btn.setText(f"👁 Review {pend_cnt} Pending")
            self._review_btn.show()
        else:
            self._review_btn.hide()

        tot = int(self.stats.get("task_total") or 0)
        done = int(self.stats.get("task_done") or 0)
        if status in ("Scanning", "Preparing", "Paused", "Cooling Break"):
            self._prog_bar.setRange(0, max(1, tot) if tot > 0 else 0)
            if tot > 0:
                pct = int((done / tot) * 100)
                self._prog_bar.setValue(min(done, tot))
                self._prog_bar.setFormat(f"{done}/{tot} ({pct}%)")
            else:
                self._prog_bar.setFormat(status)
            self._prog_bar.show()
            self._scan_btn.setText("⚡ Active")
        else:
            self._prog_bar.hide()
            self._scan_btn.setText("📋 Queued" if status == "Queued" else "🧠 Scan")

    def update_live_progress(self, d: dict):
        tot = int(d.get("total_to_scan", 0) or 0)
        done = int(d.get("scanned", 0) or 0)
        paused = bool(d.get("paused"))
        stage = str(d.get("stage", "Scanning"))
        status = "Paused" if paused else ("Preparing" if "Preparing" in stage else "Scanning")
        self.apply_state({
            "ai_status": status,
            "task_total": tot,
            "task_done": done,
            "pending_review": d.get("total_pending_review", self.stats.get("pending_review", 0)),
            "auto_assigned": self.stats.get("auto_assigned", 0),
            "device": d.get("execution_device", "local_cpu"),
        })


class PeopleWorkspaceView(QWidget):
    """Confirmed Person Albums Workspace with live synchronized AI status."""

    status_message = Signal(str)
    view_person_gallery = Signal(str)
    launch_person_ai_scan = Signal(str)
    review_person_pending = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._cards_by_name: Dict[str, PersonCard] = {}
        self._loaded_once = False
        self._setup_ui()
        self._connect_scheduler()

    def ensure_loaded(self):
        if not self._loaded_once:
            self._loaded_once = True
            self.refresh()
        else:
            self._sync_card_statuses()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(10)

        top_bar = QHBoxLayout()
        title = QLabel("People Albums")
        title.setStyleSheet("font-size: 22px; font-weight: 700;")
        top_bar.addWidget(title)
        top_bar.addStretch()

        btn_add = QPushButton("➕ Add Person")
        btn_add.setObjectName("primary")
        btn_add.clicked.connect(self._add_person)
        top_bar.addWidget(btn_add)

        btn_profiles = QPushButton("🧠 AI Profile Manager")
        btn_profiles.clicked.connect(self._open_profile_manager)
        top_bar.addWidget(btn_profiles)

        btn_groups = QPushButton("👥 Person Groups…")
        btn_groups.clicked.connect(self._open_person_groups)
        top_bar.addWidget(btn_groups)

        btn_review_mgr = QPushButton("🔍 Pending Review Manager…")
        btn_review_mgr.clicked.connect(self._open_global_review_mgr)
        top_bar.addWidget(btn_review_mgr)

        btn_scan_cfg = QPushButton("⚙ Scan Config…")
        btn_scan_cfg.clicked.connect(self._open_scan_config)
        top_bar.addWidget(btn_scan_cfg)

        btn_open_root = QPushButton("📂 Open Face_Sorted Folder")
        btn_open_root.clicked.connect(self._open_face_sorted_root)
        top_bar.addWidget(btn_open_root)
        layout.addLayout(top_bar)

        self.summary_lbl = QLabel()
        self.summary_lbl.setStyleSheet("color: #94a3b8; font-size: 12px;")
        layout.addWidget(self.summary_lbl)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setStyleSheet("border: 1px solid #202432; border-radius: 8px; background: #10121a;")

        self.cards_container = QWidget()
        self.cards_layout = QGridLayout(self.cards_container)
        self.cards_layout.setContentsMargins(14, 14, 14, 14)
        self.cards_layout.setSpacing(14)
        self.scroll.setWidget(self.cards_container)
        layout.addWidget(self.scroll, 1)

    def _connect_scheduler(self):
        from ...services.task_scheduler_service import get_task_scheduler
        sched = get_task_scheduler()
        sched.signals.task_progress.connect(self._on_task_progress)
        sched.signals.queue_changed.connect(self._sync_card_statuses)
        sched.signals.review_changed.connect(self._on_review_changed)

    @staticmethod
    def _compute_person_ai_status(prof: dict, task: Optional[dict], pend_cnt: int) -> tuple[str, int, int, str]:
        if task:
            st = task["status"]
            dev = task.get("execution_device", "local_cpu")
            live = task.get("live_stats") or {}
            tot = int(live.get("total_to_scan") or task.get("total_work") or 0)
            done = int(live.get("scanned") or task.get("completed_work") or 0)
            if st == "Running":
                return "Scanning", tot, done, dev
            if st in ("Preparing", "Paused", "Cooling Break", "Queued", "Interrupted", "Failed"):
                return st, tot, done, dev
            if st == "Scheduled":
                return "Queued", tot, done, dev
            if st == "Awaiting Profile Verification":
                return "Awaiting Reference Verification", 0, 0, dev
        if prof.get("status") == "Verification Needed":
            return "Awaiting Reference Verification", 0, 0, "local_cpu"
        if prof.get("verified_refs", 0) == 0:
            return "Profile Not Created", 0, 0, "local_cpu"
        if pend_cnt > 0:
            return "Pending Review", 0, 0, "local_cpu"
        if prof.get("last_scan") and prof.get("last_scan") != "—":
            return "Completed", 0, 0, "local_cpu"
        return "Profile Ready", 0, 0, "local_cpu"

    def refresh(self):
        """Reload all person cards in a single batched DB pass."""
        from ...services.person_ai_service import get_all_people_profile_summaries
        from ...services.task_scheduler_service import get_task_scheduler

        while self.cards_layout.count():
            item = self.cards_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self._cards_by_name.clear()

        sched = get_task_scheduler()
        prof_map = {s["person_name"]: s for s in get_all_people_profile_summaries()}
        pend_map = sched.get_all_pending_counts()
        tasks_by_person: Dict[str, dict] = {}
        for t in sched.get_all_tasks():
            pn = t["person_name"]
            if pn not in tasks_by_person or t["status"] in ("Running", "Preparing", "Paused", "Cooling Break", "Queued"):
                if t["status"] in ("Running", "Preparing", "Paused", "Cooling Break"):
                    live = sched.get_live_task_stats(t["task_id"])
                    if live:
                        t["live_stats"] = live
                tasks_by_person[pn] = t

        with get_db(readonly=True) as conn:
            people = conn.execute("SELECT name, color FROM people ORDER BY name COLLATE NOCASE").fetchall()
            pm_stats = {
                r[0]: (int(r[1] or 0), int(r[2] or 0))
                for r in conn.execute(
                    "SELECT pm.name, "
                    "SUM(CASE WHEN m.kind='photo' THEN 1 ELSE 0 END), "
                    "SUM(CASE WHEN m.kind='video' THEN 1 ELSE 0 END) "
                    "FROM person_media pm JOIN media m ON pm.path=m.path WHERE m.hidden=0 GROUP BY pm.name"
                ).fetchall()
            }
            auto_counts = {
                r[0]: int(r[1])
                for r in conn.execute(
                    "SELECT person_name, COUNT(*) FROM person_scan_results WHERE match_status='auto_assigned' GROUP BY person_name"
                ).fetchall()
            }
            covers = {
                r[0]: r[1]
                for r in conn.execute(
                    "SELECT pm.name, m.path FROM person_media pm JOIN media m ON pm.path=m.path "
                    "WHERE m.kind='photo' AND m.hidden=0 GROUP BY pm.name"
                ).fetchall()
            }

        tot_pend = sum(pend_map.values())
        self.summary_lbl.setText(
            f"{len(people)} people  ·  Active Workers: {sched.get_active_worker_count()}  ·  "
            f"Total Pending Review: {tot_pend}"
        )

        cols = max(1, (self.scroll.viewport().width() - 30) // 252)
        for idx, (name, color) in enumerate(people):
            p_cnt, v_cnt = pm_stats.get(name, (0, 0))
            prof = prof_map.get(name, {})
            pend_cnt = pend_map.get(name, 0)
            task = tasks_by_person.get(name)
            ai_status, t_tot, t_done, dev = self._compute_person_ai_status(prof, task, pend_cnt)
            st = {
                "photos": p_cnt,
                "videos": v_cnt,
                "cover": covers.get(name),
                "color": color or _person_color(name),
                "ai_status": ai_status,
                "task_total": t_tot,
                "task_done": t_done,
                "pending_review": pend_cnt,
                "auto_assigned": auto_counts.get(name, 0),
                "device": dev,
                "last_scan": prof.get("last_scan", "Never"),
            }
            card = PersonCard(name, st["color"], st)
            card.open_album.connect(self._on_open_album)
            card.ai_scan_album.connect(self._on_ai_scan_album)
            card.review_pending_album.connect(self._on_review_pending)
            card.open_folder.connect(self._on_open_folder)
            card.merge_album.connect(self._on_rename_or_merge)
            self._cards_by_name[name] = card

            r, c = divmod(idx, cols)
            self.cards_layout.addWidget(card, r, c)

    def _on_task_progress(self, tid: str, d: dict):
        pname = d.get("person_name")
        card = self._cards_by_name.get(pname)
        if card is not None:
            card.update_live_progress(d)

    def _on_review_changed(self, pname: str):
        self._sync_card_statuses(only_person=pname)

    def _sync_card_statuses(self, only_person: Optional[str] = None):
        if not self._cards_by_name:
            return
        from ...services.person_ai_service import get_all_people_profile_summaries
        from ...services.task_scheduler_service import get_task_scheduler
        sched = get_task_scheduler()
        prof_map = {s["person_name"]: s for s in get_all_people_profile_summaries()}
        pend_map = sched.get_all_pending_counts()
        tasks_by_person: Dict[str, dict] = {}
        for t in sched.get_all_tasks():
            pn = t["person_name"]
            if pn not in tasks_by_person or t["status"] in ("Running", "Preparing", "Paused", "Cooling Break", "Queued"):
                tasks_by_person[pn] = t

        targets = [only_person] if only_person and only_person in self._cards_by_name else list(self._cards_by_name.keys())
        for pn in targets:
            card = self._cards_by_name[pn]
            prof = prof_map.get(pn, {})
            pend_cnt = pend_map.get(pn, 0)
            ai_status, t_tot, t_done, dev = self._compute_person_ai_status(prof, tasks_by_person.get(pn), pend_cnt)
            card.apply_state({
                "ai_status": ai_status,
                "task_total": t_tot,
                "task_done": t_done,
                "pending_review": pend_cnt,
                "device": dev,
                "last_scan": prof.get("last_scan", "Never"),
            })
        self.summary_lbl.setText(
            f"{len(self._cards_by_name)} people  ·  Active Workers: {sched.get_active_worker_count()}  ·  "
            f"Total Pending Review: {sum(pend_map.values())}"
        )

    def _on_open_album(self, name: str):
        self.view_person_gallery.emit(name)

    def _on_ai_scan_album(self, name: str):
        self.launch_person_ai_scan.emit(name)

    def _on_review_pending(self, name: str):
        self.review_person_pending.emit(name)

    def _on_open_folder(self, name: str):
        p_dir = FACE_SORTED_DIR / name
        (p_dir / "Photos").mkdir(parents=True, exist_ok=True)
        (p_dir / "Videos").mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(p_dir)))

    def _open_face_sorted_root(self):
        if is_drive_mounted():
            FACE_SORTED_DIR.mkdir(parents=True, exist_ok=True)
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(FACE_SORTED_DIR)))

    def _add_person(self):
        name, ok = QInputDialog.getText(self, "Add Person", "Person Name:")
        if ok and name.strip():
            name = name.strip()
            color = _person_color(name)
            with get_db() as conn:
                conn.execute("INSERT OR IGNORE INTO people(name, color) VALUES(?, ?)", (name, color))
            p_dir = FACE_SORTED_DIR / name
            (p_dir / "Photos").mkdir(parents=True, exist_ok=True)
            (p_dir / "Videos").mkdir(parents=True, exist_ok=True)
            self.status_message.emit(f"Created person album '{name}'.")
            self.refresh()

    def _on_rename_or_merge(self, old_name: str):
        new_name, ok = QInputDialog.getText(
            self, f"Rename or Merge '{old_name}'",
            "Enter target name (if it matches an existing person, albums will be merged):"
        )
        if not ok or not new_name.strip():
            return
        new_name = new_name.strip()
        if new_name == old_name:
            return
        reply = QMessageBox.question(
            self, "Confirm Merge/Rename",
            f"Are you sure you want to merge '{old_name}' into '{new_name}'?\n"
            f"Existing files and assignments will be mapped to '{new_name}'.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        with get_db() as conn:
            conn.execute("INSERT OR IGNORE INTO people(name, color) VALUES(?, ?)", (new_name, _person_color(new_name)))
            conn.execute(
                "INSERT OR IGNORE INTO person_media(path, name) SELECT path, ? FROM person_media WHERE name=?",
                (new_name, old_name),
            )
            conn.execute("DELETE FROM person_media WHERE name=?", (old_name,))
            conn.execute("DELETE FROM people WHERE name=?", (old_name,))

        old_dir = FACE_SORTED_DIR / old_name
        new_dir = FACE_SORTED_DIR / new_name
        import threading
        from PySide6.QtCore import QTimer

        def _merge_files():
            (new_dir / "Photos").mkdir(parents=True, exist_ok=True)
            (new_dir / "Videos").mkdir(parents=True, exist_ok=True)
            if old_dir.exists():
                for sub in ("Photos", "Videos"):
                    s_dir = old_dir / sub
                    if s_dir.exists():
                        for f in s_dir.iterdir():
                            if f.is_file():
                                dest = new_dir / sub / f.name
                                if dest.exists():
                                    i = 1
                                    while (new_dir / sub / f"{f.stem}_{i}{f.suffix}").exists():
                                        i += 1
                                    dest = new_dir / sub / f"{f.stem}_{i}{f.suffix}"
                                shutil.copy2(f, dest)
            QTimer.singleShot(0, lambda: (
                self.status_message.emit(f"Merged '{old_name}' into '{new_name}'."),
                self.refresh(),
            ))

        threading.Thread(target=_merge_files, daemon=True).start()

    def _open_profile_manager(self):
        from .ai_profile_manager_view import AIProfileManagerDialog
        dlg = AIProfileManagerDialog(parent=None)
        dlg.profiles_updated.connect(self.refresh)
        dlg.show()
        self._profile_mgr_dlg = dlg

    def _open_person_groups(self):
        from ..dialogs.person_groups_dialog import PersonGroupsDialog
        dlg = PersonGroupsDialog(self)
        dlg.exec()
        self.refresh()

    def _open_global_review_mgr(self):
        from ..dialogs.pending_review_manager_dialog import GlobalPendingReviewDialog
        dlg = GlobalPendingReviewDialog(self)
        dlg.open_person_review.connect(lambda p: (dlg.accept(), self.review_person_pending.emit(p)))
        dlg.exec()
        self.refresh()

    def _open_scan_config(self):
        from PySide6.QtWidgets import QDialog, QInputDialog
        from ..dialogs.scan_config_dialog import ScanConfigDialog
        from ...services.task_scheduler_service import get_task_scheduler
        with get_db(readonly=True) as conn:
            names = [r[0] for r in conn.execute("SELECT name FROM people ORDER BY name ASC").fetchall()]
        if not names:
            return
        choice, ok = QInputDialog.getItem(self, "Scan Person", "Person:", names, 0, False)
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
            self.refresh()
