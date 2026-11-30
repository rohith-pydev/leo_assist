"""Custom 60 FPS QPainter micro-widgets matching the reference Dynamic Island showcase."""

from __future__ import annotations

import math
from datetime import datetime

from PySide6.QtCore import (
    Property,
    QPointF,
    QPropertyAnimation,
    QRectF,
    QSize,
    Qt,
    QTimer,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QLinearGradient,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PySide6.QtWidgets import QWidget

from animations.curves import create_spring_easing_curve
from assets.icons import render_icon_pixmap
from ui.theme import PALETTE


class AnimatedArcGauge(QWidget):
    """Smoothly animated circular arc ring with icon and bottom label (Row 1 Col 2 style)."""

    def __init__(
        self,
        label: str,
        icon_name: str,
        accent_hex: str,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._label = label
        self._icon_name = icon_name
        self._accent = QColor(accent_hex)
        self._value: float = 0.0  # 0.0 .. 1.0
        self._anim: QPropertyAnimation | None = None
        self.setFixedSize(68, 76)

    def _get_val(self) -> float:
        return self._value

    def _set_val(self, v: float) -> None:
        self._value = max(0.0, min(1.0, float(v)))
        self.update()

    gaugeValue = Property(float, _get_val, _set_val)

    def set_gauge(self, fraction: float, label: str, accent_hex: str | None = None) -> None:
        self._label = label
        if accent_hex:
            self._accent = QColor(accent_hex)
        target = max(0.0, min(1.0, float(fraction)))
        if self._anim is not None:
            self._anim.stop()
        anim = QPropertyAnimation(self, b"gaugeValue", self)
        anim.setDuration(420)
        anim.setStartValue(self._value)
        anim.setEndValue(target)
        anim.setEasingCurve(create_spring_easing_curve())
        self._anim = anim
        anim.start()
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        ring_rect = QRectF(10, 6, 48, 48)
        start_deg = 225  # 270-degree open bottom arc (exact reference style)
        span_total = -270

        # Track
        track_pen = QPen(
            QColor(self._accent.red(), self._accent.green(), self._accent.blue(), 52),
            5.2,
            Qt.PenStyle.SolidLine,
            Qt.PenCapStyle.RoundCap,
        )
        painter.setPen(track_pen)
        painter.drawArc(ring_rect, start_deg * 16, span_total * 16)

        # Progress arc
        if self._value > 0.01:
            prog_pen = QPen(
                self._accent,
                5.2,
                Qt.PenStyle.SolidLine,
                Qt.PenCapStyle.RoundCap,
            )
            painter.setPen(prog_pen)
            painter.drawArc(ring_rect, start_deg * 16, int(span_total * self._value * 16))

        # Centered vector icon
        pix = render_icon_pixmap(self._icon_name, 18, self._accent.name())
        painter.drawPixmap(int(ring_rect.center().x() - 9), int(ring_rect.center().y() - 9), pix)

        # Crisp bottom value label
        font = QFont(PALETTE.font_family_name, 9, QFont.Weight.DemiBold)
        font.setStyleStrategy(QFont.StyleStrategy.PreferAntialias)
        painter.setFont(font)
        painter.setPen(self._accent)
        painter.drawText(QRectF(0, 55, self.width(), 18), Qt.AlignmentFlag.AlignCenter, self._label)
        painter.end()


class AnimatedWaveformWidget(QWidget):
    """Live audio waveform bars (Row 4 Col 1 top-right style)."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._active = False
        self._phase = 0.0
        self._color = QColor(PALETTE.accent_ice)
        self.setFixedSize(44, 22)

        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._tick)

    def set_active(self, active: bool, color_hex: str | None = None) -> None:
        self._active = active
        if color_hex:
            self._color = QColor(color_hex)
        if active and not self._timer.isActive():
            self._timer.start()
        elif not active and self._timer.isActive():
            self._timer.stop()
            self.update()

    def _tick(self) -> None:
        self._phase = (self._phase + 0.14) % math.tau
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(Qt.PenStyle.NoPen)

        bars = 7
        bar_w = 2.6
        gap = 3.2
        total_w = bars * bar_w + (bars - 1) * gap
        start_x = (self.width() - total_w) / 2.0
        cy = self.height() / 2.0

        for i in range(bars):
            envelope = 1.0 - abs(i - 3) / 4.2
            if self._active:
                wave = 0.35 + 0.65 * abs(math.sin(self._phase + i * 0.72))
                h = max(4.0, self.height() * 0.85 * envelope * wave)
                alpha = 235
            else:
                h = max(3.5, self.height() * 0.38 * envelope)
                alpha = 110
            painter.setBrush(QColor(self._color.red(), self._color.green(), self._color.blue(), alpha))
            x = start_x + i * (bar_w + gap)
            painter.drawRoundedRect(QRectF(x, cy - h / 2.0, bar_w, h), 1.3, 1.3)
        painter.end()

    def cleanup(self) -> None:
        self._timer.stop()


class GlowingLeoOrbCarousel(QWidget):
    """Glowing central LEO orb with concentric halos & depth spheres (Row 3 Col 2 style)."""

    clicked = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._phase = 0.0
        self._active = False
        self._orb_color = QColor(PALETTE.accent_amber)
        self.setFixedHeight(74)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._tick)
        self._timer.start()

    def set_state(self, active: bool, color_hex: str) -> None:
        self._active = active
        self._orb_color = QColor(color_hex)
        self.update()

    def _tick(self) -> None:
        if not self.isVisible():
            return
        step = 0.045 if self._active else 0.015
        self._phase = (self._phase + step) % math.tau
        self.update()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(Qt.PenStyle.NoPen)

        cx = self.width() / 2.0
        cy = self.height() / 2.0
        pulse = 1.0 + (0.09 if self._active else 0.03) * math.sin(self._phase)

        # Flanking subtle depth spheres (exact Row 3 Col 2 visual rhythm)
        for offset, scale, alpha in ((-116, 0.56, 36), (-76, 0.68, 52), (-40, 0.78, 72),
                                     (40, 0.78, 72), (76, 0.68, 52), (116, 0.56, 36)):
            r = 16.0 * scale
            sx = cx + offset
            sy = cy + abs(offset) * 0.06
            grad = QRadialGradient(QPointF(sx - r * 0.25, sy - r * 0.25), r * 1.4)
            grad.setColorAt(0.0, QColor(self._orb_color.red(), self._orb_color.green(), self._orb_color.blue(), alpha + 25))
            grad.setColorAt(1.0, QColor(40, 28, 22, alpha))
            painter.setBrush(grad)
            painter.drawEllipse(QPointF(sx, sy), r, r)

        # Outer concentric halo ring
        halo_r = 34.0 * pulse
        halo_grad = QRadialGradient(QPointF(cx, cy), halo_r)
        halo_grad.setColorAt(0.0, QColor(self._orb_color.red(), self._orb_color.green(), self._orb_color.blue(), 110))
        halo_grad.setColorAt(0.65, QColor(self._orb_color.red(), self._orb_color.green(), self._orb_color.blue(), 38))
        halo_grad.setColorAt(1.0, QColor(self._orb_color.red(), self._orb_color.green(), self._orb_color.blue(), 0))
        painter.setBrush(halo_grad)
        painter.drawEllipse(QPointF(cx, cy), halo_r, halo_r)

        # Core glowing orb
        core_r = 19.5 * pulse
        core_grad = QRadialGradient(QPointF(cx - 5, cy - 5), core_r * 1.35)
        core_grad.setColorAt(0.0, QColor(255, 248, 220, 255))
        core_grad.setColorAt(0.55, self._orb_color)
        core_grad.setColorAt(1.0, self._orb_color.darker(145))
        painter.setBrush(core_grad)
        painter.drawEllipse(QPointF(cx, cy), core_r, core_r)
        painter.end()

    def cleanup(self) -> None:
        self._timer.stop()


class SpectrumBarWidget(QWidget):
    """Vibrant rounded vertical capsule bar chart (Row 4 Col 2 UV High style)."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._values: list[float] = [0.22] * 18
        self._active = False
        self.setFixedHeight(64)

    def set_bars(self, values: list[float], active: bool = True) -> None:
        self._values = [max(0.12, min(1.0, float(v))) for v in values[:18]]
        while len(self._values) < 18:
            self._values.append(0.16)
        self._active = active
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(Qt.PenStyle.NoPen)

        n = len(self._values)
        gap = 4.5
        bar_w = max(5.0, (self.width() - (n - 1) * gap) / n)
        max_h = self.height() - 6.0

        # Smooth emerald -> amber -> crimson -> purple gradient palette (exact Row 4 Col 2)
        for i, v in enumerate(self._values):
            x = i * (bar_w + gap)
            # Background track capsule
            painter.setBrush(QColor(255, 255, 255, 16))
            painter.drawRoundedRect(QRectF(x, 3.0, bar_w, max_h), bar_w / 2.0, bar_w / 2.0)

            # Colored active bar
            h = max(bar_w, max_h * v)
            y = self.height() - 3.0 - h
            if v < 0.35:
                col = QColor(PALETTE.accent_green)
            elif v < 0.58:
                col = QColor(PALETTE.accent_amber)
            elif v < 0.78:
                col = QColor(PALETTE.accent_crimson)
            else:
                col = QColor(PALETTE.accent_purple)
            if not self._active:
                col.setAlpha(135)
            painter.setBrush(col)
            painter.drawRoundedRect(QRectF(x, y, bar_w, h), bar_w / 2.0, bar_w / 2.0)
        painter.end()


class PillSliderWidget(QWidget):
    """Bold horizontal blue pill progress/volume slider (Row 4 Col 3 Delicate Cycle style)."""

    value_changed = Signal(int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._value = 50
        self._enabled = True
        self._dragging = False
        self.setFixedHeight(34)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def set_value(self, level: int, enabled: bool = True) -> None:
        self._enabled = enabled
        if not self._dragging:
            self._value = max(0, min(100, int(level)))
            self.update()

    def _update_from_x(self, x: float) -> None:
        if not self._enabled or self.width() <= 0:
            return
        pct = max(0, min(100, int(round((x / self.width()) * 100))))
        if pct != self._value:
            self._value = pct
            self.update()
            self.value_changed.emit(pct)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._enabled:
            self._dragging = True
            self._update_from_x(event.position().x())
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._dragging:
            self._update_from_x(event.position().x())
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        self._dragging = False
        super().mouseReleaseEvent(event)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        r = self.height() / 2.0
        rect = QRectF(0, 0, self.width(), self.height())

        # 1. Liquid glass dark translucent groove
        groove_grad = QLinearGradient(0, 0, 0, self.height())
        groove_grad.setColorAt(0.0, QColor(255, 255, 255, 24))
        groove_grad.setColorAt(1.0, QColor(255, 255, 255, 8))
        painter.setPen(QPen(QColor(255, 255, 255, 36), 1.0))
        painter.setBrush(groove_grad)
        painter.drawRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), r - 0.5, r - 0.5)

        # 2. Glowing Liquid Active Fill
        fill_w = max(self.height(), self.width() * (self._value / 100.0)) if self._value > 0 else 0
        if fill_w > 0 and self._enabled:
            fill_rect = QRectF(0, 0, min(self.width(), fill_w), self.height())
            fill_grad = QLinearGradient(0, 0, fill_rect.width(), self.height())
            fill_grad.setColorAt(0.0, QColor(56, 189, 248, 220))   # Liquid cyan
            fill_grad.setColorAt(0.5, QColor(99, 102, 241, 230))   # Indigo wave
            fill_grad.setColorAt(1.0, QColor(59, 130, 246, 245))   # Ocean blue

            painter.setPen(QPen(QColor(255, 255, 255, 95), 1.0))
            painter.setBrush(fill_grad)
            painter.drawRoundedRect(fill_rect.adjusted(0.5, 0.5, -0.5, -0.5), r - 0.5, r - 0.5)

            # Glass specular top reflection
            sheen_rect = QRectF(r / 2.0, 1.5, max(0.0, fill_rect.width() - r), self.height() * 0.4)
            sheen_grad = QLinearGradient(0, sheen_rect.top(), 0, sheen_rect.bottom())
            sheen_grad.setColorAt(0.0, QColor(255, 255, 255, 110))
            sheen_grad.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(sheen_grad)
            painter.drawRoundedRect(sheen_rect, 3.0, 3.0)

        # 3. Clean Apple typography readout
        font = QFont(PALETTE.font_family_name, 10, QFont.Weight.DemiBold)
        font.setStyleStrategy(QFont.StyleStrategy.PreferAntialias)
        painter.setFont(font)
        text = f"Volume  {self._value}%" if self._enabled else "Audio Inactive"
        # Shadow
        painter.setPen(QColor(0, 0, 0, 110))
        painter.drawText(QRectF(15, 1, self.width() - 30, self.height()), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, text)
        painter.setPen(QColor("#FFFFFF") if self._enabled else QColor(PALETTE.text_muted))
        painter.drawText(QRectF(14, 0, self.width() - 28, self.height()), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, text)
        painter.end()


class PageIndicatorDots(QWidget):
    """Clickable carousel page dots with animated active pill stretch (Row 2 Col 2 style)."""

    page_selected = Signal(int)

    def __init__(self, count: int = 5, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._count = count
        self._active = 0
        self.setFixedHeight(14)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def set_active_index(self, index: int) -> None:
        self._active = max(0, min(self._count - 1, index))
        self.update()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            step = 14.0
            total = self._count * step
            start_x = (self.width() - total) / 2.0
            idx = int((event.position().x() - start_x) / step)
            if 0 <= idx < self._count:
                self.page_selected.emit(idx)
        super().mousePressEvent(event)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(Qt.PenStyle.NoPen)

        gap = 7.0
        dot_h = 5.0
        widths = [14.0 if i == self._active else 5.0 for i in range(self._count)]
        total_w = sum(widths) + (self._count - 1) * gap
        x = (self.width() - total_w) / 2.0
        y = (self.height() - dot_h) / 2.0

        for i, w in enumerate(widths):
            painter.setBrush(QColor(255, 255, 255, 225 if i == self._active else 72))
            painter.drawRoundedRect(QRectF(x, y, w, dot_h), 2.5, 2.5)
            x += w + gap
        painter.end()


class AlbumArtBadge(QWidget):
    """Liquid squircle album artwork badge with smooth corner clipping and specular rim."""

    def __init__(
        self,
        size: int = 54,
        corner_radius: float = 14.0,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._size = size
        self._radius = corner_radius
        self._raw_bytes: bytes | None = None
        self._pixmap: QPixmap | None = None
        self.setFixedSize(size, size)

    def set_thumbnail_bytes(self, raw: bytes | None) -> None:
        if raw == self._raw_bytes:
            return
        self._raw_bytes = raw
        if raw:
            pix = QPixmap()
            if pix.loadFromData(raw):
                dpr = max(2.0, float(self.devicePixelRatioF() if hasattr(self, "devicePixelRatioF") else 2.0))
                px_target = max(1, int(round(self._size * dpr)))
                scaled = pix.scaled(
                    px_target,
                    px_target,
                    Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                    Qt.TransformationMode.SmoothTransformation,
                )
                scaled.setDevicePixelRatio(dpr)
                self._pixmap = scaled
            else:
                self._pixmap = None
        else:
            self._pixmap = None
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        rect = QRectF(0, 0, self.width(), self.height())
        path = QPainterPath()
        path.addRoundedRect(rect, self._radius, self._radius)
        painter.setClipPath(path)

        if self._pixmap and not self._pixmap.isNull():
            target_rect = QRectF(0, 0, self.width(), self.height())
            painter.drawPixmap(target_rect, self._pixmap, QRectF(self._pixmap.rect()))
        else:
            grad = QLinearGradient(0, 0, self.width(), self.height())
            grad.setColorAt(0.0, QColor(42, 46, 58))
            grad.setColorAt(1.0, QColor(20, 22, 28))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(grad)
            painter.drawRect(rect)
            icon = render_icon_pixmap("play", int(self._size * 0.42), PALETTE.text_secondary)
            d = self._size * 0.42
            ix = (self.width() - d) / 2
            iy = (self.height() - d) / 2
            painter.drawPixmap(QRectF(ix, iy, d, d), icon, QRectF(icon.rect()))

        # Subtle specular inner glass border
        painter.setClipping(False)
        rim_pen = QPen(QColor(255, 255, 255, 38), 1.0)
        painter.setPen(rim_pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), self._radius, self._radius)
        painter.end()


class EqualizerBarsWidget(QWidget):
    """Animated rhythm equalizer bars (Row 2 Col 2 and Row 2 Col 3 style)."""

    def __init__(
        self,
        count: int = 4,
        bar_width: float = 3.0,
        height: int = 20,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._count = count
        self._bar_w = bar_width
        self._active = False
        self._phase = 0.0
        self._color = QColor(PALETTE.accent_ice)
        self.setFixedSize(int(count * (bar_width + 3.0)), height)

        self._timer = QTimer(self)
        self._timer.setInterval(28)  # ~35-40 FPS smooth
        self._timer.timeout.connect(self._tick)

    def set_active(self, active: bool, color_hex: str | None = None) -> None:
        self._active = active
        if color_hex:
            self._color = QColor(color_hex)
        if active and not self._timer.isActive():
            self._timer.start()
        elif not active and self._timer.isActive():
            self._timer.stop()
            self.update()

    def _tick(self) -> None:
        self._phase = (self._phase + 0.18) % math.tau
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(Qt.PenStyle.NoPen)

        gap = 2.5
        total_w = self._count * self._bar_w + (self._count - 1) * gap
        start_x = (self.width() - total_w) / 2.0
        h_max = self.height() - 2.0

        freqs = [1.3, 2.1, 1.7, 2.8, 1.1]
        offsets = [0.0, 1.2, 2.5, 0.7, 1.9]

        for i in range(self._count):
            x = start_x + i * (self._bar_w + gap)
            if self._active:
                f = freqs[i % len(freqs)]
                o = offsets[i % len(offsets)]
                val = 0.25 + 0.75 * abs(math.sin(self._phase * f + o))
                bar_h = max(self._bar_w, h_max * val)
            else:
                bar_h = self._bar_w
            # Center bars vertically for fluid Dynamic Island aesthetics
            y = (self.height() - bar_h) / 2.0
            painter.setBrush(self._color)
            painter.drawRoundedRect(QRectF(x, y, self._bar_w, bar_h), self._bar_w / 2.0, self._bar_w / 2.0)
        painter.end()

    def cleanup(self) -> None:
        self._timer.stop()


class ScrubberBarWidget(QWidget):
    """Apple-style interactive track scrubber with current & remaining time labels."""

    seek_requested = Signal(float)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._pos: float = 0.0
        self._dur: float = 0.0
        self._is_playing: bool = False
        self._dragging: bool = False
        self._drag_val: float = 0.0
        self.setFixedHeight(22)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def set_timeline(self, position_sec: float, duration_sec: float, is_playing: bool = False) -> None:
        if not self._dragging:
            self._pos = max(0.0, float(position_sec))
            self._dur = max(0.0, float(duration_sec))
            self._is_playing = is_playing
            self.update()

    def _format_time(self, seconds: float) -> str:
        s = int(max(0.0, seconds))
        mins = s // 60
        secs = s % 60
        return f"{mins}:{secs:02d}"

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._dur > 0:
            self._dragging = True
            self._update_seek_pos(event.position().x())
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._dragging and self._dur > 0:
            self._update_seek_pos(event.position().x())
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if self._dragging:
            self._dragging = False
            self.seek_requested.emit(self._drag_val)
        super().mouseReleaseEvent(event)

    def _update_seek_pos(self, mouse_x: float) -> None:
        track_left = 34.0
        track_right = self.width() - 38.0
        track_w = max(10.0, track_right - track_left)
        fraction = max(0.0, min(1.0, (mouse_x - track_left) / track_w))
        self._drag_val = fraction * self._dur
        self._pos = self._drag_val
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(Qt.PenStyle.NoPen)

        font = QFont(PALETTE.font_family_name, 8, QFont.Weight.Medium)
        font.setStyleStrategy(QFont.StyleStrategy.PreferAntialias)
        painter.setFont(font)
        painter.setPen(QColor(PALETTE.text_muted))

        pos_str = self._format_time(self._pos)
        rem_str = f"-{self._format_time(max(0.0, self._dur - self._pos))}" if self._dur > 0 else "--:--"

        painter.drawText(QRectF(0, 0, 32, self.height()), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, pos_str)
        painter.drawText(QRectF(self.width() - 36, 0, 36, self.height()), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, rem_str)

        track_left = 34.0
        track_right = self.width() - 38.0
        track_w = max(10.0, track_right - track_left)
        track_h = 3.5
        track_y = (self.height() - track_h) / 2.0

        painter.setBrush(QColor(255, 255, 255, 36))
        painter.drawRoundedRect(QRectF(track_left, track_y, track_w, track_h), 2.0, 2.0)

        fraction = (self._pos / self._dur) if self._dur > 0 else 0.0
        fraction = max(0.0, min(1.0, fraction))
        fill_w = track_w * fraction
        if fill_w > 0:
            painter.setBrush(QColor(255, 255, 255, 225))
            painter.drawRoundedRect(QRectF(track_left, track_y, fill_w, track_h), 2.0, 2.0)

            thumb_x = track_left + fill_w
            thumb_y = self.height() / 2.0
            painter.setBrush(QColor(255, 255, 255, 255))
            painter.drawEllipse(QPointF(thumb_x, thumb_y), 4.5, 4.5)
        painter.end()


class CompactTimeWidget(QWidget):
    """Clean Apple Dynamic Island-style tabular clock with sleek typography and no dot."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self._time_str: str = "--:--"
        self.setFixedHeight(22)

    def set_time(self, time_str: str) -> None:
        if self._time_str != time_str:
            self._time_str = time_str
            self.update()

    def text(self) -> str:
        return self._time_str

    def sizeHint(self) -> QSize:
        font = self._get_font()
        fm = QFontMetrics(font)
        w = fm.horizontalAdvance(self._time_str) + 6
        return QSize(int(w), 22)

    def _get_font(self) -> QFont:
        font = QFont("Segoe UI Variable Display", 11, QFont.Weight.DemiBold)
        font.setStyleStrategy(QFont.StyleStrategy.PreferAntialias)
        return font

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        painter.setFont(self._get_font())
        painter.setPen(QColor(248, 250, 252))
        painter.drawText(
            QRectF(0, 0, self.width(), self.height()),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            self._time_str,
        )
        painter.end()


class CompactBatteryWidget(QWidget):
    """Apple-style graphical battery capsule with proportional fill & vector charging bolt."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self._percent: int = 100
        self._plugged_in: bool = False
        self._available: bool = True
        self.setFixedHeight(22)

    def set_battery(self, percent: int, plugged_in: bool, available: bool = True) -> None:
        pct = max(0, min(100, int(percent)))
        plug = bool(plugged_in)
        avail = bool(available)
        if pct != self._percent or plug != self._plugged_in or avail != self._available:
            self._percent = pct
            self._plugged_in = plug
            self._available = avail
            self.update()

    @property
    def percent(self) -> int:
        return self._percent

    @property
    def plugged_in(self) -> bool:
        return self._plugged_in

    def sizeHint(self) -> QSize:
        if not self._available:
            date_str = datetime.now().strftime("%a %d")
            fm = QFontMetrics(self._get_font())
            return QSize(int(fm.horizontalAdvance(date_str) + 6), 22)

        fm = QFontMetrics(self._get_font())
        txt_w = fm.horizontalAdvance(f"{self._percent}%")
        w = txt_w + 34
        if self._plugged_in:
            w += 12
        return QSize(int(w), 22)

    def _get_font(self) -> QFont:
        font = QFont("Segoe UI Variable Display", 10, QFont.Weight.DemiBold)
        font.setStyleStrategy(QFont.StyleStrategy.PreferAntialias)
        return font

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)

        if not self._available:
            date_str = datetime.now().strftime("%a %d")
            painter.setFont(self._get_font())
            painter.setPen(QColor(226, 232, 240))
            painter.drawText(
                QRectF(0, 0, self.width(), self.height()),
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight,
                date_str,
            )
            painter.end()
            return

        cur_x = 0.0

        # Sleek vector lightning bolt when charging
        if self._plugged_in:
            bolt_path = QPainterPath()
            by = (self.height() - 11) / 2.0
            bx = cur_x
            bolt_path.moveTo(bx + 4.5, by + 0.0)
            bolt_path.lineTo(bx + 1.0, by + 5.5)
            bolt_path.lineTo(bx + 4.0, by + 5.5)
            bolt_path.lineTo(bx + 2.5, by + 11.0)
            bolt_path.lineTo(bx + 7.5, by + 4.5)
            bolt_path.lineTo(bx + 4.5, by + 4.5)
            bolt_path.closeSubpath()
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(34, 197, 94))
            painter.drawPath(bolt_path)
            cur_x += 10.0

        # Percentage text
        pct_text = f"{self._percent}%"
        painter.setFont(self._get_font())
        fm = painter.fontMetrics()
        txt_w = fm.horizontalAdvance(pct_text)

        if self._plugged_in:
            painter.setPen(QColor(74, 222, 128))
        elif self._percent <= 20:
            painter.setPen(QColor(239, 68, 68))
        elif self._percent <= 35:
            painter.setPen(QColor(245, 158, 11))
        else:
            painter.setPen(QColor(241, 245, 249))

        painter.drawText(
            QRectF(cur_x, 0, txt_w, self.height()),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            pct_text,
        )
        cur_x += txt_w + 6.0

        # Battery capsule dimensions
        cap_w = 20.0
        cap_h = 10.0
        cap_y = (self.height() - cap_h) / 2.0
        cap_x = cur_x

        # Outer border
        border_col = (
            QColor(74, 222, 128, 160)
            if self._plugged_in
            else QColor(255, 255, 255, 140)
        )
        painter.setPen(QPen(border_col, 1.2))
        painter.setBrush(QColor(255, 255, 255, 16))
        painter.drawRoundedRect(QRectF(cap_x, cap_y, cap_w, cap_h), 2.8, 2.8)

        # Terminal cap on right edge
        tip_x = cap_x + cap_w + 1.0
        tip_y = cap_y + 2.8
        tip_w = 1.6
        tip_h = 4.4
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(border_col)
        painter.drawRoundedRect(QRectF(tip_x, tip_y, tip_w, tip_h), 0.8, 0.8)

        # Proportional inner fill gauge
        pad = 2.0
        max_fill_w = cap_w - (pad * 2)
        fill_w = max(0.0, min(max_fill_w, max_fill_w * (self._percent / 100.0)))

        if fill_w > 0.8:
            if self._plugged_in:
                fill_col = QColor(34, 197, 94)
            elif self._percent <= 20:
                fill_col = QColor(239, 68, 68)
            elif self._percent <= 35:
                fill_col = QColor(245, 158, 11)
            else:
                fill_col = QColor(248, 250, 252)

            painter.setBrush(fill_col)
            painter.drawRoundedRect(
                QRectF(cap_x + pad, cap_y + pad, fill_w, cap_h - (pad * 2)), 1.6, 1.6
            )

        painter.end()


