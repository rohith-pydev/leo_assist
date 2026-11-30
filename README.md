# Windows Dynamic Island — Premium Liquid Glass HUD

A native Windows 10/11 floating Dynamic Island built with **Python 3.11+**, **PySide6**, **Qt Property Animations**, **Windows DWM APIs**, **WinRT / Core Audio** integrations, and LRCLIB synchronized lyrics. Designed to work standalone or as the visual HUD for your **LEO AI Assistant**.

---

## What's New & Unique Next-Level Features

1. **True Apple iOS Super-Pill Geometry**:
   - Sleek **36px compact pill** with **18px smooth radius** and OLED obsidian glass depth (`#050608`).
   - Zero rectangular window artifacts or murky gray DWM boxes — crystal-clear transparent desktop margins.
2. **Liquid Shimmer & Click Splash Glow**:
   - Dynamic 60 FPS sweeping diagonal specular highlight across the glass rim whenever clicked or notified.
   - Radiant ambient pulse with customized breathing glow.
3. **Live Windows Toast Notification System**:
   - Native hook to Windows 10/11 `UserNotificationListener` capturing real system notifications (Chrome, Phone Link, WhatsApp, Windows Security) with auto-dismiss and glass preview cards.
4. **Live Synchronized Lyrics Teleprompter**:
   - Automatically searches and synchronizes real-time lyrics (via LRCLIB API) with your active music track (Spotify, Chrome, YouTube, Apple Music), showing live line-by-line synced lyrics inside the pill and media card!
5. **Privacy Sentry (Camera & Mic Dots)**:
   - Green dot for active webcam capture and orange dot for active microphone capture using Windows `ConsentStore` telemetry.
6. **Live Network Download Velocity**:
   - Pops up a dynamic download throughput badge (`↓ 4.2 MB/s`) whenever heavy downloads or streaming occurs.
7. **Terminal & Build Sentinel**:
   - Integrated lightweight background daemon (port 8766) and CLI wrapper:
     ```powershell
     python -m services.task_sentinel --name "Cargo Build" -- cargo build
     python -m services.task_sentinel --name "PyTest" -- pytest
     ```
   - Dynamic Island flashes and displays real-time progress, passing status, or failure notifications!
8. **Interactive OLED Pixel Pal (Kuro the Cat)**:
   - Retro pixel companion nestled inside the pill. Bobs head with headphones when music is playing, curls up to sleep when idle, and sends love hearts (`♥`) when clicked!
9. **Smart Auto-Collapse**:
   - Expand to the full 5-card live carousel with a single click. When you move your mouse away, it automatically collapses back to the minimalist compact pill after 4.5 seconds of inactivity. You can also right-click or press Escape anytime.

---

## Quick Start (Windows 10/11)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python main.py
```

To run silently without a background terminal window:
```powershell
pythonw main.py
```

---

## Navigation & Controls

| Action | Result |
| :--- | :--- |
| **Hover** | Expands smoothly to Preview mode (clock / music / battery) |
| **Left Click** | Triggers liquid shimmer splash & expands to 5-Card Live Carousel |
| **Right Click / Escape** | Collapses back to sleek compact pill |
| **Scroll Wheel / Left & Right Keys** | Swipes between the 5 Live Carousel Cards |
| **Mouse Leave** | Automatically collapses after 4.5s of inactivity |
| **Click Pixel Pal** | Triggers heart reaction (`♥`) and iridescent shimmer wave |

---

## The 5 Live Activity Cards

1. **System Rings**: Circular arc gauges for Battery %, Windows Master Volume, Mic, and Active App.
2. **LEO AI Assistant**: Glowing central reactive orb, voice waveform visualizer, and "Talk" button.
3. **Media & Volume Bar**: Album art squircle, title, artist, live synced lyrics teleprompter, interactive scrubber bar, transport buttons, and pill volume slider.
4. **Activity Spectrum**: Digital clock, system load bars, and active foreground window tracker.
5. **Quick Controls**: Always-on-Top toggle, Do Not Disturb, Fullscreen Auto-Hide, Start with Windows, and recent notifications log.

---

## Architecture

```text
windows_dynamic_island/
├── main.py                  # Single-instance lock, service lifecycle coordinator
├── config/
│   └── settings.py          # Persistent JSON preferences (%APPDATA%\WindowsDynamicIsland)
├── core/
│   ├── state_machine.py     # 5-state FSM (Compact, Hover, Expanded, Notification, Interactive)
│   └── event_bus.py         # Thread-safe Qt signal bus + typed telemetry payloads
├── animations/
│   ├── curves.py            # Tuned spring physics & smooth deceleration easing curves
│   ├── animator.py          # Synchronized 60 FPS QParallelAnimationGroup morph engine
│   └── slide_stack.py       # Smooth horizontal card sliding carousel
├── ui/
│   ├── theme.py             # VisionOS dark glassmorphism tokens & QSS
│   ├── glass_renderer.py    # Layered OLED obsidian base, specular glass rim, spotlight & shimmer
│   ├── island_window.py     # Frameless Dynamic Island window with DynamicStackedWidget
│   ├── live_cards.py        # 5 reference-inspired Live Activity cards
│   ├── pixel_pal.py         # Interactive OLED Pixel Pal companion
│   └── tray_manager.py      # Native Windows System Tray icon & menu
├── services/
│   ├── windows_dwm.py       # Native DWM Acrylic/Mica blur, WS_EX_NOACTIVATE, fullscreen check
│   ├── system_monitor.py    # Battery, Core Audio, ConsentStore camera/mic, download velocity
│   ├── media_service.py     # WinRT SMTC now-playing + controls
│   ├── lyrics_service.py    # LRCLIB synchronized lyrics API service
│   ├── task_sentinel.py     # Background HTTP build monitor & CLI wrapper
│   └── notification_service.py # Live Windows toast listener + queue
└── tests/
    ├── test_core_and_modules.py   # Core logic, FSM, and animations
    └── test_advanced_features.py  # Lyrics, Task Sentinel, Privacy, and Pixel Pal
```

## Integrating with Your LEO AI Assistant

The Dynamic Island acts strictly as LEO's visual interface and **never duplicates** microphone capture, wake-word detection, or AI processing.

### Option A: Local Gateway Mode (Default)
Start your LEO desktop runtime with its local gateway on `127.0.0.1:8765`:
- `GET /api/status` returning JSON:
  ```json
  {"state": "listening", "response": "Checking your calendar...", "active_tool": "calendar"}
  ```
  Supported states: `idle`, `listening`, `processing`, `speaking`, `tool_executing`, `error`.
- `POST /api/voice/activate` triggered when clicking **Talk** on the island.

When LEO is offline, the module cleanly displays **LEO Offline** instead of fake data.

### Option B: Direct In-Process Embedding
```python
from main import DynamicIslandApp

island = DynamicIslandApp(leo_runtime=my_leo_runtime)
island.start()
# Push real-time state updates directly from LEO:
island.leo_bridge.push_status("listening", response_text="Listening...")
```

## Windows API Notes & Graceful Fallbacks

- **DWM Acrylic / Mica Blur**: Uses `DWMWA_SYSTEMBACKDROP_TYPE` on Windows 11 22H2+ and falls back to `SetWindowCompositionAttribute` on Windows 10, while `QPainter` always renders the layered dark glass surface cleanly even if DWM blur is unavailable.
- **No Focus Stealing**: Applies `WS_EX_NOACTIVATE` and `WS_EX_TOOLWINDOW` so hovering or viewing notifications never steals focus from active applications.
- **Fullscreen Safety**: Uses `SHQueryUserNotificationState` plus foreground window geometry comparison to automatically hide during fullscreen games, videos, or presentations.
- **WinRT SMTC Media**: Requires `winsdk` on Windows 10/11; displays an explicit inactive state if unavailable or no media is playing.
