"""LEO AI Assistant visual status & voice activation module."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from assets.icons import render_icon_pixmap
from core.event_bus import LeoRunState, LeoStatusData
from modules.base import IslandModule
from ui.theme import PALETTE


class LeoModule(IslandModule):
    """Visual HUD for LEO AI Assistant (listening, processing, speaking, tools)."""

    module_id = "leo"
    display_name = "LEO AI Assistant"

    voice_activate_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(10)

        self.orb_label = QLabel()
        self.orb_label.setFixedSize(26, 26)
        self.orb_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        text_col = QVBoxLayout()
        text_col.setSpacing(2)
        self.state_label = QLabel("LEO Offline")
        self.state_label.setObjectName("TitleLabel")
        self.response_label = QLabel("Start LEO gateway on port 8765 to connect")
        self.response_label.setObjectName("SubtitleLabel")
        self.response_label.setWordWrap(True)
        text_col.addWidget(self.state_label)
        text_col.addWidget(self.response_label)

        self.talk_btn = QPushButton("Talk")
        self.talk_btn.setObjectName("GlassButton")
        self.talk_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.talk_btn.setIcon(QIcon(render_icon_pixmap("mic", 13, PALETTE.accent_ice)))
        self.talk_btn.setToolTip("Activate LEO voice listening")
        self.talk_btn.clicked.connect(self.voice_activate_requested.emit)

        layout.addWidget(self.orb_label)
        layout.addLayout(text_col, 1)
        layout.addWidget(self.talk_btn)

        self.update_data(LeoStatusData())

    def update_data(self, data: LeoStatusData) -> None:
        color_map = {
            LeoRunState.INACTIVE: PALETTE.text_muted,
            LeoRunState.IDLE: PALETTE.accent_ice,
            LeoRunState.LISTENING: PALETTE.accent_emerald,
            LeoRunState.PROCESSING: PALETTE.accent_amber,
            LeoRunState.SPEAKING: PALETTE.accent_ice,
            LeoRunState.TOOL_EXECUTING: PALETTE.accent_amber,
            LeoRunState.ERROR: PALETTE.accent_coral,
        }
        color = color_map.get(data.state, PALETTE.accent_ice)
        self.orb_label.setPixmap(render_icon_pixmap("leo", 22, color))
        self.state_label.setText(data.status_text)

        if not data.connected:
            self.response_label.setText("Inactive — waiting for LEO runtime or gateway")
            self.talk_btn.setEnabled(False)
            self.talk_btn.setProperty("active", False)
        else:
            self.talk_btn.setEnabled(True)
            is_live = data.state in (LeoRunState.LISTENING, LeoRunState.SPEAKING, LeoRunState.PROCESSING)
            self.talk_btn.setProperty("active", is_live)
            if data.active_tool:
                self.response_label.setText(f"Tool: {data.active_tool}")
            elif data.response_text:
                clipped = data.response_text if len(data.response_text) <= 84 else data.response_text[:83] + "…"
                self.response_label.setText(clipped)
            else:
                self.response_label.setText("Connected — say 'Hey LEO' or click Talk")

        self.talk_btn.style().unpolish(self.talk_btn)
        self.talk_btn.style().polish(self.talk_btn)
