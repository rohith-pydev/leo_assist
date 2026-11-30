"""Real-time synchronized lyrics service with LRCLIB API integration."""

from __future__ import annotations

import json
import re
import threading
import urllib.parse
import urllib.request
from typing import Any

from core.event_bus import IslandEventBus, LyricsData, MediaData

LRC_LINE_REGEX = re.compile(r"\[(\d+):(\d+(?:\.\d+)?)\](.*)")

RECORD_LABELS = {
    "sony music", "divo", "t-series", "think music", "zee music",
    "saregama", "aditya music", "tips", "speed records", "yrf",
    "muzik247", "lahari", "vevo", "official", "records", "music south",
    "audio", "channel", "entertainment", "south",
}

BUZZWORDS = re.compile(
    r"\b(lyrical|lyric video|official video|official music video|full video|music video|"
    r"full song|video song|audio song|video|audio|remix|4k|hd|teaser|trailer|promo|"
    r"from|ost|soundtrack|visualizer|ft\.|feat\.)\b",
    re.IGNORECASE,
)


def parse_lrc(lrc_text: str) -> list[tuple[float, str]]:
    """Parse standard .lrc format into sorted list of (timestamp_sec, text)."""
    lines: list[tuple[float, str]] = []
    for raw in lrc_text.splitlines():
        match = LRC_LINE_REGEX.match(raw.strip())
        if match:
            mins = float(match.group(1))
            secs = float(match.group(2))
            text = match.group(3).strip()
            if text:
                lines.append((mins * 60.0 + secs, text))
    lines.sort(key=lambda x: x[0])
    return lines


class LyricsService:
    """Fetches and streams live synchronized lyrics line-by-line based on track position."""

    def __init__(self, event_bus: IslandEventBus) -> None:
        self._bus = event_bus
        self._cache: dict[str, list[tuple[float, str]]] = {}
        self._current_key: str = ""
        self._current_lines: list[tuple[float, str]] = []
        self._last_line_idx: int = -2
        self._is_fetching: bool = False
        self._lock = threading.Lock()

        # Connect to media updates
        self._bus.media_updated.connect(self._on_media_update)

    def _extract_search_candidates(self, raw_title: str, raw_artist: str) -> list[str]:
        """Generate high-probability query candidates for LRCLIB search."""
        # 1. Clean bracketed info
        t = re.sub(r"[\(\[\{].*?[\)\]\}]", "", raw_title)
        # 2. Extract leading track name before separators
        parts = [p.strip() for p in re.split(r"[-–|•:]", t) if p.strip()]
        lead_title = parts[0] if parts else raw_title.strip()
        lead_title = BUZZWORDS.sub("", lead_title).strip()

        # 3. Filter label names from artist
        artist_clean = raw_artist.strip()
        if any(lbl in artist_clean.lower() for lbl in RECORD_LABELS):
            artist_clean = ""

        candidates: list[str] = []
        if lead_title and artist_clean:
            candidates.append(f"{lead_title} {artist_clean}".strip())
        if lead_title:
            candidates.append(lead_title)
        if len(parts) > 1 and parts[1]:
            second_part = BUZZWORDS.sub("", parts[1]).strip()
            if second_part and len(second_part) > 3:
                candidates.append(f"{lead_title} {second_part}")
        if raw_title and raw_title not in candidates:
            simple_raw = re.sub(r"[\(\[\{].*?[\)\]\}]", "", raw_title).strip()
            candidates.append(simple_raw)

        return list(dict.fromkeys(candidates))

    def _fetch_lyrics_async(self, key: str, title: str, artist: str) -> None:
        def _worker() -> None:
            candidates = self._extract_search_candidates(title, artist)
            parsed: list[tuple[float, str]] = []

            for query in candidates[:3]:
                url = f"https://lrclib.net/api/search?q={urllib.parse.quote(query)}"
                req = urllib.request.Request(
                    url, headers={"User-Agent": "WindowsDynamicIsland/1.0"}
                )
                try:
                    with urllib.request.urlopen(req, timeout=3.0) as resp:
                        if resp.status == 200:
                            items = json.loads(resp.read().decode("utf-8"))
                            for item in items:
                                synced = item.get("syncedLyrics")
                                if synced:
                                    parsed = parse_lrc(synced)
                                    if parsed:
                                        break
                except Exception:
                    pass

                if parsed:
                    break

            with self._lock:
                self._cache[key] = parsed
                if self._current_key == key:
                    self._current_lines = parsed
                    self._last_line_idx = -2
                self._is_fetching = False

        self._is_fetching = True
        threading.Thread(target=_worker, daemon=True).start()

    def _on_media_update(self, data: MediaData) -> None:
        if not data.available or not data.title:
            if self._current_key:
                self._current_key = ""
                self._current_lines = []
                self._last_line_idx = -2
                self._bus.lyrics_updated.emit(LyricsData())
            return

        key = f"{data.title}::{data.artist}"
        if key != self._current_key:
            self._current_key = key
            with self._lock:
                if key in self._cache:
                    self._current_lines = self._cache[key]
                    self._last_line_idx = -2
                else:
                    self._current_lines = []
                    self._last_line_idx = -2
                    if not self._is_fetching:
                        self._fetch_lyrics_async(key, data.title, data.artist)

        # Match current line by position
        if not self._current_lines:
            return

        pos = data.position_sec
        # Find highest line where timestamp <= pos
        idx = -1
        for i, (t, _) in enumerate(self._current_lines):
            if t <= pos + 0.25:
                idx = i
            else:
                break

        if idx != self._last_line_idx:
            self._last_line_idx = idx
            cur_text = (
                self._current_lines[idx][1]
                if 0 <= idx < len(self._current_lines)
                else "♪ Music Intro"
            )
            next_text = (
                self._current_lines[idx + 1][1]
                if 0 <= idx + 1 < len(self._current_lines)
                else ""
            )
            self._bus.lyrics_updated.emit(
                LyricsData(
                    track_key=key,
                    current_line=cur_text,
                    next_line=next_text,
                    has_lyrics=bool(self._current_lines),
                )
            )
