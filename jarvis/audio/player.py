"""Reproductor de audio con emisión de nivel RMS en tiempo real e interrupción (barge-in)."""

from __future__ import annotations

import asyncio
import logging
import threading
import time
from typing import Callable

import numpy as np

logger = logging.getLogger(__name__)


class AudioPlayer:
    """Reproduce buffers numpy con `sounddevice` reportando nivel RMS para el HUD."""

    def __init__(self, on_level: Callable[[float], None] | None = None) -> None:
        self._on_level = on_level
        self._stop_event = threading.Event()
        self._playing = False

    @property
    def is_playing(self) -> bool:
        return self._playing

    def interrupt(self) -> None:
        """Detiene inmediatamente la reproducción actual (barge-in)."""
        self._stop_event.set()
        try:
            import sounddevice as sd

            sd.stop()
        except Exception:
            pass

    def _play_sync(self, audio: np.ndarray, sample_rate: int) -> None:
        if len(audio) == 0:
            return
        try:
            import sounddevice as sd
        except Exception as exc:
            logger.debug("sounddevice no disponible para reproducir audio: %s", exc)
            return

        self._stop_event.clear()
        self._playing = True
        padded = np.pad(audio, (int(sample_rate * 0.12), int(sample_rate * 0.2)))
        duration = len(padded) / sample_rate
        chunk_samples = max(1, int(sample_rate * 0.05))

        try:
            sd.play(padded, sample_rate)
            start = time.monotonic()
            while not self._stop_event.is_set():
                elapsed = time.monotonic() - start
                if elapsed >= duration:
                    break
                idx = int(elapsed * sample_rate)
                chunk = padded[idx : idx + chunk_samples]
                level = (
                    float(min(1.0, np.sqrt(np.mean(chunk**2)) * 6.0))
                    if len(chunk)
                    else 0.0
                )
                if self._on_level:
                    self._on_level(level)
                time.sleep(0.04)
            if self._stop_event.is_set():
                sd.stop()
            else:
                sd.wait()
        except Exception as exc:
            logger.warning("No se pudo reproducir audio en el dispositivo local: %s", exc)
        finally:
            self._playing = False
            if self._on_level:
                self._on_level(0.0)

    async def play(self, audio: np.ndarray, sample_rate: int) -> None:
        await asyncio.to_thread(self._play_sync, audio, sample_rate)
