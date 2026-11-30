"""Notification queue and Windows UserNotificationListener bridge."""

from __future__ import annotations

import asyncio
import sys
import threading
import uuid
from collections import deque
from typing import Any

from config.settings import AppSettings
from core.event_bus import IslandEventBus, NotificationData

IS_WINDOWS = sys.platform == "win32"


class NotificationService:
    """Manages incoming notifications with live Windows system toast listening."""

    def __init__(
        self,
        event_bus: IslandEventBus,
        settings: AppSettings,
        max_history: int = 25,
    ) -> None:
        self._bus = event_bus
        self._settings = settings
        self._history: deque[NotificationData] = deque(maxlen=max_history)
        self._pending: deque[NotificationData] = deque()
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._loop: asyncio.AbstractEventLoop | None = None

    @property
    def history(self) -> list[NotificationData]:
        return list(self._history)

    @property
    def pending_count(self) -> int:
        return len(self._pending)

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._listener_thread,
            name="DynamicIsland-NotificationListener",
            daemon=True,
        )
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=1.2)
        self._thread = None

    def _listener_thread(self) -> None:
        if not IS_WINDOWS:
            return

        try:
            import winrt.windows.ui.notifications as un
            import winrt.windows.ui.notifications.management as unm
        except ImportError:
            return

        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        self._loop = loop

        async def _run() -> None:
            try:
                listener = unm.UserNotificationListener.current
                access = await listener.request_access_async()
                if access != unm.UserNotificationListenerAccessStatus.ALLOWED:
                    return

                # Seed existing notification IDs so we don't spam notifications from earlier
                seen_ids: set[int] = set()
                try:
                    existing = await listener.get_notifications_async(un.NotificationKinds.TOAST)
                    for n in existing:
                        seen_ids.add(n.id)
                except Exception:
                    pass

                while not self._stop_event.is_set():
                    try:
                        toasts = await listener.get_notifications_async(un.NotificationKinds.TOAST)
                        for n in toasts:
                            if n.id not in seen_ids:
                                seen_ids.add(n.id)

                                app_name = "Windows"
                                try:
                                    if n.app_info and n.app_info.display_info:
                                        app_name = (
                                            n.app_info.display_info.display_name or "Windows"
                                        )
                                except Exception:
                                    pass

                                title = "New Notification"
                                message = ""
                                try:
                                    binding = n.notification.visual.get_binding(
                                        un.KnownNotificationBindings.toast_generic
                                    )
                                    if binding:
                                        texts = [
                                            t.text
                                            for t in binding.get_text_elements()
                                            if t and t.text
                                        ]
                                        if len(texts) > 0:
                                            title = texts[0]
                                        if len(texts) > 1:
                                            message = texts[1]
                                except Exception:
                                    pass

                                self.push(
                                    title=title,
                                    message=message,
                                    app_name=app_name,
                                    icon_name="bell",
                                )
                    except Exception:
                        pass

                    await asyncio.sleep(1.2)
            except Exception:
                pass

        try:
            loop.run_until_complete(_run())
        finally:
            loop.close()
            self._loop = None

    def push(
        self,
        title: str,
        message: str,
        app_name: str = "System",
        icon_name: str = "bell",
        duration_ms: int | None = None,
        priority: int = 1,
    ) -> NotificationData | None:
        """Queue and emit a notification unless Do Not Disturb blocks it."""
        # Detect if this is an incoming phone / mobile call
        combined = f"{title} {message} {app_name}".lower()
        is_call_keyword = any(k in combined for k in ("incoming call", "calling...", "incoming voice", "incoming video", "call from", "voice call", "is calling", "incoming"))
        is_phone_app = any(p in app_name.lower() for p in ("phone link", "your phone", "calls", "link to windows"))
        if is_call_keyword or (is_phone_app and any(w in combined for w in ("call", "calling", "ring", "voice", "audio"))):
            from core.event_bus import CallData
            caller = title.replace("Incoming call from", "").replace("Incoming call", "").strip() or title
            self._bus.call_updated.emit(CallData(
                caller_name=caller,
                caller_number=message if any(c.isdigit() for c in message) else "",
                app_name=app_name,
                is_ringing=True,
                is_video="video" in combined,
            ))
            return None

        item = NotificationData(
            notification_id=uuid.uuid4().hex[:10],
            title=title.strip() or "Notification",
            message=message.strip(),
            app_name=app_name.strip() or "System",
            icon_name=icon_name,
            duration_ms=duration_ms or self._settings.notification_duration_ms,
            priority=priority,
        )
        self._history.appendleft(item)

        if self._settings.do_not_disturb and priority < 2:
            return item

        self._pending.append(item)
        self._bus.notification_received.emit(item)
        return item

    def pop_next(self) -> NotificationData | None:
        if not self._pending:
            return None
        return self._pending.popleft()

    def clear_history(self) -> None:
        self._history.clear()
        self._pending.clear()
