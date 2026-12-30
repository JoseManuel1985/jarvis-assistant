"""Registro central de plugins: descubrimiento, activación y ejecución segura de herramientas."""

from __future__ import annotations

import asyncio
import inspect
import logging
from typing import Any, Callable

from jarvis.llm.base import ToolDefinition
from jarvis.plugins.base import BasePlugin

logger = logging.getLogger(__name__)


class PluginRegistry:
    """Administra todos los plugins registrados y despacha llamadas del LLM."""

    def __init__(self) -> None:
        self._plugins: dict[str, BasePlugin] = {}
        self._tools: dict[str, tuple[ToolDefinition, Callable, BasePlugin]] = {}

    def register(self, plugin: BasePlugin) -> None:
        self._plugins[plugin.name] = plugin
        self._rebuild_index()
        logger.info(
            "Plugin registrado: %s (enabled=%s, configured=%s)",
            plugin.name,
            plugin.enabled,
            plugin.is_configured(),
        )

    def _rebuild_index(self) -> None:
        self._tools.clear()
        for plugin in self._plugins.values():
            if not plugin.enabled:
                continue
            for definition, handler in plugin.get_tools():
                self._tools[definition.name] = (definition, handler, plugin)

    def set_enabled(self, plugin_name: str, enabled: bool) -> bool:
        plugin = self._plugins.get(plugin_name)
        if not plugin:
            return False
        plugin.enabled = enabled
        self._rebuild_index()
        return True

    def get_plugin(self, plugin_name: str) -> BasePlugin | None:
        return self._plugins.get(plugin_name)

    def list_plugins(self) -> list[dict[str, Any]]:
        return [p.info().to_dict() for p in self._plugins.values()]

    def get_tool_definitions(self) -> list[ToolDefinition]:
        return [defn for defn, _, _ in self._tools.values()]

    async def execute(self, tool_name: str, arguments: dict[str, Any]) -> tuple[str, str]:
        """
        Ejecuta una herramienta por nombre y devuelve `(plugin_name, resultado_texto)`.
        """
        entry = self._tools.get(tool_name)
        if not entry:
            return "system", f"La herramienta '{tool_name}' no existe o está desactivada."

        _, handler, plugin = entry
        try:
            if inspect.iscoroutinefunction(handler):
                result = await handler(**arguments)
            else:
                result = await asyncio.to_thread(handler, **arguments)
            return plugin.name, str(result)
        except TypeError as exc:
            logger.warning("Argumentos inválidos para %s: %s", tool_name, exc)
            return plugin.name, f"Error de parámetros en {tool_name}: {exc}"
        except Exception as exc:
            logger.exception("Error ejecutando herramienta %s", tool_name)
            return plugin.name, f"No se pudo completar {tool_name}: {exc}"
