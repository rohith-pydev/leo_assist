"""Hydration and Ergonomic Health Sentinel service for Windows Dynamic Island."""

from __future__ import annotations

import time
from typing import Any

from PySide6.QtCore import QObject, QTimer

from config.settings import AppSettings, SettingsManager
from core.event_bus import IslandEventBus, NotificationData
from services.notification_service import NotificationService


class WellnessService(QObject):
    """Monitors sedentary time and schedules scheduled hydration & posture reminders."""

    HEALTH_TIPS = [
        (
            "Posture & Spine Check 🧘",
            "Sit tall, roll your shoulders back, unclench your jaw, and align your neck with your spine.",
        ),
        (
            "20-20-20 Eye Rest Rule 👁️",
            "Look away from the screen at an object 20 feet away for 20 seconds to prevent digital eye strain.",
        ),
        (
            "Stand Up & Move 🚶",
            "You've been seated for a while! Stand up, stretch your legs, and take a quick 1-minute walk.",
        ),
        (
            "Deep Breathing Reset 🌬️",
            "Inhale deeply through your nose for 4 seconds, hold for 4, and exhale slowly for 6.",
        ),
    ]

    def __init__(
        self,
        event_bus: IslandEventBus,
        settings_mgr: SettingsManager,
        notification_service: NotificationService,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._bus = event_bus
        self._settings_mgr = settings_mgr
        self._settings: AppSettings = settings_mgr.settings
        self._notif_service = notification_service

        self._last_water_time: float = time.monotonic()
        self._last_health_time: float = time.monotonic()
        self._health_tip_index: int = 0

        # Background 30-second cadence timer
        self._timer = QTimer(self)
        self._timer.setInterval(30_000)
        self._timer.timeout.connect(self._check_wellness_intervals)

    def start(self) -> None:
        """Start the wellness monitoring timers."""
        self._last_water_time = time.monotonic()
        self._last_health_time = time.monotonic()
        self._timer.start()

    def stop(self) -> None:
        """Halt the wellness monitoring timers."""
        self._timer.stop()

    def _check_wellness_intervals(self) -> None:
        now = time.monotonic()

        # 1. Hydration / Water Reminder
        if self._settings.enable_water_reminder:
            interval_sec = max(10, self._settings.water_interval_mins * 60)
            if now - self._last_water_time >= interval_sec:
                self._last_water_time = now
                self.trigger_water_reminder()

        # 2. Health & Posture Reminder
        if self._settings.enable_health_reminder:
            interval_sec = max(10, self._settings.health_interval_mins * 60)
            if now - self._last_health_time >= interval_sec:
                self._last_health_time = now
                self.trigger_health_reminder()

    def trigger_water_reminder(self) -> None:
        """Trigger an instant hydration reminder notification."""
        current = self._settings.daily_water_count
        goal = self._settings.daily_water_goal
        msg = f"Time for a fresh glass of water! ({current}/{goal} glasses today) — Stay hydrated & energized."
        self._notif_service.push(
            title="Hydration Reminder 💧",
            message=msg,
            app_name="Water Tracker",
            icon_name="droplet",
            duration_ms=7000,
        )

    def trigger_health_reminder(self) -> None:
        """Trigger an instant posture / eye rest / stretch notification."""
        title, msg = self.HEALTH_TIPS[self._health_tip_index % len(self.HEALTH_TIPS)]
        self._health_tip_index += 1
        self._notif_service.push(
            title=title,
            message=msg,
            app_name="Health Sentinel",
            icon_name="heart",
            duration_ms=7500,
        )

    def log_water_glass(self) -> int:
        """Increment daily water intake by 1 glass and return total."""
        new_count = self._settings.daily_water_count + 1
        self._settings_mgr.update(daily_water_count=new_count)
        self._last_water_time = time.monotonic()  # Reset reminder timer

        self._notif_service.push(
            title="Water Logged! 💧",
            message=f"Awesome! Glass {new_count} of {self._settings.daily_water_goal} recorded for today.",
            app_name="Water Tracker",
            icon_name="check",
            duration_ms=4000,
        )
        return new_count
