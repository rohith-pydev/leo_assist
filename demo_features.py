"""Interactive feature playground to test every Windows Dynamic Island feature one-by-one."""

from __future__ import annotations

import json
import sys
import time
import urllib.parse
import urllib.request

SENTINEL_PORT = 8766


def trigger_notification(app_name: str, title: str, message: str) -> None:
    """Send simulated app notification to Dynamic Island to test app-specific colors."""
    try:
        req = urllib.request.Request(
            f"http://127.0.0.1:{SENTINEL_PORT}/notify",
            data=json.dumps({
                "app_name": app_name,
                "title": title,
                "message": message,
                "icon_name": "bell",
                "duration_ms": 4500,
            }).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        urllib.request.urlopen(req, timeout=1.0)
        print(f"[+] Sent {app_name} notification: '{title}' -> '{message}'")
    except Exception as e:
        print(f"[!] Could not connect to Dynamic Island on port {SENTINEL_PORT}.")
        print("    Make sure 'python main.py' is currently running in another terminal!")


def trigger_call(caller: str = "Karthik", app: str = "Phone Link") -> None:
    """Send simulated incoming phone call to Dynamic Island."""
    try:
        req = urllib.request.Request(
            f"http://127.0.0.1:{SENTINEL_PORT}/call/incoming",
            data=json.dumps({
                "caller": caller,
                "number": "+91 98765 43210",
                "app": app,
                "is_video": False,
            }).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        urllib.request.urlopen(req, timeout=1.0)
        print(f"[+] Sent incoming call alert: '{caller}' via {app}")
    except Exception as e:
        print(f"[!] Could not connect to Dynamic Island on port {SENTINEL_PORT}.")
        print("    Make sure 'python main.py' is currently running in another terminal!")


def trigger_sentinel_task(state: str, name: str, message: str) -> None:
    """Send simulated task to the Dynamic Island Task Sentinel."""
    try:
        # Start
        req = urllib.request.Request(
            f"http://127.0.0.1:{SENTINEL_PORT}/task/start",
            data=json.dumps({"name": name, "tool": "Terminal", "message": "Compiling..."}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        urllib.request.urlopen(req, timeout=1.0)
        print(f"[+] Sent task start: '{name}'")
        time.sleep(1.5)

        # Finish
        status_val = "success" if state == "success" else "error"
        req = urllib.request.Request(
            f"http://127.0.0.1:{SENTINEL_PORT}/task/finish",
            data=json.dumps({
                "status": status_val,
                "message": message,
                "duration_sec": 1.5,
            }).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        urllib.request.urlopen(req, timeout=1.0)
        print(f"[+] Sent task {state}: '{message}'")
    except Exception as e:
        print(f"[!] Could not connect to Task Sentinel on port {SENTINEL_PORT}.")
        print("    Make sure 'python main.py' is currently running in another terminal!")


def test_lyrics_lookup(query: str = "Rathinamo") -> None:
    """Test the LRCLIB real-time lyrics fetcher with cascade cleaning."""
    from services.lyrics_service import LyricsService
    from core.event_bus import IslandEventBus

    svc = LyricsService(IslandEventBus())
    candidates = svc._extract_search_candidates(query, "Sony Music South")
    print(f"\n[*] Extracted Search Candidates: {candidates}")

    for q in candidates[:3]:
        url = f"https://lrclib.net/api/search?q={urllib.parse.quote(q)}"
        req = urllib.request.Request(url, headers={"User-Agent": "WindowsDynamicIsland/1.0"})
        try:
            with urllib.request.urlopen(req, timeout=4.0) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                synced = [d for d in data if d.get("syncedLyrics")]
                if synced:
                    lyrics = synced[0]["syncedLyrics"].splitlines()
                    print(f"[+] Successfully found lyrics using query: '{q}'!")
                    print(f"    Track: {synced[0].get('trackName')} | Artist: {synced[0].get('artistName')}")
                    print("--- First 5 Lines of Synced Lyrics ---")
                    for line in lyrics[:5]:
                        print("   ", line)
                    print("--------------------------------------")
                    return
        except Exception as e:
            print(f"[!] Lyrics search error: {e}")

    print("[-] No synced lyrics found for this title.")


def main_menu() -> None:
    print("=" * 65)
    print("  🏝️  WINDOWS DYNAMIC ISLAND — FEATURE TEST PLAYGROUND")
    print("=" * 65)
    print("Make sure 'python main.py' is running before testing.\n")
    print("  --- INCOMING MOBILE CALL ---")
    print("  1. Test Incoming Phone Call (iOS Style Call Banner)")
    print("\n  --- APP NOTIFICATION COLORS ---")
    print("  2. Test WhatsApp Notification (Emerald Green #25D366)")
    print("  3. Test Discord Notification (Blurple #5865F2)")
    print("  4. Test Chrome Notification (Gold/Amber #F59E0B)")
    print("  5. Test Windows System Alert (Frost Blue #60A5FA)")
    print("\n  --- TERMINAL & BUILD SENTINEL ---")
    print("  6. Test Build Sentinel: Success Notification (✔)")
    print("  7. Test Build Sentinel: Failure Alert (✘)")
    print("\n  --- LYRICS & PRIVACY SENTRY ---")
    print("  8. Test LRCLIB Synced Lyrics Fetcher (Rathinamo, Veezha Veera, etc.)")
    print("  9. Check Active Webcam & Microphone Detection")
    print("  0. Exit")
    print("=" * 65)

    choice = input("Enter choice [0-9]: ").strip()

    if choice == "1":
        name = input("Enter caller name (or press Enter for 'Karthik'): ").strip()
        trigger_call(name or "Karthik", "Phone Link")
    elif choice == "2":
        trigger_notification("WhatsApp", "Karthik (WhatsApp)", "Machan, dinner polama? Call me when free!")
    elif choice == "3":
        trigger_notification("Discord", "Dev Channel (Discord)", "@everyone New build v2.4 released!")
    elif choice == "4":
        trigger_notification("Chrome", "Google Chrome", "Download complete: video_assets_4k.zip")
    elif choice == "5":
        trigger_notification("Windows", "Windows Security", "All systems protected. No threats detected.")
    elif choice == "6":
        trigger_sentinel_task("success", "Vite Build", "✔ Build Passed in 1.5s")
    elif choice == "7":
        trigger_sentinel_task("error", "Unit Tests", "✘ 2 Failed (Exit Code 1)")
    elif choice == "8":
        q = input("Enter song title (e.g., Rathinamo, Veezha Veera, Thenmozhi): ").strip()
        test_lyrics_lookup(q or "Rathinamo")
    elif choice == "9":
        from services.system_monitor import read_active_microphone_apps, read_active_webcam_apps
        mic = read_active_microphone_apps()
        cam = read_active_webcam_apps()
        print("\n--- Privacy Sentry Status ---")
        print(f"Webcam Active: {cam.in_use} | Apps: {cam.active_apps}")
        print(f"Microphone Active: {mic.in_use} | Apps: {mic.active_apps}")
        print("-----------------------------\n")
    elif choice == "0":
        sys.exit(0)


if __name__ == "__main__":
    main_menu()
