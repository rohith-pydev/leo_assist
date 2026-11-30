"""Typed data payloads and Qt signal bus for decoupled module updates."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum


@dataclass(frozen=True)
class BatteryData:
    available: bool = False
    percent: int = 0
    plugged_in: bool = False
    seconds_left: int | None = None
    status_text: str = "Inactive"


@dataclass(frozen=True)
class VolumeData:
    available: bool = False
    level: int = 0  # 0..100
    muted: bool = False
    device_name: str = ""
    status_text: str = "Inactive"


@dataclass(frozen=True)
class MediaData:
    available: bool = False
    is_playing: bool = False
    title: str = ""
    artist: str = ""
    album: str = ""
    app_name: str = ""
    can_play_pause: bool = False
    can_next: bool = False
    can_previous: bool = False
    status_text: str = "No Media"
    thumbnail_bytes: bytes | None = None
    position_sec: float = 0.0
    duration_sec: float = 0.0


@dataclass(frozen=True)
class MicData:
    available: bool = True
    in_use: bool = False
    active_apps: tuple[str, ...] = ()
    status_text: str = "Idle"


@dataclass(frozen=True)
class CameraData:
    available: bool = True
    in_use: bool = False
    active_apps: tuple[str, ...] = ()
    status_text: str = "Camera Idle"


@dataclass(frozen=True)
class NetworkData:
    is_downloading: bool = False
    speed_mbps: float = 0.0
    speed_str: str = ""
    total_received_mb: float = 0.0


@dataclass(frozen=True)
class LyricsData:
    track_key: str = ""
    current_line: str = ""
    next_line: str = ""
    has_lyrics: bool = False


@dataclass(frozen=True)
class BuildTaskData:
    task_id: str = ""
    name: str = ""
    tool: str = "CLI"
    state: str = "idle"  # idle, running, success, error
    progress: int = 0    # 0..100 (-1 for indeterminate)
    message: str = ""
    duration_sec: float = 0.0


@dataclass(frozen=True)
class CallData:
    caller_name: str = ""
    caller_number: str = ""
    app_name: str = "Phone Link"
    is_ringing: bool = False
    is_active: bool = False
    is_video: bool = False
    duration_sec: int = 0


class LeoRunState(str, Enum):
    INACTIVE = "inactive"
    IDLE = "idle"
    LISTENING = "listening"
    PROCESSING = "processing"
    SPEAKING = "speaking"
    TOOL_EXECUTING = "tool_executing"
    ERROR = "error"


@dataclass(frozen=True)
class LeoStatusData:
    connected: bool = False
    state: LeoRunState = LeoRunState.INACTIVE
    response_text: str = ""
    active_tool: str = ""
    status_text: str = "LEO Offline"
    pending_confirmation: str = ""


@dataclass(frozen=True)
class NotificationData:
    notification_id: str
    title: str
    message: str
    app_name: str = "Windows"
    icon_name: str = "bell"
    timestamp: datetime = field(default_factory=datetime.now)
    duration_ms: int | None = None
    priority: int = 1  # 1 = normal, 2 = high


@dataclass(frozen=True)
class AppActivityData:
    app_name: str = ""
    window_title: str = ""
    is_fullscreen: bool = False


@dataclass(frozen=True)
class FocusTimerData:
    active: bool = False
    label: str = "Focus"
    remaining_sec: int = 0
    total_sec: int = 0


try:
    from PySide6.QtCore import QObject, Signal

    class IslandEventBus(QObject):
        """Thread-safe Qt event bus connecting background services to the UI."""

        battery_updated = Signal(object)
        volume_updated = Signal(object)
        media_updated = Signal(object)
        mic_updated = Signal(object)
        leo_updated = Signal(object)
        notification_received = Signal(object)
        app_activity_updated = Signal(object)
        camera_updated = Signal(object)
        network_updated = Signal(object)
        lyrics_updated = Signal(object)
        build_task_updated = Signal(object)
        call_updated = Signal(object)
        fullscreen_changed = Signal(bool)
        settings_changed = Signal(object)
        focus_updated = Signal(object)

        def __init__(self, parent: QObject | None = None) -> None:
            super().__init__(parent)

except ImportError:  # pragma: no cover - allows headless unit testing without PySide6

    class _FallbackSignal:
        def __init__(self) -> None:
            self._slots: list = []

        def connect(self, fn) -> None:
            self._slots.append(fn)

        def emit(self, *args) -> None:
            for fn in list(self._slots):
                fn(*args)

    class IslandEventBus:  # type: ignore[no-redef]
        """Lightweight fallback event bus for non-Qt test environments."""

        def __init__(self, parent=None) -> None:
            self.battery_updated = _FallbackSignal()
            self.volume_updated = _FallbackSignal()
            self.media_updated = _FallbackSignal()
            self.mic_updated = _FallbackSignal()
            self.leo_updated = _FallbackSignal()
            self.notification_received = _FallbackSignal()
            self.app_activity_updated = _FallbackSignal()
            self.camera_updated = _FallbackSignal()
            self.network_updated = _FallbackSignal()
            self.lyrics_updated = _FallbackSignal()
            self.build_task_updated = _FallbackSignal()
            self.call_updated = _FallbackSignal()
            self.fullscreen_changed = _FallbackSignal()
            self.settings_changed = _FallbackSignal()
            self.focus_updated = _FallbackSignal()
