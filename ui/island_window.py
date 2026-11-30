"""Main frameless obsidian-glass Dynamic Island window with Live Activity carousel."""

from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import (
    Property,
    QAbstractNativeEventFilter,
    QEasingCurve,
    QEvent,
    QParallelAnimationGroup,
    QPointF,
    QPropertyAnimation,
    QRect,
    QRectF,
    QSize,
    Qt,
    QTimer,
    Signal,
)
from PySide6.QtGui import QColor, QGuiApplication, QKeyEvent, QMouseEvent, QPainter, QWheelEvent
from PySide6.QtWidgets import (
    QAbstractButton,
    QAbstractSlider,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from animations.animator import IslandAnimator
from animations.slide_stack import SlidingStackedWidget
from assets.icons import render_icon_pixmap
from config.settings import SettingsManager
from core.event_bus import (
    AppActivityData,
    BatteryData,
    BuildTaskData,
    CallData,
    CameraData,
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
from modules.notification_module import NotificationModule
from services.windows_dwm import apply_island_window_effects
from ui.charging_hud_widget import ChargingHUDWidget
from ui.glass_renderer import GlassRenderParams, paint_glass_pill
from ui.incoming_call_widget import IncomingCallWidget
from ui.live_cards import (
    ActivitySpectrumCard,
    LeoVoiceCard,
    MediaPlaybackCard,
    QuickControlsCard,
    SystemRingsCard,
)
from ui.pixel_pal import PixelPalWidget
from ui.theme import PALETTE, build_glass_stylesheet
from ui.widgets import (
    AlbumArtBadge,
    AnimatedWaveformWidget,
    CompactBatteryWidget,
    CompactTimeWidget,
    EqualizerBarsWidget,
    PageIndicatorDots,
    PillSliderWidget,
    ScrubberBarWidget,
)


class DynamicStackedWidget(QStackedWidget):
    """Stacked widget whose size hint dynamically tracks ONLY the active page."""

    def minimumSizeHint(self) -> QSize:
        cur = self.currentWidget()
        if cur is None:
            return QSize(0, 0)
        hint = cur.minimumSizeHint()
        if hint.isValid() and hint.height() > 0:
            return hint
        if cur.minimumHeight() > 0:
            return QSize(max(0, cur.minimumWidth()), cur.minimumHeight())
        return cur.sizeHint() if cur.sizeHint().isValid() else QSize(0, 0)

    def sizeHint(self) -> QSize:
        cur = self.currentWidget()
        if cur is None:
            return QSize(0, 0)
        hint = cur.sizeHint()
        if hint.isValid() and hint.height() > 0:
            return hint
        if cur.minimumHeight() > 0:
            return QSize(max(0, cur.minimumWidth()), cur.minimumHeight())
        return cur.minimumSizeHint() if cur.minimumSizeHint().isValid() else QSize(0, 0)


class _WinHotkeyFilter(QAbstractNativeEventFilter):
    """Native Windows WM_HOTKEY listener for global LEO voice activation."""

    WM_HOTKEY = 0x0312
    HOTKEY_ID = 0x4C45

    def __init__(self, callback) -> None:
        super().__init__()
        self._callback = callback

    def nativeEventFilter(self, eventType, message):
        if eventType == b"windows_generic_MSG" or eventType == "windows_generic_MSG":
            import ctypes
            from ctypes import wintypes

            msg = wintypes.MSG.from_address(int(message))
            if msg.message == self.WM_HOTKEY and msg.wParam == self.HOTKEY_ID:
                self._callback()
                return True, 0
        return False, 0


class DynamicIslandWindow(QWidget):
    """Floating top-center Apple Dynamic Island-inspired Windows Glass HUD."""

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
    startup_toggle_requested = Signal(bool)

    SHADOW_PAD = 12

    def __init__(
        self,
        event_bus: IslandEventBus,
        settings_manager: SettingsManager,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._bus = event_bus
        self._settings_mgr = settings_manager
        self._settings = settings_manager.settings

        # Animated visual properties
        self._corner_radius: float = 18.0
        self._glow_intensity: float = 0.28
        self._glow_pulse: float = 0.0
        self._shimmer_phase: float = -1.0
        self._breath_phase: float = 0.0
        self._leo_phase: float = 0.0
        self._cursor_pos: QPointF | None = None
        self._magnetic_offset: QPointF = QPointF(0.0, 0.0)
        self._accent_color: QColor | None = None
        self._card_wash_color: QColor | None = None
        self._leo_active: bool = False
        self._hidden_by_user: bool = False
        self._hidden_by_fullscreen: bool = False
        self._shimmer_group: QParallelAnimationGroup | None = None
        self._wheel_accum: int = 0
        self._last_wheel_tick: float = 0.0

        # Latest cached telemetry for compact/hover pill
        self._latest_battery = BatteryData()
        self._latest_media = MediaData()
        self._latest_mic = MicData()
        self._latest_camera = CameraData()
        self._latest_network = NetworkData()
        self._latest_lyrics = LyricsData()
        self._latest_build_task = BuildTaskData()
        self._latest_leo = LeoStatusData()

        self._fsm = IslandStateMachine(on_transition=self._on_state_transition)
        self._animator = IslandAnimator(self, self)

        self._configure_window_flags()
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setMouseTracking(True)
        self.setStyleSheet(build_glass_stylesheet())

        self._build_ui()
        self._setup_timers()
        self._connect_event_bus()

        self.setGeometry(self._target_rect_for_state(IslandState.COMPACT))

    def minimumSizeHint(self) -> QSize:
        return QSize(0, 0)

    def sizeHint(self) -> QSize:
        return self._target_size_for_state(self._fsm.state)

    # ------------------------------------------------------------------
    # Qt Properties animated by IslandAnimator & Interaction
    # ------------------------------------------------------------------
    def _get_glow_pulse(self) -> float:
        return self._glow_pulse

    def _set_glow_pulse(self, value: float) -> None:
        self._glow_pulse = float(value)
        self.update()

    glowPulse = Property(float, _get_glow_pulse, _set_glow_pulse)

    def _get_shimmer_phase(self) -> float:
        return self._shimmer_phase

    def _set_shimmer_phase(self, value: float) -> None:
        self._shimmer_phase = float(value)
        self.update()

    shimmerPhase = Property(float, _get_shimmer_phase, _set_shimmer_phase)

    def trigger_click_shimmer(self) -> None:
        """Trigger an energetic liquid glowing splash and sweeping shine wave."""
        if self._shimmer_group is not None:
            self._shimmer_group.stop()

        group = QParallelAnimationGroup(self)

        pulse_anim = QPropertyAnimation(self, b"glowPulse", self)
        pulse_anim.setDuration(460)
        pulse_anim.setStartValue(1.0)
        pulse_anim.setEndValue(0.0)
        pulse_anim.setEasingCurve(QEasingCurve.Type.OutCubic)

        sweep_anim = QPropertyAnimation(self, b"shimmerPhase", self)
        sweep_anim.setDuration(420)
        sweep_anim.setStartValue(-0.3)
        sweep_anim.setEndValue(1.3)
        sweep_anim.setEasingCurve(QEasingCurve.Type.OutQuad)

        group.addAnimation(pulse_anim)
        group.addAnimation(sweep_anim)
        self._shimmer_group = group
        group.start()

    # ------------------------------------------------------------------
    # Qt Properties animated by IslandAnimator
    # ------------------------------------------------------------------
    def _get_corner_radius(self) -> float:
        return self._corner_radius

    def _set_corner_radius(self, value: float) -> None:
        self._corner_radius = float(value)
        self.update()

    cornerRadius = Property(float, _get_corner_radius, _set_corner_radius)

    def _get_glow_intensity(self) -> float:
        return self._glow_intensity

    def _set_glow_intensity(self, value: float) -> None:
        self._glow_intensity = float(value)
        self.update()

    glowIntensity = Property(float, _get_glow_intensity, _set_glow_intensity)

    # ------------------------------------------------------------------
    # Window Setup & Native Windows DWM Integration
    # ------------------------------------------------------------------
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
            enable_blur=self._settings.enable_dwm_blur,
            show_in_taskbar=self._settings.show_in_taskbar,
            no_activate=False,
        )
        self._register_global_hotkey()

    def _register_global_hotkey(self) -> None:
        import sys
        if sys.platform != "win32" or getattr(self, "_hotkey_registered", False):
            return
        try:
            import ctypes
            from PySide6.QtWidgets import QApplication

            # Try Ctrl+Alt+L (0x4003), then Alt+Shift+L (0x4005), then Ctrl+Shift+L (0x4006)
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
        self.trigger_click_shimmer()
        self._fsm.expand()
        try:
            self.switch_card(self._cards.index(self.leo_card))
        except Exception:
            pass
        self.leo_activate_requested.emit()

    def _target_screen_geometry(self) -> QRect:
        screens = QGuiApplication.screens()
        if not screens:
            return QRect(0, 0, 1920, 1080)
        idx = max(0, min(self._settings.monitor_index, len(screens) - 1))
        return screens[idx].geometry()

    def reposition_to_monitor(self, monitor_index: int | None = None) -> None:
        if monitor_index is not None:
            self._settings_mgr.update(monitor_index=monitor_index)
        self._animator.morph_to(
            target_rect=self._target_rect_for_state(self._fsm.state),
            target_radius=self._target_radius_for_state(self._fsm.state),
            target_glow=self._glow_intensity,
            expanding=False,
            duration_ms=260,
        )

    # ------------------------------------------------------------------
    # UI Construction (Compact, Hover, Notification, 5-Card Live Carousel)
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(
            self.SHADOW_PAD, self.SHADOW_PAD, self.SHADOW_PAD, self.SHADOW_PAD
        )
        outer.setSpacing(0)

        self._content_stack = DynamicStackedWidget(self)
        self._content_stack.setMouseTracking(True)
        self._opacity_fx = QGraphicsOpacityEffect(self._content_stack)
        self._opacity_fx.setOpacity(1.0)
        self._content_stack.setGraphicsEffect(self._opacity_fx)
        outer.addWidget(self._content_stack)

        self._compact_page = self._build_compact_page()
        self._hover_page = self._build_hover_page()
        self._notification_module = NotificationModule(self)
        self._notification_module.dismiss_requested.connect(self._dismiss_notification)
        self._expanded_page = self._build_expanded_carousel_page()

        self._compact_page.setFixedHeight(36)
        self._hover_page.setFixedHeight(46)
        self._notification_module.setFixedHeight(76)
        self._expanded_page.setFixedHeight(200)

        self._call_widget = IncomingCallWidget(self)
        self._call_widget.setFixedHeight(76)
        self._call_widget.accept_requested.connect(self._on_call_accepted)
        self._call_widget.decline_requested.connect(self._on_call_declined)

        self._charging_hud = ChargingHUDWidget(self)
        self._charging_hud.setFixedHeight(46)

        self._content_stack.addWidget(self._compact_page)
        self._content_stack.addWidget(self._hover_page)
        self._content_stack.addWidget(self._notification_module)
        self._content_stack.addWidget(self._expanded_page)
        self._content_stack.addWidget(self._call_widget)
        self._content_stack.addWidget(self._charging_hud)
        self._content_stack.setCurrentIndex(0)

    def _build_compact_page(self) -> QWidget:
        page = QWidget(self)
        page.setMouseTracking(True)
        lay = QHBoxLayout(page)
        lay.setContentsMargins(12, 0, 12, 0)
        lay.setSpacing(8)

        # Standard mode widgets (dot + clock)
        self._compact_dot = QLabel()
        self._compact_dot.setFixedSize(8, 8)
        self._compact_dot.setStyleSheet(
            f"background-color: {PALETTE.accent_green}; border-radius: 4px;"
        )
        self._compact_dot.setVisible(False)

        self._compact_clock = CompactTimeWidget(page)

        # Media mode widgets (album squircle + title + equalizer)
        self._compact_art = AlbumArtBadge(size=22, corner_radius=6.0, parent=page)
        self._compact_art.setVisible(False)

        self._compact_title = QLabel("")
        self._compact_title.setObjectName("ClockCompact")
        self._compact_title.setVisible(False)

        self._compact_equalizer = EqualizerBarsWidget(count=3, bar_width=2.5, height=14, parent=page)
        self._compact_equalizer.setVisible(False)

        self._compact_wave = AnimatedWaveformWidget(page)
        self._compact_wave.setFixedSize(28, 16)
        self._compact_wave.setVisible(False)

        self._compact_mic_dot = QLabel()
        self._compact_mic_dot.setFixedSize(8, 8)
        self._compact_mic_dot.setStyleSheet(
            f"background-color: {PALETTE.accent_orange}; border-radius: 4px;"
        )
        self._compact_mic_dot.setVisible(False)

        # Apple-style camera privacy dot (emerald green)
        self._compact_cam_dot = QLabel()
        self._compact_cam_dot.setFixedSize(8, 8)
        self._compact_cam_dot.setStyleSheet(
            f"background-color: {PALETTE.accent_green}; border-radius: 4px;"
        )
        self._compact_cam_dot.setVisible(False)

        # Live download speed badge
        self._compact_download_pill = QLabel("")
        self._compact_download_pill.setObjectName("PillBadge")
        self._compact_download_pill.setVisible(False)

        # Center "Leo" brand badge
        self._compact_leo_badge = QLabel("Leo", page)
        self._compact_leo_badge.setObjectName("PillCenterLeo")
        self._compact_leo_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._compact_leo_badge.setCursor(Qt.CursorShape.PointingHandCursor)
        self._compact_leo_badge.mousePressEvent = lambda e: self.trigger_click_shimmer()

        # Interactive OLED Pixel Pal companion
        self._pixel_pal = PixelPalWidget(page)
        self._pixel_pal.clicked.connect(self.trigger_click_shimmer)

        # Apple-style graphical battery capsule with live proportional fill & charging bolt
        self._compact_battery = CompactBatteryWidget(page)
        self._compact_right = self._compact_battery

        lay.addWidget(self._compact_dot)
        lay.addWidget(self._compact_clock)
        lay.addWidget(self._compact_art)
        lay.addWidget(self._compact_title)
        lay.addStretch(1)
        lay.addWidget(self._compact_leo_badge)
        lay.addStretch(1)
        lay.addWidget(self._compact_wave)
        lay.addWidget(self._compact_equalizer)
        lay.addWidget(self._pixel_pal)
        lay.addWidget(self._compact_download_pill)
        lay.addWidget(self._compact_cam_dot)
        lay.addWidget(self._compact_mic_dot)
        lay.addWidget(self._compact_battery)
        return page

    def _build_hover_page(self) -> QWidget:
        page = QWidget(self)
        page.setMouseTracking(True)
        lay = QHBoxLayout(page)
        lay.setContentsMargins(14, 0, 14, 0)
        lay.setSpacing(10)

        self._hover_icon = QLabel()
        self._hover_icon.setFixedSize(20, 20)
        self._hover_icon.setPixmap(render_icon_pixmap("leo", 18, PALETTE.accent_amber))

        self._hover_art = AlbumArtBadge(size=26, corner_radius=7.0, parent=page)
        self._hover_art.setVisible(False)

        meta = QVBoxLayout()
        meta.setSpacing(1)
        self._hover_primary = QLabel("Dynamic Island")
        self._hover_primary.setObjectName("TitleLabel")
        self._hover_secondary = QLabel("Click to expand")
        self._hover_secondary.setObjectName("SubtitleLabel")
        meta.addWidget(self._hover_primary)
        meta.addWidget(self._hover_secondary)

        self._hover_equalizer = EqualizerBarsWidget(count=4, bar_width=2.8, height=16, parent=page)
        self._hover_equalizer.setVisible(False)

        lay.addWidget(self._hover_icon)
        lay.addWidget(self._hover_art)
        lay.addLayout(meta, 1)
        lay.addWidget(self._hover_equalizer)
        return page

    def _build_expanded_carousel_page(self) -> QWidget:
        page = QWidget(self)
        page.setMouseTracking(True)
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 10)
        lay.setSpacing(2)

        self.carousel = SlidingStackedWidget(page)

        # 5 Live Activity cards styled after the reference showcase
        self.rings_card = SystemRingsCard(page)
        self.leo_card = LeoVoiceCard(page)
        self.media_card = MediaPlaybackCard(page)
        self.spectrum_card = ActivitySpectrumCard(page)
        self.quick_settings = QuickControlsCard(self._settings, page)

        self.leo_card.voice_activate_requested.connect(self.leo_activate_requested.emit)
        self.leo_card.confirm_clicked.connect(self.leo_confirm_requested.emit)
        self.leo_card.cancel_clicked.connect(self.leo_cancel_requested.emit)
        self.leo_card.text_command_submitted.connect(self.leo_text_submitted.emit)
        self.leo_card.input_focused.connect(self._allow_text_input_focus)
        self.media_card.play_pause_clicked.connect(self.media_play_pause_requested.emit)
        self.media_card.next_clicked.connect(self.media_next_requested.emit)
        self.media_card.prev_clicked.connect(self.media_prev_requested.emit)
        self.media_card.seek_requested.connect(self.media_seek_requested.emit)
        self.media_card.volume_changed.connect(self.volume_change_requested.emit)
        self.media_card.mute_clicked.connect(self.mute_toggle_requested.emit)
        self.quick_settings.always_on_top_toggled.connect(self.set_always_on_top)
        self.quick_settings.dnd_toggled.connect(self._on_dnd_toggled)
        self.quick_settings.fullscreen_hide_toggled.connect(self._on_fs_hide_toggled)
        self.quick_settings.startup_toggled.connect(self.startup_toggle_requested.emit)
        self.quick_settings.theme_selected.connect(self.set_theme_mode)
        self.quick_settings.voice_gender_selected.connect(self.set_leo_voice_gender)

        self._cards = [
            self.rings_card,
            self.leo_card,
            self.media_card,
            self.spectrum_card,
            self.quick_settings,
        ]
        for card in self._cards:
            self.carousel.addWidget(card)

        self.page_dots = PageIndicatorDots(count=len(self._cards), parent=page)
        self.page_dots.page_selected.connect(self.switch_card)
        self.carousel.slide_started.connect(self._on_card_changed)

        lay.addWidget(self.carousel, 1)
        lay.addWidget(self.page_dots)
        return page

    def switch_card(self, index: int) -> None:
        self.carousel.slide_to_index(index)

    def _on_card_changed(self, index: int) -> None:
        self.page_dots.set_active_index(index)
        if 0 <= index < len(self._cards):
            self._card_wash_color = getattr(self._cards[index], "wash_color", None)
            self.update()

    # ------------------------------------------------------------------
    # Timers & Event Bus Wiring
    # ------------------------------------------------------------------
    def _setup_timers(self) -> None:
        self._ambient_timer = QTimer(self)
        self._ambient_timer.setInterval(33)
        self._ambient_timer.timeout.connect(self._tick_ambient)
        if self._settings.enable_breathing_glow:
            self._ambient_timer.start()

        self._compact_clock_timer = QTimer(self)
        self._compact_clock_timer.setInterval(1000)
        self._compact_clock_timer.timeout.connect(self._refresh_compact_bar)
        self._compact_clock_timer.start()
        self._refresh_compact_bar()

        self._notif_timer = QTimer(self)
        self._notif_timer.setSingleShot(True)
        self._notif_timer.timeout.connect(self._dismiss_notification)

        self._charging_timer = QTimer(self)
        self._charging_timer.setSingleShot(True)
        self._charging_timer.timeout.connect(self._dismiss_charging)

        self._leave_timer = QTimer(self)
        self._leave_timer.setSingleShot(True)
        self._leave_timer.timeout.connect(self._handle_debounced_leave)

        self._expanded_auto_collapse_timer = QTimer(self)
        self._expanded_auto_collapse_timer.setSingleShot(True)
        self._expanded_auto_collapse_timer.timeout.connect(self._auto_collapse_if_inactive)

    def _connect_event_bus(self) -> None:
        self._bus.battery_updated.connect(self._on_battery)
        self._bus.volume_updated.connect(self._on_volume)
        self._bus.media_updated.connect(self._on_media)
        self._bus.mic_updated.connect(self._on_mic)
        self._bus.camera_updated.connect(self._on_camera)
        self._bus.network_updated.connect(self._on_network)
        self._bus.lyrics_updated.connect(self._on_lyrics)
        self._bus.build_task_updated.connect(self._on_build_task)
        self._bus.leo_updated.connect(self._on_leo)
        self._bus.notification_received.connect(self._on_notification)
        self._bus.call_updated.connect(self._on_call)
        self._bus.app_activity_updated.connect(self._on_app_activity)
        self._bus.fullscreen_changed.connect(self._on_fullscreen_changed)

    def _tick_ambient(self) -> None:
        if not self.isVisible():
            return
        self._breath_phase = (self._breath_phase + 0.0045) % 1.0
        self.update()

    # ------------------------------------------------------------------
    # State Transitions & Geometry Calculations (Exact Reference Super-Pill)
    # ------------------------------------------------------------------
    def _target_size_for_state(self, state: IslandState) -> QSize:
        s = self._settings
        has_media = bool(self._latest_media.available and self._latest_media.title)
        if state == IslandState.COMPACT:
            w = 240 if has_media else max(224, s.compact_width)
            return QSize(w, 36)
        if state == IslandState.HOVER:
            w = 270 if has_media else 240
            return QSize(w, 46)
        if state == IslandState.NOTIFICATION:
            return QSize(s.notification_width, s.notification_height)
        if state == IslandState.CALL:
            return QSize(350, 76)
        if state == IslandState.CHARGING:
            return QSize(276, 46)
        return QSize(s.expanded_width, s.expanded_max_height)

    def _target_radius_for_state(self, state: IslandState) -> float:
        if state == IslandState.COMPACT:
            return 18.0
        if state in (IslandState.HOVER, IslandState.CHARGING):
            return 23.0
        if state in (IslandState.NOTIFICATION, IslandState.CALL):
            return 26.0
        return 36.0  # Signature smooth super-pill radius from reference

    def _target_glow_for_state(self, state: IslandState) -> float:
        return {
            IslandState.COMPACT: 0.26,
            IslandState.HOVER: 0.48,
            IslandState.NOTIFICATION: 0.62,
            IslandState.CALL: 0.68,
            IslandState.CHARGING: 0.65,
            IslandState.EXPANDED: 0.44,
            IslandState.INTERACTIVE: 0.52,
        }.get(state, 0.28)

    def _target_rect_for_state(self, state: IslandState) -> QRect:
        return IslandAnimator.centered_top_rect(
            screen_geometry=self._target_screen_geometry(),
            size=self._target_size_for_state(state),
            top_margin=self._settings.top_margin,
            shadow_pad=self.SHADOW_PAD,
        )

    def _on_state_transition(self, old: IslandState, new: IslandState) -> None:
        page_index = {
            IslandState.COMPACT: 0,
            IslandState.HOVER: 1,
            IslandState.NOTIFICATION: 2,
            IslandState.EXPANDED: 3,
            IslandState.INTERACTIVE: 3,
            IslandState.CALL: 4,
            IslandState.CHARGING: 5,
        }[new]

        expanding = new in (
            IslandState.HOVER,
            IslandState.NOTIFICATION,
            IslandState.CALL,
            IslandState.CHARGING,
            IslandState.EXPANDED,
            IslandState.INTERACTIVE,
        ) and old in (IslandState.COMPACT, IslandState.HOVER)

        if new == IslandState.CALL:
            self._accent_color = QColor(34, 197, 94)
            self._card_wash_color = QColor(34, 197, 94, 120)
            self.trigger_click_shimmer()
        elif new == IslandState.CHARGING:
            self._accent_color = QColor(34, 197, 94)
            self._card_wash_color = QColor(16, 185, 129, 100)
            self.trigger_click_shimmer()
        elif new in (IslandState.EXPANDED, IslandState.INTERACTIVE):
            # Prioritize media card if active
            if self._latest_media.available and self._latest_media.title:
                try:
                    media_idx = self._cards.index(self.media_card)
                    self.carousel.setCurrentIndex(media_idx)
                    self.page_dots.set_active_index(media_idx)
                except Exception:
                    pass
            idx = self.carousel.currentIndex()
            self._card_wash_color = getattr(self._cards[idx], "wash_color", None)
            self._notif_timer.stop()
        else:
            self._card_wash_color = None

        self._content_stack.setCurrentIndex(page_index)
        self._animator.animate_content_opacity(self._opacity_fx, 0.22, 1.0, duration_ms=190)
        self._animator.morph_to(
            target_rect=self._target_rect_for_state(new),
            target_radius=self._target_radius_for_state(new),
            target_glow=self._target_glow_for_state(new),
            expanding=expanding,
        )

    # ------------------------------------------------------------------
    # Telemetry Handlers
    # ------------------------------------------------------------------
    def _refresh_compact_bar(self) -> None:
        now = datetime.now().strftime("%I:%M").lstrip("0")

        is_playing = bool(self._latest_media.available and self._latest_media.is_playing)
        has_media = bool(self._latest_media.available and self._latest_media.title)

        # React with dynamic companion
        self._pixel_pal.set_music_mode(is_playing)

        if is_playing or has_media:
            self._pixel_pal.setVisible(False)
            self._compact_leo_badge.setVisible(False)
            self._compact_dot.setVisible(False)
            self._compact_clock.setVisible(False)
            self._compact_art.setVisible(True)
            self._compact_art.set_thumbnail_bytes(self._latest_media.thumbnail_bytes)
            self._compact_title.setVisible(True)

            if self._latest_lyrics.has_lyrics and self._latest_lyrics.current_line and is_playing:
                lyrics_snippet = self._latest_lyrics.current_line
                self._compact_title.setText(
                    f"♪ {lyrics_snippet[:16]}" + ("…" if len(lyrics_snippet) > 16 else "")
                )
            else:
                self._compact_title.setText(
                    self._latest_media.title[:15] + ("…" if len(self._latest_media.title) > 15 else "")
                )

            self._compact_equalizer.setVisible(True)
            self._compact_equalizer.set_active(is_playing, PALETTE.accent_ice)
            self._compact_battery.setVisible(False)

            self._hover_icon.setVisible(False)
            self._hover_art.setVisible(True)
            self._hover_art.set_thumbnail_bytes(self._latest_media.thumbnail_bytes)
            self._hover_primary.setText(
                self._latest_media.title[:20] + ("…" if len(self._latest_media.title) > 20 else "")
            )
            if self._latest_lyrics.has_lyrics and self._latest_lyrics.current_line and is_playing:
                self._hover_secondary.setText(f"♪ {self._latest_lyrics.current_line[:24]}")
            else:
                self._hover_secondary.setText(
                    self._latest_media.artist[:18] + ("…" if len(self._latest_media.artist) > 18 else "")
                )
            self._hover_equalizer.setVisible(True)
            self._hover_equalizer.set_active(is_playing, PALETTE.accent_ice)
        elif self._leo_active:
            self._compact_leo_badge.setVisible(True)
            self._compact_leo_badge.setText("Leo ✦")
            self._compact_dot.setVisible(True)
            self._compact_clock.setVisible(False)
            self._compact_art.setVisible(False)
            self._compact_title.setVisible(True)
            self._compact_title.setText(self._latest_leo.status_text[:15])
            self._compact_wave.setVisible(True)
            self._compact_wave.set_active(True, self._accent_color or PALETTE.accent_amber)
            self._compact_equalizer.setVisible(False)
            self._compact_equalizer.set_active(False)
            self._compact_battery.setVisible(False)

            self._hover_icon.setVisible(True)
            self._hover_art.setVisible(False)
            self._hover_primary.setText(self._latest_leo.status_text)
            self._hover_secondary.setText(
                self._latest_leo.response_text[:34] if self._latest_leo.response_text else "LEO AI Assistant"
            )
            self._hover_equalizer.setVisible(False)
            self._hover_equalizer.set_active(False)
        else:
            self._pixel_pal.setVisible(False)
            self._compact_wave.setVisible(False)
            self._compact_wave.set_active(False)
            self._compact_leo_badge.setVisible(True)
            self._compact_leo_badge.setText("Leo")
            self._compact_art.setVisible(False)
            self._compact_title.setVisible(False)
            self._compact_equalizer.setVisible(False)
            self._compact_equalizer.set_active(False)
            self._compact_dot.setVisible(False)
            self._compact_clock.setVisible(True)
            self._compact_clock.set_time(now)
            self._compact_battery.setVisible(True)
            self._compact_battery.set_battery(
                self._latest_battery.percent,
                self._latest_battery.plugged_in,
                self._latest_battery.available,
            )

            if self._latest_battery.available:
                self._hover_primary.setText(datetime.now().strftime("%a, %b %d"))
                self._hover_secondary.setText(
                    f"{self._latest_battery.percent}% {self._latest_battery.status_text}"
                )
            else:
                self._hover_primary.setText(datetime.now().strftime("%A, %b %d"))
                self._hover_secondary.setText("Click to expand")

            self._hover_icon.setVisible(True)
            self._hover_art.setVisible(False)
            self._hover_equalizer.setVisible(False)
            self._hover_equalizer.set_active(False)

    def _on_battery(self, data: BatteryData) -> None:
        was_plugged = self._latest_battery.plugged_in if self._latest_battery.available else None
        self._latest_battery = data
        self.rings_card.update_battery(data)
        self._refresh_compact_bar()

        # Trigger Apple MagSafe-style Liquid Glass charging animation when plugged in
        if (
            self._settings.enable_charging_animation
            and data.available
            and was_plugged is False
            and data.plugged_in is True
        ):
            self.trigger_charging_animation(data.percent)

    def trigger_charging_animation(self, percent: int | None = None) -> None:
        pct = percent if percent is not None else (self._latest_battery.percent if self._latest_battery.available else 85)
        self._charging_hud.set_battery(pct, plugged_in=True)
        if self._fsm.show_charging():
            self._charging_timer.start(3800)

    def _dismiss_charging(self) -> None:
        self._charging_timer.stop()
        self._fsm.dismiss_charging()
        self._accent_color = None
        self._card_wash_color = None
        self.update()

    def _on_volume(self, data: VolumeData) -> None:
        self.rings_card.update_volume(data)
        self.media_card.update_volume(data)

    def _on_media(self, data: MediaData) -> None:
        self._latest_media = data
        self.media_card.update_media(data)
        self._refresh_compact_bar()

    def _on_mic(self, data: MicData) -> None:
        self._latest_mic = data
        self.rings_card.update_mic(data)
        self._compact_mic_dot.setVisible(bool(data.available and data.in_use))

    def _on_camera(self, data: CameraData) -> None:
        self._latest_camera = data
        self._compact_cam_dot.setVisible(bool(data.available and data.in_use))

    def _on_network(self, data: NetworkData) -> None:
        self._latest_network = data
        if data.is_downloading and data.speed_mbps >= 0.8:
            self._compact_download_pill.setText(f"↓ {data.speed_str}")
            self._compact_download_pill.setVisible(True)
        else:
            self._compact_download_pill.setVisible(False)

    def _on_lyrics(self, data: LyricsData) -> None:
        self._latest_lyrics = data
        self.media_card.update_lyrics(data)
        self._refresh_compact_bar()

    def _on_build_task(self, data: BuildTaskData) -> None:
        self._latest_build_task = data
        if data.state == "running":
            self.trigger_click_shimmer()
            notif = NotificationData(
                notification_id=f"build_{data.task_id}",
                title=f"{data.tool} Task Active",
                message=f"{data.name} — {data.message or 'Building...'}",
                app_name="Terminal Sentinel",
                icon_name="cpu",
                duration_ms=4500,
            )
            self._on_notification(notif)
        elif data.state == "success":
            self.trigger_click_shimmer()
            notif = NotificationData(
                notification_id=f"build_{data.task_id}",
                title="Build Succeeded",
                message=f"✔ {data.name} passed in {data.duration_sec:.1f}s",
                app_name="Terminal Sentinel",
                icon_name="check",
                duration_ms=4000,
            )
            self._on_notification(notif)
        elif data.state == "error":
            notif = NotificationData(
                notification_id=f"build_{data.task_id}",
                title="Build Failed",
                message=f"✘ {data.name} failed ({data.message or 'Exit code != 0'})",
                app_name="Terminal Sentinel",
                icon_name="cross",
                duration_ms=5000,
            )
            self._on_notification(notif)

    def _on_leo(self, data: LeoStatusData) -> None:
        prev_state = self._latest_leo.state
        self._latest_leo = data
        self.rings_card.update_leo(data)
        self.leo_card.update_leo(data)
        self._leo_active = data.state in (
            LeoRunState.LISTENING,
            LeoRunState.PROCESSING,
            LeoRunState.SPEAKING,
            LeoRunState.TOOL_EXECUTING,
        )
        accent_map = {
            LeoRunState.LISTENING: QColor(PALETTE.accent_green),
            LeoRunState.PROCESSING: QColor(PALETTE.accent_amber),
            LeoRunState.SPEAKING: QColor(PALETTE.accent_ice),
            LeoRunState.TOOL_EXECUTING: QColor(PALETTE.accent_purple),
            LeoRunState.ERROR: QColor(PALETTE.accent_crimson),
        }
        self._accent_color = accent_map.get(data.state)
        if self._accent_color is not None and self._leo_active:
            self._card_wash_color = QColor(
                self._accent_color.red(),
                self._accent_color.green(),
                self._accent_color.blue(),
                125,
            )
            if data.state != prev_state:
                self.trigger_click_shimmer()
        elif not self._leo_active:
            self._card_wash_color = None
        dot_color = self._accent_color.name() if self._accent_color else PALETTE.accent_green
        self._compact_dot.setStyleSheet(f"background-color: {dot_color}; border-radius: 4px;")
        if getattr(data, "pending_confirmation", ""):
            self._fsm.expand()
            self.switch_card(self._cards.index(self.leo_card))
        self._refresh_compact_bar()
        self.update()

    def _on_notification(self, item: NotificationData) -> None:
        from modules.notification_module import resolve_app_color
        app_color = resolve_app_color(item.app_name)
        self._accent_color = app_color
        self._card_wash_color = QColor(app_color.red(), app_color.green(), app_color.blue(), 110)
        self.trigger_click_shimmer()
        self._notification_module.set_notification(item, app_color)
        self.quick_settings.update_latest_notification(item)
        if self._fsm.show_notification():
            self._notif_timer.start(item.duration_ms or self._settings.notification_duration_ms)

    def _dismiss_notification(self) -> None:
        self._notif_timer.stop()
        self._fsm.dismiss_notification()
        self._accent_color = None
        self._card_wash_color = None
        self.update()

    def _on_call(self, data: CallData) -> None:
        if data.is_ringing:
            self._call_widget.set_call(data)
            self._fsm.show_call()
        elif not data.is_active and not data.is_ringing:
            self._on_call_declined()

    def _on_call_accepted(self) -> None:
        # User accepted call - remain expanded with active duration
        self._accent_color = QColor(34, 197, 94)
        self.update()

    def _on_call_declined(self) -> None:
        self._fsm.dismiss_call()
        self._accent_color = None
        self._card_wash_color = None
        self.update()

    def _on_app_activity(self, data: AppActivityData) -> None:
        self.rings_card.update_app(data)

    def _on_fullscreen_changed(self, is_fullscreen: bool) -> None:
        self._hidden_by_fullscreen = bool(is_fullscreen and self._settings.hide_in_fullscreen)
        self._sync_visibility()

    # ------------------------------------------------------------------
    # Visibility & Settings Controls
    # ------------------------------------------------------------------
    def _sync_visibility(self) -> None:
        should_show = not self._hidden_by_user and not self._hidden_by_fullscreen
        if should_show and not self.isVisible():
            self.show()
        elif not should_show and self.isVisible():
            self.hide()

    def set_user_visible(self, visible: bool) -> None:
        self._hidden_by_user = not visible
        self._sync_visibility()

    def toggle_expand(self) -> None:
        self._fsm.on_click_toggle()

    def collapse_island(self) -> None:
        self._fsm.collapse()

    def set_always_on_top(self, enabled: bool) -> None:
        self._settings_mgr.update(always_on_top=enabled)
        self.quick_settings.sync_from_settings(self._settings)
        was_visible = self.isVisible()
        self._configure_window_flags()
        if was_visible:
            self.show()

    def set_theme_mode(self, mode: str) -> None:
        self._settings_mgr.update(theme_color_mode=mode)
        self.quick_settings.sync_from_settings(self._settings)
        self.trigger_click_shimmer()
        self.update()

    def set_leo_voice_gender(self, gender: str) -> None:
        g = "female" if str(gender).lower().strip() == "female" else "male"
        live_voice = "Leda" if g == "female" else "Charon"
        tts_voice = "en-IN-NeerjaNeural" if g == "female" else "en-IN-PrabhatNeural"
        self._settings_mgr.update(
            leo_voice_gender=g,
            leo_live_voice=live_voice,
            leo_tts_voice=tts_voice,
        )
        self.trigger_click_shimmer()
        self.update()

    def _on_dnd_toggled(self, enabled: bool) -> None:
        self._settings_mgr.update(do_not_disturb=enabled)

    def _on_fs_hide_toggled(self, enabled: bool) -> None:
        self._settings_mgr.update(hide_in_fullscreen=enabled)
        if not enabled:
            self._hidden_by_fullscreen = False
            self._sync_visibility()

    # ------------------------------------------------------------------
    # Cursor Spotlight, Magnetic Micro-Shift, Scroll-Wheel & Keyboard
    # ------------------------------------------------------------------
    def enterEvent(self, event: QEvent) -> None:
        self._leave_timer.stop()
        self._expanded_auto_collapse_timer.stop()
        self._fsm.on_pointer_enter()
        super().enterEvent(event)

    def _allow_text_input_focus(self) -> None:
        """Temporarily allow keyboard focus on Windows so the user can type in Leo's command box."""
        import sys
        self._expanded_auto_collapse_timer.stop()
        if sys.platform == "win32":
            try:
                import ctypes
                GWL_EXSTYLE = -20
                WS_EX_NOACTIVATE = 0x08000000
                hwnd = int(self.winId())
                ex = ctypes.windll.user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
                if ex & WS_EX_NOACTIVATE:
                    ctypes.windll.user32.SetWindowLongW(hwnd, GWL_EXSTYLE, ex & ~WS_EX_NOACTIVATE)
            except Exception:
                pass
        self.activateWindow()
        self.leo_card.command_input.setFocus()

    def leaveEvent(self, event: QEvent) -> None:
        self._cursor_pos = None
        self._magnetic_offset = QPointF(0.0, 0.0)
        self.update()
        self._leave_timer.start(self._settings.hover_collapse_delay_ms)
        if (
            self._fsm.state in (IslandState.EXPANDED, IslandState.INTERACTIVE)
            and not self.leo_card.command_input.hasFocus()
        ):
            self._expanded_auto_collapse_timer.start(4500)
        super().leaveEvent(event)

    def _auto_collapse_if_inactive(self) -> None:
        if self._fsm.state in (IslandState.EXPANDED, IslandState.INTERACTIVE):
            self._fsm.collapse()

    def _handle_debounced_leave(self) -> None:
        self._fsm.on_pointer_leave()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        pos = event.position()
        self._cursor_pos = pos
        if self._settings.enable_magnetic_shift and self._fsm.state in (
            IslandState.COMPACT,
            IslandState.HOVER,
        ):
            cx = self.width() / 2.0
            cy = self.height() / 2.0
            dx = max(-1.0, min(1.0, (pos.x() - cx) / max(1.0, cx)))
            dy = max(-1.0, min(1.0, (pos.y() - cy) / max(1.0, cy)))
            self._magnetic_offset = QPointF(dx * 3.5, dy * 1.8)
        else:
            self._magnetic_offset = QPointF(0.0, 0.0)
        self.update()
        super().mouseMoveEvent(event)

    def wheelEvent(self, event: QWheelEvent) -> None:
        if self._fsm.state in (IslandState.EXPANDED, IslandState.INTERACTIVE):
            import time
            now = time.monotonic()
            delta = event.angleDelta().y() or event.angleDelta().x()
            self._wheel_accum += delta

            # Medium speed: smooth threshold 120 (1 standard notch) + 380ms debounce
            if abs(self._wheel_accum) >= 120 and (now - self._last_wheel_tick) >= 0.38:
                self._last_wheel_tick = now
                step = 1 if self._wheel_accum < 0 else -1
                self._wheel_accum = 0
                self.switch_card(self.carousel.currentIndex() + step)
            elif (now - self._last_wheel_tick) > 0.5:
                self._wheel_accum = 0
            event.accept()
            return
        super().wheelEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.trigger_click_shimmer()
            child = self.childAt(event.position().toPoint())
            if not isinstance(
                child,
                (
                    QAbstractButton,
                    QAbstractSlider,
                    PillSliderWidget,
                    PageIndicatorDots,
                    ScrubberBarWidget,
                ),
            ):
                self._fsm.on_click_toggle()
        elif event.button() == Qt.MouseButton.RightButton:
            self._fsm.collapse()
        super().mousePressEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self._fsm.collapse()
            event.accept()
            return
        if self._fsm.state in (IslandState.EXPANDED, IslandState.INTERACTIVE):
            if event.key() == Qt.Key.Key_Right:
                self.switch_card(self.carousel.currentIndex() + 1)
                event.accept()
                return
            if event.key() == Qt.Key.Key_Left:
                self.switch_card(self.carousel.currentIndex() - 1)
                event.accept()
                return
        super().keyPressEvent(event)

    # ------------------------------------------------------------------
    # Custom Obsidian Glass Painting
    # ------------------------------------------------------------------
    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        pad = float(self.SHADOW_PAD)
        pill_rect = QRectF(
            pad + self._magnetic_offset.x(),
            pad + self._magnetic_offset.y(),
            max(10.0, self.width() - pad * 2.0),
            max(10.0, self.height() - pad * 2.0),
        )
        params = GlassRenderParams(
            pill_rect=pill_rect,
            corner_radius=self._corner_radius,
            glass_opacity=self._settings.glass_opacity,
            glow_intensity=self._glow_intensity,
            breath_phase=self._breath_phase,
            cursor_pos=self._cursor_pos,
            enable_spotlight=self._settings.enable_cursor_spotlight,
            theme_mode=getattr(self._settings, "theme_color_mode", "cyber_obsidian"),
            accent_color=self._accent_color,
            card_wash_color=self._card_wash_color,
            leo_active_phase=self._leo_phase,
            glow_pulse=self._glow_pulse,
            shimmer_phase=self._shimmer_phase,
        )
        paint_glass_pill(painter, params)
        painter.end()

    def cleanup(self) -> None:
        if getattr(self, "_hotkey_registered", False):
            try:
                import ctypes
                from PySide6.QtWidgets import QApplication

                ctypes.windll.user32.UnregisterHotKey(int(self.winId()), _WinHotkeyFilter.HOTKEY_ID)
                app = QApplication.instance()
                if app is not None and getattr(self, "_hotkey_filter", None) is not None:
                    app.removeNativeEventFilter(self._hotkey_filter)
            except Exception:
                pass
            self._hotkey_registered = False
        self._ambient_timer.stop()
        self._compact_clock_timer.stop()
        self._notif_timer.stop()
        self._charging_timer.stop()
        self._leave_timer.stop()
        self._expanded_auto_collapse_timer.stop()
        self._animator.stop_all()
        self._charging_hud.cleanup()
        self._pixel_pal.cleanup()
        self._call_widget.cleanup()
        self._compact_wave.cleanup()
        self._compact_equalizer.cleanup()
        self._hover_equalizer.cleanup()
        self.rings_card.cleanup()
        self.leo_card.cleanup()
        self.media_card.cleanup()
        self.spectrum_card.cleanup()
