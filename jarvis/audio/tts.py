"""Proveedores de síntesis de voz (TTS): Edge TTS (nube gratis) y Piper (local offline)."""

from __future__ import annotations

import asyncio
import io
import logging
import shutil
import subprocess
import wave
from pathlib import Path

import numpy as np

from jarvis.audio.base import TTSProvider

logger = logging.getLogger(__name__)


class EdgeTTSProvider(TTSProvider):
    """TTS neuronal gratuito de alta calidad mediante `edge-tts` (sin carga de CPU)."""

    provider_name = "edge"
    target_rate = 24000

    def __init__(self, voice: str = "es-ES-AlvaroNeural", rate: str = "+15%") -> None:
        self.voice = voice
        self.rate = rate

    async def _download_mp3(self, text: str) -> bytes:
        import edge_tts

        chunks: list[bytes] = []
        communicate = edge_tts.Communicate(text, self.voice, rate=self.rate)
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                chunks.append(chunk["data"])
        return b"".join(chunks)

    def _decode_mp3(self, mp3_bytes: bytes) -> tuple[np.ndarray, int]:
        import av

        with av.open(io.BytesIO(mp3_bytes)) as container:
            resampler = av.AudioResampler(
                format="flt", layout="mono", rate=self.target_rate
            )
            frames = [
                plane.to_ndarray().ravel()
                for frame in container.decode(audio=0)
                for plane in resampler.resample(frame)
            ]
        if not frames:
            return np.zeros(0, dtype=np.float32), self.target_rate
        return np.concatenate(frames).astype(np.float32), self.target_rate

    async def synthesize(self, text: str) -> tuple[np.ndarray, int]:
        mp3_bytes = await self._download_mp3(text)
        if not mp3_bytes:
            return np.zeros(0, dtype=np.float32), self.target_rate
        return await asyncio.to_thread(self._decode_mp3, mp3_bytes)


class PiperTTSProvider(TTSProvider):
    """TTS 100% offline y ultrarrápido en CPU mediante el binario `piper`."""

    provider_name = "piper"

    def __init__(self, model_path: str) -> None:
        self.model_path = Path(model_path) if model_path else None

    def _synthesize_sync(self, text: str) -> tuple[np.ndarray, int]:
        piper_bin = shutil.which("piper")
        if not piper_bin or not self.model_path or not self.model_path.exists():
            raise RuntimeError(
                "Piper TTS requiere el binario `piper` en PATH y un modelo .onnx en PIPER_MODEL_PATH."
            )
        proc = subprocess.run(
            [piper_bin, "--model", str(self.model_path), "--output-raw"],
            input=text.encode("utf-8"),
            capture_output=True,
            check=True,
        )
        pcm = np.frombuffer(proc.stdout, dtype=np.int16).astype(np.float32) / 32768.0
        # Piper suele sintetizar a 22050 Hz en modelos españoles
        return pcm, 22050

    async def synthesize(self, text: str) -> tuple[np.ndarray, int]:
        return await asyncio.to_thread(self._synthesize_sync, text)
