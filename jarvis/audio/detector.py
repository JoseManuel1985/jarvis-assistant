"""Detección de palabra de activación (wake-word), doble palmada y segmentación de frases."""

from __future__ import annotations

import re

import numpy as np

# Variantes fonéticas frecuentes que Whisper suele transcribir al oír «Jarvis» en español
_JARVIS_PATTERN = re.compile(
    r"\b(?:[jyh]|ch|dj)[aáeé]r[vb][ií]s?\b[\s,.:;]*",
    re.IGNORECASE,
)


def build_wake_pattern(wake_word: str) -> re.Pattern[str]:
    """Construye una expresión regular tolerante para la palabra de activación."""
    clean = wake_word.strip().lower()
    if clean == "jarvis":
        return _JARVIS_PATTERN
    escaped = re.escape(clean)
    return re.compile(rf"\b{escaped}\b[\s,.:;]*", re.IGNORECASE)


def extract_wake_command(
    text: str, wake_pattern: re.Pattern[str], in_followup: bool = False
) -> tuple[bool, str]:
    """
    Evalúa si el texto va dirigido a Jarvis y devuelve `(activado, orden_limpia)`.

    Si `in_followup` es True (ventana tras la última respuesta), acepta cualquier frase
    sin exigir repetir el wake-word.
    """
    cleaned = text.strip()
    if not cleaned:
        return False, ""

    match = wake_pattern.search(cleaned)
    if match:
        command = wake_pattern.sub("", cleaned, count=1).strip(" ,.:;")
        return True, command

    if in_followup:
        return True, cleaned

    return False, ""


def detect_double_clap(audio: np.ndarray, sample_rate: int = 16000) -> bool:
    """
    Detecta dos palmadas secas y seguidas.

    Una palmada produce un pico impulsivo (>0.2) que sube bruscamente respecto a los
    60 ms previos y decae rápido en los ~120-170 ms posteriores.
    """
    window = max(1, sample_rate // 100)  # ventanas de 10 ms
    usable = (len(audio) // window) * window
    if usable < window * 20:
        return False

    peaks = np.abs(audio[:usable]).reshape(-1, window).max(axis=1)
    hits: list[int] = []

    for i in range(len(peaks)):
        before = peaks[max(0, i - 6) : i]
        after = peaks[i + 12 : i + 17]
        sharp_rise = not len(before) or peaks[i] > 3.0 * before.max()
        fast_decay = not len(after) or after.max() < peaks[i] / 3.0
        if peaks[i] > 0.2 and sharp_rise and fast_decay:
            if not hits or i - hits[-1] > 10:
                hits.append(i)

    return len(hits) == 2 and 12 <= (hits[1] - hits[0]) <= 70


def split_sentences_for_tts(text: str) -> list[str]:
    """Divide una respuesta larga en frases cortas para empezar a reproducir antes."""
    clean = re.sub(r"[*_#`]+", "", text).strip()
    if not clean:
        return []
    parts = re.split(r"(?<=[.!?…])\s+", clean)
    merged: list[str] = []
    for part in parts:
        p = part.strip()
        if not p:
            continue
        if merged and len(merged[-1]) < 35:
            merged[-1] = f"{merged[-1]} {p}"
        else:
            merged.append(p)
    return merged
