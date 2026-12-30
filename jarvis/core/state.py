"""Estado reactivo y thread-safe de la aplicación para sincronización con el HUD."""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Literal

AssistantMode = Literal["starting", "idle", "listening", "thinking", "speaking", "error"]


@dataclass
class AppState:
    """Almacena el estado en vivo de J.A.R.V.I.S. con protección por lock."""

    mode: AssistantMode = "starting"
    audio_level: float = 0.0
    last_user_text: str = ""
    last_assistant_text: str = ""
    mic_enabled: bool = True
    tts_muted: bool = False
    actions: list[dict[str, str]] = field(default_factory=list)
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def set_mode(self, mode: AssistantMode) -> None:
        with self._lock:
            self.mode = mode

    def set_audio_level(self, level: float) -> None:
        clamped = max(0.0, min(1.0, float(level)))
        with self._lock:
            self.audio_level = clamped

    def set_user_text(self, text: str) -> None:
        with self._lock:
            self.last_user_text = text

    def set_assistant_text(self, text: str) -> None:
        with self._lock:
            self.last_assistant_text = text

    def set_mic_enabled(self, enabled: bool) -> None:
        with self._lock:
            self.mic_enabled = enabled

    def set_tts_muted(self, muted: bool) -> None:
        with self._lock:
            self.tts_muted = muted

    def record_action(self, description: str, source: str = "system") -> dict[str, str]:
        entry = {
            "time": datetime.now().strftime("%H:%M:%S"),
            "source": source,
            "description": description,
        }
        with self._lock:
            self.actions = [entry] + self.actions[:19]
        return entry

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return {
                "mode": self.mode,
                "audio_level": round(self.audio_level, 3),
                "last_user_text": self.last_user_text,
                "last_assistant_text": self.last_assistant_text,
                "mic_enabled": self.mic_enabled,
                "tts_muted": self.tts_muted,
                "actions": list(self.actions),
            }
