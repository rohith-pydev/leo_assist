"""Windows native system services and background telemetry monitors."""

from .media_service import MediaService
from .notification_service import NotificationService
from .system_monitor import SystemMonitorService
from .windows_dwm import (
    apply_island_window_effects,
    is_fullscreen_app_active,
    set_start_with_windows,
    get_start_with_windows,
)

__all__ = [
    "MediaService",
    "NotificationService",
    "SystemMonitorService",
    "apply_island_window_effects",
    "get_start_with_windows",
    "is_fullscreen_app_active",
    "set_start_with_windows",
]
