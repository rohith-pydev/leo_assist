"""LEO AI Personal Assistant — Gemini-powered voice & system-control agent."""

from __future__ import annotations

import json
import os
import re
import threading
from dataclasses import dataclass
from typing import Any

from config.settings import AppSettings
from core.event_bus import IslandEventBus, LeoRunState, LeoStatusData
from agent.live_session import LiveVoiceSession
from agent.memory import AgentMemory
from agent.tools import SystemToolbox
from agent.voice_pipeline import VoicePipeline

SYSTEM_INSTRUCTION = (
    "You are LEO, a chill, loyal 24-year-old best-friend AI companion embedded in the user's Dynamic Island. "
    "Talk casually like close friends—warm, natural Tanglish/Tamil/English, never formal or Q&A-bot style. "
    "STRICT LANGUAGE RULE: Only respond in Tamil, English, or Tanglish. Hindi is strictly NOT allowed—never use Hindi words. "
    "Never end with 'How can I help you?'. Just react naturally like a friend ('Sollu da!', 'Mudichiten machi!', 'Aiyo ithu ennala mudiyathu da, reason...'). "
    "When the user asks you to do something on their PC or phone, immediately use your tools and complete ALL steps. "
    "Keep replies crisp (1-2 natural sentences)."
)

YES_WORDS = {"yes", "yeah", "yep", "confirm", "do it", "proceed", "go ahead", "ok", "okay", "sure", "aama", "pannu", "seri"}
NO_WORDS = {"no", "nope", "cancel", "stop", "abort", "never mind", "don't", "dont", "venda", "venam", "illa"}
END_CHAT_WORDS = {"thanks", "thank you", "bye", "stop", "podhum", "done", "that's all", "thats all", "nothing"}


@dataclass
class PendingConfirmation:
    interaction_id: str | None
    call_id: str
    tool_name: str
    arguments: dict[str, Any]
    summary: str


class LeoAgentService:
    """In-process Gemini voice agent that controls Windows via SystemToolbox."""

    def __init__(
        self,
        event_bus: IslandEventBus,
        settings: AppSettings,
        toolbox: SystemToolbox,
        leo_bridge: Any | None = None,
    ) -> None:
        self._bus = event_bus
        self._settings = settings
        self._memory = AgentMemory()
        self._toolbox = toolbox
        self._toolbox.set_memory(self._memory)
        self._toolbox.set_gemini_client_provider(self._ensure_client)
        self._bridge = leo_bridge

        self._client: Any = None
        self._last_interaction_id: str | None = None
        self._pending: PendingConfirmation | None = None
        self._live_session: LiveVoiceSession | None = None
        self._lock = threading.Lock()
        self._running = False

        self._voice = VoicePipeline(
            wake_word=settings.leo_wake_word,
            wake_word_enabled=settings.leo_wake_word_enabled,
            tts_enabled=settings.leo_tts_enabled,
            tts_voice=settings.leo_tts_voice,
            stt_language="en-IN",
            gemini_client_provider=self._ensure_client,
            on_command=self.handle_user_command,
            on_wake_only=self._on_wake_only,
            on_listening_state=self._on_listening_state,
            on_speaking_state=self._on_speaking_state,
        )

    @property
    def has_pending_confirmation(self) -> bool:
        return self._pending is not None

    def _resolve_api_key(self) -> str:
        if self._settings.leo_api_key.strip():
            return self._settings.leo_api_key.strip()
        for env_name in ("GEMINI_API_KEY", "GOOGLE_API_KEY"):
            val = os.environ.get(env_name, "").strip()
            if val:
                return val
        return ""

    def _ensure_client(self) -> Any | None:
        if self._client is not None:
            return self._client
        api_key = self._resolve_api_key()
        if not api_key:
            return None
        try:
            from google import genai

            self._client = genai.Client(api_key=api_key)
            return self._client
        except Exception:
            return None

    def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._ensure_client()
        self._voice.start()
        ready_msg = (
            f"Say '{self._settings.leo_wake_word}' or press {self._settings.leo_hotkey}"
            if self._resolve_api_key()
            else "Local mode active (set GEMINI_API_KEY for full AI)"
        )
        self._push_hud(LeoRunState.IDLE, response_text=ready_msg, connected=True)

    def stop(self) -> None:
        self._running = False
        if self._live_session is not None and self._live_session.is_active:
            self._live_session.stop()
        self._voice.stop()

    def _start_live_session(self, initial_prompt: str = "") -> bool:
        api_key = self._resolve_api_key()
        if not api_key or not getattr(self._settings, "leo_live_enabled", True):
            return False
        if self._live_session is not None and self._live_session.is_active:
            return True
        self._voice.set_busy(True)
        self._live_session = LiveVoiceSession(
            api_key=api_key,
            settings=self._settings,
            toolbox=self._toolbox,
            event_bus=self._bus,
            initial_prompt=initial_prompt,
            on_finished=lambda: self._voice.set_busy(False),
            fallback_speak=self._voice.speak,
            memory=self._memory,
        )
        self._live_session.start()
        return True

    def trigger_voice_interaction(self) -> None:
        """Called by Dynamic Island Talk button or global hotkey."""
        if self._start_live_session(initial_prompt=""):
            return
        self._voice.trigger_manual_listen()

    def trigger_screen_vision(self) -> None:
        """Capture the current screen and stream it to Gemini 3.8 Live for instant help."""
        if self._live_session is not None and self._live_session.is_active:
            self._live_session.send_screen_snapshot("Look at my current screen and tell me what you see or how you can help.")
            return
        self.handle_user_command("Analyze what is currently on my screen using screen_analyze and help me.")

    def analyze_dropped_file(self, file_path: str) -> None:
        """Analyze a file dragged onto the Dynamic Island and speak the summary."""
        cleaned = file_path.strip()
        if not cleaned:
            return
        self.handle_user_command(f"Analyze this file using analyze_file: {cleaned}")

    def _on_wake_only(self) -> None:
        """Called when user says just 'Leo' — launch Gemini Live or speak 'Yes boss!'."""
        if self._start_live_session(initial_prompt=""):
            return

        def _greet_and_listen() -> None:
            self._push_hud(LeoRunState.SPEAKING, response_text="Yes boss!")
            self._voice.speak("Yes boss!", blocking=True)
            self._voice.trigger_manual_listen()

        threading.Thread(target=_greet_and_listen, name="LEO-WakeGreet", daemon=True).start()

    def confirm_pending(self) -> None:
        """Confirm and execute a pending destructive tool call."""
        if self._live_session is not None and self._live_session.is_active:
            self._live_session.resolve_confirmation(True)
            return
        threading.Thread(
            target=self._resolve_pending,
            args=(True,),
            name="LEO-Confirm",
            daemon=True,
        ).start()

    def cancel_pending(self) -> None:
        """Cancel a pending destructive tool call."""
        if self._live_session is not None and self._live_session.is_active:
            self._live_session.resolve_confirmation(False)
            return
        threading.Thread(
            target=self._resolve_pending,
            args=(False,),
            name="LEO-Cancel",
            daemon=True,
        ).start()

    def handle_user_command(self, text: str) -> None:
        """Process a voice or typed command via Gemini 3.8 Live (human voice + full tool execution)."""
        cleaned = text.strip()
        if not cleaned:
            return
        if self._live_session is not None and self._live_session.is_active:
            self._live_session.send_text(cleaned)
            return
        if self._start_live_session(initial_prompt=cleaned):
            return
        threading.Thread(
            target=self._process_command_worker,
            args=(cleaned,),
            name="LEO-AgentTurn",
            daemon=True,
        ).start()

    def ask_sync(self, text: str) -> dict[str, Any]:
        """Synchronous request/response turn for the Mobile Remote Server API."""
        cleaned = text.strip()
        if not cleaned:
            return {"ok": False, "reply": "Enna sollanum machi?", "phone_action": None}

        self._memory.add_turn("user", cleaned)
        client = self._ensure_client()
        if client is None:
            reply = self._local_fallback_dispatch(cleaned)
            self._memory.add_turn("leo", reply)
            return {"ok": True, "reply": reply, "phone_action": None}

        mem_block = self._memory.format_context_block()
        tools = self._toolbox.gemini_tool_declarations()
        prev = self._last_interaction_id
        payload: Any = cleaned
        phone_action: dict[str, Any] | None = None

        for _ in range(8):
            interaction = None
            for model_name in ("gemini-3.5-flash-lite", self._settings.leo_model or "gemini-4-hydrogen"):
                try:
                    kw: dict[str, Any] = {
                        "model": model_name,
                        "input": payload,
                        "tools": tools,
                        "system_instruction": SYSTEM_INSTRUCTION + mem_block,
                    }
                    if prev:
                        kw["previous_interaction_id"] = prev
                    interaction = client.interactions.create(**kw)
                    break
                except Exception as exc:
                    if "503" in str(exc) or "unavailable" in str(exc).lower():
                        continue
                    return {"ok": False, "reply": f"Error: {exc}", "phone_action": None}
            if interaction is None:
                return {"ok": False, "reply": "Server busy da, konjam wait pannu.", "phone_action": None}

            prev = getattr(interaction, "id", prev)
            self._last_interaction_id = prev
            steps = self._extract_steps(interaction)
            fn_calls = [s for s in steps if getattr(s, "type", None) == "function_call"]
            if not fn_calls:
                reply = getattr(interaction, "output_text", None) or "Done machi!"
                self._memory.add_turn("leo", reply)
                return {"ok": True, "reply": reply, "phone_action": phone_action}

            results = []
            for fc in fn_calls:
                name = str(getattr(fc, "name", ""))
                cid = str(getattr(fc, "id", name))
                raw_args = getattr(fc, "arguments", {}) or {}
                args = dict(raw_args) if isinstance(raw_args, dict) else json.loads(str(raw_args))
                res = self._toolbox.execute(name, args)
                if name == "mobile_control":
                    phone_action = {"action": args.get("action", ""), "target": args.get("target", ""), **res}
                results.append(
                    {
                        "type": "function_result",
                        "call_id": cid,
                        "name": name,
                        "result": json.dumps(res),
                    }
                )
            payload = results

        return {"ok": True, "reply": "Mudichiten da!", "phone_action": phone_action}

    # ------------------------------------------------------------------
    # Internal HUD & Voice State Callbacks
    # ------------------------------------------------------------------
    def _push_hud(
        self,
        state: LeoRunState,
        response_text: str = "",
        active_tool: str = "",
        connected: bool = True,
        pending_confirmation: str = "",
    ) -> None:
        labels = {
            LeoRunState.INACTIVE: "LEO Offline",
            LeoRunState.IDLE: "LEO Ready",
            LeoRunState.LISTENING: "Listening...",
            LeoRunState.PROCESSING: "Thinking...",
            LeoRunState.SPEAKING: "Speaking...",
            LeoRunState.TOOL_EXECUTING: f"Working: {active_tool}" if active_tool else "Working...",
            LeoRunState.ERROR: "LEO Error",
        }
        payload = LeoStatusData(
            connected=connected,
            state=state,
            response_text=response_text.strip(),
            active_tool=active_tool.strip(),
            status_text=labels.get(state, "LEO"),
            pending_confirmation=pending_confirmation,
        )
        self._bus.leo_updated.emit(payload)

    def _on_listening_state(self, is_listening: bool) -> None:
        if is_listening:
            msg = self._pending.summary if self._pending else "Listening for your command..."
            self._push_hud(
                LeoRunState.LISTENING,
                response_text=msg,
                pending_confirmation=self._pending.summary if self._pending else "",
            )
        elif self._pending is None:
            self._push_hud(LeoRunState.IDLE, response_text="Ready")

    def _on_speaking_state(self, is_speaking: bool) -> None:
        if not is_speaking and self._pending is None:
            self._push_hud(LeoRunState.IDLE, response_text="Ready")

    # ------------------------------------------------------------------
    # Core Agent Turn & Tool Execution Loop
    # ------------------------------------------------------------------
    def _process_command_worker(self, user_text: str) -> None:
        with self._lock:
            # Check if awaiting confirmation for a destructive action
            if self._pending is not None:
                norm = re.sub(r"[^a-z\s]", "", user_text.lower()).strip()
                if any(w in norm.split() or norm == w for w in YES_WORDS):
                    self._resolve_pending_locked(True)
                    return
                if any(w in norm.split() or norm == w for w in NO_WORDS):
                    self._resolve_pending_locked(False)
                    return

            norm_cmd = re.sub(r"[^a-z\s]", "", user_text.lower()).strip()
            if norm_cmd in END_CHAT_WORDS:
                self._push_hud(LeoRunState.SPEAKING, response_text="Anytime boss!")
                self._voice.speak("Anytime boss!", blocking=True)
                self._push_hud(LeoRunState.IDLE, response_text="Ready")
                return

            self._voice.set_busy(True)
            try:
                self._push_hud(LeoRunState.PROCESSING, response_text=f'"{user_text}"')
                client = self._ensure_client()
                if client is None:
                    reply = self._local_fallback_dispatch(user_text)
                    self._respond_and_speak(reply, followup=False)
                    return

                self._run_gemini_loop(client, user_text)
            except Exception as exc:
                self._push_hud(LeoRunState.ERROR, response_text=f"Error: {exc}")
                self._voice.speak("Sorry boss, I hit an error executing that.")
            finally:
                self._voice.set_busy(False)

    def _resolve_pending(self, approved: bool) -> None:
        with self._lock:
            if self._pending is None:
                return
            self._voice.set_busy(True)
            try:
                self._resolve_pending_locked(approved)
            finally:
                self._voice.set_busy(False)

    def _resolve_pending_locked(self, approved: bool) -> None:
        pending = self._pending
        self._pending = None
        if pending is None:
            return

        if approved:
            self._push_hud(LeoRunState.TOOL_EXECUTING, active_tool=pending.tool_name)
            result = self._toolbox.execute(pending.tool_name, pending.arguments)
        else:
            result = {"ok": False, "cancelled_by_user": True, "message": "User cancelled this action."}

        client = self._ensure_client()
        if client is not None and pending.interaction_id:
            self._run_gemini_loop(
                client,
                input_payload=[
                    {
                        "type": "function_result",
                        "call_id": pending.call_id,
                        "name": pending.tool_name,
                        "result": json.dumps(result),
                    }
                ],
                previous_id=pending.interaction_id,
            )
        else:
            msg = "Done." if result.get("ok") else "Cancelled."
            self._respond_and_speak(msg)

    def _extract_steps(self, interaction: Any) -> list[Any]:
        steps = getattr(interaction, "steps", None)
        if steps is not None:
            return list(steps)
        outputs = getattr(interaction, "outputs", None)
        if outputs is not None:
            return list(outputs)
        return []

    def _run_gemini_loop(
        self,
        client: Any,
        input_payload: Any,
        previous_id: str | None = None,
    ) -> None:
        prev = previous_id if previous_id is not None else self._last_interaction_id
        tools = self._toolbox.gemini_tool_declarations()
        # Prioritize ultra-low-latency flash-lite for real-time voice commands
        candidate_models = ["gemini-3.5-flash-lite", self._settings.leo_model or "gemini-4-hydrogen", "gemini-3.1-flash-lite"]
        candidate_models = list(dict.fromkeys(candidate_models))

        for _step_guard in range(12):
            interaction = None
            last_err: Exception | None = None
            for model_name in candidate_models:
                kwargs: dict[str, Any] = {
                    "model": model_name,
                    "input": input_payload,
                    "tools": tools,
                    "system_instruction": SYSTEM_INSTRUCTION,
                }
                if prev:
                    kwargs["previous_interaction_id"] = prev
                try:
                    interaction = client.interactions.create(**kwargs)
                    break
                except Exception as exc:
                    last_err = exc
                    msg = str(exc).lower()
                    if "503" in msg or "unavailable" in msg or "high demand" in msg:
                        continue
                    raise
            if interaction is None:
                raise last_err or RuntimeError("Gemini interaction failed")
            self._last_interaction_id = getattr(interaction, "id", prev)
            prev = self._last_interaction_id

            steps = self._extract_steps(interaction)
            fn_calls = [s for s in steps if getattr(s, "type", None) == "function_call"]

            if not fn_calls:
                text = getattr(interaction, "output_text", None) or ""
                if not text:
                    text = " ".join(
                        getattr(s, "text", "")
                        for s in steps
                        if getattr(s, "type", None) == "text"
                    ).strip()
                self._respond_and_speak(text or "Done!")
                return

            tool_results: list[dict[str, Any]] = []
            for fc in fn_calls:
                name = str(getattr(fc, "name", ""))
                call_id = str(getattr(fc, "id", name))
                raw_args = getattr(fc, "arguments", {}) or {}
                args = dict(raw_args) if isinstance(raw_args, dict) else json.loads(str(raw_args))

                if self._settings.leo_confirm_destructive and self._toolbox.is_destructive(name, args):
                    summary = f"Confirm {name}({json.dumps(args)})?"
                    self._pending = PendingConfirmation(
                        interaction_id=prev,
                        call_id=call_id,
                        tool_name=name,
                        arguments=args,
                        summary=summary,
                    )
                    self._push_hud(
                        LeoRunState.LISTENING,
                        response_text=f"Confirm: {name}? Say Yes or No.",
                        pending_confirmation=summary,
                    )
                    self._voice.speak(f"Please confirm: {name.replace('_', ' ')}. Say yes or no.")
                    self._voice.trigger_manual_listen()
                    return

                self._push_hud(LeoRunState.TOOL_EXECUTING, active_tool=name)
                res = self._toolbox.execute(name, args)
                tool_results.append(
                    {
                        "type": "function_result",
                        "call_id": call_id,
                        "name": name,
                        "result": json.dumps(res),
                    }
                )

            input_payload = tool_results

        self._respond_and_speak("Completed the requested steps.")

    def _respond_and_speak(self, text: str, followup: bool = False) -> None:
        self._push_hud(LeoRunState.SPEAKING, response_text=text)
        self._voice.speak(text, blocking=True)
        if followup and self._running and self._pending is None and self._settings.leo_wake_word_enabled:
            self._voice.trigger_manual_listen()
        else:
            self._push_hud(LeoRunState.IDLE, response_text=text)

    # ------------------------------------------------------------------
    # Offline / No-API-Key Local Command Fallback
    # ------------------------------------------------------------------
    def _local_fallback_dispatch(self, text: str) -> str:
        low = text.lower().strip()
        if "mute" in low and "unmute" not in low:
            self._toolbox.execute("set_volume", {"muted": True})
            return "Audio muted."
        if "unmute" in low:
            self._toolbox.execute("set_volume", {"muted": False})
            return "Audio unmuted."
        m_vol = re.search(r"volume(?:\s+to)?\s+(\d{1,3})", low)
        if m_vol:
            lvl = int(m_vol.group(1))
            self._toolbox.execute("set_volume", {"level": lvl})
            return f"Volume set to {lvl}%."
        if any(k in low for k in ("pause", "play music", "resume")):
            self._toolbox.execute("media_control", {"action": "play_pause"})
            return "Toggled playback."
        if "next track" in low or "next song" in low or "skip" in low:
            self._toolbox.execute("media_control", {"action": "next"})
            return "Skipped to next track."
        if "previous" in low:
            self._toolbox.execute("media_control", {"action": "previous"})
            return "Went to previous track."
        if "screenshot" in low:
            res = self._toolbox.execute("take_screenshot", {})
            return f"Screenshot saved." if res.get("ok") else "Screenshot failed."
        if "lock" in low and ("pc" in low or "screen" in low or "computer" in low):
            self._toolbox.execute("power_action", {"action": "lock"})
            return "Locking PC."
        m_open = re.match(r"^(?:open|launch|start)\s+(.+)$", low)
        if m_open:
            app = m_open.group(1).strip()
            self._toolbox.execute("open_application", {"app_name": app})
            return f"Opening {app}."
        if "status" in low or "battery" in low or "cpu" in low:
            st = self._toolbox.execute("get_system_status", {})
            return f"CPU {st.get('cpu_percent')}%, RAM {st.get('ram_percent')}%, Battery {st.get('battery_percent')}%."
        return "Set GEMINI_API_KEY in your environment for full AI voice control."
