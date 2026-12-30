"""Captura de micrófono no bloqueante con VAD adaptativo y degradación elegante sin hardware."""

from __future__ import annotations

import logging
import queue
import threading
import time
from typing import Callable

import numpy as np

logger = logging.getLogger(__name__)


class MicrophoneListener:
    """Escucha el micrófono en un hilo dedicado y entrega frases completas por callback."""

    def __init__(
        self,
        *,
        sample_rate: int = 16000,
        block_size: int = 320,
        on_utterance: Callable[[np.ndarray], None],
        on_level: Callable[[float], None] | None = None,
        is_enabled: Callable[[], bool],
        is_paused: Callable[[], bool],
    ) -> None:
        self.sample_rate = sample_rate
        self.block_size = block_size
        self._on_utterance = on_utterance
        self._on_level = on_level
        self._is_enabled = is_enabled
        self._is_paused = is_paused

        self._queue: queue.Queue[np.ndarray] = queue.Queue(maxsize=400)
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._stream = None
        self._noise_floor = 0.005
        self.available = False

    def start(self) -> bool:
        """Inicia la captura de audio. Devuelve False si no hay micrófono disponible."""
        try:
            import sounddevice as sd

            def _callback(indata: np.ndarray, frames: int, time_info, status) -> None:
                _ = frames, time_info, status
                if self._stop_event.is_set() or not self._is_enabled() or self._is_paused():
                    return
                try:
                    self._queue.put_nowait(indata[:, 0].copy())
                except queue.Full:
                    pass

            self._stream = sd.InputStream(
                samplerate=self.sample_rate,
                channels=1,
                dtype="float32",
                blocksize=self.block_size,
                callback=_callback,
            )
            self._stream.start()
            self.available = True
            self._stop_event.clear()
            self._thread = threading.Thread(target=self._loop, daemon=True, name="jarvis-mic")
            self._thread.start()
            logger.info("Micrófono iniciado (%d Hz).", self.sample_rate)
            return True
        except Exception as exc:
            self.available = False
            logger.warning(
                "Micrófono no disponible (%s). J.A.R.V.I.S. funcionará en modo HUD/texto.",
                exc,
            )
            return False

    def drain(self) -> None:
        """Descarta bloques pendientes (evita que Jarvis se escuche a sí mismo)."""
        while not self._queue.empty():
            try:
                self._queue.get_nowait()
            except queue.Empty:
                break

    def stop(self) -> None:
        self._stop_event.set()
        if self._stream is not None:
            try:
                self._stream.stop()
                self._stream.close()
            except Exception:
                pass
            self._stream = None
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=1.5)

    def _loop(self) -> None:
        pre_roll: list[np.ndarray] = []
        phrase: list[np.ndarray] = []
        silent_blocks = 0
        last_level_emit = 0.0

        while not self._stop_event.is_set():
            try:
                block = self._queue.get(timeout=0.1)
            except queue.Empty:
                continue

            if not self._is_enabled() or self._is_paused():
                phrase.clear()
                pre_roll.clear()
                silent_blocks = 0
                continue

            rms = float(np.sqrt(np.mean(block**2)))
            now = time.monotonic()
            if self._on_level and now - last_level_emit > 0.06:
                self._on_level(min(1.0, rms * 10.0))
                last_level_emit = now

            has_voice = rms > max(0.009, self._noise_floor * 3.0)

            if not phrase:
                if not has_voice:
                    self._noise_floor = 0.98 * self._noise_floor + 0.02 * rms
                    pre_roll = (pre_roll + [block])[-15:]
                    continue
                phrase = pre_roll + [block]
                silent_blocks = 0
                continue

            phrase.append(block)
            silent_blocks = 0 if has_voice else silent_blocks + 1

            # 0.6 s de silencio (~30 bloques de 20 ms) o 15 s máximo
            if silent_blocks > 30 or len(phrase) > 750:
                audio = np.concatenate(phrase)
                phrase.clear()
                pre_roll.clear()
                silent_blocks = 0
                self._on_utterance(audio)
