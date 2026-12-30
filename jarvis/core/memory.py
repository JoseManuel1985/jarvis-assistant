"""Persistencia ligera en SQLite para agenda, historial de conversación y telemetría."""

from __future__ import annotations

import sqlite3
import threading
from datetime import date, datetime
from pathlib import Path
from typing import Any


class MemoryStore:
    """Almacenamiento SQLite thread-safe para tareas, mensajes y registro de acciones."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._lock, self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS agenda_items (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    due_date TEXT DEFAULT '',
                    due_time TEXT DEFAULT '',
                    completed INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    source TEXT NOT NULL DEFAULT 'hud',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS action_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    source TEXT NOT NULL,
                    description TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                """
            )

    # --- Agenda ---
    def add_agenda_item(
        self, title: str, due_date: str = "", due_time: str = ""
    ) -> dict[str, Any]:
        now = datetime.now().isoformat(timespec="seconds")
        clean_title = " ".join(title.strip().split())
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO agenda_items (title, due_date, due_time, completed, created_at)
                VALUES (?, ?, ?, 0, ?)
                """,
                (clean_title, due_date.strip(), due_time.strip(), now),
            )
            item_id = cur.lastrowid
        return {
            "id": item_id,
            "title": clean_title,
            "due_date": due_date.strip(),
            "due_time": due_time.strip(),
            "completed": False,
            "created_at": now,
        }

    def list_agenda_items(self, include_completed: bool = False) -> list[dict[str, Any]]:
        query = "SELECT * FROM agenda_items"
        if not include_completed:
            query += " WHERE completed = 0"
        query += " ORDER BY completed ASC, CASE WHEN due_date = '' THEN 1 ELSE 0 END, due_date ASC, due_time ASC, id DESC"
        with self._lock, self._connect() as conn:
            rows = conn.execute(query).fetchall()
        return [
            {
                "id": r["id"],
                "title": r["title"],
                "due_date": r["due_date"],
                "due_time": r["due_time"],
                "completed": bool(r["completed"]),
                "created_at": r["created_at"],
            }
            for r in rows
        ]

    def get_agenda_grouped(self) -> dict[str, list[dict[str, Any]]]:
        today_iso = date.today().isoformat()
        today_es = date.today().strftime("%d/%m/%Y")
        items = self.list_agenda_items(include_completed=False)
        today_items, upcoming, undated = [], [], []
        for item in items:
            d = item["due_date"]
            if not d:
                undated.append(item)
            elif d in (today_iso, today_es):
                today_items.append(item)
            else:
                upcoming.append(item)
        return {"today": today_items, "upcoming": upcoming, "undated": undated}

    def toggle_agenda_item(self, item_id: int, completed: bool | None = None) -> bool:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT completed FROM agenda_items WHERE id = ?", (item_id,)
            ).fetchone()
            if not row:
                return False
            new_val = (0 if row["completed"] else 1) if completed is None else int(completed)
            conn.execute(
                "UPDATE agenda_items SET completed = ? WHERE id = ?",
                (new_val, item_id),
            )
            return True

    def delete_agenda_item(self, item_id: int) -> bool:
        with self._lock, self._connect() as conn:
            cur = conn.execute("DELETE FROM agenda_items WHERE id = ?", (item_id,))
            return cur.rowcount > 0

    # --- Mensajes ---
    def add_message(self, role: str, content: str, source: str = "hud") -> dict[str, Any]:
        now = datetime.now().isoformat(timespec="seconds")
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                "INSERT INTO messages (role, content, source, created_at) VALUES (?, ?, ?, ?)",
                (role, content, source, now),
            )
            msg_id = cur.lastrowid
        return {
            "id": msg_id,
            "role": role,
            "content": content,
            "source": source,
            "created_at": now,
        }

    def recent_messages(self, limit: int = 20) -> list[dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM messages ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        return [
            {
                "id": r["id"],
                "role": r["role"],
                "content": r["content"],
                "source": r["source"],
                "created_at": r["created_at"],
            }
            for r in reversed(rows)
        ]

    def clear_messages(self) -> None:
        with self._lock, self._connect() as conn:
            conn.execute("DELETE FROM messages")

    # --- Acciones ---
    def log_action(self, source: str, description: str) -> None:
        now = datetime.now().isoformat(timespec="seconds")
        with self._lock, self._connect() as conn:
            conn.execute(
                "INSERT INTO action_logs (source, description, created_at) VALUES (?, ?, ?)",
                (source, description, now),
            )
