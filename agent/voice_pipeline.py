"""Voice capture, energy-based VAD, wake-word detection, and TTS for LEO."""

from __future__ import annotations

import asyncio
import collections
import ctypes
import hashlib
import io
import os
import queue
import re
import tempfile
import threading
import time
import wave
from pathlib import Path
from typing import Callable

import numpy as np


def _debug_log(msg: str) -> None:
    try:
        log_path = Path.home() / "dynamic_island_debug.log"
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(f"[VOICE] {msg}\n")
    except Exception:
        pass


def select_preferred_input_device(refresh: bool = False, prefer_bluetooth: bool = False) -> int | None:
    """Return Bluetooth/Headset mic if prefer_bluetooth=True, else Windows default mic (keeps BT earbuds in HD Stereo)."""
    if not prefer_bluetooth:
        return None
    try:
        import sounddevice as sd

        devices = sd.query_devices()
        keywords = ("headset", "buds", "airbass", "airpods", "earbuds", "bluetooth", "hands-free")
        # Prefer MME (hostapi == 0) headset input first for broad 16kHz compatibility
        for idx, dev in enumerate(devices):
            if dev.get("max_input_channels", 0) > 0 and dev.get("hostapi", 0) == 0:
                name = str(dev.get("name", "")).lower()
                if any(k in name for k in keywords):
                    return idx
        for idx, dev in enumerate(devices):
            if dev.get("max_input_channels", 0) > 0:
                name = str(dev.get("name", "")).lower()
                if any(k in name for k in keywords):
                    return idx
    except Exception:
        pass
    return None


def denoise_pcm(
    pcm: np.ndarray,
    noise_spectrum: np.ndarray | None = None,
    sample_rate: int = 16000,
) -> np.ndarray:
    """Software ANC: high-pass rumble removal + FFT spectral noise gating."""
    if len(pcm) < 256:
        return pcm
    x = pcm.astype(np.float32)
    # 1. Remove DC offset
    x = x - np.mean(x)

    # 2. FFT spectral gating + voice-band shaping (90 Hz .. 7200 Hz)
    spec = np.fft.rfft(x)
    freqs = np.fft.rfftfreq(len(x), d=1.0 / sample_rate)
    mag = np.abs(spec)
    phase = np.angle(spec)

    # Attenuate sub-bass hum (< 90 Hz) and harsh ultrasonic hiss (> 7200 Hz)
    band_mask = np.ones_like(freqs, dtype=np.float32)
    band_mask[freqs < 90.0] = 0.08
    band_mask[freqs > 7200.0] = 0.15

    if noise_spectrum is not None and len(noise_spectrum) > 4:
        # Interpolate noise profile to match utterance FFT length
        src_x = np.linspace(0.0, 1.0, len(noise_spectrum))
        dst_x = np.linspace(0.0, 1.0, len(mag))
        scaled_noise = np.interp(dst_x, src_x, noise_spectrum) * np.sqrt(len(x) / (len(noise_spectrum) * 2.0))
        # Smooth Wiener-style spectral gain
        snr_ratio = mag / (scaled_noise * 1.45 + 1e-6)
        gain = np.clip((snr_ratio - 0.85) / (snr_ratio + 0.35), 0.12, 1.0)
    else:
        # Fallback: estimate noise floor from quietest 25% of frequency bins
        floor_mag = float(np.percentile(mag[(freqs >= 120.0) & (freqs <= 6500.0)], 25)) if np.any(freqs >= 120.0) else 0.0
        gain = np.clip((mag - floor_mag * 1.35) / (mag + 1e-6), 0.15, 1.0)

    cleaned_spec = mag * gain * band_mask * np.exp(1j * phase)
    cleaned = np.fft.irfft(cleaned_spec, n=len(x))

    # 3. RMS-targeted Automatic Gain Control (AGC) + soft limiter (up to +20 dB boost)
    abs_c = np.abs(cleaned)
    active_level = float(np.percentile(abs_c, 92))
    if active_level > 60.0:
        gain = min(10.0, 14000.0 / active_level)
        cleaned = cleaned * gain
        # Smooth tanh soft-limiter prevents clipping distortion on loud peaks
        cleaned = 28000.0 * np.tanh(cleaned / 28000.0)

    return np.clip(cleaned, -32767.0, 32767.0).astype(np.int16)


def _pcm_to_wav_bytes(pcm: np.ndarray, sample_rate: int = 16000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm.astype(np.int16).tobytes())
    return buf.getvalue()


class VoicePipeline:
    """Manages microphone VAD, wake-word listening, command capture, and TTS."""

    SAMPLE_RATE = 16000
    BLOCK_SIZE = 1024  # ~64 ms per frame

    def __init__(
        self,
        wake_word: str = "leo",
        wake_word_enabled: bool = True,
        tts_enabled: bool = True,
        tts_voice: str = "en-IN-PrabhatNeural",
        stt_language: str = "en-IN",
        gemini_client_provider: Callable[[], Any | None] | None = None,
        on_command: Callable[[str], None] | None = None,
        on_wake_only: Callable[[], None] | None = None,
        on_listening_state: Callable[[bool], None] | None = None,
        on_speaking_state: Callable[[bool], None] | None = None,
    ) -> None:
        self._wake_word = wake_word.lower().strip()
        self._wake_word_enabled = wake_word_enabled
        self._tts_enabled = tts_enabled
        self._tts_voice = tts_voice or "en-IN-PrabhatNeural"
        self._stt_language = stt_language
        self._gemini_client_provider = gemini_client_provider
        self._on_command = on_command
        self._on_wake_only = on_wake_only
        self._on_listening_state = on_listening_state
        self._on_speaking_state = on_speaking_state
        self._tts_cache_dir = Path(tempfile.gettempdir()) / "leo_tts_cache"
        self._tts_cache_dir.mkdir(parents=True, exist_ok=True)
        self._mci_alias = f"leo_tts_{os.getpid()}"
        self._noise_spectrum: np.ndarray | None = None

        self._stop_event = threading.Event()
        self._manual_listen_event = threading.Event()
        self._busy_event = threading.Event()  # paused while agent is processing
        self._speaking_event = threading.Event()  # paused while TTS is speaking to prevent echo
        self._listen_thread: threading.Thread | None = None

        self._tts_queue: queue.Queue[str | None] = queue.Queue()
        self._tts_thread: threading.Thread | None = None
        self._tts_engine = None
        self._stt_queue: queue.Queue[tuple[np.ndarray, bool] | None] = queue.Queue(maxsize=4)
        self._stt_thread: threading.Thread | None = None

    def set_busy(self, busy: bool) -> None:
        if busy:
            self._busy_event.set()
        else:
            self._busy_event.clear()

    def trigger_manual_listen(self) -> None:
        """Interrupt any TTS and immediately listen for a direct command."""
        self.stop_speaking()
        self._manual_listen_event.set()

    def start(self) -> None:
        self._stop_event.clear()
        if self._tts_enabled and (self._tts_thread is None or not self._tts_thread.is_alive()):
            self._tts_thread = threading.Thread(
                target=self._tts_loop,
                name="LEO-TTS",
                daemon=True,
            )
            self._tts_thread.start()

        if self._stt_thread is None or not self._stt_thread.is_alive():
            self._stt_thread = threading.Thread(
                target=self._stt_loop,
                name="LEO-STT",
                daemon=True,
            )
            self._stt_thread.start()

        if self._listen_thread is None or not self._listen_thread.is_alive():
            self._listen_thread = threading.Thread(
                target=self._listen_loop,
                name="LEO-VoiceListener",
                daemon=True,
            )
            self._listen_thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        self._manual_listen_event.set()
        self._tts_queue.put(None)
        try:
            self._stt_queue.put_nowait(None)
        except queue.Full:
            pass
        if self._listen_thread is not None and self._listen_thread.is_alive():
            self._listen_thread.join(timeout=1.5)
        if self._stt_thread is not None and self._stt_thread.is_alive():
            self._stt_thread.join(timeout=1.0)
        if self._tts_thread is not None and self._tts_thread.is_alive():
            self._tts_thread.join(timeout=1.0)

    def speak(self, text: str, blocking: bool = False) -> None:
        if not self._tts_enabled or not text.strip():
            return
        # Strip markdown symbols for cleaner speech
        clean = re.sub(r"[*_`#•✦✔✘]+", " ", text).strip()
        if not clean:
            return
        if blocking:
            done_evt = threading.Event()
            self._tts_queue.put((clean, done_evt))  # type: ignore[arg-type]
            done_evt.wait(timeout=12.0)
        else:
            self._tts_queue.put((clean, None))  # type: ignore[arg-type]

    def stop_speaking(self) -> None:
        while not self._tts_queue.empty():
            try:
                self._tts_queue.get_nowait()
            except queue.Empty:
                break
        try:
            ctypes.windll.winmm.mciSendStringW(f"stop {self._mci_alias}", None, 0, 0)
            ctypes.windll.winmm.mciSendStringW(f"close {self._mci_alias}", None, 0, 0)
        except Exception:
            pass
        if self._tts_engine is not None:
            try:
                self._tts_engine.stop()
            except Exception:
                pass

    def _synthesize_neural_mp3(self, text: str, cache: bool = False) -> str | None:
        try:
            import edge_tts

            if cache:
                key = hashlib.md5(f"{self._tts_voice}:{text}".encode("utf-8")).hexdigest()[:16]
                out_path = self._tts_cache_dir / f"{key}.mp3"
                if out_path.exists() and out_path.stat().st_size > 256:
                    return str(out_path)
            else:
                out_path = self._tts_cache_dir / f"live_{int(time.time() * 1000)}.mp3"

            async def _save() -> None:
                comm = edge_tts.Communicate(text, self._tts_voice, rate="+8%")
                await comm.save(str(out_path))

            asyncio.run(_save())
            if out_path.exists() and out_path.stat().st_size > 0:
                return str(out_path)
        except Exception as exc:
            _debug_log(f"edge-tts fallback: {exc}")
        return None

    def _play_mp3_blocking(self, mp3_path: str) -> bool:
        try:
            mci = ctypes.windll.winmm.mciSendStringW
            mci(f"close {self._mci_alias}", None, 0, 0)
            rc = mci(f'open "{mp3_path}" type mpegvideo alias {self._mci_alias}', None, 0, 0)
            if rc != 0:
                return False
            rc = mci(f"play {self._mci_alias} wait", None, 0, 0)
            mci(f"close {self._mci_alias}", None, 0, 0)
            return rc == 0
        except Exception as exc:
            _debug_log(f"MCI playback error: {exc}")
            return False

    def _tts_loop(self) -> None:
        # Pre-cache instant wake & status phrases in background
        for phrase in ("Yes boss!", "Leo is ready.", "Anytime boss!"):
            if self._stop_event.is_set():
                return
            self._synthesize_neural_mp3(phrase, cache=True)

        # Lazy-init offline pyttsx3 fallback
        try:
            import pyttsx3
            engine = pyttsx3.init()
            engine.setProperty("rate", 185)
            self._tts_engine = engine
        except Exception:
            self._tts_engine = None

        while not self._stop_event.is_set():
            try:
                item = self._tts_queue.get(timeout=0.3)
            except queue.Empty:
                continue
            if item is None or self._stop_event.is_set():
                break
            text, done_evt = item if isinstance(item, tuple) else (item, None)
            try:
                self._speaking_event.set()
                if self._on_speaking_state:
                    self._on_speaking_state(True)
                _debug_log(f"TTS ({self._tts_voice}): {text!r}")

                is_cached_phrase = text in ("Yes boss!", "Leo is ready.", "Anytime boss!")
                mp3_path = self._synthesize_neural_mp3(text, cache=is_cached_phrase)
                played = bool(mp3_path and self._play_mp3_blocking(mp3_path))
                if mp3_path and not is_cached_phrase:
                    try:
                        os.remove(mp3_path)
                    except OSError:
                        pass

                if not played and self._tts_engine is not None:
                    self._tts_engine.say(text)
                    self._tts_engine.runAndWait()
                time.sleep(0.18)  # let room echo settle before re-opening mic
            except Exception as exc:
                _debug_log(f"TTS error: {exc}")
            finally:
                self._speaking_event.clear()
                if done_evt is not None:
                    done_evt.set()
                if self._on_speaking_state:
                    self._on_speaking_state(False)

    def _record_utterance(
        self,
        max_duration_s: float = 8.0,
        silence_duration_s: float = 0.9,
        wait_for_speech_s: float = 5.0,
    ) -> np.ndarray | None:
        """Capture a single spoken utterance using sounddevice + adaptive RMS VAD."""
        try:
            import sounddevice as sd
        except Exception:
            time.sleep(0.5)
            return None

        frames: list[np.ndarray] = []
        speech_started = False
        silence_blocks = 0
        blocks_per_sec = self.SAMPLE_RATE / self.BLOCK_SIZE
        max_blocks = int(max_duration_s * blocks_per_sec)
        max_wait_blocks = int(wait_for_speech_s * blocks_per_sec)
        max_silence_blocks = max(3, int(silence_duration_s * blocks_per_sec))
        calib_samples: list[float] = []
        speech_threshold = 350.0
        silence_threshold = 240.0

        try:
            with sd.InputStream(
                samplerate=self.SAMPLE_RATE,
                channels=1,
                dtype="int16",
                blocksize=self.BLOCK_SIZE,
            ) as stream:
                for idx in range(max_blocks):
                    if self._stop_event.is_set():
                        return None
                    data, _overflowed = stream.read(self.BLOCK_SIZE)
                    mono = data[:, 0].copy()
                    rms = float(np.sqrt(np.mean(mono.astype(np.float32) ** 2)))

                    # Calibrate ambient noise floor on first 3 blocks (~190ms)
                    if idx < 3:
                        calib_samples.append(rms)
                        if idx == 2:
                            floor = float(np.median(calib_samples))
                            speech_threshold = max(180.0, floor * 1.75 + 60.0)
                            silence_threshold = max(120.0, floor * 1.30 + 30.0)
                        continue

                    if not speech_started:
                        if rms >= speech_threshold:
                            speech_started = True
                            frames.append(mono)
                            silence_blocks = 0
                        elif idx >= max_wait_blocks:
                            return None
                    else:
                        frames.append(mono)
                        if rms < silence_threshold:
                            silence_blocks += 1
                            if silence_blocks >= max_silence_blocks:
                                break
                        else:
                            silence_blocks = 0
        except Exception:
            time.sleep(0.5)
            return None

        if not frames or len(frames) < 3:
            return None
        return np.concatenate(frames)

    def _transcribe_alternatives(self, pcm: np.ndarray) -> list[str]:
        """Transcribe 16kHz mono int16 PCM audio (with software ANC) and return top candidates."""
        clean_pcm = denoise_pcm(pcm, self._noise_spectrum, self.SAMPLE_RATE)
        wav_bytes = _pcm_to_wav_bytes(clean_pcm, self.SAMPLE_RATE)
        try:
            import speech_recognition as sr

            recognizer = sr.Recognizer()
            with sr.AudioFile(io.BytesIO(wav_bytes)) as source:
                audio = recognizer.record(source)
            raw = recognizer.recognize_google(audio, language=self._stt_language, show_all=True)
            if isinstance(raw, dict) and raw.get("alternative"):
                return [
                    str(item.get("transcript", "")).strip()
                    for item in raw["alternative"]
                    if item.get("transcript")
                ]
        except Exception as exc:
            _debug_log(f"STT error: {exc}")

        # Gemini Flash-Lite audio fallback for short wake words like "Leo"
        if self._gemini_client_provider is not None and len(pcm) >= 6400:
            try:
                client = self._gemini_client_provider()
                if client is not None:
                    from google.genai import types

                    resp = client.models.generate_content(
                        model="gemini-3.5-flash-lite",
                        contents=[
                            types.Part.from_bytes(data=wav_bytes, mime_type="audio/wav"),
                            "Listen carefully to this short mic clip. If the speaker says the name 'Leo' (even slightly clipped or accented), reply ONLY: leo. Otherwise transcribe the exact English/Tanglish words, or reply EMPTY if pure noise/silence.",
                        ],
                    )
                    txt = (getattr(resp, "text", "") or "").strip()
                    if txt and txt.upper() != "EMPTY" and "<noise>" not in txt.lower():
                        return [txt]
            except Exception as exc:
                _debug_log(f"Gemini STT fallback error: {exc}")
        return []

    def _transcribe(self, pcm: np.ndarray) -> str:
        alts = self._transcribe_alternatives(pcm)
        return alts[0] if alts else ""

    def _play_wake_chime(self) -> None:
        try:
            import winsound
            winsound.Beep(880, 85)
        except Exception:
            pass

    def _stt_loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                item = self._stt_queue.get(timeout=0.3)
            except queue.Empty:
                continue
            if item is None or self._stop_event.is_set():
                break
            pcm, was_manual = item
            alts = self._transcribe_alternatives(pcm)
            if alts:
                _debug_log(f"Heard: {alts[:3]!r} (manual={was_manual})")
            if not alts:
                continue

            if was_manual:
                if self._on_command:
                    self._on_command(alts[0])
            else:
                for cand in alts:
                    woke, cmd = self._extract_wake_command(cand)
                    if woke:
                        self._play_wake_chime()
                        if cmd:
                            if self._on_command:
                                self._on_command(cmd)
                        elif self._on_wake_only:
                            self._on_wake_only()
                        else:
                            self._manual_listen_event.set()
                        break

    def _extract_wake_command(self, transcript: str) -> tuple[bool, str]:
        """Return (wake_detected, remaining_command)."""
        lower = transcript.lower().strip()
        variants = [
            self._wake_word,
            "hey leo",
            "ok leo",
            "okay leo",
            "hi leo",
            "hello leo",
            "leo",
            "lio",
            "lelo",
            "helio",
        ]
        # Deduplicate while preserving longest-first order
        seen: set[str] = set()
        ordered = []
        for v in sorted([v for v in variants if v], key=len, reverse=True):
            if v not in seen:
                seen.add(v)
                ordered.append(v)

        for v in ordered:
            pattern = rf"^(?:.*\b)?{re.escape(v)}\b[\s,.:!?]*(.*)$"
            if re.match(pattern, lower):
                idx = lower.find(v)
                after = transcript[idx + len(v):].lstrip(" ,.:!?")
                return True, after
        return False, ""

    def _listen_loop(self) -> None:
        try:
            import sounddevice as sd
        except Exception as exc:
            _debug_log(f"sounddevice import failed: {exc}")
            return

        blocks_per_sec = self.SAMPLE_RATE / self.BLOCK_SIZE
        max_utterance_blocks = int(8.0 * blocks_per_sec)
        max_silence_blocks = max(4, int(0.60 * blocks_per_sec))
        preroll: collections.deque[np.ndarray] = collections.deque(maxlen=8)

        noise_floor = 350.0
        speech_started = False
        frames: list[np.ndarray] = []
        silence_blocks = 0
        manual_active = False
        manual_wait_blocks = 0
        max_manual_wait = int(6.0 * blocks_per_sec)

        while not self._stop_event.is_set():
            try:
                in_dev = select_preferred_input_device(refresh=True)
                dev_count = ctypes.windll.winmm.waveInGetNumDevs() if os.name == "nt" else 0
                block_counter = 0
                with sd.InputStream(
                    samplerate=self.SAMPLE_RATE,
                    channels=1,
                    dtype="int16",
                    blocksize=self.BLOCK_SIZE,
                    device=in_dev,
                ) as stream:
                    _debug_log(f"Continuous InputStream opened (device={in_dev})")
                    # Brief initial noise-floor calibration (5 blocks ~ 320ms)
                    init_rms: list[float] = []
                    init_blocks: list[np.ndarray] = []
                    for _ in range(5):
                        if self._stop_event.is_set():
                            return
                        d, _ = stream.read(self.BLOCK_SIZE)
                        m = d[:, 0].copy()
                        preroll.append(m)
                        init_blocks.append(m)
                        init_rms.append(float(np.sqrt(np.mean(m.astype(np.float32) ** 2))))
                    if init_rms:
                        noise_floor = float(np.median(init_rms))
                        self._noise_spectrum = np.abs(np.fft.rfft(np.concatenate(init_blocks).astype(np.float32)))

                    while not self._stop_event.is_set():
                        block_counter += 1
                        # Hot-plug check every ~5 seconds when idle
                        if not speech_started and not manual_active and block_counter % 80 == 0 and os.name == "nt":
                            if ctypes.windll.winmm.waveInGetNumDevs() != dev_count:
                                _debug_log("Audio input devices changed — reconnecting stream")
                                break

                        if self._manual_listen_event.is_set():
                            self._manual_listen_event.clear()
                            manual_active = True
                            manual_wait_blocks = 0
                            speech_started = False
                            frames = []
                            silence_blocks = 0
                            if self._on_listening_state:
                                self._on_listening_state(True)

                        d, _ = stream.read(self.BLOCK_SIZE)
                        mono = d[:, 0].copy()

                        if (self._busy_event.is_set() or self._speaking_event.is_set()) and not manual_active:
                            preroll.append(mono)
                            continue

                        if not self._wake_word_enabled and not manual_active:
                            preroll.append(mono)
                            continue

                        rms = float(np.sqrt(np.mean(mono.astype(np.float32) ** 2)))
                        speech_thresh = max(85.0, noise_floor * 1.50 + 30.0)
                        silence_thresh = max(60.0, noise_floor * 1.20 + 18.0)

                        if not speech_started:
                            preroll.append(mono)
                            if rms >= speech_thresh:
                                speech_started = True
                                frames = list(preroll)
                                silence_blocks = 0
                            else:
                                # Slowly adapt noise floor only during quiet frames
                                noise_floor = noise_floor * 0.96 + rms * 0.04
                                if manual_active:
                                    manual_wait_blocks += 1
                                    if manual_wait_blocks >= max_manual_wait:
                                        manual_active = False
                                        if self._on_listening_state:
                                            self._on_listening_state(False)
                        else:
                            frames.append(mono)
                            if rms < silence_thresh:
                                silence_blocks += 1
                            else:
                                silence_blocks = 0

                            if silence_blocks >= max_silence_blocks or len(frames) >= max_utterance_blocks:
                                was_manual = manual_active
                                min_blocks = 5 if was_manual else 6
                                if len(frames) >= min_blocks:
                                    pcm = np.concatenate(frames)
                                    try:
                                        self._stt_queue.put_nowait((pcm, was_manual))
                                    except queue.Full:
                                        pass
                                manual_active = False
                                speech_started = False
                                frames = []
                                silence_blocks = 0

                                if was_manual and self._on_listening_state:
                                    self._on_listening_state(False)
            except Exception as exc:
                _debug_log(f"InputStream error: {exc}")
                time.sleep(0.5)
