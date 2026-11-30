"""Comprehensive verification suite for advanced features:
- Synchronized Lyrics Parsing & Service
- Task Sentinel HTTP service & CLI wrapper
- Privacy Sentry & System Telemetry
- Pixel Pal interactive modes
- DynamicStackedWidget size adherence
"""

from __future__ import annotations

import json
import time
import unittest
import urllib.request
from PySide6.QtCore import QSize
from PySide6.QtWidgets import QApplication, QLabel, QStackedWidget, QWidget

from core.event_bus import (
    BuildTaskData,
    CameraData,
    IslandEventBus,
    LyricsData,
    MediaData,
    NetworkData,
)
from services.lyrics_service import LyricsService, parse_lrc
from services.system_monitor import read_active_microphone_apps, read_active_webcam_apps
from services.task_sentinel import SENTINEL_PORT, TaskSentinelService
from ui.island_window import DynamicStackedWidget
from ui.pixel_pal import PixelPalWidget


class TestLyricsService(unittest.TestCase):
    def test_parse_lrc_standard_timestamps(self) -> None:
        sample_lrc = """
[00:00.00] Line 1
[00:05.50] Line 2
[01:12.80] Line 3
"""
        parsed = parse_lrc(sample_lrc)
        self.assertEqual(len(parsed), 3)
        self.assertAlmostEqual(parsed[0][0], 0.0)
        self.assertEqual(parsed[0][1], "Line 1")
        self.assertAlmostEqual(parsed[1][0], 5.5)
        self.assertEqual(parsed[1][1], "Line 2")
        self.assertAlmostEqual(parsed[2][0], 72.8)
        self.assertEqual(parsed[2][1], "Line 3")

    def test_lyrics_service_emits_matching_line(self) -> None:
        bus = IslandEventBus()
        emitted: list[LyricsData] = []
        bus.lyrics_updated.connect(emitted.append)

        svc = LyricsService(bus)
        # Seed cache manually
        key = "Song Title::Artist Name"
        svc._cache[key] = [
            (0.0, "Intro"),
            (10.0, "First verse"),
            (25.0, "Chorus line"),
        ]
        svc._current_key = key
        svc._current_lines = svc._cache[key]

        # Trigger media update at 12 seconds
        data = MediaData(
            available=True,
            title="Song Title",
            artist="Artist Name",
            position_sec=12.0,
            duration_sec=180.0,
            is_playing=True,
        )
        svc._on_media_update(data)

        self.assertGreater(len(emitted), 0)
        self.assertEqual(emitted[-1].current_line, "First verse")
        self.assertEqual(emitted[-1].next_line, "Chorus line")


class TestTaskSentinel(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        if QApplication.instance() is None:
            cls.app = QApplication([])
        else:
            cls.app = QApplication.instance()

    def setUp(self) -> None:
        self.bus = IslandEventBus()
        self.port = 8779
        self.sentinel = TaskSentinelService(self.bus, port=self.port)
        self.sentinel.start()
        time.sleep(0.15)  # Allow HTTP listener to bind

    def tearDown(self) -> None:
        self.sentinel.stop()

    def test_http_task_lifecycle(self) -> None:
        events: list[BuildTaskData] = []
        self.bus.build_task_updated.connect(events.append)

        # 1. Start task
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}/task/start",
            data=json.dumps({"name": "Unit Tests", "tool": "PyTest"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=1.0) as resp:
            self.assertEqual(resp.status, 200)

        # 2. Progress
        req_prog = urllib.request.Request(
            f"http://127.0.0.1:{self.port}/task/progress",
            data=json.dumps({"progress": 50, "message": "Compiling assets..."}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req_prog, timeout=1.0) as resp:
            self.assertEqual(resp.status, 200)

        # 3. Finish task
        req_fin = urllib.request.Request(
            f"http://127.0.0.1:{self.port}/task/finish",
            data=json.dumps({"status": "success", "message": "All passed"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req_fin, timeout=1.0) as resp:
            self.assertEqual(resp.status, 200)

        time.sleep(0.1)
        self.app.processEvents()

        self.assertGreaterEqual(len(events), 3)
        self.assertEqual(events[0].state, "running")
        self.assertEqual(events[0].name, "Unit Tests")
        self.assertEqual(events[-1].state, "success")
        self.assertEqual(events[-1].message, "All passed")


class TestPrivacyTelemetry(unittest.TestCase):
    def test_camera_and_mic_readers_dont_crash(self) -> None:
        mic = read_active_microphone_apps()
        self.assertIsInstance(mic.in_use, bool)
        self.assertIsInstance(mic.active_apps, tuple)

        cam = read_active_webcam_apps()
        self.assertIsInstance(cam.in_use, bool)
        self.assertIsInstance(cam.active_apps, tuple)


class TestDynamicStackedWidget(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        if QApplication.instance() is None:
            cls.app = QApplication([])

    def test_stacked_widget_size_hint_tracks_only_current_widget(self) -> None:
        stack = DynamicStackedWidget()
        page1 = QWidget()
        page1.setFixedHeight(36)
        page2 = QWidget()
        page2.setFixedHeight(220)

        stack.addWidget(page1)
        stack.addWidget(page2)

        stack.setCurrentIndex(0)
        self.assertEqual(stack.minimumSizeHint().height(), 36)

        stack.setCurrentIndex(1)
        self.assertEqual(stack.minimumSizeHint().height(), 220)


class TestPixelPal(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        if QApplication.instance() is None:
            cls.app = QApplication([])

    def test_pixel_pal_modes_and_cleanup(self) -> None:
        pal = PixelPalWidget()
        self.assertEqual(pal._mode, "idle")

        pal.set_music_mode(True)
        self.assertEqual(pal._mode, "music")

        pal.set_music_mode(False)
        self.assertEqual(pal._mode, "idle")

        pal.cleanup()
        self.assertFalse(pal._timer.isActive())


if __name__ == "__main__":
    unittest.main()
