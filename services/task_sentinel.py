"""Terminal & Build Sentinel service and CLI wrapper for Windows Dynamic Island."""

from __future__ import annotations

import json
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any

from core.event_bus import BuildTaskData, IslandEventBus

SENTINEL_PORT = 8766


class _SentinelRequestHandler(BaseHTTPRequestHandler):
    service: TaskSentinelService | None = None

    def do_POST(self) -> None:
        content_len = int(self.headers.get("Content-Length", 0))
        post_data = self.rfile.read(content_len).decode("utf-8") if content_len > 0 else "{}"
        try:
            payload = json.loads(post_data)
        except Exception:
            payload = {}

        path = self.path.rstrip("/")
        if self.service is None:
            self.send_response(500)
            self.end_headers()
            return

        if path == "/task/start":
            self.service.start_task(
                name=payload.get("name", "CLI Command"),
                tool=payload.get("tool", "Terminal"),
                message=payload.get("message", "Running task..."),
            )
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b'{"status": "started"}')
        elif path == "/task/progress":
            self.service.update_progress(
                progress=int(payload.get("progress", -1)),
                message=payload.get("message", ""),
            )
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b'{"status": "updated"}')
        elif path == "/task/finish":
            self.service.finish_task(
                status=payload.get("status", "success"),
                message=payload.get("message", "Completed"),
                duration_sec=float(payload.get("duration_sec", 0.0)),
            )
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b'{"status": "finished"}')
        elif path == "/notify":
            import uuid
            from core.event_bus import NotificationData
            notif = NotificationData(
                notification_id=str(uuid.uuid4()),
                title=payload.get("title", "Notification"),
                message=payload.get("message", "Test alert"),
                app_name=payload.get("app_name", "Windows"),
                icon_name=payload.get("icon_name", "bell"),
                duration_ms=int(payload.get("duration_ms", 4500)),
            )
            self.service._bus.notification_received.emit(notif)
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b'{"status": "notified"}')
        elif path == "/call/incoming":
            from core.event_bus import CallData
            call = CallData(
                caller_name=payload.get("caller", payload.get("caller_name", "Mobile Call")),
                caller_number=payload.get("number", payload.get("caller_number", "")),
                app_name=payload.get("app", payload.get("app_name", "Phone Link")),
                is_ringing=True,
                is_video=bool(payload.get("is_video", False)),
            )
            self.service._bus.call_updated.emit(call)
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b'{"status": "ringing"}')
        elif path == "/call/end":
            from core.event_bus import CallData
            self.service._bus.call_updated.emit(CallData(is_ringing=False, is_active=False))
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b'{"status": "ended"}')
        else:
            self.send_response(404)
            self.end_headers()

    def do_GET(self) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(b'{"status": "online", "service": "DynamicIsland-TaskSentinel"}')

    def log_message(self, format: str, *args: Any) -> None:
        # Suppress noisy HTTP stdout logging
        pass


class TaskSentinelService:
    """Monitors background CLI build tasks and notifies the Dynamic Island."""

    def __init__(self, event_bus: IslandEventBus, port: int = SENTINEL_PORT) -> None:
        self._bus = event_bus
        self._port = port
        self._server: HTTPServer | None = None
        self._thread: threading.Thread | None = None
        self._current_task: BuildTaskData = BuildTaskData()
        self._start_time: float = 0.0

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return

        def _run() -> None:
            try:
                _SentinelRequestHandler.service = self
                server = HTTPServer(("127.0.0.1", self._port), _SentinelRequestHandler)
                self._server = server
                server.serve_forever()
            except Exception:
                pass

        self._thread = threading.Thread(
            target=_run, name="DynamicIsland-TaskSentinel", daemon=True
        )
        self._thread.start()

    def stop(self) -> None:
        if self._server is not None:
            try:
                self._server.shutdown()
                self._server.server_close()
            except Exception:
                pass
            self._server = None
        self._thread = None

    def start_task(self, name: str, tool: str = "CLI", message: str = "Running...") -> None:
        self._start_time = time.monotonic()
        self._current_task = BuildTaskData(
            task_id=str(int(self._start_time)),
            name=name,
            tool=tool,
            state="running",
            progress=0,
            message=message,
            duration_sec=0.0,
        )
        self._bus.build_task_updated.emit(self._current_task)

    def update_progress(self, progress: int, message: str = "") -> None:
        dur = time.monotonic() - self._start_time if self._start_time > 0 else 0.0
        self._current_task = BuildTaskData(
            task_id=self._current_task.task_id,
            name=self._current_task.name,
            tool=self._current_task.tool,
            state="running",
            progress=progress,
            message=message or self._current_task.message,
            duration_sec=dur,
        )
        self._bus.build_task_updated.emit(self._current_task)

    def finish_task(self, status: str, message: str = "", duration_sec: float = 0.0) -> None:
        dur = duration_sec or (time.monotonic() - self._start_time if self._start_time > 0 else 0.0)
        self._current_task = BuildTaskData(
            task_id=self._current_task.task_id,
            name=self._current_task.name,
            tool=self._current_task.tool,
            state="success" if status in ("success", "ok", "0") else "error",
            progress=100,
            message=message,
            duration_sec=dur,
        )
        self._bus.build_task_updated.emit(self._current_task)


def run_cli_wrapper(args: list[str]) -> int:
    """CLI wrapper: executes a command and streams its lifecycle to the Dynamic Island."""
    import urllib.request
    import argparse

    parser = argparse.ArgumentParser(description="Wrap a command with Dynamic Island Task Sentinel")
    parser.add_argument("--name", default="Command", help="Task name shown in the Island")
    parser.add_argument("--tool", default="CLI", help="Tool badge (e.g. Vite, Cargo, Git)")
    parser.add_argument("command", nargs=argparse.REMAINDER, help="The command to run")
    parsed = parser.parse_args(args)

    if not parsed.command:
        print("Usage: python -m services.task_sentinel --name 'Build' -- <command>")
        return 1

    cmd = parsed.command
    if cmd and cmd[0] == "--":
        cmd = cmd[1:]

    def _post(endpoint: str, data: dict) -> None:
        try:
            req = urllib.request.Request(
                f"http://127.0.0.1:{SENTINEL_PORT}{endpoint}",
                data=json.dumps(data).encode("utf-8"),
                headers={"Content-Type": "application/json"},
            )
            urllib.request.urlopen(req, timeout=0.8)
        except Exception:
            pass

    _post("/task/start", {"name": parsed.name, "tool": parsed.tool, "message": "Running..."})
    t0 = time.monotonic()
    ret = subprocess.call(cmd, shell=True)
    dur = time.monotonic() - t0

    if ret == 0:
        _post("/task/finish", {"status": "success", "duration_sec": dur, "message": f"Passed in {dur:.1f}s"})
    else:
        _post("/task/finish", {"status": "error", "duration_sec": dur, "message": f"Failed (exit {ret})"})

    return ret


if __name__ == "__main__":
    sys.exit(run_cli_wrapper(sys.argv[1:]))
