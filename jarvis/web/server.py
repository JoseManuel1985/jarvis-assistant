"""Servidor FastAPI con WebSockets en tiempo real y API REST para el HUD de J.A.R.V.I.S."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from jarvis.core.assistant import JarvisAssistant
from jarvis.core.events import Event

logger = logging.getLogger(__name__)

STATIC_DIR = Path(__file__).resolve().parent / "static"


class ChatRequest(BaseModel):
    message: str
    speak: bool = True


class AgendaCreateRequest(BaseModel):
    title: str
    due_date: str = ""
    due_time: str = ""


class ToggleRequest(BaseModel):
    enabled: bool


class ConnectionManager:
    """Administra conexiones WebSocket activas del HUD."""

    def __init__(self) -> None:
        self._connections: set[WebSocket] = set()

    async def connect(self, ws: WebSocket) -> None:
        await ws.accept()
        self._connections.add(ws)

    def disconnect(self, ws: WebSocket) -> None:
        self._connections.discard(ws)

    async def broadcast(self, message: dict[str, Any]) -> None:
        dead: list[WebSocket] = []
        for ws in list(self._connections):
            try:
                await ws.send_json(message)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self._connections.discard(ws)


def create_app(assistant: JarvisAssistant | None = None) -> FastAPI:
    """Crea la instancia FastAPI lista para Uvicorn o pruebas automatizadas."""
    jarvis = assistant or JarvisAssistant()
    ws_manager = ConnectionManager()

    async def _forward_event(event: Event) -> None:
        await ws_manager.broadcast(event.to_dict())

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        jarvis.bus.subscribe("*", _forward_event)
        await jarvis.start()
        try:
            yield
        finally:
            jarvis.bus.unsubscribe("*", _forward_event)
            await jarvis.stop()

    app = FastAPI(title="J.A.R.V.I.S. HUD Server", version="2.0.0", lifespan=lifespan)
    app.state.jarvis = jarvis

    if STATIC_DIR.exists():
        app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    @app.get("/", include_in_schema=False)
    async def index() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    @app.get("/api/bootstrap")
    async def bootstrap() -> dict[str, Any]:
        return jarvis.full_bootstrap_payload()

    @app.post("/api/chat")
    async def chat(req: ChatRequest) -> dict[str, Any]:
        if not req.message.strip():
            raise HTTPException(status_code=400, detail="El mensaje no puede estar vacío.")
        return await jarvis.handle_user_message(req.message, source="hud", speak=req.speak)

    @app.post("/api/controls/mic")
    async def toggle_mic(req: ToggleRequest) -> dict[str, bool]:
        actual = jarvis.set_mic_enabled(req.enabled)
        return {"mic_enabled": actual}

    @app.post("/api/controls/mute")
    async def toggle_mute(req: ToggleRequest) -> dict[str, bool]:
        actual = jarvis.set_tts_muted(req.enabled)
        return {"tts_muted": actual}

    @app.post("/api/controls/interrupt")
    async def interrupt() -> dict[str, str]:
        jarvis.interrupt_speech()
        return {"status": "interrupted"}

    @app.get("/api/agenda")
    async def get_agenda() -> dict[str, Any]:
        return jarvis.memory.get_agenda_grouped()

    @app.post("/api/agenda")
    async def create_agenda(req: AgendaCreateRequest) -> dict[str, Any]:
        if not req.title.strip():
            raise HTTPException(status_code=400, detail="El título es obligatorio.")
        item = jarvis.memory.add_agenda_item(req.title, req.due_date, req.due_time)
        jarvis.record_action(f"Nueva tarea: {item['title']}", source="agenda")
        await jarvis.bus.publish("agenda.updated", jarvis.memory.get_agenda_grouped())
        return item

    @app.post("/api/agenda/{item_id}/toggle")
    async def toggle_agenda(item_id: int) -> dict[str, Any]:
        ok = jarvis.memory.toggle_agenda_item(item_id)
        if not ok:
            raise HTTPException(status_code=404, detail="Tarea no encontrada.")
        grouped = jarvis.memory.get_agenda_grouped()
        await jarvis.bus.publish("agenda.updated", grouped)
        return grouped

    @app.delete("/api/agenda/{item_id}")
    async def delete_agenda(item_id: int) -> dict[str, Any]:
        ok = jarvis.memory.delete_agenda_item(item_id)
        if not ok:
            raise HTTPException(status_code=404, detail="Tarea no encontrada.")
        grouped = jarvis.memory.get_agenda_grouped()
        await jarvis.bus.publish("agenda.updated", grouped)
        return grouped

    @app.get("/api/plugins")
    async def list_plugins() -> list[dict[str, Any]]:
        return jarvis.plugins.list_plugins()

    @app.post("/api/plugins/{plugin_name}/toggle")
    async def toggle_plugin(plugin_name: str, req: ToggleRequest) -> list[dict[str, Any]]:
        ok = jarvis.plugins.set_enabled(plugin_name, req.enabled)
        if not ok:
            raise HTTPException(status_code=404, detail="Plugin no encontrado.")
        plugins = jarvis.plugins.list_plugins()
        await jarvis.bus.publish("plugins.updated", {"plugins": plugins})
        return plugins

    @app.delete("/api/messages")
    async def clear_history() -> dict[str, str]:
        jarvis.memory.clear_messages()
        await jarvis.bus.publish("chat.cleared", {})
        return {"status": "cleared"}

    @app.websocket("/ws")
    async def websocket_endpoint(ws: WebSocket) -> None:
        await ws_manager.connect(ws)
        try:
            await ws.send_json(
                {"type": "bootstrap", "payload": jarvis.full_bootstrap_payload()}
            )
            while True:
                data = await ws.receive_json()
                action = data.get("action")
                if action == "chat":
                    msg = str(data.get("message", "")).strip()
                    if msg:
                        await jarvis.handle_user_message(
                            msg, source="hud", speak=bool(data.get("speak", True))
                        )
                elif action == "interrupt":
                    jarvis.interrupt_speech()
                elif action == "ping":
                    await ws.send_json({"type": "pong", "payload": {}})
        except WebSocketDisconnect:
            ws_manager.disconnect(ws)
        except Exception:
            ws_manager.disconnect(ws)

    return app
