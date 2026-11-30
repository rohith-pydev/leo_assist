"""Persistent conversational and task memory for LEO AI Assistant."""

from __future__ import annotations

import datetime
import json
import os
import threading
from pathlib import Path
from typing import Any


def default_memory_path() -> Path:
    appdata = os.environ.get("APPDATA")
    if appdata:
        return Path(appdata) / "WindowsDynamicIsland" / "leo_memory.json"
    return Path.home() / ".config" / "windows_dynamic_island" / "leo_memory.json"


class AgentMemory:
    """Thread-safe persistent memory for conversation turns, actions, and facts."""

    MAX_TURNS = 20
    MAX_ACTIONS = 20

    def __init__(self, path: Path | None = None) -> None:
        self._path = path or default_memory_path()
        self._lock = threading.Lock()
        self._facts: dict[str, str] = {}
        self._turns: list[dict[str, str]] = []
        self._actions: list[dict[str, str]] = []
        self._load()

    def _load(self) -> None:
        if not self._path.exists():
            return
        try:
            raw: dict[str, Any] = json.loads(self._path.read_text(encoding="utf-8"))
            if isinstance(raw.get("facts"), dict):
                self._facts = {str(k): str(v) for k, v in raw["facts"].items()}
            if isinstance(raw.get("turns"), list):
                self._turns = list(raw["turns"])[-self.MAX_TURNS :]
            if isinstance(raw.get("actions"), list):
                self._actions = list(raw["actions"])[-self.MAX_ACTIONS :]
        except Exception:
            pass

    def _save(self) -> None:
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self._path.with_suffix(".tmp")
            payload = {
                "facts": self._facts,
                "turns": self._turns[-self.MAX_TURNS :],
                "actions": self._actions[-self.MAX_ACTIONS :],
            }
            tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
            tmp.replace(self._path)
        except Exception:
            pass

    def remember_fact(self, key: str, value: str) -> None:
        with self._lock:
            self._facts[key.strip()] = value.strip()
            self._save()

    def add_turn(self, role: str, text: str) -> None:
        cleaned = text.strip()
        if not cleaned:
            return
        with self._lock:
            self._turns.append(
                {
                    "time": datetime.datetime.now().strftime("%H:%M"),
                    "role": role,
                    "text": cleaned[:280],
                }
            )
            self._turns = self._turns[-self.MAX_TURNS :]
            self._save()

    def add_action(self, tool_name: str, summary: str) -> None:
        with self._lock:
            self._actions.append(
                {
                    "time": datetime.datetime.now().strftime("%H:%M"),
                    "tool": tool_name,
                    "summary": summary[:280],
                }
            )
            self._actions = self._actions[-self.MAX_ACTIONS :]
            self._save()

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return {
                "facts": dict(self._facts),
                "recent_turns": list(self._turns[-8:]),
                "recent_actions": list(self._actions[-8:]),
            }

    def format_context_block(self) -> str:
        with self._lock:
            if not self._facts and not self._turns and not self._actions:
                return ""
            parts: list[str] = ["\n[PERSISTENT MEMORY & RECENT CONTEXT]"]
            if self._facts:
                facts_str = "; ".join(f"{k}={v}" for k, v in list(self._facts.items())[-12:])
                parts.append(f"Known facts/contacts: {facts_str}")
            if self._actions:
                acts = [f"- [{a['time']}] {a['tool']}: {a['summary']}" for a in self._actions[-6:]]
                parts.append("Recent PC actions:\n" + "\n".join(acts))
            if self._turns:
                turns = [f"- [{t['time']}] {t['role']}: {t['text']}" for t in self._turns[-8:]]
                parts.append("Recent conversation:\n" + "\n".join(turns))
            return "\n".join(parts)
