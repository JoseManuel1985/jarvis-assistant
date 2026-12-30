"""Base para plugins y decorador `@tool` con generación automática de JSON Schema."""

from __future__ import annotations

import inspect
from abc import ABC
from dataclasses import dataclass
from typing import Any, Callable, get_type_hints

from jarvis.llm.base import ToolDefinition

_PY_TO_JSON_TYPE: dict[Any, str] = {
    str: "string",
    int: "integer",
    float: "number",
    bool: "boolean",
}


def tool(name: str | None = None, description: str | None = None) -> Callable:
    """Marca un método de un `BasePlugin` como herramienta invocable por el LLM."""

    def decorator(func: Callable) -> Callable:
        func._jarvis_tool = True  # type: ignore[attr-defined]
        func._jarvis_tool_name = name or func.__name__  # type: ignore[attr-defined]
        func._jarvis_tool_description = (  # type: ignore[attr-defined]
            description or inspect.getdoc(func) or func.__name__
        )
        return func

    return decorator


def build_json_schema(func: Callable) -> dict[str, Any]:
    """Construye un JSON Schema válido para Gemini/OpenAI a partir de la firma del método."""
    sig = inspect.signature(func)
    try:
        hints = get_type_hints(func)
    except Exception:
        hints = {}

    properties: dict[str, Any] = {}
    required: list[str] = []

    for param_name, param in sig.parameters.items():
        if param_name == "self":
            continue
        annotation = hints.get(param_name, str)
        json_type = _PY_TO_JSON_TYPE.get(annotation, "string")
        prop: dict[str, Any] = {"type": json_type}
        if param.default is not inspect.Parameter.empty:
            prop["default"] = param.default
        else:
            required.append(param_name)
        properties[param_name] = prop

    return {
        "type": "object",
        "properties": properties,
        "required": required,
    }


@dataclass(slots=True)
class PluginInfo:
    """Metadatos y estado de configuración mostrados en el HUD."""

    name: str
    display_name: str
    description: str
    category: str
    enabled: bool
    configured: bool
    status_message: str
    tools: list[str]

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "display_name": self.display_name,
            "description": self.description,
            "category": self.category,
            "enabled": self.enabled,
            "configured": self.configured,
            "status_message": self.status_message,
            "tools": self.tools,
        }


class BasePlugin(ABC):
    """Clase base para cualquier integración (Email, Calendario, Búsqueda, Domótica, etc.)."""

    name: str = "base"
    display_name: str = "Plugin Base"
    description: str = ""
    category: str = "general"

    def __init__(self, enabled: bool = True) -> None:
        self.enabled = enabled

    def is_configured(self) -> bool:
        """Devuelve True si el plugin tiene credenciales/requisitos listos para operar."""
        return True

    def status_message(self) -> str:
        """Mensaje corto para el panel de integraciones del HUD."""
        return "Conectado" if self.is_configured() else "Requiere configuración en .env"

    def get_tools(self) -> list[tuple[ToolDefinition, Callable]]:
        """Descubre todos los métodos decorados con `@tool` en la subclase."""
        found: list[tuple[ToolDefinition, Callable]] = []
        for attr_name in dir(self):
            if attr_name.startswith("_"):
                continue
            member = getattr(self, attr_name, None)
            if callable(member) and getattr(member, "_jarvis_tool", False):
                t_name = getattr(member, "_jarvis_tool_name")
                t_desc = getattr(member, "_jarvis_tool_description")
                schema = build_json_schema(member)
                found.append(
                    (
                        ToolDefinition(
                            name=t_name,
                            description=t_desc,
                            parameters=schema,
                            plugin_name=self.name,
                        ),
                        member,
                    )
                )
        return found

    def info(self) -> PluginInfo:
        tool_names = [defn.name for defn, _ in self.get_tools()]
        return PluginInfo(
            name=self.name,
            display_name=self.display_name,
            description=self.description,
            category=self.category,
            enabled=self.enabled,
            configured=self.is_configured(),
            status_message=self.status_message(),
            tools=tool_names,
        )
