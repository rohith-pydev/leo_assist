"""UI package for the Windows Dynamic Island glassmorphism HUD."""

from .island_window import DynamicIslandWindow
from .theme import PALETTE, build_glass_stylesheet
from .tray_manager import TrayManager

__all__ = ["DynamicIslandWindow", "PALETTE", "TrayManager", "build_glass_stylesheet"]
