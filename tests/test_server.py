"""Tests de integración del servidor FastAPI, REST API y WebSockets del HUD."""

from pathlib import Path

from fastapi.testclient import TestClient

from jarvis.config import Settings
from jarvis.core.assistant import JarvisAssistant
from jarvis.llm.base import LLMProvider, LLMResult, ToolDefinition, ToolExecutor
from jarvis.web.server import create_app


class FakeLLM(LLMProvider):
    provider_name = "fake"

    def is_configured(self) -> bool:
        return True

    async def generate(
        self,
        *,
        user_text: str,
        system_prompt: str,
        history: list[dict[str, str]],
        tools: list[ToolDefinition],
        execute_tool: ToolExecutor,
    ) -> LLMResult:
        _ = system_prompt, history, tools
        if "apunta" in user_text.lower():
            out = await execute_tool("agregar_tarea_agenda", {"titulo": "Comprar café"})
            return LLMResult(
                text=f"Entendido, Capitán. {out}",
                tools_used=["agregar_tarea_agenda"],
                provider="fake",
                model="fake-1",
            )
        return LLMResult(
            text="Todo en orden, Capitán.",
            tools_used=[],
            provider="fake",
            model="fake-1",
        )


def _make_test_app(tmp_path: Path):
    settings = Settings(
        data_dir=tmp_path,
        audio_enabled=False,
        stt_provider="disabled",
        tts_provider="disabled",
        hud_open_browser=False,
    )
    assistant = JarvisAssistant(settings=settings, llm=FakeLLM())
    return create_app(assistant)


def test_hud_http_and_chat_tool_flow(tmp_path: Path) -> None:
    app = _make_test_app(tmp_path)
    with TestClient(app) as client:
        index = client.get("/")
        assert index.status_code == 200
        assert "J.A.R.V.I.S." in index.text

        boot = client.get("/api/bootstrap").json()
        assert boot["capabilities"]["llm_configured"] is True
        assert len(boot["plugins"]) >= 5

        chat = client.post("/api/chat", json={"message": "Apunta comprar café", "speak": False})
        assert chat.status_code == 200
        body = chat.json()
        assert "Comprar café" in body["reply"]
        assert "agregar_tarea_agenda" in body["tools_used"]

        agenda = client.get("/api/agenda").json()
        assert len(agenda["undated"]) == 1
        assert agenda["undated"][0]["title"] == "Comprar café"


def test_hud_websocket_bootstrap(tmp_path: Path) -> None:
    app = _make_test_app(tmp_path)
    with TestClient(app) as client:
        with client.websocket_connect("/ws") as ws:
            msg = ws.receive_json()
            assert msg["type"] == "bootstrap"
            assert "state" in msg["payload"]
            assert "plugins" in msg["payload"]
