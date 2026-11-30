"""Pomodoro / Focus Timer service with Dynamic Island live countdown."""

from __future__ import annotations

import threading
from typing import Any

from core.event_bus import FocusTimerData, IslandEventBus, NotificationData


class FocusTimerService:
    """Manages a background 1-second focus countdown emitting FocusTimerData."""

    def __init__(self, event_bus: IslandEventBus, notification_service: Any | None = None) -> None:
        self._bus = event_bus
        self._notif = notification_service
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()
        self._active = False
        self._label = "Focus"
        self._remaining = 0
        self._total = 0

    def start_timer(self, minutes: float, label: str = "Focus") -> FocusTimerData:
        total_sec = max(10, int(round(minutes * 60)))
        with self._lock:
            self._active = True
            self._label = label.strip() or "Focus"
            self._total = total_sec
            self._remaining = total_sec
        self._emit()
        self._ensure_thread()
        return self.current()

    def stop_timer(self) -> FocusTimerData:
        with self._lock:
            self._active = False
            self._remaining = 0
            self._total = 0
        self._emit()
        return self.current()

    def current(self) -> FocusTimerData:
        with self._lock:
            return FocusTimerData(
                active=self._active,
                label=self._label,
                remaining_sec=self._remaining,
                total_sec=self._total,
            )

    def shutdown(self) -> None:
        self._stop_event.set()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=1.2)

    def _ensure_thread(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._tick_loop, name="LEO-FocusTimer", daemon=True)
        self._thread.start()

    def _emit(self) -> None:
        self._bus.focus_updated.emit(self.current())

    def _tick_loop(self) -> None:
        while not self._stop_event.is_set():
            self._stop_event.wait(1.0)
            if self._stop_event.is_set():
                break
            finished_label: str | None = None
            with self._lock:
                if not self._active:
                    continue
                self._remaining = max(0, self._remaining - 1)
                if self._remaining == 0:
                    self._active = False
                    finished_label = self._label
            self._emit()
            if finished_label is not None:
                if self._notif is not None:
                    self._notif.push(
                        title=f"{finished_label} Complete! 🎯",
                        message="Great job boss! Time for a quick break.",
                        app_name="Focus Sentinel",
                        icon_name="check",
                    )
                else:
                    self._bus.notification_received.emit(
                        NotificationData(
                            notification_id="focus_done",
                            title=f"{finished_label} Complete! 🎯",
                            message="Great job boss! Time for a quick break.",
                            app_name="Focus Sentinel",
                            icon_name="check",
                        )
                    )
