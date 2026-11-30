"""Live animated audio equalizer bars widget for iOS-style Dynamic Island."""

from __future__ import annotations

import math
from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QWidget


class EqualizerBarsWidget(QWidget):
    """Renders 3-4 organic bouncing equalizer bars like Apple Music / iOS Dynamic Island."""

    def __init__(
        self,
        bar_count: int = 4,
        bar_width: float = 3.0,
        spacing: float = 2.5,
        max_height: float = 14.0,
        color: str = "#8FB8FF",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._bar_count = max(2, bar_count)
        self._bar_width = float(bar_width)
        self._spacing = float(spacing)
        self._max_h = float(max_height)
        self._color = QColor(color)

        self._is_playing = False
        self._phase = 0.0
        self._current_heights = [3.0] * self._bar_count

        # 30 FPS lightweight animation timer
        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._step_animation)

        total_w = int(math.ceil(self._bar_count * self._bar_width + (self._bar_count - 1) * self._spacing))
        total_h = int(math.ceil(self._max_h))
        self.setFixedSize(QSize(max(16, total_w), max(16, total_h)))

    def set_color(self, color: str | QColor) -> None:
        self._color = QColor(color)
        self.update()

    def set_playing(self, is_playing: bool) -> None:
        if self._is_playing == is_playing:
            return
        self._is_playing = is_playing
        if is_playing:
            if not self._timer.isActive():
                self._timer.start()
        else:
            # Let it settle smoothly on next few ticks, then stop
            if not self._timer.isActive():
                self._timer.start()

    def _step_animation(self) -> None:
        if self._is_playing:
            self._phase += 0.18
            # Tuned varied frequencies for dynamic, non-robotic bounce
            freqs = [2.6, 3.8, 1.9, 4.2, 3.1]
            offsets = [0.0, 1.4, 2.7, 0.9, 2.1]
            for i in range(self._bar_count):
                f = freqs[i % len(freqs)]
                o = offsets[i % len(offsets)]
                wave = 0.5 + 0.5 * math.sin(self._phase * f + o)
                # Height between 3px and max_h
                target_h = 3.0 + wave * (self._max_h - 3.0)
                # Smooth interpolation (lerp)
                self._current_heights[i] += (target_h - self._current_heights[i]) * 0.45
            self.update()
        else:
            # Settle down to minimal resting dot (2.5px)
            settled = True
            for i in range(self._bar_count):
                if self._current_heights[i] > 2.8:
                    self._current_heights[i] += (2.5 - self._current_heights[i]) * 0.35
                    settled = False
                else:
                    self._current_heights[i] = 2.5
            self.update()
            if settled:
                self._timer.stop()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(self._color)

        w = self.width()
        h = self.height()
        total_bars_w = self._bar_count * self._bar_width + (self._bar_count - 1) * self._spacing
        start_x = (w - total_bars_w) / 2.0

        for i in range(self._bar_count):
            bh = max(2.5, min(self._max_h, self._current_heights[i]))
            bx = start_x + i * (self._bar_width + self._spacing)
            by = (h - bh) / 2.0  # Centered vertically
            radius = self._bar_width / 2.0
            painter.drawRoundedRect(QRectF(bx, by, self._bar_width, bh), radius, radius)

        painter.end()
