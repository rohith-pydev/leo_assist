"""Windows 11 Fluent System Vector Icons drawn with QPainter for 4K glass HUD UI."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)


def render_icon_pixmap(
    name: str,
    size: int = 18,
    color: str = "#E8ECF4",
    dpr: float = 3.0,
) -> QPixmap:
    """Render a crisp Windows 11 Fluent vector icon with 4K high-DPI rasterization."""
    from PySide6.QtGui import QGuiApplication
    screen = QGuiApplication.primaryScreen()
    actual_dpr = max(dpr, float(screen.devicePixelRatio() * 2.0) if screen else 3.0)

    px_size = max(1, int(round(size * actual_dpr)))
    pixmap = QPixmap(px_size, px_size)
    pixmap.setDevicePixelRatio(actual_dpr)
    pixmap.fill(Qt.GlobalColor.transparent)

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

    qc = QColor(color)
    stroke_w = max(1.4, size * 0.088)
    pen = QPen(qc, stroke_w, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)

    s = float(size)

    if name == "play":
        # Windows 11 Fluent Play: Softly rounded solid triangle
        path = QPainterPath()
        path.moveTo(s * 0.32, s * 0.22)
        path.lineTo(s * 0.76, s * 0.50)
        path.lineTo(s * 0.32, s * 0.78)
        path.closeSubpath()
        painter.setBrush(qc)
        painter.setPen(QPen(qc, stroke_w * 0.75, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        painter.drawPath(path)

    elif name == "pause":
        # Windows 11 Fluent Pause: Two rounded vertical capsules
        bar_w = s * 0.16
        bar_h = s * 0.56
        y = s * 0.22
        r = bar_w / 2.0
        painter.setBrush(qc)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(QRectF(s * 0.26, y, bar_w, bar_h), r, r)
        painter.drawRoundedRect(QRectF(s * 0.58, y, bar_w, bar_h), r, r)

    elif name == "next":
        # Windows 11 Fluent Next: Solid triangle + stop bar
        path = QPainterPath()
        path.moveTo(s * 0.24, s * 0.25)
        path.lineTo(s * 0.62, s * 0.50)
        path.lineTo(s * 0.24, s * 0.75)
        path.closeSubpath()
        painter.setBrush(qc)
        painter.setPen(QPen(qc, stroke_w * 0.7, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        painter.drawPath(path)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(QRectF(s * 0.69, s * 0.25, s * 0.11, s * 0.50), s * 0.055, s * 0.055)

    elif name == "prev":
        # Windows 11 Fluent Prev: Stop bar + solid triangle
        path = QPainterPath()
        path.moveTo(s * 0.76, s * 0.25)
        path.lineTo(s * 0.38, s * 0.50)
        path.lineTo(s * 0.76, s * 0.75)
        path.closeSubpath()
        painter.setBrush(qc)
        painter.setPen(QPen(qc, stroke_w * 0.7, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        painter.drawPath(path)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(QRectF(s * 0.20, s * 0.25, s * 0.11, s * 0.50), s * 0.055, s * 0.055)

    elif name == "volume":
        # Windows 11 Fluent Speaker Horn + 2 concentric sound arcs
        path = QPainterPath()
        path.moveTo(s * 0.16, s * 0.38)
        path.lineTo(s * 0.32, s * 0.38)
        path.lineTo(s * 0.50, s * 0.22)
        path.lineTo(s * 0.50, s * 0.78)
        path.lineTo(s * 0.32, s * 0.62)
        path.lineTo(s * 0.16, s * 0.62)
        path.closeSubpath()
        painter.setBrush(qc)
        painter.setPen(QPen(qc, stroke_w * 0.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        painter.drawPath(path)

        # Concentric sound arcs
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(pen)
        painter.drawArc(QRectF(s * 0.44, s * 0.35, s * 0.24, s * 0.30), -50 * 16, 100 * 16)
        painter.drawArc(QRectF(s * 0.48, s * 0.24, s * 0.34, s * 0.52), -50 * 16, 100 * 16)

    elif name == "volume_muted":
        # Windows 11 Fluent Speaker Horn + clean diagonal strike slash
        path = QPainterPath()
        path.moveTo(s * 0.16, s * 0.38)
        path.lineTo(s * 0.32, s * 0.38)
        path.lineTo(s * 0.50, s * 0.22)
        path.lineTo(s * 0.50, s * 0.78)
        path.lineTo(s * 0.32, s * 0.62)
        path.lineTo(s * 0.16, s * 0.62)
        path.closeSubpath()
        painter.setBrush(qc)
        painter.setPen(QPen(qc, stroke_w * 0.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        painter.drawPath(path)

        # Clean diagonal slash through right area
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(pen)
        painter.drawLine(QPointF(s * 0.64, s * 0.36), QPointF(s * 0.84, s * 0.64))
        painter.drawLine(QPointF(s * 0.84, s * 0.36), QPointF(s * 0.64, s * 0.64))

    elif name == "bell":
        # Windows 11 Fluent Bell: Dome, flared skirt, clapper
        bell = QPainterPath()
        bell.moveTo(s * 0.50, s * 0.16)
        bell.cubicTo(s * 0.36, s * 0.16, s * 0.26, s * 0.28, s * 0.26, s * 0.45)
        bell.lineTo(s * 0.22, s * 0.66)
        bell.lineTo(s * 0.78, s * 0.66)
        bell.lineTo(s * 0.74, s * 0.45)
        bell.cubicTo(s * 0.74, s * 0.28, s * 0.64, s * 0.16, s * 0.50, s * 0.16)
        painter.drawPath(bell)
        # Horizontal rim line
        painter.drawLine(QPointF(s * 0.18, s * 0.66), QPointF(s * 0.82, s * 0.66))
        # Clapper
        painter.setBrush(qc)
        painter.drawEllipse(QRectF(s * 0.43, s * 0.72, s * 0.14, s * 0.14))

    elif name == "mic":
        # Windows 11 Fluent Microphone
        # Capsule body
        painter.setBrush(qc)
        painter.drawRoundedRect(QRectF(s * 0.36, s * 0.14, s * 0.28, s * 0.46), s * 0.14, s * 0.14)
        # Cradle arc
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawArc(QRectF(s * 0.25, s * 0.28, s * 0.50, s * 0.44), 195 * 16, 150 * 16)
        # Stem and base
        painter.drawLine(QPointF(s * 0.50, s * 0.72), QPointF(s * 0.50, s * 0.86))
        painter.drawLine(QPointF(s * 0.34, s * 0.86), QPointF(s * 0.66, s * 0.86))

    elif name == "camera":
        # Windows 11 Fluent Camera
        painter.drawRoundedRect(QRectF(s * 0.16, s * 0.30, s * 0.68, s * 0.48), s * 0.12, s * 0.12)
        painter.drawEllipse(QRectF(s * 0.36, s * 0.41, s * 0.28, s * 0.28))
        painter.drawRoundedRect(QRectF(s * 0.36, s * 0.20, s * 0.28, s * 0.12), s * 0.05, s * 0.05)

    elif name == "phone":
        # Windows 11 Fluent Phone Call Handset
        path = QPainterPath()
        path.moveTo(s * 0.30, s * 0.36)
        path.cubicTo(s * 0.30, s * 0.26, s * 0.42, s * 0.26, s * 0.46, s * 0.34)
        path.lineTo(s * 0.50, s * 0.42)
        path.cubicTo(s * 0.52, s * 0.46, s * 0.50, s * 0.50, s * 0.46, s * 0.54)
        path.lineTo(s * 0.52, s * 0.60)
        path.cubicTo(s * 0.56, s * 0.56, s * 0.60, s * 0.54, s * 0.64, s * 0.56)
        path.lineTo(s * 0.72, s * 0.60)
        path.cubicTo(s * 0.80, s * 0.64, s * 0.80, s * 0.76, s * 0.72, s * 0.78)
        path.cubicTo(s * 0.34, s * 0.78, s * 0.30, s * 0.42, s * 0.30, s * 0.36)
        path.closeSubpath()
        painter.setBrush(qc)
        painter.drawPath(path)

    elif name == "phone_hangup":
        # Windows 11 Fluent Decline / Hangup Phone Handset
        path = QPainterPath()
        path.moveTo(s * 0.20, s * 0.56)
        path.cubicTo(s * 0.32, s * 0.36, s * 0.68, s * 0.36, s * 0.80, s * 0.56)
        path.lineTo(s * 0.72, s * 0.64)
        path.lineTo(s * 0.58, s * 0.54)
        path.lineTo(s * 0.42, s * 0.54)
        path.lineTo(s * 0.28, s * 0.64)
        path.closeSubpath()
        painter.setBrush(qc)
        painter.drawPath(path)

    elif name == "battery":
        # Windows 11 Fluent Battery
        painter.drawRoundedRect(QRectF(s * 0.12, s * 0.28, s * 0.66, s * 0.44), s * 0.08, s * 0.08)
        painter.setBrush(qc)
        painter.drawRoundedRect(QRectF(s * 0.80, s * 0.40, s * 0.08, s * 0.20), s * 0.03, s * 0.03)

    elif name in ("close", "cross"):
        painter.drawLine(QPointF(s * 0.26, s * 0.26), QPointF(s * 0.74, s * 0.74))
        painter.drawLine(QPointF(s * 0.74, s * 0.26), QPointF(s * 0.26, s * 0.74))

    elif name == "check":
        path = QPainterPath()
        path.moveTo(s * 0.22, s * 0.52)
        path.lineTo(s * 0.42, s * 0.74)
        path.lineTo(s * 0.78, s * 0.28)
        painter.drawPath(path)

    elif name == "cpu":
        painter.drawRoundedRect(QRectF(s * 0.26, s * 0.26, s * 0.48, s * 0.48), s * 0.08, s * 0.08)
        for p in [0.36, 0.50, 0.64]:
            painter.drawLine(QPointF(s * p, s * 0.14), QPointF(s * p, s * 0.26))
            painter.drawLine(QPointF(s * p, s * 0.74), QPointF(s * p, s * 0.86))
            painter.drawLine(QPointF(s * 0.14, s * p), QPointF(s * 0.26, s * p))
            painter.drawLine(QPointF(s * 0.74, s * p), QPointF(s * 0.86, s * p))

    elif name in ("bolt", "charging", "lightning"):
        # Windows 11 Fluent Lightning Bolt
        path = QPainterPath()
        path.moveTo(s * 0.54, s * 0.14)
        path.lineTo(s * 0.28, s * 0.52)
        path.lineTo(s * 0.48, s * 0.52)
        path.lineTo(s * 0.42, s * 0.86)
        path.lineTo(s * 0.74, s * 0.46)
        path.lineTo(s * 0.54, s * 0.46)
        path.closeSubpath()
        painter.setBrush(qc)
        painter.drawPath(path)

    elif name in ("droplet", "water"):
        # Fluent Water Teardrop
        path = QPainterPath()
        path.moveTo(s * 0.50, s * 0.16)
        path.cubicTo(s * 0.34, s * 0.38, s * 0.22, s * 0.56, s * 0.22, s * 0.68)
        path.cubicTo(s * 0.22, s * 0.84, s * 0.34, s * 0.86, s * 0.50, s * 0.86)
        path.cubicTo(s * 0.66, s * 0.86, s * 0.78, s * 0.84, s * 0.78, s * 0.68)
        path.cubicTo(s * 0.78, s * 0.56, s * 0.66, s * 0.38, s * 0.50, s * 0.16)
        path.closeSubpath()
        painter.setBrush(qc)
        painter.drawPath(path)

    elif name in ("heart", "health"):
        # Fluent Heart Icon
        path = QPainterPath()
        path.moveTo(s * 0.50, s * 0.32)
        path.cubicTo(s * 0.46, s * 0.18, s * 0.22, s * 0.18, s * 0.22, s * 0.42)
        path.cubicTo(s * 0.22, s * 0.60, s * 0.42, s * 0.74, s * 0.50, s * 0.84)
        path.cubicTo(s * 0.58, s * 0.74, s * 0.78, s * 0.60, s * 0.78, s * 0.42)
        path.cubicTo(s * 0.78, s * 0.18, s * 0.54, s * 0.18, s * 0.50, s * 0.32)
        path.closeSubpath()
        painter.setBrush(qc)
        painter.drawPath(path)

    elif name in ("eye", "vision"):
        # Fluent Eye Icon
        path = QPainterPath()
        path.moveTo(s * 0.14, s * 0.50)
        path.cubicTo(s * 0.26, s * 0.26, s * 0.74, s * 0.26, s * 0.86, s * 0.50)
        path.cubicTo(s * 0.74, s * 0.74, s * 0.26, s * 0.74, s * 0.14, s * 0.50)
        painter.drawPath(path)
        painter.setBrush(qc)
        painter.drawEllipse(QRectF(s * 0.40, s * 0.40, s * 0.20, s * 0.20))

    else:
        m = s * 0.18
        painter.drawEllipse(QRectF(m, m, s - 2 * m, s - 2 * m))

    painter.end()
    return pixmap


def create_tray_icon() -> QIcon:
    """Create a sleek dark-glass Dynamic Island pill icon for the Windows tray."""
    size = 64
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

    grad = QLinearGradient(0, 16, 0, 48)
    grad.setColorAt(0.0, QColor(34, 39, 52, 245))
    grad.setColorAt(1.0, QColor(14, 16, 22, 250))

    painter.setBrush(grad)
    painter.setPen(QPen(QColor(255, 255, 255, 110), 2.2))
    painter.drawRoundedRect(QRectF(4, 18, 56, 28), 14, 14)

    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor("#8FB8FF"))
    painter.drawEllipse(QRectF(15, 27, 10, 10))

    painter.setBrush(QColor(255, 255, 255, 175))
    painter.drawRoundedRect(QRectF(31, 29, 18, 6), 3, 3)

    painter.end()
    return QIcon(pixmap)
