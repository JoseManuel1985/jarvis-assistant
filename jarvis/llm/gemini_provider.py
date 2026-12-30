"""Proveedor LLM para Google Gemini (recomendado gratis: gemini-3.5-flash-lite)."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from google import genai
from google.genai import types

from jarvis.llm.base import LLMProvider, LLMResult, ToolDefinition, ToolExecutor

logger = logging.getLogger(__name__)


class GeminiProvider(LLMProvider):
    """Conector asíncrono para Google Gemini API con soporte completo de function calling."""

    provider_name = "gemini"

    def __init__(self, api_key: str, model: str = "gemini-3.5-flash-lite") -> None:
        self.api_key = api_key.strip()
        self.model = model
        self._client = genai.Client(api_key=self.api_key) if self.api_key else None

    def is_configured(self) -> bool:
        return bool(self.api_key and self._client is not None)

    @staticmethod
    def _build_declarations(tools: list[ToolDefinition]) -> list[types.Tool]:
        if not tools:
            return []
        declarations = [
            types.FunctionDeclaration(
                name=t.name,
                description=t.description,
                parameters_json_schema=t.parameters,
            )
            for t in tools
        ]
        return [types.Tool(function_declarations=declarations)]

    @staticmethod
    def _build_contents(history: list[dict[str, str]], user_text: str) -> list[types.Content]:
        contents: list[types.Content] = []
        for msg in history[-12:]:
            role = "model" if msg["role"] == "assistant" else "user"
            contents.append(
                types.Content(role=role, parts=[types.Part.from_text(text=msg["content"])])
            )
        contents.append(
            types.Content(role="user", parts=[types.Part.from_text(text=user_text)])
        )
        return contents

    async def generate(
        self,
        *,
        user_text: str,
        system_prompt: str,
        history: list[dict[str, str]],
        tools: list[ToolDefinition],
        execute_tool: ToolExecutor,
    ) -> LLMResult:
        if not self.is_configured() or self._client is None:
            return LLMResult(
                text=(
                    "Falta configurar GEMINI_API_KEY en el archivo .env para conectar "
                    "mi cerebro. Puede obtener una clave gratuita en Google AI Studio."
                ),
                provider=self.provider_name,
                model=self.model,
            )

        contents = self._build_contents(history, user_text)
        config = types.GenerateContentConfig(
            system_instruction=system_prompt,
            tools=self._build_declarations(tools),
            temperature=0.6,
        )

        tools_used: list[str] = []
        max_rounds = 5

        for _ in range(max_rounds):
            response = await self._call_with_retry(contents, config)
            function_calls = response.function_calls or []

            if not function_calls:
                text = (response.text or "").strip() or "Hecho."
                return LLMResult(
                    text=text,
                    tools_used=tools_used,
                    provider=self.provider_name,
                    model=self.model,
                )

            if response.candidates and response.candidates[0].content:
                contents.append(response.candidates[0].content)

            tool_parts: list[types.Part] = []
            for call in function_calls:
                name = call.name or ""
                args: dict[str, Any] = dict(call.args or {})
                tools_used.append(name)
                result_str = await execute_tool(name, args)
                tool_parts.append(
                    types.Part.from_function_response(
                        name=name,
                        response={"result": result_str},
                    )
                )
            contents.append(types.Content(role="user", parts=tool_parts))

        return LLMResult(
            text="He completado las acciones solicitadas.",
            tools_used=tools_used,
            provider=self.provider_name,
            model=self.model,
        )

    async def _call_with_retry(
        self, contents: list[types.Content], config: types.GenerateContentConfig
    ) -> Any:
        assert self._client is not None
        last_exc: Exception | None = None
        for attempt in range(3):
            try:
                return await asyncio.to_thread(
                    self._client.models.generate_content,
                    model=self.model,
                    contents=contents,
                    config=config,
                )
            except Exception as exc:
                last_exc = exc
                logger.warning("Gemini fallo (intento %d/3): %s", attempt + 1, exc)
                await asyncio.sleep(1.2 * (attempt + 1))
        raise RuntimeError(f"Error al conectar con Gemini: {last_exc}") from last_exc
