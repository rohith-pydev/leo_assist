"""Unit and integration tests for Compact Time and Battery redesign."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication(sys.argv)

from config.settings import SettingsManager
from core.event_bus import BatteryData, IslandEventBus
from ui.island_window import DynamicIslandWindow
from ui.widgets import CompactBatteryWidget, CompactTimeWidget


def test_compact_time_widget() -> None:
    tw = CompactTimeWidget()
    tw.set_time("4:27")
    assert tw.text() == "4:27"
    assert tw.sizeHint().width() > 20


def test_compact_battery_widget() -> None:
    bw = CompactBatteryWidget()
    bw.set_battery(68, True, True)
    assert bw.percent == 68
    assert bw.plugged_in is True
    assert bw.sizeHint().width() > 40

    # Low battery test
    bw.set_battery(15, False, True)
    assert bw.percent == 15
    assert bw.plugged_in is False

    # AC Desktop test
    bw.set_battery(100, False, False)
    assert bw.sizeHint().width() > 20


def test_island_window_idle_presentation() -> None:
    bus = IslandEventBus()
    sm = SettingsManager()
    win = DynamicIslandWindow(bus, sm)

    assert isinstance(win._compact_clock, CompactTimeWidget)
    assert isinstance(win._compact_battery, CompactBatteryWidget)
    assert win._compact_dot.isVisible() is False, "Green dot should NOT be visible during normal idle!"

    # Simulate battery update event
    bus.battery_updated.emit(BatteryData(available=True, percent=68, plugged_in=True))
    assert win._compact_battery.percent == 68
    assert win._compact_battery.plugged_in is True
    assert win._compact_dot.isVisible() is False, "Green dot must stay hidden on battery refresh!"


if __name__ == "__main__":
    test_compact_time_widget()
    test_compact_battery_widget()
    test_island_window_idle_presentation()
    print("All Compact Time and Battery tests passed successfully!")
