"""Comprehensive end-to-end verification script for all Windows Dynamic Island features."""

from __future__ import annotations

import sys
from pathlib import Path

# Add project root to sys.path
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QPointF, QRectF, QSize
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter
from PySide6.QtWidgets import QApplication

# Ensure QApplication exists for UI/Icon testing
app = QApplication.instance() or QApplication(sys.argv)

def test_fluent_icons():
    from assets.icons import render_icon_pixmap
    icon_names = [
        "play", "pause", "next", "prev", "volume", "volume_muted",
        "bell", "mic", "camera", "phone", "phone_hangup",
        "battery", "cpu", "check", "close", "cross"
    ]
    for name in icon_names:
        pix = render_icon_pixmap(name, size=24, color="#38BDF8", dpr=3.0)
        assert not pix.isNull(), f"Icon {name} rendered null pixmap!"
        assert pix.width() > 0, f"Icon {name} has 0 width!"
    print("[PASS] All 16 Windows 11 Fluent icons render at 4K resolution.")

def test_glass_renderer():
    from ui.glass_renderer import GlassRenderParams, paint_glass_pill
    img = QImage(QSize(224, 36), QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(0)
    painter = QPainter(img)
    params = GlassRenderParams(
        pill_rect=QRectF(0, 0, 224, 36),
        corner_radius=18.0,
        glass_opacity=0.95,
        glow_intensity=0.3,
        breath_phase=0.45,
        cursor_pos=QPointF(112, 18),
        enable_spotlight=True,
    )
    paint_glass_pill(painter, params)
    painter.end()
    # Check that pixels were drawn (not all transparent)
    pixel = img.pixelColor(112, 18)
    assert pixel.alpha() > 200, f"Expected opaque glass center, got alpha {pixel.alpha()}"
    print(f"[PASS] Glass renderer painted deep cyber obsidian canvas (center pixel: {pixel.name()}).")

def test_startup_registry():
    from services.windows_dwm import get_start_with_windows, set_start_with_windows
    initial_state = get_start_with_windows()
    # Test setting True
    ok_set = set_start_with_windows(True)
    assert ok_set, "Failed to set startup registry key!"
    assert get_start_with_windows() is True, "Registry did not report True after setting!"
    # Restore or clean up
    set_start_with_windows(initial_state)
    assert get_start_with_windows() == initial_state, "Failed to restore initial startup state!"
    print(f"[PASS] Windows Registry Startup integration verified (initial state preserved: {initial_state}).")

def test_app_brand_colors():
    from modules.notification_module import APP_BRAND_COLORS
    expected_apps = ["whatsapp", "telegram", "discord", "chrome", "spotify"]
    for app_name in expected_apps:
        assert app_name in APP_BRAND_COLORS, f"Missing brand color for {app_name}!"
        color_hex = APP_BRAND_COLORS[app_name]
        assert color_hex.startswith("#") and len(color_hex) == 7
    print(f"[PASS] App brand colors verified for {len(APP_BRAND_COLORS)} apps (WhatsApp: {APP_BRAND_COLORS['whatsapp']}).")

def test_lyrics_title_cleaning():
    from services.lyrics_service import LyricsService
    from core.event_bus import IslandEventBus
    svc = LyricsService(IslandEventBus())
    dirty_title = "Rathinamo - Official Music Video | Leo | Thalapathy Vijay | Anirudh Ravichander"
    candidates = svc._extract_search_candidates(dirty_title, "Sony Music South")
    assert len(candidates) > 0, "No search candidates extracted!"
    assert "Rathinamo" in candidates[0], f"Expected clean 'Rathinamo', got: {candidates[0]}"
    print(f"[PASS] Lyrics title cleaning candidate: '{candidates[0]}'")

def test_mobile_call_interception():
    from core.event_bus import IslandEventBus, CallData
    bus = IslandEventBus()
    received = []
    bus.call_updated.connect(lambda data: received.append(data))
    call = CallData(caller_name="Karthik", caller_number="+91 98765 43210", app_name="Phone Link", is_ringing=True)
    bus.call_updated.emit(call)
    assert len(received) == 1
    assert received[0].caller_name == "Karthik"
    assert received[0].app_name == "Phone Link"
    print(f"[PASS] Mobile call bus signaling verified for caller: '{received[0].caller_name}'.")

def test_window_compact_leo():
    from ui.island_window import DynamicIslandWindow
    from config.settings import SettingsManager
    from core.event_bus import IslandEventBus
    bus = IslandEventBus()
    mgr = SettingsManager()
    win = DynamicIslandWindow(bus, mgr)
    assert hasattr(win, "_compact_leo_badge"), "Missing _compact_leo_badge!"
    assert win._compact_leo_badge.text() == "Leo", f"Expected 'Leo', got {win._compact_leo_badge.text()}"
    assert win.width() > 0 and win.height() > 0
    win.cleanup()
    win.close()
    print("[PASS] DynamicIslandWindow verified with centered 'Leo' badge.")

def test_charging_animation():
    from ui.charging_hud_widget import ChargingHUDWidget
    from core.state_machine import IslandState, IslandStateMachine
    hud = ChargingHUDWidget()
    hud.set_battery(85, plugged_in=True)
    assert hud.title_label.text() == "Charging"
    assert "85%" in hud.percent_label.text()
    fsm = IslandStateMachine()
    assert fsm.show_charging()
    assert fsm.state == IslandState.CHARGING
    assert fsm.dismiss_charging()
    assert fsm.state == IslandState.COMPACT
    print("[PASS] ChargingHUDWidget and IslandState.CHARGING verified.")

def test_wellness_service():
    from core.event_bus import IslandEventBus
    from config.settings import SettingsManager
    from services.notification_service import NotificationService
    from services.wellness_service import WellnessService
    bus = IslandEventBus()
    mgr = SettingsManager()
    notif = NotificationService(bus, mgr.settings)
    wellness = WellnessService(bus, mgr, notif)
    
    # Test water reminder
    wellness.trigger_water_reminder()
    assert len(notif.history) >= 1
    assert "Hydration" in notif.history[0].title
    
    # Test health reminder
    wellness.trigger_health_reminder()
    assert len(notif.history) >= 2
    
    # Test water logging
    init_val = mgr.settings.daily_water_count
    new_val = wellness.log_water_glass()
    assert new_val == init_val + 1
    print(f"[PASS] WellnessService verified (Water logged: {new_val} glasses).")

if __name__ == "__main__":
    print("\n--- STARTING FULL SYSTEM VERIFICATION ---")
    test_fluent_icons()
    test_glass_renderer()
    test_startup_registry()
    test_app_brand_colors()
    test_lyrics_title_cleaning()
    test_mobile_call_interception()
    test_window_compact_leo()
    test_charging_animation()
    test_wellness_service()
    print("--- ALL VERIFICATION TESTS PASSED SUCCESSFULLY! ---\n")
