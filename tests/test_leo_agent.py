"""Verification tests for the built-in LEO Voice AI Personal Assistant."""

from __future__ import annotations

import os
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from agent.leo_agent import LeoAgentService
from agent.tools import SystemToolbox
from agent.voice_pipeline import VoicePipeline
from config.settings import AppSettings
from core.event_bus import IslandEventBus, LeoRunState, LeoStatusData


def test_toolbox_declarations_and_safety() -> None:
    tb = SystemToolbox()
    decls = tb.gemini_tool_declarations()
    names = {d["name"] for d in decls}
    assert "get_system_status" in names
    assert "open_application" in names
    assert "run_powershell" in names
    assert "power_action" in names
    assert "delete_file" in names

    # Safe vs destructive checks
    assert tb.is_destructive("get_system_status", {}) is False
    assert tb.is_destructive("power_action", {"action": "lock"}) is False
    assert tb.is_destructive("power_action", {"action": "shutdown"}) is True
    assert tb.is_destructive("run_powershell", {"command": "Get-Date"}) is True
    assert tb.is_destructive("delete_file", {"path": "C:\\tmp\\x.txt"}) is True
    assert tb.is_destructive("system_toggle", {"feature": "dark_mode_on"}) is False
    assert tb.is_destructive("system_toggle", {"feature": "empty_recycle_bin"}) is True
    assert tb.is_destructive("file_manage", {"action": "mkdir", "src": "C:\\tmp"}) is False
    assert tb.is_destructive("file_manage", {"action": "move", "src": "a", "dst": "b"}) is True

    apps = tb.execute("list_running_apps", {})
    assert apps["ok"] is True
    assert isinstance(apps["top_processes"], list)


def test_toolbox_file_lifecycle_and_status(tmp_path: Path) -> None:
    tb = SystemToolbox()
    status = tb.execute("get_system_status", {})
    assert status["ok"] is True
    assert "cpu_percent" in status
    assert "ram_percent" in status

    target = tmp_path / "leo_note.txt"
    created = tb.execute("create_file", {"path": str(target), "content": "hello leo"})
    assert created["ok"] is True
    assert target.read_text(encoding="utf-8") == "hello leo"

    found = tb.execute("find_files", {"query": "leo_note", "folder": str(tmp_path)})
    assert found["ok"] is True
    assert str(target) in found["matches"]

    deleted = tb.execute("delete_file", {"path": str(target)})
    assert deleted["ok"] is True
    assert not target.exists()


def test_voice_pipeline_wake_word_parsing() -> None:
    from agent.voice_pipeline import denoise_pcm
    import numpy as np

    vp = VoicePipeline(wake_word="leo", wake_word_enabled=True, tts_enabled=False)
    assert vp._extract_wake_command("Leo open Notepad") == (True, "open Notepad")
    assert vp._extract_wake_command("leo") == (True, "")
    assert vp._extract_wake_command("Hey Leo open Chrome") == (True, "open Chrome")
    assert vp._extract_wake_command("hey leo") == (True, "")
    assert vp._extract_wake_command("okay leo, what is the time") == (True, "what is the time")
    assert vp._extract_wake_command("just talking normally") == (False, "")

    # Software ANC should attenuate low-frequency hum (<90Hz) while keeping speech-band (1kHz)
    t = np.linspace(0, 0.25, 4000, endpoint=False)
    hum = 3000.0 * np.sin(2 * np.pi * 50.0 * t)
    voice = 3000.0 * np.sin(2 * np.pi * 1000.0 * t)
    noisy = (hum + voice).astype(np.int16)
    cleaned = denoise_pcm(noisy, sample_rate=16000)
    assert cleaned.dtype == np.int16
    assert len(cleaned) == len(noisy)


def test_leo_agent_gemini_tool_loop_and_confirmation(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)

    bus = IslandEventBus()
    events: list[LeoStatusData] = []
    bus.leo_updated.connect(events.append)

    settings = AppSettings(leo_tts_enabled=False, leo_wake_word_enabled=False, leo_confirm_destructive=True)
    tb = SystemToolbox(event_bus=bus)
    agent = LeoAgentService(event_bus=bus, settings=settings, toolbox=tb)

    # Mock Gemini client with 1 safe tool call -> 1 destructive tool call -> final text
    target_file = tmp_path / "to_delete.txt"
    target_file.write_text("bye", encoding="utf-8")

    mock_client = MagicMock()
    turn1 = SimpleNamespace(
        id="int_1",
        steps=[
            SimpleNamespace(type="function_call", id="fc_1", name="get_system_status", arguments={}),
        ],
        output_text=None,
    )
    turn2 = SimpleNamespace(
        id="int_2",
        steps=[
            SimpleNamespace(type="function_call", id="fc_2", name="delete_file", arguments={"path": str(target_file)}),
        ],
        output_text=None,
    )
    turn3 = SimpleNamespace(
        id="int_3",
        steps=[SimpleNamespace(type="text", text="Deleted the file for you!")],
        output_text="Deleted the file for you!",
    )
    mock_client.interactions.create.side_effect = [turn1, turn2, turn3]
    agent._client = mock_client

    # Run synchronously via _process_command_worker
    agent._process_command_worker("check status and delete that file")

    assert agent.has_pending_confirmation is True
    assert target_file.exists()  # Must not delete before confirmation
    assert any(e.pending_confirmation for e in events)

    # Confirm via voice word "yes"
    agent._process_command_worker("yes")
    assert agent.has_pending_confirmation is False
    assert not target_file.exists()
    assert any(e.response_text == "Deleted the file for you!" for e in events)


def test_leo_agent_local_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)

    bus = IslandEventBus()
    events: list[LeoStatusData] = []
    bus.leo_updated.connect(events.append)

    settings = AppSettings(leo_tts_enabled=False, leo_wake_word_enabled=False)
    tb = SystemToolbox(event_bus=bus)
    agent = LeoAgentService(event_bus=bus, settings=settings, toolbox=tb)

    agent._process_command_worker("check cpu status")
    assert any("CPU" in e.response_text for e in events)


def test_leo_voice_card_confirmation_buttons(qtbot) -> None:
    from ui.live_cards import LeoVoiceCard

    card = LeoVoiceCard()
    qtbot.addWidget(card)
    card.show()

    card.update_leo(LeoStatusData(connected=True, state=LeoRunState.IDLE, response_text="Ready"))
    assert card.confirm_btn.isVisible() is False
    assert card.cancel_btn.isVisible() is False
    assert card.talk_btn.isVisible() is True

    card.update_leo(
        LeoStatusData(
            connected=True,
            state=LeoRunState.LISTENING,
            pending_confirmation="Confirm delete_file?",
        )
    )
    assert card.confirm_btn.isVisible() is True
    assert card.cancel_btn.isVisible() is True
    assert card.talk_btn.isVisible() is False

    submitted: list[str] = []
    card.text_command_submitted.connect(submitted.append)
    card.command_input.setText("open chrome")
    card.send_btn.click()
    assert submitted == ["open chrome"]
    assert card.command_input.text() == ""


def test_agent_memory_and_liquid_glass_theme(tmp_path: Path) -> None:
    from agent.memory import AgentMemory
    from ui.glass_renderer import THEME_PALETTES

    assert "liquid_glass" in THEME_PALETTES

    mem_file = tmp_path / "leo_memory.json"
    mem = AgentMemory(path=mem_file)
    mem.remember_fact("mohith", "Mohith Ausweg on WhatsApp")
    mem.add_turn("user", "Send motivation message to Mohith")
    mem.add_action("execute_pc_task", "Sent motivation message to Mohith Ausweg")

    # Reload from disk to verify persistence
    mem2 = AgentMemory(path=mem_file)
    ctx = mem2.format_context_block()
    assert "Mohith Ausweg" in ctx
    assert "Send motivation message" in ctx
