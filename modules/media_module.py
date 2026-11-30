"""Windows SMTC media playback module with real transport controls."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from assets.icons import render_icon_pixmap
from core.event_bus import MediaData
from modules.base import IslandModule
from ui.theme import PALETTE


class MediaModule(IslandModule):
    """Shows real now-playing metadata and native play/pause/skip controls."""

    module_id = "media"
    display_name = "Media Playback"

    play_pause_clicked = Signal()
    next_clicked = Signal()
    prev_clicked = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 9, 12, 9)
        layout.setSpacing(10)

        meta = QVBoxLayout()
        meta.setSpacing(2)
        self.title_label = QLabel("No Media Playing")
        self.title_label.setObjectName("TitleLabel")
        self.artist_label = QLabel("SMTC Idle")
        self.artist_label.setObjectName("SubtitleLabel")
        meta.addWidget(self.title_label)
        meta.addWidget(self.artist_label)

        controls = QHBoxLayout()
        controls.setSpacing(6)

        self.prev_btn = self._make_btn("prev", "Previous Track", self.prev_clicked.emit)
        self.play_btn = self._make_btn("play", "Play / Pause", self.play_pause_clicked.emit)
        self.next_btn = self._make_btn("next", "Next Track", self.next_clicked.emit)

        controls.addWidget(self.prev_btn)
        controls.addWidget(self.play_btn)
        controls.addWidget(self.next_btn)

        layout.addLayout(meta, 1)
        layout.addLayout(controls)

        self.update_data(MediaData())

    def _make_btn(self, icon_name: str, tooltip: str, slot) -> QPushButton:
        btn = QPushButton()
        btn.setObjectName("IconButton")
        btn.setFixedSize(28, 28)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setToolTip(tooltip)
        btn.setIcon(QIcon(render_icon_pixmap(icon_name, 14, PALETTE.text_primary)))
        btn.clicked.connect(slot)
        return btn

    def update_data(self, data: MediaData) -> None:
        has_session = bool(data.available and data.title)
        self.prev_btn.setEnabled(has_session and data.can_previous)
        self.play_btn.setEnabled(has_session and data.can_play_pause)
        self.next_btn.setEnabled(has_session and data.can_next)

        if not has_session:
            self.title_label.setText(data.status_text or "No Media Playing")
            self.artist_label.setText("Waiting for active Windows media")
            self.play_btn.setIcon(QIcon(render_icon_pixmap("play", 14, PALETTE.text_muted)))
            return

        title = data.title if len(data.title) <= 28 else data.title[:27] + "…"
        artist = data.artist if len(data.artist) <= 32 else data.artist[:31] + "…"
        self.title_label.setText(title)
        self.artist_label.setText(artist)
        icon = "pause" if data.is_playing else "play"
        color = PALETTE.accent_ice if data.is_playing else PALETTE.text_primary
        self.play_btn.setIcon(QIcon(render_icon_pixmap(icon, 14, color)))
