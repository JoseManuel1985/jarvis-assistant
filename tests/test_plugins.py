"""Tests del sistema de plugins y registro de herramientas."""

from pathlib import Path

import pytest

from jarvis.config import Settings
from jarvis.core.memory import MemoryStore
from jarvis.plugins.agenda_plugin import AgendaPlugin
from jarvis.plugins.calendar_plugin import CalendarPlugin
from jarvis.plugins.email_plugin import EmailPlugin
from jarvis.plugins.registry import PluginRegistry
from jarvis.plugins.system_plugin import SystemPlugin


@pytest.mark.asyncio
async def test_plugin_registry_and_agenda_execution(tmp_path: Path) -> None:
    memory = MemoryStore(tmp_path / "jarvis.db")
    registry = PluginRegistry()
    registry.register(AgendaPlugin(memory))
    registry.register(SystemPlugin())

    defs = registry.get_tool_definitions()
    names = {d.name for d in defs}
    assert "ver_agenda" in names
    assert "agregar_tarea_agenda" in names
    assert "obtener_fecha_hora" in names

    plugin_name, res = await registry.execute(
        "agregar_tarea_agenda", {"titulo": "Llamar al dentista", "due_date": "2026-12-31"}
    )
    assert plugin_name == "agenda"
    assert "Llamar al dentista" in res

    _, list_res = await registry.execute("ver_agenda", {})
    assert "Llamar al dentista" in list_res

    assert registry.set_enabled("agenda", False) is True
    _, disabled_res = await registry.execute("ver_agenda", {})
    assert "desactivada" in disabled_res


@pytest.mark.asyncio
async def test_unconfigured_email_and_calendar_graceful_messages() -> None:
    settings = Settings(email_address="", email_password="", calendar_ics_url="")
    registry = PluginRegistry()
    registry.register(EmailPlugin(settings))
    registry.register(CalendarPlugin(settings))

    _, email_res = await registry.execute("leer_correos_recientes", {})
    assert "no está configurado" in email_res.lower()

    _, cal_res = await registry.execute("ver_eventos_calendario", {})
    assert "no está configurado" in cal_res.lower()
