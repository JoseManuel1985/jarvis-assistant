"""Tests de detección de wake-word, doble palmada y segmentación de frases TTS."""

import numpy as np

from jarvis.audio.detector import (
    build_wake_pattern,
    detect_double_clap,
    extract_wake_command,
    split_sentences_for_tts,
)


def test_wake_word_detection_variants() -> None:
    pattern = build_wake_pattern("jarvis")

    ok, cmd = extract_wake_command("Jarvis, ¿qué tengo hoy?", pattern)
    assert ok is True
    assert cmd == "¿qué tengo hoy?"

    ok2, cmd2 = extract_wake_command("Oye harvis", pattern)
    assert ok2 is True
    assert cmd2 == "Oye"

    ok3, cmd3 = extract_wake_command("Hola buenos días", pattern, in_followup=False)
    assert ok3 is False
    assert cmd3 == ""

    ok4, cmd4 = extract_wake_command("Y qué hay para mañana", pattern, in_followup=True)
    assert ok4 is True
    assert cmd4 == "Y qué hay para mañana"


def test_double_clap_detection() -> None:
    sr = 16000
    audio = np.zeros(sr * 2, dtype=np.float32)
    # Dos picos breves separados por 300 ms (30 ventanas de 10 ms)
    audio[4000:4080] = 0.85
    audio[8800:8880] = 0.90
    assert detect_double_clap(audio, sample_rate=sr) is True

    silence = np.zeros(sr, dtype=np.float32)
    assert detect_double_clap(silence, sample_rate=sr) is False


def test_split_sentences_for_tts() -> None:
    text = "Sistemas en línea, **Capitán**. Tiene dos reuniones hoy. ¿Desea revisar el correo?"
    parts = split_sentences_for_tts(text)
    assert len(parts) >= 2
    assert all("*" not in p for p in parts)
