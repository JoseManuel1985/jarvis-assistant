"""Configuración centralizada y tipada para J.A.R.V.I.S."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Carga y valida la configuración desde variables de entorno y `.env`."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Identidad y personalidad
    jarvis_user_name: str = Field(default="Capitán")
    jarvis_assistant_name: str = Field(default="Jarvis")
    jarvis_wake_word: str = Field(default="jarvis")
    jarvis_language: str = Field(default="es")
    jarvis_custom_personality: str = Field(default="")

    # Almacenamiento
    data_dir: Path = Field(default=Path("data"))

    # Cerebro (LLM)
    llm_provider: Literal["gemini", "groq", "ollama"] = Field(default="gemini")
    gemini_api_key: str = Field(default="")
    gemini_model: str = Field(default="gemini-3.5-flash-lite")
    groq_api_key: str = Field(default="")
    groq_llm_model: str = Field(default="openai/gpt-oss-120b")
    ollama_base_url: str = Field(default="http://localhost:11434/v1")
    ollama_model: str = Field(default="qwen2.5:7b")

    # Oído (STT)
    stt_provider: Literal["auto", "groq", "whisper", "disabled"] = Field(default="auto")
    groq_stt_model: str = Field(default="whisper-large-v3-turbo")
    whisper_model: str = Field(default="small")
    whisper_device: str = Field(default="cpu")
    whisper_compute_type: str = Field(default="int8")

    # Voz (TTS)
    tts_provider: Literal["edge", "piper", "disabled"] = Field(default="edge")
    tts_voice: str = Field(default="es-ES-AlvaroNeural")
    tts_rate: str = Field(default="+15%")
    piper_model_path: str = Field(default="")

    # Audio y detección
    audio_enabled: bool = Field(default=True)
    clap_wake_enabled: bool = Field(default=True)
    followup_window_seconds: float = Field(default=6.0)
    audio_sample_rate: int = Field(default=16000)
    audio_block_size: int = Field(default=320)

    # Servidor HUD
    hud_host: str = Field(default="127.0.0.1")
    hud_port: int = Field(default=8777)
    hud_open_browser: bool = Field(default=True)

    # Plugin: Email (IMAP / SMTP)
    email_enabled: bool = Field(default=True)
    email_imap_host: str = Field(default="imap.gmail.com")
    email_imap_port: int = Field(default=993)
    email_smtp_host: str = Field(default="smtp.gmail.com")
    email_smtp_port: int = Field(default=587)
    email_address: str = Field(default="")
    email_password: str = Field(default="")

    # Plugin: Calendario (Google Calendar OAuth2 / ICS)
    calendar_enabled: bool = Field(default=True)
    google_calendar_credentials_file: str = Field(default="credentials.json")
    google_calendar_token_file: str = Field(default="data/google_calendar_token.json")
    google_calendar_id: str = Field(default="primary")
    calendar_ics_url: str = Field(default="")

    # Plugin: Búsqueda Web
    web_search_enabled: bool = Field(default=True)
    web_search_max_results: int = Field(default=5)

    @property
    def db_path(self) -> Path:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        return self.data_dir / "jarvis.db"

    @property
    def system_prompt(self) -> str:
        if self.jarvis_custom_personality.strip():
            return self.jarvis_custom_personality.strip()
        return (
            f"Eres {self.jarvis_assistant_name}, el asistente personal inteligente de tu usuario. "
            f"Le llamas «{self.jarvis_user_name}» y le hablas de usted. "
            "Eres elegante, preciso, resolutivo y tienes un toque sutil de humor británico seco. "
            "Tus respuestas se leen en voz alta: sé claro y conciso (normalmente 1 a 3 frases), "
            "sin markdown excesivo, sin asteriscos ni emojis, salvo cuando el usuario pida un resumen detallado. "
            "Usa tus herramientas siempre que necesites consultar o modificar la agenda, el calendario, "
            "el correo electrónico o buscar información actualizada en internet. "
            "Si una herramienta indica que un servicio aún no está configurado, explícalo brevemente "
            "sin inventar datos."
        )

    def resolved_stt_provider(self) -> str:
        if self.stt_provider == "auto":
            return "groq" if self.groq_api_key.strip() else "whisper"
        return self.stt_provider

    def active_model_summary(self) -> dict[str, str]:
        llm_model = {
            "gemini": self.gemini_model,
            "groq": self.groq_llm_model,
            "ollama": self.ollama_model,
        }[self.llm_provider]

        stt = self.resolved_stt_provider()
        stt_model = {
            "groq": self.groq_stt_model,
            "whisper": f"faster-whisper/{self.whisper_model} ({self.whisper_device})",
            "disabled": "desactivado",
        }.get(stt, stt)

        tts_model = {
            "edge": self.tts_voice,
            "piper": Path(self.piper_model_path).name if self.piper_model_path else "piper",
            "disabled": "desactivado",
        }.get(self.tts_provider, self.tts_provider)

        return {
            "llm_provider": self.llm_provider,
            "llm_model": llm_model,
            "stt_provider": stt,
            "stt_model": stt_model,
            "tts_provider": self.tts_provider,
            "tts_model": tts_model,
        }
