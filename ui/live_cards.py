"""Five reference-inspired Live Activity cards for the Windows Dynamic Island."""

from __future__ import annotations

from collections import deque
from datetime import datetime

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QColor, QIcon
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from assets.icons import render_icon_pixmap
from config.settings import AppSettings
from core.event_bus import (
    AppActivityData,
    BatteryData,
    LeoRunState,
    LeoStatusData,
    LyricsData,
    MediaData,
    MicData,
    NotificationData,
    VolumeData,
)
from ui.theme import PALETTE
from ui.widgets import (
    AlbumArtBadge,
    AnimatedArcGauge,
    AnimatedWaveformWidget,
    EqualizerBarsWidget,
    GlowingLeoOrbCarousel,
    PillSliderWidget,
    ScrubberBarWidget,
    SpectrumBarWidget,
)


class SystemRingsCard(QWidget):
    """Card 1: Animated circular arc rings (Row 1 Col 2 & Row 3 Col 1 style)."""

    wash_color = QColor(120, 100, 220)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 14, 18, 6)
        root.setSpacing(6)

        header = QHBoxLayout()
        self.time_label = QLabel("--:--")
        self.time_label.setObjectName("TitleLabel")
        self.date_label = QLabel("")
        self.date_label.setObjectName("SubtitleLabel")
        self.app_pill = QLabel("Desktop")
        self.app_pill.setObjectName("PillBadge")

        header.addWidget(self.time_label)
        header.addSpacing(8)
        header.addWidget(self.date_label)
        header.addStretch(1)
        header.addWidget(self.app_pill)
        root.addLayout(header)

        rings = QHBoxLayout()
        rings.setSpacing(16)
        rings.addStretch(1)
        self.battery_ring = AnimatedArcGauge("N/A", "battery", PALETTE.accent_green, self)
        self.volume_ring = AnimatedArcGauge("Vol", "volume", PALETTE.accent_blue, self)
        self.mic_ring = AnimatedArcGauge("Idle", "mic", PALETTE.accent_amber, self)
        self.leo_ring = AnimatedArcGauge("LEO", "leo", PALETTE.accent_purple, self)

        for r in (self.battery_ring, self.volume_ring, self.mic_ring, self.leo_ring):
            rings.addWidget(r)
        rings.addStretch(1)
        root.addLayout(rings)

        self._clock_timer = QTimer(self)
        self._clock_timer.setInterval(1000)
        self._clock_timer.timeout.connect(self._tick_clock)
        self._clock_timer.start()
        self._tick_clock()

    def _tick_clock(self) -> None:
        now = datetime.now()
        self.time_label.setText(now.strftime("%I:%M %p").lstrip("0"))
        self.date_label.setText(now.strftime("%a, %b %d"))

    def update_battery(self, data: BatteryData) -> None:
        if not data.available:
            self.battery_ring.set_gauge(1.0 if data.plugged_in else 0.0, "AC" if data.plugged_in else "N/A", PALETTE.text_muted)
            return
        color = PALETTE.accent_crimson if data.percent <= 20 and not data.plugged_in else PALETTE.accent_green
        label = f"{data.percent}%⚡" if data.plugged_in else f"{data.percent}%"
        self.battery_ring.set_gauge(data.percent / 100.0, label, color)

    def update_volume(self, data: VolumeData) -> None:
        if not data.available:
            self.volume_ring.set_gauge(0.0, "N/A", PALETTE.text_muted)
            return
        color = PALETTE.accent_crimson if data.muted else PALETTE.accent_blue
        self.volume_ring.set_gauge(0.0 if data.muted else data.level / 100.0, "Muted" if data.muted else f"{data.level}%", color)

    def update_mic(self, data: MicData) -> None:
        if not data.available:
            self.mic_ring.set_gauge(0.0, "Off", PALETTE.text_muted)
        elif data.in_use:
            self.mic_ring.set_gauge(1.0, "LIVE", PALETTE.accent_orange)
        else:
            self.mic_ring.set_gauge(0.25, "Idle", PALETTE.accent_amber)

    def update_leo(self, data: LeoStatusData) -> None:
        if not data.connected:
            self.leo_ring.set_gauge(0.0, "Offline", PALETTE.text_muted)
        elif data.state in (LeoRunState.LISTENING, LeoRunState.SPEAKING, LeoRunState.PROCESSING):
            self.leo_ring.set_gauge(1.0, data.state.value.title()[:6], PALETTE.accent_green)
        else:
            self.leo_ring.set_gauge(0.75, "Ready", PALETTE.accent_purple)

    def update_app(self, data: AppActivityData) -> None:
        clean = data.app_name.replace(".exe", "").strip() if data.app_name else "Desktop"
        self.app_pill.setText(clean[:16])

    def cleanup(self) -> None:
        self._clock_timer.stop()


class LeoVoiceCard(QWidget):
    """Card 2: Glowing LEO Orb + live waveform & voice transcript (Row 3 Col 2 & Row 4 Col 1)."""

    wash_color = QColor(235, 165, 55)
    voice_activate_requested = Signal()
    confirm_clicked = Signal()
    cancel_clicked = Signal()
    text_command_submitted = Signal(str)
    input_focused = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 12, 18, 6)
        root.setSpacing(6)

        top = QHBoxLayout()
        self.title_label = QLabel("●  LEO AI Assistant")
        self.title_label.setObjectName("TitleLabel")
        self.state_badge = QLabel("Offline")
        self.state_badge.setObjectName("PillBadge")
        self.waveform = AnimatedWaveformWidget(self)
        top.addWidget(self.title_label)
        top.addSpacing(6)
        top.addWidget(self.state_badge)
        top.addStretch(1)
        top.addWidget(self.waveform)
        root.addLayout(top)

        # Glowing central orb with flanking depth spheres
        self.orb = GlowingLeoOrbCarousel(self)
        self.orb.clicked.connect(self.voice_activate_requested.emit)
        root.addWidget(self.orb)

        # Bottom conversational line + orange action pill (Row 4 Col 1 style)
        bottom = QHBoxLayout()
        bottom.setSpacing(8)
        self.transcript = QLabel("Start LEO gateway (port 8765) or click Talk")
        self.transcript.setObjectName("SubtitleLabel")

        self.talk_btn = QPushButton("Talk")
        self.talk_btn.setObjectName("OrangeActionBtn")
        self.talk_btn.setFixedSize(64, 28)
        self.talk_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.talk_btn.clicked.connect(self.voice_activate_requested.emit)

        self.confirm_btn = QPushButton("Yes")
        self.confirm_btn.setObjectName("GlassButton")
        self.confirm_btn.setFixedSize(48, 28)
        self.confirm_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.confirm_btn.setStyleSheet(
            "background: rgba(34, 197, 94, 0.35); border: 1px solid rgba(34, 197, 94, 0.65); color: #fff; border-radius: 14px;"
        )
        self.confirm_btn.clicked.connect(self.confirm_clicked.emit)
        self.confirm_btn.setVisible(False)

        self.cancel_btn = QPushButton("No")
        self.cancel_btn.setObjectName("GlassButton")
        self.cancel_btn.setFixedSize(44, 28)
        self.cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.cancel_btn.setStyleSheet(
            "background: rgba(239, 68, 68, 0.35); border: 1px solid rgba(239, 68, 68, 0.65); color: #fff; border-radius: 14px;"
        )
        self.cancel_btn.clicked.connect(self.cancel_clicked.emit)
        self.cancel_btn.setVisible(False)

        bottom.addWidget(self.transcript, 1)
        bottom.addWidget(self.confirm_btn)
        bottom.addWidget(self.cancel_btn)
        bottom.addWidget(self.talk_btn)
        root.addLayout(bottom)

        # Text command bar (type any command -> LEO executes & replies in voice)
        input_row = QHBoxLayout()
        input_row.setSpacing(6)
        self.command_input = QLineEdit(self)
        self.command_input.setPlaceholderText("Type command for Leo (e.g. open chrome)...")
        self.command_input.setFixedHeight(26)
        self.command_input.setStyleSheet(
            "QLineEdit { background: rgba(255,255,255,0.08); color: #F8FAFC; "
            "border: 1px solid rgba(255,255,255,0.16); border-radius: 13px; "
            "padding: 0 10px; font-size: 11px; }"
            "QLineEdit:focus { border: 1px solid rgba(56,189,248,0.75); background: rgba(255,255,255,0.12); }"
        )
        orig_mouse_press = self.command_input.mousePressEvent

        def _on_input_click(ev) -> None:
            self.input_focused.emit()
            orig_mouse_press(ev)

        self.command_input.mousePressEvent = _on_input_click  # type: ignore[method-assign]
        self.command_input.returnPressed.connect(self._submit_text_command)

        self.send_btn = QPushButton("Run")
        self.send_btn.setObjectName("GlassButton")
        self.send_btn.setFixedSize(46, 26)
        self.send_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.send_btn.clicked.connect(self._submit_text_command)

        input_row.addWidget(self.command_input, 1)
        input_row.addWidget(self.send_btn)
        root.addLayout(input_row)

        self.update_leo(LeoStatusData())

    def _submit_text_command(self) -> None:
        text = self.command_input.text().strip()
        if not text:
            return
        self.command_input.clear()
        self.text_command_submitted.emit(text)

    def update_leo(self, data: LeoStatusData) -> None:
        color_map = {
            LeoRunState.INACTIVE: PALETTE.text_muted,
            LeoRunState.IDLE: PALETTE.accent_amber,
            LeoRunState.LISTENING: PALETTE.accent_green,
            LeoRunState.PROCESSING: PALETTE.accent_amber,
            LeoRunState.SPEAKING: PALETTE.accent_ice,
            LeoRunState.TOOL_EXECUTING: PALETTE.accent_purple,
            LeoRunState.ERROR: PALETTE.accent_crimson,
        }
        accent = color_map.get(data.state, PALETTE.accent_amber)
        is_active = data.state in (
            LeoRunState.LISTENING,
            LeoRunState.PROCESSING,
            LeoRunState.SPEAKING,
            LeoRunState.TOOL_EXECUTING,
        )
        self.state_badge.setText(data.status_text)
        self.orb.set_state(is_active, accent)
        self.waveform.set_active(is_active, accent)
        self.talk_btn.setEnabled(data.connected)

        has_confirm = bool(getattr(data, "pending_confirmation", ""))
        self.confirm_btn.setVisible(has_confirm)
        self.cancel_btn.setVisible(has_confirm)
        self.talk_btn.setVisible(not has_confirm)

        if not data.connected:
            self.transcript.setText("Inactive — waiting for LEO on 127.0.0.1:8765")
        elif has_confirm:
            clipped = data.pending_confirmation if len(data.pending_confirmation) <= 44 else data.pending_confirmation[:43] + "…"
            self.transcript.setText(clipped)
        elif data.active_tool:
            self.transcript.setText(f"Running tool: {data.active_tool}")
        elif data.response_text:
            clipped = data.response_text if len(data.response_text) <= 50 else data.response_text[:49] + "…"
            self.transcript.setText(clipped)
        else:
            self.transcript.setText("Ready — say 'Hey LEO' or click Talk")

    def cleanup(self) -> None:
        self.orb.cleanup()
        self.waveform.cleanup()


class MediaPlaybackCard(QWidget):
    """Card 3: Ambient-tinted Media & Pill Volume Bar (Row 2 Col 2 & Row 4 Col 3 style)."""

    wash_color = QColor(215, 65, 55, 110)
    play_pause_clicked = Signal()
    next_clicked = Signal()
    prev_clicked = Signal()
    seek_requested = Signal(float)
    volume_changed = Signal(int)
    mute_clicked = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 10, 18, 6)
        root.setSpacing(6)

        # Top row: Album Art Squircle + Track Titles + Animated Equalizer
        top = QHBoxLayout()
        top.setSpacing(10)

        self.art_badge = AlbumArtBadge(size=50, corner_radius=13.0, parent=self)

        meta = QVBoxLayout()
        meta.setSpacing(2)

        title_row = QHBoxLayout()
        title_row.setSpacing(6)
        self.title_label = QLabel("No Media Playing")
        self.title_label.setObjectName("TitleLabel")
        self.app_badge = QLabel("Idle")
        self.app_badge.setObjectName("PillBadge")
        title_row.addWidget(self.title_label, 1)
        title_row.addWidget(self.app_badge)

        self.artist_label = QLabel("Windows SMTC")
        self.artist_label.setObjectName("SubtitleLabel")

        self.lyrics_label = QLabel("")
        self.lyrics_label.setStyleSheet(
            "color: #38bdf8; font-size: 11px; font-weight: 500; font-style: italic; "
            "background: rgba(56, 189, 248, 0.12); border: 1px solid rgba(56, 189, 248, 0.30); "
            "border-radius: 6px; padding: 2px 8px;"
        )
        self.lyrics_label.setVisible(False)

        meta.addLayout(title_row)
        meta.addWidget(self.artist_label)
        meta.addWidget(self.lyrics_label)

        self.equalizer = EqualizerBarsWidget(count=4, bar_width=3.2, height=18, parent=self)

        top.addWidget(self.art_badge)
        top.addLayout(meta, 1)
        top.addWidget(self.equalizer)
        root.addLayout(top)

        # Scrubber bar: iOS sleek timeline with position and duration
        self.scrubber = ScrubberBarWidget(self)
        self.scrubber.seek_requested.connect(self.seek_requested.emit)
        root.addWidget(self.scrubber)

        # Bottom row: Transport Controls + Integrated Pill Volume Slider
        bot = QHBoxLayout()
        bot.setSpacing(8)

        ctrls = QHBoxLayout()
        ctrls.setSpacing(6)
        self.prev_btn = self._icon_btn("prev", self.prev_clicked.emit)
        self.play_btn = QPushButton()
        self.play_btn.setObjectName("WhiteCirclePlayBtn")
        self.play_btn.setFixedSize(36, 36)
        self.play_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.play_btn.setIcon(QIcon(render_icon_pixmap("play", 16, "#FFFFFF")))
        self.play_btn.clicked.connect(self.play_pause_clicked.emit)
        self.next_btn = self._icon_btn("next", self.next_clicked.emit)

        ctrls.addWidget(self.prev_btn)
        ctrls.addWidget(self.play_btn)
        ctrls.addWidget(self.next_btn)

        self.volume_pill = PillSliderWidget(self)
        self.volume_pill.value_changed.connect(self.volume_changed.emit)

        self.mute_btn = self._icon_btn("volume", self.mute_clicked.emit)
        self.mute_btn.setFixedSize(32, 32)

        bot.addLayout(ctrls)
        bot.addSpacing(6)
        bot.addWidget(self.volume_pill, 1)
        bot.addWidget(self.mute_btn)
        root.addLayout(bot)

        self.update_media(MediaData())
        self.update_volume(VolumeData())

    def _icon_btn(self, name: str, slot) -> QPushButton:
        btn = QPushButton()
        btn.setObjectName("IconButton")
        btn.setFixedSize(30, 30)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setIcon(QIcon(render_icon_pixmap(name, 14, PALETTE.text_primary)))
        btn.clicked.connect(slot)
        return btn

    def update_media(self, data: MediaData) -> None:
        has_media = bool(data.available and data.title)
        self.prev_btn.setEnabled(has_media and data.can_previous)
        self.play_btn.setEnabled(has_media and data.can_play_pause)
        self.next_btn.setEnabled(has_media and data.can_next)

        self.art_badge.set_thumbnail_bytes(data.thumbnail_bytes)
        self.scrubber.set_timeline(data.position_sec, data.duration_sec, data.is_playing)
        self.equalizer.set_active(bool(has_media and data.is_playing), PALETTE.accent_ice)

        if not has_media:
            self.title_label.setText(data.status_text or "No Media Playing")
            self.artist_label.setText("Play audio in any Windows app")
            self.app_badge.setText("Idle")
            self.play_btn.setIcon(QIcon(render_icon_pixmap("play", 16, "#FFFFFF")))
            self.wash_color = QColor(60, 70, 90, 80)
            return

        self.title_label.setText(data.title[:26] + ("…" if len(data.title) > 26 else ""))
        self.artist_label.setText(data.artist[:30] + ("…" if len(data.artist) > 30 else ""))
        clean_app = data.app_name.replace(".exe", "").strip() or "Media"
        self.app_badge.setText(clean_app[:12])
        icon = "pause" if data.is_playing else "play"
        self.play_btn.setIcon(QIcon(render_icon_pixmap(icon, 16, "#FFFFFF")))
        self.wash_color = QColor(225, 75, 60, 115) if data.is_playing else QColor(80, 90, 110, 80)

    def update_lyrics(self, data: LyricsData) -> None:
        if data.has_lyrics and data.current_line:
            clipped = data.current_line if len(data.current_line) <= 42 else data.current_line[:41] + "…"
            self.lyrics_label.setText(f"♪  {clipped}")
            self.lyrics_label.setVisible(True)
        elif data.has_lyrics:
            self.lyrics_label.setText("♪  Synchronized Lyrics")
            self.lyrics_label.setVisible(True)
        else:
            self.lyrics_label.setVisible(False)

    def update_volume(self, data: VolumeData) -> None:
        self.volume_pill.set_value(0 if data.muted else data.level, enabled=data.available)
        icon = "volume_muted" if (not data.available or data.muted or data.level == 0) else "volume"
        color = PALETTE.accent_crimson if data.muted else PALETTE.text_primary
        self.mute_btn.setIcon(QIcon(render_icon_pixmap(icon, 15, color)))
        self.mute_btn.setEnabled(data.available)

    def cleanup(self) -> None:
        self.equalizer.cleanup()


class ActivitySpectrumCard(QWidget):
    """Card 4: Hero Clock & Live System Load Capsule Bars (Row 1 Col 1 & Row 4 Col 2 style)."""

    wash_color = QColor(115, 75, 225)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._cpu_history: deque[float] = deque([0.18] * 18, maxlen=18)

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 12, 18, 6)
        root.setSpacing(6)

        top = QHBoxLayout()
        self.hero_clock = QLabel("00:00:00")
        self.hero_clock.setObjectName("HeroMetric")
        self.metric_right = QLabel("CPU --%")
        self.metric_right.setObjectName("TitleLabel")
        self.metric_right.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        top.addWidget(self.hero_clock)
        top.addStretch(1)
        top.addWidget(self.metric_right)
        root.addLayout(top)

        self.spectrum = SpectrumBarWidget(self)
        root.addWidget(self.spectrum)

        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self._sample)
        self._timer.start()
        self._sample()

    def _sample(self) -> None:
        self.hero_clock.setText(datetime.now().strftime("%H:%M:%S"))
        try:
            import psutil

            cpu = psutil.cpu_percent(interval=None)
            mem = psutil.virtual_memory().percent
            self._cpu_history.append(max(0.14, min(1.0, cpu / 100.0)))
            self.metric_right.setText(f"CPU {int(round(cpu))}%  •  RAM {int(round(mem))}%")
            self.spectrum.set_bars(list(self._cpu_history), active=True)
        except Exception:
            self.metric_right.setText("Telemetry Inactive")
            self.spectrum.set_bars(list(self._cpu_history), active=False)

    def cleanup(self) -> None:
        self._timer.stop()


class QuickControlsCard(QWidget):
    """Card 5: Sleek sub-row notification preview + Quick Settings pills (Row 2 Col 1 style)."""

    wash_color = QColor(52, 168, 108)
    always_on_top_toggled = Signal(bool)
    dnd_toggled = Signal(bool)
    fullscreen_hide_toggled = Signal(bool)
    startup_toggled = Signal(bool)
    theme_selected = Signal(str)
    voice_gender_selected = Signal(str)

    def __init__(self, settings: AppSettings, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 8, 18, 6)
        root.setSpacing(6)

        # Latest notification sub-card (Row 2 Col 1 Starbucks-style inset row)
        sub = QFrame(self)
        sub.setObjectName("SubRowCard")
        sub_lay = QHBoxLayout(sub)
        sub_lay.setContentsMargins(12, 6, 12, 6)
        sub_lay.setSpacing(8)

        col = QVBoxLayout()
        col.setSpacing(1)
        latest_tag = QLabel("Latest Activity")
        latest_tag.setObjectName("MutedLabel")
        self.latest_title = QLabel("No recent notifications")
        self.latest_title.setObjectName("TitleLabel")
        col.addWidget(latest_tag)
        col.addWidget(self.latest_title)

        self.latest_app = QLabel("System")
        self.latest_app.setObjectName("SubtitleLabel")
        sub_lay.addLayout(col, 1)
        sub_lay.addWidget(self.latest_app)
        root.addWidget(sub)

        # 4 tactile glass pill toggles
        row = QHBoxLayout()
        row.setSpacing(8)
        self.pin_btn = self._toggle("On Top", settings.always_on_top, self.always_on_top_toggled)
        self.dnd_btn = self._toggle("DND", settings.do_not_disturb, self.dnd_toggled)
        self.fs_btn = self._toggle("Hide FS", settings.hide_in_fullscreen, self.fullscreen_hide_toggled)
        self.start_btn = self._toggle("Startup", settings.start_with_windows, self.startup_toggled)
        for btn in (self.pin_btn, self.dnd_btn, self.fs_btn, self.start_btn):
            row.addWidget(btn, 1)
        root.addLayout(row)

        # 4 Color Theme Combination selector row
        theme_row = QHBoxLayout()
        theme_row.setSpacing(6)
        self._theme_buttons: dict[str, QPushButton] = {}
        themes = [
            ("liquid_glass", "💧 Glass"),
            ("cyber_obsidian", "🌌 Cyber"),
            ("cosmic_aurora", "🔮 Cosmic"),
            ("emerald_matrix", "🌿 Matrix"),
            ("sunset_horizon", "🌅 Sunset"),
        ]
        active_theme = getattr(settings, "theme_color_mode", "cyber_obsidian")
        for key, name in themes:
            tbtn = QPushButton(name)
            tbtn.setObjectName("PillActionBtn")
            tbtn.setCheckable(True)
            tbtn.setChecked(active_theme == key)
            tbtn.setCursor(Qt.CursorShape.PointingHandCursor)
            tbtn.setFixedHeight(24)
            tbtn.setStyleSheet("font-size: 10px; font-weight: 600; padding: 2px 6px;")
            self._style_btn(tbtn, active_theme == key)
            tbtn.clicked.connect(lambda checked=False, k=key: self._on_theme_click(k))
            self._theme_buttons[key] = tbtn
            theme_row.addWidget(tbtn, 1)
        root.addLayout(theme_row)

        # LEO Voice Gender row (Young Male <27 vs Young Female <27)
        voice_row = QHBoxLayout()
        voice_row.setSpacing(6)
        self._voice_buttons: dict[str, QPushButton] = {}
        cur_gender = getattr(settings, "leo_voice_gender", "male")
        for g_key, g_name in [("male", "👦 Male"), ("female", "👧 Girl")]:
            vbtn = QPushButton(g_name)
            vbtn.setObjectName("PillActionBtn")
            vbtn.setCheckable(True)
            vbtn.setChecked(cur_gender == g_key)
            vbtn.setCursor(Qt.CursorShape.PointingHandCursor)
            vbtn.setFixedHeight(22)
            vbtn.setStyleSheet("font-size: 10px; font-weight: 600; padding: 1px 8px;")
            self._style_btn(vbtn, cur_gender == g_key)
            vbtn.clicked.connect(lambda checked=False, g=g_key: self._on_voice_click(g))
            self._voice_buttons[g_key] = vbtn
            voice_row.addWidget(vbtn, 1)
        root.addLayout(voice_row)

    def _on_voice_click(self, gender: str) -> None:
        for g, b in self._voice_buttons.items():
            active = (g == gender)
            b.setChecked(active)
            self._style_btn(b, active)
        self.voice_gender_selected.emit(gender)

    def _on_theme_click(self, selected_key: str) -> None:
        for k, b in self._theme_buttons.items():
            active = (k == selected_key)
            b.setChecked(active)
            self._style_btn(b, active)
        self.theme_selected.emit(selected_key)

    def _toggle(self, label: str, active: bool, sig) -> QPushButton:
        btn = QPushButton(label)
        btn.setObjectName("PillActionBtn")
        btn.setCheckable(True)
        btn.setChecked(active)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._style_btn(btn, active)
        btn.clicked.connect(lambda: self._on_click(btn, sig))
        return btn

    def _on_click(self, btn: QPushButton, sig) -> None:
        val = btn.isChecked()
        self._style_btn(btn, val)
        sig.emit(val)

    @staticmethod
    def _style_btn(btn: QPushButton, active: bool) -> None:
        btn.setProperty("active", active)
        btn.style().unpolish(btn)
        btn.style().polish(btn)

    def update_latest_notification(self, item: NotificationData) -> None:
        self.latest_title.setText(item.title[:30] + ("…" if len(item.title) > 30 else ""))
        self.latest_app.setText(item.app_name[:12])

    def sync_from_settings(self, settings: AppSettings) -> None:
        for btn, val in (
            (self.pin_btn, settings.always_on_top),
            (self.dnd_btn, settings.do_not_disturb),
            (self.fs_btn, settings.hide_in_fullscreen),
            (self.start_btn, settings.start_with_windows),
        ):
            btn.setChecked(val)
            self._style_btn(btn, val)

        cur_theme = getattr(settings, "theme_color_mode", "cyber_obsidian")
        for k, b in self._theme_buttons.items():
            active = (k == cur_theme)
            b.setChecked(active)
            self._style_btn(b, active)
