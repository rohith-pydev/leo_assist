"""Apple-inspired Liquid Glass Incoming Call HUD widget for Windows Dynamic Island."""

from __future__ import annotations

import math
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QIcon, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from assets.icons import render_icon_pixmap
from core.event_bus import CallData
from ui.theme import PALETTE


class PulsingCallAvatar(QWidget):
    """Animated ringing avatar circle with expanding green sonar waves."""

    def __init__(self, size: int = 40, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._size = size
        self._phase = 0.0
        self.setFixedSize(size, size)

        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._tick)
        self._timer.start()

    def _tick(self) -> None:
        self._phase = (self._phase + 0.06) % 1.0
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        s = float(self._size)
        cx = s / 2.0
        cy = s / 2.0

        # Sonar wave ripple
        wave_r = (s * 0.32) + (s * 0.16) * self._phase
        wave_alpha = int(140 * (1.0 - self._phase))
        painter.setPen(QPen(QColor(34, 197, 94, wave_alpha), 1.5))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(QPointF(cx, cy), wave_r, wave_r)

        # Core emerald glass circle
        core_r = s * 0.32
        grad = QLinearGradient(0, cy - core_r, 0, cy + core_r)
        grad.setColorAt(0.0, QColor(34, 197, 94, 235))
        grad.setColorAt(1.0, QColor(16, 185, 129, 245))
        painter.setPen(QPen(QColor(255, 255, 255, 120), 1.0))
        painter.setBrush(grad)
        painter.drawEllipse(QPointF(cx, cy), core_r, core_r)

        # Phone icon
        icon = render_icon_pixmap("phone", int(s * 0.40), "#FFFFFF")
        ix = cx - icon.width() / 2.0
        iy = cy - icon.height() / 2.0
        painter.drawPixmap(int(ix), int(iy), icon)
        painter.end()

    def cleanup(self) -> None:
        self._timer.stop()


class IncomingCallWidget(QWidget):
    """Liquid Glass Incoming Call banner matching iOS Dynamic Island design."""

    accept_requested = Signal()
    decline_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._call: CallData = CallData()
        self._active_seconds = 0
        self._call_timer = QTimer(self)
        self._call_timer.setInterval(1000)
        self._call_timer.timeout.connect(self._tick_call_time)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 8, 14, 8)
        layout.setSpacing(12)

        self.avatar = PulsingCallAvatar(size=44, parent=self)

        meta = QVBoxLayout()
        meta.setSpacing(2)
        meta.setAlignment(Qt.AlignmentFlag.AlignVCenter)

        self.caller_label = QLabel("Unknown Caller")
        self.caller_label.setObjectName("TitleLabel")
        self.caller_label.setStyleSheet("font-size: 13px; font-weight: 600; color: #FFFFFF;")

        self.status_label = QLabel("Incoming Call • Phone Link")
        self.status_label.setObjectName("SubtitleLabel")
        self.status_label.setStyleSheet("font-size: 11px; color: #94A3B8;")

        meta.addWidget(self.caller_label)
        meta.addWidget(self.status_label)

        # Decline Button (Crimson Liquid Glass)
        self.decline_btn = QPushButton()
        self.decline_btn.setFixedSize(36, 36)
        self.decline_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.decline_btn.setStyleSheet("""
            QPushButton {
                background: qradialgradient(cx: 0.5, cy: 0.4, radius: 0.8,
                    stop: 0 rgba(239, 68, 68, 0.95),
                    stop: 1 rgba(220, 38, 38, 0.85));
                border: 1px solid rgba(255, 255, 255, 0.40);
                border-radius: 18px;
            }
            QPushButton:hover {
                background: rgba(239, 68, 68, 1.0);
                border: 1px solid rgba(255, 255, 255, 0.70);
            }
            QPushButton:pressed {
                background: rgba(185, 28, 28, 0.90);
            }
        """)
        self.decline_btn.setIcon(QIcon(render_icon_pixmap("phone_hangup", 17, "#FFFFFF")))
        self.decline_btn.clicked.connect(self._on_decline)

        # Accept Button (Emerald Liquid Glass)
        self.accept_btn = QPushButton()
        self.accept_btn.setFixedSize(36, 36)
        self.accept_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.accept_btn.setStyleSheet("""
            QPushButton {
                background: qradialgradient(cx: 0.5, cy: 0.4, radius: 0.8,
                    stop: 0 rgba(34, 197, 94, 0.95),
                    stop: 1 rgba(16, 185, 129, 0.85));
                border: 1px solid rgba(255, 255, 255, 0.45);
                border-radius: 18px;
            }
            QPushButton:hover {
                background: rgba(34, 197, 94, 1.0);
                border: 1px solid rgba(255, 255, 255, 0.75);
            }
            QPushButton:pressed {
                background: rgba(21, 128, 61, 0.90);
            }
        """)
        self.accept_btn.setIcon(QIcon(render_icon_pixmap("phone", 17, "#FFFFFF")))
        self.accept_btn.clicked.connect(self._on_accept)

        layout.addWidget(self.avatar)
        layout.addLayout(meta, 1)
        layout.addWidget(self.decline_btn)
        layout.addWidget(self.accept_btn)

    def set_call(self, call: CallData) -> None:
        self._call = call
        name = call.caller_name or call.caller_number or "Incoming Call"
        self.caller_label.setText(name[:24])

        app_title = call.app_name or "Mobile"
        if call.is_active:
            self._call_timer.start()
            self.status_label.setText(f"In Call • {self._format_duration()}")
            self.accept_btn.setVisible(False)
        else:
            self._call_timer.stop()
            self._active_seconds = 0
            call_type = "Video Call" if call.is_video else "Voice Call"
            self.status_label.setText(f"Incoming {call_type} • {app_title}")
            self.accept_btn.setVisible(True)

    def _tick_call_time(self) -> None:
        self._active_seconds += 1
        self.status_label.setText(f"In Call • {self._format_duration()}")

    def _format_duration(self) -> str:
        mins = self._active_seconds // 60
        secs = self._active_seconds % 60
        return f"{mins:02d}:{secs:02d}"

    def _on_accept(self) -> None:
        self._call = CallData(
            caller_name=self._call.caller_name,
            caller_number=self._call.caller_number,
            app_name=self._call.app_name,
            is_ringing=False,
            is_active=True,
            is_video=self._call.is_video,
        )
        self.set_call(self._call)
        self.accept_requested.emit()

    def _on_decline(self) -> None:
        self._call_timer.stop()
        self.decline_requested.emit()

    def cleanup(self) -> None:
        self._call_timer.stop()
        self.avatar.cleanup()
