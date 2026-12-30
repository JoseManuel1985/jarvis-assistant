"""Punto de entrada CLI para arrancar J.A.R.V.I.S."""

from __future__ import annotations

import logging
import threading
import time
import webbrowser

import uvicorn

from jarvis.config import Settings
from jarvis.core.assistant import JarvisAssistant
from jarvis.web.server import create_app


def cli() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
        datefmt="%H:%M:%S",
    )
    settings = Settings()
    assistant = JarvisAssistant(settings=settings)
    app = create_app(assistant)

    url = f"http://{settings.hud_host}:{settings.hud_port}"
    models = settings.active_model_summary()
    print(
        f"\n  J.A.R.V.I.S. v2.0 — En línea en {url}\n"
        f"  Cerebro : {models['llm_provider']} ({models['llm_model']})\n"
        f"  Oído    : {models['stt_provider']} ({models['stt_model']})\n"
        f"  Voz     : {models['tts_provider']} ({models['tts_model']})\n"
    )

    if settings.hud_open_browser:
        def _open() -> None:
            time.sleep(1.0)
            webbrowser.open(url)

        threading.Thread(target=_open, daemon=True).start()

    uvicorn.run(
        app,
        host=settings.hud_host,
        port=settings.hud_port,
        log_level="warning",
    )


if __name__ == "__main__":
    cli()
