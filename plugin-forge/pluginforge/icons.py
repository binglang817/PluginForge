"""框架自绘的轻量线性图标，避免依赖图标资源文件。"""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap


def _draw(name: str, painter: QPainter, color: QColor) -> None:
    pen = QPen(color)
    pen.setWidthF(1.9)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    p = painter

    if name == "wave":
        for x, top, bottom in ((5, 9, 15), (9, 5, 19), (13, 8, 16), (17, 4, 20), (21, 10, 14)):
            p.drawLine(QPointF(x, top), QPointF(x, bottom))
    elif name == "book":
        path = QPainterPath()
        path.moveTo(4, 5)
        path.cubicTo(7, 3.8, 10, 4.6, 12, 6)
        path.cubicTo(14, 4.6, 17, 3.8, 20, 5)
        path.lineTo(20, 18.5)
        path.cubicTo(17, 17.4, 14, 18, 12, 19.5)
        path.cubicTo(10, 18, 7, 17.4, 4, 18.5)
        path.closeSubpath()
        p.drawPath(path)
        p.drawLine(QPointF(12, 6.2), QPointF(12, 19.2))
    elif name == "disc":
        p.drawEllipse(QRectF(4, 4, 16, 16))
        p.drawEllipse(QRectF(9, 9, 6, 6))
        p.drawEllipse(QRectF(11.2, 11.2, 1.6, 1.6))
    elif name == "plugin":
        path = QPainterPath()
        path.addRoundedRect(QRectF(5, 5, 14, 14), 3.2, 3.2)
        p.drawPath(path)
        p.drawLine(QPointF(12, 2.5), QPointF(12, 5))
        p.drawLine(QPointF(12, 19), QPointF(12, 21.5))
        p.drawLine(QPointF(2.5, 12), QPointF(5, 12))
        p.drawLine(QPointF(19, 12), QPointF(21.5, 12))
        p.drawEllipse(QRectF(9.2, 9.2, 5.6, 5.6))
    elif name == "sun":
        p.drawEllipse(QRectF(8, 8, 8, 8))
        import math

        for i in range(8):
            angle = math.radians(i * 45)
            p.drawLine(
                QPointF(12 + math.cos(angle) * 6.2, 12 + math.sin(angle) * 6.2),
                QPointF(12 + math.cos(angle) * 8.8, 12 + math.sin(angle) * 8.8),
            )
    elif name == "moon":
        path = QPainterPath()
        path.moveTo(15.5, 4.5)
        path.cubicTo(9.8, 5.2, 6.8, 11.3, 9.7, 16.2)
        path.cubicTo(11.5, 19.3, 15.1, 20.4, 18.3, 19)
        path.cubicTo(14.7, 17.9, 12.3, 14.4, 12.8, 10.6)
        path.cubicTo(13.2, 7.8, 14.5, 5.8, 16.8, 4.7)
        path.closeSubpath()
        p.drawPath(path)
    elif name == "settings":
        p.drawEllipse(QRectF(9, 9, 6, 6))
        path = QPainterPath()
        for i in range(8):
            import math

            a = math.radians(i * 45)
            x1, y1 = 12 + math.cos(a) * 7.5, 12 + math.sin(a) * 7.5
            x2, y2 = 12 + math.cos(a) * 9.5, 12 + math.sin(a) * 9.5
            p.drawLine(QPointF(x1, y1), QPointF(x2, y2))
        p.drawEllipse(QRectF(4.2, 4.2, 15.6, 15.6))
    elif name == "folder":
        path = QPainterPath()
        path.moveTo(3.5, 7)
        path.lineTo(9.5, 7)
        path.lineTo(11, 9)
        path.lineTo(20.5, 9)
        path.lineTo(20.5, 19)
        path.lineTo(3.5, 19)
        path.closeSubpath()
        p.drawPath(path)
    elif name == "plus":
        p.drawLine(QPointF(12, 5), QPointF(12, 19))
        p.drawLine(QPointF(5, 12), QPointF(19, 12))
    elif name == "refresh":
        path = QPainterPath()
        path.arcMoveTo(QRectF(4, 4, 16, 16), 40)
        path.arcTo(QRectF(4, 4, 16, 16), 40, 290)
        p.drawPath(path)
        p.drawLine(QPointF(17.6, 3.6), QPointF(18.6, 8.6))
        p.drawLine(QPointF(18.6, 8.6), QPointF(13.8, 8))
    elif name == "trash":
        p.drawLine(QPointF(4.5, 7), QPointF(19.5, 7))
        p.drawLine(QPointF(9, 7), QPointF(9.8, 4.5))
        p.drawLine(QPointF(9.8, 4.5), QPointF(14.2, 4.5))
        p.drawLine(QPointF(14.2, 4.5), QPointF(15, 7))
        path = QPainterPath()
        path.moveTo(6.5, 7)
        path.lineTo(7.4, 20)
        path.lineTo(16.6, 20)
        path.lineTo(17.5, 7)
        p.drawPath(path)
        p.drawLine(QPointF(10.3, 10), QPointF(10.6, 17))
        p.drawLine(QPointF(13.7, 10), QPointF(13.4, 17))
    elif name == "check":
        path = QPainterPath()
        path.moveTo(5, 12.5)
        path.lineTo(10, 17.5)
        path.lineTo(19.5, 6.5)
        p.drawPath(path)
    elif name == "close":
        p.drawLine(QPointF(6, 6), QPointF(18, 18))
        p.drawLine(QPointF(18, 6), QPointF(6, 18))
    elif name == "external":
        p.drawRoundedRect(QRectF(5, 7, 12, 12), 2, 2)
        p.drawLine(QPointF(12.5, 11.5), QPointF(20, 4))
        p.drawLine(QPointF(14.5, 4), QPointF(20, 4))
        p.drawLine(QPointF(20, 4), QPointF(20, 9.5))
    elif name == "play":
        path = QPainterPath()
        path.moveTo(8, 5.5)
        path.lineTo(18.5, 12)
        path.lineTo(8, 18.5)
        path.closeSubpath()
        p.drawPath(path)
    elif name == "pause":
        p.drawLine(QPointF(9, 5.5), QPointF(9, 18.5))
        p.drawLine(QPointF(15, 5.5), QPointF(15, 18.5))
    elif name == "stop":
        path = QPainterPath()
        path.addRoundedRect(QRectF(6.5, 6.5, 11, 11), 2, 2)
        p.drawPath(path)
    elif name == "volume":
        path = QPainterPath()
        path.moveTo(4, 10)
        path.lineTo(8, 10)
        path.lineTo(12.5, 6)
        path.lineTo(12.5, 18)
        path.lineTo(8, 14)
        path.lineTo(4, 14)
        path.closeSubpath()
        p.drawPath(path)
        p.drawArc(QRectF(11, 8, 7, 8), -60 * 16, 120 * 16)
        p.drawArc(QRectF(11, 5.5, 11, 13), -55 * 16, 110 * 16)
    elif name == "file":
        path = QPainterPath()
        path.moveTo(6, 3.5)
        path.lineTo(14, 3.5)
        path.lineTo(19, 8.5)
        path.lineTo(19, 20.5)
        path.lineTo(6, 20.5)
        path.closeSubpath()
        p.drawPath(path)
        p.drawLine(QPointF(14, 3.5), QPointF(14, 8.5))
        p.drawLine(QPointF(14, 8.5), QPointF(19, 8.5))
    elif name == "spark":
        path = QPainterPath()
        path.moveTo(12, 3)
        path.lineTo(14.2, 9.8)
        path.lineTo(21, 12)
        path.lineTo(14.2, 14.2)
        path.lineTo(12, 21)
        path.lineTo(9.8, 14.2)
        path.lineTo(3, 12)
        path.lineTo(9.8, 9.8)
        path.closeSubpath()
        p.drawPath(path)
    elif name == "info":
        p.drawEllipse(QRectF(4, 4, 16, 16))
        p.drawLine(QPointF(12, 10.5), QPointF(12, 17))
        p.drawPoint(QPointF(12, 7.4))
    elif name == "chevron-down":
        path = QPainterPath()
        path.moveTo(6, 9.5)
        path.lineTo(12, 15.5)
        path.lineTo(18, 9.5)
        p.drawPath(path)
    else:
        p.drawEllipse(QRectF(4, 4, 16, 16))


def icon(name: str, color: str, size: int = 20, active_color: str | None = None) -> QIcon:
    result = QIcon()
    for pixmap_size in (16, 20, 24, 32, 40):
        for mode, paint_color in (
            (QIcon.Mode.Normal, color),
            (QIcon.Mode.Active, active_color or color),
            (QIcon.Mode.Selected, active_color or color),
        ):
            pixmap = QPixmap(pixmap_size, pixmap_size)
            pixmap.fill(Qt.GlobalColor.transparent)
            painter = QPainter(pixmap)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            scale = pixmap_size / 24.0
            painter.scale(scale, scale)
            _draw(name, painter, QColor(paint_color))
            painter.end()
            result.addPixmap(pixmap, mode)
    return result
