"""Apple MagSafe-inspired Liquid Glass Charging Animation HUD for Windows Dynamic Island."""

from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QVBoxLayout,
    QWidget,
)

from assets.icons import render_icon_pixmap
from ui.theme import PALETTE


class ChargingHUDWidget(QWidget):
    """Sleek Apple-style Liquid Glass Charging Banner matching iOS Dynamic Island design."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMouseTracking(True)
        self._percent: int = 100
        self._plugged_in: bool = True
        self._build_ui()

    def _build_ui(self) -> None:
        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 4, 16, 4)
        lay.setSpacing(12)

        # 1. Left glowing Emerald Lightning Bolt
        self.bolt_icon = QLabel(self)
        self.bolt_icon.setFixedSize(26, 26)
        self.bolt_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.bolt_icon.setPixmap(render_icon_pixmap("bolt", 24, "#22C55E"))

        # 2. Center info: "Charging" + animated fill gauge
        info_col = QVBoxLayout()
        info_col.setSpacing(3)
        info_col.setAlignment(Qt.AlignmentFlag.AlignVCenter)

        self.title_label = QLabel("Charging", self)
        self.title_label.setStyleSheet(
            "font-family: 'Segoe UI Variable Display', 'Segoe UI', sans-serif;"
            "font-size: 12px; font-weight: 600; color: #FFFFFF; letter-spacing: 0.3px;"
        )

        self.progress_bar = QProgressBar(self)
        self.progress_bar.setFixedHeight(5)
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(85)
        self.progress_bar.setStyleSheet("""
            QProgressBar {
                background: rgba(255, 255, 255, 0.12);
                border: none;
                border-radius: 2.5px;
            }
            QProgressBar::chunk {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                    stop:0 #10B981, stop:0.5 #22C55E, stop:1 #4ADE80);
                border-radius: 2.5px;
            }
        """)

        info_col.addWidget(self.title_label)
        info_col.addWidget(self.progress_bar)

        # 3. Right bold battery percent
        self.percent_label = QLabel("85%", self)
        self.percent_label.setStyleSheet(
            "font-family: 'Segoe UI Variable Display', 'Segoe UI', sans-serif;"
            "font-size: 15px; font-weight: 700; color: #22C55E;"
        )
        self.percent_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        lay.addWidget(self.bolt_icon)
        lay.addLayout(info_col, 1)
        lay.addWidget(self.percent_label)

    def set_battery(self, percent: int, plugged_in: bool = True) -> None:
        """Update live battery percentage and trigger animated fill."""
        self._percent = max(0, min(100, int(percent)))
        self._plugged_in = plugged_in

        status_text = "Fast Charging" if self._percent < 80 else "Charging"
        if not plugged_in:
            status_text = "Discharging"
            self.bolt_icon.setPixmap(render_icon_pixmap("battery", 24, "#F59E0B"))
            self.percent_label.setStyleSheet(
                "font-family: 'Segoe UI Variable Display', 'Segoe UI', sans-serif;"
                "font-size: 15px; font-weight: 700; color: #F59E0B;"
            )
        else:
            self.bolt_icon.setPixmap(render_icon_pixmap("bolt", 24, "#22C55E"))
            self.percent_label.setStyleSheet(
                "font-family: 'Segoe UI Variable Display', 'Segoe UI', sans-serif;"
                "font-size: 15px; font-weight: 700; color: #22C55E;"
            )

        self.title_label.setText(status_text)
        self.percent_label.setText(f"{self._percent}%")

        # Smooth fill animation from current value to target percent
        anim = QPropertyAnimation(self.progress_bar, b"value", self)
        anim.setDuration(450)
        anim.setStartValue(0)
        anim.setEndValue(self._percent)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        anim.start()

    def cleanup(self) -> None:
        pass
