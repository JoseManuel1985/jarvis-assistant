"""Fábrica de proveedores LLM según la configuración activa."""

from __future__ import annotations

from jarvis.config import Settings
from jarvis.llm.base import LLMProvider
from jarvis.llm.gemini_provider import GeminiProvider
from jarvis.llm.openai_compat_provider import OpenAICompatProvider


def create_llm_provider(settings: Settings) -> LLMProvider:
    """Instancia el proveedor LLM configurado en `Settings`."""
    if settings.llm_provider == "gemini":
        return GeminiProvider(
            api_key=settings.gemini_api_key,
            model=settings.gemini_model,
        )
    if settings.llm_provider == "groq":
        return OpenAICompatProvider(
            provider_name="groq",
            base_url="https://api.groq.com/openai/v1",
            model=settings.groq_llm_model,
            api_key=settings.groq_api_key,
            require_api_key=True,
        )
    if settings.llm_provider == "ollama":
        return OpenAICompatProvider(
            provider_name="ollama",
            base_url=settings.ollama_base_url,
            model=settings.ollama_model,
            api_key="",
            require_api_key=False,
        )
    raise ValueError(f"Proveedor LLM no soportado: {settings.llm_provider}")
