"""Proveedores de reconocimiento de voz (STT): Groq Whisper API y faster-whisper local."""

from __future__ import annotations

import asyncio
import io
import logging
import wave
from typing import Any

import httpx
import numpy as np

from jarvis.audio.base import STTProvider

logger = logging.getLogger(__name__)


def _float32_to_wav_bytes(audio: np.ndarray, sample_rate: int) -> bytes:
    """Convierte audio float32 [-1, 1] a bytes WAV PCM 16-bit en memoria."""
    clipped = np.clip(audio, -1.0, 1.0)
    pcm16 = (clipped * 32767.0).astype(np.int16)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm16.tobytes())
    return buf.getvalue()


class GroqSTTProvider(STTProvider):
    """STT gratuito y ultrarrápido vía Groq (`whisper-large-v3-turbo`, 0% carga CPU)."""

    provider_name = "groq"

    def __init__(
        self,
        api_key: str,
        model: str = "whisper-large-v3-turbo",
        wake_word: str = "Jarvis",
    ) -> None:
        self.api_key = api_key.strip()
        self.model = model
        self.wake_word = wake_word

    async def transcribe(
        self, audio: np.ndarray, sample_rate: int = 16000, language: str = "es"
    ) -> str:
        if not self.api_key:
            return ""
        wav_bytes = _float32_to_wav_bytes(audio, sample_rate)
        headers = {"Authorization": f"Bearer {self.api_key}"}
        files = {"file": ("audio.wav", wav_bytes, "audio/wav")}
        data = {
            "model": self.model,
            "language": language,
            "prompt": f"{self.wake_word}, asistente personal.",
            "response_format": "json",
        }
        try:
            async with httpx.AsyncClient(timeout=20.0) as client:
                resp = await client.post(
                    "https://api.groq.com/openai/v1/audio/transcriptions",
                    headers=headers,
                    files=files,
                    data=data,
                )
                resp.raise_for_status()
                return (resp.json().get("text") or "").strip()
        except Exception as exc:
            logger.warning("Groq STT fallo: %s", exc)
            return ""


class FasterWhisperSTTProvider(STTProvider):
    """STT 100% local en CPU usando faster-whisper (int8 optimizado para CPU/iGPU)."""

    provider_name = "whisper"

    def __init__(
        self,
        model_size: str = "small",
        device: str = "cpu",
        compute_type: str = "int8",
        wake_word: str = "Jarvis",
    ) -> None:
        self.model_size = model_size
        self.device = device
        self.compute_type = compute_type
        self.wake_word = wake_word
        self._model: Any | None = None

    def _ensure_model(self) -> Any:
        if self._model is None:
            from faster_whisper import WhisperModel

            logger.info(
                "Cargando faster-whisper (%s, %s, %s)...",
                self.model_size,
                self.device,
                self.compute_type,
            )
            self._model = WhisperModel(
                self.model_size,
                device=self.device,
                compute_type=self.compute_type,
            )
        return self._model

    def _transcribe_sync(self, audio: np.ndarray, language: str) -> str:
        model = self._ensure_model()
        segments, _ = model.transcribe(
            audio,
            language=language,
            beam_size=1,
            hotwords=self.wake_word,
            vad_filter=True,
            condition_on_previous_text=False,
        )
        return " ".join(
            seg.text.strip() for seg in segments if seg.no_speech_prob < 0.7
        ).strip()

    async def transcribe(
        self, audio: np.ndarray, sample_rate: int = 16000, language: str = "es"
    ) -> str:
        _ = sample_rate
        return await asyncio.to_thread(self._transcribe_sync, audio, language)
