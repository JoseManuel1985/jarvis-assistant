"""Plugin de búsqueda web gratuita (DuckDuckGo, sin API key)."""

from __future__ import annotations

import asyncio
import html
import logging
import re

import httpx

from jarvis.plugins.base import BasePlugin, tool

logger = logging.getLogger(__name__)


class WebSearchPlugin(BasePlugin):
    """Permite a J.A.R.V.I.S. buscar información actualizada en internet gratuitamente."""

    name = "web_search"
    display_name = "Búsqueda Web"
    description = "Consultas en internet y lectura rápida de páginas vía DuckDuckGo (sin API key)."
    category = "información"

    def __init__(self, max_results: int = 5, enabled: bool = True) -> None:
        super().__init__(enabled=enabled)
        self.max_results = max_results

    def status_message(self) -> str:
        return "Listo (DuckDuckGo gratuito)"

    def _search_ddgs(self, query: str, limit: int) -> list[dict[str, str]]:
        from ddgs import DDGS

        with DDGS() as ddgs:
            raw = list(ddgs.text(query, region="es-es", max_results=limit))
        return [
            {
                "title": r.get("title", ""),
                "body": r.get("body", ""),
                "href": r.get("href", ""),
            }
            for r in raw
        ]

    async def _search_fallback_html(self, query: str, limit: int) -> list[dict[str, str]]:
        """Fallback ligero si `ddgs` no está instalado."""
        async with httpx.AsyncClient(
            timeout=12.0,
            headers={"User-Agent": "Mozilla/5.0 (compatible; JarvisAssistant/2.0)"},
            follow_redirects=True,
        ) as client:
            resp = await client.get(
                "https://html.duckduckgo.com/html/", params={"q": query}
            )
            resp.raise_for_status()
            text = resp.text

        titles = re.findall(r'class="result__a"[^>]*>(.*?)</a>', text, re.S)
        snippets = re.findall(r'class="result__snippet"[^>]*>(.*?)</a>', text, re.S)
        results: list[dict[str, str]] = []
        for idx, raw_title in enumerate(titles[:limit]):
            clean_title = html.unescape(re.sub(r"<[^>]+>", "", raw_title)).strip()
            clean_body = (
                html.unescape(re.sub(r"<[^>]+>", "", snippets[idx])).strip()
                if idx < len(snippets)
                else ""
            )
            results.append({"title": clean_title, "body": clean_body, "href": ""})
        return results

    @tool(
        name="buscar_en_web",
        description="Busca información actualizada en internet (noticias, datos, clima, definiciones, precios).",
    )
    async def buscar_en_web(self, consulta: str, max_resultados: int = 5) -> str:
        limit = max(1, min(max_resultados, self.max_results))
        results: list[dict[str, str]] = []
        try:
            results = await asyncio.to_thread(self._search_ddgs, consulta, limit)
        except Exception as exc:
            logger.debug("ddgs no disponible o falló (%s), usando fallback HTML.", exc)
            try:
                results = await self._search_fallback_html(consulta, limit)
            except Exception as fallback_exc:
                return f"No se pudo realizar la búsqueda web: {fallback_exc}"

        if not results:
            return f"No encontré resultados relevantes para «{consulta}»."

        lines = []
        for idx, item in enumerate(results, 1):
            line = f"{idx}. {item['title']}: {item['body']}"
            if item.get("href"):
                line += f" ({item['href']})"
            lines.append(line)
        return "\n".join(lines)

    @tool(
        name="leer_pagina_web",
        description="Descarga y extrae un resumen de texto plano de una URL pública.",
    )
    async def leer_pagina_web(self, url: str) -> str:
        if not url.startswith(("http://", "https://")):
            return "La URL debe empezar por http:// o https://."
        try:
            async with httpx.AsyncClient(
                timeout=12.0,
                headers={"User-Agent": "Mozilla/5.0 (compatible; JarvisAssistant/2.0)"},
                follow_redirects=True,
            ) as client:
                resp = await client.get(url)
                resp.raise_for_status()
            body = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", resp.text, flags=re.S | re.I)
            plain = html.unescape(re.sub(r"<[^>]+>", " ", body))
            plain = re.sub(r"\s+", " ", plain).strip()
            return plain[:1800] if plain else "La página no contiene texto legible."
        except Exception as exc:
            return f"No pude leer la página: {exc}"
