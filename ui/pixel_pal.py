"""Ultra-sharp 4K vector-rendered Fluid Sound Glyph & Live Activity Companion."""

from __future__ import annotations

import math
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QLinearGradient,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)
from PySide6.QtWidgets import QWidget

from ui.theme import PALETTE


class PixelPalWidget(QWidget):
    """Ultra-sharp 4K animated fluid sound orb & dynamic activity glyph."""

    clicked = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._mode = "idle"  # idle, music, sleep, love
        self._phase = 0.0
        self._love_timer = 0
        self.setFixedSize(24, 20)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        self._timer = QTimer(self)
        self._timer.setInterval(28)  # ~35 FPS fluid vector motion
        self._timer.timeout.connect(self._tick)
        self._timer.start()

    def set_music_mode(self, active: bool) -> None:
        if self._mode != "love":
            self._mode = "music" if active else "idle"
            self.update()

    def set_sleep_mode(self, active: bool) -> None:
        if self._mode != "love" and self._mode != "music":
            self._mode = "sleep" if active else "idle"
            self.update()

    def _tick(self) -> None:
        step = 0.16 if self._mode == "music" else 0.06
        self._phase = (self._phase + step) % math.tau

        if self._mode == "love":
            self._love_timer -= 1
            if self._love_timer <= 0:
                self._mode = "idle"
        self.update()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._mode = "love"
            self._love_timer = 45
            self.clicked.emit()
            self.update()
        super().mousePressEvent(event)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

        cx = self.width() / 2.0
        cy = self.height() / 2.0

        if self._mode == "music":
            # 4K Animated Fluid Audio Orb with floating soundwave aura
            bob = 1.6 * math.sin(self._phase * 1.8)
            orb_cy = cy + bob

            # Concentric glowing aura
            halo_r = 8.5 + 1.8 * abs(math.sin(self._phase))
            halo_grad = QRadialGradient(QPointF(cx, orb_cy), halo_r)
            halo_grad.setColorAt(0.0, QColor(56, 189, 248, 120))
            halo_grad.setColorAt(0.6, QColor(217, 70, 239, 45))
            halo_grad.setColorAt(1.0, QColor(0, 0, 0, 0))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(halo_grad)
            painter.drawEllipse(QPointF(cx, orb_cy), halo_r, halo_r)

            # Core liquid sound sphere
            core_r = 5.2 + 0.8 * math.sin(self._phase * 2.2)
            core_grad = QRadialGradient(QPointF(cx - 1.5, orb_cy - 1.5), core_r * 1.3)
            core_grad.setColorAt(0.0, QColor(255, 255, 255, 250))
            core_grad.setColorAt(0.5, QColor(56, 189, 248, 240))
            core_grad.setColorAt(1.0, QColor(14, 116, 144, 230))
            painter.setBrush(core_grad)
            painter.drawEllipse(QPointF(cx, orb_cy), core_r, core_r)

            # Curved mini headphone band (4K vector bezier)
            hp_pen = QPen(QColor(224, 242, 254), 1.3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            painter.setPen(hp_pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            band = QPainterPath()
            band.arcMoveTo(QRectF(cx - 6.5, orb_cy - 6.5, 13, 13), 15)
            band.arcTo(QRectF(cx - 6.5, orb_cy - 6.5, 13, 13), 15, 150)
            painter.drawPath(band)

            # Headphone ear cups
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(56, 189, 248))
            painter.drawRoundedRect(QRectF(cx - 7.5, orb_cy - 2.5, 2.2, 4.8), 1.0, 1.0)
            painter.drawRoundedRect(QRectF(cx + 5.3, orb_cy - 2.5, 2.2, 4.8), 1.0, 1.0)

        elif self._mode == "love":
            # Vector blooming heart burst
            scale = 1.0 + 0.18 * math.sin(self._phase * 2.5)
            heart_path = QPainterPath()
            heart_path.moveTo(cx, cy + 4.5 * scale)
            heart_path.cubicTo(cx - 6.0 * scale, cy - 0.5 * scale, cx - 6.0 * scale, cy - 5.5 * scale, cx, cy - 3.0 * scale)
            heart_path.cubicTo(cx + 6.0 * scale, cy - 5.5 * scale, cx + 6.0 * scale, cy - 0.5 * scale, cx, cy + 4.5 * scale)

            h_grad = QLinearGradient(cx, cy - 5, cx, cy + 5)
            h_grad.setColorAt(0.0, QColor(244, 63, 94))
            h_grad.setColorAt(1.0, QColor(217, 70, 239))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(h_grad)
            painter.drawPath(heart_path)

        else:
            # Idle / Sleep: Sleek floating Apple Dynamic Island orb
            pulse = 0.5 + 0.5 * math.sin(self._phase)
            r = 4.2 + 0.6 * pulse
            grad = QRadialGradient(QPointF(cx - 1, cy - 1), r * 1.4)
            grad.setColorAt(0.0, QColor(255, 255, 255, 220))
            grad.setColorAt(0.6, QColor(148, 163, 184, 180))
            grad.setColorAt(1.0, QColor(51, 65, 85, 120))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(grad)
            painter.drawEllipse(QPointF(cx, cy), r, r)

        painter.end()

    def cleanup(self) -> None:
        self._timer.stop()
