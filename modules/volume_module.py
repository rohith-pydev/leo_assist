"""Windows master volume control module."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QSlider, QWidget

from assets.icons import render_icon_pixmap
from core.event_bus import VolumeData
from modules.base import IslandModule
from ui.theme import PALETTE


class VolumeModule(IslandModule):
    """Interactive Windows Core Audio volume slider and mute button."""

    module_id = "volume"
    display_name = "Volume"

    volume_change_requested = Signal(int)
    mute_toggle_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._updating = False

        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(10)

        self.mute_btn = QPushButton()
        self.mute_btn.setObjectName("IconButton")
        self.mute_btn.setFixedSize(28, 28)
        self.mute_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.mute_btn.setToolTip("Toggle Mute")
        self.mute_btn.clicked.connect(self.mute_toggle_requested.emit)

        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(0, 100)
        self.slider.setCursor(Qt.CursorShape.PointingHandCursor)
        self.slider.valueChanged.connect(self._on_slider_changed)

        self.value_label = QLabel("Inactive")
        self.value_label.setObjectName("SubtitleLabel")
        self.value_label.setFixedWidth(48)
        self.value_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        layout.addWidget(self.mute_btn)
        layout.addWidget(self.slider, 1)
        layout.addWidget(self.value_label)

        self.update_data(VolumeData())

    def _on_slider_changed(self, value: int) -> None:
        if self._updating:
            return
        self.value_label.setText(f"{value}%")
        self.volume_change_requested.emit(value)

    def update_data(self, data: VolumeData) -> None:
        self._updating = True
        try:
            self.slider.setEnabled(data.available)
            self.mute_btn.setEnabled(data.available)
            if not data.available:
                self.mute_btn.setIcon(QIcon(render_icon_pixmap("volume_muted", 16, PALETTE.text_muted)))
                self.slider.setValue(0)
                self.value_label.setText("Inactive")
                return

            icon_name = "volume_muted" if data.muted or data.level == 0 else "volume"
            color = PALETTE.accent_coral if data.muted else PALETTE.text_primary
            self.mute_btn.setIcon(QIcon(render_icon_pixmap(icon_name, 16, color)))
            if not self.slider.isSliderDown():
                self.slider.setValue(data.level)
            self.value_label.setText("Muted" if data.muted else f"{data.level}%")
        finally:
            self._updating = False
