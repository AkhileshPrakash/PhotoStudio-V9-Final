"""PhotoStudio Ubuntu Desktop — Reusable Glassmorphism & Bento PySide6 Widgets.

Mirrors the Android Jetpack Compose component primitives:
GlassCard, GlassPanel, BentoGrid, ExpandableSidebar, SelectionPill,
MetricCard, ProgressRing, ActivityChart, SearchField, TaskCard,
WorkerCard, ConnectionCard, FloatingActionPanel.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from PySide6.QtCore import QPropertyAnimation, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsDropShadowEffect,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from photostudio_theme import VisualEffectsMode


def _apply_surface_shadow(widget: QWidget, mode: VisualEffectsMode) -> None:
    if mode == VisualEffectsMode.PERFORMANCE:
        widget.setGraphicsEffect(None)
        return
    shadow = QGraphicsDropShadowEffect(widget)
    shadow.setBlurRadius(22 if mode == VisualEffectsMode.PREMIUM_GLASS else 10)
    shadow.setOffset(0, 4 if mode == VisualEffectsMode.PREMIUM_GLASS else 2)
    shadow.setColor(QColor(0, 0, 0, 95 if mode == VisualEffectsMode.PREMIUM_GLASS else 55))
    widget.setGraphicsEffect(shadow)


class GlassCard(QFrame):
    def __init__(
        self,
        parent: QWidget | None = None,
        effects_mode: VisualEffectsMode = VisualEffectsMode.PREMIUM_GLASS,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("GlassCard")
        self.root_layout = QVBoxLayout(self)
        self.root_layout.setContentsMargins(16, 16, 16, 16)
        self.root_layout.setSpacing(10)
        _apply_surface_shadow(self, effects_mode)


class GlassPanel(QFrame):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("GlassSubtlePanel")
        self.root_layout = QVBoxLayout(self)
        self.root_layout.setContentsMargins(14, 14, 14, 14)
        self.root_layout.setSpacing(8)


class BentoGrid(QWidget):
    """Adaptive multi-column Bento grid layout."""

    def __init__(self, columns: int = 2, spacing: int = 12, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.columns = max(1, columns)
        self.grid = QGridLayout(self)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setHorizontalSpacing(spacing)
        self.grid.setVerticalSpacing(spacing)
        self._items: list[tuple[QWidget, int]] = []

    def add_tile(self, widget: QWidget, col_span: int = 1) -> None:
        self._items.append((widget, max(1, col_span)))
        self._relayout()

    def _relayout(self) -> None:
        row, col = 0, 0
        for widget, span in self._items:
            effective_span = min(span, self.columns)
            if col + effective_span > self.columns:
                row += 1
                col = 0
            self.grid.addWidget(widget, row, col, 1, effective_span)
            col += effective_span


class SelectionPill(QPushButton):
    """Lime-green active pill button matching Android SelectionPill."""

    def __init__(self, label: str, selected: bool = False, parent: QWidget | None = None) -> None:
        super().__init__(label, parent)
        self.setObjectName("SelectionPill")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.set_selected(selected)

    def set_selected(self, selected: bool) -> None:
        self.setProperty("selected", "true" if selected else "false")
        self.style().unpolish(self)
        self.style().polish(self)


class SearchField(QLineEdit):
    def __init__(self, placeholder: str = "Search photos, albums, people, tasks...", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("SearchField")
        self.setPlaceholderText(placeholder)
        self.setClearButtonEnabled(True)


class MetricCard(GlassCard):
    def __init__(
        self,
        title: str,
        value: str,
        subtitle: str = "",
        effects_mode: VisualEffectsMode = VisualEffectsMode.PREMIUM_GLASS,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent=parent, effects_mode=effects_mode)
        self.setObjectName("MetricCard")
        self.title_label = QLabel(title)
        self.value_label = QLabel(value)
        self.value_label.setStyleSheet("font-size: 22px; font-weight: 700;")
        self.subtitle_label = QLabel(subtitle)
        self.subtitle_label.setObjectName("MonoLabel")
        self.root_layout.addWidget(self.title_label)
        self.root_layout.addWidget(self.value_label)
        if subtitle:
            self.root_layout.addWidget(self.subtitle_label)


class ProgressRing(QWidget):
    """Custom QPainter radial gauge rendered cleanly at any DPI."""

    def __init__(
        self,
        progress: float = 0.0,
        accent_hex: str = "#A3E635",
        track_hex: str = "#23344E",
        size_px: int = 88,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._progress = max(0.0, min(1.0, progress))
        self._accent = QColor(accent_hex)
        self._track = QColor(track_hex)
        self.setFixedSize(size_px, size_px)

    def set_progress(self, value: float) -> None:
        self._progress = max(0.0, min(1.0, value))
        self.update()

    def paintEvent(self, event) -> None:  # type: ignore[override]
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        margin = 8.0
        rect = QRectF(margin, margin, self.width() - 2 * margin, self.height() - 2 * margin)

        track_pen = QPen(self._track, 8.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        painter.setPen(track_pen)
        painter.drawArc(rect, 0, 360 * 16)

        accent_pen = QPen(self._accent, 8.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        painter.setPen(accent_pen)
        span_angle = int(-self._progress * 360 * 16)
        painter.drawArc(rect, 90 * 16, span_angle)

        painter.setPen(QColor("#EAF1FA"))
        painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, f"{int(self._progress * 100)}%")


class ActivityChart(QWidget):
    """Rounded bar telemetry chart mirroring Android ActivityChart."""

    def __init__(
        self,
        bars: list[tuple[str, float]] | None = None,
        accent_hex: str = "#A3E635",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._bars = bars or []
        self._accent = QColor(accent_hex)
        self.setMinimumHeight(96)

    def set_bars(self, bars: list[tuple[str, float]]) -> None:
        self._bars = bars
        self.update()

    def paintEvent(self, event) -> None:  # type: ignore[override]
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if not self._bars:
            return
        max_val = max(max(v for _, v in self._bars), 1.0)
        slot_w = self.width() / max(len(self._bars), 1)
        bar_w = min(22.0, slot_w * 0.52)
        chart_h = max(24.0, self.height() - 22.0)

        for idx, (label, value) in enumerate(self._bars):
            x = idx * slot_w + (slot_w - bar_w) / 2.0
            h = max(4.0, (value / max_val) * chart_h)
            y = chart_h - h
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(self._accent)
            painter.drawRoundedRect(QRectF(x, y, bar_w, h), 6.0, 6.0)
            painter.setPen(QColor("#9BAAC0"))
            painter.drawText(
                QRectF(idx * slot_w, chart_h + 2, slot_w, 18),
                Qt.AlignmentFlag.AlignCenter,
                label,
            )


class ConnectionCard(GlassCard):
    def __init__(
        self,
        host: str,
        fingerprint_prefix: str,
        online: bool,
        effects_mode: VisualEffectsMode = VisualEffectsMode.PREMIUM_GLASS,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent=parent, effects_mode=effects_mode)
        self.setObjectName("ConnectionCard")
        status_label = QLabel("ONLINE • TLS PINNED" if online else "OFFLINE")
        status_label.setObjectName("SuccessBadge" if online else "WarningBadge")
        host_label = QLabel(host)
        host_label.setStyleSheet("font-size: 16px; font-weight: 700;")
        fp_label = QLabel(f"SHA-256: {fingerprint_prefix}")
        fp_label.setObjectName("MonoLabel")
        self.root_layout.addWidget(status_label)
        self.root_layout.addWidget(host_label)
        self.root_layout.addWidget(fp_label)


class TaskCard(GlassCard):
    def __init__(
        self,
        title: str,
        status: str,
        progress_text: str,
        effects_mode: VisualEffectsMode = VisualEffectsMode.PREMIUM_GLASS,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent=parent, effects_mode=effects_mode)
        self.setObjectName("TaskCard")
        header = QHBoxLayout()
        header.addWidget(QLabel(title))
        header.addStretch(1)
        badge = QLabel(status.upper())
        badge.setObjectName("MonoLabel")
        header.addWidget(badge)
        self.root_layout.addLayout(header)
        detail = QLabel(progress_text)
        detail.setObjectName("MonoLabel")
        self.root_layout.addWidget(detail)


class WorkerCard(GlassCard):
    def __init__(
        self,
        name: str,
        online: bool,
        cpu_pct: float,
        ram_pct: float,
        cooling_break: bool = False,
        effects_mode: VisualEffectsMode = VisualEffectsMode.PREMIUM_GLASS,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent=parent, effects_mode=effects_mode)
        self.setObjectName("WorkerCard")
        top = QHBoxLayout()
        top.addWidget(QLabel(name))
        top.addStretch(1)
        if cooling_break:
            cooling = QLabel("COOLING BREAK")
            cooling.setObjectName("CoolingBadge")
            top.addWidget(cooling)
        state = QLabel("ONLINE" if online else "OFFLINE")
        state.setObjectName("SuccessBadge" if online else "WarningBadge")
        top.addWidget(state)
        self.root_layout.addLayout(top)
        metrics = QLabel(f"CPU {cpu_pct:.0f}% • RAM {ram_pct:.0f}%")
        metrics.setObjectName("MonoLabel")
        self.root_layout.addWidget(metrics)


class FloatingActionPanel(GlassCard):
    def __init__(
        self,
        title: str,
        actions: list[tuple[str, Callable[[], None]]],
        effects_mode: VisualEffectsMode = VisualEffectsMode.PREMIUM_GLASS,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent=parent, effects_mode=effects_mode)
        heading = QLabel(title)
        heading.setStyleSheet("font-weight: 700;")
        self.root_layout.addWidget(heading)
        row = QHBoxLayout()
        for label, callback in actions:
            btn = SelectionPill(label, selected=False)
            btn.clicked.connect(callback)
            row.addWidget(btn)
        self.root_layout.addLayout(row)


@dataclass(frozen=True)
class SidebarNavEntry:
    key: str
    label: str
    short_badge: str


class ExpandableSidebar(QFrame):
    """Expandable floating glass sidebar (220px expanded <-> 68px collapsed)."""

    item_selected = Signal(str)

    def __init__(
        self,
        entries: list[SidebarNavEntry],
        active_key: str,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("ExpandableSidebar")
        self._expanded = True
        self._entries = entries
        self._buttons: dict[str, SelectionPill] = {}
        self.setFixedWidth(220)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 12, 10, 12)
        layout.setSpacing(6)

        self.toggle_btn = SelectionPill("<< Collapse", selected=False)
        self.toggle_btn.clicked.connect(self.toggle_expanded)
        layout.addWidget(self.toggle_btn)

        for entry in entries:
            btn = SelectionPill(entry.label, selected=(entry.key == active_key))
            btn.clicked.connect(lambda _=False, k=entry.key: self._on_click(k))
            self._buttons[entry.key] = btn
            layout.addWidget(btn)
        layout.addStretch(1)

    def _on_click(self, key: str) -> None:
        for k, btn in self._buttons.items():
            btn.set_selected(k == key)
        self.item_selected.emit(key)

    def toggle_expanded(self) -> None:
        self._expanded = not self._expanded
        target_w = 220 if self._expanded else 68
        anim = QPropertyAnimation(self, b"maximumWidth", self)
        anim.setDuration(180)
        anim.setStartValue(self.width())
        anim.setEndValue(target_w)
        anim.start()
        self.setMinimumWidth(target_w)
        self.setMaximumWidth(target_w)
        self.toggle_btn.setText("<< Collapse" if self._expanded else ">>")
        for entry in self._entries:
            self._buttons[entry.key].setText(entry.label if self._expanded else entry.short_badge)
