"""Interfaces abstractas para proveedores de reconocimiento de voz (STT) y síntesis (TTS)."""

from __future__ import annotations

from abc import ABC, abstractmethod

import numpy as np


class STTProvider(ABC):
    """Contrato para motores de Speech-to-Text (Groq Whisper, faster-whisper, etc.)."""

    provider_name: str = "base"

    @abstractmethod
    async def transcribe(
        self, audio: np.ndarray, sample_rate: int = 16000, language: str = "es"
    ) -> str:
        """Convierte un array float32 mono a texto transcrito."""


class TTSProvider(ABC):
    """Contrato para motores de Text-to-Speech (Edge TTS, Piper, etc.)."""

    provider_name: str = "base"

    @abstractmethod
    async def synthesize(self, text: str) -> tuple[np.ndarray, int]:
        """Genera un array float32 mono y su frecuencia de muestreo."""
