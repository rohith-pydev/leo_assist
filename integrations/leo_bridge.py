"""LEO AI Assistant visual bridge (non-duplicating integration layer).

The Dynamic Island acts strictly as LEO's visual HUD and voice-entry trigger.
It NEVER duplicates microphone capture, wake-word detection, STT, or LLM logic.

Supports two integration modes:
1. In-process runtime attachment (`attach_runtime`) when launched inside the
   existing LEO Python project.
2. Local HTTP/JSON bridge to LEO's local gateway (default `127.0.0.1:8765`),
   gracefully displaying an explicit `LEO Offline` inactive state when LEO is
   not running.
"""

from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
from typing import Any, Protocol, runtime_checkable

from config.settings import AppSettings
from core.event_bus import IslandEventBus, LeoRunState, LeoStatusData


@runtime_checkable
class LeoRuntimeProtocol(Protocol):
    """Minimal duck-typed contract for attaching directly to an existing LEO runtime."""

    def trigger_voice_interaction(self) -> None: ...


class LeoBridgeService:
    """Connects the Dynamic Island HUD to LEO's runtime or local gateway."""

    def __init__(self, event_bus: IslandEventBus, settings: AppSettings) -> None:
        self._bus = event_bus
        self._settings = settings
        self._runtime: Any = None
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._last_status: LeoStatusData | None = None

    @property
    def current_status(self) -> LeoStatusData:
        return self._last_status or LeoStatusData()

    def attach_runtime(self, leo_runtime: Any) -> None:
        """Attach an in-process LEO runtime object directly."""
        self._runtime = leo_runtime
        self.push_status(
            state=LeoRunState.IDLE,
            response_text="Ready for 'Hey LEO'",
            connected=True,
        )

    def push_status(
        self,
        state: LeoRunState | str,
        response_text: str = "",
        active_tool: str = "",
        connected: bool = True,
    ) -> None:
        """Allow an in-process LEO runtime to push real-time state updates."""
        try:
            parsed_state = state if isinstance(state, LeoRunState) else LeoRunState(str(state).lower())
        except ValueError:
            parsed_state = LeoRunState.IDLE

        labels = {
            LeoRunState.INACTIVE: "LEO Offline",
            LeoRunState.IDLE: "LEO Ready",
            LeoRunState.LISTENING: "Listening...",
            LeoRunState.PROCESSING: "Thinking...",
            LeoRunState.SPEAKING: "Speaking",
            LeoRunState.TOOL_EXECUTING: f"Running {active_tool}" if active_tool else "Running Tool...",
            LeoRunState.ERROR: "LEO Error",
        }
        payload = LeoStatusData(
            connected=connected,
            state=parsed_state,
            response_text=response_text.strip(),
            active_tool=active_tool.strip(),
            status_text=labels.get(parsed_state, "LEO"),
        )
        self._emit_if_changed(payload)

    def activate_voice(self) -> bool:
        """Request LEO to start listening via in-process runtime or local gateway."""
        if self._runtime is not None:
            for method_name in ("trigger_voice_interaction", "start_listening", "activate_voice"):
                fn = getattr(self._runtime, method_name, None)
                if callable(fn):
                    threading.Thread(target=fn, daemon=True).start()
                    return True

        if not self._settings.leo_enabled:
            return False

        def _post_activate() -> None:
            url = (
                f"http://{self._settings.leo_gateway_host}:"
                f"{self._settings.leo_gateway_port}"
                f"{self._settings.leo_activate_endpoint}"
            )
            req = urllib.request.Request(
                url,
                data=b'{"source": "dynamic_island"}',
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            try:
                with urllib.request.urlopen(req, timeout=1.2):
                    pass
            except Exception:
                pass

        threading.Thread(target=_post_activate, daemon=True).start()
        return True

    def start(self) -> None:
        """Start lightweight local gateway polling if not attached in-process."""
        if not self._settings.leo_enabled:
            self._emit_if_changed(LeoStatusData(connected=False, state=LeoRunState.INACTIVE, status_text="LEO Disabled"))
            return
        if self._runtime is not None:
            return
        if self._thread is not None and self._thread.is_alive():
            return

        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._poll_gateway_loop,
            name="DynamicIsland-LeoBridge",
            daemon=True,
        )
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=1.5)
        self._thread = None

    def _emit_if_changed(self, data: LeoStatusData) -> None:
        if data != self._last_status:
            self._last_status = data
            self._bus.leo_updated.emit(data)

    def _poll_gateway_loop(self) -> None:
        url = (
            f"http://{self._settings.leo_gateway_host}:"
            f"{self._settings.leo_gateway_port}"
            f"{self._settings.leo_status_endpoint}"
        )
        interval_s = max(0.6, self._settings.leo_poll_interval_ms / 1000.0)

        while not self._stop_event.is_set():
            try:
                with urllib.request.urlopen(url, timeout=0.6) as resp:
                    raw = json.loads(resp.read().decode("utf-8"))
                    self.push_status(
                        state=raw.get("state", "idle"),
                        response_text=str(raw.get("response", raw.get("message", ""))),
                        active_tool=str(raw.get("active_tool", raw.get("tool", ""))),
                        connected=True,
                    )
            except (urllib.error.URLError, TimeoutError, ValueError, OSError):
                self._emit_if_changed(
                    LeoStatusData(
                        connected=False,
                        state=LeoRunState.INACTIVE,
                        response_text="",
                        active_tool="",
                        status_text="LEO Offline",
                    )
                )
            self._stop_event.wait(interval_s)
