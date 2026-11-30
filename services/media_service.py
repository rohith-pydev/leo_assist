"""Windows System Media Transport Controls (SMTC) integration via WinRT."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import sys
import threading
from typing import Any

from config.settings import AppSettings
from core.event_bus import IslandEventBus, MediaData

IS_WINDOWS = sys.platform == "win32"


class MediaService:
    """Monitors active Windows media sessions and dispatches playback controls.

    Uses `winrt.windows.media.control` (or `winsdk` fallback) on a dedicated asyncio
    worker thread so the Qt UI thread never blocks. Extracts track title, artist,
    album, playback status, timeline position/duration, and raw album art bytes.
    """

    def __init__(self, event_bus: IslandEventBus, settings: AppSettings) -> None:
        self._bus = event_bus
        self._settings = settings
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._manager: Any = None
        self._active_session: Any = None
        self._last_media: MediaData | None = None
        self._available = False

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._thread_main,
            name="DynamicIsland-MediaSMTC",
            daemon=True,
        )
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=1.5)
        self._thread = None

    def play_pause(self) -> None:
        self._dispatch_control("try_toggle_play_pause_async")

    def play(self) -> None:
        self._dispatch_control("try_play_async")

    def pause(self) -> None:
        self._dispatch_control("try_pause_async")

    def next_track(self) -> None:
        self._dispatch_control("try_skip_next_async")

    def previous_track(self) -> None:
        self._dispatch_control("try_skip_previous_async")

    def seek(self, position_sec: float) -> None:
        if not self._available or self._loop is None:
            return

        async def _call() -> None:
            session = self._active_session
            if session is None and self._manager is not None:
                session = self._manager.get_current_session()
            if session is not None and hasattr(session, "try_change_playback_position_async"):
                try:
                    # Windows TimeSpan is in 100-nanosecond ticks
                    ticks = int(max(0.0, position_sec) * 10_000_000)
                    await session.try_change_playback_position_async(ticks)
                except Exception:
                    pass

        try:
            asyncio.run_coroutine_threadsafe(_call(), self._loop)
        except Exception:
            pass

    def _dispatch_control(self, method_name: str) -> None:
        if not self._available or self._loop is None:
            return

        async def _call() -> None:
            session = self._active_session
            if session is None and self._manager is not None:
                session = self._manager.get_current_session()
            if session is not None:
                fn = getattr(session, method_name, None)
                if fn is not None:
                    try:
                        await fn()
                    except Exception:
                        pass

        try:
            asyncio.run_coroutine_threadsafe(_call(), self._loop)
        except Exception:
            pass

    def _emit_if_changed(self, data: MediaData) -> None:
        if data != self._last_media:
            self._last_media = data
            self._bus.media_updated.emit(data)

    def _thread_main(self) -> None:
        if not IS_WINDOWS:
            self._emit_if_changed(MediaData(available=False, status_text="Media Inactive"))
            return

        # Attempt modern winrt first, then winsdk
        MediaManager = None
        PlaybackStatus = None
        streams_mod = None

        try:
            import winrt.windows.media.control as wmc
            import winrt.windows.storage.streams as wss
            MediaManager = wmc.GlobalSystemMediaTransportControlsSessionManager
            PlaybackStatus = wmc.GlobalSystemMediaTransportControlsSessionPlaybackStatus
            streams_mod = wss
        except ImportError:
            try:
                from winsdk.windows.media.control import (
                    GlobalSystemMediaTransportControlsSessionManager as WsdkManager,
                    GlobalSystemMediaTransportControlsSessionPlaybackStatus as WsdkStatus,
                )
                import winsdk.windows.storage.streams as wsdk_streams
                MediaManager = WsdkManager
                PlaybackStatus = WsdkStatus
                streams_mod = wsdk_streams
            except ImportError:
                self._emit_if_changed(
                    MediaData(available=False, status_text="SMTC Inactive (install winrt)")
                )
                return

        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        self._loop = loop

        async def _extract_thumbnail(props) -> bytes | None:
            if props is None or not hasattr(props, "thumbnail") or not props.thumbnail:
                return None
            if streams_mod is None:
                return None
            try:
                stream = await props.thumbnail.open_read_async()
                if stream and stream.size > 0:
                    reader = streams_mod.DataReader(stream)
                    await reader.load_async(stream.size)
                    buf = reader.read_buffer(stream.size)
                    return bytes(buf)
            except Exception:
                pass
            return None

        async def _poll_loop() -> None:
            try:
                self._manager = await MediaManager.request_async()
                self._available = True
            except Exception:
                self._emit_if_changed(MediaData(available=False, status_text="Media Unavailable"))
                return

            last_thumb_key: tuple[str, str, str] | None = None
            cached_thumb_bytes: bytes | None = None

            while not self._stop_event.is_set():
                try:
                    chosen_session = None
                    all_sessions = []
                    try:
                        all_sessions = list(self._manager.get_sessions())
                    except Exception:
                        all_sessions = []

                    # 1. Prefer an actively playing session
                    for s in all_sessions:
                        try:
                            pb = s.get_playback_info()
                            if pb and pb.playback_status == PlaybackStatus.PLAYING:
                                chosen_session = s
                                break
                        except Exception:
                            continue

                    # 2. Fall back to current session
                    if chosen_session is None:
                        try:
                            chosen_session = self._manager.get_current_session()
                        except Exception:
                            chosen_session = None

                    # 3. Fall back to first session in list
                    if chosen_session is None and all_sessions:
                        chosen_session = all_sessions[0]

                    self._active_session = chosen_session

                    if chosen_session is None:
                        last_thumb_key = None
                        cached_thumb_bytes = None
                        self._emit_if_changed(
                            MediaData(
                                available=True,
                                is_playing=False,
                                title="",
                                artist="",
                                album="",
                                app_name="",
                                status_text="No Media Playing",
                                thumbnail_bytes=None,
                                position_sec=0.0,
                                duration_sec=0.0,
                            )
                        )
                    else:
                        props = await chosen_session.try_get_media_properties_async()
                        pb = chosen_session.get_playback_info()
                        controls = pb.controls if pb else None
                        is_playing = bool(
                            pb and pb.playback_status == PlaybackStatus.PLAYING
                        )
                        title = (props.title or "").strip() if props else ""
                        artist = (props.artist or "").strip() if props else ""
                        album = (props.album_title or "").strip() if props else ""
                        app_id = str(chosen_session.source_app_user_model_id or "").split("!")[0]

                        # Scrubber timeline with real-time continuous extrapolation
                        pos_sec = 0.0
                        dur_sec = 0.0
                        try:
                            tl = chosen_session.get_timeline_properties()
                            if tl:
                                if hasattr(tl, "end_time") and tl.end_time:
                                    dur_sec = float(tl.end_time.total_seconds())
                                if hasattr(tl, "position") and tl.position:
                                    base_pos = float(tl.position.total_seconds())
                                    if is_playing and hasattr(tl, "last_updated_time") and tl.last_updated_time:
                                        now_utc = datetime.now(timezone.utc)
                                        # last_updated_time can be datetime or winrt DateTime
                                        lut = tl.last_updated_time
                                        if hasattr(lut, "tzinfo") and lut.tzinfo is None:
                                            lut = lut.replace(tzinfo=timezone.utc)
                                        elapsed = max(0.0, (now_utc - lut).total_seconds())
                                        if elapsed < 86400:
                                            pos_sec = base_pos + elapsed
                                        else:
                                            pos_sec = base_pos
                                    else:
                                        pos_sec = base_pos
                                    if dur_sec > 0:
                                        pos_sec = min(pos_sec, dur_sec)
                        except Exception:
                            pass

                        # Thumbnail caching by (title, artist, album)
                        thumb_key = (title, artist, album)
                        if thumb_key != last_thumb_key:
                            last_thumb_key = thumb_key
                            cached_thumb_bytes = await _extract_thumbnail(props)

                        self._emit_if_changed(
                            MediaData(
                                available=True,
                                is_playing=is_playing,
                                title=title or "Unknown Track",
                                artist=artist or app_id or "Unknown Artist",
                                album=album,
                                app_name=app_id,
                                can_play_pause=bool(controls and controls.is_play_pause_toggle_enabled),
                                can_next=bool(controls and controls.is_next_enabled),
                                can_previous=bool(controls and controls.is_previous_enabled),
                                status_text="Playing" if is_playing else "Paused",
                                thumbnail_bytes=cached_thumb_bytes,
                                position_sec=pos_sec,
                                duration_sec=dur_sec,
                            )
                        )
                except Exception:
                    self._emit_if_changed(
                        MediaData(available=True, is_playing=False, status_text="No Media Playing")
                    )

                await asyncio.sleep(max(0.4, self._settings.media_poll_interval_ms / 1000.0))

        try:
            loop.run_until_complete(_poll_loop())
        finally:
            loop.close()
            self._loop = None
