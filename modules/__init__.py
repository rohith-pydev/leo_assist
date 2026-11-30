"""Independent functional modules for the Windows Dynamic Island HUD."""

from .base import IslandModule
from .battery_module import BatteryModule
from .clock_module import ClockModule
from .leo_module import LeoModule
from .media_module import MediaModule
from .mic_module import MicModule
from .notification_module import NotificationModule
from .quick_settings_module import QuickSettingsModule
from .volume_module import VolumeModule

__all__ = [
    "BatteryModule",
    "ClockModule",
    "IslandModule",
    "LeoModule",
    "MediaModule",
    "MicModule",
    "NotificationModule",
    "QuickSettingsModule",
    "VolumeModule",
]
