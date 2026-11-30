"""User preferences and persistent JSON configuration management."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class AppSettings:
    """Strongly-typed application settings for the Dynamic Island HUD."""

    # Geometry (logical pixels; scaled automatically by Qt DPI)
    # Proportions matched to horizontal OLED super-pill Live Activity cards
    compact_width: int = 224
    compact_height: int = 36
    hover_width: int = 260
    hover_height: int = 46
    expanded_width: int = 420
    expanded_max_height: int = 200
    notification_width: int = 390
    notification_height: int = 76
    top_margin: int = 12

    # Behavior
    always_on_top: bool = True
    hide_in_fullscreen: bool = False
    start_with_windows: bool = False
    show_in_taskbar: bool = False
    monitor_index: int = 0  # 0 = primary monitor
    do_not_disturb: bool = False
    notification_duration_ms: int = 4500
    hover_collapse_delay_ms: int = 220

    # Charging & Wellness Sentinel
    enable_charging_animation: bool = True
    enable_water_reminder: bool = True
    water_interval_mins: int = 45
    daily_water_count: int = 0
    daily_water_goal: int = 8
    enable_health_reminder: bool = True
    health_interval_mins: int = 30

    # Visual & motion tuning
    theme_color_mode: str = "liquid_glass"  # liquid_glass, cyber_obsidian, cosmic_aurora, emerald_matrix, sunset_horizon
    enable_dwm_blur: bool = False
    enable_breathing_glow: bool = True
    enable_cursor_spotlight: bool = True
    enable_magnetic_shift: bool = True
    enable_leo_particles: bool = True
    glass_opacity: float = 0.94  # Deep obsidian OLED glass

    # Polling intervals (ms) — kept conservative for low CPU usage
    system_poll_interval_ms: int = 2500
    mic_poll_interval_ms: int = 1800
    fullscreen_poll_interval_ms: int = 1500
    media_poll_interval_ms: int = 1200

    # LEO AI Assistant bridge & built-in Gemini Voice Agent settings
    leo_enabled: bool = True
    leo_builtin_enabled: bool = True
    leo_model: str = "gemini-4-hydrogen"
    leo_api_key: str = ""
    leo_wake_word: str = "leo"
    leo_wake_word_enabled: bool = True
    leo_hotkey: str = "Ctrl+Alt+L"
    leo_tts_enabled: bool = True
    leo_tts_voice: str = "en-IN-PrabhatNeural"
    leo_live_enabled: bool = True
    leo_voice_gender: str = "male"  # "male" -> Puck (<27), "female" -> Zephyr (<27)
    leo_live_voice: str = "Puck"
    leo_prefer_bluetooth_mic: bool = False
    leo_mobile_pin: str = "2026"
    leo_enable_tunnel: bool = True
    leo_confirm_destructive: bool = True
    leo_gateway_host: str = "127.0.0.1"
    leo_gateway_port: int = 8765
    leo_status_endpoint: str = "/api/status"
    leo_activate_endpoint: str = "/api/voice/activate"
    leo_poll_interval_ms: int = 1000

    # Enabled modules
    enabled_modules: list[str] = field(
        default_factory=lambda: [
            "clock",
            "battery",
            "volume",
            "media",
            "leo",
            "mic",
            "notifications",
            "quick_settings",
        ]
    )

    def clamp(self) -> None:
        """Keep numeric preferences within safe UI bounds."""
        self.compact_width = max(160, min(260, int(self.compact_width)))
        self.compact_height = max(36, min(56, int(self.compact_height)))
        self.hover_width = max(self.compact_width + 24, min(320, int(self.hover_width)))
        self.hover_height = max(self.compact_height, min(64, int(self.hover_height)))
        self.expanded_width = max(380, min(560, int(self.expanded_width)))
        self.expanded_max_height = max(176, min(420, int(self.expanded_max_height)))
        self.top_margin = max(4, min(48, int(self.top_margin)))
        self.glass_opacity = max(0.55, min(0.98, float(self.glass_opacity)))
        self.notification_duration_ms = max(1500, min(20000, int(self.notification_duration_ms)))


def default_config_path() -> Path:
    """Return the platform-appropriate settings file path."""
    appdata = os.environ.get("APPDATA")
    if appdata:
        return Path(appdata) / "WindowsDynamicIsland" / "settings.json"
    return Path.home() / ".config" / "windows_dynamic_island" / "settings.json"


class SettingsManager:
    """Loads, validates, and persists AppSettings safely."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path or default_config_path()
        self.settings = self.load()

    def load(self) -> AppSettings:
        """Load settings from disk, falling back cleanly to defaults."""
        if not self.path.exists():
            cfg = AppSettings()
            cfg.clamp()
            return cfg
        try:
            raw: dict[str, Any] = json.loads(self.path.read_text(encoding="utf-8"))
            valid_keys = {f.name for f in AppSettings.__dataclass_fields__.values()}
            filtered = {k: v for k, v in raw.items() if k in valid_keys}
            cfg = AppSettings(**filtered)
            cfg.clamp()
            return cfg
        except (OSError, ValueError, TypeError):
            cfg = AppSettings()
            cfg.clamp()
            return cfg

    def save(self) -> bool:
        """Persist current settings to disk atomically."""
        self.settings.clamp()
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp_path = self.path.with_suffix(".tmp")
            tmp_path.write_text(
                json.dumps(asdict(self.settings), indent=2),
                encoding="utf-8",
            )
            tmp_path.replace(self.path)
            return True
        except OSError:
            return False

    def update(self, **kwargs: Any) -> AppSettings:
        """Update one or more settings fields and save."""
        for key, value in kwargs.items():
            if hasattr(self.settings, key):
                setattr(self.settings, key, value)
        self.settings.clamp()
        self.save()
        return self.settings
