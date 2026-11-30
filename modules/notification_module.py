"""Notification banner widget for Notification Mode inside the Dynamic Island."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QIcon
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from assets.icons import render_icon_pixmap
from core.event_bus import NotificationData
from ui.theme import PALETTE

APP_BRAND_COLORS: dict[str, str] = {
    # Messaging
    "whatsapp": "#25D366",       # WhatsApp Emerald Green
    "telegram": "#24A1DE",       # Telegram Cyan
    "discord": "#5865F2",        # Discord Blurple
    "slack": "#E01E5A",          # Slack Magenta
    "teams": "#6264A7",          # MS Teams Violet
    "signal": "#3A76F0",         # Signal Blue
    "messenger": "#0084FF",      # Facebook Messenger Blue
    "messages": "#007AFF",       # Phone Link / SMS Blue
    "phone link": "#0078D7",     # Microsoft Phone Link
    "link to windows": "#0078D7",# Link to Windows
    "phone": "#34D399",          # Phone Link Calls
    # Browsers
    "chrome": "#F59E0B",         # Chrome Amber / Gold
    "edge": "#0078D7",           # Edge Blue
    "firefox": "#FF7139",        # Firefox Orange
    "brave": "#FB542B",          # Brave Lion Orange
    # Media & Social
    "spotify": "#1DB954",        # Spotify Green
    "youtube": "#FF0000",        # YouTube Red
    "instagram": "#E1306C",      # Instagram Magenta
    "twitter": "#1DA1F2",        # Twitter Sky
    "x": "#E5E7EB",              # X Crisp White
    # Dev & Tools
    "code": "#007ACC",           # VS Code Blue
    "terminal": "#38BDF8",       # Cyan
    "powershell": "#38BDF8",     # PS Cyan
    "cmd": "#4ADE80",            # CMD Emerald
    "github": "#F3F4F6",         # GitHub White
    # Wellness & Reminders
    "water": "#06B6D4",          # Refreshing Aqua Cyan
    "hydration": "#06B6D4",      # Aqua Cyan
    "health": "#10B981",         # Emerald Vitality Green
    "posture": "#8B5CF6",        # Calming Lavender Violet
    "charging": "#22C55E",       # MagSafe Neon Green
    # Default Windows / System
    "windows": "#60A5FA",        # Windows Frost Blue
    "security": "#EF4444",       # Security Crimson
    "battery": "#10B981",        # Emerald
}


def resolve_app_color(app_name: str) -> QColor:
    name_clean = (app_name or "").lower().replace(".exe", "").strip()
    for key, hex_code in APP_BRAND_COLORS.items():
        if key in name_clean:
            return QColor(hex_code)
    return QColor("#60A5FA")


class NotificationModule(QWidget):
    """Fluid liquid glass notification banner with smooth tap-to-dismiss interaction."""

    module_id = "notifications"
    display_name = "Notifications"

    dismiss_requested = Signal()
    expand_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Click to dismiss")

        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 2, 18, 2)
        layout.setSpacing(12)
        layout.setAlignment(Qt.AlignmentFlag.AlignVCenter)

        self.icon_label = QLabel(self)
        self.icon_label.setFixedSize(36, 36)
        self.icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.icon_label.setStyleSheet(
            "background-color: rgba(255, 255, 255, 0.12); "
            "border: 1px solid rgba(255, 255, 255, 0.22); border-radius: 12px;"
        )

        col = QVBoxLayout()
        col.setSpacing(3)
        col.setAlignment(Qt.AlignmentFlag.AlignVCenter)

        top_row = QHBoxLayout()
        top_row.setSpacing(8)
        self.title_label = QLabel("Notification", self)
        self.title_label.setStyleSheet(
            "font-family: 'Segoe UI Variable Display', 'Segoe UI', sans-serif; "
            "font-size: 13px; font-weight: 600; color: #FFFFFF;"
        )

        self.app_label = QLabel("Windows", self)
        self.app_label.setObjectName("PillBadge")
        self.app_label.setStyleSheet(
            "border-radius: 9px; padding: 2px 10px; "
            "font-size: 10px; font-weight: 600;"
        )

        top_row.addWidget(self.title_label)
        top_row.addStretch(1)
        top_row.addWidget(self.app_label)

        self.message_label = QLabel("", self)
        self.message_label.setStyleSheet(
            "font-family: 'Segoe UI Variable Text', 'Segoe UI', sans-serif; "
            "font-size: 11px; color: rgba(255, 255, 255, 0.88);"
        )
        self.message_label.setWordWrap(False)

        col.addLayout(top_row)
        col.addWidget(self.message_label)

        layout.addWidget(self.icon_label)
        layout.addLayout(col, 1)

    def mousePressEvent(self, event) -> None:
        """Fluid dismissal on tapping or clicking anywhere on the notification banner."""
        self.dismiss_requested.emit()
        super().mousePressEvent(event)

    def set_notification(self, item: NotificationData, app_color: QColor | None = None) -> None:
        color = app_color or resolve_app_color(item.app_name)
        icon_name = item.icon_name or "bell"

        # Frosted glass styling themed with app's signature brand color
        r, g, b = color.red(), color.green(), color.blue()
        self.icon_label.setStyleSheet(
            f"background-color: rgba({r}, {g}, {b}, 0.25); "
            f"border: 1.2px solid rgba({r}, {g}, {b}, 0.65); border-radius: 12px;"
        )
        self.icon_label.setPixmap(render_icon_pixmap(icon_name, 20, color.name()))

        self.app_label.setStyleSheet(
            f"background-color: rgba({r}, {g}, {b}, 0.24); "
            f"border: 1px solid rgba({r}, {g}, {b}, 0.55); border-radius: 10px; "
            f"color: {color.name()}; font-weight: 700; font-size: 10px; padding: 2px 10px;"
        )

        title = item.title if len(item.title) <= 34 else item.title[:33] + "…"
        msg = item.message if len(item.message) <= 58 else item.message[:57] + "…"
        self.title_label.setText(title)
        self.title_label.setStyleSheet(
            "font-family: 'Segoe UI Variable Display', 'Segoe UI', sans-serif; "
            "font-size: 13px; font-weight: 700; color: #FFFFFF;"
        )
        self.app_label.setText(item.app_name[:16] or "Windows")
        self.message_label.setText(msg)
        self.message_label.setStyleSheet(
            "font-family: 'Segoe UI Variable Text', 'Segoe UI', sans-serif; "
            "font-size: 11px; color: #E2E8F0;"
        )
