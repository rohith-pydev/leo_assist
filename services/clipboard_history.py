"""Background clipboard history tracker for AI summarization & recall."""

from __future__ import annotations

import sys
import threading
from collections import deque


class ClipboardHistoryService:
    """Tracks the last 10 unique text items copied to the Windows clipboard."""

    def __init__(self, max_items: int = 10) -> None:
        self._items: deque[str] = deque(maxlen=max_items)
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if sys.platform != "win32":
            return
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._poll_loop, name="LEO-ClipboardHistory", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=1.2)

    def add_item(self, text: str) -> None:
        cleaned = text.strip()
        if not cleaned:
            return
        with self._lock:
            if self._items and self._items[0] == cleaned:
                return
            self._items.appendleft(cleaned[:2000])

    def history(self) -> list[str]:
        with self._lock:
            return list(self._items)

    def _poll_loop(self) -> None:
        import win32clipboard

        while not self._stop_event.is_set():
            try:
                win32clipboard.OpenClipboard()
                try:
                    if win32clipboard.IsClipboardFormatAvailable(win32clipboard.CF_UNICODETEXT):
                        val = str(win32clipboard.GetClipboardData(win32clipboard.CF_UNICODETEXT))
                        self.add_item(val)
                finally:
                    win32clipboard.CloseClipboard()
            except Exception:
                pass
            self._stop_event.wait(1.5)
