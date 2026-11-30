"""React + PySide6 QWebEngineView Dynamic Island HUD with QWebChannel bridge."""

from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

from PySide6.QtCore import (
    QAbstractNativeEventFilter,
    QEasingCurve,
    QObject,
    QPropertyAnimation,
    QRect,
    QSize,
    Qt,
    QTimer,
    QUrl,
    Signal,
    Slot,
)
from PySide6.QtGui import QGuiApplication
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QApplication, QVBoxLayout, QWidget

from config.settings import SettingsManager
from core.event_bus import (
    BatteryData,
    CameraData,
    FocusTimerData,
    IslandEventBus,
    LeoRunState,
    LeoStatusData,
    LyricsData,
    MediaData,
    MicData,
    NetworkData,
    NotificationData,
    VolumeData,
)
from core.state_machine import IslandState, IslandStateMachine
from services.windows_dwm import apply_island_window_effects


class _WinHotkeyFilter(QAbstractNativeEventFilter):
    WM_HOTKEY = 0x0312
    HOTKEY_ID = 0x4C45

    def __init__(self, callback) -> None:
        super().__init__()
        self._callback = callback

    def nativeEventFilter(self, eventType, message):
        if eventType in (b"windows_generic_MSG", "windows_generic_MSG"):
            from ctypes import wintypes

            msg = wintypes.MSG.from_address(int(message))
            if msg.message == self.WM_HOTKEY and msg.wParam == self.HOTKEY_ID:
                self._callback()
                return True, 0
        return False, 0


class _QuickSettingsShim:
    def __init__(self, push_fn) -> None:
        self._push = push_fn

    def sync_from_settings(self, _settings) -> None:
        self._push()


class _WebBridge(QObject):
    """QWebChannel bridge exposed as `channel.objects.bridge` in React."""

    stateUpdated = Signal(str)

    def __init__(self, win: WebIslandWindow) -> None:
        super().__init__(win)
        self._win = win

    @Slot()
    def onHoverEnter(self) -> None:
        self._win._on_web_hover_enter()

    @Slot()
    def onHoverLeave(self) -> None:
        self._win._on_web_hover_leave()

    @Slot()
    def toggleExpand(self) -> None:
        self._win.toggle_expand()

    @Slot()
    def collapse(self) -> None:
        self._win.collapse_island()

    @Slot(int)
    def setActiveCard(self, idx: int) -> None:
        self._win.switch_card(idx)

    @Slot()
    def activateVoice(self) -> None:
        self._win.leo_activate_requested.emit()

    @Slot(str)
    def sendCommand(self, text: str) -> None:
        self._win.leo_text_submitted.emit(text)

    @Slot(bool)
    def confirmAction(self, approved: bool) -> None:
        if approved:
            self._win.leo_confirm_requested.emit()
        else:
            self._win.leo_cancel_requested.emit()

    @Slot(str)
    def mediaControl(self, action: str) -> None:
        if action == "play_pause":
            self._win.media_play_pause_requested.emit()
        elif action == "next":
            self._win.media_next_requested.emit()
        elif action == "previous":
            self._win.media_prev_requested.emit()

    @Slot(int)
    def setVolume(self, level: int) -> None:
        self._win.volume_change_requested.emit(int(level))

    @Slot()
    def toggleMute(self) -> None:
        self._win.mute_toggle_requested.emit()

    @Slot(str)
    def setTheme(self, mode: str) -> None:
        self._win.set_theme_mode(mode)

    @Slot(str)
    def setVoiceGender(self, gender: str) -> None:
        self._win.set_leo_voice_gender(gender)

    @Slot(str, bool)
    def toggleSetting(self, key: str, val: bool) -> None:
        self._win._on_toggle_setting(key, val)

    @Slot()
    def dismissNotification(self) -> None:
        self._win._dismiss_notification()

    @Slot()
    def focusInput(self) -> None:
        self._win._focus_web_input()

    @Slot()
    def triggerVision(self) -> None:
        self._win.leo_vision_requested.emit()


class WebIslandWindow(QWidget):
    """Frameless transparent QWebEngineView hosting the React 3D Glassmorphism HUD."""

    volume_change_requested = Signal(int)
    mute_toggle_requested = Signal()
    media_play_pause_requested = Signal()
    media_next_requested = Signal()
    media_prev_requested = Signal()
    media_seek_requested = Signal(float)
    leo_activate_requested = Signal()
    leo_confirm_requested = Signal()
    leo_cancel_requested = Signal()
    leo_text_submitted = Signal(str)
    leo_vision_requested = Signal()
    leo_file_dropped = Signal(str)
    startup_toggle_requested = Signal(bool)

    SHADOW_PAD = 28

    def __init__(
        self,
        event_bus: IslandEventBus,
        settings_manager: SettingsManager,
        dist_index: Path,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._bus = event_bus
        self._settings_mgr = settings_manager
        self._settings = settings_manager.settings
        self._dist_index = dist_index

        self._active_card = 1  # LEO card
        self._hidden_by_user = False
        self._hidden_by_fullscreen = False
        self._latest_battery = BatteryData()
        self._latest_volume = VolumeData()
        self._latest_media = MediaData()
        self._latest_lyrics = LyricsData()
        self._latest_mic = MicData()
        self._latest_camera = CameraData()
        self._latest_network = NetworkData()
        self._latest_leo = LeoStatusData()
        self._latest_focus = FocusTimerData()
        self._latest_notif: NotificationData | None = None

        self._fsm = IslandStateMachine(on_transition=self._on_state_transition)
        self.quick_settings = _QuickSettingsShim(self._push_state)

        self._configure_window_flags()
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setAcceptDrops(True)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self._web = QWebEngineView(self)
        self._web.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self._web.setStyleSheet("background: transparent;")
        self._web.page().setBackgroundColor(Qt.GlobalColor.transparent)
        self._web.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)

        self._bridge = _WebBridge(self)
        self._channel = QWebChannel(self._web.page())
        self._channel.registerObject("bridge", self._bridge)
        self._web.page().setWebChannel(self._channel)
        self._web.loadFinished.connect(lambda _ok: self._push_state())
        self._web.setUrl(QUrl.fromLocalFile(str(self._dist_index.resolve())))
        layout.addWidget(self._web)

        self._geom_anim = QPropertyAnimation(self, b"geometry", self)
        self._geom_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._geom_anim.setDuration(260)

        self._setup_timers()
        self._connect_event_bus()
        self.setGeometry(self._target_rect_for_state(IslandState.COMPACT))

    def _configure_window_flags(self) -> None:
        flags = Qt.WindowType.FramelessWindowHint
        if not self._settings.show_in_taskbar:
            flags |= Qt.WindowType.Tool
        if self._settings.always_on_top:
            flags |= Qt.WindowType.WindowStaysOnTopHint
        self.setWindowFlags(flags)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        apply_island_window_effects(
            hwnd=int(self.winId()),
            enable_blur=False,
            show_in_taskbar=self._settings.show_in_taskbar,
            no_activate=False,
        )
        self._register_global_hotkey()

    def _register_global_hotkey(self) -> None:
        if sys.platform != "win32" or getattr(self, "_hotkey_registered", False):
            return
        try:
            import ctypes

            hwnd = int(self.winId())
            ok = 0
            for mods in (0x4003, 0x4005, 0x4006):
                ok = ctypes.windll.user32.RegisterHotKey(hwnd, _WinHotkeyFilter.HOTKEY_ID, mods, 0x4C)
                if ok:
                    break
            if ok:
                self._hotkey_registered = True
                self._hotkey_filter = _WinHotkeyFilter(self._on_global_hotkey)
                app = QApplication.instance()
                if app is not None:
                    app.installNativeEventFilter(self._hotkey_filter)
        except Exception:
            pass

    def _on_global_hotkey(self) -> None:
        self._active_card = 1
        self._fsm.expand()
        self._push_state()
        self.leo_activate_requested.emit()

    def _setup_timers(self) -> None:
        self._clock_timer = QTimer(self)
        self._clock_timer.setInterval(5000)
        self._clock_timer.timeout.connect(self._push_state)
        self._clock_timer.start()

        self._notif_timer = QTimer(self)
        self._notif_timer.setSingleShot(True)
        self._notif_timer.timeout.connect(self._dismiss_notification)

        self._leave_timer = QTimer(self)
        self._leave_timer.setSingleShot(True)
        self._leave_timer.timeout.connect(self._fsm.on_pointer_leave)

        self._auto_collapse_timer = QTimer(self)
        self._auto_collapse_timer.setSingleShot(True)
        self._auto_collapse_timer.timeout.connect(self._auto_collapse)

    def _connect_event_bus(self) -> None:
        self._bus.battery_updated.connect(self._on_battery)
        self._bus.volume_updated.connect(self._on_volume)
        self._bus.media_updated.connect(self._on_media)
        self._bus.lyrics_updated.connect(self._on_lyrics)
        self._bus.mic_updated.connect(self._on_mic)
        self._bus.camera_updated.connect(self._on_camera)
        self._bus.network_updated.connect(self._on_network)
        self._bus.leo_updated.connect(self._on_leo)
        self._bus.focus_updated.connect(self._on_focus)
        self._bus.notification_received.connect(self._on_notification)
        self._bus.fullscreen_changed.connect(self._on_fullscreen_changed)

    def _target_screen_geometry(self) -> QRect:
        screens = QGuiApplication.screens()
        if not screens:
            return QRect(0, 0, 1920, 1080)
        idx = max(0, min(self._settings.monitor_index, len(screens) - 1))
        return screens[idx].geometry()

    def _target_rect_for_state(self, state: IslandState) -> QRect:
        has_media = bool(self._latest_media.available and self._latest_media.title)
        if state in (IslandState.EXPANDED, IslandState.INTERACTIVE):
            w, h = 436, 214
        elif state == IslandState.NOTIFICATION:
            w, h = 390, 76
        elif state == IslandState.HOVER:
            w, h = 276, 46
        else:
            w, h = (248 if has_media else 232), 36

        full_w = w + self.SHADOW_PAD * 2
        full_h = h + self.SHADOW_PAD * 2
        scr = self._target_screen_geometry()
        x = scr.x() + (scr.width() - full_w) // 2
        y = scr.y() + max(2, self._settings.top_margin - 8)
        return QRect(x, y, full_w, full_h)

    def _on_state_transition(self, _old: IslandState, new: IslandState) -> None:
        target = self._target_rect_for_state(new)
        self._geom_anim.stop()
        self._geom_anim.setStartValue(self.geometry())
        self._geom_anim.setEndValue(target)
        self._geom_anim.start()
        self._push_state()

    def _push_state(self) -> None:
        now = datetime.now()
        payload = {
            "state": self._fsm.state.value,
            "activeCard": self._active_card,
            "timeStr": now.strftime("%I:%M").lstrip("0"),
            "dateStr": now.strftime("%a, %b %d"),
            "battery": {
                "available": self._latest_battery.available,
                "percent": self._latest_battery.percent,
                "plugged_in": self._latest_battery.plugged_in,
                "status_text": self._latest_battery.status_text,
            },
            "volume": {
                "available": self._latest_volume.available,
                "level": self._latest_volume.level,
                "muted": self._latest_volume.muted,
            },
            "media": {
                "available": self._latest_media.available,
                "is_playing": self._latest_media.is_playing,
                "title": self._latest_media.title,
                "artist": self._latest_media.artist,
                "app_name": self._latest_media.app_name,
            },
            "lyrics": {
                "has_lyrics": self._latest_lyrics.has_lyrics,
                "current_line": self._latest_lyrics.current_line,
            },
            "mic": {"in_use": self._latest_mic.in_use},
            "camera": {"in_use": self._latest_camera.in_use},
            "network": {
                "is_downloading": self._latest_network.is_downloading,
                "speed_str": self._latest_network.speed_str,
            },
            "leo": {
                "connected": self._latest_leo.connected,
                "state": self._latest_leo.state.value,
                "status_text": self._latest_leo.status_text,
                "response_text": self._latest_leo.response_text,
                "active_tool": self._latest_leo.active_tool,
                "pending_confirmation": getattr(self._latest_leo, "pending_confirmation", ""),
            },
            "focus": {
                "active": self._latest_focus.active,
                "label": self._latest_focus.label,
                "remaining_sec": self._latest_focus.remaining_sec,
                "total_sec": self._latest_focus.total_sec,
            },
            "notification": (
                {
                    "title": self._latest_notif.title,
                    "message": self._latest_notif.message,
                    "app_name": self._latest_notif.app_name,
                }
                if self._latest_notif
                else None
            ),
            "settings": {
                "theme_color_mode": getattr(self._settings, "theme_color_mode", "liquid_glass"),
                "leo_voice_gender": getattr(self._settings, "leo_voice_gender", "male"),
                "always_on_top": self._settings.always_on_top,
                "do_not_disturb": self._settings.do_not_disturb,
                "hide_in_fullscreen": self._settings.hide_in_fullscreen,
                "start_with_windows": self._settings.start_with_windows,
            },
        }
        self._bridge.stateUpdated.emit(json.dumps(payload))

    # Event bus handlers
    def _on_battery(self, data: BatteryData) -> None:
        self._latest_battery = data
        self._push_state()

    def _on_volume(self, data: VolumeData) -> None:
        self._latest_volume = data
        self._push_state()

    def _on_media(self, data: MediaData) -> None:
        self._latest_media = data
        if self._fsm.state == IslandState.COMPACT:
            self.setGeometry(self._target_rect_for_state(IslandState.COMPACT))
        self._push_state()

    def _on_lyrics(self, data: LyricsData) -> None:
        self._latest_lyrics = data
        self._push_state()

    def _on_mic(self, data: MicData) -> None:
        self._latest_mic = data
        self._push_state()

    def _on_camera(self, data: CameraData) -> None:
        self._latest_camera = data
        self._push_state()

    def _on_network(self, data: NetworkData) -> None:
        self._latest_network = data
        self._push_state()

    def _on_leo(self, data: LeoStatusData) -> None:
        self._latest_leo = data
        if getattr(data, "pending_confirmation", ""):
            self._active_card = 1
            self._fsm.expand()
        self._push_state()

    def _on_focus(self, data: FocusTimerData) -> None:
        self._latest_focus = data
        self._push_state()

    def dragEnterEvent(self, event) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:
        urls = event.mimeData().urls()
        if urls:
            local = urls[0].toLocalFile()
            if local:
                self._active_card = 1
                self._fsm.expand()
                self._push_state()
                self.leo_file_dropped.emit(local)
            event.acceptProposedAction()

    def _on_notification(self, item: NotificationData) -> None:
        if self._settings.do_not_disturb:
            return
        self._latest_notif = item
        if self._fsm.show_notification():
            self._notif_timer.start(item.duration_ms or self._settings.notification_duration_ms)
        self._push_state()

    def _dismiss_notification(self) -> None:
        self._notif_timer.stop()
        self._fsm.dismiss_notification()
        self._push_state()

    def _on_fullscreen_changed(self, is_fs: bool) -> None:
        self._hidden_by_fullscreen = bool(is_fs and self._settings.hide_in_fullscreen)
        should_show = not self._hidden_by_user and not self._hidden_by_fullscreen
        if should_show and not self.isVisible():
            self.show()
        elif not should_show and self.isVisible():
            self.hide()

    # Interaction handlers
    def _on_web_hover_enter(self) -> None:
        self._leave_timer.stop()
        self._auto_collapse_timer.stop()
        self._fsm.on_pointer_enter()

    def _on_web_hover_leave(self) -> None:
        self._leave_timer.start(self._settings.hover_collapse_delay_ms)
        if self._fsm.state in (IslandState.EXPANDED, IslandState.INTERACTIVE):
            self._auto_collapse_timer.start(6500)

    def _auto_collapse(self) -> None:
        if not self._web.hasFocus() and self._fsm.state in (IslandState.EXPANDED, IslandState.INTERACTIVE):
            self._fsm.collapse()

    def _focus_web_input(self) -> None:
        self._auto_collapse_timer.stop()
        self.activateWindow()
        self._web.setFocus()

    def set_user_visible(self, visible: bool) -> None:
        self._hidden_by_user = not visible
        if visible:
            self.show()
        else:
            self.hide()

    def toggle_expand(self) -> None:
        self._fsm.on_click_toggle()

    def collapse_island(self) -> None:
        self._fsm.collapse()

    def switch_card(self, idx: int) -> None:
        self._active_card = max(0, min(4, int(idx)))
        self._push_state()

    def set_theme_mode(self, mode: str) -> None:
        self._settings_mgr.update(theme_color_mode=mode)
        self._push_state()

    def set_leo_voice_gender(self, gender: str) -> None:
        g = "female" if str(gender).lower().strip() == "female" else "male"
        self._settings_mgr.update(
            leo_voice_gender=g,
            leo_live_voice="Leda" if g == "female" else "Charon",
            leo_tts_voice="en-IN-NeerjaNeural" if g == "female" else "en-IN-PrabhatNeural",
        )
        self._push_state()

    def set_always_on_top(self, enabled: bool) -> None:
        self._settings_mgr.update(always_on_top=enabled)
        was_vis = self.isVisible()
        self._configure_window_flags()
        if was_vis:
            self.show()
        self._push_state()

    def _on_toggle_setting(self, key: str, val: bool) -> None:
        if key == "always_on_top":
            self.set_always_on_top(val)
        elif key == "do_not_disturb":
            self._settings_mgr.update(do_not_disturb=val)
            self._push_state()
        elif key == "hide_in_fullscreen":
            self._settings_mgr.update(hide_in_fullscreen=val)
            if not val:
                self._hidden_by_fullscreen = False
                self.set_user_visible(not self._hidden_by_user)
            self._push_state()
        elif key == "start_with_windows":
            self.startup_toggle_requested.emit(val)

    def reposition_to_monitor(self, monitor_index: int | None = None) -> None:
        if monitor_index is not None:
            self._settings_mgr.update(monitor_index=monitor_index)
        self.setGeometry(self._target_rect_for_state(self._fsm.state))

    def trigger_click_shimmer(self) -> None:
        pass

    def trigger_charging_animation(self, _pct: int | None = None) -> None:
        self._push_state()

    def cleanup(self) -> None:
        if getattr(self, "_hotkey_registered", False):
            try:
                import ctypes

                ctypes.windll.user32.UnregisterHotKey(int(self.winId()), _WinHotkeyFilter.HOTKEY_ID)
                app = QApplication.instance()
                if app is not None and getattr(self, "_hotkey_filter", None) is not None:
                    app.removeNativeEventFilter(self._hotkey_filter)
            except Exception:
                pass
            self._hotkey_registered = False
        self._clock_timer.stop()
        self._notif_timer.stop()
        self._leave_timer.stop()
        self._auto_collapse_timer.stop()
