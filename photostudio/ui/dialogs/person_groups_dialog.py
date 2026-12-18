"""Optional Person Groups, Physical Folder Organization & Shared AI Identity Dialog."""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QSplitter,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ...core.database import get_db
from ...services.person_group_service import (
    add_member_to_group,
    apply_group_folder_organization,
    approve_shared_ai_identity,
    create_person_group,
    create_sub_album_in_group,
    get_group_combined_media,
    list_person_groups,
    move_sub_album,
    preview_group_folder_organization,
    preview_shared_ai_identity,
    remove_member_from_group,
    rename_person_group,
    reorder_group_members,
    set_group_cover,
    undo_group_folder_organization,
    ungroup_person_group,
)


class PersonGroupsDialog(QDialog):
    """Explicit opt-in Person Groups manager (never auto-groups by name or similarity)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Person Groups & Organization")
        self.resize(1020, 640)
        self._groups: List[Dict[str, Any]] = []
        self._last_org_op_id: Optional[str] = None
        self._setup_ui()
        self._refresh()

    def _setup_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        root.setSpacing(8)

        hdr = QHBoxLayout()
        lbl = QLabel("Optional Person Groups (Explicit Manual Grouping Only)")
        lbl.setStyleSheet("font-size: 16px; font-weight: 700;")
        hdr.addWidget(lbl, 1)
        b_new = QPushButton("+ Create Group")
        b_new.setObjectName("primary")
        b_new.clicked.connect(self._create_group)
        b_ren = QPushButton("Rename")
        b_ren.clicked.connect(self._rename_group)
        b_ung = QPushButton("Ungroup")
        b_ung.clicked.connect(self._ungroup)
        for b in (b_new, b_ren, b_ung):
            hdr.addWidget(b)
        root.addLayout(hdr)

        split = QSplitter(Qt.Orientation.Horizontal)

        # Left: Group list
        left = QWidget()
        ll = QVBoxLayout(left)
        ll.addWidget(QLabel("Person Groups:"))
        self._lst_groups = QListWidget()
        self._lst_groups.currentRowChanged.connect(self._on_group_selected)
        ll.addWidget(self._lst_groups)
        split.addWidget(left)

        # Right: Members + actions
        right = QWidget()
        rl = QVBoxLayout(right)
        self._grp_info = QLabel("Select or create a group.")
        self._grp_info.setWordWrap(True)
        rl.addWidget(self._grp_info)

        rl.addWidget(QLabel("Group Members & Sub-Albums (ordered):"))
        self._lst_members = QListWidget()
        rl.addWidget(self._lst_members)

        mbtns = QHBoxLayout()
        b_add_p = QPushButton("+ Add Person")
        b_add_p.clicked.connect(self._add_person)
        b_add_a = QPushButton("+ Add Album")
        b_add_a.clicked.connect(self._add_album)
        b_sub = QPushButton("+ New Sub-Album")
        b_sub.clicked.connect(self._create_sub_album)
        b_up = QPushButton("▲")
        b_up.setFixedWidth(30)
        b_up.clicked.connect(lambda: self._reorder(-1))
        b_dn = QPushButton("▼")
        b_dn.setFixedWidth(30)
        b_dn.clicked.connect(lambda: self._reorder(1))
        b_mov = QPushButton("Move to Group…")
        b_mov.clicked.connect(self._move_member)
        b_rem = QPushButton("Remove")
        b_rem.clicked.connect(self._remove_member)
        for b in (b_add_p, b_add_a, b_sub, b_up, b_dn, b_mov, b_rem):
            mbtns.addWidget(b)
        rl.addLayout(mbtns)

        adv = QHBoxLayout()
        b_cov = QPushButton("Set Group Cover…")
        b_cov.clicked.connect(self._set_cover)
        b_view = QPushButton("View Combined Media")
        b_view.clicked.connect(self._view_combined)
        b_org = QPushButton("Organize Physical Folders…")
        b_org.clicked.connect(self._organize_folders)
        b_undo = QPushButton("Undo Last Folder Org")
        b_undo.clicked.connect(self._undo_org)
        b_ai = QPushButton("Shared AI Identity…")
        b_ai.clicked.connect(self._shared_ai)
        for b in (b_cov, b_view, b_org, b_undo, b_ai):
            adv.addWidget(b)
        rl.addLayout(adv)

        split.addWidget(right)
        split.setSizes([280, 720])
        root.addWidget(split, 1)

    def _current_group(self) -> Optional[Dict[str, Any]]:
        r = self._lst_groups.currentRow()
        if 0 <= r < len(self._groups):
            return self._groups[r]
        return None

    def _refresh(self, select_gid: Optional[str] = None):
        self._groups = list_person_groups()
        self._lst_groups.clear()
        sel_idx = 0
        for i, g in enumerate(self._groups):
            tag = " [Shared AI]" if g["shared_ai_approved"] else ""
            self._lst_groups.addItem(f"{g['name']} ({len(g['members'])}){tag}")
            if select_gid and g["group_id"] == select_gid:
                sel_idx = i
        if self._groups:
            self._lst_groups.setCurrentRow(sel_idx)
        else:
            self._lst_members.clear()
            self._grp_info.setText("No Person Groups yet. Click '+ Create Group' to group profiles/albums manually.")

    def _on_group_selected(self, row: int):
        self._lst_members.clear()
        g = self._current_group()
        if not g:
            return
        self._grp_info.setText(
            f"Group: {g['name']}  ·  Cover: {g['cover_media_path'] or 'Auto'}  ·  "
            f"Shared AI: {'Approved' if g['shared_ai_approved'] else 'Separate Profiles'}"
        )
        for m in g["members"]:
            priv = " [Private]" if m["is_private"] else ""
            it = QListWidgetItem(f"[{m['member_type'].title()}] {m['member_name']}{priv}")
            it.setData(Qt.ItemDataRole.UserRole, m)
            self._lst_members.addItem(it)

    def _create_group(self):
        name, ok = QInputDialog.getText(self, "Create Person Group", "Group Name (e.g. Janani):")
        if ok and name.strip():
            try:
                res = create_person_group(name.strip())
                self._refresh(res["group_id"])
            except Exception as ex:
                QMessageBox.warning(self, "Create Group", str(ex))

    def _rename_group(self):
        g = self._current_group()
        if not g:
            return
        name, ok = QInputDialog.getText(self, "Rename Group", "New Name:", text=g["name"])
        if ok and name.strip():
            rename_person_group(g["group_id"], name.strip())
            self._refresh(g["group_id"])

    def _ungroup(self):
        g = self._current_group()
        if not g:
            return
        if QMessageBox.question(
            self, "Ungroup",
            f"Ungroup '{g['name']}'? All underlying people, albums, and media remain untouched.",
        ) == QMessageBox.StandardButton.Yes:
            ungroup_person_group(g["group_id"])
            self._refresh()

    def _add_person(self):
        g = self._current_group()
        if not g:
            return
        import threading
        from PySide6.QtCore import QTimer

        def _worker():
            with get_db(readonly=True) as conn:
                names = [r[0] for r in conn.execute("SELECT name FROM people ORDER BY name ASC").fetchall()]
            QTimer.singleShot(0, lambda: self._prompt_add_person(g, names))

        threading.Thread(target=_worker, daemon=True).start()

    def _prompt_add_person(self, g: dict, names: list):
        if not names:
            return
        choice, ok = QInputDialog.getItem(self, "Add Person to Group", "Person:", names, 0, False)
        if ok and choice:
            is_priv = QMessageBox.question(self, "Privacy", f"Mark '{choice}' as a Private sub-collection?") == QMessageBox.StandardButton.Yes
            add_member_to_group(g["group_id"], "person", choice, is_private=is_priv)
            self._refresh(g["group_id"])

    def _add_album(self):
        g = self._current_group()
        if not g:
            return
        import threading
        from PySide6.QtCore import QTimer

        def _worker():
            with get_db(readonly=True) as conn:
                names = [r[0] for r in conn.execute("SELECT name FROM albums ORDER BY name ASC").fetchall()]
            QTimer.singleShot(0, lambda: self._prompt_add_album(g, names))

        threading.Thread(target=_worker, daemon=True).start()

    def _prompt_add_album(self, g: dict, names: list):
        if not names:
            QMessageBox.information(self, "No Albums", "No logical albums found.")
            return
        choice, ok = QInputDialog.getItem(self, "Add Album to Group", "Album:", names, 0, False)
        if ok and choice:
            is_priv = QMessageBox.question(self, "Privacy", f"Mark '{choice}' as Private?") == QMessageBox.StandardButton.Yes
            add_member_to_group(g["group_id"], "album", choice, is_private=is_priv)
            self._refresh(g["group_id"])

    def _create_sub_album(self):
        g = self._current_group()
        if not g:
            return
        name, ok = QInputDialog.getText(self, "Create Sub-Album", "Sub-Album Name:")
        if ok and name.strip():
            is_priv = QMessageBox.question(self, "Privacy", f"Mark '{name.strip()}' as Private?") == QMessageBox.StandardButton.Yes
            create_sub_album_in_group(g["group_id"], name.strip(), is_private=is_priv)
            self._refresh(g["group_id"])

    def _reorder(self, delta: int):
        g = self._current_group()
        row = self._lst_members.currentRow()
        if not g or row < 0:
            return
        ids = [m["id"] for m in g["members"]]
        new_row = row + delta
        if not (0 <= new_row < len(ids)):
            return
        ids[row], ids[new_row] = ids[new_row], ids[row]
        reorder_group_members(g["group_id"], ids)
        self._refresh(g["group_id"])
        self._lst_members.setCurrentRow(new_row)

    def _move_member(self):
        g = self._current_group()
        it = self._lst_members.currentItem()
        if not g or not it:
            return
        m = it.data(Qt.ItemDataRole.UserRole)
        others = [x for x in self._groups if x["group_id"] != g["group_id"]]
        if not others:
            QMessageBox.information(self, "Move Sub-Album", "Create another group first.")
            return
        names = [x["name"] for x in others]
        choice, ok = QInputDialog.getItem(self, "Move to Group", "Target Group:", names, 0, False)
        if ok and choice:
            target = others[names.index(choice)]
            move_sub_album(m["id"], target["group_id"])
            self._refresh(target["group_id"])

    def _remove_member(self):
        g = self._current_group()
        it = self._lst_members.currentItem()
        if not g or not it:
            return
        m = it.data(Qt.ItemDataRole.UserRole)
        remove_member_from_group(g["group_id"], m["member_type"], m["member_name"])
        self._refresh(g["group_id"])

    def _set_cover(self):
        g = self._current_group()
        if not g:
            return
        media = get_group_combined_media(g["group_id"], include_private=False)
        if not media:
            QMessageBox.information(self, "No Media", "No non-private media in this group yet.")
            return
        paths = [m["path"] for m in media[:50]]
        choice, ok = QInputDialog.getItem(self, "Select Group Cover", "Media Path:", paths, 0, False)
        if ok and choice:
            set_group_cover(g["group_id"], choice)
            self._refresh(g["group_id"])

    def _view_combined(self):
        g = self._current_group()
        if not g:
            return
        media = get_group_combined_media(g["group_id"], include_private=False)
        dlg = QDialog(self)
        dlg.setWindowTitle(f"Combined Media — {g['name']} ({len(media)} non-private items)")
        dlg.resize(700, 420)
        lay = QVBoxLayout(dlg)
        te = QTextEdit()
        te.setReadOnly(True)
        te.setPlainText("\n".join(f"[{m['member_name']}] {m['path']} ({m['kind']})" for m in media[:500]) or "No media.")
        lay.addWidget(te)
        b = QPushButton("Close")
        b.clicked.connect(dlg.accept)
        lay.addWidget(b)
        dlg.exec()

    def _organize_folders(self):
        g = self._current_group()
        if not g:
            return
        prev = preview_group_folder_organization(g["group_id"])
        sample = "\n".join(f"  {a['source_rel']} -> {a['dest_rel']}" for a in prev["actions"][:15])
        msg = (
            f"Planned collision-safe copies for '{g['name']}': {prev['planned_count']} file(s).\n"
            "Original source media will NOT be deleted, and private collections are excluded.\n\n"
            f"Preview:\n{sample}"
        )
        if QMessageBox.question(self, "Approve Physical Folder Organization", msg) == QMessageBox.StandardButton.Yes:
            res = apply_group_folder_organization(g["group_id"])
            self._last_org_op_id = res["op_id"]
            QMessageBox.information(self, "Organized", f"Copied {res['copied_count']} file(s) safely.\nUndo ID: {res['op_id']}")

    def _undo_org(self):
        if not self._last_org_op_id:
            QMessageBox.information(self, "Undo", "No folder organization operation in this session.")
            return
        res = undo_group_folder_organization(self._last_org_op_id)
        QMessageBox.information(self, "Undone", f"Removed {res['removed_count']} organized copy file(s). Originals untouched.")
        self._last_org_op_id = None

    def _shared_ai(self):
        g = self._current_group()
        if not g:
            return
        prev = preview_shared_ai_identity(g["group_id"])
        aud_lines = "\n".join(
            f"  • {a['person_name']}: verified={a['manual_verified']}, suspicious={a['suspicious_count']}, duplicates={a['duplicate_refs']}"
            for a in prev["member_audits"]
        )
        if not prev["member_audits"]:
            QMessageBox.information(self, "Shared AI Identity", "Add at least one non-private Person member first.")
            return
        msg = (
            f"Pre-Merge Audit for '{g['name']}':\n{aud_lines}\n\n"
            f"Total Verified: {prev['total_verified']}  |  Suspicious (will quarantine): {prev['total_suspicious']}  |  Duplicates (will skip): {prev['total_duplicates']}\n\n"
            "Approve merging clean verified references into the primary person?"
        )
        if QMessageBox.question(self, "Approve Shared AI Identity", msg) == QMessageBox.StandardButton.Yes:
            names = [a["person_name"] for a in prev["member_audits"]]
            primary, ok = QInputDialog.getItem(self, "Primary Person Identity", "Primary Person:", names, 0, False)
            if ok and primary:
                res = approve_shared_ai_identity(g["group_id"], primary)
                QMessageBox.information(
                    self, "Shared AI Approved",
                    f"Primary: {res['primary_person']}\nQuarantined before merge: {res['quarantined_before_merge']}\n"
                    f"Merged clean refs: {res['merged_refs']}\nSkipped duplicates: {res['skipped_duplicates']}",
                )
                self._refresh(g["group_id"])
