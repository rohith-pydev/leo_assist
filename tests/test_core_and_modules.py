"""Automated verification suite for Windows Dynamic Island core logic & syntax."""

from __future__ import annotations

import py_compile
import tempfile
import unittest
from pathlib import Path

from animations.curves import smooth_cubic_out, spring_easing_value
from config.settings import AppSettings, SettingsManager
from core.event_bus import IslandEventBus, LeoRunState
from core.state_machine import IslandState, IslandStateMachine
from integrations.leo_bridge import LeoBridgeService
from services.notification_service import NotificationService
from services.windows_dwm import apply_island_window_effects, is_fullscreen_app_active


class TestProjectSyntax(unittest.TestCase):
    def test_all_python_files_compile(self) -> None:
        root = Path(__file__).resolve().parent.parent
        py_files = sorted(root.rglob("*.py"))
        self.assertGreaterEqual(len(py_files), 20)
        for path in py_files:
            py_compile.compile(str(path), doraise=True)


class TestSettingsPersistence(unittest.TestCase):
    def test_save_load_and_clamping(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "settings.json"
            mgr = SettingsManager(cfg_path)
            mgr.update(compact_width=999, glass_opacity=0.1, leo_gateway_port=8765)
            reloaded = SettingsManager(cfg_path).settings
            self.assertEqual(reloaded.compact_width, 260)
            self.assertAlmostEqual(reloaded.glass_opacity, 0.55)
            self.assertEqual(reloaded.leo_gateway_port, 8765)

    def test_corrupt_json_falls_back_cleanly(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "settings.json"
            cfg_path.write_text("{corrupt json", encoding="utf-8")
            mgr = SettingsManager(cfg_path)
            self.assertEqual(mgr.settings.compact_width, AppSettings().compact_width)


class TestStateMachine(unittest.TestCase):
    def test_five_state_transitions(self) -> None:
        history: list[tuple[IslandState, IslandState]] = []
        fsm = IslandStateMachine(on_transition=lambda a, b: history.append((a, b)))

        self.assertEqual(fsm.state, IslandState.COMPACT)
        self.assertTrue(fsm.on_pointer_enter())
        self.assertEqual(fsm.state, IslandState.HOVER)

        self.assertTrue(fsm.on_click_toggle())
        self.assertEqual(fsm.state, IslandState.EXPANDED)

        # Notification should not hijack an actively expanded panel
        self.assertFalse(fsm.show_notification())
        self.assertEqual(fsm.state, IslandState.EXPANDED)

        self.assertTrue(fsm.enter_interactive())
        self.assertEqual(fsm.state, IslandState.INTERACTIVE)

        self.assertTrue(fsm.collapse())
        self.assertEqual(fsm.state, IslandState.COMPACT)

        # Notification from compact succeeds and dismisses cleanly
        self.assertTrue(fsm.show_notification())
        self.assertEqual(fsm.state, IslandState.NOTIFICATION)
        self.assertTrue(fsm.dismiss_notification())
        self.assertEqual(fsm.state, IslandState.HOVER)  # pointer was still inside

        self.assertTrue(fsm.on_pointer_leave())
        self.assertEqual(fsm.state, IslandState.COMPACT)
        self.assertGreaterEqual(len(history), 7)


class TestAnimationCurves(unittest.TestCase):
    def test_spring_and_cubic_bounds(self) -> None:
        self.assertEqual(spring_easing_value(0.0), 0.0)
        self.assertEqual(spring_easing_value(1.0), 1.0)
        # Mid-flight gentle progress
        mid = spring_easing_value(0.35)
        self.assertGreater(mid, 0.5)
        self.assertLess(mid, 1.15)

        self.assertEqual(smooth_cubic_out(0.0), 0.0)
        self.assertEqual(smooth_cubic_out(1.0), 1.0)
        self.assertGreater(smooth_cubic_out(0.5), 0.8)


class TestNotificationsAndLeoBridge(unittest.TestCase):
    def test_notification_dnd_behavior(self) -> None:
        bus = IslandEventBus()
        received = []
        bus.notification_received.connect(received.append)

        settings = AppSettings(do_not_disturb=True)
        svc = NotificationService(bus, settings)

        svc.push("Normal", "Blocked by DND", priority=1)
        self.assertEqual(len(received), 0)
        self.assertEqual(len(svc.history), 1)

        svc.push("Urgent", "Passes DND", priority=2)
        self.assertEqual(len(received), 1)
        self.assertEqual(received[0].title, "Urgent")

    def test_leo_bridge_in_process_runtime(self) -> None:
        bus = IslandEventBus()
        updates = []
        bus.leo_updated.connect(updates.append)

        called = []

        class FakeLeoRuntime:
            def trigger_voice_interaction(self) -> None:
                called.append(True)

        bridge = LeoBridgeService(bus, AppSettings())
        bridge.attach_runtime(FakeLeoRuntime())
        self.assertEqual(updates[-1].state, LeoRunState.IDLE)
        self.assertTrue(updates[-1].connected)

        bridge.push_status(LeoRunState.TOOL_EXECUTING, active_tool="calendar")
        self.assertEqual(updates[-1].state, LeoRunState.TOOL_EXECUTING)
        self.assertIn("calendar", updates[-1].status_text)

        self.assertTrue(bridge.activate_voice())

    def test_dwm_safe_non_windows_fallback(self) -> None:
        res = apply_island_window_effects(hwnd=0)
        self.assertIsInstance(res, dict)
        self.assertFalse(is_fullscreen_app_active(0))


if __name__ == "__main__":
    unittest.main()
