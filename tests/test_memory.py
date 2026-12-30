"""Tests del almacenamiento SQLite (agenda, mensajes y acciones)."""

from pathlib import Path

from jarvis.core.memory import MemoryStore


def test_agenda_crud_and_grouping(tmp_path: Path) -> None:
    store = MemoryStore(tmp_path / "test.db")
    item = store.add_agenda_item("Revisar correos urgentes", due_date="", due_time="10:00")
    assert item["id"] is not None

    grouped = store.get_agenda_grouped()
    assert len(grouped["undated"]) == 1
    assert grouped["undated"][0]["title"] == "Revisar correos urgentes"

    assert store.toggle_agenda_item(item["id"], completed=True) is True
    assert len(store.list_agenda_items(include_completed=False)) == 0
    assert len(store.list_agenda_items(include_completed=True)) == 1

    assert store.delete_agenda_item(item["id"]) is True
    assert len(store.list_agenda_items(include_completed=True)) == 0


def test_messages_persistence(tmp_path: Path) -> None:
    store = MemoryStore(tmp_path / "test.db")
    store.add_message("user", "Hola Jarvis", source="hud")
    store.add_message("assistant", "A sus órdenes, Capitán.", source="hud")

    msgs = store.recent_messages(limit=10)
    assert len(msgs) == 2
    assert msgs[0]["role"] == "user"
    assert msgs[1]["role"] == "assistant"

    store.clear_messages()
    assert store.recent_messages() == []
