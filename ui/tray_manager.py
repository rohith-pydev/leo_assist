"""Native Windows System Tray controller for the Dynamic Island."""

from __future__ import annotations

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QAction, QGuiApplication
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from assets.icons import create_tray_icon
from config.settings import AppSettings


class TrayManager(QObject):
    """Provides native Windows system tray menu, monitor switcher, and lifecycle controls."""

    toggle_visibility_requested = Signal()
    toggle_expand_requested = Signal()
    test_notification_requested = Signal()
    test_charging_requested = Signal()
    test_water_requested = Signal()
    test_health_requested = Signal()
    log_water_requested = Signal()
    theme_selected = Signal(str)
    voice_gender_selected = Signal(str)
    always_on_top_toggled = Signal(bool)
    start_with_windows_toggled = Signal(bool)
    monitor_selected = Signal(int)
    quit_requested = Signal()

    def __init__(self, settings: AppSettings, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._settings = settings
        self._visible_state = True

        self._tray = QSystemTrayIcon(create_tray_icon(), self)
        self._tray.setToolTip("Windows Dynamic Island — Glass HUD")
        self._tray.activated.connect(self._on_activated)

        self._menu = QMenu()
        self._build_menu()
        self._tray.setContextMenu(self._menu)

    def show(self) -> None:
        self._tray.show()

    def hide(self) -> None:
        self._tray.hide()

    def show_message(self, title: str, message: str) -> None:
        """Display Windows native toast/balloon notification from the system tray."""
        self._tray.showMessage(
            title, message, QSystemTrayIcon.MessageIcon.Information, 3500
        )

    def _build_menu(self) -> None:
        self._toggle_vis_action = QAction("Hide Island", self._menu)
        self._toggle_vis_action.triggered.connect(self._on_toggle_vis)
        self._menu.addAction(self._toggle_vis_action)

        expand_action = QAction("Expand / Collapse Panel", self._menu)
        expand_action.triggered.connect(self.toggle_expand_requested.emit)
        self._menu.addAction(expand_action)

        test_notif_action = QAction("Send Test Notification", self._menu)
        test_notif_action.triggered.connect(self.test_notification_requested.emit)
        self._menu.addAction(test_notif_action)

        mobile_hub_act = QAction("📱 Open Mobile Hub", self._menu)
        mobile_hub_act.triggered.connect(self._open_mobile_hub)
        self._menu.addAction(mobile_hub_act)

        wellness_menu = QMenu("Wellness & Charging", self._menu)
        act_charge = QAction("⚡ Test Charging Animation", wellness_menu)
        act_charge.triggered.connect(self.test_charging_requested.emit)
        wellness_menu.addAction(act_charge)

        act_water = QAction("💧 Test Water Reminder", wellness_menu)
        act_water.triggered.connect(self.test_water_requested.emit)
        wellness_menu.addAction(act_water)

        act_health = QAction("🧘 Test Health / Posture Break", wellness_menu)
        act_health.triggered.connect(self.test_health_requested.emit)
        wellness_menu.addAction(act_health)

        act_log = QAction("🥤 +1 Glass of Water", wellness_menu)
        act_log.triggered.connect(self.log_water_requested.emit)
        wellness_menu.addAction(act_log)

        self._menu.addMenu(wellness_menu)

        # Theme accent selector
        theme_menu = QMenu("Theme Color", self._menu)
        cur_theme = getattr(self._settings, "theme_color_mode", "cyber_obsidian")
        theme_options = [
            ("liquid_glass", "💧 Pure Liquid Glass (Frosted)"),
            ("cyber_obsidian", "🌌 Cyber Obsidian (Cyan & Violet)"),
            ("cosmic_aurora", "🔮 Cosmic Aurora (Magenta & Indigo)"),
            ("emerald_matrix", "🌿 Emerald Matrix (Mint & Teal)"),
            ("sunset_horizon", "🌅 Sunset Horizon (Amber & Rose)"),
        ]
        self._theme_actions: dict[str, QAction] = {}
        for key, title in theme_options:
            act = QAction(title, theme_menu)
            act.setCheckable(True)
            act.setChecked(key == cur_theme)
            act.triggered.connect(lambda checked=False, k=key: self._on_theme_picked(k))
            self._theme_actions[key] = act
            theme_menu.addAction(act)
        self._menu.addMenu(theme_menu)

        # LEO Voice Gender selector (<27 young Male / Female)
        voice_menu = QMenu("LEO Voice", self._menu)
        cur_gender = getattr(self._settings, "leo_voice_gender", "male")
        self._voice_actions: dict[str, QAction] = {}
        for g_key, g_label in [
            ("male", "👦 Male (Charon)"),
            ("female", "👧 Cute Girl (Leda)"),
        ]:
            act = QAction(g_label, voice_menu)
            act.setCheckable(True)
            act.setChecked(g_key == cur_gender)
            act.triggered.connect(lambda checked=False, g=g_key: self._on_voice_picked(g))
            self._voice_actions[g_key] = act
            voice_menu.addAction(act)
        self._menu.addMenu(voice_menu)

        self._menu.addSeparator()

        self._pin_action = QAction("Always on Top", self._menu)
        self._pin_action.setCheckable(True)
        self._pin_action.setChecked(self._settings.always_on_top)
        self._pin_action.triggered.connect(self.always_on_top_toggled.emit)
        self._menu.addAction(self._pin_action)

        self._startup_action = QAction("Start with Windows", self._menu)
        self._startup_action.setCheckable(True)
        self._startup_action.setChecked(self._settings.start_with_windows)
        self._startup_action.triggered.connect(self.start_with_windows_toggled.emit)
        self._menu.addAction(self._startup_action)

        # Multi-monitor selector
        monitor_menu = QMenu("Display Monitor", self._menu)
        screens = QGuiApplication.screens()
        for idx, screen in enumerate(screens):
            geom = screen.geometry()
            label = f"Monitor {idx + 1} ({geom.width()}×{geom.height()})"
            act = QAction(label, monitor_menu)
            act.triggered.connect(lambda checked=False, i=idx: self.monitor_selected.emit(i))
            monitor_menu.addAction(act)
        if screens:
            self._menu.addMenu(monitor_menu)

        self._menu.addSeparator()

        quit_action = QAction("Quit Dynamic Island", self._menu)
        quit_action.triggered.connect(self.quit_requested.emit)
        self._menu.addAction(quit_action)

    def _on_theme_picked(self, key: str) -> None:
        for k, a in self._theme_actions.items():
            a.setChecked(k == key)
        self.theme_selected.emit(key)

    def _on_voice_picked(self, gender: str) -> None:
        for g, a in self._voice_actions.items():
            a.setChecked(g == gender)
        self.voice_gender_selected.emit(gender)

    def _open_mobile_hub(self) -> None:
        import webbrowser
        from services.mobile_bridge import MOBILE_PORT, get_lan_ip

        url = f"http://{get_lan_ip()}:{MOBILE_PORT}"
        self.show_message("LEO Mobile Hub", f"Open on your phone (same Wi-Fi): {url}")
        webbrowser.open(f"http://127.0.0.1:{MOBILE_PORT}")

    def _on_toggle_vis(self) -> None:
        self._visible_state = not self._visible_state
        self._toggle_vis_action.setText("Hide Island" if self._visible_state else "Show Island")
        self.toggle_visibility_requested.emit()

    def _on_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self.toggle_expand_requested.emit()
        elif reason == QSystemTrayIcon.ActivationReason.DoubleClick:
            self._on_toggle_vis()
