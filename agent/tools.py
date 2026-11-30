"""Comprehensive Windows system control toolset for the LEO AI Personal Assistant.

Each tool is declared with a Gemini-compatible JSON schema, a Python handler,
and a safety classification (`is_destructive`) so risky operations can require
explicit user confirmation before execution.
"""

from __future__ import annotations

import ctypes
import datetime
import json
import os
import shutil
import subprocess
import sys
import threading
import urllib.parse
import webbrowser
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

import psutil

from core.event_bus import IslandEventBus, NotificationData

IS_WINDOWS = sys.platform == "win32"

# Common Windows app aliases -> launch target or executable
APP_ALIASES: dict[str, str] = {
    "chrome": "chrome",
    "google chrome": "chrome",
    "edge": "msedge",
    "microsoft edge": "msedge",
    "firefox": "firefox",
    "notepad": "notepad",
    "calculator": "calc",
    "calc": "calc",
    "paint": "mspaint",
    "explorer": "explorer",
    "file explorer": "explorer",
    "files": "explorer",
    "terminal": "wt",
    "windows terminal": "wt",
    "cmd": "cmd",
    "command prompt": "cmd",
    "powershell": "powershell",
    "vscode": "code",
    "vs code": "code",
    "visual studio code": "code",
    "task manager": "taskmgr",
    "settings": "ms-settings:",
    "windows settings": "ms-settings:",
    "control panel": "control",
    "spotify": "spotify:",
    "discord": "discord:",
    "whatsapp": "whatsapp:",
    "word": "winword",
    "excel": "excel",
    "powerpoint": "powerpnt",
    "snipping tool": "snippingtool",
    "clock": "ms-clock:",
    "store": "ms-windows-store:",
    "microsoft store": "ms-windows-store:",
}

# Virtual key codes for Win32 SendInput hotkeys
VK_MAP: dict[str, int] = {
    "ctrl": 0x11,
    "control": 0x11,
    "alt": 0x12,
    "shift": 0x10,
    "win": 0x5B,
    "windows": 0x5B,
    "enter": 0x0D,
    "return": 0x0D,
    "tab": 0x09,
    "esc": 0x1B,
    "escape": 0x1B,
    "space": 0x20,
    "backspace": 0x08,
    "delete": 0x2E,
    "del": 0x2E,
    "up": 0x26,
    "down": 0x28,
    "left": 0x25,
    "right": 0x27,
    "home": 0x24,
    "end": 0x23,
    "pageup": 0x21,
    "pagedown": 0x22,
    "volume_up": 0xAF,
    "volume_down": 0xAE,
    "volume_mute": 0xAD,
    "media_play_pause": 0xB3,
    "media_next": 0xB0,
    "media_prev": 0xB1,
    "printscreen": 0x2C,
    "f1": 0x70, "f2": 0x71, "f3": 0x72, "f4": 0x73,
    "f5": 0x74, "f6": 0x75, "f7": 0x76, "f8": 0x77,
    "f9": 0x78, "f10": 0x79, "f11": 0x7A, "f12": 0x7B,
}


@dataclass(frozen=True)
class ToolSpec:
    """Metadata and executor for a single agent tool."""

    name: str
    description: str
    parameters: dict[str, Any]
    handler: Callable[..., dict[str, Any]]
    destructive: bool = False
    destructive_check: Callable[[dict[str, Any]], bool] | None = None

    def is_destructive(self, args: dict[str, Any]) -> bool:
        if self.destructive_check is not None:
            return bool(self.destructive_check(args))
        return self.destructive

    def to_gemini_tool(self) -> dict[str, Any]:
        return {
            "type": "function",
            "name": self.name,
            "description": self.description,
            "parameters": self.parameters,
        }


class SystemToolbox:
    """Provides safe and guarded Windows system control tools for LEO."""

    def __init__(
        self,
        event_bus: IslandEventBus | None = None,
        system_monitor: Any | None = None,
        media_service: Any | None = None,
        notification_service: Any | None = None,
        window_controller: Any | None = None,
        memory: Any | None = None,
        focus_timer: Any | None = None,
        clipboard_history: Any | None = None,
        mobile_bridge: Any | None = None,
    ) -> None:
        self._bus = event_bus
        self._system_monitor = system_monitor
        self._media_service = media_service
        self._notification_service = notification_service
        self._window = window_controller
        self._memory = memory
        self._focus_timer = focus_timer
        self._clipboard_history = clipboard_history
        self._mobile_bridge = mobile_bridge
        self._gemini_client_provider: Callable[[], Any | None] | None = None
        self._start_apps_cache: list[tuple[str, str]] | None = None
        self._specs: dict[str, ToolSpec] = {}
        self._register_all()

    def set_memory(self, memory: Any) -> None:
        self._memory = memory

    def set_gemini_client_provider(self, provider: Callable[[], Any | None]) -> None:
        self._gemini_client_provider = provider

    def attach_services(
        self,
        system_monitor: Any | None = None,
        media_service: Any | None = None,
        notification_service: Any | None = None,
        window_controller: Any | None = None,
    ) -> None:
        if system_monitor is not None:
            self._system_monitor = system_monitor
        if media_service is not None:
            self._media_service = media_service
        if notification_service is not None:
            self._notification_service = notification_service
        if window_controller is not None:
            self._window = window_controller

    @property
    def tools(self) -> dict[str, ToolSpec]:
        return self._specs

    def gemini_tool_declarations(self) -> list[dict[str, Any]]:
        return [spec.to_gemini_tool() for spec in self._specs.values()]

    def is_destructive(self, name: str, args: dict[str, Any]) -> bool:
        spec = self._specs.get(name)
        if spec is None:
            return False
        return spec.is_destructive(args)

    def execute(self, name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
        spec = self._specs.get(name)
        if spec is None:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        try:
            res = spec.handler(**(args or {}))
            if self._memory is not None and name not in ("recall_memory", "wait_seconds", "get_system_status"):
                summary = res.get("summary") or f"args={args} -> ok={res.get('ok')}"
                self._memory.add_action(name, str(summary))
            return res
        except TypeError as exc:
            return {"ok": False, "error": f"Invalid arguments for {name}: {exc}"}
        except Exception as exc:
            return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}

    def _register(self, spec: ToolSpec) -> None:
        self._specs[spec.name] = spec

    def _register_all(self) -> None:
        # 1. System Status
        self._register(
            ToolSpec(
                name="get_system_status",
                description="Get live PC status: CPU %, RAM %, disk %, battery %, charging state, and current time.",
                parameters={"type": "object", "properties": {}, "required": []},
                handler=self._get_system_status,
            )
        )

        # 2. Volume Control
        self._register(
            ToolSpec(
                name="set_volume",
                description="Set system master volume (0-100) or mute/unmute audio.",
                parameters={
                    "type": "object",
                    "properties": {
                        "level": {"type": "integer", "description": "Volume percentage 0..100"},
                        "muted": {"type": "boolean", "description": "Optional mute state"},
                    },
                },
                handler=self._set_volume,
            )
        )

        # 3. Brightness Control
        self._register(
            ToolSpec(
                name="set_brightness",
                description="Set laptop/monitor screen brightness percentage (0-100).",
                parameters={
                    "type": "object",
                    "properties": {
                        "level": {"type": "integer", "description": "Brightness 0..100"},
                    },
                    "required": ["level"],
                },
                handler=self._set_brightness,
            )
        )

        # 4. Media Control
        self._register(
            ToolSpec(
                name="media_control",
                description="Control active media playback: play_pause, next, or previous.",
                parameters={
                    "type": "object",
                    "properties": {
                        "action": {
                            "type": "string",
                            "enum": ["play_pause", "next", "previous"],
                            "description": "Playback action",
                        }
                    },
                    "required": ["action"],
                },
                handler=self._media_control,
            )
        )

        # 5. Dynamic Island HUD Control
        self._register(
            ToolSpec(
                name="control_island_hud",
                description="Control the Dynamic Island HUD: expand, collapse, switch_card (rings/leo/media/spectrum/settings), set_theme (cyber_obsidian/cosmic_aurora/emerald_matrix/sunset_horizon), or toggle DND.",
                parameters={
                    "type": "object",
                    "properties": {
                        "action": {
                            "type": "string",
                            "enum": ["expand", "collapse", "switch_card", "set_theme", "dnd_on", "dnd_off"],
                        },
                        "value": {
                            "type": "string",
                            "description": "Card name or theme name when using switch_card or set_theme",
                        },
                    },
                    "required": ["action"],
                },
                handler=self._control_island_hud,
            )
        )

        # 6. Open Application
        self._register(
            ToolSpec(
                name="open_application",
                description="Open a Windows application by name (e.g. chrome, vscode, notepad, terminal, spotify, explorer, calculator, settings).",
                parameters={
                    "type": "object",
                    "properties": {
                        "app_name": {"type": "string", "description": "Application name or executable"},
                        "args": {"type": "string", "description": "Optional command-line arguments"},
                    },
                    "required": ["app_name"],
                },
                handler=self._open_application,
            )
        )

        # 7. Close Application (destructive)
        self._register(
            ToolSpec(
                name="close_application",
                description="Close/terminate a running application by process or app name (e.g. notepad, chrome).",
                parameters={
                    "type": "object",
                    "properties": {
                        "process_name": {"type": "string", "description": "Process or application name"},
                    },
                    "required": ["process_name"],
                },
                handler=self._close_application,
                destructive=True,
            )
        )

        # 8. Window Control
        self._register(
            ToolSpec(
                name="window_control",
                description="Manage Windows desktop windows: minimize, maximize, restore, close_active, snap_left, snap_right, show_desktop, or focus_window by title.",
                parameters={
                    "type": "object",
                    "properties": {
                        "action": {
                            "type": "string",
                            "enum": [
                                "minimize",
                                "maximize",
                                "restore",
                                "close_active",
                                "snap_left",
                                "snap_right",
                                "show_desktop",
                                "focus_window",
                            ],
                        },
                        "title_filter": {
                            "type": "string",
                            "description": "Substring of window title when action is focus_window",
                        },
                    },
                    "required": ["action"],
                },
                handler=self._window_control,
            )
        )

        # 9. Power Action (lock is safe; sleep/shutdown/restart are destructive)
        self._register(
            ToolSpec(
                name="power_action",
                description="Perform a Windows power action: lock (safe), sleep, shutdown, or restart.",
                parameters={
                    "type": "object",
                    "properties": {
                        "action": {
                            "type": "string",
                            "enum": ["lock", "sleep", "shutdown", "restart"],
                        }
                    },
                    "required": ["action"],
                },
                handler=self._power_action,
                destructive_check=lambda args: str(args.get("action", "")).lower() != "lock",
            )
        )

        # 10. Web & URL
        self._register(
            ToolSpec(
                name="open_url_or_search",
                description="Open a website URL or search the web (google, youtube, github) in the default browser.",
                parameters={
                    "type": "object",
                    "properties": {
                        "query_or_url": {"type": "string", "description": "Full URL or search query"},
                        "engine": {
                            "type": "string",
                            "enum": ["url", "google", "youtube", "github"],
                            "description": "Search engine or 'url' to open directly",
                        },
                    },
                    "required": ["query_or_url"],
                },
                handler=self._open_url_or_search,
            )
        )

        # 11. Screenshot
        self._register(
            ToolSpec(
                name="take_screenshot",
                description="Capture a screenshot of the screen and save it to Desktop/Screenshots.",
                parameters={"type": "object", "properties": {}, "required": []},
                handler=self._take_screenshot,
            )
        )

        # 12. File Search & Open
        self._register(
            ToolSpec(
                name="find_files",
                description="Search for files or folders by name under Desktop, Documents, Downloads, or a custom folder.",
                parameters={
                    "type": "object",
                    "properties": {
                        "query": {"type": "string", "description": "Filename substring to search for"},
                        "folder": {
                            "type": "string",
                            "description": "Folder name (desktop, documents, downloads, home) or absolute path",
                        },
                    },
                    "required": ["query"],
                },
                handler=self._find_files,
            )
        )

        self._register(
            ToolSpec(
                name="open_path",
                description="Open a file or folder in Windows Explorer / default associated app.",
                parameters={
                    "type": "object",
                    "properties": {
                        "path": {"type": "string", "description": "File or directory path"},
                    },
                    "required": ["path"],
                },
                handler=self._open_path,
            )
        )

        self._register(
            ToolSpec(
                name="create_file",
                description="Create or write a text file or note (defaults to Desktop if relative filename given).",
                parameters={
                    "type": "object",
                    "properties": {
                        "path": {"type": "string", "description": "File path or filename"},
                        "content": {"type": "string", "description": "Text content to write"},
                    },
                    "required": ["path", "content"],
                },
                handler=self._create_file,
            )
        )

        self._register(
            ToolSpec(
                name="delete_file",
                description="Delete a file from disk (destructive).",
                parameters={
                    "type": "object",
                    "properties": {
                        "path": {"type": "string", "description": "Absolute path to file to delete"},
                    },
                    "required": ["path"],
                },
                handler=self._delete_file,
                destructive=True,
            )
        )

        # 13. Clipboard
        self._register(
            ToolSpec(
                name="clipboard_action",
                description="Read or write the Windows clipboard text.",
                parameters={
                    "type": "object",
                    "properties": {
                        "action": {"type": "string", "enum": ["read", "write"]},
                        "text": {"type": "string", "description": "Text to copy when action is write"},
                    },
                    "required": ["action"],
                },
                handler=self._clipboard_action,
            )
        )

        # 14. Keyboard & Hotkey Automation
        self._register(
            ToolSpec(
                name="type_text",
                description="Type text into the currently focused window.",
                parameters={
                    "type": "object",
                    "properties": {
                        "text": {"type": "string", "description": "Text to type"},
                        "press_enter": {"type": "boolean", "description": "Press Enter after typing"},
                    },
                    "required": ["text"],
                },
                handler=self._type_text,
            )
        )

        self._register(
            ToolSpec(
                name="press_hotkey",
                description="Press a keyboard shortcut such as ['ctrl', 'c'], ['alt', 'tab'], ['win', 'd'].",
                parameters={
                    "type": "object",
                    "properties": {
                        "keys": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": "List of keys to press simultaneously",
                        }
                    },
                    "required": ["keys"],
                },
                handler=self._press_hotkey,
            )
        )

        # 15. Timer / Reminder
        self._register(
            ToolSpec(
                name="set_reminder",
                description="Set a timed reminder that pops a Dynamic Island notification after N seconds.",
                parameters={
                    "type": "object",
                    "properties": {
                        "seconds": {"type": "integer", "description": "Delay in seconds"},
                        "message": {"type": "string", "description": "Reminder message"},
                    },
                    "required": ["seconds", "message"],
                },
                handler=self._set_reminder,
            )
        )

        # 16. PowerShell Execution (destructive)
        self._register(
            ToolSpec(
                name="run_powershell",
                description="Execute a Windows PowerShell command for advanced system tasks not covered by other tools.",
                parameters={
                    "type": "object",
                    "properties": {
                        "command": {"type": "string", "description": "PowerShell command to execute"},
                    },
                    "required": ["command"],
                },
                handler=self._run_powershell,
                destructive=True,
            )
        )

        # 17. List Running Apps & Open Windows
        self._register(
            ToolSpec(
                name="list_running_apps",
                description="List top running processes (by memory) and open visible desktop window titles.",
                parameters={"type": "object", "properties": {}, "required": []},
                handler=self._list_running_apps,
            )
        )

        # 18. Mouse Control
        self._register(
            ToolSpec(
                name="mouse_action",
                description="Control mouse cursor: move, click, double_click, right_click, or scroll.",
                parameters={
                    "type": "object",
                    "properties": {
                        "action": {
                            "type": "string",
                            "enum": ["move", "click", "double_click", "right_click", "scroll"],
                        },
                        "x": {"type": "integer", "description": "Optional screen X coordinate"},
                        "y": {"type": "integer", "description": "Optional screen Y coordinate"},
                        "scroll_amount": {"type": "integer", "description": "Wheel delta (+up, -down)"},
                    },
                    "required": ["action"],
                },
                handler=self._mouse_action,
            )
        )

        # 19. File Manage (mkdir, copy, move, rename)
        self._register(
            ToolSpec(
                name="file_manage",
                description="Create folders or move, copy, or rename files and folders.",
                parameters={
                    "type": "object",
                    "properties": {
                        "action": {"type": "string", "enum": ["mkdir", "copy", "move", "rename"]},
                        "src": {"type": "string", "description": "Source path (or folder path for mkdir)"},
                        "dst": {"type": "string", "description": "Destination path (for copy/move/rename)"},
                    },
                    "required": ["action", "src"],
                },
                handler=self._file_manage,
                destructive_check=lambda args: str(args.get("action", "")).lower() in ("move", "rename"),
            )
        )

        # 20. System Toggle
        self._register(
            ToolSpec(
                name="system_toggle",
                description="Toggle Windows features: dark_mode_on, dark_mode_off, wifi_settings, bluetooth_settings, or empty_recycle_bin.",
                parameters={
                    "type": "object",
                    "properties": {
                        "feature": {
                            "type": "string",
                            "enum": [
                                "dark_mode_on",
                                "dark_mode_off",
                                "wifi_settings",
                                "bluetooth_settings",
                                "empty_recycle_bin",
                            ],
                        }
                    },
                    "required": ["feature"],
                },
                handler=self._system_toggle,
                destructive_check=lambda args: str(args.get("feature", "")).lower() == "empty_recycle_bin",
            )
        )

        # 21. Screen Vision Analyzer
        self._register(
            ToolSpec(
                name="screen_analyze",
                description="Capture the current PC screen and answer a question about what is visible on screen.",
                parameters={
                    "type": "object",
                    "properties": {
                        "question": {"type": "string", "description": "What to inspect or read on the screen"},
                    },
                    "required": ["question"],
                },
                handler=self._screen_analyze,
            )
        )

        # 22. Wait / Delay for UI Automation
        self._register(
            ToolSpec(
                name="wait_seconds",
                description="Pause execution for N seconds (0.2 to 10.0) to let an application window load before typing or pressing hotkeys.",
                parameters={
                    "type": "object",
                    "properties": {
                        "seconds": {"type": "number", "description": "Seconds to wait (e.g. 2.0)"},
                    },
                    "required": ["seconds"],
                },
                handler=self._wait_seconds,
            )
        )

        # 23. Autonomous Multi-Step PC Task Executor
        self._register(
            ToolSpec(
                name="execute_pc_task",
                description=(
                    "Execute any complex multi-step PC, UI, messaging, or coding task end-to-end "
                    "(e.g. 'open WhatsApp and send/delete/forward/reply to a message', 'open VS Code and run the project', "
                    "'find a file and email/open it')."
                ),
                parameters={
                    "type": "object",
                    "properties": {
                        "goal": {"type": "string", "description": "Complete task description to execute on the PC"},
                    },
                    "required": ["goal"],
                },
                handler=self._execute_pc_task,
            )
        )

        # 24. Persistent Memory Tools
        self._register(
            ToolSpec(
                name="remember_fact",
                description="Save an important contact, preference, or fact to persistent memory for future conversations.",
                parameters={
                    "type": "object",
                    "properties": {
                        "key": {"type": "string", "description": "Short fact name (e.g. 'mohith_contact')"},
                        "value": {"type": "string", "description": "Fact value to remember"},
                    },
                    "required": ["key", "value"],
                },
                handler=self._remember_fact,
            )
        )

        self._register(
            ToolSpec(
                name="recall_memory",
                description="Recall saved facts, recent messages/actions, and conversation history from persistent memory.",
                parameters={"type": "object", "properties": {}, "required": []},
                handler=self._recall_memory,
            )
        )

        # 25. Focus / Pomodoro Timer
        self._register(
            ToolSpec(
                name="start_focus_timer",
                description="Start a Pomodoro/Focus countdown timer on the Dynamic Island pill (auto-enables DND).",
                parameters={
                    "type": "object",
                    "properties": {
                        "minutes": {"type": "number", "description": "Duration in minutes (e.g. 25)"},
                        "label": {"type": "string", "description": "Short label (e.g. 'Deep Work', 'Coding')"},
                    },
                    "required": ["minutes"],
                },
                handler=self._start_focus_timer,
            )
        )
        self._register(
            ToolSpec(
                name="stop_focus_timer",
                description="Stop the active Focus/Pomodoro timer.",
                parameters={"type": "object", "properties": {}, "required": []},
                handler=self._stop_focus_timer,
            )
        )

        # 26. Clipboard History
        self._register(
            ToolSpec(
                name="get_clipboard_history",
                description="Retrieve the last 10 items copied to the Windows clipboard for AI summarization or translation.",
                parameters={"type": "object", "properties": {}, "required": []},
                handler=self._get_clipboard_history,
            )
        )

        # 27. Analyze File (Code, Text, Logs, JSON, Images)
        self._register(
            ToolSpec(
                name="analyze_file",
                description="Read and analyze or summarize a file (code, text, log, JSON, or image) using Gemini.",
                parameters={
                    "type": "object",
                    "properties": {
                        "path": {"type": "string", "description": "Absolute path to file"},
                        "question": {"type": "string", "description": "What to summarize, explain, or check"},
                    },
                    "required": ["path"],
                },
                handler=self._analyze_file,
            )
        )

        # 28. Git Developer Assistant
        self._register(
            ToolSpec(
                name="git_assistant",
                description="Inspect git status/diff summary, or commit & push changes (commit_push asks confirmation).",
                parameters={
                    "type": "object",
                    "properties": {
                        "action": {"type": "string", "enum": ["status", "diff_summary", "commit_push"]},
                        "repo_path": {"type": "string", "description": "Repository path (default current workspace)"},
                        "message": {"type": "string", "description": "Commit message for commit_push"},
                    },
                    "required": ["action"],
                },
                handler=self._git_assistant,
                destructive_check=lambda args: str(args.get("action", "")).lower() == "commit_push",
            )
        )

        # 29. Port Inspector & Process Killer
        self._register(
            ToolSpec(
                name="port_inspector",
                description="Find which process is listening on a TCP port (e.g. 8000, 3000), and optionally kill it.",
                parameters={
                    "type": "object",
                    "properties": {
                        "port": {"type": "integer", "description": "TCP port number"},
                        "kill": {"type": "boolean", "description": "Set true to terminate the process on that port"},
                    },
                    "required": ["port"],
                },
                handler=self._port_inspector,
                destructive_check=lambda args: bool(args.get("kill", False)),
            )
        )

        # 30. Smart Downloads / Folder Organizer (destructive)
        self._register(
            ToolSpec(
                name="organize_folder",
                description="Sort files in Downloads, Desktop, or a folder into Images, Documents, Videos, Archives, Code, and Installers.",
                parameters={
                    "type": "object",
                    "properties": {
                        "folder": {"type": "string", "description": "Folder name (downloads, desktop, documents) or path"},
                    },
                },
                handler=self._organize_folder,
                destructive=True,
            )
        )

        # 31. AI Media & YouTube / Spotify DJ
        self._register(
            ToolSpec(
                name="play_youtube_or_spotify",
                description="Search and play music or videos on YouTube or Spotify.",
                parameters={
                    "type": "object",
                    "properties": {
                        "query": {"type": "string", "description": "Song, artist, or video query"},
                        "platform": {"type": "string", "enum": ["youtube", "spotify"]},
                    },
                    "required": ["query"],
                },
                handler=self._play_youtube_or_spotify,
            )
        )

        # 32. Smart Daily Routines
        self._register(
            ToolSpec(
                name="run_routine",
                description="Execute a preset PC routine: morning (briefing+open browser), work (DND+VSCode+25m focus), gaming (DND), or sleep (mute+pause+DND).",
                parameters={
                    "type": "object",
                    "properties": {
                        "routine": {"type": "string", "enum": ["morning", "work", "gaming", "sleep"]},
                    },
                    "required": ["routine"],
                },
                handler=self._run_routine,
            )
        )

        # 33. Android Phone Control & Mobile Hub
        self._register(
            ToolSpec(
                name="mobile_control",
                description=(
                    "Control the user's Android phone: call a number, cut/end a call, answer a call, "
                    "change song (media_next/media_prev/media_play_pause), adjust phone volume, open phone app, "
                    "check phone battery, connect Wi-Fi ADB, or get the Mobile Hub URL."
                ),
                parameters={
                    "type": "object",
                    "properties": {
                        "action": {
                            "type": "string",
                            "enum": [
                                "call",
                                "end_call",
                                "answer_call",
                                "media_next",
                                "media_prev",
                                "media_play_pause",
                                "volume_up",
                                "volume_down",
                                "open_app",
                                "battery",
                                "connect_wifi",
                                "hub_url",
                            ],
                        },
                        "target": {
                            "type": "string",
                            "description": "Phone number for 'call', app name for 'open_app', or phone IP for 'connect_wifi'",
                        },
                    },
                    "required": ["action"],
                },
                handler=self._mobile_control,
            )
        )

    # ------------------------------------------------------------------
    # Tool Handlers
    # ------------------------------------------------------------------
    def _get_system_status(self) -> dict[str, Any]:
        cpu = psutil.cpu_percent(interval=0.1)
        mem = psutil.virtual_memory()
        disk = psutil.disk_usage(os.path.abspath(os.sep))
        batt = psutil.sensors_battery()
        return {
            "ok": True,
            "time": datetime.datetime.now().strftime("%I:%M %p, %A %b %d"),
            "cpu_percent": round(cpu, 1),
            "ram_percent": round(mem.percent, 1),
            "ram_used_gb": round(mem.used / (1024**3), 1),
            "ram_total_gb": round(mem.total / (1024**3), 1),
            "disk_percent": round(disk.percent, 1),
            "battery_percent": int(round(batt.percent)) if batt else None,
            "plugged_in": bool(batt.power_plugged) if batt else None,
        }

    def _set_volume(self, level: int | None = None, muted: bool | None = None) -> dict[str, Any]:
        if level is not None:
            level = max(0, min(100, int(level)))
            if self._system_monitor is not None and hasattr(self._system_monitor, "set_volume"):
                self._system_monitor.set_volume(level)
        if muted is not None and IS_WINDOWS:
            try:
                from comtypes import CLSCTX_ALL
                from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume

                devices = AudioUtilities.GetSpeakers()
                interface = devices.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
                endpoint = ctypes.cast(interface, ctypes.POINTER(IAudioEndpointVolume))
                endpoint.SetMute(1 if muted else 0, None)
            except Exception as exc:
                return {"ok": False, "error": f"Mute failed: {exc}"}
        return {"ok": True, "level": level, "muted": muted}

    def _set_brightness(self, level: int) -> dict[str, Any]:
        level = max(0, min(100, int(level)))
        if not IS_WINDOWS:
            return {"ok": False, "error": "Brightness control requires Windows"}
        cmd = (
            f"(Get-WmiObject -Namespace root/WMI -Class WmiMonitorBrightnessMethods)"
            f".WmiSetBrightness(1, {level})"
        )
        res = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", cmd],
            capture_output=True,
            text=True,
            timeout=5,
        )
        if res.returncode != 0:
            return {"ok": False, "error": res.stderr.strip() or "Brightness WMI unavailable"}
        return {"ok": True, "brightness": level}

    def _media_control(self, action: str) -> dict[str, Any]:
        if self._media_service is not None:
            if action == "play_pause":
                self._media_service.play_pause()
                return {"ok": True, "action": action}
            if action == "next":
                self._media_service.next_track()
                return {"ok": True, "action": action}
            if action == "previous":
                self._media_service.previous_track()
                return {"ok": True, "action": action}

        vk = {
            "play_pause": VK_MAP["media_play_pause"],
            "next": VK_MAP["media_next"],
            "previous": VK_MAP["media_prev"],
        }.get(action)
        if vk and IS_WINDOWS:
            self._send_vk_combo([vk])
            return {"ok": True, "action": action}
        return {"ok": False, "error": f"Unsupported media action: {action}"}

    def _control_island_hud(self, action: str, value: str = "") -> dict[str, Any]:
        if self._window is None:
            return {"ok": False, "error": "Dynamic Island window not attached"}

        from PySide6.QtCore import QMetaObject, Qt, QTimer

        def _run_on_ui() -> None:
            if action == "expand":
                self._window._fsm.expand()
            elif action == "collapse":
                self._window.collapse_island()
            elif action == "switch_card":
                card_map = {"rings": 0, "leo": 1, "media": 2, "spectrum": 3, "settings": 4}
                idx = card_map.get(value.lower().strip(), 1)
                self._window._fsm.expand()
                self._window.switch_card(idx)
            elif action == "set_theme" and value:
                self._window.set_theme_mode(value.lower().strip())
            elif action == "dnd_on":
                self._window._on_dnd_toggled(True)
            elif action == "dnd_off":
                self._window._on_dnd_toggled(False)

        QTimer.singleShot(0, self._window, _run_on_ui)
        return {"ok": True, "action": action, "value": value}

    def _get_start_apps(self) -> list[tuple[str, str]]:
        if self._start_apps_cache is not None:
            return self._start_apps_cache
        if not IS_WINDOWS:
            return []
        try:
            res = subprocess.run(
                [
                    "powershell",
                    "-NoProfile",
                    "-NonInteractive",
                    "-Command",
                    "Get-StartApps | ConvertTo-Json -Compress",
                ],
                capture_output=True,
                text=True,
                timeout=6,
            )
            if res.returncode == 0 and res.stdout.strip():
                data = json.loads(res.stdout.strip())
                if isinstance(data, dict):
                    data = [data]
                apps = [
                    (str(item.get("Name", "")).strip(), str(item.get("AppID", "")).strip())
                    for item in data
                    if item.get("Name") and item.get("AppID")
                ]
                self._start_apps_cache = apps
                return apps
        except Exception:
            pass
        return []

    def _open_application(self, app_name: str, args: str = "") -> dict[str, Any]:
        raw = app_name.strip()
        target = APP_ALIASES.get(raw.lower(), raw)
        if not IS_WINDOWS:
            return {"ok": False, "error": "App launching requires Windows"}

        # 1. Direct executable in PATH
        exe = shutil.which(target) or shutil.which(f"{target}.exe")
        if exe:
            cmd = [exe] + (args.split() if args else [])
            subprocess.Popen(cmd, shell=False)
            return {"ok": True, "launched": exe}

        # 2. Match installed Windows Store / Start Menu apps via shell:AppsFolder
        needle = raw.lower()
        apps = self._get_start_apps()
        exact = [aid for name, aid in apps if name.lower() == needle]
        partial = [aid for name, aid in apps if needle in name.lower()]
        match_id = (exact or partial or [None])[0]
        if match_id:
            subprocess.Popen(["explorer.exe", f"shell:AppsFolder\\{match_id}"], shell=False)
            return {"ok": True, "launched": match_id, "method": "AppsFolder"}

        # 3. URI schemes like ms-settings:, spotify:, whatsapp:
        if target.endswith(":") or "://" in target:
            try:
                os.startfile(target)  # type: ignore[attr-defined]
                return {"ok": True, "launched": target}
            except OSError as exc:
                return {"ok": False, "error": f"Could not launch {raw}: {exc}"}

        # 4. Fallback: Windows `start` shell resolution
        try:
            os.startfile(target)  # type: ignore[attr-defined]
            return {"ok": True, "launched": target}
        except OSError:
            res = subprocess.run(f'start "" "{target}" {args}'.strip(), shell=True, capture_output=True, text=True)
            if res.returncode == 0:
                return {"ok": True, "launched": target}
            return {"ok": False, "error": f"Application '{raw}' not found on this PC."}

    def _close_application(self, process_name: str) -> dict[str, Any]:
        needle = process_name.strip().lower().removesuffix(".exe")
        if not needle:
            return {"ok": False, "error": "Empty process_name"}
        killed: list[str] = []
        for proc in psutil.process_iter(["pid", "name"]):
            try:
                pname = (proc.info["name"] or "").lower().removesuffix(".exe")
                if needle in pname:
                    proc.terminate()
                    killed.append(f"{proc.info['name']}({proc.info['pid']})")
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
        if not killed:
            return {"ok": False, "error": f"No running process matching '{process_name}'"}
        return {"ok": True, "terminated": killed}

    def _window_control(self, action: str, title_filter: str = "") -> dict[str, Any]:
        if not IS_WINDOWS:
            return {"ok": False, "error": "Window control requires Windows"}
        user32 = ctypes.windll.user32
        hwnd = user32.GetForegroundWindow()

        if action == "minimize" and hwnd:
            user32.ShowWindow(hwnd, 6)  # SW_MINIMIZE
            return {"ok": True, "action": action}
        if action == "maximize" and hwnd:
            user32.ShowWindow(hwnd, 3)  # SW_MAXIMIZE
            return {"ok": True, "action": action}
        if action == "restore" and hwnd:
            user32.ShowWindow(hwnd, 9)  # SW_RESTORE
            return {"ok": True, "action": action}
        if action == "close_active" and hwnd:
            user32.PostMessageW(hwnd, 0x0010, 0, 0)  # WM_CLOSE
            return {"ok": True, "action": action}
        if action == "snap_left":
            self._send_vk_combo([VK_MAP["win"], VK_MAP["left"]])
            return {"ok": True, "action": action}
        if action == "snap_right":
            self._send_vk_combo([VK_MAP["win"], VK_MAP["right"]])
            return {"ok": True, "action": action}
        if action == "show_desktop":
            self._send_vk_combo([VK_MAP["win"], ord("D")])
            return {"ok": True, "action": action}
        if action == "focus_window" and title_filter:
            needle = title_filter.lower()
            found: list[int] = []

            WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

            def _cb(h, _lp):
                if user32.IsWindowVisible(h):
                    length = user32.GetWindowTextLengthW(h)
                    if length > 0:
                        buf = ctypes.create_unicode_buffer(length + 1)
                        user32.GetWindowTextW(h, buf, length + 1)
                        if needle in buf.value.lower():
                            found.append(h)
                            return False
                return True

            user32.EnumWindows(WNDENUMPROC(_cb), 0)
            if found:
                target_h = found[0]
                user32.ShowWindow(target_h, 9)
                user32.SetForegroundWindow(target_h)
                return {"ok": True, "focused": title_filter}
            return {"ok": False, "error": f"No visible window matching '{title_filter}'"}
        return {"ok": False, "error": f"Invalid window_control action: {action}"}

    def _power_action(self, action: str) -> dict[str, Any]:
        if not IS_WINDOWS:
            return {"ok": False, "error": "Power actions require Windows"}
        act = action.lower().strip()
        if act == "lock":
            ctypes.windll.user32.LockWorkStation()
            return {"ok": True, "action": "lock"}
        if act == "sleep":
            subprocess.Popen(["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"])
            return {"ok": True, "action": "sleep"}
        if act == "shutdown":
            subprocess.Popen(["shutdown", "/s", "/t", "3"])
            return {"ok": True, "action": "shutdown"}
        if act == "restart":
            subprocess.Popen(["shutdown", "/r", "/t", "3"])
            return {"ok": True, "action": "restart"}
        return {"ok": False, "error": f"Unknown power action: {action}"}

    def _open_url_or_search(self, query_or_url: str, engine: str = "google") -> dict[str, Any]:
        q = query_or_url.strip()
        if engine == "url" or q.startswith(("http://", "https://")):
            url = q if q.startswith(("http://", "https://")) else f"https://{q}"
        elif engine == "youtube":
            url = f"https://www.youtube.com/results?search_query={urllib.parse.quote_plus(q)}"
        elif engine == "github":
            url = f"https://github.com/search?q={urllib.parse.quote_plus(q)}"
        else:
            url = f"https://www.google.com/search?q={urllib.parse.quote_plus(q)}"
        webbrowser.open(url)
        return {"ok": True, "url": url}

    def _take_screenshot(self) -> dict[str, Any]:
        from PIL import ImageGrab

        out_dir = Path.home() / "Desktop" / "Screenshots"
        out_dir.mkdir(parents=True, exist_ok=True)
        fname = f"screenshot_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
        out_path = out_dir / fname
        img = ImageGrab.grab(all_screens=True)
        img.save(out_path)
        return {"ok": True, "path": str(out_path)}

    def _resolve_folder(self, folder: str) -> Path:
        key = folder.strip().lower()
        mapping = {
            "home": Path.home(),
            "desktop": Path.home() / "Desktop",
            "documents": Path.home() / "Documents",
            "downloads": Path.home() / "Downloads",
            "pictures": Path.home() / "Pictures",
        }
        return mapping.get(key, Path(folder))

    def _find_files(self, query: str, folder: str = "home") -> dict[str, Any]:
        root = self._resolve_folder(folder)
        if not root.exists():
            return {"ok": False, "error": f"Folder does not exist: {root}"}
        needle = query.lower().strip()
        matches: list[str] = []
        for dirpath, dirnames, filenames in os.walk(root):
            # Skip noisy hidden/venv/node_modules directories
            dirnames[:] = [
                d for d in dirnames
                if not d.startswith(".") and d.lower() not in ("node_modules", "__pycache__", "appdata")
            ]
            for name in filenames + dirnames:
                if needle in name.lower():
                    matches.append(str(Path(dirpath) / name))
                    if len(matches) >= 15:
                        return {"ok": True, "matches": matches, "truncated": True}
        return {"ok": True, "matches": matches, "truncated": False}

    def _open_path(self, path: str) -> dict[str, Any]:
        target = Path(path).expanduser()
        if not target.exists():
            return {"ok": False, "error": f"Path not found: {target}"}
        if IS_WINDOWS:
            os.startfile(str(target))  # type: ignore[attr-defined]
            return {"ok": True, "opened": str(target)}
        return {"ok": False, "error": "os.startfile requires Windows"}

    def _create_file(self, path: str, content: str) -> dict[str, Any]:
        target = Path(path).expanduser()
        if not target.is_absolute():
            target = Path.home() / "Desktop" / target
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        return {"ok": True, "path": str(target), "bytes": len(content.encode("utf-8"))}

    def _delete_file(self, path: str) -> dict[str, Any]:
        target = Path(path).expanduser()
        if not target.exists():
            return {"ok": False, "error": f"File not found: {target}"}
        if target.is_dir():
            return {"ok": False, "error": "Refusing to delete directory; pass a file path"}
        target.unlink()
        return {"ok": True, "deleted": str(target)}

    def _clipboard_action(self, action: str, text: str = "") -> dict[str, Any]:
        if not IS_WINDOWS:
            return {"ok": False, "error": "Clipboard requires Windows"}
        import win32clipboard

        win32clipboard.OpenClipboard()
        try:
            if action == "read":
                if win32clipboard.IsClipboardFormatAvailable(win32clipboard.CF_UNICODETEXT):
                    data = win32clipboard.GetClipboardData(win32clipboard.CF_UNICODETEXT)
                else:
                    data = ""
                return {"ok": True, "text": str(data)}
            if action == "write":
                win32clipboard.EmptyClipboard()
                win32clipboard.SetClipboardData(win32clipboard.CF_UNICODETEXT, text)
                return {"ok": True, "copied_length": len(text)}
        finally:
            win32clipboard.CloseClipboard()
        return {"ok": False, "error": f"Unknown clipboard action: {action}"}

    def _type_text(self, text: str, press_enter: bool = False) -> dict[str, Any]:
        if not IS_WINDOWS:
            return {"ok": False, "error": "Keyboard input requires Windows"}
        # Use clipboard + Ctrl+V for fast, reliable Unicode typing, or SendInput
        self._clipboard_action("write", text)
        self._send_vk_combo([VK_MAP["ctrl"], ord("V")])
        if press_enter:
            self._send_vk_combo([VK_MAP["enter"]])
        return {"ok": True, "typed_length": len(text), "pressed_enter": press_enter}

    def _press_hotkey(self, keys: list[str]) -> dict[str, Any]:
        if not IS_WINDOWS:
            return {"ok": False, "error": "Hotkeys require Windows"}
        vks: list[int] = []
        for k in keys:
            kl = k.strip().lower()
            if kl in VK_MAP:
                vks.append(VK_MAP[kl])
            elif len(kl) == 1:
                vks.append(ord(kl.upper()))
            else:
                return {"ok": False, "error": f"Unknown key: {k}"}
        self._send_vk_combo(vks)
        return {"ok": True, "keys": keys}

    def _send_vk_combo(self, vks: list[int]) -> None:
        user32 = ctypes.windll.user32
        KEYEVENTF_KEYUP = 0x0002
        for vk in vks:
            user32.keybd_event(vk, 0, 0, 0)
        for vk in reversed(vks):
            user32.keybd_event(vk, 0, KEYEVENTF_KEYUP, 0)

    def _set_reminder(self, seconds: int, message: str) -> dict[str, Any]:
        delay = max(1, int(seconds))

        def _fire() -> None:
            if self._notification_service is not None:
                self._notification_service.push(
                    title="LEO Reminder ⏰",
                    message=message,
                    app_name="LEO Assistant",
                    icon_name="bell",
                )
            elif self._bus is not None:
                self._bus.notification_received.emit(
                    NotificationData(
                        notification_id=f"leo_rem_{int(datetime.datetime.now().timestamp())}",
                        title="LEO Reminder ⏰",
                        message=message,
                        app_name="LEO Assistant",
                        icon_name="bell",
                    )
                )

        timer = threading.Timer(delay, _fire)
        timer.daemon = True
        timer.start()
        return {"ok": True, "seconds": delay, "message": message}

    def _run_powershell(self, command: str) -> dict[str, Any]:
        if not IS_WINDOWS:
            return {"ok": False, "error": "PowerShell requires Windows"}
        res = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", command],
            capture_output=True,
            text=True,
            timeout=15,
        )
        return {
            "ok": res.returncode == 0,
            "returncode": res.returncode,
            "stdout": res.stdout.strip()[:1500],
            "stderr": res.stderr.strip()[:800],
        }

    def _list_running_apps(self) -> dict[str, Any]:
        top_procs: list[dict[str, Any]] = []
        for proc in sorted(
            psutil.process_iter(["pid", "name", "memory_info"]),
            key=lambda p: p.info["memory_info"].rss if p.info.get("memory_info") else 0,
            reverse=True,
        )[:12]:
            try:
                rss_mb = round(proc.info["memory_info"].rss / (1024 * 1024), 1)
                top_procs.append({"name": proc.info["name"], "pid": proc.info["pid"], "ram_mb": rss_mb})
            except Exception:
                continue

        windows: list[str] = []
        if IS_WINDOWS:
            user32 = ctypes.windll.user32
            WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

            def _cb(h, _lp):
                if user32.IsWindowVisible(h):
                    length = user32.GetWindowTextLengthW(h)
                    if length > 0:
                        buf = ctypes.create_unicode_buffer(length + 1)
                        user32.GetWindowTextW(h, buf, length + 1)
                        if buf.value.strip():
                            windows.append(buf.value.strip())
                return True

            user32.EnumWindows(WNDENUMPROC(_cb), 0)
        return {"ok": True, "open_windows": windows[:20], "top_processes": top_procs}

    def _mouse_action(
        self,
        action: str,
        x: int | None = None,
        y: int | None = None,
        scroll_amount: int = -120,
    ) -> dict[str, Any]:
        if not IS_WINDOWS:
            return {"ok": False, "error": "Mouse control requires Windows"}
        user32 = ctypes.windll.user32
        if x is not None and y is not None:
            user32.SetCursorPos(int(x), int(y))

        act = action.lower().strip()
        if act == "move":
            return {"ok": True, "action": "move", "x": x, "y": y}
        if act == "click":
            user32.mouse_event(0x0002, 0, 0, 0, 0)  # LEFTDOWN
            user32.mouse_event(0x0004, 0, 0, 0, 0)  # LEFTUP
            return {"ok": True, "action": "click", "x": x, "y": y}
        if act == "double_click":
            for _ in range(2):
                user32.mouse_event(0x0002, 0, 0, 0, 0)
                user32.mouse_event(0x0004, 0, 0, 0, 0)
            return {"ok": True, "action": "double_click", "x": x, "y": y}
        if act == "right_click":
            user32.mouse_event(0x0008, 0, 0, 0, 0)  # RIGHTDOWN
            user32.mouse_event(0x0010, 0, 0, 0, 0)  # RIGHTUP
            return {"ok": True, "action": "right_click", "x": x, "y": y}
        if act == "scroll":
            user32.mouse_event(0x0800, 0, 0, int(scroll_amount), 0)  # WHEEL
            return {"ok": True, "action": "scroll", "amount": scroll_amount}
        return {"ok": False, "error": f"Unknown mouse action: {action}"}

    def _file_manage(self, action: str, src: str, dst: str = "") -> dict[str, Any]:
        src_p = Path(src).expanduser()
        act = action.lower().strip()
        if act == "mkdir":
            src_p.mkdir(parents=True, exist_ok=True)
            return {"ok": True, "created_dir": str(src_p)}
        if not src_p.exists():
            return {"ok": False, "error": f"Source not found: {src_p}"}
        if not dst:
            return {"ok": False, "error": "Destination path 'dst' is required"}
        dst_p = Path(dst).expanduser()
        dst_p.parent.mkdir(parents=True, exist_ok=True)
        if act == "copy":
            if src_p.is_dir():
                shutil.copytree(src_p, dst_p, dirs_exist_ok=True)
            else:
                shutil.copy2(src_p, dst_p)
            return {"ok": True, "copied_to": str(dst_p)}
        if act in ("move", "rename"):
            shutil.move(str(src_p), str(dst_p))
            return {"ok": True, "moved_to": str(dst_p)}
        return {"ok": False, "error": f"Unknown file_manage action: {action}"}

    def _system_toggle(self, feature: str) -> dict[str, Any]:
        if not IS_WINDOWS:
            return {"ok": False, "error": "System toggles require Windows"}
        feat = feature.lower().strip()
        if feat in ("dark_mode_on", "dark_mode_off"):
            val = 0 if feat == "dark_mode_on" else 1
            cmd = (
                f"Set-ItemProperty -Path 'HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Themes\\Personalize' "
                f"-Name AppsUseLightTheme -Value {val}; "
                f"Set-ItemProperty -Path 'HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Themes\\Personalize' "
                f"-Name SystemUsesLightTheme -Value {val}"
            )
            return self._run_powershell(cmd)
        if feat == "wifi_settings":
            os.startfile("ms-settings:network-wifi")  # type: ignore[attr-defined]
            return {"ok": True, "opened": "ms-settings:network-wifi"}
        if feat == "bluetooth_settings":
            os.startfile("ms-settings:bluetooth")  # type: ignore[attr-defined]
            return {"ok": True, "opened": "ms-settings:bluetooth"}
        if feat == "empty_recycle_bin":
            # SHERB_NOCONFIRMATION | SHERB_NOPROGRESSUI | SHERB_NOSOUND = 0x7
            ctypes.windll.shell32.SHEmptyRecycleBinW(None, None, 0x00000007)
            return {"ok": True, "action": "empty_recycle_bin"}
        return {"ok": False, "error": f"Unknown feature: {feature}"}

    def _screen_analyze(self, question: str) -> dict[str, Any]:
        client = self._gemini_client_provider() if self._gemini_client_provider else None
        if client is None:
            return {"ok": False, "error": "Gemini API client not configured for screen vision"}
        from PIL import ImageGrab

        img = ImageGrab.grab(all_screens=False)
        img.thumbnail((1440, 900))
        for model_name in ("gemini-4-hydrogen", "gemini-3.5-flash-lite"):
            try:
                resp = client.models.generate_content(
                    model=model_name,
                    contents=[img, f"Answer concisely about this PC screenshot: {question}"],
                )
                return {"ok": True, "analysis": getattr(resp, "text", "") or "No description returned."}
            except Exception as exc:
                if "503" in str(exc) or "unavailable" in str(exc).lower():
                    continue
                return {"ok": False, "error": str(exc)}
        return {"ok": False, "error": "Screen vision temporarily unavailable"}

    def _wait_seconds(self, seconds: float = 1.5) -> dict[str, Any]:
        import time

        delay = max(0.1, min(10.0, float(seconds)))
        time.sleep(delay)
        return {"ok": True, "waited_seconds": delay}

    def _execute_pc_task(self, goal: str) -> dict[str, Any]:
        client = self._gemini_client_provider() if self._gemini_client_provider else None
        if client is None:
            return {"ok": False, "error": "Gemini API client not configured"}

        # Exclude execute_pc_task itself and destructive delete/power tools from autonomous loop
        sub_tools = [
            spec.to_gemini_tool()
            for name, spec in self._specs.items()
            if name not in ("execute_pc_task", "delete_file", "power_action", "close_application")
        ]
        memory_ctx = self._memory.format_context_block() if self._memory is not None else ""
        sys_prompt = (
            "You are an expert Windows UI & automation agent executing a user's PC task step-by-step. "
            "Use your tools to complete the ENTIRE goal accurately.\n"
            "Tips:\n"
            "- WhatsApp Send: open_application('whatsapp') -> wait_seconds(2.5) -> press_hotkey(['ctrl','f']) -> "
            "type_text(contact, press_enter=True) -> wait_seconds(0.8) -> type_text(message, press_enter=True).\n"
            "- WhatsApp Check Reply & Respond: open_application('whatsapp') -> wait_seconds(2.0) -> press_hotkey(['ctrl','f']) -> "
            "type_text(contact, press_enter=True) -> wait_seconds(1.0) -> call screen_analyze('Read the latest incoming message from the contact verbatim') -> "
            "type_text(contextual_reply, press_enter=True).\n"
            "- If you need coordinates to click/delete/forward, call screen_analyze.\n"
            "- VS Code: open_application('vscode') or window_control('focus_window', 'Visual Studio Code') -> "
            "wait_seconds(1.5) -> press_hotkey(['ctrl','`']) -> type_text(command, press_enter=True).\n"
            "When finished, summarize concisely what you actually did and any message you read."
            + memory_ctx
        )

        prev_id = None
        payload: Any = goal
        for _step in range(12):
            interaction = None
            for model_name in ("gemini-3.5-flash-lite", "gemini-4-hydrogen", "gemini-3.1-flash-lite"):
                try:
                    kw: dict[str, Any] = {
                        "model": model_name,
                        "input": payload,
                        "tools": sub_tools,
                        "system_instruction": sys_prompt,
                    }
                    if prev_id:
                        kw["previous_interaction_id"] = prev_id
                    interaction = client.interactions.create(**kw)
                    break
                except Exception as exc:
                    if "503" in str(exc) or "unavailable" in str(exc).lower():
                        continue
                    return {"ok": False, "error": str(exc)}
            if interaction is None:
                return {"ok": False, "error": "Model unavailable"}

            prev_id = getattr(interaction, "id", prev_id)
            steps = list(getattr(interaction, "steps", None) or getattr(interaction, "outputs", None) or [])
            fn_calls = [s for s in steps if getattr(s, "type", None) == "function_call"]
            if not fn_calls:
                txt = getattr(interaction, "output_text", None) or "Task completed."
                return {"ok": True, "summary": txt}

            results = []
            for fc in fn_calls:
                name = str(getattr(fc, "name", ""))
                cid = str(getattr(fc, "id", name))
                raw_args = getattr(fc, "arguments", {}) or {}
                args = dict(raw_args) if isinstance(raw_args, dict) else json.loads(str(raw_args))
                res = self.execute(name, args)
                results.append(
                    {
                        "type": "function_result",
                        "call_id": cid,
                        "name": name,
                        "result": json.dumps(res),
                    }
                )
            payload = results

        return {"ok": True, "summary": "Completed maximum automation steps."}

    def _remember_fact(self, key: str, value: str) -> dict[str, Any]:
        if self._memory is None:
            return {"ok": False, "error": "Memory not attached"}
        self._memory.remember_fact(key, value)
        return {"ok": True, "saved": {key: value}}

    def _recall_memory(self) -> dict[str, Any]:
        if self._memory is None:
            return {"ok": False, "error": "Memory not attached"}
        return {"ok": True, **self._memory.snapshot()}

    def _start_focus_timer(self, minutes: float = 25.0, label: str = "Focus") -> dict[str, Any]:
        if self._focus_timer is None:
            return {"ok": False, "error": "Focus timer service not attached"}
        data = self._focus_timer.start_timer(float(minutes), label)
        if self._window is not None:
            self._control_island_hud("dnd_on")
        return {"ok": True, "label": data.label, "remaining_sec": data.remaining_sec}

    def _stop_focus_timer(self) -> dict[str, Any]:
        if self._focus_timer is None:
            return {"ok": False, "error": "Focus timer service not attached"}
        self._focus_timer.stop_timer()
        return {"ok": True, "stopped": True}

    def _get_clipboard_history(self) -> dict[str, Any]:
        if self._clipboard_history is None:
            return self._clipboard_action("read")
        items = self._clipboard_history.history()
        if not items:
            return self._clipboard_action("read")
        return {"ok": True, "items": items}

    def _analyze_file(self, path: str, question: str = "Summarize this file concisely.") -> dict[str, Any]:
        target = Path(path).expanduser()
        if not target.exists() or not target.is_file():
            return {"ok": False, "error": f"File not found: {target}"}

        client = self._gemini_client_provider() if self._gemini_client_provider else None
        ext = target.suffix.lower()
        if ext in (".png", ".jpg", ".jpeg", ".webp", ".bmp"):
            if client is None:
                return {"ok": False, "error": "Gemini client not configured for image analysis"}
            from PIL import Image
            img = Image.open(target)
            img.thumbnail((1440, 900))
            for m in ("gemini-3.5-flash-lite", "gemini-4-hydrogen"):
                try:
                    resp = client.models.generate_content(model=m, contents=[img, question])
                    return {"ok": True, "file": target.name, "analysis": getattr(resp, "text", "")}
                except Exception:
                    continue
            return {"ok": False, "error": "Image analysis unavailable"}

        try:
            content = target.read_text(encoding="utf-8", errors="ignore")[:12000]
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

        if client is None:
            return {"ok": True, "file": target.name, "preview": content[:800]}
        for m in ("gemini-3.5-flash-lite", "gemini-4-hydrogen"):
            try:
                resp = client.models.generate_content(
                    model=m,
                    contents=f"File: {target.name}\nTask: {question}\n\nContent:\n{content}",
                )
                return {"ok": True, "file": target.name, "analysis": getattr(resp, "text", "")}
            except Exception:
                continue
        return {"ok": True, "file": target.name, "preview": content[:800]}

    def _git_assistant(self, action: str, repo_path: str = ".", message: str = "") -> dict[str, Any]:
        cwd = str(Path(repo_path).expanduser().resolve())
        act = action.lower().strip()
        if act == "status":
            r = subprocess.run(["git", "status", "-sb"], cwd=cwd, capture_output=True, text=True, timeout=8)
            return {"ok": r.returncode == 0, "output": (r.stdout or r.stderr).strip()[:1500]}
        if act == "diff_summary":
            r = subprocess.run(["git", "diff", "--stat"], cwd=cwd, capture_output=True, text=True, timeout=8)
            return {"ok": r.returncode == 0, "output": (r.stdout or r.stderr or "No unstaged changes").strip()[:1500]}
        if act == "commit_push":
            msg = message.strip() or "Update via LEO assistant"
            r1 = subprocess.run(["git", "add", "-A"], cwd=cwd, capture_output=True, text=True, timeout=8)
            if r1.returncode != 0:
                return {"ok": False, "error": r1.stderr.strip()}
            r2 = subprocess.run(["git", "commit", "-m", msg], cwd=cwd, capture_output=True, text=True, timeout=10)
            r3 = subprocess.run(["git", "push"], cwd=cwd, capture_output=True, text=True, timeout=20)
            return {
                "ok": r3.returncode == 0,
                "commit": (r2.stdout or r2.stderr).strip()[:400],
                "push": (r3.stdout or r3.stderr).strip()[:400],
            }
        return {"ok": False, "error": f"Unknown git action: {action}"}

    def _port_inspector(self, port: int, kill: bool = False) -> dict[str, Any]:
        target_port = int(port)
        matches: list[dict[str, Any]] = []
        for conn in psutil.net_connections(kind="inet"):
            if conn.laddr and conn.laddr.port == target_port:
                pid = conn.pid
                name = ""
                if pid:
                    try:
                        name = psutil.Process(pid).name()
                    except Exception:
                        pass
                matches.append({"pid": pid, "name": name, "status": str(conn.status)})
                if kill and pid:
                    try:
                        psutil.Process(pid).terminate()
                    except Exception:
                        pass
        return {"ok": True, "port": target_port, "killed": kill, "matches": matches}

    def _organize_folder(self, folder: str = "downloads") -> dict[str, Any]:
        root = self._resolve_folder(folder)
        if not root.exists():
            return {"ok": False, "error": f"Folder not found: {root}"}
        categories = {
            "Images": {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg"},
            "Documents": {".pdf", ".docx", ".doc", ".xlsx", ".csv", ".txt", ".md", ".pptx"},
            "Videos": {".mp4", ".mkv", ".avi", ".mov"},
            "Audio": {".mp3", ".wav", ".flac", ".m4a"},
            "Archives": {".zip", ".rar", ".7z", ".tar", ".gz"},
            "Code": {".py", ".js", ".ts", ".tsx", ".html", ".css", ".json"},
            "Installers": {".exe", ".msi"},
        }
        moved = 0
        for item in list(root.iterdir()):
            if not item.is_file():
                continue
            ext = item.suffix.lower()
            for cat, exts in categories.items():
                if ext in exts:
                    dest_dir = root / cat
                    dest_dir.mkdir(exist_ok=True)
                    dest = dest_dir / item.name
                    if not dest.exists():
                        shutil.move(str(item), str(dest))
                        moved += 1
                    break
        return {"ok": True, "folder": str(root), "moved_files": moved}

    def _play_youtube_or_spotify(self, query: str, platform: str = "youtube") -> dict[str, Any]:
        q = query.strip()
        if platform == "spotify":
            url = f"spotify:search:{urllib.parse.quote(q)}"
            try:
                os.startfile(url)  # type: ignore[attr-defined]
                return {"ok": True, "platform": "spotify", "query": q}
            except Exception:
                webbrowser.open(f"https://open.spotify.com/search/{urllib.parse.quote(q)}")
                return {"ok": True, "platform": "spotify_web", "query": q}
        # YouTube: open search results cleanly
        webbrowser.open(f"https://www.youtube.com/results?search_query={urllib.parse.quote_plus(q)}")
        return {"ok": True, "platform": "youtube", "query": q}

    def _run_routine(self, routine: str) -> dict[str, Any]:
        r = routine.lower().strip()
        actions: list[str] = []
        if r == "morning":
            st = self._get_system_status()
            self._control_island_hud("dnd_off")
            self._open_url_or_search("https://news.google.com", "url")
            actions = ["DND Off", f"CPU {st.get('cpu_percent')}%", "Opened Morning News"]
        elif r == "work":
            self._control_island_hud("dnd_on")
            self._open_application("vscode")
            if self._focus_timer is not None:
                self._focus_timer.start_timer(25.0, "Deep Work")
            actions = ["DND On", "Opened VS Code", "Started 25m Focus Timer"]
        elif r == "gaming":
            self._control_island_hud("dnd_on")
            actions = ["DND On", "Gaming Mode Ready"]
        elif r == "sleep":
            self._set_volume(muted=True)
            self._control_island_hud("dnd_on")
            actions = ["Audio Muted", "DND On", "Goodnight Mode"]
        else:
            return {"ok": False, "error": f"Unknown routine: {routine}"}
        return {"ok": True, "routine": r, "actions": actions}

    def _mobile_control(self, action: str, target: str = "") -> dict[str, Any]:
        if self._mobile_bridge is None:
            return {"ok": False, "error": "Mobile bridge not initialized"}
        if action == "hub_url":
            return {"ok": True, "url": self._mobile_bridge.mobile_url}
        resolved_target = target.strip()
        # If calling a contact name instead of digits, look up in persistent memory
        if action == "call" and resolved_target and not any(ch.isdigit() for ch in resolved_target):
            if self._memory is not None:
                snap = self._memory.snapshot().get("facts", {})
                needle = resolved_target.lower()
                for k, v in snap.items():
                    if needle in k.lower() or needle in str(v).lower():
                        digits = "".join(c for c in str(v) if c.isdigit() or c == "+")
                        if len(digits) >= 5:
                            resolved_target = digits
                            break
        return self._mobile_bridge.phone_action(action=action, target=resolved_target)
