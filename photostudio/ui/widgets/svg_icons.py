"""Vector-rendered procedural icons for PhotoStudio sidebar navigation."""
from PySide6.QtGui import QIcon, QPixmap, QPainter, QColor, QPen, QBrush, QPainterPath
from PySide6.QtCore import Qt, QRectF, QPointF


_ICON_CACHE: dict[tuple[str, str, int], QIcon] = {}


def create_vector_icon(name: str, color_hex: str = "#9ba3c0", size: int = 20) -> QIcon:
    """Generate crisp, cached scalable vector QIcons using pure QPainter."""
    key = (name, color_hex, int(size))
    cached = _ICON_CACHE.get(key)
    if cached is not None:
        return cached
    pixmap = QPixmap(size, size)
    pixmap.fill(QColor(0, 0, 0, 0))

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)

    pen = QPen(QColor(color_hex), 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)

    s = float(size)
    p = 3.0
    r = QRectF(p, p, s - 2 * p, s - 2 * p)

    if name == 'home':
        path = QPainterPath()
        path.moveTo(s * 0.15, s * 0.45)
        path.lineTo(s * 0.5, s * 0.18)
        path.lineTo(s * 0.85, s * 0.45)
        path.lineTo(s * 0.85, s * 0.85)
        path.lineTo(s * 0.60, s * 0.85)
        path.lineTo(s * 0.60, s * 0.55)
        path.lineTo(s * 0.40, s * 0.55)
        path.lineTo(s * 0.40, s * 0.85)
        path.lineTo(s * 0.15, s * 0.85)
        path.closeSubpath()
        painter.drawPath(path)

    elif name == 'albums':
        painter.drawRoundedRect(QRectF(s * 0.15, s * 0.15, s * 0.7, s * 0.7), 2, 2)
        painter.drawLine(QPointF(s * 0.15, s * 0.45), QPointF(s * 0.85, s * 0.45))
        painter.drawLine(QPointF(s * 0.45, s * 0.45), QPointF(s * 0.45, s * 0.85))

    elif name == 'people':
        painter.drawEllipse(QRectF(s * 0.32, s * 0.15, s * 0.36, s * 0.36))
        body = QPainterPath()
        body.moveTo(s * 0.18, s * 0.85)
        body.cubicTo(s * 0.18, s * 0.62, s * 0.82, s * 0.62, s * 0.82, s * 0.85)
        painter.drawPath(body)

    elif name == 'photos':
        painter.drawRoundedRect(r, 2.5, 2.5)
        painter.drawEllipse(QRectF(s * 0.3, s * 0.3, s * 0.12, s * 0.12))
        mountain = QPainterPath()
        mountain.moveTo(s * 0.22, s * 0.78)
        mountain.lineTo(s * 0.48, s * 0.52)
        mountain.lineTo(s * 0.62, s * 0.65)
        mountain.lineTo(s * 0.78, s * 0.48)
        mountain.lineTo(s * 0.82, s * 0.78)
        painter.drawPath(mountain)

    elif name == 'videos':
        painter.drawRoundedRect(QRectF(s * 0.12, s * 0.25, s * 0.52, s * 0.5), 2.5, 2.5)
        cam = QPainterPath()
        cam.moveTo(s * 0.66, s * 0.4)
        cam.lineTo(s * 0.88, s * 0.28)
        cam.lineTo(s * 0.88, s * 0.72)
        cam.lineTo(s * 0.66, s * 0.6)
        cam.closeSubpath()
        painter.drawPath(cam)

    elif name == 'favourites':
        heart = QPainterPath()
        heart.moveTo(s * 0.5, s * 0.8)
        heart.cubicTo(s * 0.2, s * 0.6, s * 0.15, s * 0.35, s * 0.32, s * 0.25)
        heart.cubicTo(s * 0.42, s * 0.2, s * 0.48, s * 0.3, s * 0.5, s * 0.35)
        heart.cubicTo(s * 0.52, s * 0.3, s * 0.58, s * 0.2, s * 0.68, s * 0.25)
        heart.cubicTo(s * 0.85, s * 0.35, s * 0.8, s * 0.6, s * 0.5, s * 0.8)
        painter.drawPath(heart)

    elif name == 'folders':
        f = QPainterPath()
        f.moveTo(s * 0.15, s * 0.28)
        f.lineTo(s * 0.4, s * 0.28)
        f.lineTo(s * 0.5, s * 0.38)
        f.lineTo(s * 0.85, s * 0.38)
        f.lineTo(s * 0.85, s * 0.8)
        f.lineTo(s * 0.15, s * 0.8)
        f.closeSubpath()
        painter.drawPath(f)

    elif name == 'ai_face':
        painter.drawEllipse(QRectF(s * 0.18, s * 0.18, s * 0.64, s * 0.64))
        painter.drawLine(QPointF(s * 0.36, s * 0.42), QPointF(s * 0.36, s * 0.44))
        painter.drawLine(QPointF(s * 0.64, s * 0.42), QPointF(s * 0.64, s * 0.44))
        smile = QPainterPath()
        smile.moveTo(s * 0.35, s * 0.6)
        smile.quadTo(s * 0.5, s * 0.72, s * 0.65, s * 0.6)
        painter.drawPath(smile)

    elif name == 'editor':
        painter.drawLine(QPointF(s * 0.25, s * 0.75), QPointF(s * 0.7, s * 0.3))
        painter.drawLine(QPointF(s * 0.7, s * 0.3), QPointF(s * 0.8, s * 0.2))
        painter.drawLine(QPointF(s * 0.2, s * 0.85), QPointF(s * 0.8, s * 0.85))

    elif name == 'duplicates':
        painter.drawRoundedRect(QRectF(s * 0.35, s * 0.35, s * 0.5, s * 0.5), 2, 2)
        top_box = QPainterPath()
        top_box.moveTo(s * 0.65, s * 0.2)
        top_box.lineTo(s * 0.2, s * 0.2)
        top_box.lineTo(s * 0.2, s * 0.65)
        painter.drawPath(top_box)

    elif name == 'trash':
        painter.drawLine(QPointF(s * 0.18, s * 0.3), QPointF(s * 0.82, s * 0.3))
        can = QPainterPath()
        can.moveTo(s * 0.26, s * 0.3)
        can.lineTo(s * 0.3, s * 0.85)
        can.lineTo(s * 0.7, s * 0.85)
        can.lineTo(s * 0.74, s * 0.3)
        painter.drawPath(can)
        painter.drawLine(QPointF(s * 0.42, s * 0.42), QPointF(s * 0.42, s * 0.72))
        painter.drawLine(QPointF(s * 0.58, s * 0.42), QPointF(s * 0.58, s * 0.72))

    elif name == 'storage':
        painter.drawEllipse(QRectF(s * 0.2, s * 0.18, s * 0.6, s * 0.22))
        painter.drawLine(QPointF(s * 0.2, s * 0.29), QPointF(s * 0.2, s * 0.72))
        painter.drawLine(QPointF(s * 0.8, s * 0.29), QPointF(s * 0.8, s * 0.72))
        arc = QPainterPath()
        arc.moveTo(s * 0.2, s * 0.72)
        arc.quadTo(s * 0.5, s * 0.88, s * 0.8, s * 0.72)
        painter.drawPath(arc)

    elif name == 'private':
        painter.drawRoundedRect(QRectF(s * 0.22, s * 0.42, s * 0.56, s * 0.46), 2.5, 2.5)
        shackle = QPainterPath()
        shackle.moveTo(s * 0.35, s * 0.42)
        shackle.lineTo(s * 0.35, s * 0.28)
        shackle.quadTo(s * 0.5, s * 0.15, s * 0.65, s * 0.28)
        shackle.lineTo(s * 0.65, s * 0.42)
        painter.drawPath(shackle)

    elif name == 'sorting':
        painter.drawLine(QPointF(s * 0.2, s * 0.28), QPointF(s * 0.8, s * 0.28))
        painter.drawLine(QPointF(s * 0.2, s * 0.5), QPointF(s * 0.8, s * 0.5))
        painter.drawLine(QPointF(s * 0.2, s * 0.72), QPointF(s * 0.8, s * 0.72))

    elif name == 'arrow_left':
        p1 = QPainterPath()
        p1.moveTo(s * 0.65, s * 0.22)
        p1.lineTo(s * 0.35, s * 0.50)
        p1.lineTo(s * 0.65, s * 0.78)
        painter.drawPath(p1)

    elif name == 'arrow_right':
        p1 = QPainterPath()
        p1.moveTo(s * 0.35, s * 0.22)
        p1.lineTo(s * 0.65, s * 0.50)
        p1.lineTo(s * 0.35, s * 0.78)
        painter.drawPath(p1)

    elif name == 'task_manager':
        painter.drawRoundedRect(QRectF(s * 0.16, s * 0.18, s * 0.68, s * 0.64), 2.5, 2.5)
        painter.drawLine(QPointF(s * 0.28, s * 0.38), QPointF(s * 0.72, s * 0.38))
        painter.drawLine(QPointF(s * 0.28, s * 0.54), QPointF(s * 0.60, s * 0.54))
        painter.drawLine(QPointF(s * 0.28, s * 0.70), QPointF(s * 0.52, s * 0.70))

    elif name == 'devices':
        painter.drawRoundedRect(QRectF(s * 0.14, s * 0.20, s * 0.72, s * 0.48), 2.0, 2.0)
        painter.drawLine(QPointF(s * 0.36, s * 0.80), QPointF(s * 0.64, s * 0.80))
        painter.drawLine(QPointF(s * 0.50, s * 0.68), QPointF(s * 0.50, s * 0.80))

    elif name == 'sidebar_toggle':
        painter.drawRoundedRect(QRectF(s * 0.15, s * 0.18, s * 0.70, s * 0.64), 2.0, 2.0)
        painter.drawLine(QPointF(s * 0.38, s * 0.18), QPointF(s * 0.38, s * 0.82))

    elif name == 'settings':
        painter.drawEllipse(QRectF(s * 0.34, s * 0.34, s * 0.32, s * 0.32))
        import math
        for angle in range(0, 360, 45):
            rad = math.radians(angle)
            painter.drawLine(
                QPointF(s * 0.5 + math.cos(rad) * s * 0.22, s * 0.5 + math.sin(rad) * s * 0.22),
                QPointF(s * 0.5 + math.cos(rad) * s * 0.34, s * 0.5 + math.sin(rad) * s * 0.34),
            )

    elif name == 'help':
        painter.drawEllipse(QRectF(s * 0.18, s * 0.18, s * 0.64, s * 0.64))
        q = QPainterPath()
        q.moveTo(s * 0.4, s * 0.4)
        q.quadTo(s * 0.5, s * 0.28, s * 0.6, s * 0.4)
        q.quadTo(s * 0.58, s * 0.55, s * 0.5, s * 0.6)
        painter.drawPath(q)
        painter.drawPoint(QPointF(s * 0.5, s * 0.72))

    else:
        painter.drawRect(r)

    painter.end()
    icon = QIcon(pixmap)
    _ICON_CACHE[key] = icon
    return icon
