"""Interfaces abstractas para desacoplar el cerebro (LLM) de cualquier proveedor."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable

ToolExecutor = Callable[[str, dict[str, Any]], Awaitable[str]]


@dataclass(slots=True)
class ToolDefinition:
    """Esquema estándar (JSON Schema) de una herramienta expuesta por un plugin."""

    name: str
    description: str
    parameters: dict[str, Any]
    plugin_name: str = ""


@dataclass(slots=True)
class LLMResult:
    """Respuesta consolidada del modelo tras resolver posibles llamadas a herramientas."""

    text: str
    tools_used: list[str] = field(default_factory=list)
    provider: str = ""
    model: str = ""


class LLMProvider(ABC):
    """Contrato común que todo proveedor de LLM (Gemini, Groq, Ollama, etc.) implementa."""

    provider_name: str = "base"

    @abstractmethod
    async def generate(
        self,
        *,
        user_text: str,
        system_prompt: str,
        history: list[dict[str, str]],
        tools: list[ToolDefinition],
        execute_tool: ToolExecutor,
    ) -> LLMResult:
        """Genera una respuesta, ejecutando herramientas si el modelo lo solicita."""

    @abstractmethod
    def is_configured(self) -> bool:
        """Indica si el proveedor tiene las credenciales/configuración necesarias."""
