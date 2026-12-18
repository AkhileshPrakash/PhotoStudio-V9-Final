"""Custom item delegate for modern photo gallery: collision-free LRU scaled cache, Fit/Fill modes."""
from pathlib import Path
from PySide6.QtCore import Qt, QRectF, QSize, QPoint
from PySide6.QtGui import (
    QPainter, QColor, QPen, QPainterPath, QPixmap
)
from PySide6.QtWidgets import (
    QStyledItemDelegate, QStyleOptionViewItem, QStyle
)

from ...core.thumbnail_service import get_thumbnail_service
from .gallery_model import (
    COL_PATH, COL_KIND, COL_DATE, COL_STAMP, COL_FAV, COL_DURATION, _row_media_id
)


class GalleryItemDelegate(QStyledItemDelegate):
    """Renders photo/video tiles using bounded LRU scaled cache keyed by (media_id, stamp, size, mode)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.radius = 6.0
        self.display_mode = "fill"  # 'fill' | 'fit'
        self._thumb_svc = get_thumbnail_service()

    def set_display_mode(self, mode: str):
        self.display_mode = mode if mode in ("fill", "fit") else "fill"

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index):
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        rect = QRectF(option.rect)
        card_rect = rect.adjusted(2, 2, -2, -2)

        row = index.data(Qt.ItemDataRole.UserRole)
        pixmap = index.data(Qt.ItemDataRole.DecorationRole)
        is_selected = bool(option.state & QStyle.StateFlag.State_Selected)
        is_hovered = bool(option.state & QStyle.StateFlag.State_MouseOver)

        bg_path = QPainterPath()
        bg_path.addRoundedRect(card_rect, self.radius, self.radius)
        painter.fillPath(bg_path, QColor("#181c26"))

        if row and pixmap and isinstance(pixmap, QPixmap) and not pixmap.isNull() and pixmap.width() > 0:
            media_id = _row_media_id(row)
            stamp = int(row[COL_STAMP] or 0)
            target_sz = card_rect.size().toSize()
            tw, th = max(1, target_sz.width()), max(1, target_sz.height())

            if True:
                rendered = self._thumb_svc.get_scaled_pixmap(
                    media_id, stamp, tw, th, self.display_mode
                )
                if rendered is None or rendered.isNull():
                    if self.display_mode == "fit":
                        rendered = pixmap.scaled(
                            target_sz,
                            Qt.AspectRatioMode.KeepAspectRatio,
                            Qt.TransformationMode.SmoothTransformation,
                        )
                    else:
                        scaled = pixmap.scaled(
                            target_sz,
                            Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                            Qt.TransformationMode.SmoothTransformation,
                        )
                        sx = max(0, (scaled.width() - tw) // 2)
                        sy = max(0, (scaled.height() - th) // 2)
                        rendered = scaled.copy(sx, sy, tw, th)
                    self._thumb_svc.put_scaled_pixmap(
                        media_id, stamp, tw, th, self.display_mode, rendered
                    )

                t_path = QPainterPath()
                t_path.addRoundedRect(card_rect, self.radius, self.radius)
                painter.setClipPath(t_path)
                if self.display_mode == "fit":
                    dx = card_rect.left() + (card_rect.width() - rendered.width()) / 2
                    dy = card_rect.top() + (card_rect.height() - rendered.height()) / 2
                    painter.drawPixmap(QPoint(int(dx), int(dy)), rendered)
                else:
                    painter.drawPixmap(card_rect.topLeft(), rendered)
                painter.setClipping(False)

        if row:
            if row[COL_KIND] == "video":
                dur = row[COL_DURATION]
                dur_text = "▶"
                if dur:
                    s = int(dur)
                    dur_text = (
                        f"▶ {s // 60}:{s % 60:02d}"
                        if s < 3600
                        else f"▶ {s // 3600}:{(s % 3600) // 60:02d}:{s % 60:02d}"
                    )
                badge_rect = QRectF(card_rect.left() + 6, card_rect.bottom() - 24, 54, 18)
                b_path = QPainterPath()
                b_path.addRoundedRect(badge_rect, 4, 4)
                painter.fillPath(b_path, QColor(0, 0, 0, 180))
                painter.setPen(QColor("#ffffff"))
                font = painter.font()
                font.setPointSize(9)
                font.setBold(True)
                painter.setFont(font)
                painter.drawText(badge_rect, Qt.AlignmentFlag.AlignCenter, dur_text)

            if row[COL_FAV]:
                fav_rect = QRectF(card_rect.right() - 24, card_rect.top() + 6, 18, 18)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(0, 0, 0, 150))
                painter.drawEllipse(fav_rect)
                painter.setPen(QColor("#ff4757"))
                font = painter.font()
                font.setPointSize(10)
                painter.setFont(font)
                painter.drawText(fav_rect, Qt.AlignmentFlag.AlignCenter, "♥")

        if is_hovered and row:
            overlay_h = min(42.0, card_rect.height() * 0.35)
            overlay_rect = QRectF(card_rect.left(), card_rect.bottom() - overlay_h, card_rect.width(), overlay_h)
            o_path = QPainterPath()
            o_path.addRoundedRect(overlay_rect, self.radius, self.radius)
            painter.fillPath(o_path, QColor(10, 12, 18, 210))

            painter.setPen(QColor("#ffffff"))
            font = painter.font()
            font.setPointSize(8)
            font.setBold(True)
            painter.setFont(font)
            metrics = painter.fontMetrics()

            filename = Path(row[COL_PATH]).name
            elided = metrics.elidedText(filename, Qt.TextElideMode.ElideRight, int(overlay_rect.width() - 12))
            painter.drawText(QPoint(int(overlay_rect.left() + 6), int(overlay_rect.top() + 15)), elided)

            painter.setPen(QColor("#a8b0cc"))
            font.setBold(False)
            font.setPointSize(7)
            painter.setFont(font)
            date_str = (row[COL_DATE] or "")[:10]
            painter.drawText(QPoint(int(overlay_rect.left() + 6), int(overlay_rect.top() + 29)), date_str)

        if is_selected:
            painter.setPen(QPen(QColor("#6c82ff"), 3))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(card_rect, self.radius, self.radius)
        elif is_hovered:
            painter.setPen(QPen(QColor(255, 255, 255, 120), 1.5))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(card_rect, self.radius, self.radius)

        painter.restore()

    def sizeHint(self, option: QStyleOptionViewItem, index):
        size = index.model().thumb_size if hasattr(index.model(), "thumb_size") else 220
        return QSize(size, size)
