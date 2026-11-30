"""Battery percentage and charging status module."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from assets.icons import render_icon_pixmap
from core.event_bus import BatteryData
from modules.base import IslandModule
from ui.theme import PALETTE


class BatteryModule(IslandModule):
    """Displays real Windows battery telemetry or an explicit inactive/AC state."""

    module_id = "battery"
    display_name = "Battery"

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 9, 12, 9)
        layout.setSpacing(8)

        self.icon_label = QLabel()
        self.icon_label.setFixedSize(20, 20)
        self.icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        col = QVBoxLayout()
        col.setSpacing(1)
        self.pct_label = QLabel("--")
        self.pct_label.setObjectName("TitleLabel")
        self.status_label = QLabel("Inactive")
        self.status_label.setObjectName("MutedLabel")
        col.addWidget(self.pct_label)
        col.addWidget(self.status_label)

        layout.addWidget(self.icon_label)
        layout.addLayout(col)
        layout.addStretch(1)

        self.update_data(BatteryData())

    def update_data(self, data: BatteryData) -> None:
        if not data.available:
            self.icon_label.setPixmap(render_icon_pixmap("battery", 18, PALETTE.text_muted))
            self.pct_label.setText("AC" if data.plugged_in else "N/A")
            self.status_label.setText(data.status_text)
            return

        color = PALETTE.accent_emerald if data.plugged_in else (
            PALETTE.accent_coral if data.percent <= 20 else PALETTE.text_primary
        )
        self.icon_label.setPixmap(render_icon_pixmap("battery", 18, color))
        bolt = " ⚡" if data.plugged_in else ""
        self.pct_label.setText(f"{data.percent}%{bolt}")

        detail = data.status_text
        if data.seconds_left and not data.plugged_in and data.seconds_left > 60:
            hrs = data.seconds_left // 3600
            mins = (data.seconds_left % 3600) // 60
            detail = f"{hrs}h {mins}m left" if hrs else f"{mins}m left"
        self.status_label.setText(detail)
