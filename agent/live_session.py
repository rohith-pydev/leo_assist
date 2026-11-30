"""Real-time bidirectional Gemini 3.8 Live voice session for LEO."""

from __future__ import annotations

import asyncio
import json
import queue
import re
import threading
import time
from typing import Any, Callable

import numpy as np

from agent.tools import SystemToolbox
from agent.voice_pipeline import _debug_log, denoise_pcm, select_preferred_input_device
from config.settings import AppSettings
from core.event_bus import IslandEventBus, LeoRunState, LeoStatusData

LIVE_SYSTEM_INSTRUCTION = (
    "You are LEO, a young (24-year-old), chill, loyal best-friend AI companion embedded in the user's Dynamic Island. "
    "Talk naturally like close friends chatting—warm, casual, expressive, with light banter, NEVER formal, NEVER like a Q&A bot or customer support! "
    "Do not end every reply with 'How can I help you?' or 'What else would you like?'. Just respond like a real friend (e.g., 'Sollu machi!', 'Done da, mudichiten!', 'Haha semma!', 'Wait pannu, ippo check panren'). "
    "Adopt a natural Indian English, Tamil, and Tanglish style effortlessly. "
    "STRICT LANGUAGE RULE: Only understand and respond in Tamil, English, or Tanglish. NEVER speak, write, or switch to Hindi under any circumstances. "
    "You have persistent memory of past conversations and actions shown below—use it naturally like a friend who remembers everything. "
    "For quick 1-step actions (volume, mute, brightness, media, lock PC, system status, opening a single app, or phone call/cut/song via mobile_control), call that tool directly. "
    "For ANY multi-step UI, messaging, or developer task (like WhatsApp messaging/checking replies, VS Code running code), call `execute_pc_task(goal=...)`. "
    "After a tool finishes, casually tell your friend what happened in 1 natural sentence."
)

YES_WORDS = {"yes", "yeah", "yep", "confirm", "do it", "proceed", "ok", "okay", "sure", "aama", "pannu", "seri"}
NO_WORDS = {"no", "nope", "cancel", "stop", "abort", "venda", "venam", "illa"}
END_WORDS = {"bye", "goodbye", "thanks", "thank you", "podhum", "that's all", "thats all", "sleep"}


def _build_live_function_declarations(toolbox: SystemToolbox) -> list[Any]:
    from google.genai import types

    decls = []
    for spec in toolbox.tools.values():
        decls.append(
            types.FunctionDeclaration(
                name=spec.name,
                description=spec.description,
                parameters=spec.parameters,
            )
        )
    return decls


class LiveVoiceSession:
    """Manages a single real-time Gemini 3.8 Live WebSocket audio+tool session."""

    IN_RATE = 16000
    OUT_RATE = 24000
    BLOCK_SIZE = 1024

    def __init__(
        self,
        api_key: str,
        settings: AppSettings,
        toolbox: SystemToolbox,
        event_bus: IslandEventBus,
        initial_prompt: str = "",
        on_finished: Callable[[], None] | None = None,
        fallback_speak: Callable[[str], None] | None = None,
        memory: Any | None = None,
    ) -> None:
        self._api_key = api_key
        self._settings = settings
        self._toolbox = toolbox
        self._bus = event_bus
        self._initial_prompt = initial_prompt
        self._on_finished = on_finished
        self._fallback_speak = fallback_speak
        self._memory = memory

        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._play_queue: queue.Queue[bytes | None] = queue.Queue()
        self._is_playing = threading.Event()
        self._awaiting_model_turn = threading.Event()
        self._last_playback_end = 0.0
        self._last_activity = time.monotonic()

        self._pending_confirm: tuple[str, dict[str, Any]] | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._session: Any = None

    @property
    def is_active(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self) -> None:
        if self.is_active:
            return
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._run_thread,
            name="LEO-GeminiLive",
            daemon=True,
        )
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        try:
            self._play_queue.put_nowait(None)
        except Exception:
            pass

    def send_text(self, text: str) -> None:
        """Send a typed text command into the active Gemini Live voice session."""
        if self._loop is None or self._session is None or not text.strip():
            return
        self._last_activity = time.monotonic()
        self._awaiting_model_turn.set()
        if self._memory is not None:
            self._memory.add_turn("user", text.strip())
        asyncio.run_coroutine_threadsafe(
            self._session.send_realtime_input(text=text.strip()),
            self._loop,
        )

    def send_screen_snapshot(self, prompt: str = "Look at my current screen and help me.") -> None:
        """Capture a live JPEG screenshot and stream it into the active Gemini Live session."""
        if self._loop is None or self._session is None:
            return
        try:
            import io
            from PIL import ImageGrab
            from google.genai import types

            img = ImageGrab.grab(all_screens=False)
            img.thumbnail((1280, 720))
            buf = io.BytesIO()
            img.save(buf, format="JPEG", quality=78)
            jpeg_bytes = buf.getvalue()
            self._last_activity = time.monotonic()
            self._awaiting_model_turn.set()

            async def _send() -> None:
                await self._session.send_realtime_input(
                    video=types.Blob(data=jpeg_bytes, mime_type="image/jpeg")
                )
                await self._session.send_realtime_input(text=prompt)

            asyncio.run_coroutine_threadsafe(_send(), self._loop)
        except Exception as exc:
            _debug_log(f"Live screen snapshot error: {exc}")

    def resolve_confirmation(self, approved: bool) -> None:
        """Called from UI Yes/No buttons during a Live session."""
        pending = self._pending_confirm
        self._pending_confirm = None
        if pending is None or self._loop is None or self._session is None:
            return
        name, args = pending
        if approved:
            self._push_hud(LeoRunState.TOOL_EXECUTING, active_tool=name)
            res = self._toolbox.execute(name, args)
            msg = f"User confirmed {name}. Execution result: {json.dumps(res)}. Inform the user concisely."
        else:
            msg = f"User cancelled {name}. Acknowledge briefly."
        asyncio.run_coroutine_threadsafe(
            self._session.send_realtime_input(text=msg),
            self._loop,
        )

    def _push_hud(
        self,
        state: LeoRunState,
        response_text: str = "",
        active_tool: str = "",
        pending_confirmation: str = "",
    ) -> None:
        labels = {
            LeoRunState.IDLE: "LEO Ready",
            LeoRunState.LISTENING: "Listening...",
            LeoRunState.PROCESSING: "Thinking...",
            LeoRunState.SPEAKING: "Speaking...",
            LeoRunState.TOOL_EXECUTING: f"Working: {active_tool}" if active_tool else "Working...",
            LeoRunState.ERROR: "LEO Error",
        }
        self._bus.leo_updated.emit(
            LeoStatusData(
                connected=True,
                state=state,
                response_text=response_text.strip(),
                active_tool=active_tool.strip(),
                status_text=labels.get(state, "LEO"),
                pending_confirmation=pending_confirmation,
            )
        )

    def _run_thread(self) -> None:
        try:
            asyncio.run(self._async_main())
        except Exception as exc:
            _debug_log(f"Live session error: {exc}")
            self._push_hud(LeoRunState.ERROR, response_text=f"Live error: {exc}")
        finally:
            self._push_hud(LeoRunState.IDLE, response_text="Ready")
            if self._on_finished:
                self._on_finished()

    async def _async_main(self) -> None:
        import sounddevice as sd
        from google import genai
        from google.genai import types

        self._loop = asyncio.get_running_loop()
        client = genai.Client(api_key=self._api_key, http_options={"api_version": "v1beta"})

        gender = getattr(self._settings, "leo_voice_gender", "male").lower().strip()
        default_voice = "Leda" if gender == "female" else "Charon"
        voice_name = getattr(self._settings, "leo_live_voice", "") or default_voice
        if gender == "female" and voice_name in ("Charon", "Puck", "Orus", "Fenrir"):
            voice_name = "Leda"
        elif gender == "male" and voice_name in ("Leda", "Zephyr", "Aoede"):
            voice_name = "Charon"
        mem_block = self._memory.format_context_block() if self._memory is not None else ""
        full_instruction = LIVE_SYSTEM_INSTRUCTION + mem_block
        config = types.LiveConnectConfig(
            response_modalities=[types.Modality.AUDIO],
            speech_config=types.SpeechConfig(
                voice_config=types.VoiceConfig(
                    prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=voice_name)
                )
            ),
            input_audio_transcription=types.AudioTranscriptionConfig(),
            output_audio_transcription=types.AudioTranscriptionConfig(),
            system_instruction=types.Content(
                parts=[types.Part(text=full_instruction)]
            ),
            tools=[types.Tool(function_declarations=_build_live_function_declarations(self._toolbox))],
        )

        self._push_hud(LeoRunState.LISTENING, response_text="Live voice connected...")

        def _resample_24k(pcm_bytes: bytes, target_rate: int) -> bytes:
            if target_rate == self.OUT_RATE or len(pcm_bytes) < 4:
                return pcm_bytes
            arr = np.frombuffer(pcm_bytes, dtype=np.int16).astype(np.float32)
            out_len = max(1, int(round(len(arr) * (target_rate / float(self.OUT_RATE)))))
            src_x = np.linspace(0.0, 1.0, len(arr))
            dst_x = np.linspace(0.0, 1.0, out_len)
            resamp = np.interp(dst_x, src_x, arr)
            return np.clip(resamp, -32767.0, 32767.0).astype(np.int16).tobytes()

        def _audio_player_worker() -> None:
            try:
                out_dev = sd.default.device[1]
                out_info = sd.query_devices(out_dev) if out_dev is not None and out_dev >= 0 else {}
                out_rate = int(out_info.get("default_samplerate") or self.OUT_RATE)
                if out_rate not in (24000, 44100, 48000):
                    out_rate = self.OUT_RATE
                with sd.RawOutputStream(
                    samplerate=out_rate,
                    channels=1,
                    dtype="int16",
                    blocksize=1024,
                ) as out_stream:
                    while not self._stop_event.is_set():
                        try:
                            chunk = self._play_queue.get(timeout=0.15)
                        except queue.Empty:
                            if self._is_playing.is_set():
                                self._is_playing.clear()
                                self._last_playback_end = time.monotonic()
                            continue
                        if chunk is None or self._stop_event.is_set():
                            break
                        self._is_playing.set()
                        out_stream.write(_resample_24k(chunk, out_rate))
            except Exception as exc:
                _debug_log(f"Live player error: {exc}")
                self._is_playing.clear()

        player_thread = threading.Thread(target=_audio_player_worker, name="LEO-LivePlayer", daemon=True)
        player_thread.start()

        async with client.aio.live.connect(model="gemini-3.8-live", config=config) as session:
            self._session = session
            self._last_activity = time.monotonic()
            _debug_log(f"Live session connected (initial_prompt={self._initial_prompt!r})")

            self._awaiting_model_turn.set()
            if self._initial_prompt:
                if self._memory is not None:
                    self._memory.add_turn("user", self._initial_prompt)
                await session.send_realtime_input(text=self._initial_prompt)
            else:
                await session.send_realtime_input(text="Leo")

            async def _mic_sender() -> None:
                in_dev = select_preferred_input_device(
                    refresh=False,
                    prefer_bluetooth=getattr(self._settings, "leo_prefer_bluetooth_mic", False),
                )
                with sd.InputStream(
                    samplerate=self.IN_RATE,
                    channels=1,
                    dtype="int16",
                    blocksize=self.BLOCK_SIZE,
                    device=in_dev,
                ) as in_stream:
                    while not self._stop_event.is_set():
                        data, _ = await asyncio.to_thread(in_stream.read, self.BLOCK_SIZE)
                        if self._stop_event.is_set():
                            break
                        # Echo & barge-in guard: mute mic while waiting for reply or playing audio
                        if (
                            self._awaiting_model_turn.is_set()
                            or self._is_playing.is_set()
                            or (time.monotonic() - self._last_playback_end) < 0.25
                        ):
                            continue
                        clean_mono = denoise_pcm(data[:, 0], sample_rate=self.IN_RATE)
                        mono_bytes = clean_mono.tobytes()
                        await session.send_realtime_input(
                            audio=types.Blob(data=mono_bytes, mime_type="audio/pcm;rate=16000")
                        )
                        # Check idle timeout (25s of silence)
                        if (time.monotonic() - self._last_activity) > 25.0:
                            self._stop_event.set()
                            break

            async def _receiver() -> None:
                transcript_buf = ""
                spoke_audio_this_turn = False
                while not self._stop_event.is_set():
                    async for resp in session.receive():
                        if self._stop_event.is_set():
                            break
                        self._last_activity = time.monotonic()

                        sc = getattr(resp, "server_content", None)
                        if sc:
                            if getattr(sc, "interrupted", False):
                                while not self._play_queue.empty():
                                    try:
                                        self._play_queue.get_nowait()
                                    except queue.Empty:
                                        break
                                self._is_playing.clear()
                                self._awaiting_model_turn.clear()
                                self._push_hud(LeoRunState.LISTENING, response_text="Listening...")

                            if getattr(sc, "model_turn", None):
                                for part in sc.model_turn.parts:
                                    inline = getattr(part, "inline_data", None)
                                    if inline and getattr(inline, "data", None):
                                        spoke_audio_this_turn = True
                                        self._play_queue.put(inline.data)
                                        self._push_hud(LeoRunState.SPEAKING, response_text=transcript_buf or "Speaking...")

                            in_tr = getattr(sc, "input_transcription", None)
                            if in_tr and getattr(in_tr, "text", None):
                                user_said = in_tr.text.strip()
                                if user_said:
                                    _debug_log(f"Live heard: {user_said!r}")
                                    if self._memory is not None:
                                        self._memory.add_turn("user", user_said)
                                    norm = re.sub(r"[^a-z\s]", "", user_said.lower()).strip()
                                    if self._pending_confirm is not None:
                                        if any(w in norm.split() or norm == w for w in YES_WORDS):
                                            self.resolve_confirmation(True)
                                        elif any(w in norm.split() or norm == w for w in NO_WORDS):
                                            self.resolve_confirmation(False)
                                    elif any(w == norm for w in END_WORDS):
                                        self._stop_event.set()
                                        break

                            out_tr = getattr(sc, "output_transcription", None)
                            if out_tr and getattr(out_tr, "text", None):
                                transcript_buf = (transcript_buf + " " + out_tr.text).strip()[-90:]
                                self._push_hud(LeoRunState.SPEAKING, response_text=transcript_buf)

                            if getattr(sc, "turn_complete", False):
                                self._awaiting_model_turn.clear()
                                if transcript_buf and self._memory is not None:
                                    self._memory.add_turn("leo", transcript_buf)
                                if not spoke_audio_this_turn and transcript_buf and self._fallback_speak:
                                    self._fallback_speak(transcript_buf)
                                spoke_audio_this_turn = False
                                transcript_buf = ""
                                if not self._pending_confirm:
                                    self._push_hud(LeoRunState.LISTENING, response_text="Listening...")
                                break

                        tc = getattr(resp, "tool_call", None)
                        if tc and getattr(tc, "function_calls", None):
                            self._awaiting_model_turn.set()
                            fn_responses = []
                            for fc in tc.function_calls:
                                name = str(getattr(fc, "name", ""))
                                fc_id = str(getattr(fc, "id", name))
                                args = dict(getattr(fc, "args", {}) or {})
                                _debug_log(f"Live tool call: {name}({args})")

                                if self._settings.leo_confirm_destructive and self._toolbox.is_destructive(name, args):
                                    summary = f"Confirm {name}({json.dumps(args)})?"
                                    self._pending_confirm = (name, args)
                                    self._push_hud(
                                        LeoRunState.LISTENING,
                                        response_text=f"Confirm: {name}?",
                                        pending_confirmation=summary,
                                    )
                                    fn_responses.append(
                                        types.FunctionResponse(
                                            id=fc_id,
                                            name=name,
                                            response={
                                                "ok": False,
                                                "requires_confirmation": True,
                                                "message": f"Ask the user to confirm '{name}' by saying Yes or No.",
                                            },
                                        )
                                    )
                                    continue

                                self._push_hud(LeoRunState.TOOL_EXECUTING, active_tool=name)
                                res = await asyncio.to_thread(self._toolbox.execute, name, args)
                                _debug_log(f"Live tool result: {name} -> {res}")
                                fn_responses.append(
                                    types.FunctionResponse(id=fc_id, name=name, response=res)
                                )

                            if fn_responses:
                                await session.send_tool_response(function_responses=fn_responses)

            await asyncio.gather(_mic_sender(), _receiver())

        self._session = None
        self._stop_event.set()
        self._play_queue.put(None)
