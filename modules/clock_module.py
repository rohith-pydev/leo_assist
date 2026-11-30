"""Clock and date module with low-overhead 1-second aligned updates."""

from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from modules.base import IslandModule


class ClockModule(IslandModule):
    """Displays crisp real-time time and full date inside the expanded glass panel."""

    module_id = "clock"
    display_name = "Clock & Date"

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 10)
        layout.setSpacing(10)

        left = QVBoxLayout()
        left.setSpacing(2)

        self.time_label = QLabel("--:--")
        self.time_label.setObjectName("ClockLarge")

        self.date_label = QLabel("")
        self.date_label.setObjectName("SubtitleLabel")

        left.addWidget(self.time_label)
        left.addWidget(self.date_label)
        layout.addLayout(left)
        layout.addStretch(1)

        self.app_badge = QLabel("Desktop")
        self.app_badge.setObjectName("MutedLabel")
        self.app_badge.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        layout.addWidget(self.app_badge)

        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self.refresh)
        self._timer.start()
        self.refresh()

    def refresh(self) -> None:
        now = datetime.now()
        self.time_label.setText(now.strftime("%I:%M %p").lstrip("0"))
        self.date_label.setText(now.strftime("%A, %b %d"))

    def set_active_app(self, app_name: str) -> None:
        clean = app_name.replace(".exe", "").strip() if app_name else "Desktop"
        self.app_badge.setText(clean[:18])

    def cleanup(self) -> None:
        self._timer.stop()
