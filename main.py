"""Windows Dynamic Island — Premium Glass HUD entry point.

Can be launched standalone (`python main.py`) or embedded directly inside an
existing LEO AI Assistant Python runtime via `DynamicIslandApp(leo_runtime=...)`.
"""

from __future__ import annotations

import signal
import sys
from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication

from agent.leo_agent import LeoAgentService
from agent.tools import SystemToolbox
from config.settings import SettingsManager
from core.event_bus import IslandEventBus
from integrations.leo_bridge import LeoBridgeService
from services.clipboard_history import ClipboardHistoryService
from services.focus_timer import FocusTimerService
from services.lyrics_service import LyricsService
from services.media_service import MediaService
from services.mobile_bridge import MobileBridgeService
from services.notification_service import NotificationService
from services.system_monitor import SystemMonitorService
from services.task_sentinel import TaskSentinelService
from services.wellness_service import WellnessService
from services.windows_dwm import get_start_with_windows, set_start_with_windows
from ui.island_window import DynamicIslandWindow
from ui.tray_manager import TrayManager

INSTANCE_LOCK_NAME = "WindowsDynamicIsland_GlassHUD_SingleInstance"


class DynamicIslandApp:
    """Coordinates lifecycle of the Dynamic Island UI, services, tray, and LEO bridge."""

    def __init__(self, leo_runtime: Any | None = None) -> None:
        self.settings_mgr = SettingsManager()
        self.settings = self.settings_mgr.settings
        # Sync startup checkbox with actual Windows Registry state
        self.settings.start_with_windows = get_start_with_windows()
        # In standalone .exe mode, automatically ensure Windows Startup registration
        if getattr(sys, "frozen", False) and not self.settings.start_with_windows:
            if set_start_with_windows(True):
                self.settings.start_with_windows = True
                self.settings_mgr.update(start_with_windows=True)

        self.event_bus = IslandEventBus()
        self.system_monitor = SystemMonitorService(self.event_bus, self.settings)
        self.media_service = MediaService(self.event_bus, self.settings)
        self.notification_service = NotificationService(self.event_bus, self.settings)
        self.wellness_service = WellnessService(
            self.event_bus, self.settings_mgr, self.notification_service
        )
        self.lyrics_service = LyricsService(self.event_bus)
        self.task_sentinel = TaskSentinelService(self.event_bus)
        self.focus_timer = FocusTimerService(self.event_bus, self.notification_service)
        self.clipboard_history = ClipboardHistoryService()
        self.mobile_bridge = MobileBridgeService(
            pin=self.settings.leo_mobile_pin,
            enable_tunnel=self.settings.leo_enable_tunnel,
            event_bus=self.event_bus,
            settings=self.settings,
            media_service=self.media_service,
            system_monitor=self.system_monitor,
        )
        self.leo_bridge = LeoBridgeService(self.event_bus, self.settings)
        self.leo_agent: LeoAgentService | None = None

        dist_index = Path(__file__).resolve().parent / "frontend" / "dist" / "index.html"
        if dist_index.exists():
            try:
                from ui.web_island_window import WebIslandWindow
                self.window = WebIslandWindow(self.event_bus, self.settings_mgr, dist_index)
            except Exception:
                self.window = DynamicIslandWindow(self.event_bus, self.settings_mgr)
        else:
            self.window = DynamicIslandWindow(self.event_bus, self.settings_mgr)
        self.tray = TrayManager(self.settings)

        if leo_runtime is not None:
            self.leo_bridge.attach_runtime(leo_runtime)
        elif self.settings.leo_enabled and self.settings.leo_builtin_enabled:
            toolbox = SystemToolbox(
                event_bus=self.event_bus,
                system_monitor=self.system_monitor,
                media_service=self.media_service,
                notification_service=self.notification_service,
                window_controller=self.window,
                focus_timer=self.focus_timer,
                clipboard_history=self.clipboard_history,
                mobile_bridge=self.mobile_bridge,
            )
            self.leo_agent = LeoAgentService(
                event_bus=self.event_bus,
                settings=self.settings,
                toolbox=toolbox,
                leo_bridge=self.leo_bridge,
            )
            self.leo_bridge.attach_runtime(self.leo_agent)
            self.mobile_bridge.attach(leo_agent=self.leo_agent, toolbox=toolbox)

        self._wire_controls()

    def _wire_controls(self) -> None:
        # Window -> Services
        self.window.volume_change_requested.connect(self.system_monitor.set_volume)
        self.window.mute_toggle_requested.connect(self.system_monitor.toggle_mute)
        self.window.media_play_pause_requested.connect(self.media_service.play_pause)
        self.window.media_next_requested.connect(self.media_service.next_track)
        self.window.media_prev_requested.connect(self.media_service.previous_track)
        self.window.media_seek_requested.connect(self.media_service.seek)
        self.window.leo_activate_requested.connect(self.leo_bridge.activate_voice)
        if self.leo_agent is not None:
            self.window.leo_confirm_requested.connect(self.leo_agent.confirm_pending)
            self.window.leo_cancel_requested.connect(self.leo_agent.cancel_pending)
            self.window.leo_text_submitted.connect(self.leo_agent.handle_user_command)
            if hasattr(self.window, "leo_vision_requested"):
                self.window.leo_vision_requested.connect(self.leo_agent.trigger_screen_vision)
            if hasattr(self.window, "leo_file_dropped"):
                self.window.leo_file_dropped.connect(self.leo_agent.analyze_dropped_file)
        self.window.startup_toggle_requested.connect(self._toggle_startup)

        # Tray -> Window / App
        self.tray.toggle_visibility_requested.connect(
            lambda: self.window.set_user_visible(not self.window.isVisible())
        )
        self.tray.toggle_expand_requested.connect(self.window.toggle_expand)
        self.tray.test_notification_requested.connect(self._send_sample_notification)
        self.tray.test_charging_requested.connect(lambda: self.window.trigger_charging_animation(88))
        self.tray.test_water_requested.connect(self.wellness_service.trigger_water_reminder)
        self.tray.test_health_requested.connect(self.wellness_service.trigger_health_reminder)
        self.tray.log_water_requested.connect(self.wellness_service.log_water_glass)
        self.tray.theme_selected.connect(self.window.set_theme_mode)
        self.tray.voice_gender_selected.connect(self.window.set_leo_voice_gender)
        self.tray.always_on_top_toggled.connect(self.window.set_always_on_top)
        self.tray.start_with_windows_toggled.connect(self._toggle_startup)
        self.tray.monitor_selected.connect(self.window.reposition_to_monitor)
        self.tray.quit_requested.connect(self.shutdown)

    def _toggle_startup(self, enable: bool) -> None:
        ok = set_start_with_windows(enable, entry_script=Path(__file__).resolve())
        actual = enable if ok else get_start_with_windows()
        self.settings_mgr.update(start_with_windows=actual)
        self.window.quick_settings.sync_from_settings(self.settings)

    def _send_sample_notification(self) -> None:
        self.notification_service.push(
            title="Dynamic Island Ready",
            message="Click to expand controls or dismiss this glass banner.",
            app_name="Glass HUD",
            icon_name="bell",
        )

    def _send_startup_banner(self) -> None:
        self.notification_service.push(
            title="Dynamic Island Active ✦",
            message="Hover at the top-center of your screen to expand controls.",
            app_name="Dynamic Island",
            icon_name="bell",
        )
        self.tray.show_message(
            "Windows Dynamic Island",
            "Pill is active at top-center of your screen. Hover to expand!",
        )

    def start(self) -> None:
        self.window.show()
        self.window.raise_()
        self.window.activateWindow()
        self.system_monitor.set_own_hwnd(int(self.window.winId()))
        self.tray.show()

        self.system_monitor.start()
        self.media_service.start()
        self.notification_service.start()
        self.wellness_service.start()
        self.task_sentinel.start()
        self.clipboard_history.start()
        self.mobile_bridge.start()
        self.leo_bridge.start()
        if self.leo_agent is not None:
            self.leo_agent.start()

        # Display brief startup banner and tray notification so user immediately sees it
        from PySide6.QtCore import QTimer
        QTimer.singleShot(600, self._send_startup_banner)

    def attach_instance_server(self, server: QLocalServer) -> None:
        """Handle incoming wake-up signals from secondary launches."""
        def _handle_connection() -> None:
            conn = server.nextPendingConnection()
            if conn:
                conn.waitForReadyRead(200)
                cmd = bytes(conn.readAll()).decode("utf-8", errors="ignore").strip()
                conn.disconnectFromServer()
                if cmd == "SHOW" or not cmd:
                    self.window.set_user_visible(True)
                    self.window.show()
                    self.window.raise_()
                    self.window.activateWindow()
                    self.window.trigger_click_shimmer()
                    self.window.toggle_expand()
                    self.tray.show_message(
                        "Windows Dynamic Island",
                        "Pill is active at top-center of your screen!",
                    )

        server.newConnection.connect(_handle_connection)

    def shutdown(self) -> None:
        self.wellness_service.stop()
        self.focus_timer.shutdown()
        self.clipboard_history.stop()
        self.mobile_bridge.stop()
        if self.leo_agent is not None:
            self.leo_agent.stop()
        self.leo_bridge.stop()
        self.task_sentinel.stop()
        self.notification_service.stop()
        self.media_service.stop()
        self.system_monitor.stop()
        self.window.cleanup()
        self.tray.hide()
        self.window.close()
        app = QApplication.instance()
        if app is not None:
            app.quit()


def _acquire_single_instance_lock() -> QLocalServer | None:
    """Prevent duplicate Dynamic Island instances on Windows and wake up running instance if found."""
    probe = QLocalSocket()
    probe.connectToServer(INSTANCE_LOCK_NAME)
    if probe.waitForConnected(200):
        probe.write(b"SHOW\n")
        probe.waitForBytesWritten(200)
        probe.disconnectFromServer()
        return None

    QLocalServer.removeServer(INSTANCE_LOCK_NAME)
    server = QLocalServer()
    if server.listen(INSTANCE_LOCK_NAME):
        return server
    return None


def main() -> int:
    import datetime
    import traceback
    from pathlib import Path

    try:
        from dotenv import load_dotenv
        load_dotenv(Path(__file__).resolve().parent / ".env")
    except Exception:
        pass

    debug_log = Path.home() / "dynamic_island_debug.log"

    def _log(msg: str) -> None:
        try:
            with open(debug_log, "a", encoding="utf-8") as f:
                f.write(f"[{datetime.datetime.now()}] {msg}\n")
        except Exception:
            pass

    _log("main() started")
    _log(f"sys.executable: {sys.executable}, frozen: {getattr(sys, 'frozen', False)}")

    try:
        QApplication.setHighDpiScaleFactorRoundingPolicy(
            Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
        )
        app = QApplication(sys.argv)
        app.setApplicationName("Windows Dynamic Island")
        app.setQuitOnLastWindowClosed(False)

        from PySide6.QtGui import QFont
        sys_font = QFont("Segoe UI Variable Text", 10)
        sys_font.setFamilies(["Segoe UI Variable Text", "Segoe UI", "sans-serif"])
        sys_font.setStyleStrategy(QFont.StyleStrategy.PreferAntialias)
        app.setFont(sys_font)
        _log("QApplication initialized")

        lock_server = _acquire_single_instance_lock()
        _log(f"lock_server acquired: {lock_server is not None}")
        if lock_server is None:
            _log("Exiting: lock_server is None (instance already running or pipe blocked)")
            return 0

        _log("Initializing DynamicIslandApp...")
        controller = DynamicIslandApp()
        _log("DynamicIslandApp initialized successfully")
        controller.attach_instance_server(lock_server)
        app.aboutToQuit.connect(controller.shutdown)

        # Allow Ctrl+C graceful exit when launched from terminal
        signal.signal(signal.SIGINT, lambda *_: controller.shutdown())

        _log("Starting controller...")
        controller.start()
        _log(f"controller.start() completed! window.isVisible: {controller.window.isVisible()}, winId: {int(controller.window.winId())}")

        return app.exec()
    except Exception as e:
        _log(f"CRITICAL EXCEPTION IN main():\n{traceback.format_exc()}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
