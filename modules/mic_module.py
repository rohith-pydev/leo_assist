"""Microphone activity indicator module."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from assets.icons import render_icon_pixmap
from core.event_bus import MicData
from modules.base import IslandModule
from ui.theme import PALETTE


class MicModule(IslandModule):
    """Displays real-time Windows microphone usage status and active app name."""

    module_id = "mic"
    display_name = "Microphone"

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
        self.title_label = QLabel("Mic Idle")
        self.title_label.setObjectName("TitleLabel")
        self.app_label = QLabel("No app recording")
        self.app_label.setObjectName("MutedLabel")
        col.addWidget(self.title_label)
        col.addWidget(self.app_label)

        layout.addWidget(self.icon_label)
        layout.addLayout(col)
        layout.addStretch(1)

        self.update_data(MicData())

    def update_data(self, data: MicData) -> None:
        if not data.available:
            self.icon_label.setPixmap(render_icon_pixmap("mic", 16, PALETTE.text_muted))
            self.title_label.setText("Inactive")
            self.app_label.setText("Mic monitor unavailable")
            return

        if data.in_use:
            self.icon_label.setPixmap(render_icon_pixmap("mic", 16, PALETTE.accent_amber))
            self.title_label.setText("Mic Live")
            apps = ", ".join(data.active_apps[:2]) if data.active_apps else "Active App"
            self.app_label.setText(apps)
        else:
            self.icon_label.setPixmap(render_icon_pixmap("mic", 16, PALETTE.text_secondary))
            self.title_label.setText("Mic Idle")
            self.app_label.setText("No active capture")
