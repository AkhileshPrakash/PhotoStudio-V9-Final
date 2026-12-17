"""Collapsible, scrollable Sidebar navigation widget with vector SVG icons."""
from __future__ import annotations

from typing import Dict, List, Tuple

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ...core.config import Settings
from .svg_icons import create_vector_icon

SIDEBAR_ITEMS = [
    ("LIBRARY", [
        ("Home", "home"),
        ("Photos", "photos"),
        ("Videos", "videos"),
        ("Albums", "albums"),
        ("People", "people"),
        ("Favourites", "favourites"),
        ("Folders", "folders"),
    ]),
    ("AI & PROCESSING", [
        ("AI Face", "ai_face"),
        ("Task Manager", "task_manager"),
        ("Connected Devices", "devices"),
        ("Mobile Devices", "devices"),
        ("Online Task Manager", "task_manager"),
    ]),
    ("TOOLS", [
        ("Editor", "editor"),
        ("Duplicates", "duplicates"),
        ("Media Health", "photos"),
        ("Trash", "trash"),
    ]),
    ("MANAGEMENT", [
        ("Storage", "storage"),
        ("Private Album", "private"),
        ("Sorting", "sorting"),
        ("Settings", "settings"),
        ("Help", "help"),
    ]),
]


class Sidebar(QWidget):
    """Collapsible scrollable navigation sidebar with crisp 20px vector icons."""

    navigation_changed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("sidebar")
        self._settings = Settings.load()
        self._collapsed = bool(getattr(self._settings, "sidebar_collapsed", False))
        self._icon_color = "#C9C6A8"
        self._accent_color = "#D4AF37"
        self._buttons: Dict[str, Tuple[QPushButton, str]] = {}
        self._headers: List[QLabel] = []
        self._current = "Home"

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 6, 0, 6)
        outer.setSpacing(4)

        # Collapse toggle row
        top_row = QHBoxLayout()
        top_row.setContentsMargins(8, 2, 8, 2)
        self._brand_lbl = QLabel("PhotoStudio")
        self._brand_lbl.setStyleSheet("font-size: 13px; font-weight: 700; padding: 2px 4px;")
        top_row.addWidget(self._brand_lbl, 1)

        self._toggle_btn = QPushButton()
        self._toggle_btn.setFixedSize(28, 28)
        self._toggle_btn.setToolTip("Collapse / Expand Sidebar")
        self._toggle_btn.setAccessibleName("Collapse or Expand Sidebar")
        self._toggle_btn.setIcon(create_vector_icon("sidebar_toggle", self._icon_color, 18))
        self._toggle_btn.setIconSize(QSize(18, 18))
        self._toggle_btn.setStyleSheet("padding: 2px; margin: 0;")
        self._toggle_btn.clicked.connect(self.toggle_collapsed)
        top_row.addWidget(self._toggle_btn)
        outer.addLayout(top_row)

        # Scrollable nav area so section headings never clip at 1366x768
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setStyleSheet("border: none; background: transparent;")

        inner = QWidget()
        inner.setStyleSheet("background: transparent;")
        layout = QVBoxLayout(inner)
        layout.setContentsMargins(2, 2, 2, 6)
        layout.setSpacing(2)

        for section_name, items in SIDEBAR_ITEMS:
            header = QLabel(section_name)
            header.setObjectName("sidebar")
            layout.addWidget(header)
            self._headers.append(header)

            for name, icon_key in items:
                btn = QPushButton(f"  {name}")
                btn.setIcon(create_vector_icon(icon_key, self._icon_color, 20))
                btn.setIconSize(QSize(20, 20))
                btn.setToolTip(name)
                btn.setCheckable(True)
                btn.setObjectName("sidebar")
                btn.setFixedHeight(32)
                btn.setCursor(Qt.CursorShape.PointingHandCursor)
                btn.clicked.connect(lambda checked, n=name: self._on_click(n))
                layout.addWidget(btn)
                self._buttons[name] = (btn, icon_key)

        layout.addStretch()
        scroll.setWidget(inner)
        outer.addWidget(scroll, 1)

        self._buttons["Home"][0].setChecked(True)
        self._apply_collapsed_state()

    def toggle_collapsed(self):
        self._collapsed = not self._collapsed
        self._settings.sidebar_collapsed = self._collapsed
        self._settings.save()
        self._apply_collapsed_state()

    def _apply_collapsed_state(self):
        self.setFixedWidth(56 if self._collapsed else 212)
        self._brand_lbl.setVisible(not self._collapsed)
        for h in self._headers:
            h.setVisible(not self._collapsed)
        for name, (btn, _) in self._buttons.items():
            btn.setText("" if self._collapsed else f"  {name}")

    def apply_theme_icons(self, icon_color: str, accent_color: str):
        self._icon_color = icon_color
        self._accent_color = accent_color
        self._toggle_btn.setIcon(create_vector_icon("sidebar_toggle", icon_color, 18))
        for name, (btn, ikey) in self._buttons.items():
            col = accent_color if name == self._current else icon_color
            btn.setIcon(create_vector_icon(ikey, col, 20))

    def _on_click(self, name: str):
        self.select_section(name)
        self.navigation_changed.emit(name)

    def select_section(self, name: str):
        self._current = name
        for k, (btn, ikey) in self._buttons.items():
            active = (k == name)
            btn.setChecked(active)
            btn.setIcon(create_vector_icon(ikey, self._accent_color if active else self._icon_color, 20))

    def set_active(self, name: str):
        self.select_section(name)
