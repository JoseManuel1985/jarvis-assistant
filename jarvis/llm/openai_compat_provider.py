"""Proveedor LLM genérico compatible con la API OpenAI (Groq, Ollama, OpenRouter)."""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any

import httpx

from jarvis.llm.base import LLMProvider, LLMResult, ToolDefinition, ToolExecutor

logger = logging.getLogger(__name__)


class OpenAICompatProvider(LLMProvider):
    """Conector HTTP asíncrono para Groq Free Tier, Ollama local o endpoints OpenAI-compat."""

    def __init__(
        self,
        *,
        provider_name: str,
        base_url: str,
        model: str,
        api_key: str = "",
        require_api_key: bool = True,
    ) -> None:
        self.provider_name = provider_name
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.api_key = api_key.strip()
        self.require_api_key = require_api_key

    def is_configured(self) -> bool:
        return bool(self.api_key) if self.require_api_key else True

    @staticmethod
    def _build_tools(tools: list[ToolDefinition]) -> list[dict[str, Any]]:
        return [
            {
                "type": "function",
                "function": {
                    "name": t.name,
                    "description": t.description,
                    "parameters": t.parameters,
                },
            }
            for t in tools
        ]

    async def generate(
        self,
        *,
        user_text: str,
        system_prompt: str,
        history: list[dict[str, str]],
        tools: list[ToolDefinition],
        execute_tool: ToolExecutor,
    ) -> LLMResult:
        if not self.is_configured():
            return LLMResult(
                text=(
                    f"Falta configurar la clave API de {self.provider_name.upper()} "
                    "en el archivo .env."
                ),
                provider=self.provider_name,
                model=self.model,
            )

        messages: list[dict[str, Any]] = [{"role": "system", "content": system_prompt}]
        for msg in history[-12:]:
            messages.append({"role": msg["role"], "content": msg["content"]})
        messages.append({"role": "user", "content": user_text})

        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        tool_specs = self._build_tools(tools)
        tools_used: list[str] = []

        async with httpx.AsyncClient(timeout=45.0) as client:
            for _ in range(5):
                payload: dict[str, Any] = {
                    "model": self.model,
                    "messages": messages,
                    "temperature": 0.6,
                }
                if tool_specs:
                    payload["tools"] = tool_specs
                    payload["tool_choice"] = "auto"

                data = await self._post_with_retry(client, headers, payload)
                choice = data["choices"][0]["message"]
                tool_calls = choice.get("tool_calls") or []

                if not tool_calls:
                    text = (choice.get("content") or "").strip() or "Hecho."
                    return LLMResult(
                        text=text,
                        tools_used=tools_used,
                        provider=self.provider_name,
                        model=self.model,
                    )

                messages.append(choice)
                for call in tool_calls:
                    fn = call.get("function", {})
                    name = fn.get("name", "")
                    raw_args = fn.get("arguments", "{}")
                    try:
                        args = json.loads(raw_args) if isinstance(raw_args, str) else dict(raw_args)
                    except json.JSONDecodeError:
                        args = {}
                    tools_used.append(name)
                    result_str = await execute_tool(name, args)
                    messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": call.get("id", name),
                            "name": name,
                            "content": result_str,
                        }
                    )

        return LLMResult(
            text="He completado las acciones solicitadas.",
            tools_used=tools_used,
            provider=self.provider_name,
            model=self.model,
        )

    async def _post_with_retry(
        self,
        client: httpx.AsyncClient,
        headers: dict[str, str],
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        last_exc: Exception | None = None
        url = f"{self.base_url}/chat/completions"
        for attempt in range(3):
            try:
                resp = await client.post(url, headers=headers, json=payload)
                resp.raise_for_status()
                return resp.json()
            except Exception as exc:
                last_exc = exc
                logger.warning(
                    "%s fallo (intento %d/3): %s", self.provider_name, attempt + 1, exc
                )
                await asyncio.sleep(1.2 * (attempt + 1))
        raise RuntimeError(f"Error conectando con {self.provider_name}: {last_exc}") from last_exc
