"""Plugin de agenda y tareas personales respaldado por SQLite."""

from __future__ import annotations

from jarvis.core.memory import MemoryStore
from jarvis.plugins.base import BasePlugin, tool


class AgendaPlugin(BasePlugin):
    """Gestiona la agenda y tareas locales de forma persistente."""

    name = "agenda"
    display_name = "Agenda Local"
    description = "Tareas, recordatorios y pendientes guardados localmente en SQLite."
    category = "productividad"

    def __init__(self, memory: MemoryStore, enabled: bool = True) -> None:
        super().__init__(enabled=enabled)
        self.memory = memory

    @tool(
        name="ver_agenda",
        description="Devuelve las tareas y recordatorios pendientes de la agenda local.",
    )
    def ver_agenda(self) -> str:
        items = self.memory.list_agenda_items(include_completed=False)
        if not items:
            return "La agenda está vacía."
        lines = []
        for it in items:
            when = " ".join(x for x in (it["due_date"], it["due_time"]) if x)
            suffix = f" ({when})" if when else ""
            lines.append(f"[#{it['id']}] {it['title']}{suffix}")
        return "\n".join(lines)

    @tool(
        name="agregar_tarea_agenda",
        description=(
            "Añade una tarea o recordatorio a la agenda. Usa due_date en formato YYYY-MM-DD "
            "y due_time en formato HH:MM si el usuario especifica fecha u hora."
        ),
    )
    def agregar_tarea_agenda(
        self, titulo: str, due_date: str = "", due_time: str = ""
    ) -> str:
        item = self.memory.add_agenda_item(titulo, due_date=due_date, due_time=due_time)
        when = " ".join(x for x in (item["due_date"], item["due_time"]) if x)
        return f"Apuntado en la agenda (#{item['id']}): {item['title']}" + (
            f" para {when}." if when else "."
        )

    @tool(
        name="completar_tarea_agenda",
        description="Marca una tarea de la agenda como completada usando su identificador numérico.",
    )
    def completar_tarea_agenda(self, item_id: int) -> str:
        if self.memory.toggle_agenda_item(item_id, completed=True):
            return f"Tarea #{item_id} marcada como completada."
        return f"No encontré ninguna tarea con el ID #{item_id}."
