"""Quick Settings interactive toggle strip for the expanded glass panel."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QWidget

from config.settings import AppSettings
from modules.base import IslandModule


class QuickSettingsModule(IslandModule):
    """Provides 1-click toggles for Always-on-Top, DND, Fullscreen Hide, and Startup."""

    module_id = "quick_settings"
    display_name = "Quick Settings"

    always_on_top_toggled = Signal(bool)
    dnd_toggled = Signal(bool)
    fullscreen_hide_toggled = Signal(bool)
    startup_toggled = Signal(bool)

    def __init__(self, settings: AppSettings, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._settings = settings

        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(8)

        self.pin_btn = self._create_toggle("On Top", settings.always_on_top)
        self.dnd_btn = self._create_toggle("DND", settings.do_not_disturb)
        self.fs_btn = self._create_toggle("Auto-Hide FS", settings.hide_in_fullscreen)
        self.start_btn = self._create_toggle("Startup", settings.start_with_windows)

        self.pin_btn.clicked.connect(lambda: self._emit_toggle(self.pin_btn, self.always_on_top_toggled))
        self.dnd_btn.clicked.connect(lambda: self._emit_toggle(self.dnd_btn, self.dnd_toggled))
        self.fs_btn.clicked.connect(lambda: self._emit_toggle(self.fs_btn, self.fullscreen_hide_toggled))
        self.start_btn.clicked.connect(lambda: self._emit_toggle(self.start_btn, self.startup_toggled))

        for btn in (self.pin_btn, self.dnd_btn, self.fs_btn, self.start_btn):
            layout.addWidget(btn, 1)

    def _create_toggle(self, label: str, active: bool) -> QPushButton:
        btn = QPushButton(label)
        btn.setObjectName("GlassButton")
        btn.setCheckable(True)
        btn.setChecked(active)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._refresh_style(btn, active)
        return btn

    def _emit_toggle(self, btn: QPushButton, sig) -> None:
        checked = btn.isChecked()
        self._refresh_style(btn, checked)
        sig.emit(checked)

    @staticmethod
    def _refresh_style(btn: QPushButton, active: bool) -> None:
        btn.setProperty("active", active)
        btn.style().unpolish(btn)
        btn.style().polish(btn)

    def sync_from_settings(self, settings: AppSettings) -> None:
        for btn, val in (
            (self.pin_btn, settings.always_on_top),
            (self.dnd_btn, settings.do_not_disturb),
            (self.fs_btn, settings.hide_in_fullscreen),
            (self.start_btn, settings.start_with_windows),
        ):
            btn.setChecked(val)
            self._refresh_style(btn, val)
