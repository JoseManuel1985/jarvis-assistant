"""Orquestador principal de J.A.R.V.I.S.: coordina voz, cerebro, plugins, memoria y HUD."""

from __future__ import annotations

import asyncio
import logging
import re
import time
from datetime import datetime
from typing import Any

import numpy as np

from jarvis.audio.base import STTProvider, TTSProvider
from jarvis.audio.detector import (
    build_wake_pattern,
    detect_double_clap,
    extract_wake_command,
    split_sentences_for_tts,
)
from jarvis.audio.listener import MicrophoneListener
from jarvis.audio.player import AudioPlayer
from jarvis.audio.stt import FasterWhisperSTTProvider, GroqSTTProvider
from jarvis.audio.tts import EdgeTTSProvider, PiperTTSProvider
from jarvis.config import Settings
from jarvis.core.events import EventBus
from jarvis.core.memory import MemoryStore
from jarvis.core.state import AppState
from jarvis.llm.base import LLMProvider
from jarvis.llm.factory import create_llm_provider
from jarvis.plugins.agenda_plugin import AgendaPlugin
from jarvis.plugins.calendar_plugin import CalendarPlugin
from jarvis.plugins.email_plugin import EmailPlugin
from jarvis.plugins.registry import PluginRegistry
from jarvis.plugins.system_plugin import SystemPlugin
from jarvis.plugins.web_search_plugin import WebSearchPlugin

logger = logging.getLogger(__name__)


class JarvisAssistant:
    """Núcleo desacoplado que une todos los subsistemas de J.A.R.V.I.S."""

    def __init__(
        self,
        settings: Settings | None = None,
        llm: LLMProvider | None = None,
        stt: STTProvider | None = None,
        tts: TTSProvider | None = None,
    ) -> None:
        self.settings = settings or Settings()
        self.bus = EventBus()
        self.state = AppState(mic_enabled=self.settings.audio_enabled)
        self.memory = MemoryStore(self.settings.db_path)
        self.plugins = PluginRegistry()

        self.llm = llm or create_llm_provider(self.settings)
        self.stt = stt if stt is not None else self._build_stt()
        self.tts = tts if tts is not None else self._build_tts()

        self._wake_pattern = build_wake_pattern(self.settings.jarvis_wake_word)
        self._followup_until = 0.0
        self._busy_lock = asyncio.Lock()
        self._utterance_queue: asyncio.Queue[np.ndarray] = asyncio.Queue(maxsize=8)
        self._loop: asyncio.AbstractEventLoop | None = None
        self._voice_task: asyncio.Task[None] | None = None

        self.player = AudioPlayer(on_level=self._on_audio_level)
        self.listener = MicrophoneListener(
            sample_rate=self.settings.audio_sample_rate,
            block_size=self.settings.audio_block_size,
            on_utterance=self._enqueue_utterance_threadsafe,
            on_level=self._on_mic_level,
            is_enabled=lambda: self.state.mic_enabled,
            is_paused=lambda: self.state.mode in ("thinking", "speaking"),
        )

        self._register_default_plugins()

    def _build_stt(self) -> STTProvider | None:
        provider = self.settings.resolved_stt_provider()
        if provider == "disabled":
            return None
        if provider == "groq" and self.settings.groq_api_key.strip():
            return GroqSTTProvider(
                api_key=self.settings.groq_api_key,
                model=self.settings.groq_stt_model,
                wake_word=self.settings.jarvis_wake_word,
            )
        return FasterWhisperSTTProvider(
            model_size=self.settings.whisper_model,
            device=self.settings.whisper_device,
            compute_type=self.settings.whisper_compute_type,
            wake_word=self.settings.jarvis_wake_word,
        )

    def _build_tts(self) -> TTSProvider | None:
        if self.settings.tts_provider == "disabled":
            return None
        if self.settings.tts_provider == "piper":
            return PiperTTSProvider(self.settings.piper_model_path)
        return EdgeTTSProvider(
            voice=self.settings.tts_voice,
            rate=self.settings.tts_rate,
        )

    def _register_default_plugins(self) -> None:
        self.plugins.register(AgendaPlugin(self.memory, enabled=True))
        self.plugins.register(
            WebSearchPlugin(
                max_results=self.settings.web_search_max_results,
                enabled=self.settings.web_search_enabled,
            )
        )
        self.plugins.register(CalendarPlugin(self.settings))
        self.plugins.register(EmailPlugin(self.settings))
        self.plugins.register(SystemPlugin(enabled=True))

    async def start(self) -> None:
        """Arranca el bus de eventos y, si está habilitado, el oído del micrófono."""
        self._loop = asyncio.get_running_loop()
        self.bus.bind_loop(self._loop)

        if self.settings.audio_enabled and self.stt is not None:
            mic_ok = self.listener.start()
            self.state.set_mic_enabled(mic_ok)
            if mic_ok:
                self._voice_task = asyncio.create_task(
                    self._voice_worker(), name="jarvis-voice-worker"
                )
        else:
            self.state.set_mic_enabled(False)

        self.state.set_mode("idle")
        self.record_action("Sistemas J.A.R.V.I.S. en línea", source="system")
        await self._broadcast_state()

    async def stop(self) -> None:
        """Detiene el micrófono, la reproducción y tareas en segundo plano."""
        self.player.interrupt()
        self.listener.stop()
        if self._voice_task and not self._voice_task.done():
            self._voice_task.cancel()
            try:
                await self._voice_task
            except asyncio.CancelledError:
                pass

    def _on_audio_level(self, level: float) -> None:
        self.state.set_audio_level(level)
        self.bus.publish_threadsafe("audio.level", {"level": round(level, 3)})

    def _on_mic_level(self, level: float) -> None:
        if self.state.mode in ("idle", "listening"):
            self.state.set_audio_level(level * 0.65)
            self.bus.publish_threadsafe("audio.level", {"level": round(level * 0.65, 3)})

    def _enqueue_utterance_threadsafe(self, audio: np.ndarray) -> None:
        if self._loop is None or self._loop.is_closed():
            return

        def _put() -> None:
            if self._utterance_queue.full():
                try:
                    self._utterance_queue.get_nowait()
                except asyncio.QueueEmpty:
                    pass
            self._utterance_queue.put_nowait(audio)

        self._loop.call_soon_threadsafe(_put)

    async def _voice_worker(self) -> None:
        while True:
            audio = await self._utterance_queue.get()
            try:
                await self._process_audio_utterance(audio)
            except Exception:
                logger.exception("Error procesando audio de micrófono")
                self.state.set_mode("idle")
                await self._broadcast_state()

    async def _process_audio_utterance(self, audio: np.ndarray) -> None:
        if self.stt is None:
            return

        in_followup = time.monotonic() < self._followup_until

        if self.settings.clap_wake_enabled and detect_double_clap(
            audio, self.settings.audio_sample_rate
        ):
            greeting = f"Dígame, {self.settings.jarvis_user_name}."
            await self.speak(greeting)
            self._followup_until = time.monotonic() + self.settings.followup_window_seconds
            self.state.set_mode("listening")
            await self._broadcast_state()
            return

        transcript = await self.stt.transcribe(
            audio,
            sample_rate=self.settings.audio_sample_rate,
            language=self.settings.jarvis_language,
        )
        activated, command = extract_wake_command(
            transcript, self._wake_pattern, in_followup=in_followup
        )
        if not activated:
            return

        if not command:
            greeting = f"A sus órdenes, {self.settings.jarvis_user_name}."
            await self.speak(greeting)
            self._followup_until = time.monotonic() + self.settings.followup_window_seconds
            self.state.set_mode("listening")
            await self._broadcast_state()
            return

        await self.handle_user_message(command, source="voice", speak=True)
        self._followup_until = time.monotonic() + self.settings.followup_window_seconds

    def record_action(self, description: str, source: str = "system") -> dict[str, str]:
        entry = self.state.record_action(description, source=source)
        self.memory.log_action(source, description)
        self.bus.publish_threadsafe("action.recorded", entry)
        return entry

    async def _broadcast_state(self) -> None:
        await self.bus.publish("state.changed", self.state.snapshot())

    async def handle_user_message(
        self, text: str, *, source: str = "hud", speak: bool = True
    ) -> dict[str, Any]:
        """Procesa un mensaje de usuario (voz o HUD), ejecuta plugins y responde."""
        clean_input = text.strip()
        if not clean_input:
            return {"reply": "", "tools_used": []}

        self.player.interrupt()

        async with self._busy_lock:
            self.state.set_user_text(clean_input)
            self.state.set_mode("thinking")
            user_msg = self.memory.add_message("user", clean_input, source=source)
            await self.bus.publish("chat.message", user_msg)
            await self._broadcast_state()

            history = self.memory.recent_messages(limit=12)
            # Excluimos el último mensaje porque se pasa como `user_text` con marca temporal
            if history and history[-1]["id"] == user_msg["id"]:
                history = history[:-1]

            now_str = datetime.now().strftime("%A %d/%m/%Y, %H:%M")
            contextual_prompt = f"[Contexto temporal: {now_str}] {clean_input}"

            async def _execute_tool(tool_name: str, args: dict[str, Any]) -> str:
                plugin_name, result = await self.plugins.execute(tool_name, args)
                self.record_action(f"{tool_name} ({plugin_name})", source=plugin_name)
                if plugin_name == "agenda":
                    await self.bus.publish(
                        "agenda.updated", self.memory.get_agenda_grouped()
                    )
                return result

            try:
                llm_res = await self.llm.generate(
                    user_text=contextual_prompt,
                    system_prompt=self.settings.system_prompt,
                    history=history,
                    tools=self.plugins.get_tool_definitions(),
                    execute_tool=_execute_tool,
                )
                reply_text = re.sub(r"[*_#`]", "", llm_res.text).strip() or "Hecho."
                tools_used = llm_res.tools_used
            except Exception as exc:
                logger.exception("Fallo en el cerebro LLM")
                reply_text = f"No pude conectar con el modelo de IA ({exc})."
                tools_used = []

            if not tools_used:
                self.record_action(f"Respondió: {clean_input[:48]}", source="brain")

            self.state.set_assistant_text(reply_text)
            assistant_msg = self.memory.add_message("assistant", reply_text, source=source)
            await self.bus.publish("chat.message", assistant_msg)

            if speak and not self.state.tts_muted and self.tts is not None:
                await self.speak(reply_text)
            else:
                self.state.set_mode("idle")
                await self._broadcast_state()

            return {"reply": reply_text, "tools_used": tools_used}

    async def speak(self, text: str) -> None:
        """Sintetiza y reproduce la respuesta por frases para reducir la latencia percibida."""
        if self.tts is None or self.state.tts_muted:
            return
        sentences = split_sentences_for_tts(text)
        if not sentences:
            return

        self.state.set_assistant_text(text)
        self.state.set_mode("speaking")
        await self._broadcast_state()

        try:
            for sentence in sentences:
                audio, sr = await self.tts.synthesize(sentence)
                if len(audio) == 0:
                    continue
                await self.player.play(audio, sr)
        except Exception as exc:
            logger.warning("Error reproduciendo voz TTS: %s", exc)
        finally:
            self.listener.drain()
            self.state.set_audio_level(0.0)
            self.state.set_mode("idle")
            await self._broadcast_state()

    def interrupt_speech(self) -> None:
        self.player.interrupt()
        self.state.set_audio_level(0.0)
        if self.state.mode == "speaking":
            self.state.set_mode("idle")
        self.bus.publish_threadsafe("state.changed", self.state.snapshot())

    def set_mic_enabled(self, enabled: bool) -> bool:
        if enabled and not self.listener.available and self.stt is not None:
            started = self.listener.start()
            if started and (self._voice_task is None or self._voice_task.done()):
                self._voice_task = asyncio.create_task(
                    self._voice_worker(), name="jarvis-voice-worker"
                )
            self.state.set_mic_enabled(started)
        else:
            self.state.set_mic_enabled(enabled and self.listener.available)
        self.bus.publish_threadsafe("state.changed", self.state.snapshot())
        return self.state.mic_enabled

    def set_tts_muted(self, muted: bool) -> bool:
        self.state.set_tts_muted(muted)
        if muted:
            self.player.interrupt()
        self.bus.publish_threadsafe("state.changed", self.state.snapshot())
        return self.state.tts_muted

    def full_bootstrap_payload(self) -> dict[str, Any]:
        """Snapshot completo enviado al HUD al abrir el WebSocket."""
        calendar_plugin = self.plugins.get_plugin("calendar")
        calendar_events = (
            calendar_plugin.get_upcoming_events_data(days=3)
            if isinstance(calendar_plugin, CalendarPlugin)
            else []
        )
        return {
            "state": self.state.snapshot(),
            "agenda": self.memory.get_agenda_grouped(),
            "calendar_events": calendar_events,
            "plugins": self.plugins.list_plugins(),
            "messages": self.memory.recent_messages(limit=30),
            "models": self.settings.active_model_summary(),
            "identity": {
                "assistant_name": self.settings.jarvis_assistant_name,
                "user_name": self.settings.jarvis_user_name,
                "wake_word": self.settings.jarvis_wake_word,
            },
            "capabilities": {
                "mic_available": self.listener.available,
                "llm_configured": self.llm.is_configured(),
            },
        }
