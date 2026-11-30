"""Tests for the AI Super-Suite features (Focus Timer, Clipboard, File-AI, Git, Port, Organizer, Routines)."""

from __future__ import annotations

from pathlib import Path

from agent.tools import SystemToolbox
from core.event_bus import FocusTimerData, IslandEventBus
from services.clipboard_history import ClipboardHistoryService
from services.focus_timer import FocusTimerService


def test_focus_timer_service_start_and_stop() -> None:
    bus = IslandEventBus()
    events: list[FocusTimerData] = []
    bus.focus_updated.connect(events.append)

    timer = FocusTimerService(bus)
    tb = SystemToolbox(event_bus=bus, focus_timer=timer)

    res = tb.execute("start_focus_timer", {"minutes": 10, "label": "Coding"})
    assert res["ok"] is True
    assert res["remaining_sec"] == 600
    assert events[-1].active is True
    assert events[-1].label == "Coding"

    stop_res = tb.execute("stop_focus_timer", {})
    assert stop_res["ok"] is True
    assert events[-1].active is False
    timer.shutdown()


def test_clipboard_history_and_file_analysis(tmp_path: Path) -> None:
    clip = ClipboardHistoryService()
    clip.add_item("first snippet")
    clip.add_item("second snippet")
    clip.add_item("second snippet")  # duplicate ignored

    tb = SystemToolbox(clipboard_history=clip)
    hist = tb.execute("get_clipboard_history", {})
    assert hist["ok"] is True
    assert hist["items"] == ["second snippet", "first snippet"]

    sample = tmp_path / "sample.py"
    sample.write_text("def hello():\n    return 'world'\n", encoding="utf-8")
    analyzed = tb.execute("analyze_file", {"path": str(sample)})
    assert analyzed["ok"] is True
    assert analyzed["file"] == "sample.py"


def test_organize_folder_and_safety(tmp_path: Path) -> None:
    (tmp_path / "photo.png").write_bytes(b"png")
    (tmp_path / "notes.txt").write_text("hi", encoding="utf-8")
    (tmp_path / "app.py").write_text("print(1)", encoding="utf-8")

    tb = SystemToolbox()
    assert tb.is_destructive("organize_folder", {"folder": str(tmp_path)}) is True
    assert tb.is_destructive("git_assistant", {"action": "status"}) is False
    assert tb.is_destructive("git_assistant", {"action": "commit_push"}) is True
    assert tb.is_destructive("port_inspector", {"port": 8000, "kill": False}) is False
    assert tb.is_destructive("port_inspector", {"port": 8000, "kill": True}) is True

    res = tb.execute("organize_folder", {"folder": str(tmp_path)})
    assert res["ok"] is True
    assert res["moved_files"] == 3
    assert (tmp_path / "Images" / "photo.png").exists()
    assert (tmp_path / "Documents" / "notes.txt").exists()
    assert (tmp_path / "Code" / "app.py").exists()


def test_port_inspector_and_git_status() -> None:
    tb = SystemToolbox()
    port_res = tb.execute("port_inspector", {"port": 59999, "kill": False})
    assert port_res["ok"] is True
    assert isinstance(port_res["matches"], list)

    git_res = tb.execute("git_assistant", {"action": "status", "repo_path": "."})
    assert "output" in git_res or "ok" in git_res


def test_mobile_bridge_and_tool() -> None:
    import urllib.request
    from services.mobile_bridge import MobileBridgeService

    srv = MobileBridgeService(port=18770)
    srv.start()
    try:
        with urllib.request.urlopen("http://127.0.0.1:18770/", timeout=2) as resp:
            html = resp.read().decode("utf-8")
            assert "Sync Contacts" in html
        tb = SystemToolbox(mobile_bridge=srv)
        hub = tb.execute("mobile_control", {"action": "hub_url"})
        assert hub["ok"] is True
        assert ":18770" in hub["url"]

        # Verify fuzzy contact lookup in mobile_control + AgentMemory
        import tempfile
        from pathlib import Path
        from agent.memory import AgentMemory

        with tempfile.TemporaryDirectory() as tmp:
            mem = AgentMemory(Path(tmp) / "mem.json")
            mem.remember_fact("contact_appa", "Appa: +919876543210")
            tb_mem = SystemToolbox(mobile_bridge=srv, memory=mem)
            res = tb_mem._mobile_control("call", target="Appa")
            assert res["ok"] is True
            assert res["number"] == "+919876543210"
    finally:
        srv.stop()
